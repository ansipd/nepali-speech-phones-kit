# -*- coding: utf-8 -*-
"""
tools/prepare_neural_data.py
=====================================================================
Builds strict, leak-free binary datasets for training and evaluating
the NSPC Tiny Neural Character Transformer G2P model.

Splits (100% leak-free):
  - test_gold.bin       : 500 stratified held-out Authoritative Gold words
                          (excluded from ALL training pools!)
  - val_gold.bin        : 300 stratified validation Gold words
                          (used ONLY for checkpoint selection / early stopping!)
  - test_unseen.bin     : Exact 8,000-word unseen benchmark (seed 20261119)
                          from tools/benchmark_unseen.py (excluded from training!)
  - train_eval.bin      : Training set with ZERO overlap with test_gold,
                          val_gold, or test_unseen (for honest held-out eval).
  - train_prod.bin      : Production training set using full Gold + Lexicon +
                          cleaned silver (still strictly excluding the 8,000
                          test_unseen benchmark so unseen metrics stay honest!).
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import random
import re
import struct
import sys
from typing import Dict, List, Set, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import rules as _rules
from nspc.core import neural_align as _na

DEVANAGARI_ONLY = re.compile(r"^[\u0900-\u097f]+$")
HAS_DIGIT = re.compile(r"[0-9\u0966-\u096f]")


def load_gold(path: str) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    with io.open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            w = (row.get("word") or "").strip()
            p = (row.get("phones") or "").strip()
            if w and p and not HAS_DIGIT.search(w):
                out[w] = p.split()
    return out


def load_lexicon(path: str) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            if not ln.strip() or ln.startswith("#"):
                continue
            parts = ln.rstrip("\n").split("\t")
            if len(parts) >= 2:
                w = parts[0].strip()
                p = parts[1].strip()
                if w and p and not HAS_DIGIT.search(w):
                    out[w] = p.split()
    return out


def load_google_gold(path: str) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    with io.open(path, encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            w = (row.get("word") or "").strip()
            p = (row.get("phones") or "").strip()
            if w and p and DEVANAGARI_ONLY.fullmatch(w):
                out[w] = p.split()
    return out


def load_word_list(path: str) -> List[str]:
    out: List[str] = []
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            if not ln.strip() or ln.startswith("#"):
                continue
            w = ln.rstrip("\n").split("\t", 1)[0].strip()
            if w and DEVANAGARI_ONLY.fullmatch(w) and not HAS_DIGIT.search(w):
                out.append(w)
    return out


def is_google_hindi_noise(word: str, gg_phones: List[str], rule_phones: List[str]) -> bool:
    """Filter out known systematic Google Gold Hindi-bias divergences where
    Standard Nepali deliberately disagrees with Google Gold:
      - final -य deletion (अक्षय -> ...y instead of ...y a)
      - final verb/participle deletion (-उन/-ुन, -एर/-ेर, -एन/-ेन, -इन/-िन)
        when the deterministic rule engine already identified a live-final verb
    We ONLY filter when the SOLE difference is that exact final-schwa drop;
    medial compound boundaries in Google Gold are preserved!
    """
    if len(rule_phones) == len(gg_phones) + 1 and rule_phones[:-1] == gg_phones and rule_phones[-1] == "a":
        if word.endswith((
            "य", "उन", "एर", "एन", "इन",
            "\u0947\u0928", "\u093f\u0928", "\u0947\u0930", "\u0941\u0928",
            "छन", "थिएन",
        )):
            return True
    return False


def encode_sample(
    word: str,
    target_phones: List[str],
    weight: float,
    use_rule_priors: bool = True,
    verify_roundtrip: bool = True,
):
    """Align `(word, target_phones)` and return encoded record tuple or None."""
    s, units = _na.extract_char_units(word)
    L = len(s)
    if L == 0 or L > _na.MAX_WORD_LEN:
        return None
    rule_phones, _, _ = _rules.g2p(word)
    r_al = _na.align_units_to_phones(units, rule_phones)
    if r_al is None:
        return None
    r_sw, r_va = r_al
    t_al = _na.align_units_to_phones(units, target_phones)
    if t_al is None:
        return None
    t_sw, t_va = t_al
    if verify_roundtrip:
        rec = _na.apply_decisions_to_rule_phones(units, rule_phones, t_sw, t_va)
        if rec != target_phones:
            return None
    char_ids, feats = _na.build_char_features(s, r_sw, r_va, use_rule_priors=use_rule_priors)
    sw_tgt = [t_sw.get(i, -1) for i in range(L)]
    va_tgt = [t_va.get(i, -1) for i in range(L)]
    r_sw_arr = [r_sw.get(i, -1) for i in range(L)]
    r_va_arr = [r_va.get(i, -1) for i in range(L)]
    return (word, s, weight, char_ids, feats, sw_tgt, va_tgt, r_sw_arr, r_va_arr)


def write_binary_dataset(path: str, records: list) -> None:
    """Write compact binary format `NSPC_DS1` for fast C++ loading."""
    with open(path, "wb") as f:
        f.write(b"NSPC_DS1")
        f.write(struct.pack("<II", len(records), _na.NUM_FEATURES))
        for _w, _s, weight, char_ids, feats, sw_tgt, va_tgt, r_sw, r_va in records:
            L = len(char_ids)
            f.write(struct.pack("<If", L, float(weight)))
            f.write(struct.pack(f"<{L}B", *char_ids))
            f.write(struct.pack(f"<{L}b", *sw_tgt))
            f.write(struct.pack(f"<{L}b", *va_tgt))
            f.write(struct.pack(f"<{L}b", *r_sw))
            f.write(struct.pack(f"<{L}b", *r_va))
            flat_feats = [val for row in feats for val in row]
            f.write(struct.pack(f"<{len(flat_feats)}f", *flat_feats))


def write_word_manifest(path: str, records: list) -> None:
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        for w, s, weight, *_ in records:
            f.write(f"{w}\t{s}\t{weight:.2f}\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="/tmp/nspc_neural_data")
    ap.add_argument("--recipe", choices=("general", "standard"), default="general")
    ap.add_argument("--no-rule-priors", action="store_true")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    use_priors = not args.no_rule_priors
    is_std = (args.recipe == "standard")

    gold = load_gold(os.path.join(ROOT, "data", "gold", "gold.tsv"))
    lex = load_lexicon(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"))
    gg = load_google_gold(os.path.join(ROOT, "data", "gold", "Google Gold.tsv"))
    standalone = load_word_list(os.path.join(ROOT, "nspc", "data", "standalone_words.tsv"))
    rel_hosts = load_word_list(os.path.join(ROOT, "nspc", "data", "relational_hosts.tsv"))

    # 1. Reproduce EXACT 8,000-word unseen benchmark (seed 20261119) -> LOCK OUT!
    unseen_candidates = sorted(
        w for w in gg if w not in gold and w not in lex
    )
    rng_unseen = random.Random(20261119)
    test_unseen_words = sorted(rng_unseen.sample(unseen_candidates, 8000))
    test_unseen_set = set(test_unseen_words)

    # 2. Deterministic split of Gold into test_gold (500), val_gold (300), train_gold (rest)
    gold_words_sorted = sorted(gold.keys())
    rng_gold = random.Random(20261206)
    rng_gold.shuffle(gold_words_sorted)
    test_gold_words = sorted(gold_words_sorted[:500])
    val_gold_words = sorted(gold_words_sorted[500:800])
    train_gold_words = sorted(gold_words_sorted[800:])

    test_gold_set = set(test_gold_words)
    val_gold_set = set(val_gold_words)
    eval_lockout = test_gold_set | val_gold_set | test_unseen_set
    prod_lockout = test_unseen_set  # Production still locks out the 8,000 unseen test!

    print(f"Loaded Gold={len(gold)}, Lex={len(lex)}, GoogleGold={len(gg)}")
    print(f"Locked-out sets: test_gold={len(test_gold_set)}, val_gold={len(val_gold_set)}, test_unseen={len(test_unseen_set)}")

    # Encode test & val splits
    def encode_pool(word_phone_pairs, weight, filter_noise=False):
        recs = []
        skipped_noise = 0
        skipped_align = 0
        for w, ph in word_phone_pairs:
            if filter_noise:
                rp, _, _ = _rules.g2p(w)
                if is_google_hindi_noise(w, ph, rp):
                    skipped_noise += 1
                    continue
            rec = encode_sample(w, ph, weight, use_rule_priors=use_priors, verify_roundtrip=True)
            if rec is not None:
                recs.append(rec)
            else:
                skipped_align += 1
        return recs, skipped_noise, skipped_align

    test_gold_recs, _, tg_skip = encode_pool([(w, gold[w]) for w in test_gold_words], 1.0)
    val_gold_recs, _, vg_skip = encode_pool([(w, gold[w]) for w in val_gold_words], 1.0)
    test_unseen_recs, _, tu_skip = encode_pool([(w, gg[w]) for w in test_unseen_words], 1.0)

    print(f"Encoded test_gold={len(test_gold_recs)} (skip {tg_skip}), val_gold={len(val_gold_recs)} (skip {vg_skip}), test_unseen={len(test_unseen_recs)} (skip {tu_skip})")

    # Encode training pools (recipe-weighted for genuine ensemble diversity)
    w_gold = 7.5 if is_std else 6.0
    w_lex = 3.5 if is_std else 3.0
    w_gg = 0.75 if is_std else 1.0
    w_dist = 0.55 if is_std else 0.4
    # A) Gold train
    tr_gold_recs, _, _ = encode_pool([(w, gold[w]) for w in train_gold_words], w_gold)
    # B) Lexicon (excluding Gold + eval_lockout)
    lex_only_eval = [(w, lex[w]) for w in sorted(lex) if w not in gold and w not in eval_lockout]
    tr_lex_recs, _, lex_skip = encode_pool(lex_only_eval, w_lex)
    # C) Cleaned Google Gold (excluding Gold + Lex + eval_lockout)
    gg_train_pairs = [
        (w, gg[w]) for w in sorted(gg)
        if w not in gold and w not in lex and w not in eval_lockout
    ]
    tr_gg_recs, gg_noise, gg_skip = encode_pool(gg_train_pairs, w_gg, filter_noise=True)
    # D) Engine-distilled unlabeled Nepali vocab (standalone + relational_hosts)
    seen_all = set(gold) | set(lex) | set(gg) | eval_lockout
    extra_words = sorted(set(standalone + rel_hosts) - seen_all)
    tr_distill_recs = []
    for w in extra_words:
        rp, _, _ = _rules.g2p(w)
        rec = encode_sample(w, rp, w_dist, use_rule_priors=use_priors, verify_roundtrip=True)
        if rec is not None:
            tr_distill_recs.append(rec)

    train_eval_recs = tr_gold_recs + tr_lex_recs + tr_gg_recs + tr_distill_recs
    # Shuffle deterministically
    random.Random(42 if not is_std else 142).shuffle(train_eval_recs)

    # Also build production training set (adds test_gold + val_gold back into training,
    # while STILL locking out ALL 8,000 test_unseen words!)
    extra_gold_prod, _, _ = encode_pool(
        [(w, gold[w]) for w in sorted(test_gold_set | val_gold_set)], w_gold
    )
    train_prod_recs = list(train_eval_recs) + extra_gold_prod
    random.Random(43 if not is_std else 143).shuffle(train_prod_recs)

    print(
        f"Train pools: gold={len(tr_gold_recs)}, lex={len(tr_lex_recs)} (skip {lex_skip}), "
        f"clean_gg={len(tr_gg_recs)} (noise_filtered={gg_noise}, skip={gg_skip}), "
        f"distilled={len(tr_distill_recs)}"
    )
    print(f"TOTAL train_eval={len(train_eval_recs)}, train_prod={len(train_prod_recs)}")

    # Verify ZERO overlap between train_eval and (test_gold | val_gold | test_unseen)
    tr_eval_words = {r[0] for r in train_eval_recs}
    assert tr_eval_words.isdisjoint(test_gold_set), "LEAK: test_gold in train_eval!"
    assert tr_eval_words.isdisjoint(val_gold_set), "LEAK: val_gold in train_eval!"
    assert tr_eval_words.isdisjoint(test_unseen_set), "LEAK: test_unseen in train_eval!"
    tr_prod_words = {r[0] for r in train_prod_recs}
    assert tr_prod_words.isdisjoint(test_unseen_set), "LEAK: test_unseen in train_prod!"
    print("LEAK CHECK: PASS (0 overlapping words!)")

    # Also identify non-loanword native verified_lexicon entries for clean Stage-2 Standard Nepali fine-tuning
    native_lex_words: Set[str] = set()
    with io.open(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"), encoding="utf-8") as fh:
        for ln in fh:
            if not ln.strip() or ln.startswith("#"):
                continue
            parts = ln.rstrip("\n").split("\t")
            if len(parts) >= 4 and parts[3] != "LOANWORD_PRONUNCIATION":
                native_lex_words.add(parts[0].strip())

    # Stage-2 fine-tuning pool: Gold (8.0x) + native non-loan lexicon (2.5x) +
    # 20% replay of clean Google Gold where engine & GG agree or medial-only diff (0.8x)
    ft_gold_eval = [(r[0], r[1], 8.0, *r[3:]) for r in tr_gold_recs]
    ft_lex_eval = [(r[0], r[1], 2.5, *r[3:]) for r in tr_lex_recs if r[0] in native_lex_words]
    rng_rep = random.Random(2026)
    gg_replay = rng_rep.sample(tr_gg_recs, min(6000, len(tr_gg_recs)))
    ft_gg_replay = [(r[0], r[1], 0.8, *r[3:]) for r in gg_replay]
    ft_eval_recs = ft_gold_eval + ft_lex_eval + ft_gg_replay
    random.Random(44).shuffle(ft_eval_recs)

    ft_extra_gold_prod = [(r[0], r[1], 8.0, *r[3:]) for r in extra_gold_prod]
    ft_prod_recs = list(ft_eval_recs) + ft_extra_gold_prod
    random.Random(45).shuffle(ft_prod_recs)

    assert {r[0] for r in ft_eval_recs}.isdisjoint(test_gold_set | val_gold_set | test_unseen_set)
    assert {r[0] for r in ft_prod_recs}.isdisjoint(test_unseen_set)
    print(f"Stage-2 FT pools: ft_eval={len(ft_eval_recs)} (gold={len(ft_gold_eval)}, native_lex={len(ft_lex_eval)}, gg_replay={len(ft_gg_replay)}), ft_prod={len(ft_prod_recs)}")

    prefix = "noprior_" if args.no_rule_priors else ""
    write_binary_dataset(os.path.join(args.out_dir, f"{prefix}train_eval.bin"), train_eval_recs)
    write_binary_dataset(os.path.join(args.out_dir, f"{prefix}train_prod.bin"), train_prod_recs)
    write_binary_dataset(os.path.join(args.out_dir, f"{prefix}ft_eval.bin"), ft_eval_recs)
    write_binary_dataset(os.path.join(args.out_dir, f"{prefix}ft_prod.bin"), ft_prod_recs)
    write_binary_dataset(os.path.join(args.out_dir, f"{prefix}val_gold.bin"), val_gold_recs)
    write_binary_dataset(os.path.join(args.out_dir, f"{prefix}test_gold.bin"), test_gold_recs)
    write_binary_dataset(os.path.join(args.out_dir, f"{prefix}test_unseen.bin"), test_unseen_recs)

    write_word_manifest(os.path.join(args.out_dir, f"{prefix}test_gold.tsv"), test_gold_recs)
    write_word_manifest(os.path.join(args.out_dir, f"{prefix}val_gold.tsv"), val_gold_recs)
    write_word_manifest(os.path.join(args.out_dir, f"{prefix}test_unseen.tsv"), test_unseen_recs)
    print(f"Wrote binary datasets to {args.out_dir}")


if __name__ == "__main__":
    main()
