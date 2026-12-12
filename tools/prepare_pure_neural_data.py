# -*- coding: utf-8 -*-
"""
tools/prepare_pure_neural_data.py
=====================================================================
Builds 100% leak-free, ROOT-LEVEL split binary datasets (`NSPC_PNDS1`)
from the rebuilt authoritative `gold_extended.tsv` (28,475 rows) and
`gold.tsv` (3,721 rows) for training and evaluating the NSPC Pure Neural
Conformer G2P model (`NSPC_PN1`).

Split hygiene (zero root leakage):
  - Extracts canonical roots for every row from `source` metadata +
    inflectional suffix stripping (linking inflections, compounds,
    converbs, spelling_variant, and gold_variant to their roots).
  - Splits canonical roots 80% train / 10% val / 10% test (seed 20261210).
  - Keeps ALL derivations of a root on the same side.
  - Excludes any compound A+B from train if EITHER A or B is in val/test.
  - Keeps `spelling_variant` and `gold_variant` strictly as train-only
    augmentation (never mixed into clean val/test metrics, and evaluated
    separately as variant robustness).
  - Supports multiple provenance curricula (strict core vs full+variants)
    and production training (90% train+val, still locking out 10% test,
    or 100% full production bundle).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import random
import re
import struct
import sys
from collections import Counter, defaultdict
from typing import Dict, List, Set, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import pure_neural_align as _pna

HAS_DIGIT = re.compile(r"[0-9\u0966-\u096f]")

INF_TAILS = sorted([
    "हरूको", "हरुको", "हरूका", "हरुका", "हरूकी", "हरुकी", "हरूलाई", "हरुलाई",
    "हरूमा", "हरुमा", "हरूले", "हरुले", "हरूसँग", "हरुसँग", "हरूबाट", "हरुबाट",
    "हरूद्वारा", "हरुद्वारा", "हरूदेखि", "हरुदेखि", "हरूसम्म", "हरुसम्म",
    "हरूमध्ये", "हरूप्रति", "हरूभित्र", "हरूमाथि", "हरूबिना", "हरूविना",
    "सम्मको", "सम्मका", "सम्मकी", "भित्रको", "भित्रका", "माथिको", "माथिका",
    "बाटको", "देखिको", "अनुसारको", "अनुसारका", "अनुसार",
    "हरू", "हरु", "द्वारा", "लाई", "लाइ", "बाट", "देखि", "सम्म", "सँग", "संग",
    "प्रति", "भित्र", "माथि", "बिना", "विना", "समेत", "भन्दा", "मार्फत", "मार्फत्",
    "मा", "ले", "को", "का", "की", "मै", "कै", "नै", "पो", "नि",
], key=len, reverse=True)

# Orthographic canonicalizer ONLY for root-leakage clustering (ensures e.g.
# विकास/बिकास or अनुकूल/अनुकुल never get assigned to opposite sides of a split)
def _canon_root_key(w: str) -> str:
    s = _pna.clean_word(w)
    return (
        s.replace("ब", "व")
         .replace("श", "स").replace("ष", "स")
         .replace("ी", "ि").replace("ू", "ु")
         .replace("ँ", "ं")
    )


def build_root_splits(
    rows: List[dict],
    seed: int = 20261210,
    val_frac: float = 0.10,
    test_frac: float = 0.10,
):
    """Split all non-numeral rows by canonical root with zero leakage."""
    all_base_words = {
        r["word"] for r in rows if r["provenance"] in ("verified", "lexicon")
    }

    def strip_to_known_root(w: str) -> str:
        cur = w
        for _ in range(2):
            changed = False
            for t in INF_TAILS:
                if len(cur) > len(t) + 1 and cur.endswith(t):
                    cand = cur[:-len(t)]
                    if cand in all_base_words:
                        cur = cand
                        changed = True
                        break
            if not changed:
                break
        return cur

    def extract_roots(row: dict) -> List[str]:
        w = row["word"]
        p = row["provenance"]
        s = row["source"]
        if p == "inflection":
            if s.startswith("Gold base +"):
                suf = s.split("+", 1)[1].strip()
                base = w[:-len(suf)] if suf and w.endswith(suf) else strip_to_known_root(w)
                return [_canon_root_key(strip_to_known_root(base))]
            if "+" in s:
                base = s.split("+", 1)[0].strip()
                return [_canon_root_key(strip_to_known_root(base))]
        elif p == "composition":
            if "+" in s:
                roots = []
                for pt in s.split("+"):
                    r = re.sub(r"\([^)]*\)", "", pt).strip()
                    if r:
                        roots.append(_canon_root_key(strip_to_known_root(r)))
                if roots:
                    return roots
        elif p == "spelling_variant":
            m = re.match(r"Gold\s+(\S+)\s+variant", s)
            if m:
                return [_canon_root_key(strip_to_known_root(m.group(1)))]
        elif p == "gold_variant":
            m = re.match(r"spelling variant of Gold\s+(\S+)", s)
            if m:
                return [_canon_root_key(strip_to_known_root(m.group(1)))]
        elif p == "converb":
            m = re.search(r"stem\s+(\S+)\s+evidenced", s)
            if m:
                return [_canon_root_key(strip_to_known_root(m.group(1)))]
        return [_canon_root_key(strip_to_known_root(w))]

    comp_b_freq: Counter = Counter()
    gold_roots_set: Set[str] = set()
    all_roots_set: Set[str] = set()
    row_roots: List[List[str]] = []

    for r in rows:
        rts = extract_roots(r)
        row_roots.append(rts)
        for rt in rts:
            all_roots_set.add(rt)
        if r["provenance"] == "verified":
            gold_roots_set.add(rts[0])
        elif r["provenance"] == "composition" and len(rts) >= 2:
            comp_b_freq[rts[1]] += 1

    # High-frequency closed-class postpositions used as compound right-hand tails
    # (>=40 compounds) stay in train so holding out 'बाट' doesn't discard 534 compounds.
    closed_postp = {rt for rt, c in comp_b_freq.items() if c >= 40}

    rng = random.Random(seed)
    gold_roots = sorted(gold_roots_set)
    other_roots = sorted(all_roots_set - gold_roots_set)

    splittable_gold = [rt for rt in gold_roots if rt not in closed_postp]
    rng.shuffle(splittable_gold)
    n_test_g = int(round(test_frac * len(gold_roots)))
    n_val_g = int(round(val_frac * len(gold_roots)))
    test_roots = set(splittable_gold[:n_test_g])
    val_roots = set(splittable_gold[n_test_g:n_test_g + n_val_g])

    splittable_other = [rt for rt in other_roots if rt not in closed_postp]
    rng.shuffle(splittable_other)
    n_test_o = int(round(test_frac * len(other_roots)))
    n_val_o = int(round(val_frac * len(other_roots)))
    test_roots |= set(splittable_other[:n_test_o])
    val_roots |= set(splittable_other[n_test_o:n_test_o + n_val_o])

    splits: Dict[str, List[Tuple[dict, List[str]]]] = {
        "train": [], "val": [], "test": [], "drop_both": [],
    }
    for r, rts in zip(rows, row_roots):
        rt_set = set(rts)
        in_t = bool(rt_set & test_roots)
        in_v = bool(rt_set & val_roots)
        if in_t and in_v:
            splits["drop_both"].append((r, rts))
        elif in_t:
            splits["test"].append((r, rts))
        elif in_v:
            splits["val"].append((r, rts))
        else:
            splits["train"].append((r, rts))

    # Strict zero-leakage assertions!
    train_root_bag = {rt for _r, rts in splits["train"] for rt in rts}
    assert train_root_bag.isdisjoint(test_roots), "LEAK: test root in train!"
    assert train_root_bag.isdisjoint(val_roots), "LEAK: val root in train!"
    train_words = {r["word"] for r, _ in splits["train"]}
    val_words = {r["word"] for r, _ in splits["val"]}
    test_words = {r["word"] for r, _ in splits["test"]}
    assert train_words.isdisjoint(val_words), "LEAK: word overlap train/val!"
    assert train_words.isdisjoint(test_words), "LEAK: word overlap train/test!"
    assert val_words.isdisjoint(test_words), "LEAK: word overlap val/test!"

    return splits, test_roots, val_roots


def encode_row(word: str, phones_str: str, weight: float, prov: str):
    phones = phones_str.split()
    al = _pna.align_word_to_phones(word, phones)
    if al is None:
        return None
    s, sw_tgt, va_tgt, nas_tgt, alt_tgt = al
    # Verify 100% lossless round-trip!
    dec = _pna.decode_predictions(
        s,
        [x if x >= 0 else 0 for x in sw_tgt],
        [x if x >= 0 else 0 for x in va_tgt],
        [x if x >= 0 else 0 for x in nas_tgt],
        [x if x >= 0 else 0 for x in alt_tgt],
    )
    if dec != phones:
        return None
    char_ids, feats = _pna.build_pure_features(s)
    return (word, s, phones_str, prov, weight, char_ids, feats, sw_tgt, va_tgt, nas_tgt, alt_tgt)


def write_binary_dataset(path: str, records: list) -> None:
    """Write compact binary format `NSPC_PNDS1` for fast C++17 OpenMP training."""
    with open(path, "wb") as f:
        f.write(b"NSPC_PNDS1")
        f.write(struct.pack("<II", len(records), _pna.NUM_FEATURES))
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


def write_manifest(path: str, records: list) -> None:
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("word\tclean\tphones\tprovenance\tweight\n")
        for w, s, ph, pr, weight, *_ in records:
            f.write(f"{w}\t{s}\t{ph}\t{pr}\t{weight:.3f}\n")


# Provenance sample weight profiles for curriculum experiments
WEIGHT_PROFILES: Dict[str, Dict[str, float]] = {
    # Strict curriculum: verified + lexicon + converb + inflection + composition + silver (NO variants)
    "strict": {
        "verified": 4.0,
        "lexicon": 3.0,
        "converb": 2.5,
        "composition": 2.0,
        "inflection": 0.8,
        "silver_match": 1.5,
        "spelling_variant": 0.0,
        "gold_variant": 0.0,
    },
    # Balanced + variant augmentation (variants ONLY on train roots!)
    "aug_balanced": {
        "verified": 4.0,
        "lexicon": 3.0,
        "converb": 2.5,
        "composition": 2.0,
        "inflection": 0.85,
        "silver_match": 1.5,
        "spelling_variant": 1.5,
        "gold_variant": 1.5,
    },
    # Gold-focused + variant augmentation (higher emphasis on unique roots)
    "aug_root_heavy": {
        "verified": 6.0,
        "lexicon": 4.0,
        "converb": 3.0,
        "composition": 2.5,
        "inflection": 0.6,
        "silver_match": 2.0,
        "spelling_variant": 1.8,
        "gold_variant": 1.8,
    },
    # Uniform (ablation baseline: all non-zero provenances equal weight 1.0)
    "uniform": {
        "verified": 1.0,
        "lexicon": 1.0,
        "converb": 1.0,
        "composition": 1.0,
        "inflection": 1.0,
        "silver_match": 1.0,
        "spelling_variant": 1.0,
        "gold_variant": 1.0,
    },
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--extended",
        default=os.path.join(ROOT, "public", "assets", "aistudio", "gold_extended_8d7e2b60.tsv"),
    )
    ap.add_argument(
        "--gold",
        default=os.path.join(ROOT, "public", "assets", "aistudio", "gold_4741f1a2.tsv"),
    )
    ap.add_argument("--out-dir", default="/tmp/nspc_pure_neural_data")
    ap.add_argument("--seed", type=int, default=20261210)
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)

    with io.open(args.extended, encoding="utf-8") as fh:
        all_rows = list(csv.DictReader(fh, delimiter="\t"))
    with io.open(args.gold, encoding="utf-8") as fh:
        gold_rows = list(csv.DictReader(fh, delimiter="\t"))

    # Verify verified block == gold.tsv
    gold_map = {r["word"]: r["phones"] for r in gold_rows}
    ver_map = {r["word"]: r["phones"] for r in all_rows if r["provenance"] == "verified"}
    assert gold_map == ver_map, "Mismatch between gold.tsv and verified block in gold_extended.tsv!"

    non_num = [
        r for r in all_rows
        if r["provenance"] != "numeral" and not HAS_DIGIT.search(r["word"])
    ]
    print(f"Loaded {len(all_rows)} rows ({len(non_num)} non-numeral Devanagari, {len(gold_rows)} Gold)")

    splits, test_roots, val_roots = build_root_splits(non_num, seed=args.seed)

    def encode_split(pairs, weights_map, include_provs=None):
        recs = []
        skipped = 0
        for r, _rts in pairs:
            pr = r["provenance"]
            if include_provs is not None and pr not in include_provs:
                continue
            w = weights_map.get(pr, 1.0)
            if w <= 0.0:
                continue
            enc = encode_row(r["word"], r["phones"], w, pr)
            if enc is not None:
                recs.append(enc)
            else:
                skipped += 1
        return recs, skipped

    clean_provs = {"verified", "lexicon", "converb", "inflection", "composition", "silver_match"}
    var_provs = {"spelling_variant", "gold_variant"}
    unit_w = {k: 1.0 for k in clean_provs | var_provs}

    # Build clean validation and test sets (GOLD-only, CLEAN-all, and VARIANTS)
    val_gold, vg_sk = encode_split(splits["val"], unit_w, {"verified"})
    val_clean, vc_sk = encode_split(splits["val"], unit_w, clean_provs)
    val_vars, _ = encode_split(splits["val"], unit_w, var_provs)

    test_gold, tg_sk = encode_split(splits["test"], unit_w, {"verified"})
    test_clean, tc_sk = encode_split(splits["test"], unit_w, clean_provs)
    test_vars, _ = encode_split(splits["test"], unit_w, var_provs)

    print(
        f"VAL  (10% roots): gold={len(val_gold)} (skip {vg_sk}), "
        f"clean={len(val_clean)} (skip {vc_sk}), variants={len(val_vars)}"
    )
    print(
        f"TEST (10% roots): gold={len(test_gold)} (skip {tg_sk}), "
        f"clean={len(test_clean)} (skip {tc_sk}), variants={len(test_vars)}"
    )

    write_binary_dataset(os.path.join(args.out_dir, "val_gold.bin"), val_gold)
    write_binary_dataset(os.path.join(args.out_dir, "val_clean.bin"), val_clean)
    write_binary_dataset(os.path.join(args.out_dir, "test_gold.bin"), test_gold)
    write_binary_dataset(os.path.join(args.out_dir, "test_clean.bin"), test_clean)
    write_binary_dataset(os.path.join(args.out_dir, "test_vars.bin"), test_vars)

    write_manifest(os.path.join(args.out_dir, "val_gold.tsv"), val_gold)
    write_manifest(os.path.join(args.out_dir, "val_clean.tsv"), val_clean)
    write_manifest(os.path.join(args.out_dir, "test_gold.tsv"), test_gold)
    write_manifest(os.path.join(args.out_dir, "test_clean.tsv"), test_clean)
    write_manifest(os.path.join(args.out_dir, "test_vars.tsv"), test_vars)

    # Build all curriculum training datasets (strictly from train roots only!)
    for prof_name, wmap in WEIGHT_PROFILES.items():
        tr_recs, tr_sk = encode_split(splits["train"], wmap)
        random.Random(args.seed + hash(prof_name) % 10000).shuffle(tr_recs)
        write_binary_dataset(os.path.join(args.out_dir, f"train_{prof_name}.bin"), tr_recs)
        print(f"TRAIN [{prof_name:14s}]: n={len(tr_recs)} (skip {tr_sk})")

    # Also build 90% train+val dataset (still locking out 10% test roots!) and 100% full dataset
    # for final production ensemble training after ALL model selection is finished!
    tv_pairs = splits["train"] + splits["val"]
    for prof_name in ("aug_balanced", "aug_root_heavy"):
        tv_recs, _ = encode_split(tv_pairs, WEIGHT_PROFILES[prof_name])
        random.Random(args.seed + 777 + hash(prof_name) % 1000).shuffle(tv_recs)
        write_binary_dataset(os.path.join(args.out_dir, f"trainval_{prof_name}.bin"), tv_recs)

        full_recs, _ = encode_split(
            splits["train"] + splits["val"] + splits["test"] + splits["drop_both"],
            WEIGHT_PROFILES[prof_name],
        )
        random.Random(args.seed + 888 + hash(prof_name) % 1000).shuffle(full_recs)
        write_binary_dataset(os.path.join(args.out_dir, f"full_{prof_name}.bin"), full_recs)

    # Build strictly leak-free auxiliary pretraining pool from Google Gold + verified_lexicon
    # (for Stage-1 representation pretraining ONLY; Stage-2 fine-tunes exclusively on gold_extended!).
    # STRICT ZERO LEAKAGE: any word whose canonical root OR stripped root OR exact word
    # matches val_roots, test_roots, val_words, or test_words is locked out!
    val_test_roots = test_roots | val_roots
    val_test_long = {rt for rt in val_test_roots if len(rt) >= 4}
    val_test_words = {r["word"] for r, _ in splits["val"] + splits["test"]}
    train_ext_words = {r["word"] for r, _ in splits["train"]}

    def _leaks_val_test(w: str) -> bool:
        if w in val_test_words:
            return True
        cw = _canon_root_key(w)
        if cw in val_test_roots:
            return True
        cur = w
        for _ in range(2):
            changed = False
            for t in INF_TAILS:
                if len(cur) > len(t) + 1 and cur.endswith(t):
                    cur = cur[:-len(t)]
                    if _canon_root_key(cur) in val_test_roots:
                        return True
                    changed = True
                    break
            if not changed:
                break
        # Block ANY compound or derivative containing a len>=4 val/test root as prefix or suffix
        for k in range(4, len(cw)):
            if cw[:k] in val_test_long or cw[len(cw) - k:] in val_test_long:
                return True
        return False

    def _is_hindi_final_drop(w: str, phones: List[str]) -> bool:
        if not phones or phones[-1] == "a":
            return False
        return w.endswith((
            "य", "उन", "एर", "एन", "इन",
            "\u0947\u0928", "\u093f\u0928", "\u0947\u0930", "\u0941\u0928",
            "छन", "थिएन",
        ))

    def _encode_aux_row(word: str, phones_str: str, weight: float, prov: str, mask_ksha: bool):
        enc = encode_row(word, phones_str, weight, prov)
        if enc is None:
            return None
        if mask_ksha and "क्ष" in word:
            w, s, ph, pr, wt, cids, fts, sw_t, va_t, nas_t, alt_t = enc
            alt_m = list(alt_t)
            for idx in range(len(s) - 2):
                if s[idx:idx + 3] == "क्ष":
                    alt_m[idx + 2] = -1
            return (w, s, ph, pr, wt, cids, fts, sw_t, va_t, nas_t, alt_m)
        return enc

    aux_recs_eval = []
    aux_seen: Set[str] = set(train_ext_words) | val_test_words
    lex_path = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
    gg_path = os.path.join(ROOT, "data", "gold", "Google Gold.tsv")
    dev_only = re.compile(r"^[\u0900-\u097f]+$")

    # 1) verified_lexicon (strictly root-, prefix-, and suffix-disjoint from val/test)
    if os.path.exists(lex_path):
        with io.open(lex_path, encoding="utf-8") as fh:
            for ln in fh:
                if not ln.strip() or ln.startswith("#"):
                    continue
                parts = ln.rstrip("\n").split("\t")
                if len(parts) < 2:
                    continue
                w, ph = parts[0].strip(), parts[1].strip()
                if not w or not ph or not dev_only.fullmatch(w) or HAS_DIGIT.search(w):
                    continue
                if w in aux_seen or _leaks_val_test(w):
                    continue
                enc = _encode_aux_row(w, ph, 1.5, "aux_lex", mask_ksha=True)
                if enc is not None:
                    aux_recs_eval.append(enc)
                    aux_seen.add(w)

    # 2) Google Gold Silver (strictly root-, prefix-, and suffix-disjoint from val/test)
    gg_added = 0
    gg_filtered = 0
    if os.path.exists(gg_path):
        with io.open(gg_path, encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                w = (row.get("word") or "").strip()
                ph = (row.get("phones") or "").strip()
                if not w or not ph or not dev_only.fullmatch(w) or HAS_DIGIT.search(w):
                    continue
                if w in aux_seen or _leaks_val_test(w):
                    continue
                if _is_hindi_final_drop(w, ph.split()):
                    gg_filtered += 1
                    continue
                enc = _encode_aux_row(w, ph, 0.75, "aux_gg", mask_ksha=True)
                if enc is not None:
                    aux_recs_eval.append(enc)
                    aux_seen.add(w)
                    gg_added += 1

    # Combine Stage-1 Pretrain pool = train_aug_balanced + leak-free aux
    tr_bal, _ = encode_split(splits["train"], WEIGHT_PROFILES["aug_balanced"])
    pretrain_eval = tr_bal + aux_recs_eval
    random.Random(args.seed + 555).shuffle(pretrain_eval)
    assert {r[0] for r in pretrain_eval}.isdisjoint(val_test_words), "LEAK in pretrain_eval!"
    write_binary_dataset(os.path.join(args.out_dir, "pretrain_eval.bin"), pretrain_eval)
    print(
        f"PRETRAIN_EVAL: n={len(pretrain_eval)} (train_ext={len(tr_bal)}, "
        f"aux_total={len(aux_recs_eval)}, gg_added={gg_added}, gg_hindi_filtered={gg_filtered})"
    )

    # Full production pretrain pool (all gold_extended + non-overlapping aux, for final prod model ONLY)
    full_bal, _ = encode_split(
        splits["train"] + splits["val"] + splits["test"] + splits["drop_both"],
        WEIGHT_PROFILES["aug_balanced"],
    )
    pretrain_prod = full_bal + aux_recs_eval
    random.Random(args.seed + 556).shuffle(pretrain_prod)
    write_binary_dataset(os.path.join(args.out_dir, "pretrain_prod.bin"), pretrain_prod)

    # Full verified Gold (all 3,710 non-digit Gold words) for reference evaluation
    all_gold_recs, ag_sk = encode_split(
        [(r, []) for r in non_num if r["provenance"] == "verified"], unit_w
    )
    write_binary_dataset(os.path.join(args.out_dir, "all_gold.bin"), all_gold_recs)
    write_manifest(os.path.join(args.out_dir, "all_gold.tsv"), all_gold_recs)

    meta = {
        "seed": args.seed,
        "total_non_num": len(non_num),
        "val_gold": len(val_gold),
        "val_clean": len(val_clean),
        "test_gold": len(test_gold),
        "test_clean": len(test_clean),
        "test_vars": len(test_vars),
        "pretrain_eval": len(pretrain_eval),
        "all_gold": len(all_gold_recs),
        "all_gold_skipped": ag_sk,
        "n_test_roots": len(test_roots),
        "n_val_roots": len(val_roots),
    }
    with io.open(os.path.join(args.out_dir, "split_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print("ROOT-LEVEL LEAK CHECK: PASS (0 overlapping roots or words!)")


if __name__ == "__main__":
    main()
