# -*- coding: utf-8 -*-
"""Autonomous garbage collection: append artifacts to the suppression list AND
purge them from the live queues in one step.

Input: a TSV of `word<TAB>reason` (one per line; '#' comments allowed).
The words are appended to audit/oov_suppressed_artifacts.txt under a dated
section header, then removed from both queues via the same logic as
tools/purge_queue_words.py (timestamped .bak each).

Usage:
    python tools/autosuppress.py --file audit/zt_discards.tsv [--dry-run]
"""
import argparse, io, os, shutil, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8")

SUPP = os.path.join(ROOT, "audit", "oov_suppressed_artifacts.txt")
QUEUES = [
    os.path.join(ROOT, "audit", "oov_pending_batch.tsv"),
    os.path.join(ROOT, "audit", "oov_pending_batch.tsv.overflow.tsv"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--section", default="Zero-Touch autonomous GC %s"
                    % time.strftime("%Y-%m-%d"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    pairs = []
    with io.open(args.file, encoding="utf-8-sig") as fh:
        for ln in fh:
            ln = ln.rstrip("\n")
            if not ln.strip() or ln.startswith("#"):
                continue
            p = ln.split("\t")
            w = p[0].strip()
            r = p[1].strip() if len(p) > 1 else "autonomous GC"
            if w:
                pairs.append((w, r))

    existing = set()
    with io.open(SUPP, encoding="utf-8-sig") as fh:
        for ln in fh:
            s = ln.split("#", 1)[0].strip()
            if s:
                existing.add(s.split()[0])

    new = [(w, r) for w, r in pairs if w not in existing]
    print("input        : %d" % len(pairs))
    print("already supp : %d" % (len(pairs) - len(new)))
    print("to append    : %d" % len(new))
    for w, r in new:
        print("    + %-20s %s" % (w, r))

    if args.dry_run or not new:
        return

    with io.open(SUPP, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n# --- %s ----------------------\n" % args.section)
        for w, r in new:
            fh.write("%s\t# %s\n" % (w, r))
    print("appended     : %s" % os.path.relpath(SUPP, ROOT))

    words = set(w for w, _ in pairs)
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
            if ln.split("\t")[0] in words:
                removed.append(ln.split("\t")[0])
                continue
            out.append(ln)
        if not removed:
            continue
        shutil.copy2(path, path + ".pre_autosupp_%s.bak" % stamp)
        with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(out) + "\n")
        print("purged       : %s  (%d)  %s"
              % (os.path.relpath(path, ROOT), len(removed), removed))


if __name__ == "__main__":
    main()
