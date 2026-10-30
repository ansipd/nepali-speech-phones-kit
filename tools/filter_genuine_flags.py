# -*- coding: utf-8 -*-
"""Separate GENUINE flagged words from tokenizer-layer ARTIFACTS in the OOV queues.

Owner directive 2026-09-25 (night): "only stop after producing 500 genuine/real
suspicious words." A padded count is not acceptable, so before the payload is
declared complete the queue is screened for tokens that are not real words at
all — malformed scrape/tokenizer output, not corpus vocabulary.

Two severity classes (deliberately conservative):

  HARD  — impossible in real Nepali text; a tokenizer/scrape defect.
          4+ identical characters in a row           (पर्र्र्र्दै)
          doubled anusvara / candrabindu / visarga   (कांंग्रेस)
          3+ consecutive virama (halant) signs
          3+ consecutive vowel signs

  SOFT  — report only, NEVER auto-removed: a doubled vowel sign is a REAL
          typographical error in real news text (e.g. बैैंकिङ, which the owner
          explicitly resolved in batch 13), so it is genuine material.

Read-only unless --purge-hard is given (then a timestamped .bak is written).

Usage:
    python tools/filter_genuine_flags.py [--purge-hard] [--show N]
"""
import argparse
import collections
import io
import os
import re
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8")

QUEUES = [
    os.path.join(ROOT, "audit", "oov_pending_batch.tsv"),
    os.path.join(ROOT, "audit", "oov_pending_batch.tsv.overflow.tsv"),
]

MATRAS = "\u093e\u093f\u0940\u0941\u0942\u0943\u0947\u0948\u094b\u094c"  # ा ि ी ु ू ृ े ै ो ौ
REPEAT4 = re.compile(r"(.)\1{3,}")
DOUBLED_SIGN = re.compile("[\u0901\u0902\u0903]{2,}")     # ँ ं ः
VIRAMA_RUN = re.compile("\u094d{3,}")                     # ्{3,}
MATRA_RUN = re.compile("[" + MATRAS + "]{3,}")
SOFT_MATRA = re.compile("([" + MATRAS + "])\\1")


def classify(w):
    if REPEAT4.search(w):
        return "HARD", "4+ identical chars"
    if DOUBLED_SIGN.search(w):
        return "HARD", "doubled anusvara/candrabindu/visarga"
    if VIRAMA_RUN.search(w):
        return "HARD", "3+ consecutive virama"
    if MATRA_RUN.search(w):
        return "HARD", "3+ consecutive vowel signs"
    if SOFT_MATRA.search(w):
        return "SOFT", "doubled vowel sign (real typo — keep)"
    return "OK", ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--purge-hard", action="store_true")
    ap.add_argument("--show", type=int, default=15)
    args = ap.parse_args()

    allw, seen = [], set()
    for q in QUEUES:
        if not os.path.exists(q):
            continue
        with io.open(q, encoding="utf-8") as fh:
            fh.readline()
            for ln in fh:
                if ln.strip():
                    w = ln.split("\t")[0]
                    if w not in seen:
                        seen.add(w)
                        allw.append(w)

    buckets = collections.defaultdict(list)
    for w in allw:
        cls, why = classify(w)
        buckets[cls].append((w, why))

    print("combined queue      : %d unique words" % len(allw))
    print("  GENUINE (OK)      : %d" % len(buckets["OK"]))
    print("  SOFT (keep)       : %d" % len(buckets["SOFT"]))
    print("  HARD (artifact)   : %d" % len(buckets["HARD"]))
    print()
    for cls in ("HARD", "SOFT"):
        if not buckets[cls]:
            continue
        print("--- %s ---" % cls)
        for w, why in buckets[cls][:args.show]:
            print("   %-24s %s" % (w, why))
        print()

    if not args.purge_hard:
        return

    hard = {w for w, _ in buckets["HARD"]}
    if not hard:
        print("nothing to purge.")
        return
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for path in QUEUES:
        if not os.path.exists(path):
            continue
        lines = io.open(path, encoding="utf-8").read().splitlines()
        out, removed = [], []
        for i, ln in enumerate(lines):
            if i == 0 or not ln.strip() or ln.startswith("#"):
                out.append(ln)
                continue
            w = ln.split("\t")[0]
            if w in hard:
                removed.append(w)
                continue
            out.append(ln)
        if not removed:
            continue
        bak = path + ".pre_genuinefilter_%s.bak" % stamp
        shutil.copy2(path, bak)
        with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(out) + "\n")
        print("%s: purged %d -> %s" % (os.path.relpath(path, ROOT), len(removed),
                                       os.path.basename(bak)))


if __name__ == "__main__":
    main()
