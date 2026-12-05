# -*- coding: utf-8 -*-
"""
nspc/core/clr.py — Contextual Lexical Resolution (CLR)
=====================================================================
Deterministic, offline, bounded-context disambiguation of Nepali
pronunciation-sensitive homographs (identical written form, different
final-schwa behaviour).

All predicates share a uniform `(prev, nxt, window=None)` signature (zero
runtime `inspect.signature` overhead) and import shared constants from
`nspc.core.clr_data`.
"""
from . import normalize as _nz
from .clr_data import (
    ADJECTIVE_NOUN_PRE,
    ADVERBIAL_MODIFIERS,
    BALEN_TITLE_PREV as _BALEN_TITLE_PREV,
    CLIMBABLE_OBJECTS as _CLIMBABLE_OBJECTS,
    CROSS_OBJECTS as _CROSS_OBJECTS,
    CTX_PUNCT as _PUNCT,
    CUTTABLE_OBJECTS as _CUTTABLE_OBJECTS,
    DAIRY_CREAM_NEXT as _DAIRY_CREAM_NEXT,
    DAIRY_CREAM_PREV as _DAIRY_CREAM_PREV,
    DEMONSTRATIVES as _DEMONSTRATIVES_TUPLE,
    FILLABLE_OBJECTS as _FILLABLE_OBJECTS,
    FINITE_VERB_FORMS as _FINITE_VERB_WINDOW,
    GENITIVE_POST as _GENITIVE_POST_TUPLE,
    GOLD_NOUN_PREV as _GOLD_NOUN_PREV,
    HITTABLE_OBJECTS as _HITTABLE_OBJECTS,
    IGNITABLE_OBJECTS as _IGNITABLE_OBJECTS,
    INTIMATE_PRONOUNS as _INTIMATE_WINDOW,
    LISTENABLE_OBJECTS as _LISTENABLE_OBJECTS,
    LOCATION_WORDS as _LOCATION_WORDS,
    MID_IMPERATIVE_PRONOUNS,
    OPENABLE_OBJECTS as _OPENABLE_OBJECTS,
    RUB_OBJECTS as _RUB_OBJECTS,
    SELLABLE_OBJECTS as _SELLABLE_OBJECTS,
    WRITABLE_OBJECTS as _WRITABLE_OBJECTS,
    is_ctx_boundary as _is_ctx_boundary,
    is_finite_verb_form,
    is_locative_imperative_prev,
    norm_ctx as _norm_ctx,
)

_GENITIVE_POST = set(_GENITIVE_POST_TUPLE)
_DEMONSTRATIVES = set(_DEMONSTRATIVES_TUPLE)
_MID_PRONOUN_WINDOW = set(MID_IMPERATIVE_PRONOUNS)

# Verbal तिर (root of तिर्नु "pay"): a bare तिर DIRECTLY followed by a
# चलाउ-verb (चलाए/चलाउँछ/चलाउनु...) is the verb "paid/drove".
_TIR_OPERATIVE_NEXT = ("चला",)


def _ends_with(tok, suffixes):
    return tok is not None and tok.endswith(suffixes)


# Bare root nouns ending in का/की/को that are NOT genitive postpositions
# (e.g. ढोका "door" in "ढोका खोल" -> imperative khola, NOT genitive!).
_NON_GENITIVE_ROOTS = frozenset({
    "ढोका", "बोका", "खोका", "लौका", "मौका", "नाका", "काका", "चोका",
    "खोकी", "टोकरी", "चौकी", "लोको", "बोको", "ठोको", "ट्याङ्की", "ट्यांकी",
    "बिर्को", "फिता", "छक्का", "चौका", "मुक्का", "भनेको", "राँको",
}) | _OPENABLE_OBJECTS | _FILLABLE_OBJECTS | _RUB_OBJECTS | _CROSS_OBJECTS \
   | _LOCATION_WORDS | _WRITABLE_OBJECTS | _CUTTABLE_OBJECTS \
   | _HITTABLE_OBJECTS | _SELLABLE_OBJECTS | _CLIMBABLE_OBJECTS \
   | _LISTENABLE_OBJECTS


