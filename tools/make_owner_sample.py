# -*- coding: utf-8 -*-
"""Build a per-cycle owner review sample of PASSED words.

Two sources:
  A) random passed words (false-negative check)
  B) medial-schwa detector findings (the known blind spot), capped
Writes a TSV for owner review. Nothing auto-applied from it.
"""
import argparse
import io
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text     # noqa: E402
from tools import corrupt_words as _corrupt     # noqa: E402


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", required=True)
    ap.add_argument("--medial", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--random", type=int, default=20)
    ap.add_argument("--medial-n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    words = [ln.strip().split("\t")[0] for ln in io.open(args.pool, encoding="utf-8")
             if ln.strip() and not ln.startswith("#")]
    # Owner-ruled corrupt words are not lexical items: keep them out of the
    # sample even if a caller passes an unfiltered pool.
    _bad = _corrupt.load()
    words = [w for w in words if w not in _bad]
    random.seed(args.seed or 20261129)
    rnd = random.sample(words, min(args.random, len(words)))

    medial = []
    if args.medial and os.path.exists(os.path.join(ROOT, args.medial)):
        for ln in io.open(os.path.join(ROOT, args.medial), encoding="utf-8"):
            q = ln.rstrip("\n").split("\t")
            if q[0] != "word" and len(q) >= 2:
                medial.append((q[0], q[3] if len(q) > 3 else ""))
        medial = medial[:args.medial_n]

    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("source\tword\tengine\thost_if_medial\n")
        for w in rnd:
            fh.write("random\t%s\t%s\t\n" % (w, rd(w)))
        for w, host in medial:
            fh.write("medial\t%s\t%s\t%s\n" % (w, rd(w), host))
    print("owner sample:", len(rnd), "random +", len(medial), "medial ->", out)


if __name__ == "__main__":
    main()
