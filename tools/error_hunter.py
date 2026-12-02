# -*- coding: utf-8 -*-
"""Independent error hunter — flag only DIRECT evidence of wrong readings.

Does NOT infer errors from roots (Nepali compounding changes consonants and
vowels legitimately: विज+ज्ञान = b i g y a:, हेर+चार = h e r c). Only flags:
  1. SILVER_DIFF — the same word has a different Silver reading (cross-check;
     never authority, so these go to review, never auto-applied).
  2. INVALID / EMPTY / CRASH — engine integrity failures.
  3. FAMILY_FINAL — engine final token contradicts a >=95% Gold family,
     excluding owner-convention suffixes.

Findings are a REVIEW queue; nothing is auto-applied. Used by continuous_audit
to stop and escalate rather than pass everything as KEEP.

Usage:
  python tools/error_hunter.py --words <list> --out <findings.tsv>
"""
import argparse
import io
import os
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import inventory as INV          # noqa: E402
from nspc.core.text import phonemize_text       # noqa: E402


def reading(w):
    return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))


def load_map(path, wc, pc, skip=0):
    out = {}
    with io.open(path, encoding="utf-8") as fh:
        for i, ln in enumerate(fh):
            if i < skip or ln.startswith("#"):
                continue
            q = ln.rstrip("\n").split("\t")
            if len(q) > max(wc, pc) and q[wc]:
                out.setdefault(q[wc], q[pc])
    return out


OWNER_SUF = ("दैन", "एर", "उन", "एको", "एका", "छ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    gold = load_map(os.path.join(ROOT, "data", "gold", "gold.tsv"), 1, 2, skip=1)
    silver = load_map(os.path.join(ROOT, "data", "gold", "Google Gold.tsv"), 0, 1, skip=1)
    words = [ln.strip().split("\t")[0] for ln in io.open(args.words, encoding="utf-8")
             if ln.strip() and not ln.startswith("#")]
    if args.limit:
        words = words[:args.limit]

    fam = defaultdict(list)
    for w, p in gold.items():
        if len(w) >= 2:
            fam[w[-2:]].append(p.split())

    findings, stats = [], Counter()
    for w in words:
        try:
            e = reading(w).split()
        except Exception as exc:
            findings.append((w, "CRASH", "-", repr(exc)[:80], "-"))
            stats["crash"] += 1
            continue
        if not e:
            findings.append((w, "EMPTY", "-", "empty output", "-"))
            stats["empty"] += 1
            continue
        bad = [t for t in e if t not in INV.VALID]
        if bad:
            findings.append((w, "INVALID", " ".join(e), ",".join(bad), "-"))
            stats["invalid"] += 1
            continue

        # 1. direct Silver disagreement (cross-check only, review not authority)
        if w in silver:
            s = silver[w].split()
            if s and e and s[:-1] == e[:-1] and (s[-1] == "a") != (e[-1] == "a"):
                pass
            elif s != e:
                findings.append((w, "SILVER_DIFF", " ".join(e), " ".join(s), "-"))
                stats["silver_diff"] += 1

        # 2. strong Gold-family final-token contradiction
        f = fam.get(w[-2:], [])
        if len(f) >= 8 and e and not any(w.endswith(s) for s in OWNER_SUF):
            vals = Counter(x[-1] for x in f if x)
            if vals:
                top, n = vals.most_common(1)[0]
                if n / float(len(f)) >= 0.95 and e[-1] != top:
                    findings.append((w, "FAMILY_FINAL", " ".join(e),
                                     "final engine=%s family=%s %d/%d" %
                                     (e[-1], top, n, len(f)), "-"))
                    stats["family_final"] += 1

    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\tkind\tengine\tevidence\tsilver\n")
        for row in findings:
            fh.write("\t".join(row) + "\n")
    print("words:", len(words), "findings:", len(findings), dict(stats))
    print("wrote", out)


if __name__ == "__main__":
    main()