# ---------------------------------------------------------------------------
# Uniform (prev, nxt, window=None) CLR predicates
# ---------------------------------------------------------------------------

def _p_proper_noun_name(prev, nxt, window=None):
    """Tier 1: title + personal name, name + surname, or name + postposition."""
    if prev is not None and prev in _BALEN_TITLE_PREV:
        return True
    if nxt is not None and nxt.startswith(("शाह", "जी", "सर")):
        return True
    if nxt is not None and nxt.startswith(("को", "का", "की", "ले", "लाई",
                                           "मा", "बाट", "सँग", "संग",
                                           "पछि", "तिर")):
        return True
    return False


def _p_verb_neg_object_prev(prev, nxt, window=None):
    """Tier 1: बालेन as verb-negative 'didn't light' after an ignitable noun
    (बत्ती, आगो, ग्यास, दियो, मैनबत्ती, चूल्हो, धूप, हिटर, ...)."""
    if prev is None:
        return False
    if prev in _BALEN_TITLE_PREV:
        return False
    if prev.endswith(("को", "का", "की", "ले", "लाई")):
        return False
    if _p_proper_noun_name(prev, nxt, window):
        return False
    return prev in _IGNITABLE_OBJECTS


def _p_tir_operative_next(prev, nxt, window=None):
    """Tier 1: bare तिर followed by चलाउ-operative verb (तिर चलाए)."""
    if nxt is None:
        return False
    return nxt.startswith(_TIR_OPERATIVE_NEXT)


def _p_tar_milk_cream(prev, nxt, window=None):
    """Tier 1/3: तर as 'milk cream / malai' (दूधको तर, दहीको तर, चियामा तर
    लाग्यो, तर जम्यो, तर फाल, तर हटाऊ, तर खाएन, तरको) -> DELETE (t a r).
    Conjunction 'but' (ऊ आयो तर बसेन) stays default TARA_CONJ (t a r a)."""
    if prev in _DAIRY_CREAM_PREV:
        return True
    if nxt in _DAIRY_CREAM_NEXT:
        return True
    if window and any(w in _DAIRY_CREAM_PREV for w in window[-3:]):
        return True
    return False


def _p_genitive_prev(prev, nxt, window=None):
    """Tier 3: preceded by a genitive noun phrase (किताबको खोल, बिजुलीको तार,
    उसको भर, धनुषको तिर). The focal token is the head noun -> DELETE."""
    if prev is None or prev in _NON_GENITIVE_ROOTS:
        return False
    return _ends_with(prev, _GENITIVE_POST_TUPLE)


def _p_adjective_noun_prev(prev, nxt, window=None):
    """Tier 3: preceded by an attributive adjective (राम्रो लेख, शुद्ध सुन,
    नयाँ लेख, ठूलो मार) -> head noun DELETE."""
    return prev is not None and (prev in ADJECTIVE_NOUN_PRE or prev in _GOLD_NOUN_PREV)


def _p_finite_verb_next(prev, nxt, window=None):
    """Tier 3: SOV noun head immediately before a finite verb (तार काटियो,
    सुन बेच्यौ, सुन हरायो, लेख छापियो) -> DELETE."""
    return is_finite_verb_form(nxt)


def _p_midpol_subject_clause_final(prev, nxt, window=None):
    """Tier 3 — Wider clause-window construction (§26): clause-final bare stem
    with mid-polite subject तिमी/तपाईं in the same clause and no intervening
    intimate pronoun or finite verb -> mid-polite imperative RETAIN."""
    if not _is_ctx_boundary(nxt):
        return False
    if not window:
        return False
    if any(w in _INTIMATE_WINDOW for w in window):
        return False
    if not any(w in _MID_PRONOUN_WINDOW for w in window):
        return False
    for w in window:
        if is_finite_verb_form(w):
            return False
    return True


