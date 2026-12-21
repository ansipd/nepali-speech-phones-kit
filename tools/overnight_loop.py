# -*- coding: utf-8 -*-
"""Conservative unattended batch loop for the daily-word audit.

Runs successive batches with a strict judge policy so it can be left alone
overnight. It NEVER edits Gold, rules, or tests' accuracy floors. It applies
only governed lexicon rows, and only when the evidence is unambiguous:

  * outside list agrees                          -> OK
  * word in Gold, or any pin/owner ruling        -> DISPUTED (no change)
  * difference is a documented convention         -> DISPUTED (no change)
  * otherwise, outside list differs with no pin   -> WRONG (lexicon row)

Every batch runs the full gate. A rejected gate restores the lexicon backup,
reverts the census, logs REJECT, and STOPS the loop.

Usage:
    python tools/overnight_loop.py --batches 12
"""
import argparse
import io
import os
from datetime import datetime
import re
import shutil
import subprocess
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
LOOP = os.path.join(ROOT, "audit", "loop")
JUDGEMENTS = os.path.join(ROOT, "audit", "daily_judgements.tsv")
CENSUS_FILES = (
    "tests/test_auto_cycle_1_20261112.py", "tests/test_auto_cycle_2_20261116.py",
    "tests/test_auto_cycle_3_20261116.py", "tests/test_dative_spelling_20261109.py",
    "tests/test_measure_daily_accuracy_20261107.py", "tests/test_loan_join_20261108.py",
    "tests/test_no_final_schwa_loans_20261106.py",
    "tests/test_owner_rulings_8cases_20261107.py",
    "tests/test_owner_rulings_up_loans_20261107.py",
)


def run(cmd):
    print("+ " + " ".join(cmd), flush=True)
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p


def load_gold():
    g = {}
    with io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8") as fh:
        fh.readline()
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 3:
                g[p[1]] = p[2]
    return g


def _build_pinned_words():
    """Exact standalone words that appear as quoted tokens in tests/docs.

    A naive substring search used to treat any word found anywhere in a long
    validated-text sentence as 'pinned'. That silently excluded 704 ordinary
    words. Here only an EXACT match against a quoted token counts.
    """
    out = set()
    quoted = re.compile(r"['\"]([^'\"\n]+)['\"]")
    docs = [os.path.join(ROOT, "AUDIT_2026-11-19.md"),
            os.path.join(ROOT, "SCHWA_AUDIT_2026-11-19.md"),
            os.path.join(ROOT, "REGRESSION_2026-11-19.md"),
            os.path.join(ROOT, "tools", "typo_guard.py")]
    tests = os.path.join(ROOT, "tests")
    docs += [os.path.join(tests, f) for f in os.listdir(tests) if f.endswith(".py")]
    for path in docs:
        if not os.path.isfile(path):
            continue
        try:
            s = io.open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        for m in quoted.finditer(s):
            token = m.group(1).strip()
            if token:
                out.add(token)
    return out


PINNED_WORDS = _build_pinned_words()


def pinned(word):
    """True only for an exact standalone pin (quoted token in a test/doc)."""
    return word in PINNED_WORDS


def convention(word, eng, ext):
    """Narrow, explicitly documented owner conventions only.

    Deliberately NOT suppressed any more: final-a drops, single-token
    deletions/insertions, or b/w swaps outside a known family. Those go to
    UNSURE for the owner rather than being silently labelled DISPUTED.
    """
    e, x = eng.split(), ext.split()
    # y-glide: removing the y from the engine reading yields the outside one.
    if [t for t in e if t != "y"] == x:
        return True
    # क्ष glide: a y after ch is owner-protected.
    if "ch" in e and "ch" in x and e.count("y") > x.count("y"):
        return True
    # -उन / -जय families keep final schwa (owner rulings).
    if word.endswith(("उन", "जय")) and x and e and x[-1] != "a" and e[-1] == "a":
        return True
    # Nepali verb endings -छ / -दैन / -एन / -एर keep the final schwa (owner
    # rulings 2026-11-20 and 2026-11-22). Narrow to those endings; the blanket
    # final-a filter is NOT restored. "ेन" is the matra spelling of -एन.
    if word.endswith(("छ", "दैन", "एन", "ेन", "एर", "ेर")) and e and x and \
            e[-1] == "a" and x[-1] != "a":
        return True
    # anusvara n<->m swap (owner ruling; Gold uses n for संस्कृति).
    if len(e) == len(x) and any(a in ("m", "n") and b in ("m", "n") and a != b
                               for a, b in zip(e, x)):
        return True
    # c/ch romanisation difference only.
    if len(e) == len(x) and all((a == b) or {a, b} == {"c", "ch"} for a, b in zip(e, x)):
        return True
    return False


def ambiguous(word, eng, ext):
    """Differences that need the owner's ear rather than an automatic verdict."""
    e, x = eng.split(), ext.split()
    if e and x and e[-1] == "a" and x[-1] != "a":
        return True                      # final schwa drop
    if len(e) != len(x):
        return True                      # medial schwa insertion/deletion
    if any(a in ("b", "w") and b in ("b", "w") and a != b for a, b in zip(e, x)):
        return True                      # /w/ vs /b/ outside a known family
    return False


def census_count():
    s = io.open(LEX, encoding="utf-8").read()
    return len([l for l in s.splitlines() if l.strip() and not l.startswith("#")])


def set_census(old, new):
    for f in CENSUS_FILES:
        p = os.path.join(ROOT, f)
        s = io.open(p, encoding="utf-8").read()
        if str(old) in s:
            io.open(p, "w", encoding="utf-8", newline="\n").write(
                s.replace(str(old), str(new)))


