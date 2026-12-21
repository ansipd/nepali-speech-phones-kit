# -*- coding: utf-8 -*-
"""Two-hour autonomous loop with Gemini as the middle reviewer.

Flow per batch:
  judge_batch -> UNSURE queue -> Gemini (strict, human-paced) -> validator
  -> governed lexicon rows -> full gate -> log.  Any gate REJECT reverts that
  batch and stops.  No rule or Gold edits are ever made.

Gemini's output is NOT trusted blindly: a FIX is applied only when it passes
every hard check in valid_fix().  Everything else is logged for the user.
"""
import argparse
import asyncio
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
sys.path.insert(0, ROOT)

from nspc.core import inventory as INV          # noqa: E402
from tools import browser_cdp as B              # noqa: E402

LOOP = os.path.join(ROOT, "audit", "loop")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
LOG = os.path.join(LOOP, "GEMINI_AUTONOMOUS_LOG.txt")
JUDGEMENTS = os.path.join(ROOT, "audit", "daily_judgements.tsv")
CENSUS_FILES = (
    "tests/test_auto_cycle_1_20261112.py", "tests/test_auto_cycle_2_20261116.py",
    "tests/test_auto_cycle_3_20261116.py", "tests/test_dative_spelling_20261109.py",
    "tests/test_measure_daily_accuracy_20261107.py", "tests/test_loan_join_20261108.py",
    "tests/test_no_final_schwa_loans_20261106.py",
    "tests/test_owner_rulings_8cases_20261107.py",
    "tests/test_owner_rulings_up_loans_20261107.py",
)
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")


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


def gold_words():
    g = set()
    with io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8") as fh:
        fh.readline()
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 2:
                g.add(p[1])
    return g


def prompt_for(items):
    body = "\n".join("%s | %s | %s" % (w, e, x) for w, e, x in items)
    return """You are a strict Nepali G2P reviewer. Review EVERY word. The outside list is NOT truth; it has known errors.

Canonical tokens: a short schwa, a: long aa, ch aspirated, c unaspirated, D/T/N retroflex, ng velar nasal, ~ nasalisation, y glide after e/ai, w glide.

Owner conventions (never flag as errors): y-glide in -एर/-एको/-एका is kept; final a on -छ/-दैन/-एन/-एर verbs is kept; -उन and -जय keep final a; संस्कृति uses n not m; वडा/वटा use w; coda व in names like कान्जिरोवा is b; compound schwa is often deleted by the engine.

For each line output exactly:
WORD | KEEP | - | short reason
or
WORD | FIX | exact canonical token string | short reason

Be strict: only FIX when the engine is genuinely wrong and your target DIFFERS from the engine string. Never invent or drop a sound without evidence. If a line looks corrupted or truncated, mark KEEP and say 'possible truncation artifact'.

WORDS (word | engine | outside):
""" + body + """

Then add a section WHAT TO DO NEXT with up to 5 concrete next steps."""


def parse_gemini(text):
    out = {}
    for ln in text.splitlines():
        m = re.match(r"^\s*(\S+)\s*\|\s*(KEEP|FIX)\s*\|\s*([^|]*)\|\s*(.*)$", ln)
        if m:
            w, v, target, reason = m.groups()
            out[w.strip()] = (v.strip(), target.strip(), reason.strip())
    return out


def review_suggestion(word, engine, target, outside, gold, pinned_words,
                      family_gold, source="GEMINI"):
    """Second-opinion review of any proposed fix (owner OR Gemini).

    Returns (ok, reason, notes). Uses canonical tokens, Gold, and the word's
    own suffix family in Gold. Nothing here weakens valid_fix(); it can only
    reject a suggestion or attach a documenting note.
    """
    ok, why = valid_fix(word, engine, target, outside, gold, pinned_words)
    if source == "OWNER":
        # The owner may override the outside list, but not Gold or canonical
        # token rules. Re-run only the hard checks that do not require outside.
        if not target or target == engine or target == "-":
            return False, "no actual change", ""
        if word in gold and gold[word] != target:
            return False, "conflicts with Gold row", ""
        if any(tok not in INV.VALID for tok in target.split()):
            return False, "non-canonical target token", ""
        ok, why = True, "owner ruling (outside list not required)"
    if not ok:
        return False, why, ""
    notes = []
    fam = family_gold.get(word[-2:], [])
    if fam:
        tdiff = [i for i, (a, b) in enumerate(zip(engine.split(), target.split()))
                 if a != b]
        if tdiff:
            pos = tdiff[0]
            vals = Counter(p.split()[pos] for p in fam if len(p.split()) > pos)
            if vals:
                top, n = vals.most_common(1)[0]
                notes.append("Gold family -%s: %s (%d/%d); target uses %s" %
                             (word[-2:], top, n, len(fam),
                              target.split()[pos]))
    # Hard Gold-family check for final-schwa flips. A run of 27 Gemini fixes
    # once dropped the final schwa in दत्तात्रेय/दत्तात्रय/दण्डसजाय/डिम्बाशय
    # and added it in तारापुञ्ज, all against Gold and the engine's own family.
    # Gold rows are authoritative, so a strong family pattern blocks the fix.
    flip = gold_final_schwa_flip(engine, target, word, family_gold)
    if flip:
        return False, flip, ""
    return True, why, " | ".join(notes)