def _has_intimate_subject(window):
    """True when an intimate 2sg pronoun (त/तँ) governs the current clause;
    intimate imperatives DELETE final schwa (त सुन -> s u n), never RETAIN."""
    return bool(window) and any(w in _INTIMATE_WINDOW for w in window)


def _p_sentence_final_imperative(prev, nxt, window=None):
    """Tier 3: sentence-final command position with clear imperative signal."""
    if not _is_ctx_boundary(nxt):
        return False
    if _has_intimate_subject(window):
        return False
    if prev is None:
        return False
    if prev in _DEMONSTRATIVES:
        return False
    if prev not in _NON_GENITIVE_ROOTS and _ends_with(prev, _GENITIVE_POST_TUPLE):
        return False
    if prev in ADJECTIVE_NOUN_PRE:
        return False
    return (prev in MID_IMPERATIVE_PRONOUNS
            or (prev in ADVERBIAL_MODIFIERS and prev not in _INTIMATE_WINDOW)
            or (prev in _LOCATION_WORDS and prev not in _INTIMATE_WINDOW)
            or prev in _OPENABLE_OBJECTS
            or prev in _FILLABLE_OBJECTS
            or prev in _RUB_OBJECTS
            or prev in _CROSS_OBJECTS)


def _p_loc_class(prev, nxt, window=None):
    """Tier 4: verified location word (यहाँ बस -> basa) OR sentence-final
    locative/ablative phrase (खाटमा बस।, भुइँमा बस।, बसबाट झर। -> RETAIN)."""
    if _has_intimate_subject(window):
        return False
    if prev in _LOCATION_WORDS:
        return True
    if _is_ctx_boundary(nxt) and is_locative_imperative_prev(prev):
        return True
    return False


def _p_openable_class(prev, nxt, window=None):
    return not _has_intimate_subject(window) and prev in _OPENABLE_OBJECTS


def _p_fillable_class(prev, nxt, window=None):
    return not _has_intimate_subject(window) and prev in _FILLABLE_OBJECTS


def _p_rub_class(prev, nxt, window=None):
    return not _has_intimate_subject(window) and prev in _RUB_OBJECTS


def _p_cross_class(prev, nxt, window=None):
    return not _has_intimate_subject(window) and prev in _CROSS_OBJECTS


def _p_listenable_class(prev, nxt, window=None):
    """Tier 4: listenable object before sentence-final सुन (मेरो कुरा सुन।,
    गीत सुन।, समाचार सुन।, खबर सुन।, सल्लाह सुन।) -> SUNA_IMP (s u n a)."""
    return (not _has_intimate_subject(window)
            and _is_ctx_boundary(nxt)
            and prev in _LISTENABLE_OBJECTS)


def _p_writable_class(prev, nxt, window=None):
    """Tier 4: writable object or medium before sentence-final लेख (चिठी लेख।,
    कापीमा लेख।, नाम लेख।, उत्तर लेख।) -> LEKHA_IMP (l e kh a)."""
    if not _is_ctx_boundary(nxt) or _has_intimate_subject(window):
        return False
    return prev in _WRITABLE_OBJECTS or is_locative_imperative_prev(prev)


def _p_cuttable_class(prev, nxt, window=None):
    return (not _has_intimate_subject(window)
            and _is_ctx_boundary(nxt)
            and prev in _CUTTABLE_OBJECTS)


def _p_hittable_class(prev, nxt, window=None):
    return (not _has_intimate_subject(window)
            and _is_ctx_boundary(nxt)
            and prev in _HITTABLE_OBJECTS)


def _p_sellable_class(prev, nxt, window=None):
    return (not _has_intimate_subject(window)
            and _is_ctx_boundary(nxt)
            and prev in _SELLABLE_OBJECTS)


