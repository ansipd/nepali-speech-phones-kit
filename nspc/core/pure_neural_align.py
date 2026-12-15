# -*- coding: utf-8 -*-
"""
nspc/core/pure_neural_align.py
=====================================================================
Zero-rule, pure-orthographic Unicode Devanagari grapheme alignment,
20-dim script-structure features, and direct neural-logit decoder for
the NSPC Pure Neural Conformer G2P (`NSPC_PN1`).

ZERO phonological rules, ZERO lexicon lookups, ZERO word lists, ZERO
prefix/suffix dictionaries, ZERO rule priors.

Every context-dependent phonetic decision in Nepali Devanagari is
predicted end-to-end by four neural heads at each character position:
  1) schwa (3 classes): 0=DROP, 1=KEEP 'a', 2=KEEP 'a~'
  2) va    (2 classes): 0='b',  1='w'
  3) nasal (2 classes): 0=oral, 1=nasalized ('~')
  4) alt   (5 classes): context-dependent emissions for क्ष, ं, य, ए, ओ, ग, ण, ः
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

# Fixed pure Devanagari Unicode vocabulary (size 80).
# 0 = <PAD>, 1 = <UNK>, 2.. = Devanagari codepoints + ZWNJ/ZWJ.
_VOCAB_CHARS: List[str] = [
    "<PAD>", "<UNK>",
    # Signs & independent vowels
    "\u0901", "\u0902", "\u0903",
    "\u0905", "\u0906", "\u0907", "\u0908", "\u0909", "\u090a",
    "\u090b", "\u090f", "\u0910", "\u0913", "\u0914", "\u090d", "\u0911",
    # Consonants
    "\u0915", "\u0916", "\u0917", "\u0918", "\u0919",
    "\u091a", "\u091b", "\u091c", "\u091d", "\u091e",
    "\u091f", "\u0920", "\u0921", "\u0922", "\u0923",
    "\u0924", "\u0925", "\u0926", "\u0927", "\u0928",
    "\u092a", "\u092b", "\u092c", "\u092d", "\u092e",
    "\u092f", "\u0930", "\u0932", "\u0935",
    "\u0936", "\u0937", "\u0938", "\u0939",
    # Nukta & extended
    "\u093c", "\u093d",
    "\u0958", "\u0959", "\u095a", "\u095b", "\u095c", "\u095d", "\u095e", "\u095f",
    # Dependent vowel matras & virama
    "\u093e", "\u093f", "\u0940", "\u0941", "\u0942",
    "\u0943", "\u0944", "\u0945", "\u0947", "\u0948",
    "\u0949", "\u094b", "\u094c", "\u094d",
    # Joiners / hyphen / misc
    "\u200c", "\u200d", "-", ".",
]
VOCAB_SIZE = 80
CHAR_TO_ID: Dict[str, int] = {ch: idx for idx, ch in enumerate(_VOCAB_CHARS)}
MAX_WORD_LEN = 48
NUM_FEATURES = 32

# Number of classes per neural head
NUM_SCHWA_CLASSES = 3   # 0=drop, 1='a', 2='a~'
NUM_VA_CLASSES = 2      # 0='b', 1='w'
NUM_NASAL_CLASSES = 2   # 0=oral, 1=nasalized '~'
NUM_ALT_CLASSES = 5     # up to 5 alternatives per ambiguous grapheme

VIRAMA = "\u094d"
ANUSVARA = "\u0902"
CHANDRA = "\u0901"
VISARGA = "\u0903"

# Pure Unicode Devanagari base script map (no phonological rules!)
BASE_CONS: Dict[str, Tuple[str, ...]] = {
    "क": ("k",), "ख": ("kh",), "ग": ("g",), "घ": ("gh",), "ङ": ("ng",),
    "च": ("c",), "छ": ("ch",), "ज": ("j",), "झ": ("jh",), "ञ": ("n",),
    "ट": ("T",), "ठ": ("Th",), "ड": ("D",), "ढ": ("Dh",), "ण": ("N",),
    "त": ("t",), "थ": ("th",), "द": ("d",), "ध": ("dh",), "न": ("n",),
    "प": ("p",), "फ": ("ph",), "ब": ("b",), "भ": ("bh",), "म": ("m",),
    "य": ("y",), "र": ("r",), "ल": ("l",), "व": ("b",),
    "श": ("s",), "ष": ("s",), "स": ("s",), "ह": ("h",),
}

BASE_MATRA: Dict[str, str] = {
    "ा": "a:", "ि": "i", "ी": "i", "ु": "u", "ू": "u",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
}

BASE_INDEP: Dict[str, str] = {
    "अ": "a", "आ": "a:", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
}

CONS = frozenset(BASE_CONS.keys())
MATRAS = frozenset(BASE_MATRA.keys())
INDEP = frozenset(BASE_INDEP.keys())
HEAVY_MATRAS = frozenset("ाीूेैोौ")
SHORT_MATRAS = frozenset("िुृ")

# Ordered per-grapheme alternative emission tables (indexed by alt head class 0..4)
ALT_TABLES: Dict[str, Tuple[Tuple[str, ...], ...]] = {
    "KSHA": (("ch", "y"), ("ch",), ("k", "ch", "y"), ("k", "ch")),
    "ANUS": (("ng",), ("n",), ("m",), ("N",), ()),
    "YA":   (("y",), ("i",), (), ("e",)),
    "V_ए":  (("e",), ("y", "e")),
    "V_ओ":  (("o",), ("y", "o")),
    "C_ग":  (("g",), ()),
    "C_ण":  (("N",), ("n",)),
    "VIS":  (("a",), (), ("h",), ("h", "a")),
}


_INVISIBLE_CHARS = frozenset(
    "\u00ad\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\ufeff"
)


def clean_word(word: str) -> str:
    """Strip invisible Unicode joiners/BOM/ZWSP/bidi markers and normalize decomposed vowels/nukta purely at Unicode level."""
    s = "".join(ch for ch in word.strip() if ch not in _INVISIBLE_CHARS)
    # Canonicalize visually-decomposed Devanagari independent vowels (e.g. अ+ा -> आ, अ+ो -> ओ)
    s = (
        s.replace("\u0905\u093e", "\u0906")  # अ + ा -> आ
         .replace("\u0905\u094b", "\u0913")  # अ + ो -> ओ
         .replace("\u0905\u094c", "\u0914")  # अ + ौ -> औ
         .replace("\u0905\u0947", "\u090f")  # अ + े -> ए
         .replace("\u0905\u0948", "\u0910")  # अ + ै -> ऐ
         .replace("\u090f\u0947", "\u0910")  # ए + े -> ऐ
         .replace("\u0906\u094b", "\u0913")  # आ + ो -> ओ
         .replace("\u0906\u094c", "\u0914")  # आ + ौ -> औ
         .replace("\u0905\u0945", "\u090f")  # अ + ॅ -> ए
         .replace("\u0905\u0949", "\u0913")  # अ + ॉ -> ओ
    )
    # Pure Unicode compatibility decomposition for nukta letters, OM (ॐ), & visually identical श्रृ -> शृ
    s = (
        s.replace("\u0950", "ओम्")            # ॐ -> ओम्
         .replace("\u0936\u094d\u0930\u0943", "\u0936\u0943")  # श्रृ -> शृ
         .replace("\u0958", "क").replace("\u0959", "ख").replace("\u095a", "ग")
         .replace("\u095b", "ज").replace("\u095c", "ड").replace("\u095d", "ढ")
         .replace("\u095e", "फ").replace("\u095f", "य").replace("\u093c", "")
         .replace("\u0945", "े").replace("\u0949", "ो")
         .replace("\u090d", "ए").replace("\u0911", "ओ")
    )
    return s


def char_to_id(ch: str) -> int:
    return CHAR_TO_ID.get(ch, 1)


def extract_units(word: str) -> Tuple[str, List[Tuple[int, str, str, bool]]]:
    """Extract purely orthographic Devanagari units from `word`.

    Each unit is `(char_idx, unit_type, key, can_schwa)`:
      - `char_idx`: index in `s` where the neural heads read their prediction
      - `unit_type`: one of 'KSHA', 'GYA', 'VA', 'ALT_C', 'C', 'ALT_V', 'V', 'M', 'ANUS', 'VIS'
      - `key`: key into `BASE_CONS` / `BASE_INDEP` / `BASE_MATRA` / `ALT_TABLES`
      - `can_schwa`: True if this consonant unit has an orthographic inherent schwa slot
    """
    s = clean_word(word)
    n = len(s)
    units: List[Tuple[int, str, str, bool]] = []
    i = 0
    while i < n:
        ch = s[i]
        nxt = s[i + 1] if i + 1 < n else None
        # Standard Devanagari 3-codepoint ligatures क्ष and ज्ञ
        if i + 2 < n and s[i:i + 3] == "क्ष":
            nxt3 = s[i + 3] if i + 3 < n else None
            can_sw = not (nxt3 == VIRAMA or (nxt3 is not None and nxt3 in MATRAS))
            units.append((i + 2, "KSHA", "KSHA", can_sw))
            i += 3
            continue
        if i + 2 < n and s[i:i + 3] == "ज्ञ":
            nxt3 = s[i + 3] if i + 3 < n else None
            can_sw = not (nxt3 == VIRAMA or (nxt3 is not None and nxt3 in MATRAS))
            units.append((i + 2, "GYA", "GYA", can_sw))
            i += 3
            continue
        if ch in INDEP:
            if ch == "ए":
                units.append((i, "ALT_V", "V_ए", False))
            elif ch == "ओ":
                units.append((i, "ALT_V", "V_ओ", False))
            else:
                units.append((i, "V", ch, False))
            i += 1
            continue
        if ch in CONS:
            is_dead = (nxt == VIRAMA)
            can_sw = not is_dead and not (nxt is not None and nxt in MATRAS)
            if ch == "व":
                units.append((i, "VA", "व", can_sw))
            elif ch == "य":
                units.append((i, "ALT_C", "YA", can_sw))
            elif ch == "ग":
                units.append((i, "ALT_C", "C_ग", can_sw))
            elif ch == "ण":
                units.append((i, "ALT_C", "C_ण", can_sw))
            else:
                units.append((i, "C", ch, can_sw))
            i += 2 if is_dead else 1
            continue
        if ch in MATRAS:
            units.append((i, "M", ch, False))
            i += 1
            continue
        if ch == ANUSVARA:
            units.append((i, "ANUS", "ANUS", False))
            i += 1
            continue
        if ch == VISARGA:
            units.append((i, "VIS", "VIS", False))
            i += 1
            continue
        # Chandrabindu / virama / punctuation skipped as separate emission unit
        # (still present in raw character sequence `s` seen by the Transformer!)
        i += 1
    return s, units


def _unit_candidates(
    unit_type: str, key: str
) -> List[Tuple[Tuple[str, ...], Optional[int], Optional[int], Optional[int]]]:
    """Return list of `(tokens, va_cls, nasal_cls, alt_cls)` for DP alignment."""
    if unit_type == "KSHA":
        return [(toks, None, None, idx) for idx, toks in enumerate(ALT_TABLES["KSHA"])]
    if unit_type == "GYA":
        return [(("g", "y"), None, None, None)]
    if unit_type == "VA":
        return [(("b",), 0, None, None), (("w",), 1, None, None)]
    if unit_type == "ALT_C":
        return [(toks, None, None, idx) for idx, toks in enumerate(ALT_TABLES[key])]
    if unit_type == "C":
        return [(BASE_CONS[key], None, None, None)]
    if unit_type == "ALT_V":
        out = []
        for idx, toks in enumerate(ALT_TABLES[key]):
            out.append((toks, None, 0, idx))
            if toks:
                nas = toks[:-1] + (toks[-1] + "~",)
                out.append((nas, None, 1, idx))
        return out
    if unit_type == "V":
        v = BASE_INDEP[key]
        out = [((v,), None, 0, None), ((v + "~",), None, 1, None)]
        if key == "ऋ":
            out.append((("r", "i"), None, 0, None))
        return out
    if unit_type == "M":
        v = BASE_MATRA[key]
        out = [((v,), None, 0, None), ((v + "~",), None, 1, None)]
        if key == "ृ":
            out.append((("r", "i"), None, 0, None))
        return out
    if unit_type == "ANUS":
        return [(toks, None, None, idx) for idx, toks in enumerate(ALT_TABLES["ANUS"])]
    if unit_type == "VIS":
        return [(toks, None, None, idx) for idx, toks in enumerate(ALT_TABLES["VIS"])]
    return []


def align_word_to_phones(
    word: str,
    target_phones: Sequence[str],
) -> Optional[Tuple[str, List[int], List[int], List[int], List[int]]]:
    """Exact DP alignment from raw Devanagari word to target phones (ZERO rules!).

    Returns `(s, sw_tgt, va_tgt, nasal_tgt, alt_tgt)` of length `len(s)` with `-1`
    for inactive positions, or `None` if target cannot be monotonically aligned.
    """
    s, units = extract_units(word)
    L = len(s)
    if L == 0 or L > MAX_WORD_LEN:
        return None
    phones = list(target_phones)
    p_len = len(phones)
    u_len = len(units)
    dp: List[Dict[int, Optional[Tuple[int, Optional[int], Optional[int], Optional[int], Optional[int]]]]] = [
        {} for _ in range(u_len + 1)
    ]
    dp[0][0] = None
    for u, (cidx, utype, key, can_sw) in enumerate(units):
        cur = dp[u]
        if not cur:
            return None
        ndp = dp[u + 1]
        cands = _unit_candidates(utype, key)
        for p in cur:
            for toks, va_c, nas_c, alt_c in cands:
                tl = len(toks)
                if p + tl <= p_len and tuple(phones[p:p + tl]) == toks:
                    np = p + tl
                    if can_sw:
                        if np not in ndp:
                            ndp[np] = (p, 0, va_c, nas_c, alt_c)
                        if np < p_len and phones[np] in ("a", "a~"):
                            sw_c = 1 if phones[np] == "a" else 2
                            if (np + 1) not in ndp:
                                ndp[np + 1] = (p, sw_c, va_c, nas_c, alt_c)
                    else:
                        if np not in ndp:
                            ndp[np] = (p, None, va_c, nas_c, alt_c)
    if p_len not in dp[u_len]:
        return None

    sw_tgt = [-1] * L
    va_tgt = [-1] * L
    nas_tgt = [-1] * L
    alt_tgt = [-1] * L
    p = p_len
    for u in range(u_len - 1, -1, -1):
        entry = dp[u + 1][p]
        assert entry is not None
        prev_p, sw_c, va_c, nas_c, alt_c = entry
        cidx = units[u][0]
        if sw_c is not None:
            sw_tgt[cidx] = sw_c
        if va_c is not None:
            va_tgt[cidx] = va_c
        if nas_c is not None:
            nas_tgt[cidx] = nas_c
        if alt_c is not None:
            alt_tgt[cidx] = alt_c
        p = prev_p
    return s, sw_tgt, va_tgt, nas_tgt, alt_tgt


_VELAR = frozenset("कखगघङ")
_PALATAL = frozenset("चछजझञ")
_RETROFLEX = frozenset("टठडढणष")
_DENTAL = frozenset("तथदधन")
_LABIAL = frozenset("पफबभम")
_ASPIRATED = frozenset("खघछझठढथधफभ")
_SIBILANT_H = frozenset("शषसह")
_LIQUID_GLIDE = frozenset("यरलव")
_NASAL_CONS = frozenset("ङञणनम")
_TATSAMA_CHARS = frozenset("ऋषशणः")


def build_pure_features(s: str) -> Tuple[List[int], List[List[float]]]:
    """Build purely orthographic `(char_ids, features[L][32])` from Devanagari string `s`.

    ZERO phonological rules, ZERO word lists, ZERO prefix/suffix dictionaries.
    """
    L = len(s)
    char_ids = [char_to_id(ch) for ch in s]

    cons_positions: List[int] = []
    syll_starts: List[int] = []
    for idx, ch in enumerate(s):
        if ch in CONS:
            cons_positions.append(idx)
            if not (idx > 0 and s[idx - 1] == VIRAMA):
                syll_starts.append(idx)
        elif ch in INDEP:
            syll_starts.append(idx)

    first_c = cons_positions[0] if cons_positions else -1
    last_c = cons_positions[-1] if cons_positions else -1
    num_sylls = max(len(syll_starts), 1)
    cons_rank = {cidx: r for r, cidx in enumerate(cons_positions)}

    char_syll = [0] * L
    cur_sy = -1
    sy_set = set(syll_starts)
    for idx in range(L):
        if idx in sy_set:
            cur_sy += 1
        char_syll[idx] = max(cur_sy, 0)

    # Orthographic schwa-slot indices
    _, units = extract_units(s)
    sw_slots = {cidx for cidx, _ut, _k, can_sw in units if can_sw}

    word_has_tatsama = 1.0 if any(ch in _TATSAMA_CHARS for ch in s) else 0.0
    word_has_virama = 1.0 if (VIRAMA in s) else 0.0

    inv_len = 1.0 / max(L, 1)
    len_norm = min(L, 24) / 24.0
    inv_syll = 1.0 / num_sylls

    feats: List[List[float]] = []
    for i, ch in enumerate(s):
        is_c = 1.0 if ch in CONS else 0.0
        is_m = 1.0 if ch in MATRAS else 0.0
        is_iv = 1.0 if ch in INDEP else 0.0
        is_vir = 1.0 if ch == VIRAMA else 0.0
        is_anus = 1.0 if ch == ANUSVARA else 0.0
        is_chan = 1.0 if ch == CHANDRA else 0.0
        is_vis = 1.0 if ch == VISARGA else 0.0
        prev_vir = 1.0 if (i > 0 and s[i - 1] == VIRAMA) else 0.0
        next_vir = 1.0 if (i + 1 < L and s[i + 1] == VIRAMA) else 0.0
        next_mat = 1.0 if (i + 1 < L and s[i + 1] in MATRAS) else 0.0
        is_sw = 1.0 if i in sw_slots else 0.0
        is_last = 1.0 if i == last_c else 0.0
        is_first = 1.0 if i == first_c else 0.0
        rel_pos = i * inv_len
        sy = char_syll[i]
        sy_start = sy * inv_syll
        sy_end = (num_sylls - 1 - sy) * inv_syll

        prev_heavy = 0.0
        next_has_mat = 0.0
        if i in cons_rank:
            rk = cons_rank[i]
            if rk > 0:
                pc = cons_positions[rk - 1]
                if pc + 1 < L and (s[pc + 1] in HEAVY_MATRAS or s[pc + 1] in (VIRAMA, ANUSVARA)):
                    prev_heavy = 1.0
                elif pc + 2 < L and s[pc + 2] == ANUSVARA:
                    prev_heavy = 1.0
            if rk + 1 < len(cons_positions):
                nc = cons_positions[rk + 1]
                if nc + 1 < L and s[nc + 1] in MATRAS:
                    next_has_mat = 1.0
            elif i + 1 < L and s[i + 1] in INDEP:
                next_has_mat = 1.0

        mat_weight = 1.0 if ch in HEAVY_MATRAS else (-1.0 if ch in SHORT_MATRAS else 0.0)

        # +12 Pure Unicode Devanagari alphabet grid features (20..31)
        f_vel = 1.0 if ch in _VELAR else 0.0
        f_pal = 1.0 if ch in _PALATAL else 0.0
        f_ret = 1.0 if ch in _RETROFLEX else 0.0
        f_den = 1.0 if ch in _DENTAL else 0.0
        f_lab = 1.0 if ch in _LABIAL else 0.0
        f_asp = 1.0 if ch in _ASPIRATED else 0.0
        f_sib = 1.0 if ch in _SIBILANT_H else 0.0
        f_liq = 1.0 if ch in _LIQUID_GLIDE else 0.0
        f_nas = 1.0 if ch in _NASAL_CONS else 0.0
        prev_mat = 1.0 if (i > 0 and s[i - 1] in MATRAS) else 0.0

        feats.append([
            is_c, is_m, is_iv, is_vir, is_anus, is_chan, is_vis,
            prev_vir, next_vir, next_mat, is_sw, is_last, is_first,
            rel_pos, len_norm, sy_start, sy_end, prev_heavy, next_has_mat, mat_weight,
            f_vel, f_pal, f_ret, f_den, f_lab, f_asp, f_sib, f_liq, f_nas,
            prev_mat, word_has_tatsama, word_has_virama,
        ])
    return char_ids, feats


def decode_predictions(
    word: str,
    sw_pred: Sequence[int],
    va_pred: Sequence[int],
    nas_pred: Sequence[int],
    alt_pred: Sequence[int],
) -> List[str]:
    """Decode pure neural head class predictions directly into canonical NSPC phones."""
    s, units = extract_units(word)
    out: List[str] = []
    for cidx, utype, key, can_sw in units:
        if utype == "KSHA":
            tbl = ALT_TABLES["KSHA"]
            cls = alt_pred[cidx]
            toks = tbl[cls] if 0 <= cls < len(tbl) else tbl[0]
            out.extend(toks)
        elif utype == "GYA":
            out.extend(("g", "y"))
        elif utype == "VA":
            out.append("w" if va_pred[cidx] == 1 else "b")
        elif utype == "ALT_C":
            tbl = ALT_TABLES[key]
            cls = alt_pred[cidx]
            toks = tbl[cls] if 0 <= cls < len(tbl) else tbl[0]
            out.extend(toks)
        elif utype == "C":
            out.extend(BASE_CONS[key])
        elif utype == "ALT_V":
            tbl = ALT_TABLES[key]
            cls = alt_pred[cidx]
            toks = tbl[cls] if 0 <= cls < len(tbl) else tbl[0]
            if toks:
                if nas_pred[cidx] == 1:
                    out.extend(toks[:-1])
                    out.append(toks[-1] + "~")
                else:
                    out.extend(toks)
        elif utype == "V":
            v = BASE_INDEP[key]
            out.append(v + "~" if nas_pred[cidx] == 1 else v)
        elif utype == "M":
            v = BASE_MATRA[key]
            out.append(v + "~" if nas_pred[cidx] == 1 else v)
        elif utype == "ANUS":
            tbl = ALT_TABLES["ANUS"]
            cls = alt_pred[cidx]
            toks = tbl[cls] if 0 <= cls < len(tbl) else tbl[0]
            out.extend(toks)
        elif utype == "VIS":
            tbl = ALT_TABLES["VIS"]
            cls = alt_pred[cidx]
            toks = tbl[cls] if 0 <= cls < len(tbl) else tbl[0]
            out.extend(toks)

        if can_sw:
            sw = sw_pred[cidx]
            if sw == 1:
                out.append("a")
            elif sw == 2:
                out.append("a~")
    return out
