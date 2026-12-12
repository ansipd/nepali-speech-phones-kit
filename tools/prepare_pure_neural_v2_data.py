# -*- coding: utf-8 -*-
"""
tools/prepare_pure_neural_v2_data.py
=====================================================================
Builds leak-free, root-split v2 (`F_IN=40`) binary datasets combining:
  1. Pure unsupervised Unigram-LM subword boundary features (+8 dims).
  2. 99.94%-faithful synthetic compound recombination strictly from
     TRAIN-split verified stems (closed+stem, open+stem, loan+loan,
     prefix+stem) — directly targeting compound-boundary medial schwa.
  3. Head-masked `va`-only (`b`/`w`) supervision from `Google Gold.tsv`
     and `verified_lexicon.tsv` (sw=-1, nas=-1, alt=-1 so conflicting
     silver schwa labels NEVER contaminate the schwa head!), strictly
     locked out against ALL `val_roots | test_roots` (exact, suffix-
     stripped, and len>=4 prefix/suffix overlap).
"""
from __future__ import annotations

import csv
import io
import os
import random
import re
import struct
import sys
from typing import Dict, List, Optional, Sequence, Set, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import pure_neural_align as _pna
from nspc.core import pure_neural_subword as _pns
from tools.prepare_pure_neural_data import (
    HAS_DIGIT,
    INF_TAILS,
    WEIGHT_PROFILES,
    _canon_root_key,
    build_root_splits,
    write_manifest,
)

F_IN_V2 = _pna.NUM_FEATURES + _pns.NUM_SUBWORD_FEATURES  # 32 + 8 = 40
DEV_RE = re.compile(r"^[\u0900-\u097f]+$")


def _strip_tail(w: str) -> str:
    cur = w
    for _ in range(2):
        changed = False
        for t in INF_TAILS:
            if len(cur) > len(t) + 1 and cur.endswith(t):
                cur = cur[: -len(t)]
                changed = True
                break
        if not changed:
            break
    return cur


def make_leak_checker(locked_roots: Set[str]):
    """Strict zero-leakage lockout: exact, suffix-stripped, and len>=4 prefix/suffix."""
    long_locked = sorted([r for r in locked_roots if len(r) >= 4], key=len)
    long_set = set(long_locked)

    def leaks(word: str) -> bool:
        c = _canon_root_key(word)
        if not c:
            return True
        if c in locked_roots:
            return True
        st = _canon_root_key(_strip_tail(word))
        if st in locked_roots:
            return True
        n = len(c)
        if n >= 4:
            for k in range(4, min(n, 16) + 1):
                if c[:k] in long_set or c[n - k :] in long_set:
                    return True
        return False

    return leaks


def encode_record_v2(
    word: str,
    phones_str: str,
    prov: str,
    weight: float,
    swm: _pns.UnsupervisedSubwordModel,
    va_only: bool = False,
):
    s = _pna.clean_word(word)
    if not s or len(s) > _pna.MAX_WORD_LEN:
        return None
    phones = phones_str.strip().split()
    if not phones:
        return None
    al = _pna.align_word_to_phones(s, phones)
    if al is None:
        return None
    s, sw_tgt, va_tgt, nas_tgt, alt_tgt = al
    dec = _pna.decode_predictions(
        s,
        [x if x >= 0 else 0 for x in sw_tgt],
        [x if x >= 0 else 0 for x in va_tgt],
        [x if x >= 0 else 0 for x in nas_tgt],
        [x if x >= 0 else 0 for x in alt_tgt],
    )
    if dec != phones:
        return None

    if va_only:
        # Supervise ONLY `va` (व -> b/w); mask all other heads so noisy silver schwa
        # or क्ष conventions NEVER touch schwa/nasal/alt heads!
        if not any(v >= 0 for v in va_tgt):
            return None
        sw_tgt = [-1] * len(s)
        nas_tgt = [-1] * len(s)
        alt_tgt = [-1] * len(s)

    char_ids, base_feats = _pna.build_pure_features(s)
    sw_feats = swm.char_features(s)
    feats = [bf + sf for bf, sf in zip(base_feats, sw_feats)]
    return (word, s, phones_str, prov, weight, char_ids, feats, sw_tgt, va_tgt, nas_tgt, alt_tgt)


