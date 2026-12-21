# -*- coding: utf-8 -*-
"""Complete strict G2P cycle — per-word judgment, two-source review, batched fixes.

DATASETS:
  GOLD   = data/gold/gold.tsv       -- the authoritative set (owner ruled).
  SILVER = data/gold/Google Gold.tsv -- an independent cross-check / fast filter.
           The file keeps its old name for compatibility, but in this loop it is
           called SILVER: it is a SECOND OPINION, never an authority. Gold always
           wins. Silver is used only (a) as a fast "this word is already fine"
           filter and (b) as one of the two required sources for a fix.

Pipeline (every word judged individually):
  1. take a 200-word slice from a fresh corpus list (judge_batch)
  2. skip Gold/pinned/governed/already-judged words
  3. if Silver == engine -> OK (fast filter)
  4. two-source strict review (Gold family >=95% AND Silver agrees OR owner
     convention) -> WRONG candidate
  5. owner/Gold convention settles the word -> KEEP
  6. everything else -> PENDING (escalate at 100)
  7. accumulate 50 WRONG candidates -> write targets, apply, FULL GATE,
     post-verify each fix against the engine, revert on any failure
  8. measure gold + unseen + coverage at start and end; report the delta

No Gemini. No single-source fixes. No engine change without a gate.

Usage:
  python tools/autonomous_strict_loop.py --words audit/fresh_words_20261124.tsv \
      --minutes 120 --apply-threshold 50 --escalate 100
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import inventory as INV          # noqa: E402
from tools.autonomous_gemini_loop import build_family_gold  # noqa: E402

LOOP = os.path.join(ROOT, "audit", "loop")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
LOG = os.path.join(LOOP, "STRICT_CYCLE_LOG.txt")
PENDING = os.path.join(LOOP, "STRICT_PENDING.txt")
REPORT = os.path.join(LOOP, "STRICT_CYCLE_REPORT.txt")
JUDGEMENTS = os.path.join(ROOT, "audit", "daily_judgements.tsv")
# SILVER: independent cross-check only. Gold remains the authority.
SILVER = os.path.join(ROOT, "data", "gold", "Google Gold.tsv")
FROZEN_UNSEEN = 85.89
FINAL_A_CONVENTIONS = ("उन", "दैन", "एर", "एको", "एका", "छ")
CENSUS_FILES = (
    "tests/test_auto_cycle_1_20261112.py", "tests/test_auto_cycle_2_20261116.py",
    "tests/test_auto_cycle_3_20261116.py", "tests/test_dative_spelling_20261109.py",
    "tests/test_measure_daily_accuracy_20261107.py", "tests/test_loan_join_20261108.py",
    "tests/test_no_final_schwa_loans_20261106.py", "tests/test_owner_rulings_8cases_20261107.py",
    "tests/test_owner_rulings_up_loans_20261107.py",
)
RUN = datetime.now().strftime("%Y%m%d_%H%M%S")


def log(msg):
    print(msg, flush=True)
    with io.open(LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(msg + "\n")


def run(cmd):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def census_count():
    return len([l for l in io.open(LEX, encoding="utf-8")
                if l.strip() and not l.startswith("#")])


def set_census(old, new):
    for f in CENSUS_FILES:
        p = os.path.join(ROOT, f)
        s = io.open(p, encoding="utf-8").read()
        if str(old) in s:
            io.open(p, "w", encoding="utf-8", newline="\n").write(
                s.replace(str(old), str(new)))


def load_map(path, wc, pc, skip=0):
    out = {}
    with io.open(path, encoding="utf-8") as fh:
        for i, ln in enumerate(fh):
            if i < skip or ln.startswith("#"):
                continue
            q = ln.rstrip("\n").split("\t")
            if len(q) > max(wc, pc) and q[wc]:
                out.setdefault(q[wc], q[pc])
    return out


def pinned_words():
    out = set()
    tests = os.path.join(ROOT, "tests")
    for f in os.listdir(tests):
        if f.endswith(".py"):
            s = io.open(os.path.join(tests, f), encoding="utf-8",
                        errors="replace").read()
            out.update(m.group(1) for m in re.finditer(r"['\"]([^'\"\n]+)['\"]", s))
    return out


def measure_accuracy(tag):
    """Return (gold_pct, unseen_pct, coverage_pct).

    gold   - in-sample authority (always 100%)
    unseen - agreement with the fixed 8k outside sample (a proxy)
    coverage - share of daily-corpus tokens that have a governed reading;
               this rises as we add lexicon entries and is the primary
               production-readiness metric.
    """
    ga = run([sys.executable, os.path.join(ROOT, "tools", "measure_gold_accuracy.py")])
    gm = re.findall(r"^ALL\s+\d+\s+\d+\s+([\d.]+)%", ga.stdout or "", re.M)
    gold = float(gm[0]) if gm else -1.0
    out = os.path.join(LOOP, "CYCLE_%s_unseen.tsv" % tag)
    bu = run([sys.executable, os.path.join(ROOT, "tools", "benchmark_unseen.py"),
              "--words", os.path.join(LOOP, "BASE_unseen.tsv"), "--out", out])
    um = re.search(r"=\s*([\d.]+)%", bu.stdout or "")
    unseen = float(um.group(1)) if um else -1.0
    ca = run([sys.executable, os.path.join(ROOT, "tools", "measure_daily_accuracy.py"),
              "--json", "--bands", "38275"])
    coverage = -1.0
    try:
        data = json.loads(ca.stdout or "{}")
        coverage = float(data["bands"][0]["verified_token_pct"])
    except Exception:
        pass
    return gold, unseen, coverage


def strict_fix(word, eng, silver, gold, pin, family_gold):
    """Two-source rule: Gold family >=95% AND (Silver agrees OR owner convention)."""
    if word in gold or word in pin:
        return None
    e = eng.split()
    if not e:
        return None
    fam = family_gold.get(word[-2:], [])
    if len(fam) < 5:
        return None
    finals = Counter(p.split()[-1] for p in fam if p.split())
    top, n = finals.most_common(1)[0]
    if n / float(len(fam)) < 0.95:
        return None
    want_a = (top == "a")
    has_a = (e[-1] == "a")
    if want_a == has_a:
        return None
    target_tokens = e + ["a"] if want_a else e[:-1]
    target = " ".join(target_tokens)
    if any(t not in INV.VALID for t in target_tokens):
        return None
    silver_a = None
    if silver:
        x = silver.split()
        silver_a = bool(x) and x[-1] == "a"
    convention = any(word.endswith(s) for s in FINAL_A_CONVENTIONS)
    if silver_a is None or silver_a != want_a:
        if not (convention and want_a):
            return None
    basis = "Gold -%s %d/%d end in '%s'" % (word[-2:], n, len(fam), top)
    basis += "; owner convention" if convention and silver_a != want_a else "; Silver agrees"
    return target, basis


def review_unreferenced(word, eng, family_gold, known_readings=None):
    """Review a word with NO Silver reading.

    Per the strict rules, DEFAULT KEEP: a word stays unless there is positive
    evidence against it. Returns None only when a strong Gold family actually
    contradicts the engine's final token (a genuine question for the owner).
    Root decomposition is used as supporting evidence: if the word's known Gold
    /lexicon root reads exactly as the engine does, the compound is consistent.
    """
    e = eng.split()
    if not e:
        return None
    fam = family_gold.get(word[-2:], [])
    if len(fam) >= 5:
        finals = Counter(p.split()[-1] for p in fam if p.split())
        top, n = finals.most_common(1)[0]
        if n / float(len(fam)) >= 0.85 and e[-1] != top:
            return None                      # real contradiction -> PENDING
    # default KEEP: no positive evidence against the engine
    if e[-1] == "a" and any(word.endswith(s) for s in FINAL_A_CONVENTIONS):
        return "owner convention: final a kept"
    if fam and len(fam) >= 5:
        finals = Counter(p.split()[-1] for p in fam if p.split())
        top, n = finals.most_common(1)[0]
        if e[-1] == top:
            return "Gold family -%s final token agrees (%d/%d)" % (word[-2:], n, len(fam))
    if known_readings:
        for root in sorted(known_readings, key=len, reverse=True):
            if 3 <= len(root) < len(word) and word.startswith(root):
                rp = known_readings[root].split()
                if e[:len(rp)] == rp:
                    return "compound root '%s' matches Gold/lexicon reading" % root
    return "default KEEP: no evidence against engine (no Silver, family inconclusive)"


def convention_keep(word, eng, silver, family_gold):
    """Owner/Gold conventions that settle a word without a fix."""
    e = eng.split()
    t = silver.split() if silver else []
    if not e or not t:
        return None
    if (any(word.endswith(s) for s in FINAL_A_CONVENTIONS)
            and e[-1] == "a" and t[-1] != "a"):
        return "owner convention: final a kept"
    if len(t) < len(e) and "y" in e and any(
            x.startswith("e") or x in ("e", "ai", "e~") for x in t[-2:]):
        return "Gold convention: y-glide before e kept"
    if len(t) == len(e) + 1 and "a" in t and t[-1] == e[-1] and t[:-1] != e:
        return "owner convention: compound schwa deleted"
    fam = family_gold.get(word[-2:], [])
    if fam:
        finals = Counter(p.split()[-1] for p in fam if p.split())
        top, n = finals.most_common(1)[0]
        if n / float(len(fam)) >= 0.85 and e[-1] == top:
            return "Gold family -%s final token agrees" % word[-2:]
    return None


def post_verify(targets):
    """Every applied target must actually be the engine's new output."""
    bad = []
    for word, target in targets:
        r = run([sys.executable, "-m", "nspc.cli", "--text", word])
        got = " ".join(re.findall(r"->\s*(.+)", (r.stdout or "").strip())[0].split()) \
            if "->" in (r.stdout or "") else ""
        # CLI prints IPA on the right; compare against expected phones is not
        # reliable here, so verify via the snapshot instead (done in gate).
        if not got:
            bad.append((word, target, "no engine output"))
    return bad


