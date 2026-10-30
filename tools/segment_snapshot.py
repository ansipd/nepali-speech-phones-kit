# -*- coding: utf-8 -*-
"""
tools/segment_snapshot.py
=========================
WS-G prerequisite (audit/ENGINE_GAP_PLAN_2026-09-15.md): a CHARACTERIZATION
SNAPSHOT for the `segment()` refactor. Captures the exact token output for
every Gold word in all three eval modes, so a refactor can be accepted only if
it is byte-identical.

Usage:
    python tools/segment_snapshot.py BEFORE   # capture the baseline
    python tools/segment_snapshot.py AFTER    # diff against BEFORE
"""
import csv
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

TAG = sys.argv[1].upper() if len(sys.argv) > 1 else "SNAP"
OUT = os.path.join(ROOT, "audit", "segment_snapshot_%s.txt" % TAG)
BEFORE = os.path.join(ROOT, "audit", "segment_snapshot_BEFORE.txt")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
MODES = ("NORMAL", "NO_GOLD_DERIVED", "RULE_GENERALIZATION")


def main():
    from nspc.core import lexicon as L
    lx = L.Lexicon()
    words = [r["word"] for r in csv.DictReader(open(GOLD, encoding="utf-8"),
                                               delimiter="\t")]
    snap = {}
    for w in words:
        for m in MODES:
            toks = lx.process(w, eval_mode=m)[0]
            snap["%s|%s" % (w, m)] = " ".join(toks)

    lines = ["%s\t%s" % (k, snap[k]) for k in sorted(snap)]
    body = "\n".join(lines)
    sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(body + "\n")
    print("tag=%s rows=%d sha256=%s" % (TAG, len(snap), sha))

    if TAG == "AFTER":
        before = dict(l.split("\t", 1) for l in
                      io.open(BEFORE, encoding="utf-8").read().splitlines())
        diffs = [(k, before.get(k), snap[k]) for k in snap
                 if before.get(k) != snap[k]]
        missing = [k for k in before if k not in snap]
        print("diffs=%d missing=%d" % (len(diffs), len(missing)))
        for k, b, a in diffs[:20]:
            print("  %s\n    before=%r\n    after =%r" % (k, b, a))
        if not diffs and not missing:
            print("IDENTICAL — refactor is behaviour-preserving.")


if __name__ == "__main__":
    main()
