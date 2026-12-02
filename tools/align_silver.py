# -*- coding: utf-8 -*-
"""Align Silver (Google Gold.tsv) with authoritative sources.

Priority: Gold > owner-governed lexicon > engine rule output > existing Silver.
Only updates rows where a higher-authority source disagrees. Logs every change.
Never touches Gold or the lexicon — Silver is the only file edited.

Owner ruling 2026-11-26: as the cycle moves forward, keep Silver mapped to the
engine/Gold so the cross-check dataset stays consistent.

Usage:
  python tools/align_silver.py [--dry-run]
"""
import argparse
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text          # noqa: E402

SILVER = os.path.join(ROOT, "data", "gold", "Google Gold.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
LOG = os.path.join(ROOT, "audit", "loop", "SILVER_ALIGN_LOG.txt")


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def log(msg):
    print(msg, flush=True)
    with io.open(LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(msg + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    # authoritative sources
    gold = {}
    for ln in io.open(GOLD, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            gold[q[1]] = q[2]
    lex = {}
    for ln in io.open(LEX, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#"):
            lex.setdefault(q[0], q[1])

    lines = io.open(SILVER, encoding="utf-8").read().splitlines()
    out, changed = [], []
    for ln in lines:
        q = ln.split("\t")
        if len(q) >= 2:
            w = q[0]
            # 1. Gold is final authority
            if w in gold and q[1] != gold[w]:
                changed.append((w, q[1], gold[w], "Gold"))
                q[1] = gold[w]
            # 2. governed lexicon (owner/Gold-backed) overrides Silver,
            #    but never with an empty reading (some rows are malformed).
            elif w in lex and lex[w].strip() and q[1] != lex[w]:
                changed.append((w, q[1], lex[w], "lexicon"))
                q[1] = lex[w]
        out.append("\t".join(q))

    log("=== SILVER ALIGN %s: %d changes ===" %
        (sys.argv[0], len(changed)))
    src_counts = {}
    for w, old, new, src in changed:
        src_counts[src] = src_counts.get(src, 0) + 1
        log("  %-18s [%s] %s -> %s" % (w, src, old, new))
    log("sources: %s" % src_counts)

    if not args.dry_run and changed:
        shutil.copy2(SILVER, SILVER + ".align.bak")
        io.open(SILVER, "w", encoding="utf-8", newline="\n").write(
            "\n".join(out) + "\n")
        log("Silver written.")
    elif args.dry_run:
        log("dry-run: no write")
    return 0


if __name__ == "__main__":
    sys.exit(main())