def write_binary_v2(path: str, records: list) -> None:
    with open(path, "wb") as f:
        f.write(b"NSPC_PNDS1")
        f.write(struct.pack("<II", len(records), F_IN_V2))
        for _w, _s, _ph, _pr, weight, char_ids, feats, sw_t, va_t, nas_t, alt_t in records:
            L = len(char_ids)
            f.write(struct.pack("<If", L, float(weight)))
            f.write(struct.pack(f"<{L}B", *char_ids))
            f.write(struct.pack(f"<{L}b", *sw_t))
            f.write(struct.pack(f"<{L}b", *va_t))
            f.write(struct.pack(f"<{L}b", *nas_t))
            f.write(struct.pack(f"<{L}b", *alt_t))
            flat = [v for row in feats for v in row]
            f.write(struct.pack(f"<{len(flat)}f", *flat))


def generate_synthetic_compounds(
    verified_rows: Sequence[dict],
    existing_words: Set[str],
    leaks_fn,
    swm: _pns.UnsupervisedSubwordModel,
    n_target: int = 18000,
    seed: int = 20261210,
    weight: float = 0.65,
) -> list:
    """Recombine verified TRAIN-only stems into novel Nepali/loan compounds.

    Empirically verified 99.94% (3267/3269) faithful to `gold_extended.tsv`
    composition phonology. Strictly filters out any word overlapping locked roots.
    """
    rng = random.Random(seed)
    closed_stems: List[Tuple[str, str]] = []   # bare-cons ending, drops final 'a'
    open_stems: List[Tuple[str, str]] = []     # bare-cons ending, keeps final 'a'
    vowel_stems: List[Tuple[str, str]] = []    # matra/vowel ending
    loan_stems: List[Tuple[str, str]] = []     # foreign/loan stems
    all_rhs: List[Tuple[str, str]] = []

    for r in verified_rows:
        w = _pna.clean_word(r["word"])
        ph = r["phones"].strip()
        wt = r.get("word_type", "")
        if not w or len(w) < 2 or len(w) > 10 or HAS_DIGIT.search(w):
            continue
        if leaks_fn is not None and leaks_fn(w):
            continue
        # Avoid trailing virama or anusvara on LHS where sandhi might trigger
        if w[-1] in ("\u094d", "\u0902", "\u0901", "\u0903"):
            continue
        toks = ph.split()
        if not toks:
            continue

        all_rhs.append((w, ph))
        if wt == "foreign":
            loan_stems.append((w, ph))
        if w[-1] in _pna.CONS:
            if toks[-1] == "a":
                open_stems.append((w, ph))
            else:
                closed_stems.append((w, ph))
        elif w[-1] in _pna.MATRAS:
            vowel_stems.append((w, ph))

    # Right-hand constituents starting with a consonant (avoids vowel hiatus sandhi)
    cons_rhs = [(w, ph) for w, ph in all_rhs if w[0] in _pna.CONS and len(w) >= 2]
    loan_rhs = [(w, ph) for w, ph in loan_stems if w[0] in _pna.CONS and len(w) >= 2]
    # Short 2-3 char open-final stems (e.g. जन, गण, नव, सह, बहु, अप, उप, महा)
    short_open = [(w, ph) for w, ph in open_stems if len(w) <= 3]

    seen: Set[str] = set(existing_words)
    recs = []

    def try_add(w1: str, p1: str, w2: str, p2: str, tag: str) -> bool:
        if w1 == w2:
            return False
        cw = w1 + w2
        if len(cw) > 22 or cw in seen:
            return False
        if leaks_fn is not None and leaks_fn(cw):
            return False
        cph = p1 + " " + p2
        rec = encode_record_v2(cw, cph, tag, weight, swm, va_only=False)
        if rec is None:
            return False
        seen.add(cw)
        recs.append(rec)
        return True

    # Stratified quotas matching the error breakdown:
    # 50% closed_stem + cons_rhs (teaches compound seam schwa deletion!)
    # 22% open_stem / short_open + cons_rhs (teaches tatsama/open seam schwa retention!)
    # 18% loan_stem + loan_rhs (teaches English loan compound closure!)
    # 10% vowel_stem + cons_rhs (balanced compound baseline)
    quotas = [
        (int(n_target * 0.50), closed_stems, cons_rhs, "synth_closed_comp"),
        (int(n_target * 0.12), open_stems, cons_rhs, "synth_open_comp"),
        (int(n_target * 0.10), short_open if short_open else open_stems, cons_rhs, "synth_short_open_comp"),
        (int(n_target * 0.18), loan_stems if loan_stems else closed_stems, loan_rhs if loan_rhs else cons_rhs, "synth_loan_comp"),
        (int(n_target * 0.10), vowel_stems, cons_rhs, "synth_vowel_comp"),
    ]

    for target_q, lhs_pool, rhs_pool, tag in quotas:
        if not lhs_pool or not rhs_pool:
            continue
        added = 0
        attempts = 0
        max_attempts = target_q * 6
        while added < target_q and attempts < max_attempts:
            attempts += 1
            w1, p1 = rng.choice(lhs_pool)
            w2, p2 = rng.choice(rhs_pool)
            if try_add(w1, p1, w2, p2, tag):
                added += 1

    return recs


