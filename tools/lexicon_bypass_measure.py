# -*- coding: utf-8 -*-
"""THE COUNTERFACTUAL — measure the RULE path over the whole lexicon population.

WHY THIS EXISTS
---------------
A Gold-union-corpus neutrality diff alone is a FALSE CLEAN for any change that
touches the rule path: governed lexicon rows MASK rule damage, because the
lexicon returns before the rules are consulted. So a change to `canonicalize()`
(or to `rules.py`) can silently rewrite the output of hundreds of lexicon rows
and the Gold+corpus diff will show nothing.

This tool removes the mask: for every lexicon row it pops the row's own entry,
runs the word through the rule-only path, and restores the entry. The result is
the engine's native (un-masked) reading of every word we claim to know.

Usage:
    python tools/lexicon_bypass_measure.py OUT.tsv

Then run it again after the edit and `diff` the two files. A change to a
canonicalisation rule must move ONLY the rows whose canonical form contains the
folded sequence. Any other movement is collateral damage -> reject the edit.

READ-ONLY: pops are restored in a `finally`, and `process()` is a read path, so
there is no cache to poison.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from nspc.core import normalize as _nz          # noqa: E402
from nspc.core import lexicon as _lex           # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def lexicon_words():
    out, seen = [], set()
    with io.open(LEX, encoding="utf-8-sig") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) < 2:
                continue
            w = p[0].strip()
            if w and w not in seen:
                seen.add(w)
                out.append(w)
    return out


def bypass(lx, word):
    """Rule-path phones for `word`: pop its own entry, process, restore."""
    s = _nz.canonicalize(word)
    saved = lx._entries.pop(s, None)
    try:
        toks, *_ = lx.process(word)
        return toks
    finally:
        if saved is not None:
            lx._entries[s] = saved


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    dest = sys.argv[1]
    lx = _lex.default()
    ws = lexicon_words()
    n_err = 0
    with io.open(dest, "w", encoding="utf-8", newline="\n") as fh:
        for w in ws:
            try:
                fh.write("%s\t%s\n" % (w, " ".join(bypass(lx, w))))
            except Exception as e:                      # noqa: BLE001
                n_err += 1
                fh.write("%s\tERROR:%s\n" % (w, e))
    print("wrote %s (%d lexicon words, %d errors)" % (dest, len(ws), n_err))
    return 0


if __name__ == "__main__":
    sys.exit(main())
