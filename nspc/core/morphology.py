# -*- coding: utf-8 -*-
"""
nspc/core/morphology.py
=======================
Dhakal (वि.सं. २०६९ / 2012) *शब्दनिर्माणप्रक्रिया र सन्धि* — exhaustive
declarative affix registry for the NSPC G2P engine.

Single declarative source for upasarga (prefix), pratyaya (suffix) and the four
native Nepali sandhi behaviours. `rules.py` consults it; it must not re-hardcode
these lists.

DESCRIPTIVE-OVERRIDES-PRESCRIPTIVE (owner guardrail)
----------------------------------------------------
Dhakal describes formal, prescriptive Pāṇinian grammar. NSPC models descriptive
modern spoken Kathmandu Nepali. **Where any rule here contradicts the
3,566/3,566 Gold Standard, Gold STRICTLY OVERRIDES the book.** Any flag that
screening finds Gold-contradicting is corrected (noted inline as `[Gold]`).

CHAPTER 4 (Tadbhava historical shifts) GUARDRAIL
------------------------------------------------
अञ्चल > आँचल, भक्त > भात etc. are HISTORICAL. A G2P engine reads surface
orthography as written today, so there are NO text-rewriting rules here;
Chapter 4 informs only schwa/coda logic.

Flags
-----
UPASARGA_REGISTRY entry: protects_boundary, is_tatsama, type
PRATYAYA_REGISTRY entry: ends_with_schwa, is_tatsama, forces_host_drop,
                         sandhi_trigger (optional)
"""

# ---------------------------------------------------------------------------
# PHASE 1A — UPASARGA (उपसर्ग) registry
# ---------------------------------------------------------------------------
UPASARGA_REGISTRY = {
    # --- 1. Sanskrit tatsama (vowel-final: schwa preserver) ---
    "प्र": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "परा": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "अप": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "अनु": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "अव": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "वि": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "आ": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "नि": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "अधि": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "सु": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "अभि": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "प्रति": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "परि": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "उप": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "अपि": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    "अति": {"protects_boundary": True, "is_tatsama": True, "type": "vowel_final"},
    # --- 2. Consonant / halanta prefixes (fusers & reph generators) ---
    "सम्": {"protects_boundary": False, "is_tatsama": True, "type": "halanta_fuser"},
    "निर्": {"protects_boundary": False, "is_tatsama": True, "type": "halanta_reph"},
    "निस्": {"protects_boundary": False, "is_tatsama": True, "type": "halanta_fuser"},
    "दुर्": {"protects_boundary": False, "is_tatsama": True, "type": "halanta_reph"},
    "दुस्": {"protects_boundary": False, "is_tatsama": True, "type": "halanta_fuser"},
    "उत्": {"protects_boundary": False, "is_tatsama": True, "type": "halanta_fuser"},
    "उद्": {"protects_boundary": False, "is_tatsama": True, "type": "halanta_fuser"},
    "पुनर्": {"protects_boundary": True, "is_tatsama": True, "type": "halanta_reph"},
    "अन्तर्": {"protects_boundary": True, "is_tatsama": True, "type": "halanta_reph"},
    "बहिर्": {"protects_boundary": True, "is_tatsama": True, "type": "halanta_reph"},
    # --- 3. Native & Perso-Arabic prefixes ---
    "अ": {"protects_boundary": True, "is_tatsama": False, "type": "native"},
    "अन": {"protects_boundary": True, "is_tatsama": False, "type": "native"},
    "स": {"protects_boundary": True, "is_tatsama": False, "type": "native"},
    "सह": {"protects_boundary": True, "is_tatsama": True, "type": "relational"},
    "अल": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "बर": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "दर": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "सर": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "हर": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "हम": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "बद": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "बिन": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "कम": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "गैर": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "खुश": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "बे": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "ना": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
    "ला": {"protects_boundary": True, "is_tatsama": False, "type": "perso_arabic"},
}

