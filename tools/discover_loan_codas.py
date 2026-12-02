# -*- coding: utf-8 -*-
"""Discover NEW English loan codas (dead-C + स) from error-hunt findings.

When the strict cycle / error hunter repeatedly flags words ending in a
dead-consonant + स coda that the engine reads with a final schwa, this tool
proposes adding that coda to _LOAN_S_CODAS. It screens against Gold (no Gold
word with that coda keeps final schwa) before proposing — so native words like
नबस/रासस (which keep final a) are never added.

Also scans the governed lexicon for words ending in a dead-C + स coda whose
reading drops final schwa, to confirm the pattern is established.

Usage:
  python tools/discover_loan_codas.py [--findings <glob>] [--apply]
"""
import argparse
import glob
import io
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text          # noqa: E402
from nspc.core import normalize as N               # noqa: E402

DEV = re.compile(r"^[\u0900-\u097f]+$")
VIRAMA = "\u094d"


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def load_gold():
    gold = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            gold[q[1]] = q[2]
    return gold


def coda_of(w):
    """Return a dead-consonant + स coda at word end (e.g. ड्स, ङ्स), or None."""
    if len(w) >= 3 and w[-1] == "स" and w[-2] == VIRAMA:
        return w[-3] + VIRAMA + w[-1]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--findings", default="audit/loop/ERROR_HUNT_*.tsv")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    gold = load_gold()
    # scan all findings for -स words where engine keeps final a.
    # FIX 2026-11-30: count DISTINCT WORDS, not occurrences. A garbage token
    # (लडर््स) was flagged in 7 different rounds and counted as 7 findings,
    # producing a bogus "PROPOSE ््स" even though only one (garbage) word
    # supported it. One token repeated is not two independent sources.
    distinct = {}
    for f in glob.glob(os.path.join(ROOT, args.findings)):
        for ln in io.open(f, encoding="utf-8"):
            q = ln.rstrip("\n").split("\t")
            if len(q) < 3 or q[0] == "word":
                continue
            w, kind, engine = q[0], q[1], q[2]
            if "स" not in w:
                continue
            coda = coda_of(w)
            if coda and engine.split() and engine.split()[-1] == "a":
                distinct.setdefault(coda, set()).add(w)
    candidates = Counter({c: len(ws) for c, ws in distinct.items()})

    # also scan governed lexicon for established codas
    lex_codas = Counter()
    for ln in io.open(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) < 2 or not q[0].startswith("#"):
            c = coda_of(q[0]) if len(q) >= 2 else None
            if c and q[1].split() and q[1].split()[-1] != "a":
                lex_codas[c] += 1

    existing = set(N._LOAN_S_CODAS)
    print("existing codas:", [c.replace(VIRAMA, "्") for c in existing])
    print("findings codas (engine keeps a):",
          {c.replace(VIRAMA, "्"): n for c, n in candidates.items()})
    print("lexicon codas (drop a):",
          {c.replace(VIRAMA, "्"): n for c, n in lex_codas.items()})

    proposed = []
    for c, n in candidates.items():
        if c in existing:
            continue
        # Gold screen: no Gold word with this coda may keep final schwa
        gold_keep = [w for w, p in gold.items()
                     if w.endswith(c) and p.split() and p.split()[-1] == "a"]
        if gold_keep:
            print("SKIP %s: Gold keeps final a in %s" % (c.replace(VIRAMA, "्"), gold_keep[:5]))
            continue
        if n >= 2 or (c in lex_codas and lex_codas[c] >= 1):
            proposed.append(c)
            print("PROPOSE %s (findings=%d, lexicon=%d)" %
                  (c.replace(VIRAMA, "्"), n, lex_codas.get(c, 0)))

    if proposed and args.apply:
        path = os.path.join(ROOT, "nspc", "core", "normalize.py")
        s = io.open(path, encoding="utf-8").read()
        # insert new codas before the closing paren of _LOAN_S_CODAS
        marker = "_LOAN_S_CODAS = (RS_SUFFIX, NS_SUFFIX, MS_SUFFIX,\n                 DS_SUFFIX, NGS_SUFFIX, TS_SUFFIX, KS_SUFFIX, LS_SUFFIX)"
        if marker in s:
            lines = ["                 %s,  # auto-discovered (owner: evolve loan codas)" % c
                     for c in proposed]
            s = s.replace(marker, marker[:-1] + ",\n" + "\n".join(lines) + ")")
            io.open(path, "w", encoding="utf-8", newline="\n").write(s)
            print("APPLIED", [c.replace(VIRAMA, "्") for c in proposed])
        else:
            print("marker not found; manual edit required")
    return 0


if __name__ == "__main__":
    sys.exit(main())
