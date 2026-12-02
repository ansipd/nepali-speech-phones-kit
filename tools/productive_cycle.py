# -*- coding: utf-8 -*-
"""Productive audit cycle — finds errors using Gold-family evidence, not just
final-token checks. Produces FIX CANDIDATES that are gated before applying.

For each unreferenced held-out word:
  1. Compare engine reading to Gold family pattern at ALL positions.
  2. If a strong family contradiction exists at ANY position, flag as candidate.
  3. Cross-check with known root decomposition.
  4. Only candidates with >=2 independent signals become FIX targets.

Writes candidates to a TSV for review; applies nothing by itself. The owner
(or strict validator) must approve before a full gate.
"""
import argparse
import io
import os
import re
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text          # noqa: E402

DEV = re.compile(r"^[\u0900-\u097f]+$")


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-signals", type=int, default=2)
    args = ap.parse_args()

    gold = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            gold[q[1]] = q[2]
    lex = {}
    for ln in io.open(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#"):
            lex.setdefault(q[0], q[1])
    silver = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "Google Gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2:
            silver.setdefault(q[0], q[1])

    # family by suffix: token distribution at each position from end
    fam = defaultdict(list)
    for w, p in gold.items():
        if len(w) >= 2:
            fam[w[-2:]].append(p.split())

    known = dict(gold)
    known.update(lex)

    words = [ln.strip().split("\t")[0] for ln in io.open(args.words, encoding="utf-8")
             if ln.strip() and not ln.startswith("#") and DEV.fullmatch(ln.strip().split("\t")[0])]

    cands = []
    stats = Counter()
    for w in words:
        if w in gold or w in lex or w in silver:
            stats["skipped_known"] += 1
            continue
        stats["checked"] += 1
        e = rd(w).split()
        if not e:
            continue
        signals = []
        # signal 1: family token contradiction at ANY position (from end)
        f = fam.get(w[-2:], [])
        if len(f) >= 8:
            for pos_end in range(1, min(len(e), 5)):
                idx = len(e) - 1 - pos_end
                if idx < 0:
                    continue
                vals = Counter(x[idx] for x in f if len(x) > idx)
                if vals:
                    top, n = vals.most_common(1)[0]
                    frac = n / float(len(f))
                    if frac >= 0.9 and e[idx] != top:
                        signals.append("family pos -%d: %s != %s (%d/%d)" %
                                       (pos_end, e[idx], top, n, len(f)))
                        break
        # signal 2: known-root prefix consumed exactly, but engine adds extra schwa
        for n in range(len(w) - 1, 2, -1):
            root = w[:n]
            if root in known:
                rp = known[root].split()
                if e[:len(rp)] == rp and len(e) > len(rp) and e[len(rp)] == "a" \
                        and len(e) > len(rp) + 1 and e[len(rp) + 1] not in \
                        {"a", "a:", "i", "u", "e", "o"}:
                    signals.append("root %s: extra schwa at join" % root)
                    break
        if len(signals) >= args.min_signals:
            cands.append((w, " ".join(e), "; ".join(signals)))
        elif signals:
            stats["one_signal"] += 1

    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\tengine\tsignals\n")
        for row in cands:
            fh.write("\t".join(row) + "\n")
    print("stats:", dict(stats), "candidates:", len(cands))
    for w, e, sig in cands[:30]:
        print("  %-18s %-40s %s" % (w, e[:40], sig[:80]))
    print("wrote", out)


if __name__ == "__main__":
    main()