def _p_climbable_class(prev, nxt, window=None):
    if not _is_ctx_boundary(nxt) or _has_intimate_subject(window):
        return False
    return prev in _CLIMBABLE_OBJECTS or is_locative_imperative_prev(prev)


def _p_wake_class(prev, nxt, window=None):
    if not _is_ctx_boundary(nxt) or _has_intimate_subject(window):
        return False
    return (prev in ADVERBIAL_MODIFIERS
            or prev in _LOCATION_WORDS
            or is_locative_imperative_prev(prev))


# सिंह heteronym: lion-noun (retain, singha) vs surname Singh (delete, singh).
_SINGH_SURNAME_PRE = {"दान", "नैन", "मान", "प्रताप", "रण", "भीम", "जय",
                      "रतन", "करण", "अमर", "केशव", "पृथ्वी", "गुरु"}
_SINGH_ANIMAL_CTX = {"जङ्गल", "जंगल", "दरबार", "गुफा", "शेर", "वन", "सिंहासन"}
_SINGH_FUNCTION_PREV = {
    "र", "वा", "तथा", "पनि", "को", "का", "की", "मा", "ले", "लाई", "बाट",
    "देखि", "सँग", "अनि", "तर", "पछि", "अघि", "भने", "हो", "छ", "छन्",
    "छैन", "गरी", "लगायत", "जस्तो", "एक", "यो", "त्यो", "उनी", "उनले",
}


def _p_singh_surname(prev, nxt, window=None):
    if prev is None or prev in _SINGH_FUNCTION_PREV:
        return False
    if prev in _SINGH_ANIMAL_CTX:
        return False
    return True


def _p_singh_animal(prev, nxt, window=None):
    return prev in _SINGH_ANIMAL_CTX or nxt in _SINGH_ANIMAL_CTX