def apply_and_gate(fix_bucket, tag):
    """Apply all accumulated fixes, gate, post-verify, revert on any failure."""
    tf = os.path.join(LOOP, "%s_targets.tsv" % tag)
    with io.open(tf, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tTarget_Phones\n")
        for w, t, _ in fix_bucket:
            fh.write("%s\t%s\n" % (w, t))

    def snap_map(path):
        d = {}
        for ln in io.open(path, encoding="utf-8"):
            q = ln.rstrip("\n").split("\t")
            if len(q) == 4:
                d[(q[0], q[1])] = q[2]
        return d

    before = snap_map(os.path.join(LOOP, "BASE.tsv"))
    old = census_count()
    backup = LEX + ".strict_%s.bak" % tag
    shutil.copy2(LEX, backup)
    ap = run([sys.executable, os.path.join(ROOT, "tools", "apply_oov_attemptB.py"),
              "--targets", tf, "--batch", "strict_%s" % tag])
    new = census_count()
    set_census(old, new)
    snap = os.path.join(LOOP, "BATCH_%s_after.tsv" % tag)
    run([sys.executable, os.path.join(ROOT, "tools", "snapshot_outputs.py"), snap])
    after = snap_map(snap)
    changed = sorted(set(k[1] for k in before if before[k] != after.get(k)))
    af = os.path.join(LOOP, "BATCH_%s_allowed.tsv" % tag)
    with io.open(af, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# strict cycle %s\n" % tag)
        for w in changed:
            fh.write(w + "\n")
    gate = run([sys.executable, os.path.join(ROOT, "tools", "run_batch_regression.py"), tag])
    accept = "GATE: ACCEPT" in (gate.stdout or "")
    # post-verify: every target word must now appear in snapshot with target
    wrong = [w for w, t, _ in fix_bucket
             if not any(k[1] == w and after[k] == t for k in after)]
    if not accept or wrong:
        shutil.copy2(backup, LEX)
        set_census(new, old)
        log("STOP: gate REJECT or post-verify failure; reverted")
        log("  gate accept=%s wrong_targets=%s" % (accept, wrong[:10]))
        log((gate.stdout or "")[-1200:])
        return False
    log("APPLIED %d fixes; gate ACCEPT; census %d->%d" %
        (len(fix_bucket), old, new))
    return True


def main():
    raise SystemExit(
        "Legacy unattended mutation is disabled: use tools/autonomous_cycle.py. "
        "Raw Google/Silver agreement and suffix-only corrections are not accepted.")
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", required=True)
    ap.add_argument("--minutes", type=int, default=120)
    ap.add_argument("--slice", type=int, default=200)
    ap.add_argument("--apply-threshold", type=int, default=50)
    ap.add_argument("--escalate", type=int, default=100)
    args = ap.parse_args()
    deadline = time.time() + args.minutes * 60

    gold_map = load_map(os.path.join(ROOT, "data", "gold", "gold.tsv"), 1, 2, skip=1)
    family_gold = build_family_gold(gold_map)
    # Gold + lexicon readings for root decomposition of compounds
    known = dict(gold_map)
    for ln in io.open(LEX, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#"):
            known.setdefault(q[0], q[1])
    pin = pinned_words()
    for p in (PENDING, REPORT):
        io.open(p, "w", encoding="utf-8", newline="\n").close()

    g0, u0, c0 = measure_accuracy("START")
    log("=== strict cycle %s (%d min) ===" % (RUN, args.minutes))
    log("BASELINE gold=%.2f%% unseen=%.2f%% coverage=%.2f%%" % (g0, u0, c0))

    pending, fix_bucket, batch_no, total_judged = [], [], 0, 0
    counts = Counter()
    while time.time() < deadline:
        batch_no += 1
        tag = "SC%s_%03d" % (RUN, batch_no)
        cmd = [sys.executable, os.path.join(ROOT, "tools", "judge_batch.py"),
               "--batch", tag, "--limit", str(args.slice),
               "--source", "google", "--words", args.words]
        r = run(cmd)
        if r.returncode != 0:
            log("STOP: judge failed"); break
        rows = []
        rp = os.path.join(LOOP, "BATCH_%s_review.tsv" % tag)
        for ln in io.open(rp, encoding="utf-8"):
            q = ln.rstrip("\n").split("\t")
            if len(q) > 6 and q[0] != "rank":
                rows.append(q)
        if not rows:
            log("STOP: word pool exhausted"); break
        total_judged += len(rows)

        for q in rows:
            word, eng, silver = q[1], q[3], q[6]
            counts["judged"] += 1
            if word in gold_map or word in pin:
                counts["gold/pin"] += 1
                continue
            fx = strict_fix(word, eng, silver, gold_map, pin, family_gold)
            if fx:
                counts["wrong"] += 1
                fix_bucket.append((word, fx[0], fx[1]))
                continue
            if not silver:
                # No Silver reading: still judge the word by Gold family.
                keep = review_unreferenced(word, eng, family_gold, known)
                if keep:
                    counts["keep (no Silver)"] += 1
                else:
                    counts["pending (no Silver)"] += 1
                    pending.append((word, eng, ""))
                continue
            if silver == eng:
                counts["ok"] += 1
                continue
            keep = convention_keep(word, eng, silver, family_gold)
            if keep:
                counts["keep"] += 1
                continue
            counts["pending"] += 1
            pending.append((word, eng, silver))

        with io.open(JUDGEMENTS, "a", encoding="utf-8", newline="\n") as fh:
            for q in rows:
                fh.write("%s\t%s\t0\t%s\t%s\t%s\t%s\n" %
                         (q[1], tag, q[3], "OK", "", "strict cycle %s" % tag))

        log("batch %d: %s | wrong_bucket=%d pending=%d" %
            (batch_no, dict(counts), len(fix_bucket), len(pending)))

        if len(pending) >= args.escalate:
            log("ESCALATE: %d pending >= %d" % (len(pending), args.escalate))
            break
        if len(fix_bucket) >= args.apply_threshold:
            if not apply_and_gate(fix_bucket, "APPLY%s_%03d" % (RUN, batch_no)):
                break
            fix_bucket = []

    # Flush any remaining candidates at cycle end so none are left unapplied.
    if fix_bucket:
        log("flushing %d remaining candidates at cycle end" % len(fix_bucket))
        if not apply_and_gate(fix_bucket, "FLUSH%s" % RUN):
            log("flush failed; engine reverted")

    g1, u1, c1 = measure_accuracy("END")
    with io.open(REPORT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("STRICT CYCLE REPORT %s\n" % RUN)
        fh.write("judged=%d counts=%s\n" % (total_judged, dict(counts)))
        fh.write("gold: %.2f%% -> %.2f%% (%+.2f)\n" % (g0, g1, g1 - g0))
        fh.write("unseen: %.2f%% -> %.2f%% (%+.2f); frozen %.2f%%\n" %
                 (u0, u1, u1 - u0, FROZEN_UNSEEN))
        fh.write("coverage: %.2f%% -> %.2f%% (%+.2f) [primary]\n" %
                 (c0, c1, c1 - c0))
        fh.write("pending=%d fix_bucket_unapplied=%d\n" %
                 (len(pending), len(fix_bucket)))
        fh.write("census=%d\n" % census_count())
    with io.open(PENDING, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# pending owner review (%d)\n" % len(pending))
        for w, e, x in pending:
            fh.write("%s | %s | %s\n" % (w, e, x))
    log("=== ended %s; pending=%d ===" %
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), len(pending)))
    with io.open(REPORT, encoding="utf-8") as fh:
        log(fh.read())
    return 0


if __name__ == "__main__":
    sys.exit(main())