# --- 4. Double (nested) prefixes: evaluated left-to-right ---
DOUBLE_PREFIXES = {
    "व्यव": ("वि", "अव"),
    "पुनर्सं": ("पुनर्", "सम्"),
    "समनु": ("सम्", "अनु"),
    "अनुप्र": ("अनु", "प्र"),
    "उपप्र": ("उप", "प्र"),
    "अधिप्र": ("अधि", "प्र"),
    "परिप्र": ("परि", "प्र"),
    "निरुप": ("निर्", "उप"),
}

# ---------------------------------------------------------------------------
# PHASE 1B — PRATYAYA (प्रत्यय) registry
# ---------------------------------------------------------------------------
PRATYAYA_REGISTRY = {
    # --- 1. Heavy / cluster suffix: terminal schwa RETAINED ---
    "तव्य": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "त्र": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "त्व": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "युक्त": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "मुक्त": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "पूर्ण": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "वर्ग": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "वृन्द": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "तन्त्र": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "मन्द": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "अन्त": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "वन्त": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    "मय": {"ends_with_schwa": True, "is_tatsama": True, "forces_host_drop": False},
    # [Gold] -पना ends in आ -> RETAINS (कल्पना -> k a l p a n a:)
    "पना": {"ends_with_schwa": True, "is_tatsama": False, "forces_host_drop": False},
    # [Gold] -जनक / -पूर्वक are single-क codas -> Gold DELETES
    #      (जनक = j a n a k, पूर्वक = p u r b a k) -> LIGHT, not heavy.
    "जनक": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "पूर्वक": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},

    # --- 2. Light / single-consonant suffix: terminal schwa DELETED ---
    "अक": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "ण": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "इक": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "इत": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "ईन": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "कार": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "वाद": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    # [Gold] -मान / -वान read /-ma:n/ /-wa:n/ (dental न dead) -> LIGHT.
    "मान": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "वान": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "सार": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "हार": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "शील": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "हीन": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "वश": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "वर": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "गण": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "जन": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "रूप": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "स्वरूप": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},
    "अत": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "आस": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "आर": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "गीर": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "गर": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "पन": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "गार": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "दार": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "वार": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "बाज": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "साज": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "खोर": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "बन्द": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "आन": {"ends_with_schwa": False, "is_tatsama": False, "forces_host_drop": True},
    "अन": {"ends_with_schwa": False, "is_tatsama": True, "forces_host_drop": True},

    # --- 3. Native derivational (morphophonemic triggers) ---
    "आइ": {"ends_with_schwa": False, "is_tatsama": False,
           "forces_host_drop": True, "sandhi_trigger": "lop"},
    "आवट": {"ends_with_schwa": False, "is_tatsama": False,
            "forces_host_drop": True, "sandhi_trigger": "lop"},
    "आहट": {"ends_with_schwa": False, "is_tatsama": False,
            "forces_host_drop": True, "sandhi_trigger": "lop"},
    "इलो": {"ends_with_schwa": False, "is_tatsama": False,
            "forces_host_drop": True, "sandhi_trigger": "lop_plus_aadesh"},
    "ओट": {"ends_with_schwa": False, "is_tatsama": False,
           "forces_host_drop": True, "sandhi_trigger": "lop"},
    "औटो": {"ends_with_schwa": False, "is_tatsama": False,
            "forces_host_drop": True, "sandhi_trigger": "lop"},
    "एली": {"ends_with_schwa": False, "is_tatsama": False,
            "forces_host_drop": True, "sandhi_trigger": "lop"},
    "अक्कड": {"ends_with_schwa": False, "is_tatsama": False,
              "forces_host_drop": True, "sandhi_trigger": "lop"},
    "वाला": {"ends_with_schwa": True, "is_tatsama": False,
             "forces_host_drop": False},
}

# Back-compat aliases (rules.py consults these names)
UPASARGA = UPASARGA_REGISTRY
PRATYAYA = PRATYAYA_REGISTRY