def main():
    raise SystemExit(
        "Legacy unattended mutation is disabled: use tools/autonomous_cycle.py "
        "(Google-independent anchors, guarded transactions and rollback). "
        "Historical analysis helpers remain importable for audit only.")
    ap = argparse.ArgumentParser()
    ap.add_argument("--batches", type=int, default=12)
    args = ap.parse_args()
    log = []
    gold = load_gold()
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    for n in range(1, args.batches + 1):
        # Unique IDs: review sheets are never overwritten, so audit history
        # survives across runs.
        tag = "ON%s_%03d" % (run_id, n)
        print("=== overnight batch %d ===" % n, flush=True)
        r = run([sys.executable, os.path.join(ROOT, "tools", "judge_batch.py"),
                 "--batch", tag, "--limit", "200"])
        if r.returncode != 0:
            log.append("%s REJECT: judge failed" % tag)
            break
        path = os.path.join(LOOP, "BATCH_%s_review.tsv" % tag)
        rows = [ln.rstrip("\n").split("\t") for ln in io.open(path, encoding="utf-8")]
        targets, verdicts = [], []
        for row in rows[1:]:
            word, eng, ext = row[1], row[3], row[6]
            ee, xx = eng.split(), ext.split()
            if not ext:
                v, why = "UNVERIFIED", "no outside-list entry; no independent reference"
            elif ext == eng:
                v, why = "OK", "outside agrees"
            elif word in gold:
                v, why = "DISPUTED", "Gold row (never changed)"
            elif pinned(word):
                v, why = "DISPUTED", "exact standalone pin in tests/docs"
            elif convention(word, eng, ext):
                v, why = "DISPUTED", "narrow documented convention"
            elif ambiguous(word, eng, ext):
                v, why = "UNSURE", "ambiguous disagreement (loan/schwa/bw) - owner review"
            elif len(ee) == len(xx) and sum(1 for a, b in zip(ee, xx) if a != b) == 1:
                v, why = "WRONG", "single non-protected token substitution"
                targets.append((word, ext))
            else:
                v, why = "UNSURE", "uncategorised disagreement - owner review"
            row[8], row[9], row[10] = v, ext if v == "WRONG" else "", why
            verdicts.append((word, eng, v, row[9], why))
        with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write("\t".join(row) + "\n")
        counts = Counter(v for _, _, v, _, _ in verdicts)
        print("verdicts:", dict(counts), flush=True)
        # judge_batch.py fills from referenced words first. UNVERIFIED means
        # it had to fall back to words with no outside entry: the referenced
        # pool is exhausted, so stop rather than waste a gated batch.
        if counts.get("UNVERIFIED", 0):
            msg = "%s STOP: referenced-word pool exhausted (%d UNVERIFIED)" % (
                tag, counts["UNVERIFIED"])
            log.append(msg)
            print(msg, flush=True)
            break

        old_count = census_count()
        backup = LEX + ".overnight_%s.bak" % tag
        shutil.copy2(LEX, backup)
        applied = 0
        new_count = old_count
        if targets:
            tf = os.path.join(LOOP, "%s_targets.tsv" % tag)
            with io.open(tf, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("Word\tTarget_Phones\n")
                for w, t in targets:
                    fh.write("%s\t%s\n" % (w, t))
            dr = run([sys.executable, os.path.join(ROOT, "tools", "apply_oov_attemptB.py"),
                      "--targets", tf, "--batch", "overnight_%s" % tag, "--dry-run"])
            ap = run([sys.executable, os.path.join(ROOT, "tools", "apply_oov_attemptB.py"),
                      "--targets", tf, "--batch", "overnight_%s" % tag])
            applied = len(targets)
            new_count = census_count()
            set_census(old_count, new_count)
        else:
            os.remove(backup)

        # allowed changes for the gate
        snap = os.path.join(LOOP, "BATCH_%s_after.tsv" % tag)
        run([sys.executable, os.path.join(ROOT, "tools", "snapshot_outputs.py"), snap])

        def load(p):
            d = {}
            for ln in io.open(p, encoding="utf-8"):
                q = ln.rstrip("\n").split("\t")
                if len(q) == 4:
                    d[(q[0], q[1])] = q[2]
            return d
        base = load(os.path.join(LOOP, "BASE.tsv"))
        after = load(snap)
        changed = sorted(set(k[1] for k in base if base[k] != after.get(k)))
        af = os.path.join(LOOP, "BATCH_%s_allowed.tsv" % tag)
        with io.open(af, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("# overnight autonomous batch %s\n" % tag)
            for w in changed:
                fh.write(w + "\n")

        gate = run([sys.executable, os.path.join(ROOT, "tools", "run_batch_regression.py"), tag])
        ok = "GATE: ACCEPT" in (gate.stdout or "")
        if not ok:
            shutil.copy2(backup, LEX)
            set_census(new_count, old_count)
            msg = "%s REJECT (applied=%d) - restored" % (tag, applied)
            log.append(msg)
            print(msg, flush=True)
            break
        # success: persist verdicts
        with io.open(JUDGEMENTS, "a", encoding="utf-8", newline="\n") as fh:
            for word, eng, v, corr, why in verdicts:
                fh.write("%s\t%s\t0\t%s\t%s\t%s\t%s\n" %
                         (word, tag, eng, v, corr, why))
        msg = "%s ACCEPT (applied=%d, %s)" % (tag, applied, dict(counts))
        log.append(msg)
        print(msg, flush=True)

    lp = os.path.join(LOOP, "OVERNIGHT_LOG.txt")
    with io.open(lp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(log) + "\n")
    print("overnight log:", lp, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