def gold_final_schwa_flip(engine, target, word, family_gold):
    """Reject a final 'a' add/drop that contradicts the word's Gold family."""
    e, t = engine.split(), target.split()
    if not e or not t:
        return None
    if (e[-1] == "a") == (t[-1] == "a"):
        return None                      # not a final-schwa change
    fam = family_gold.get(word[-2:], [])
    if not fam:
        return None
    with_a = sum(1 for p in fam if p.split() and p.split()[-1] == "a")
    frac = with_a / float(len(fam))
    if frac >= 0.8:
        want = True
    elif frac <= 0.2:
        want = False
    else:
        return None                      # mixed family; do not decide
    if (t[-1] == "a") != want:
        return ("Gold family -%s: %d/%d end in 'a'; target %s it -- "
                "needs owner review" %
                (word[-2:], with_a, len(fam),
                 "drops" if e[-1] == "a" else "adds"))
    return None


def build_family_gold(gold_rows):
    fam = {}
    for w, phones in gold_rows.items():
        if len(w) >= 2:
            fam.setdefault(w[-2:], []).append(phones)
    return fam


def rule_candidates(accepted, family_gold):
    """Log families where several fixes share one pattern -> prefer a rule."""
    by_suffix = {}
    for w, t in accepted:
        if len(w) >= 2:
            by_suffix.setdefault(w[-2:], []).append((w, t))
    out = []
    for suf, items in sorted(by_suffix.items(), key=lambda kv: -len(kv[1])):
        if len(items) >= 3:
            out.append("- %s: %d fixes (%s); %d Gold family rows -- rule candidate" %
                       (suf, len(items), ", ".join(w for w, _ in items[:6]),
                        len(family_gold.get(suf, []))))
    return out


def valid_fix(word, engine, target, outside, gold, pinned_words):
    """Hard checks; anything uncertain is left for the user."""
    if not target or target == engine or target == "-":
        return False, "no actual change"
    if target != outside:
        return False, "Gemini target differs from outside; needs owner review"
    if word in gold or word in pinned_words:
        return False, "Gold or pinned word"
    e, t = engine.split(), target.split()
    if not t or any(tok not in INV.VALID for tok in t):
        return False, "non-canonical target token"
    if abs(len(t) - len(e)) > 1:
        return False, "too large a change"
    # Reject near-identical targets with a confused reason.
    if len(e) == len(t) and sum(1 for a, b in zip(e, t) if a != b) == 1:
        a = next((a, b) for a, b in zip(e, t) if a != b)
        if a[0] in ("b", "w") and a[1] in ("b", "w"):
            return False, "b/w swap needs owner review"
        if a[0] == "a" and a[1] != "a":
            return False, "final/medial schwa needs owner review"
    return True, "validated"


async def gemini_review(items, tag):
    await B.new_chat()
    before = await B.response_count()
    sent = await B.type_and_send(prompt_for(items))
    text = await B.read_response(wait_seconds=240, before_count=before)
    return text, sent