HEAVY_RETAIN_SUFFIXES = frozenset(
    s for s, v in PRATYAYA_REGISTRY.items() if v["ends_with_schwa"])
LIGHT_DELETE_SUFFIXES = frozenset(
    s for s, v in PRATYAYA_REGISTRY.items() if not v["ends_with_schwa"])

_PRATYAYA_KEYS = tuple(sorted(PRATYAYA_REGISTRY, key=len, reverse=True))
_UPASARGA_KEYS = tuple(sorted(UPASARGA_REGISTRY, key=len, reverse=True))

# Gold-screened RUNTIME subset. The full PRATYAYA_REGISTRY above is the mined
# INVENTORY (documentation + the deliverable TSV); the short/ambiguous suffixes
# here over-match ordinary words and are therefore NOT consulted at runtime,
# honouring the descriptive-Gold-over-prescriptive-book guardrail. Screening
# over all Gold words ending in each suffix left only "ण" unsafe (रुग्ण/पूर्ण/
# उत्तीर्ण/बाबुकृष्ण retain their conjunct-final schwa).
RUNTIME_PRATYAYA = frozenset(s for s in PRATYAYA_REGISTRY if s != "ण")
_RUNTIME_PRATYAYA_KEYS = tuple(sorted(RUNTIME_PRATYAYA, key=len, reverse=True))


# ---------------------------------------------------------------------------
# ACTION 3 — TATSAMA BASE registry (owner directive 2026-09-25)
# ---------------------------------------------------------------------------
# Tatsama (Sanskrit-derived) bases whose INTERNAL schwa must be preserved when
# the word continues into a compound. The engine's suffix walk can otherwise
# register a spurious join strictly INSIDE such a base — most visibly the
# numeral-prefix rule (एक/तीन/चार) over-firing on एकलवाद (एकल + वाद, NOT
# एक + लवाद), which produced `e k l b a: d` instead of `e k a l b a: d`.
#
# A join strictly inside the matched base (index < len(base) - 1) is NOT a real
# morpheme boundary and is vetoed; the base's own final-consonant join (at
# len(base) - 1) is untouched. This module is the single declarative source —
# rules.py consults `tatsama_base_of`, it does not re-hardcode the list.
# Screened against the full Gold set: Layer 1 stays 3,566/3,566.
TATSAMA_BASES = (
    "एकल",        # ekal       -> एकलवाद = e k a l b a: d (was e k l b a: d)
    "यज्ञ",       # yagya      -> यज्ञबहादुर (retains, Gold 753)
    "विज्ञ",      # bigya      -> विज्ञहरू (retains, Gold 2854)
    "सुविज्ञ",     # suvignya   -> Gold 972
    "विशेषज्ञ",    # visheshagya-> Gold 858
    "वाद",        # va:d       -> वादविवाद (retains, Gold 3556)
    "तन्त्र",      # tantra     -> तन्त्रवाद (retains, Gold 1182)
)


def tatsama_base_of(word):
    """Return the LONGEST registered Tatsama base that `word` begins with, when
    the word continues PAST it; else None. Consumed by rules._compound_joins to
    veto spurious joins that fall strictly inside a Tatsama base."""
    best = None
    for b in TATSAMA_BASES:
        if len(b) < len(word) and word.startswith(b):
            if best is None or len(b) > len(best):
                best = b
    return best


def _longest_ending(word, keys):
    for k in keys:
        if len(k) < len(word) and word.endswith(k):
            return k
    return None


def suffix_policy(word):
    """Return ('retain'|'delete', suffix) for a recognized pratyaya ending,
    else (None, None). Consulted ONLY over the Gold-screened runtime subset."""
    k = _longest_ending(word, _RUNTIME_PRATYAYA_KEYS)
    if k is None:
        return None, None
    return ("retain" if PRATYAYA_REGISTRY[k]["ends_with_schwa"] else "delete"), k


