# -*- coding: utf-8 -*-
"""
tools/benchmark_unseen.py
=====================================================================
Measure the engine on words it has never seen.

Why this exists
---------------
The Gold score (3,684/3,684) is partly memorised: those exact words are
stored in the engine's word list. That number cannot tell you whether a
change made the engine better or worse on real, new text.

This tool uses ``data/gold/Google Gold.tsv`` as an independent word list.
It keeps only words that are:

  * pure Devanagari,
  * absent from ``data/gold/gold.tsv`` (the stored Gold), and
  * absent from the packaged verified lexicon.

Everything left is genuinely unseen. The tool runs each word through the
same public pipeline a user gets (``nspc.core.text.phonemize_text``) and
compares the exact phone string.

The Google file is not treated as perfect truth. Its known disagreements
with the project's own rulings (the ``…ाए`` glide, digit 9, some क्ष
compounds) are documented in ``AUDIT_2026-11-19.md``. The score is a
*trend* instrument: compare the same sample before and after a change.

Usage
-----
    python tools/benchmark_unseen.py                 # fixed 8,000 sample
    python tools/benchmark_unseen.py --all           # every unseen word
    python tools/benchmark_unseen.py --limit 2000 --seed 7
    python tools/benchmark_unseen.py --out unseen.tsv

The sample is deterministic for a given ``--seed`` and ``--limit``, so a
before/after comparison is like-for-like.
"""
import argparse
import csv
import io
import os
import random
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import text as _text                      # noqa: E402
from nspc.core import inventory as _inv                  # noqa: E402
from tools.measure_gold_accuracy import classify         # noqa: E402

DEVANAGARI_ONLY = re.compile(r"^[\u0900-\u097f]+$")
VOWELS = set(_inv.VOWELS)

KIND = {
    "schwa_under": "schwa UNDER-deleted (engine keeps a vowel)",
    "schwa_over": "schwa OVER-deleted (engine drops a vowel)",
    "vowel_quality": "vowel QUALITY differs",
    "consonant_order": "consonant ORDER differs",
    "consonant_segment": "consonant SEGMENT differs",
    "other": "OTHER",
}