def main():
    raise SystemExit(
        "Legacy Gemini/queue-only mutation runner is disabled. Use "
        "tools/forever_loop.py for the guarded canonical automation.")
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=int, default=120)
    ap.add_argument("--source", choices=("corpus", "google"), default="corpus")
    ap.add_argument("--words", help="custom word list (newline or word\\tfreq TSV)")
    args = ap.parse_args()
    deadline = time.time() + args.minutes * 60
    gold_map = {}
    with io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8") as fh:
        fh.readline()
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 3:
                gold_map[p[1]] = p[2]
    gold = set(gold_map)
    family_gold = build_family_gold(gold_map)
    # simple pinned set: exact words appearing as quoted tokens in tests
    pinned = set()
    tests = os.path.join(ROOT, "tests")
    for f in os.listdir(tests):
        if f.endswith(".py"):
            s = io.open(os.path.join(tests, f), encoding="utf-8", errors="replace").read()
            pinned.update(m.group(1) for m in re.finditer(r"['\"]([^'\"\n]+)['\"]", s))
    # Fresh queue each run (Gemini removed; strict self-review only).
    io.open(os.path.join(LOOP, "REVIEW_QUEUE.txt"), "w",
            encoding="utf-8", newline="\n").close()
    log("=== queue-building loop started %s (%d min); Gemini REMOVED ===" %
        (RUN_ID, args.minutes))
    n = 0
    while time.time() < deadline:
        n += 1
        tag = "GM%s_%03d" % (RUN_ID, n)
        log("batch %d tag=%s" % (n, tag))
        cmd = [sys.executable, os.path.join(ROOT, "tools", "judge_batch.py"),
               "--batch", tag, "--limit", "200", "--source", args.source]
        if args.words:
            cmd += ["--words", args.words]
        r = run(cmd)
        if r.returncode != 0:
            log("STOP: judge failed"); break
        prefs = {}
        for ln in io.open(os.path.join(LOOP, "BATCH_%s_review.tsv" % tag), encoding="utf-8"):
            q = ln.rstrip("\n").split("\t")
            if len(q) > 10 and q[0] != "rank":
                prefs[q[1]] = q
        # refresh verdicts via the loop's judge logic without applying fixes
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import overnight_loop as O
        unsure, unverified = [], 0
        for q in prefs.values():
            w, eng, ext = q[1], q[3], q[6]
            if not ext:
                unverified += 1
                # Still queue it: strict review uses Gold, Gold family and our
                # own knowledge; the outside list is only a hint.
                q[8], q[10] = "UNSURE", "no outside reference; review by Gold/own knowledge"
                unsure.append((w, eng, ext))
            elif ext == eng:
                q[8], q[10] = "OK", "outside agrees"
            elif w in gold or O.pinned(w):
                q[8], q[10] = "DISPUTED", "Gold or exact pin"
            elif O.convention(w, eng, ext):
                q[8], q[10] = "DISPUTED", "narrow convention"
            elif O.ambiguous(w, eng, ext):
                q[8], q[10] = "UNSURE", "ambiguous"
                unsure.append((w, eng, ext))
            else:
                q[8], q[10] = "UNSURE", "uncategorised"
                unsure.append((w, eng, ext))
        p = os.path.join(LOOP, "BATCH_%s_review.tsv" % tag)
        with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
            for q in prefs.values():
                fh.write("\t".join(q) + "\n")
        counts = Counter(q[8] for q in prefs.values())
        log("verdicts: %s" % dict(counts))
        if not prefs:
            log("STOP: word pool exhausted")
            break
        # A single unreferenced word must NOT stop the whole run. Skip it;
        # judge_batch fills unreferenced slots only when referenced words run
        # short. Keep going until the pool is genuinely empty.
        if unverified:
            log("%d words have no outside reference (queued for Gold/own-knowledge review)" % unverified)
        accepted, rejected = [], []
        if unsure:
            # Gemini has been removed from this loop. An outside word list is
            # not truth, and past Gemini FIXes needed owner reverts. Every
            # UNSURE word is queued for strict human/self review instead;
            # nothing is auto-applied from the outside list alone.
            qp = os.path.join(LOOP, "REVIEW_QUEUE.txt")
            with io.open(qp, "a", encoding="utf-8", newline="\n") as fh:
                for w, eng, ext in unsure:
                    fh.write("%s | %s | %s\n" % (w, eng, ext))
            for w, eng, ext in unsure:
                prefs[w][8], prefs[w][10] = "UNSURE", \
                    "queued for strict self-review (Gemini removed)"
            with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
                for q in prefs.values():
                    fh.write("\t".join(q) + "\n")
            log("queued %d UNSURE words for strict self-review" % len(unsure))
        # persist judgements
        with io.open(JUDGEMENTS, "a", encoding="utf-8", newline="\n") as fh:
            for q in prefs.values():
                fh.write("%s\t%s\t0\t%s\t%s\t%s\t%s\n" %
                         (q[1], tag, q[3], q[8], q[9], q[10]))
        if not accepted:
            log("no fixes applied - skipping gate (queue-only batch)")
            continue
        old_count = census_count()
        backup = LEX + ".gemini_%s.bak" % tag
        shutil.copy2(LEX, backup)
        new_count = old_count
        if accepted:
            tf = os.path.join(LOOP, "%s_targets.tsv" % tag)
            with io.open(tf, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("Word\tTarget_Phones\n")
                for w, t in accepted:
                    fh.write("%s\t%s\n" % (w, t))
            run([sys.executable, os.path.join(ROOT, "tools", "apply_oov_attemptB.py"),
                 "--targets", tf, "--batch", "gemini_%s" % tag])
            new_count = census_count()
            set_census(old_count, new_count)
        else:
            os.remove(backup)
        snap = os.path.join(LOOP, "BATCH_%s_after.tsv" % tag)
        run([sys.executable, os.path.join(ROOT, "tools", "snapshot_outputs.py"), snap])

        def load(path):
            d = {}
            for ln in io.open(path, encoding="utf-8"):
                q = ln.rstrip("\n").split("\t")
                if len(q) == 4:
                    d[(q[0], q[1])] = q[2]
            return d
        base = load(os.path.join(LOOP, "BASE.tsv"))
        after = load(snap)
        changed = sorted(set(k[1] for k in base if base[k] != after.get(k)))
        af = os.path.join(LOOP, "BATCH_%s_allowed.tsv" % tag)
        with io.open(af, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("# gemini batch %s\n" % tag)
            for w in changed:
                fh.write(w + "\n")
        gate = run([sys.executable, os.path.join(ROOT, "tools", "run_batch_regression.py"), tag])
        if "GATE: ACCEPT" not in (gate.stdout or ""):
            shutil.copy2(backup, LEX)
            set_census(new_count, old_count)
            log("STOP: gate REJECT - batch reverted")
            log((gate.stdout or "")[-1200:])
            break
        log("gate ACCEPT; applied=%d; census %d->%d" %
            (len(accepted), old_count, new_count))
    log("=== loop ended %s ===" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
