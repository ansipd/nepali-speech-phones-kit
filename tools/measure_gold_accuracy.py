# -*- coding: utf-8 -*-
"""
tools/measure_gold_accuracy.py
=====================================================================
Measure engine agreement with the authoritative Gold, split by resolution
path, and classify every disagreement by error type.

Why this exists
---------------
`tools/audit_gold_vs_mapping.py` answers "does the Gold follow the current
mapping?" (place of articulation). This tool answers the complementary
question: **how accurate is the engine against the Gold, and what kind of
error is each disagreement?**

That split is what tells you where the remaining work is. As of 2026-09-14 it
shows 93.2% agreement with **100% of the disagreements being schwa/vowel
decisions** — i.e. the segmental mapping is finished and the schwa engine is
the only remaining source of error.

Usage
-----
    python tools/measure_gold_accuracy.py            # summary + classes
    python tools/measure_gold_accuracy.py --all      # list every disagreement
    python tools/measure_gold_accuracy.py --class schwa_under

Exit status is 0 regardless of accuracy — this is a measurement, not a gate.
For a gate, see the accuracy floor in the test suite.
"""
import argparse
import io
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import lexicon as _lex          # noqa: E402
from nspc.core import inventory as _inv        # noqa: E402

VOWELS = set(_inv.VOWELS)

# classification labels -> human wording
KIND = {
    "schwa_under": "schwa UNDER-deleted (engine keeps a vowel the Gold drops)",
    "schwa_over": "schwa OVER-deleted (engine drops a vowel the Gold keeps)",
    "vowel_quality": "vowel QUALITY differs (same vowel count)",
    "consonant_order": "consonant ORDER differs",
    "consonant_segment": "consonant SEGMENT differs",
    "other": "OTHER",
}


def load_gold(path):
    rows = []
    with io.open(path, encoding="utf-8") as fh:
        fh.readline()
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 3:
                rows.append((p[0], p[1], p[2]))
    return rows


def classify(gold_tokens, engine_tokens):
    gv = [t for t in gold_tokens if t in VOWELS]
    ev = [t for t in engine_tokens if t in VOWELS]
    if gv != ev:
        # engine has FEWER vowels than the Gold -> the engine dropped one
        if len(ev) < len(gv):
            return "schwa_over"
        # engine has MORE vowels than the Gold -> the engine kept one
        if len(ev) > len(gv):
            return "schwa_under"
        return "vowel_quality"
    gc = [t for t in gold_tokens if t not in VOWELS]
    ec = [t for t in engine_tokens if t not in VOWELS]
    if gc != ec:
        return "consonant_order" if Counter(gc) == Counter(ec) \
            else "consonant_segment"
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default=os.path.join(ROOT, "data", "gold", "gold.tsv"))
    ap.add_argument("--all", action="store_true",
                    help="list every disagreement, not just examples")
    ap.add_argument("--class", dest="only",
                    help="restrict the listing to one class label")
    args = ap.parse_args()

    lx = _lex.default()
    rows = load_gold(args.gold)

    by_source = Counter()
    ok_by_source = Counter()
    kinds = Counter()
    examples = {}

    for rid, word, gold in rows:
        toks, _tags, branch, _ret, src = lx.process(word)
        prod = " ".join(toks)
        by_source[src] += 1
        if prod == gold:
            ok_by_source[src] += 1
            continue
        k = classify(gold.split(), toks)
        kinds[k] += 1
        examples.setdefault(k, []).append((rid, word, gold, prod, branch, src))

    print("gold rows: %d" % len(rows))
    print()
    print("%-10s %6s %6s %8s" % ("source", "n", "ok", "acc"))
    for s, n in by_source.most_common():
        ok = ok_by_source[s]
        print("%-10s %6d %6d %7.1f%%" % (s, n, ok, 100.0 * ok / n))
    tot = len(rows)
    tot_ok = sum(ok_by_source.values())
    print("%-10s %6d %6d %7.1f%%" % ("ALL", tot, tot_ok, 100.0 * tot_ok / tot))

    print()
    print("=== disagreement classes (%d) ===" % sum(kinds.values()))
    for k, n in kinds.most_common():
        print("  %-58s %4d" % (KIND.get(k, k), n))

    show = [args.only] if args.only else list(kinds)
    for k in show:
        if k not in examples:
            continue
        ex = examples[k]
        print()
        print("--- %s (%d) ---" % (KIND.get(k, k), len(ex)))
        print("   %-6s %-20s %-30s %-30s %s" % ("id", "word", "gold", "engine", "br"))
        for r, w, g, p, b, s in (ex if args.all else ex[:12]):
            print("   %-6s %-20s %-30s %-30s %s" % (r, w, g, p, b))
        if not args.all and len(ex) > 12:
            print("   ... %d more (use --all)" % (len(ex) - 12))


if __name__ == "__main__":
    main()