# ---------------------------------------------------------------------------
# Registry: surface -> CLR entry.
#   default_analysis is the Tier 5 fallback.
#   positive rules are tried in priority order; first match wins.
# ---------------------------------------------------------------------------
CLR_REGISTRY = {
    "तर": {
        "default_analysis": "TARA_CONJ",
        "analyses": {
            "TARA_CONJ": {"retain": True,  "branch": "C3-CONJ", "meaning": "but (conjunction)"},
            "TAR_CREAM": {"retain": False, "branch": "C6",      "meaning": "milk cream / malai (noun)"},
        },
        "positive": [
            ("TAR_CREAM", 1, _p_tar_milk_cream),
        ],
    },
    "बस": {
        "default_analysis": "BAS_NOUN",
        "analyses": {
            "BAS_NOUN":       {"retain": False, "branch": "C6", "meaning": "bus (vehicle)"},
            "BAS_IMPERATIVE": {"retain": True,  "branch": "C2-IMP", "meaning": "sit / stay (imperative)"},
        },
        "positive": [
            ("BAS_NOUN", 3, _p_genitive_prev),
            ("BAS_NOUN", 3, _p_finite_verb_next),
            ("BAS_IMPERATIVE", 4, _p_loc_class),
            ("BAS_IMPERATIVE", 3, _p_sentence_final_imperative),
        ],
    },
    "तार": {
        "default_analysis": "TAR_NOUN",
        "analyses": {
            "TAR_NOUN": {"retain": False, "branch": "C6", "meaning": "wire / cable (noun)"},
            "TARA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "cross / help cross (imperative)"},
        },
        "positive": [
            ("TAR_NOUN", 3, _p_genitive_prev),
            ("TAR_NOUN", 3, _p_finite_verb_next),
            ("TARA_IMP", 4, _p_cross_class),
            ("TARA_IMP", 3, _p_sentence_final_imperative),
        ],
    },
    "खोल": {
        "default_analysis": "KHOL_NOUN",
        "analyses": {
            "KHOL_NOUN": {"retain": False, "branch": "C6", "meaning": "cover / wrapper / casing (noun)"},
            "KHOLA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "open (imperative)"},
        },
        "positive": [
            ("KHOL_NOUN", 3, _p_genitive_prev),
            ("KHOL_NOUN", 3, _p_finite_verb_next),
            ("KHOLA_IMP", 4, _p_openable_class),
            ("KHOLA_IMP", 3, _p_sentence_final_imperative),
        ],
    },
    "भर": {
        "default_analysis": "BHAR_NOUN",
        "analyses": {
            "BHAR_NOUN": {"retain": False, "branch": "C6", "meaning": "trust / reliance; extent (noun)"},
            "BHARA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "fill (imperative)"},
        },
        "positive": [
            ("BHAR_NOUN", 3, _p_genitive_prev),
            ("BHAR_NOUN", 3, _p_finite_verb_next),
            ("BHARA_IMP", 4, _p_fillable_class),
            ("BHARA_IMP", 3, _p_sentence_final_imperative),
        ],
    },
    "झर": {
        "default_analysis": "JHAR_NOUN",
        "analyses": {
            "JHAR_NOUN": {"retain": False, "branch": "C6", "meaning": "weed / wild grass (noun, regional)"},
            "JHARA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "get down / descend (imperative)"},
        },
        "positive": [
            ("JHAR_NOUN", 3, _p_genitive_prev),
            ("JHAR_NOUN", 3, _p_finite_verb_next),
            ("JHARA_IMP", 4, _p_loc_class),
            ("JHARA_IMP", 3, _p_sentence_final_imperative),
        ],
    },
    "छुट": {
        "default_analysis": "CHUT_NOUN",
        "analyses": {
            "CHUT_NOUN":  {"retain": False, "branch": "C6", "meaning": "discount / concession (noun)"},
            "CHUTA_VERB": {"retain": True,  "branch": "C2-IMP", "meaning": "be separated / be missed (verb)"},
        },
        "positive": [
            ("CHUT_NOUN", 3, _p_genitive_prev),
            ("CHUT_NOUN", 3, _p_finite_verb_next),
            ("CHUTA_VERB", 3, _p_sentence_final_imperative),
        ],
    },
    "दल": {
        "default_analysis": "DAL_NOUN",
        "analyses": {
            "DAL_NOUN": {"retain": False, "branch": "C6", "meaning": "party / group (noun)"},
            "DALA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "rub / apply by rubbing (imperative)"},
        },
        "positive": [
            ("DAL_NOUN", 3, _p_genitive_prev),
            ("DAL_NOUN", 3, _p_finite_verb_next),
            ("DALA_IMP", 4, _p_rub_class),
            ("DALA_IMP", 3, _p_sentence_final_imperative),
        ],
    },
    "बालेन": {
        "default_analysis": "BALEN_PROPER_NOUN",
        "analyses": {
            "BALEN_PROPER_NOUN": {"retain": False, "branch": "C6", "meaning": "Balen (proper noun)"},
            "BALENA_VERB_NEG":   {"retain": True,  "branch": "C2b", "meaning": "did not light (verb-negative)"},
        },
        "positive": [
            ("BALENA_VERB_NEG", 1, _p_verb_neg_object_prev),
        ],
    },
    "तिर": {
        "default_analysis": "TIR_POSTPOS",
        "analyses": {
            "TIR_POSTPOS":    {"retain": True,  "branch": "C6-P", "meaning": "toward / directional (postposition)"},
            "TIR_ARROW_NOUN": {"retain": False, "branch": "C6", "meaning": "arrow (lexical noun)"},
            "TIR_VERB":       {"retain": False, "branch": "C2b", "meaning": "paid (verb, तिर्नु past / halanta)"},
        },
        "positive": [
            ("TIR_VERB", 1, _p_tir_operative_next),
            ("TIR_ARROW_NOUN", 3, _p_genitive_prev),
        ],
    },
    "सुन": {
        "default_analysis": "SUN_NOUN",
        "analyses": {
            "SUN_NOUN": {"retain": False, "branch": "C6", "meaning": "gold (noun)"},
            "SUNA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "listen! (imperative, mid-polite)"},
        },
        "positive": [
            ("SUN_NOUN", 3, _p_genitive_prev),
            ("SUN_NOUN", 3, _p_adjective_noun_prev),
            ("SUN_NOUN", 3, _p_finite_verb_next),
            ("SUNA_IMP", 4, _p_listenable_class),
            ("SUNA_IMP", 3, _p_sentence_final_imperative),
            ("SUNA_IMP", 3, _p_midpol_subject_clause_final),
        ],
    },
    "लेख": {
        "default_analysis": "LEKH_NOUN",
        "analyses": {
            "LEKH_NOUN": {"retain": False, "branch": "C6", "meaning": "article / essay / writing (noun)"},
            "LEKHA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "write! (imperative, mid-polite)"},
        },
        "positive": [
            ("LEKH_NOUN", 3, _p_genitive_prev),
            ("LEKH_NOUN", 3, _p_adjective_noun_prev),
            ("LEKH_NOUN", 3, _p_finite_verb_next),
            ("LEKHA_IMP", 4, _p_writable_class),
            ("LEKHA_IMP", 3, _p_sentence_final_imperative),
            ("LEKHA_IMP", 3, _p_midpol_subject_clause_final),
        ],
    },
    "काट": {
        "default_analysis": "KAT_NOUN",
        "analyses": {
            "KAT_NOUN":  {"retain": False, "branch": "C6", "meaning": "cut / trim (noun)"},
            "KATA_IMP":  {"retain": True,  "branch": "C2-IMP", "meaning": "cut! (imperative, mid-polite)"},
        },
        "positive": [
            ("KAT_NOUN", 3, _p_genitive_prev),
            ("KAT_NOUN", 3, _p_adjective_noun_prev),
            ("KAT_NOUN", 3, _p_finite_verb_next),
            ("KATA_IMP", 4, _p_cuttable_class),
            ("KATA_IMP", 3, _p_sentence_final_imperative),
            ("KATA_IMP", 3, _p_midpol_subject_clause_final),
        ],
    },
    "मार": {
        "default_analysis": "MAR_NOUN",
        "analyses": {
            "MAR_NOUN": {"retain": False, "branch": "C6", "meaning": "blow / hit / impact (noun)"},
            "MARA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "hit / kill / strike! (imperative)"},
        },
        "positive": [
            ("MAR_NOUN", 3, _p_genitive_prev),
            ("MAR_NOUN", 3, _p_adjective_noun_prev),
            ("MAR_NOUN", 3, _p_finite_verb_next),
            ("MARA_IMP", 4, _p_hittable_class),
            ("MARA_IMP", 3, _p_sentence_final_imperative),
            ("MARA_IMP", 3, _p_midpol_subject_clause_final),
        ],
    },
    "बेच": {
        "default_analysis": "BEC_NOUN",
        "analyses": {
            "BEC_NOUN":  {"retain": False, "branch": "C6", "meaning": "sale stem (default)"},
            "BECA_IMP":  {"retain": True,  "branch": "C2-IMP", "meaning": "sell! (imperative, mid-polite)"},
        },
        "positive": [
            ("BEC_NOUN", 3, _p_genitive_prev),
            ("BEC_NOUN", 3, _p_finite_verb_next),
            ("BECA_IMP", 4, _p_sellable_class),
            ("BECA_IMP", 3, _p_sentence_final_imperative),
            ("BECA_IMP", 3, _p_midpol_subject_clause_final),
        ],
    },
    "उठ": {
        "default_analysis": "UTH_DEFAULT",
        "analyses": {
            "UTH_DEFAULT": {"retain": False, "branch": "C6", "meaning": "bare stem (default)"},
            "UTHA_IMP":    {"retain": True,  "branch": "C2-IMP", "meaning": "wake up / get up! (imperative)"},
        },
        "positive": [
            ("UTH_DEFAULT", 3, _p_genitive_prev),
            ("UTH_DEFAULT", 3, _p_finite_verb_next),
            ("UTHA_IMP", 4, _p_wake_class),
            ("UTHA_IMP", 3, _p_sentence_final_imperative),
            ("UTHA_IMP", 3, _p_midpol_subject_clause_final),
        ],
    },
    "चढ": {
        "default_analysis": "CADH_DEFAULT",
        "analyses": {
            "CADH_DEFAULT": {"retain": False, "branch": "C6", "meaning": "bare stem (default)"},
            "CADHA_IMP":    {"retain": True,  "branch": "C2-IMP", "meaning": "climb / board! (imperative)"},
        },
        "positive": [
            ("CADH_DEFAULT", 3, _p_genitive_prev),
            ("CADH_DEFAULT", 3, _p_finite_verb_next),
            ("CADHA_IMP", 4, _p_climbable_class),
            ("CADHA_IMP", 3, _p_sentence_final_imperative),
            ("CADHA_IMP", 3, _p_midpol_subject_clause_final),
        ],
    },
    "सिंह": {
        "default_analysis": "SINGH_LION",
        "analyses": {
            "SINGH_SURNAME": {"retain": False, "branch": "C6", "meaning": "Singh (surname / caste) — singh"},
            "SINGH_LION":    {"retain": True,  "branch": "C6", "meaning": "lion (animal) — singha"},
        },
        "positive": [
            ("SINGH_LION", 3, _p_singh_animal),
            ("SINGH_LION", 3, _p_genitive_prev),
            ("SINGH_SURNAME", 3, _p_singh_surname),
        ],
    },
}

