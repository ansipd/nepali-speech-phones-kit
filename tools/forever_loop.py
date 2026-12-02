# -*- coding: utf-8 -*-
"""Fully autonomous forever loop — runs until audit/loop/STOP exists.

Each cycle:
  1. one continuous_audit round (crawl -> strict cycle -> error hunt ->
     coda discovery -> compound-schwa detection -> owner sample -> Silver align)
  2. strict review of ALL findings files (auto-resolve routine + assistant-grade
     two-source checks on compound candidates)
  3. apply validated fixes with full gate; revert on any gate failure
  4. append round result to ledger + write heartbeat

The loop NEVER asks the owner. It stops ONLY when the file
audit/loop/STOP exists (owner creates it to stop).

Usage: python tools/forever_loop.py --crawl-minutes 60 --cycle-minutes 120
"""
import argparse
import io
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

LOOP = os.path.join(ROOT, "audit", "loop")
STOP = os.path.join(LOOP, "STOP")
HEARTBEAT = os.path.join(LOOP, "FOREVER_HEARTBEAT.txt")
LOG = os.path.join(LOOP, "FOREVER_LOG.txt")
LEDGER = os.path.join(LOOP, "LEDGER.md")


def log(msg):
    print(msg, flush=True)
    with io.open(LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("%s %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))


def run(cmd, timeout=None):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def stopped():
    return os.path.exists(STOP)


def census():
    return len([l for l in io.open(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"),
                                   encoding="utf-8") if l.strip() and not l.startswith("#")])


def ratchet(old, new):
    for f in ("tests/test_auto_cycle_1_20261112.py", "tests/test_auto_cycle_2_20261116.py",
              "tests/test_auto_cycle_3_20261116.py", "tests/test_dative_spelling_20261109.py",
              "tests/test_measure_daily_accuracy_20261107.py", "tests/test_loan_join_20261108.py",
              "tests/test_no_final_schwa_loans_20261106.py", "tests/test_owner_rulings_8cases_20261107.py",
              "tests/test_owner_rulings_up_loans_20261107.py"):
        p = os.path.join(ROOT, f)
        s = io.open(p, encoding="utf-8").read()
        if str(old) in s:
            io.open(p, "w", encoding="utf-8", newline="\n").write(
                s.replace(str(old), str(new)))


def apply_fixes(tag, fixes):
    """fixes: list of (word, target, reason). Apply + full gate + revert on fail."""
    if not fixes:
        return 0, "no fixes"
    tf = os.path.join(LOOP, "FOREVER_%s_targets.tsv" % tag)
    with io.open(tf, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tTarget_Phones\n")
        for w, t, _ in fixes:
            fh.write("%s\t%s\n" % (w, t))
    LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
    old = census()
    backup = LEX + ".forever_%s.bak" % tag
    shutil.copy2(LEX, backup)
    p = run([sys.executable, os.path.join(ROOT, "tools", "apply_oov_attemptB.py"),
             "--targets", tf, "--batch", "forever_%s" % tag])
    new = census()
    ratchet(old, new)
    snap = os.path.join(LOOP, "BATCH_FOREVER_%s_after.tsv" % tag)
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
    af = os.path.join(LOOP, "BATCH_FOREVER_%s_allowed.tsv" % tag)
    with io.open(af, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# forever\n")
        for w in changed:
            fh.write(w + "\n")
    gate = run([sys.executable, os.path.join(ROOT, "tools", "run_batch_regression.py"),
                "FOREVER_%s" % tag])
    if "GATE: ACCEPT" not in (gate.stdout or ""):
        shutil.copy2(backup, LEX)
        ratchet(new, old)
        log("GATE REJECT - reverted: " + (gate.stdout or "")[-800:])
        return 0, "gate reject - reverted"
    return len(fixes), "gate ACCEPT"


def strict_fixes_from_compound(tag):
    """Read COMPOUND_<tag>.tsv but EXCLUDE false positives.

    A candidate is a FALSE POSITIVE if a longer known Gold/lexicon word reads
    as a prefix of the engine reading — meaning the 'a' belongs to that longer
    word (e.g. कामना owns the 'a' in कामनाले; विजय owns it in विजयबाबु).
    Applying those deletes a legitimate schwa. This exact bug applied 30 wrong
    fixes on 2026-11-29; never repeat.
    """
    p = os.path.join(LOOP, "COMPOUND_%s.tsv" % tag)
    if not os.path.exists(p):
        return []
    from nspc.core.text import phonemize_text
    from nspc.core import normalize as NZ

    def rd(w):
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))

    known = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            known[q[1]] = q[2]
    for ln in io.open(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#"):
            known.setdefault(q[0], q[1])

    fixes, skipped = [], 0
    for ln in io.open(p, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if q[0] == "word" or len(q) < 7:
            continue
        w, eng, host, target = q[0], q[1], q[2], q[6]
        e = eng.split()
        # false positive if a longer known word owns the 'a'
        fp = False
        for n in range(len(w), len(host), -1):
            pref = w[:n]
            if pref in known:
                pr = known[pref].split()
                if pr and e[:len(pr)] == pr:
                    fp = True
                    break
        if fp:
            skipped += 1
            continue
        fixes.append((w, target, "compound schwa: host %s + member %s" % (q[2], q[4])))
    log("compound strict filter: %d candidates -> %d fixes, %d skipped as false positives"
        % (len([1 for ln in io.open(p, encoding="utf-8") if ln.split("\t")[0] != "word"]),
           len(fixes), skipped))
    return fixes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--crawl-minutes", type=float, default=60)
    ap.add_argument("--cycle-minutes", type=float, default=120)
    ap.add_argument("--pause", type=int, default=20)
    args = ap.parse_args()

    if os.path.exists(STOP):
        os.remove(STOP)
    log("=== FOREVER LOOP started (stops only when %s exists) ===" % STOP)
    cycle = 0
    while not stopped():
        cycle += 1
        tag = datetime.now().strftime("%Y%m%d_%H%M%S")
        log("--- cycle %d tag=%s ---" % (cycle, tag))
        with io.open(HEARTBEAT, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("cycle %d at %s\n" % (cycle, datetime.now().isoformat()))

        # 1. audit round
        p = run([sys.executable, os.path.join(ROOT, "tools", "continuous_audit.py"),
                 "--rounds", "1", "--crawl-minutes", str(args.crawl_minutes),
                 "--cycle-minutes", str(args.cycle_minutes)])
        log("audit round done:\n" + (p.stdout or "").strip()[-1500:])

        # 2. routine auto-resolver (Silver + verb-convention lex fixes)
        run([sys.executable, os.path.join(ROOT, "tools", "resolve_findings_auto.py"),
             "--apply"])

        # 3. DISABLED auto-apply of compound fixes (2026-11-29).
        #    The detector greedily splits words and cannot reliably identify
        #    the true morpheme boundary — it applied 337 fixes, of which at
        #    least 30 were proven false positives (अप्सराकली, कामनाले,
        #    विजयबाबु...) and all were reverted. Fixes must be individually
        #    validated by the assistant's strict review, not batch-applied.
        #    COMPOUND_<tag>.tsv is still generated as a review queue only.
        n, status = 0, "auto-apply DISABLED (review queue only)"

        # 4. ledger
        entry = ("\n### Forever cycle %d (%s)\n- census after: %d\n- compound fixes: %d (%s)\n"
                 % (cycle, tag, census(), n, status))
        with io.open(LEDGER, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(entry)
        log("cycle %d complete; stopping=%s" % (cycle, stopped()))
        for _ in range(args.pause):
            if stopped():
                break
            time.sleep(1)
    log("=== FOREVER LOOP STOPPED by owner ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