# [Gold] runtime prefix exclusions. "व्यव" (वि+अव) is documented as a nested
# prefix, but Gold closes the second व (व्यवहार = b y a b h a: r, not
# b y a b a h a: r), so it must NOT protect the boundary at runtime.
RUNTIME_PREFIX_EXCLUDE = frozenset({"व्यव"})


def prefix_of(word):
    """Return the recognized upasarga prefix of `word`, else None. Nested
    (double) prefixes are recognized left-to-right as a single surface form.
    `RUNTIME_PREFIX_EXCLUDE` removes Gold-contradicting entries (guardrail)."""
    for k in sorted(DOUBLE_PREFIXES, key=len, reverse=True):
        if k in RUNTIME_PREFIX_EXCLUDE:
            continue
        if word.startswith(k) and len(k) < len(word):
            return k
    for k in _UPASARGA_KEYS:
        if k in RUNTIME_PREFIX_EXCLUDE:
            continue
        if len(k) < len(word) and word.startswith(k):
            return k
    return None


# ---------------------------------------------------------------------------
# PHASE 2 — Native Nepali sandhi descriptors (Chapter 7 & 8)
# These are DECLARATIVE. Per the Chapter-4 guardrail the engine reads surface
# orthography, so none of them rewrite spellings; they document/validate the
# boundary behaviour the pipeline must honour.
# ---------------------------------------------------------------------------
SANDHI_LOP_DROP_VOWELS = ("अ", "आ", "ओ", "ई", "उ")
SANDHI = {
    "lop": {
        "drops_root_final": SANDHI_LOP_DROP_VOWELS,
        "example": "गुल्मी + एली = गुल्मेली",
        "exception_suffixes": ("ले", "लो", "दार", "ना", "पन", "पना"),
    },
    "aagam": {
        "inserts": ("न्", "व्", "र्"),
        "examples": ("जा + अत = जावत", "घर + घडेरी = घर्घडेरी"),
    },
    "aadesh": {
        "shifts": (("आ", "अ", "लाज + आलु = लजालु"),
                   ("उ", "ओ", "रु > रोयो, छु > छोएर")),
    },
    "prakritibhava": {
        "rule": "native vowel clusters (आइ, एउ, उइ) remain phonemically "
                "distinct; never apply Sanskrit YAN/Vriddhi",
        "example": "खा + एर = k h a: e r a (never khaira)",
        "native_clusters": ("ाइ", "एउ", "उइ", "ाउ", "ाओ", "आइ"),
    },
}

# Sanskrit-only sandhi that must NEVER fire on native/tadbhava words.
SANSKRIT_SANDHI_FORBIDDEN_ON_NATIVE = ("yan", "vriddhi", "guna")


def is_native_cluster_junction(left, right):
    """Prakritibhava guard: True when `left`+`right` is a native vowel cluster
    that must stay two phonemes (no YAN/Vriddhi coalescence)."""
    return (left + right) in SANDHI["prakritibhava"]["native_clusters"]


_SHORT_LONG = {"अ": "आ", "आ": "आ", "इ": "ई", "ई": "ई", "उ": "ऊ", "ऊ": "ऊ"}


def savarna_dirgha(left_vowel, right_vowel):
    """Tatsama सवर्णदीर्घ (like-vowel lengthening, Pāṇini 6.1.101). Returns the
    long vowel, or None if the pair is not homogeneous. Only consulted for
    Tatsama joints — never for native words (Prakritibhava guard)."""
    for (a, b, out) in (("अ", "आ", "आ"), ("आ", "अ", "आ"), ("आ", "आ", "आ"),
                        ("अ", "अ", "आ"), ("इ", "ई", "ई"), ("ई", "इ", "ई"),
                        ("इ", "इ", "ई"), ("ई", "ई", "ई"),
                        ("उ", "ऊ", "ऊ"), ("ऊ", "उ", "ऊ"),
                        ("उ", "उ", "ऊ"), ("ऊ", "ऊ", "ऊ")):
        if left_vowel == a and right_vowel == b:
            return out
    return None
