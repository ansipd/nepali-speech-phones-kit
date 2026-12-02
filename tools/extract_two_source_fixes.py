# -*- coding: utf-8 -*-
"""Extract the SAFE two-source compound fixes for one round.

A word qualifies only when BOTH sides are independently known:
  - the longest known Gold/lexicon word H reads as an exact prefix of the
    engine reading,
  - the remaining member M is itself in Gold/lexicon with a reading exactly
    matching the engine tail,
  - the engine has exactly one extra 'a' at the join,
  - M begins with a consonant (else the 'a' is M's own onset),
  - target is canonical and the word is not already governed.

This excludes the अप्सराकली class (अप्सरा real but unreferenced -> split wrong).
NOTHING is applied — this writes a review-ready targets TSV.

Usage: python tools/extract_two_source_fixes.py --tag <tag> --out <targets.tsv>
"""
import argparse
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text     # noqa: E402
from nspc.core import inventory as INV        # noqa: E402

VOWELS = {"a", "a:", "i", "i:", "u", "u:", "e", "ai", "o", "au"}
LOOP = os.path.join(ROOT, "audit", "loop")

# Bounded English-loan suffixes. Gold has ZERO words with these shapes.
# -मेन्ट was added by owner ruling 2026-11-30: 5 governed rows wrongly kept
# the join schwa and were corrected; all other governed -मेन्ट words already
# dropped it (मुभमेन्ट, शिपमेन्ट, गार्मेन्ट...).
LOAN_SUFFIXES = {
    "बिल्डर्स": "b i l D a r s", "बिल्डर": "b i l D a r",
    "ल्डर्स": "l D a r s", "ल्डर": "l D a r",
    "वर्कर्स": "w a r k a r s", "वर्कर": "w a r k a r",
    "मेन्टस": "m e n T s", "मेन्ट": "m e n T",
    "टर्स": "T a r s", "डर्स": "D a r s",
}


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    gold, lex = {}, {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            gold[q[1]] = q[2]
    for ln in io.open(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#"):
            lex.setdefault(q[0], q[1])
    known = dict(gold)
    known.update(lex)
    keys = sorted(known, key=len, reverse=True)

    seen = set()
    pairs = []
    for fn in ("PRODUCTIVE_%s.tsv" % args.tag, "COMPOUND_%s.tsv" % args.tag):
        p = os.path.join(LOOP, fn)
        if not os.path.exists(p):
            continue
        for ln in io.open(p, encoding="utf-8"):
            q = ln.rstrip("\n").split("\t")
            if q[0] in ("word", "Word") or len(q) < 2:
                continue
            w, eng = q[0], q[1]
            if w in seen:
                continue
            seen.add(w)
            if w in known:
                continue
            e = eng.split()
            best = None
            for h in keys:
                if len(h) >= len(w) or not w.startswith(h):
                    continue
                hp = known[h].split()
                if hp and e[:len(hp)] == hp:
                    best = (h, hp)
                    break
            if not best:
                continue
            h, hp = best
            if len(e) <= len(hp) or e[len(hp)] != "a":
                continue
            mem = w[len(h):]
            tail = e[len(hp) + 1:]
            if mem not in known or known[mem].split() != tail:
                continue
            if not tail or tail[0] in VOWELS:
                continue
            target = " ".join(hp + tail)
            if any(t not in INV.VALID for t in target.split()):
                continue
            pairs.append((w, " ".join(e), target, h, mem))

    # Bounded English-loan suffix pass: the member need not be in Gold/lexicon
    # if it is one of the audited LOAN_SUFFIXES (zero Gold contradictions).
    for fn in ("PRODUCTIVE_%s.tsv" % args.tag, "COMPOUND_%s.tsv" % args.tag):
        p = os.path.join(LOOP, fn)
        if not os.path.exists(p):
            continue
        for ln in io.open(p, encoding="utf-8"):
            q = ln.rstrip("\n").split("\t")
            if q[0] in ("word", "Word") or len(q) < 2:
                continue
            w, eng = q[0], q[1]
            if w in known or any(x[0] == w for x in pairs):
                continue
            for suf, sread in LOAN_SUFFIXES.items():
                if not w.endswith(suf) or len(w) <= len(suf) + 1:
                    continue
                host = w[:-len(suf)]
                hr = rd(host).split()
                sr = sread.split()
                if not hr or hr[-1] in VOWELS:
                    continue
                e = eng.split()
                if e == hr + ["a"] + sr:
                    target = " ".join(hr + sr)
                    if all(t in INV.VALID for t in target.split()):
                        pairs.append((w, " ".join(e), target, host, suf))
                    break

    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tTarget_Phones\n")
        for w, e, t, h, m in pairs:
            fh.write("%s\t%s\n" % (w, t))
    print("two-source eligible:", len(pairs), "->", out)
    for w, e, t, h, m in pairs:
        print("  %-24s -> %-42s [%s + %s]" % (w, t[:42], h, m))


if __name__ == "__main__":
    main()
