# -*- coding: utf-8 -*-
"""
tools/measure_gold_accuracy.py
=====================================================================
Measure engine agreement with the authoritative Gold, split by resolution
path, and classify every disagreement by error type.

What changed on 2026-11-19
--------------------------
The tool used to read the engine's lower-level word function
(``lexicon.process``), which cannot process digit entries. That made it
report 3,673/3,684 while the real public pipeline reproduced every row.
It now reads the SAME pipeline users get (``text.phonemize_text``), so the
number it prints is the number the engine actually produces.

It also reports TWO numbers, always:

  * WITH WORD LIST  — normal production behaviour.
  * RULES ONLY      — every whole-word override that is not a genuine
                      lexical/policy exception is disabled
                      (``eval_mode="RULE_GENERALIZATION"``).

The first is memorised accuracy. The second is what the rules know by
themselves. Quoting only the first is misleading; quoting both is honest.

Usage
-----
    python tools/measure_gold_accuracy.py            # both numbers
    python tools/measure_gold_accuracy.py --all      # list every disagreement
    python tools/measure_gold_accuracy.py --class schwa_over
    python tools/measure_gold_accuracy.py --mode NORMAL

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
from nspc.core import numbers as _numbers      # noqa: E402
from nspc.core import text as _text            # noqa: E402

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


def engine_output(word, lx, mode="WITH WORD LIST"):
    """Return (phone_string, source_label) for one Gold word.

    WITH WORD LIST goes through the public pipeline, exactly like the CLI.
    The ablation modes expand digits first (the public pipeline has no
    eval_mode switch), then call the word engine per resulting word.
    RULES ONLY uses a private lexicon with every stored entry removed, so
    only the rules speak.
    """
    if mode == "WITH WORD LIST":
        recs = _text.phonemize_text(word)
        phones = " ".join(p for r in recs for p in r["phones"].split())
        srcs = sorted({r["source"] for r in recs if r.get("source")})
        src = srcs[0] if len(srcs) == 1 else "+".join(srcs) or "rule"
        return phones, src

    eval_mode = "NORMAL" if mode == "RULES ONLY" else mode
    expanded = _numbers.normalize_numbers_in_text(word)
    parts = [p for p in expanded.split() if p]
    toks = []
    srcs = []
    for part in parts:
        t, _tags, _branch, _ret, src = lx.process(part, eval_mode=eval_mode)
        toks.extend(t)
        srcs.append(src)
    srcs = sorted(set(srcs))
    src = srcs[0] if len(srcs) == 1 else "+".join(srcs) or "rule"
    return " ".join(toks), src


def evaluate(rows, lx, mode, args):
    by_source = Counter()
    ok_by_source = Counter()
    kinds = Counter()
    examples = {}

    for rid, word, gold in rows:
        prod, src = engine_output(word, lx, mode=mode)
        by_source[src] += 1
        if prod == gold:
            ok_by_source[src] += 1
            continue
        k = classify(gold.split(), prod.split())
        kinds[k] += 1
        examples.setdefault(k, []).append((rid, word, gold, prod, src))

    return by_source, ok_by_source, kinds, examples


def print_result(label, by_source, ok_by_source, kinds, examples, args):
    total = sum(by_source.values())
    ok = sum(ok_by_source.values())
    print("=== %s ===" % label)
    print("%-12s %6s %6s %8s" % ("source", "n", "ok", "acc"))
    for s, n in by_source.most_common():
        k = ok_by_source[s]
        print("%-12s %6d %6d %7.1f%%" % (s, n, k, 100.0 * k / n))
    print("%-12s %6d %6d %7.1f%%" % ("ALL", total, ok,
                                     100.0 * ok / total if total else 0.0))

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
        print("   %-6s %-20s %-30s %-30s %s"
              % ("id", "word", "gold", "engine", "br"))
        for r, w, g, p, s in (ex if args.all else ex[:12]):
            print("   %-6s %-20s %-30s %-30s %s" % (r, w, g, p, s))
        if not args.all and len(ex) > 12:
            print("   ... %d more (use --all)" % (len(ex) - 12))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default=os.path.join(ROOT, "data", "gold", "gold.tsv"))
    ap.add_argument("--all", action="store_true",
                    help="list every disagreement, not just examples")
    ap.add_argument("--class", dest="only",
                    help="restrict the listing to one class label")
    ap.add_argument("--mode", default=None,
                    choices=("WITH WORD LIST", "RULES ONLY",
                             "NO_GOLD_DERIVED", "RULE_GENERALIZATION"),
                    help="run one evaluation mode instead of the two headline ones")
    args = ap.parse_args()

    lx = _lex.default()
    rows = load_gold(args.gold)
    print("gold rows: %d" % len(rows))
    print()

    modes = [args.mode] if args.mode else ["WITH WORD LIST", "RULES ONLY"]
    for mode in modes:
        if mode == "RULES ONLY":
            # Remove every stored entry so internal composition cannot
            # resurrect one. Restore in `finally` even if measurement fails.
            saved = lx._entries
            lx._entries = {}
            try:
                by_source, ok_by_source, kinds, examples = evaluate(
                    rows, lx, mode, args)
            finally:
                lx._entries = saved
        else:
            by_source, ok_by_source, kinds, examples = evaluate(
                rows, lx, mode, args)
        print_result(mode, by_source, ok_by_source, kinds, examples, args)
        print()


if __name__ == "__main__":
    main()