def load_tsv_words(path, word_column="word"):
    """Return {word: phones} for a tab-separated word/phones file."""
    out = {}
    with io.open(path, encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        if reader.fieldnames is None:
            return out
        for row in reader:
            w = (row.get(word_column) or "").strip()
            p = (row.get("phones") or "").strip()
            if w:
                out[w] = p
    return out


def load_lexicon_words(path):
    words = set()
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            if not ln.strip() or ln.startswith("#"):
                continue
            words.add(ln.split("\t", 1)[0].strip())
    return words


def engine_phones(word):
    """Production pipeline output for one word, joined with single spaces."""
    recs = _text.phonemize_text(word)
    return " ".join(p for r in recs for p in r["phones"].split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--google", default=os.path.join(ROOT, "data", "gold", "Google Gold.tsv"))
    ap.add_argument("--gold", default=os.path.join(ROOT, "data", "gold", "gold.tsv"))
    ap.add_argument("--lexicon", default=os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"))
    ap.add_argument("--limit", type=int, default=8000,
                    help="sample size (0 or --all = every unseen word)")
    ap.add_argument("--all", action="store_true", help="score every unseen word")
    ap.add_argument("--seed", type=int, default=20261119)
    ap.add_argument("--out", help="write per-word results to this TSV")
    ap.add_argument("--words", help="score this FIXED word list instead of sampling (frozen before/after comparison)")
    ap.add_argument("--show", type=int, default=10,
                    help="show this many example errors per class")
    args = ap.parse_args()

    google = load_tsv_words(args.google)
    gold = load_tsv_words(args.gold)
    lexicon = load_lexicon_words(args.lexicon)

    candidates = []
    for w, p in google.items():
        if not p:
            continue
        if not DEVANAGARI_ONLY.fullmatch(w):
            continue
        if w in gold or w in lexicon:
            continue
        candidates.append(w)
    candidates.sort()

    limit = 0 if args.all else args.limit
    frozen_gold = {}
    if args.words:
        # Frozen sample: score exactly these words, even if a later fix moves
        # one of them into the lexicon. This keeps before/after comparable.
        # IMPORTANT (Claude 2026-12-01): read the EXPECTED phones from column 2
        # of the frozen word list. Using google[w] scores the engine against a
        # live Gold that may have been regenerated from the engine itself —
        # a circular measurement that inflates the score.
        chosen = []
        seen_chosen = set()
        with io.open(args.words, encoding="utf-8") as fh:
            for ln in fh:
                parts = ln.rstrip("\n").split("\t")
                w = parts[0].strip()
                if not w or w == "word" or w in seen_chosen:
                    continue
                seen_chosen.add(w)
                if len(parts) >= 2 and parts[1].strip():
                    frozen_gold[w] = " ".join(parts[1].split())
                chosen.append(w)
        chosen = [w for w in chosen if w in google or w in frozen_gold]
    elif limit and limit < len(candidates):
        rng = random.Random(args.seed)
        chosen = sorted(rng.sample(candidates, limit))
    else:
        chosen = candidates

    def bw_equivalent(g, e):
        """Owner ruling 2026-11-30: व = b/w is free variation. Two readings
        are equivalent when their tokens are identical except for b<->w
        substitutions at the same positions."""
        g, e = g.split(), e.split()
        if len(g) != len(e):
            return False
        for a, b in zip(g, e):
            if a != b and not ({a, b} == {"b", "w"}):
                return False
        return True

    ok = 0            # owner-adjusted (b/w free variation accepted)
    ok_strict = 0     # raw exact string match
    bw_only = 0
    classes = Counter()
    examples = {}
    rows = []
    for w in chosen:
        # Frozen gold wins; live Google Gold only for words the frozen list
        # does not contain (comparability before/after a fix).
        gold_p = frozen_gold.get(w, google.get(w, ""))
        if not gold_p:
            continue
        got = engine_phones(w)
        strict = got == gold_p
        if strict:
            ok_strict += 1
        eq = strict or bw_equivalent(gold_p, got)
        if eq:
            ok += 1
            cls = "" if strict else "bw_free_variation"
            if not strict:
                bw_only += 1
        else:
            cls = classify(gold_p.split(), got.split())
            classes[cls] += 1
            examples.setdefault(cls, []).append((w, gold_p, got))
        rows.append((w, gold_p, got, "1" if eq else "0", cls))

    total = len(chosen)
    print("unseen pool: %d words (Google %d - Gold %d - lexicon %d)"
          % (len(candidates), len(google), len(gold), len(lexicon)))
    print("scored: %d (seed %d)" % (total, args.seed))
    print("exact matches: %d / %d = %.2f%%" % (ok, total, 100.0 * ok / total if total else 0.0))
    print("strict exact matches: %d / %d = %.2f%% (b/w-only differences: %d)"
          % (ok_strict, total, 100.0 * ok_strict / total if total else 0.0, bw_only))
    print()
    print("=== disagreement classes (%d) ===" % sum(classes.values()))
    for cls, n in classes.most_common():
        print("  %-58s %4d  (%.1f%% of scored)"
              % (KIND.get(cls, cls), n, 100.0 * n / total if total else 0.0))
    if examples:
        for cls, _n in classes.most_common():
            print()
            print("--- %s ---" % KIND.get(cls, cls))
            for w, g, p in examples[cls][:args.show]:
                print("  %-18s gold: %-34s engine: %s" % (w, g, p))

    if args.out:
        with io.open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("word\tgold_phones\tengine_phones\tmatch\tclass\n")
            for w, g, p, m, cls in rows:
                fh.write("%s\t%s\t%s\t%s\t%s\n" % (w, g, p, m, cls))
        print("\nwrote %s (%d rows)" % (args.out, len(rows)))


if __name__ == "__main__":
    main()
