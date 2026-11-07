# -*- coding: utf-8 -*-
"""Daily-life accuracy instrument (roadmap P1) — MEASUREMENT ONLY.

Prints, for frequency bands of real corpus text:

  * token concentration (what fraction of all reading happens in Top-N words)
  * Gold coverage and in-sample Gold accuracy
  * verified-row coverage (Gold union governed lexicon)
  * **unverified token exposure** — tokens riding on pure-rule outputs that no
    human has ever verified. This is the honest risk number.

PROVENANCE WARNING — read before quoting any number:
  "verified row" != "correct", and Gold accuracy is IN-SAMPLE (those words
  were used to build the engine). A real out-of-sample accuracy requires a
  frozen human-verified held-out set passed via --reference. Until then this
  tool reports a COVERAGE starting line, NOT an accuracy claim. There is no
  99 % claim here.

Usage
-----
  python tools/measure_daily_accuracy.py
  python tools/measure_daily_accuracy.py --json --out D:/nspc_output/bands.tsv
  python tools/measure_daily_accuracy.py --sample-out 200 \
      --sample-file D:/nspc_output/heldout_sample.tsv
  python tools/measure_daily_accuracy.py --reference frozen.tsv
  python tools/measure_daily_accuracy.py --freq audit/corpus_freq.tsv  # live crawl

Default --freq is the TRACKED FROZEN BASELINE
(audit/corpus_freq_baseline_20261106.tsv), so a clean clone prints the same
numbers. The live `audit/corpus_freq.tsv` written by scrape_corpus.py is
gitignored (regenerated each crawl); pass it with --freq to measure a new one.

freq format: word<TAB>token_count (from tools/scrape_corpus.py --counts-out).
reference format: word<TAB>expected_phones (frozen, human-verified).
"""
import argparse
import collections
import io
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

