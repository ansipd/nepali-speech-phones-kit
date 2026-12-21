# -*- coding: utf-8 -*-
"""Where is this word? One-command status across every tier.

Usage:
  python tools\\word_status.py तर्ज [more words...]
  python tools\\word_status.py --table audit\\loop\\SOME.tsv   # first column

For each word it prints Gold, governed lexicon, owner registry, corrupt
registry, Silver, and the engine's current reading.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def rows(path):
    out = []
    if not os.path.exists(path):
        return out
    for ln in io.open(path, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if ln.strip() and q and not q[0].startswith("#"):
            out.append(q)
    return out


def load():
    gold = {}
    for q in rows(os.path.join(ROOT, "data", "gold", "gold.tsv"))[1:]:
        if len(q) >= 3:
            gold[q[1]] = q[2]
    lex = {}
    for q in rows(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")):
        if len(q) >= 2:
            lex.setdefault(q[0], (q[1], q[5] if len(q) > 5 else ""))
    reg = {}
    for q in rows(os.path.join(ROOT, "data", "verified", "owner_rulings.tsv"))[1:]:
        if len(q) >= 4:
            reg[q[0]] = q
    corrupt = {}
    for q in rows(os.path.join(ROOT, "audit", "loop", "CORRUPT_WORDS.tsv"))[1:]:
        corrupt[q[0]] = q[1] if len(q) > 1 else ""
    silver = {}
    for q in rows(os.path.join(ROOT, "data", "gold", "Google Gold.tsv"))[1:]:
        if len(q) >= 2:
            silver.setdefault(q[0], q[1])
    return gold, lex, reg, corrupt, silver


def main():
    args = sys.argv[1:]
    words = args
    if args and args[0] == "--table":
        words = [ln.split("\t")[0] for ln in io.open(args[1], encoding="utf-8")
                 if ln.strip() and not ln.startswith("#")]
    if not words:
        print(__doc__)
        return
    gold, lex, reg, corrupt, silver = load()
    from nspc.core.text import phonemize_text
    for w in words:
        print("==", w)
        print("  gold   :", gold.get(w, "-"))
        if w in lex:
            print("  lexicon:", lex[w][0] or "(tag-only)", "| batch", lex[w][1])
        else:
            print("  lexicon: -")
        if w in reg:
            r = reg[w]
            print("  owner  :", r[2], "| store", r[3], "| date", r[5] or "?", "|", r[7])
        else:
            print("  owner  : -")
        if w in corrupt:
            print("  CORRUPT:", corrupt[w])
        print("  silver :", silver.get(w, "-"))
        try:
            eng = " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
        except Exception as exc:  # pragma: no cover
            eng = "ERROR %s" % exc
        print("  engine :", eng)


if __name__ == "__main__":
    main()