CLR_SURFACES = frozenset(CLR_REGISTRY)


def resolve(word, prev=None, nxt=None, _seen=None, window=None):
    """Select the CLR analysis for `word` given neighbor surfaces and optional
    wider clause window. Pure function; no reflection, no swallowed errors."""
    s = _nz.NFC(word)
    entry = CLR_REGISTRY.get(s)
    if entry is None:
        return None
    p = _norm_ctx(prev)
    n = _norm_ctx(nxt)
    analyses = entry["analyses"]

    for aid, tier, fn in entry.get("positive", ()):
        if fn(p, n, window):
            a = analyses[aid]
            note = ("CLR: %s selected (%s) [tier %d] -> %s"
                    % (aid, a["meaning"], tier,
                       "RETAIN" if a["retain"] else "DELETE"))
            return a["branch"], a["retain"], note, aid

    aid = entry["default_analysis"]
    a = analyses[aid]
    note = ("CLR: %s default (%s) -> %s"
            % (aid, a["meaning"], "RETAIN" if a["retain"] else "DELETE"))
    return a["branch"], a["retain"], note, aid


def explain(word, prev=None, nxt=None, window=None):
    """Debug trace for one token: candidate analyses, selected analysis,
    and evidence. Accepts `window` so debug output matches production exactly."""
    s = _nz.NFC(word)
    entry = CLR_REGISTRY.get(s)
    if entry is None:
        return {"surface": s, "registered": False}
    branch, retain, note, aid = resolve(word, prev=prev, nxt=nxt, window=window)
    out = {
        "surface": s,
        "registered": True,
        "prev": _norm_ctx(prev),
        "nxt": _norm_ctx(nxt),
        "candidate analyses": sorted(entry["analyses"]),
        "selected": aid,
        "meaning": entry["analyses"][aid]["meaning"],
        "schwa action": "RETAIN" if retain else "DELETE",
        "branch": branch,
        "evidence": note,
    }
    if window:
        out["window"] = list(window)
    return out