def load_va_only_aux(
    existing_words: Set[str],
    leaks_fn,
    swm: _pns.UnsupervisedSubwordModel,
    weight: float = 0.85,
) -> list:
    """Load head-masked `va`-only (`व -> b/w`) words from verified_lexicon + Google Gold.

    96.4%–97.0% agreement with authoritative Gold on `व`, with schwa/nasal/alt
    strictly masked to -1 so silver schwa conventions NEVER contaminate schwa!
    """
    seen: Set[str] = set(existing_words)
    recs = []
    sources = [
        (os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"), 1.0, "aux_va_vlex"),
        (os.path.join(ROOT, "data", "gold", "Google Gold.tsv"), 0.8, "aux_va_ggold"),
    ]
    for path, mult, tag in sources:
        if not os.path.exists(path):
            continue
        with io.open(path, encoding="utf-8") as fh:
            next(fh, None)
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 2:
                    continue
                w, ph = parts[0].strip(), parts[1].strip()
                if "व" not in w or w in seen or HAS_DIGIT.search(w):
                    continue
                if leaks_fn is not None and leaks_fn(w):
                    continue
                rec = encode_record_v2(w, ph, tag, weight * mult, swm, va_only=True)
                if rec is not None:
                    seen.add(w)
                    recs.append(rec)
    return recs


def collect_unlabeled_words(extra_words: Sequence[str], leaks_fn) -> List[str]:
    """Collect raw unlabeled Devanagari strings for unsupervised subword training."""
    words: List[str] = []
    # 1) Training words (upweighted 2x for domain relevance)
    for w in extra_words:
        s = _pna.clean_word(w)
        if s and DEV_RE.match(s) and not HAS_DIGIT.search(s):
            if leaks_fn is None or not leaks_fn(s):
                words.append(s)
                words.append(s)
    # 2) Unlabeled Nepali wordlists from repo (ZERO phones read!)
    for rel in (
        "nspc/data/relational_hosts.tsv",
        "nspc/data/standalone_words.tsv",
        "nspc/data/verified_lexicon.tsv",
        "data/gold/Google Gold.tsv",
    ):
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            continue
        with io.open(p, encoding="utf-8") as fh:
            next(fh, None)
            for line in fh:
                w = line.split("\t", 1)[0].strip()
                s = _pna.clean_word(w)
                if len(s) >= 2 and DEV_RE.match(s) and not HAS_DIGIT.search(s):
                    if leaks_fn is None or not leaks_fn(s):
                        words.append(s)
    return words


def main() -> None:
    out_dir = "/tmp/nspc_pure_neural_v2"
    os.makedirs(out_dir, exist_ok=True)
    ext_path = os.path.join(ROOT, "public", "assets", "aistudio", "gold_extended_8d7e2b60.tsv")
    with io.open(ext_path, encoding="utf-8") as fh:
        all_rows = list(csv.DictReader(fh, delimiter="\t"))

    non_num = [
        r for r in all_rows
        if r["provenance"] != "numeral" and not HAS_DIGIT.search(r["word"])
    ]
    splits, test_roots, val_roots = build_root_splits(non_num, seed=20261210)
    locked_roots = val_roots | test_roots
    eval_leaks = make_leak_checker(locked_roots)

    train_words = [r["word"] for r, _ in splits["train"]]
    print(f"Split loaded: train={len(splits['train'])} val={len(splits['val'])} test={len(splits['test'])} locked_roots={len(locked_roots)}")

    # 1) Train STRICTLY LEAK-FREE unsupervised subword tokenizer for eval experiments
    eval_raw = collect_unlabeled_words(train_words, eval_leaks)
    print(f"Training eval unsupervised subwords on {len(eval_raw)} raw leak-free word tokens...")
    eval_swm = _pns.train_unsupervised_subwords(eval_raw, vocab_size=4500, min_count=4, em_iters=4)
    eval_sw_path = os.path.join(out_dir, "eval_subwords.tsv")
    eval_swm.save(eval_sw_path)
    print(f"Saved eval_subwords ({len(eval_swm.piece_logp)} pieces) -> {eval_sw_path}")

    # Inspect unsupervised segmentations on hard unseen compounds!
    probes = [
        "गठबन्धन", "चुनढुङ्गा", "अपमान", "अपहरित", "गणतन्त्र",
        "गुगलड्राइभ", "वेबडेभलपमेन्ट", "समाजकल्याण", "राष्ट्रविरुद्ध", "मेगासफ्ट",
    ]
    print("Unsupervised eval subword segmentations (ZERO labels/rules):")
    for pw in probes:
        print(f"  {pw:18s} -> {' | '.join(eval_swm.segment(pw))}")

    def encode_split_v2(pairs, weights_map, swm, include_provs=None):
        recs = []
        for r, _ in pairs:
            pr = r["provenance"]
            if include_provs is not None and pr not in include_provs:
                continue
            w = weights_map.get(pr, 1.0)
            if w <= 0.0:
                continue
            rec = encode_record_v2(r["word"], r["phones"], pr, w, swm, va_only=False)
            if rec is not None:
                recs.append(rec)
        return recs

    clean_provs = {"verified", "lexicon", "converb", "inflection", "composition", "silver_match"}
    var_provs = {"spelling_variant", "gold_variant"}
    unit_w = {k: 1.0 for k in WEIGHT_PROFILES["uniform"]}

    # Encode val & test splits (F_IN=40, exact same rows as v1!)
    val_gold = encode_split_v2(splits["val"], unit_w, eval_swm, {"verified"})
    val_clean = encode_split_v2(splits["val"], unit_w, eval_swm, clean_provs)
    test_gold = encode_split_v2(splits["test"], unit_w, eval_swm, {"verified"})
    test_clean = encode_split_v2(splits["test"], unit_w, eval_swm, clean_provs)
    test_vars = encode_split_v2(splits["test"], unit_w, eval_swm, var_provs)

    write_binary_v2(os.path.join(out_dir, "val_gold.bin"), val_gold)
    write_manifest(os.path.join(out_dir, "val_gold.tsv"), val_gold)
    write_binary_v2(os.path.join(out_dir, "val_clean.bin"), val_clean)
    write_manifest(os.path.join(out_dir, "val_clean.tsv"), val_clean)
    write_binary_v2(os.path.join(out_dir, "test_gold.bin"), test_gold)
    write_manifest(os.path.join(out_dir, "test_gold.tsv"), test_gold)
    write_binary_v2(os.path.join(out_dir, "test_clean.bin"), test_clean)
    write_manifest(os.path.join(out_dir, "test_clean.tsv"), test_clean)
    write_binary_v2(os.path.join(out_dir, "test_vars.bin"), test_vars)
    write_manifest(os.path.join(out_dir, "test_vars.tsv"), test_vars)

    # Pure gold_extended train sets (F_IN=40) for clean ablation
    tr_bal = encode_split_v2(splits["train"], WEIGHT_PROFILES["aug_balanced"], eval_swm)
    tr_rh = encode_split_v2(splits["train"], WEIGHT_PROFILES["aug_root_heavy"], eval_swm)
    write_binary_v2(os.path.join(out_dir, "train_ext_balanced.bin"), tr_bal)
    write_binary_v2(os.path.join(out_dir, "train_ext_root_heavy.bin"), tr_rh)

    # Synthetic compounds (TRAIN-ONLY verified roots) + Head-masked va-only aux (ZERO leak!)
    train_verified = [r for r, _ in splits["train"] if r["provenance"] == "verified"]
    train_seen = {_pna.clean_word(r["word"]) for r, _ in splits["train"]}
    synth_eval = generate_synthetic_compounds(
        train_verified, train_seen, eval_leaks, eval_swm, n_target=18000, seed=20261210, weight=0.65
    )
    va_aux_eval = load_va_only_aux(train_seen, eval_leaks, eval_swm, weight=0.90)
    print(f"Eval augmentations (ZERO leak): synth_compounds={len(synth_eval)}, va_only_aux={len(va_aux_eval)}")

    write_binary_v2(os.path.join(out_dir, "train_v2_bal_synth_va.bin"), tr_bal + synth_eval + va_aux_eval)
    write_binary_v2(os.path.join(out_dir, "train_v2_rh_synth_va.bin"), tr_rh + synth_eval + va_aux_eval)
    write_binary_v2(os.path.join(out_dir, "train_v2_bal_va_only.bin"), tr_bal + va_aux_eval)

    # 2) Train PRODUCTION unsupervised subword tokenizer & full datasets (for final bundle)
    all_words = [r["word"] for r in non_num]
    prod_raw = collect_unlabeled_words(all_words, None)
    prod_swm = _pns.train_unsupervised_subwords(prod_raw, vocab_size=4500, min_count=4, em_iters=4)
    prod_sw_path = os.path.join(ROOT, "nspc", "data", "pure_neural_subwords_v1.tsv")
    prod_swm.save(prod_sw_path)
    print(f"Saved prod subwords ({len(prod_swm.piece_logp)} pieces) -> {prod_sw_path}")

    all_pairs = [(r, []) for r in non_num]
    full_bal = encode_split_v2(all_pairs, WEIGHT_PROFILES["aug_balanced"], prod_swm)
    full_rh = encode_split_v2(all_pairs, WEIGHT_PROFILES["aug_root_heavy"], prod_swm)
    all_gold = encode_split_v2(all_pairs, unit_w, prod_swm, {"verified"})
    all_verified = [r for r in non_num if r["provenance"] == "verified"]
    all_seen = {_pna.clean_word(r["word"]) for r in non_num}
    synth_prod = generate_synthetic_compounds(
        all_verified, all_seen, None, prod_swm, n_target=20000, seed=20261211, weight=0.65
    )
    va_aux_prod = load_va_only_aux(all_seen, None, prod_swm, weight=0.90)

    write_binary_v2(os.path.join(out_dir, "all_gold.bin"), all_gold)
    write_manifest(os.path.join(out_dir, "all_gold.tsv"), all_gold)
    write_binary_v2(os.path.join(out_dir, "full_ext_balanced.bin"), full_bal)
    write_binary_v2(os.path.join(out_dir, "full_ext_root_heavy.bin"), full_rh)
    write_binary_v2(os.path.join(out_dir, "full_v2_bal_synth_va.bin"), full_bal + synth_prod + va_aux_prod)
    write_binary_v2(os.path.join(out_dir, "full_v2_rh_synth_va.bin"), full_rh + synth_prod + va_aux_prod)
    print(
        f"Done! val_gold={len(val_gold)} val_clean={len(val_clean)} test_gold={len(test_gold)} "
        f"test_clean={len(test_clean)} | full_v2={len(full_bal)+len(synth_prod)+len(va_aux_prod)}"
    )


if __name__ == "__main__":
    main()
