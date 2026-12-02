# -*- coding: utf-8 -*-
"""Analyze all governed entries: where does the lexicon DIFFER from the rule?

A lexicon entry that agrees with the rule path is redundant (could be removed).
A family where many entries CONSISTENTLY differ from the rule is a rule candidate
(pattern worth encoding). Analysis only — nothing applied.
"""
import io
import os
import re
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import lexicon as LEXMOD           # noqa: E402
from nspc.core import normalize as NZ             # noqa: E402
from nspc.core import rules as R                  # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
DEV = re.compile(r"^[\u0900-\u097f]+$")


def rule_reading(w):
    """Read a word with lexicon overrides disabled (rule generalization)."""
    s = NZ.canonicalize(w)
    tags = NZ.auto_tag(s)
    tokens, _ = R.segment(s, tags, eval_mode="RULE_GENERALIZATION")
    return " ".join(tokens)


def main():
    lex = {}
    for ln in io.open(LEX, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#") and q[1].strip():
            lex[q[0]] = q[1]
    print("governed entries:", len(lex))

    redundant, different = [], []
    for w, p in lex.items():
        if not DEV.fullmatch(w):
            continue
        rr = rule_reading(w)
        if rr == p:
            redundant.append(w)
        else:
            different.append((w, p, rr))

    print("redundant (rule already matches):", len(redundant))
    print("different (lexicon adds value):", len(different))

    # group DIFFERENT entries by suffix, look for consistent difference patterns
    fam = defaultdict(list)
    for w, p, rr in different:
        if len(w) >= 2:
            fam[w[-2:]].append((w, p, rr))
    print("\n=== suffix families where lexicon differs from rule ===")
    for suf, items in sorted(fam.items(), key=lambda kv: -len(kv[1]))[:35]:
        # classify the difference: final-token, medial, length
        kinds = Counter()
        for w, p, rr in items:
            pt, rt = p.split(), rr.split()
            if len(pt) == len(rt):
                diffs = [(a, b) for a, b in zip(pt, rt) if a != b]
                kinds[",".join("%s>%s" % (a, b) for a, b in diffs[:2])] += 1
            else:
                kinds["len %d->%d" % (len(pt), len(rt))] += 1
        top, n = kinds.most_common(1)[0]
        print("  -%-4s n=%-4d top_diff=%-22s (%d/%d) ex=%s" %
              (suf, len(items), top, n, len(items),
               " | ".join("%s: %s vs %s" % (w, p, rr) for w, p, rr in items[:2])[:100]))


if __name__ == "__main__":
    main()
