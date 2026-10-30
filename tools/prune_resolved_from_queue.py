# -*- coding: utf-8 -*-
"""Queue hygiene: prune already-RESOLVED words from the persistent OOV queues.

A word is "resolved" once it appears in the authoritative Gold Standard or in
`nspc/data/verified_lexicon.tsv`. The queues are built by the flagger against a
corpus snapshot, so after an ingestion batch the just-resolved words linger in
them — they then occupy slots in the "next 100" and show up as
`ALREADY-IN-LEXICON` in every subsequent payload.

This tool removes every resolved row from:
    audit/oov_pending_batch.tsv
    audit/oov_pending_batch.tsv.overflow.tsv
with a timestamped .bak for each file that changes. The header/comment lines are
preserved. Read-only w.r.t. the engine, Gold, and lexicon.

Usage:
    python tools/prune_resolved_from_queue.py [--dry-run]
"""
import argparse
import io
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8")

QUEUES = [
    os.path.join(ROOT, "audit", "oov_pending_batch.tsv"),
    os.path.join(ROOT, "audit", "oov_pending_batch.tsv.overflow.tsv"),
]
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")


def resolved_set():
    s = set()
    with io.open(LEX, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            s.add(ln.split("\t")[0])
    with io.open(GOLD, encoding="utf-8-sig") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) > 1:
                s.add(p[1])
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    res = resolved_set()
    print("resolved universe : %d words (Gold + lexicon)" % len(res))

    stamp = time.strftime("%Y%m%d_%H%M%S")
    for path in QUEUES:
        if not os.path.exists(path):
            print("skip (missing): %s" % os.path.relpath(path, ROOT))
            continue
        lines = io.open(path, encoding="utf-8").read().splitlines()
        out, removed = [], []
        for i, ln in enumerate(lines):
            if i == 0 or not ln.strip() or ln.startswith("#"):
                out.append(ln)
                continue
            w = ln.split("\t")[0]
            if w in res:
                removed.append(w)
                continue
            out.append(ln)
        print("%s" % os.path.relpath(path, ROOT))
        print("    rows  : %d -> %d" % (
            len([l for l in lines if l.strip() and not l.startswith("#")]),
            len([l for l in out if l.strip() and not l.startswith("#")])))
        print("    pruned: %d" % len(removed))
        if args.dry_run or not removed:
            continue
        bak = path + ".pre_resolvedprune_%s.bak" % stamp
        shutil.copy2(path, bak)
        with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(out) + "\n")
        print("    backup: %s" % os.path.basename(bak))


if __name__ == "__main__":
    main()
