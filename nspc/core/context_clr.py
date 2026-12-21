# -*- coding: utf-8 -*-
"""
nspc/core/context_clr.py
=====================================================================
SHARED generic Contextual CLR classifier — the ONE source of truth for
the context-sensitive noun/verb resolution of VERIFIED-but-unregistered
verb stems.

Imports shared constants and morphological predicates from `clr_data.py` so
there is zero duplication and no lazy circular import with `clr.py`.
"""
from .clr_data import (
    ADJECTIVE_NOUN_PRE,
    ADVERBIAL_MODIFIERS as _ADVERBIAL_MODIFIERS,
    CROSS_OBJECTS as _CROSS_OBJECTS,
    CTX_PUNCT as _CTX_PUNCT,
    FILLABLE_OBJECTS as _FILLABLE_OBJECTS,
    FINITE_VERB_FORMS,
    GENITIVE_POST,
    INTIMATE_PRONOUNS as _INTIMATE,
    LOCATION_WORDS as _LOCATION_WORDS,
    MID_IMPERATIVE_PRONOUNS,
    OBEYABLE_OBJECTS as _OBEYABLE_OBJECTS,
    OPENABLE_OBJECTS as _OPENABLE_OBJECTS,
    PLAYABLE_OBJECTS as _PLAYABLE_OBJECTS,
    RUB_OBJECTS as _RUB_OBJECTS,
    SIMPLE_DEMONSTRATIVES as DEMONSTRATIVES,
    STOPPABLE_OBJECTS as _STOPPABLE_OBJECTS,
    is_finite_verb_form,
    is_locative_imperative_prev,
    norm_ctx as _norm_ctx,
)
from .verb_stems import VERIFIED_VERB_STEMS

_NOUN_HOMOGRAPH_STEMS = {
    "खेल", "मान", "दिन",
    "नाच", "जित", "हार", "सोच", "खोज", "दौड", "नाप", "तौल", "लुट", "ठग",
    "सुन", "बस", "तार", "तर", "खोल", "भर", "झर", "छुट", "दल", "बालेन",
}

NOMINAL_SUFFIXES = ("को", "का", "की", "ले", "मा", "बाट", "सँग", "लाई", "हरू")
COPULA_WORDS = ("छ", "छन्", "छौ", "थियो", "थिए", "हो", "है")

CLAUSE_BOUNDARY = {
    "र", "अनि", "तथा", "तर", "भने", "वा", "अथवा", "नत्र",
    "भएमा", "नगरेमा", "नभएमा", "खण्डमा",
    "गरेर", "राखेर", "भनेर", "खसेर", "परेर",
    "नगरी", "नबसी", "नकुरी", "नभनी", "नगएर",
    "गर्दै", "हुँदै",
    "गरेपछि", "भएपछि", "गर्नुअघि", "पछि",
    "भएकाले", "भएकोले", "किनभने", "त्यसैले",
    "पनि",
}

_IMP_FREQ = frozenset({
    "गर", "सोच", "नाप", "तौल", "नाच", "दौड", "जित", "हार",
    "खोज", "लुट", "ठग", "बोल", "पढ", "लिन", "रोक", "भेट",
    "मिल", "राख", "कुद", "भन", "हेर",
})

# Isolated homograph surfaces whose owner-ruled default reading is the NOUN,
# overriding the middle-polite imperative register default above. Only the
# no-context case changes; every contextual branch still applies.
#   2026-11-06 लुट -> luT (now governed in the lexicon)
#   2026-12-05 खोज -> kh o j (owner ear ruling)
_BARE_NOUN_DEFAULT = frozenset({"खोज"})

_IMP_PREV_OBJECTS = (
    _LOCATION_WORDS
    | _OPENABLE_OBJECTS
    | _FILLABLE_OBJECTS
    | _RUB_OBJECTS
    | _CROSS_OBJECTS
    | _ADVERBIAL_MODIFIERS
    | _PLAYABLE_OBJECTS
    | _OBEYABLE_OBJECTS
    | _STOPPABLE_OBJECTS
)

GENERIC_CLR_HIGH = "GENERIC_CLR_HIGH"
GENERIC_CLR_MEDIUM = "GENERIC_CLR_MEDIUM"
POSSIBLE_COLLISION = "POSSIBLE_COLLISION"
UNRESOLVED_COLLISION = "UNRESOLVED_COLLISION"
NOT_A_COLLISION = "NOT_A_COLLISION"

CATEGORIES = (GENERIC_CLR_HIGH, GENERIC_CLR_MEDIUM, POSSIBLE_COLLISION,
              UNRESOLVED_COLLISION, NOT_A_COLLISION)