FREQ = os.path.join(ROOT, "audit", "corpus_freq_baseline_20261106.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
DEFAULT_BANDS = (500, 1000, 5000, 10000)
SEED = 20261107


def load_freq(path):
    rows = []
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 2 and p[1].isdigit():
                rows.append((p[0], int(p[1])))
    rows.sort(key=lambda x: (-x[1], x[0]))
    return rows


def load_gold(path):
    out = {}
    with io.open(path, encoding="utf-8-sig") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if p and p[0].isdigit() and len(p) > 2:
                out[p[1]] = " ".join(p[2].split())
    return out


def load_lexicon_words(path):
    out = set()
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            out.add(ln.split("\t")[0])
    return out


def reading(word):
    """Join ALL occurrence records — [0] is only the first token."""
    from nspc.core.text import phonemize_text
    return " ".join(" ".join(o["phones"].split())
                    for o in phonemize_text(word))


def _pct(a, b):
    return round(100.0 * a / b, 2) if b else 0.0


def measure(freq, gold, lex_words, bands, reference=None):
    total_tokens = sum(c for _, c in freq)
    by_word = dict(freq)
    result = {
        "source_words": len(freq),
        "source_tokens": total_tokens,
        "gold_rows": len(gold),
        "lexicon_rows": len(lex_words),
        "has_frozen_reference": bool(reference),
        "bands": [],
    }
    for n in bands:
        band = freq[:n]
        tok = sum(c for _, c in band)
        gold_words = [w for w, _ in band if w in gold]
        verified = [w for w, _ in band if w in gold or w in lex_words]
        unverified = [(w, c) for w, c in band
                      if w not in gold and w not in lex_words]
        gold_ok, gold_tot, gold_bad = 0, 0, []
        for w in gold_words:
            gold_tot += 1
            try:
                if reading(w) == gold[w]:
                    gold_ok += 1
                else:
                    gold_bad.append(w)
            except Exception as exc:  # pragma: no cover
                gold_bad.append("%s:%s" % (w, type(exc).__name__))
        vtok = sum(by_word[w] for w in verified)
        utok = sum(c for _, c in unverified)
        row = {
            "band": n,
            "words": len(band),
            "tokens": tok,
            "token_share_pct": _pct(tok, total_tokens),
            "gold_words": len(gold_words),
            "gold_accuracy_pct": _pct(gold_ok, gold_tot),
            "gold_misses": gold_bad[:20],
            "verified_words": len(verified),
            "verified_token_pct": _pct(vtok, tok),
            "unverified_words": len(unverified),
            "unverified_token_pct": _pct(utok, tok),
        }
        if reference:
            ref = [(w, c) for w, c in band if w in reference]
            ok = sum(1 for w, _ in ref if reading(w) == reference[w])
            row["reference_words"] = len(ref)
            row["reference_accuracy_pct"] = _pct(ok, len(ref))
            row["reference_token_accuracy_pct"] = _pct(
                sum(c for w, c in ref if reading(w) == reference[w]),
                sum(c for _, c in ref))
        result["bands"].append(row)
    return result


def draw_sample(freq, gold, lex_words, bands, size):
    """Stratified, token-weighted sample of UNVERIFIED pure-rule words.

    These are the words where the owner's ear buys the most: high-frequency,
    no human-verified reading, and therefore the real out-of-sample risk.
    """
    pools = []
    prev = 0
    for n in bands:
        pools.append([(w, c) for w, c in freq[prev:n]
                      if w not in gold and w not in lex_words])
        prev = n
    quota = max(1, size // len(pools))
    picked, rng = [], random.Random(SEED)
    for pool in pools:
        if not pool:
            continue
        weights = [c for _, c in pool]
        chosen, seen = [], set()
        # weighted without replacement, deterministic
        bag = list(pool)
        for _ in range(min(quota, len(bag))):
            tot = sum(c for _, c in bag)
            r = rng.random() * tot
            acc = 0.0
            for i, (w, c) in enumerate(bag):
                acc += c
                if acc >= r:
                    break
            w, c = bag.pop(i)
            if w not in seen:
                seen.add(w)
                chosen.append((w, c))
        picked.extend(chosen)
    return sorted(picked, key=lambda x: -x[1])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--freq", default=FREQ)
    ap.add_argument("--gold", default=GOLD)
    ap.add_argument("--lexicon", default=LEX)
    ap.add_argument("--bands", default=",".join(str(x) for x in DEFAULT_BANDS))
    ap.add_argument("--reference", help="frozen human-verified word<TAB>phones")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", help="write the band table as TSV")
    ap.add_argument("--sample-out", type=int, default=0,
                    help="draw N unverified words for the owner's ear")
    ap.add_argument("--sample-file", help="path for the ear-review sample")
    args = ap.parse_args(argv)

    bands = tuple(int(x) for x in args.bands.split(",") if x.strip())
    freq = load_freq(args.freq)
    gold = load_gold(args.gold)
    lex_words = load_lexicon_words(args.lexicon)
    reference = None
    if args.reference:
        reference = {}
        with io.open(args.reference, encoding="utf-8") as fh:
            for ln in fh:
                if ln.startswith("#") or not ln.strip():
                    continue
                p = ln.rstrip("\n").split("\t")
                if len(p) >= 2:
                    reference[p[0]] = " ".join(p[1].split())

    res = measure(freq, gold, lex_words, bands, reference)
    res["bands_arg"] = list(bands)
    res["freq_source"] = os.path.abspath(args.freq)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print("SOURCE %s" % res["freq_source"])
        print("tokens=%d  distinct_words=%d  gold_rows=%d  lexicon_rows=%d"
              % (res["source_tokens"], res["source_words"],
                 res["gold_rows"], res["lexicon_rows"]))
        print("PROVENANCE: verified row != correct; Gold accuracy is IN-SAMPLE.")
        print("This is a COVERAGE starting line, not an out-of-sample accuracy.")
        print("" if reference else
              "No --reference supplied: held-out accuracy is UNMEASURED.\n")
        hdr = ("band\twords\ttokens\ttok_share%\tgold_words\tgold_acc%\t"
               "verified_words\tverified_tok%\tunverified_words\t"
               "unverified_tok%")
        if reference:
            hdr += "\tref_words\tref_acc%\tref_tok_acc%"
        print(hdr)
        for r in res["bands"]:
            line = ("%(band)d\t%(words)d\t%(tokens)d\t%(token_share_pct)s\t"
                    "%(gold_words)d\t%(gold_accuracy_pct)s\t"
                    "%(verified_words)d\t%(verified_token_pct)s\t"
                    "%(unverified_words)d\t%(unverified_token_pct)s") % r
            if reference:
                line += "\t%(reference_words)d\t%(reference_accuracy_pct)s\t" \
                        "%(reference_token_accuracy_pct)s" % r
            print(line)

    if args.out:
        cols = ["band", "words", "tokens", "token_share_pct", "gold_words",
                "gold_accuracy_pct", "verified_words", "verified_token_pct",
                "unverified_words", "unverified_token_pct"]
        if reference:
            cols += ["reference_words", "reference_accuracy_pct",
                     "reference_token_accuracy_pct"]
        with io.open(args.out, "w", encoding="utf-8", newline="") as fh:
            fh.write("\t".join(cols) + "\n")
            for r in res["bands"]:
                fh.write("\t".join(str(r[c]) for c in cols) + "\n")

    if args.sample_out:
        path = args.sample_file or os.path.join(
            os.path.dirname(os.path.abspath(args.freq)), "heldout_sample.tsv")
        picked = draw_sample(freq, gold, lex_words, bands, args.sample_out)
        with io.open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write("word\ttoken_count\tengine_phones\tear_verdict\tear_phones\n")
            for w, c in picked:
                fh.write("%s\t%d\t%s\t\t\n" % (w, c, reading(w)))
        print("wrote %d ear-review words to %s" % (len(picked), path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