def classify_context(surface, prev=None, nxt=None):
    """Classify a bare surface in its real bigram context."""
    s = _norm_ctx(surface)
    p = _norm_ctx(prev)
    n = _norm_ctx(nxt)

    if s is None or s not in VERIFIED_VERB_STEMS:
        return {"category": NOT_A_COLLISION, "retain": None, "branch": None,
                "note": "surface is not a VERIFIED verb stem"}
    if s.endswith(NOMINAL_SUFFIXES):
        return {"category": NOT_A_COLLISION, "retain": None, "branch": None,
                "note": "attached nominal morphology (noun phrase)"}
    if n in COPULA_WORDS:
        return {"category": UNRESOLVED_COLLISION, "retain": None,
                "branch": None,
                "note": "copula/auxiliary next: noun vs verb both plausible"}
    # Block 3: SOV noun head immediately before a finite verb (curated OR
    # productive past/future inflection), gated to genuine noun homographs.
    if n is not None and is_finite_verb_form(n) and s in _NOUN_HOMOGRAPH_STEMS:
        return {"category": GENERIC_CLR_HIGH, "retain": False, "branch": "C6",
                "note": "object/subject noun before a finite verb (SOV) -> DELETE"}
    if p is not None and p not in _IMP_PREV_OBJECTS and p.endswith(GENITIVE_POST):
        return {"category": GENERIC_CLR_HIGH, "retain": False, "branch": "C6",
                "note": "noun head after genitive postposition -> DELETE"}
    if p is not None and p in ADJECTIVE_NOUN_PRE:
        return {"category": GENERIC_CLR_HIGH, "retain": False, "branch": "C6",
                "note": "noun head after attributive adjective -> DELETE"}
    if n is not None and n in VERIFIED_VERB_STEMS and s in _NOUN_HOMOGRAPH_STEMS:
        return {"category": GENERIC_CLR_HIGH, "retain": False, "branch": "C6",
                "note": "object noun before a bare verb stem (V-O double) -> DELETE"}
    if n is None and p is not None and p in _NOUN_HOMOGRAPH_STEMS \
            and s in VERIFIED_VERB_STEMS:
        return {"category": GENERIC_CLR_HIGH, "retain": True,
                "branch": "C2-IMP",
                "note": "sentence-final verb of a V-O double -> RETAIN"}
    if p is not None and p in MID_IMPERATIVE_PRONOUNS:
        return {"category": GENERIC_CLR_HIGH, "retain": True,
                "branch": "C2-IMP",
                "note": "mid-register imperative (तिमी/तपाईं) -> RETAIN"}
    if n is None and p is not None and p not in DEMONSTRATIVES and (
        p in _IMP_PREV_OBJECTS or is_locative_imperative_prev(p)
    ):
        return {"category": GENERIC_CLR_HIGH, "retain": True,
                "branch": "C2-IMP",
                "note": "sentence-final imperative after locative/object -> RETAIN"}
    if n is None and p is not None and p in _INTIMATE and s in _IMP_FREQ:
        return {"category": GENERIC_CLR_HIGH, "retain": False,
                "branch": "C2-IMP",
                "note": "intimate 2sg pronoun (तँ/त) + frequent-imperative stem -> intimate imperative DELETE"}
    # Owner ruling 2026-12-05 (खोज): the ISOLATED surface is the noun
    # "search" (kh o j), not the middle-polite imperative. This is the same
    # shape as the 2026-11-06 लुट ruling — an owner-ear exception for one
    # stem, not a change to the register default. Real imperatives still
    # retain through the context branches below.
    if n is None and p is None and s in _BARE_NOUN_DEFAULT:
        return {"category": GENERIC_CLR_HIGH, "retain": False,
                "branch": "C6",
                "note": "owner-ruled isolated noun default (2026-12-05) -> DELETE"}
    if n is None and p not in DEMONSTRATIVES and s in _IMP_FREQ and p not in _INTIMATE:
        return {"category": GENERIC_CLR_HIGH, "retain": True,
                "branch": "C2-IMP",
                "note": "sentence-final / bare imperative (imperative-frequent stem, middle-polite default) -> RETAIN"}
    if n is None and p is not None and p not in DEMONSTRATIVES:
        return {"category": POSSIBLE_COLLISION, "retain": None, "branch": None,
                "note": "ambiguous content-prev; preserve noun default"}
    return {"category": POSSIBLE_COLLISION, "retain": None, "branch": None,
            "note": "weak/ambiguous context; preserve default"}
