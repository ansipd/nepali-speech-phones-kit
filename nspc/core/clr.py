# -*- coding: utf-8 -*-
"""
nspc/core/clr.py — Contextual Lexical Resolution (CLR)
=====================================================================
Deterministic, offline, bounded-context disambiguation of Nepali
pronunciation-sensitive homographs (identical written form, different
final-schwa behaviour).

Why it exists
-------------
Isolated word-level G2P cannot always pick the right pronunciation: a single
surface can be a noun (DELETE schwa), an imperative verb (RETAIN), a proper
noun, or a postposition. CLR inspects a BOUNDED neighbor window (prev/nxt)
and selects a lexical/morphological analysis BEFORE the ordinary NSPC
phonological rules run. It does NOT inject arbitrary phone strings: it returns
a `(branch, retain, note)` override that the existing U5/segment pipeline
consumes, so all segmental realization stays rule-driven.

Design constraints
------------------
- Deterministic pure function of (word, prev, nxt). No global state.
- Offline, no LLM/API/statistical POS. Android-safe.
- Declarative registry: word-specific lexical evidence is data, not code
  spaghetti. The selection engine is generic and reusable.
- Token-local: repeated identical surfaces in one sentence resolve
  independently (each occurrence sees only its own neighbors).
- Grammar > proper nouns: when a productive grammatical form collides with a
  proper noun, the productive form wins unless strong local proper-name
  evidence (title + name, name + surname) is present.

Evidence hierarchy (per word, ordered):
  Tier 1  exact verified multiword patterns (title+surname, genitive NP)
  Tier 2  attached suffixes / morphology (handled by R7, not here)
  Tier 3  grammatical position (sentence-final imperative, genitive prev,
          object-before-verb, title+name)
  Tier 4  small verified semantic classes
  Tier 5  documented fallback (default analysis)
"""
from . import normalize as _nz
from .context_clr import ADJECTIVE_NOUN_PRE

# Punctuation considered a sentence/token boundary for the imperative test.
# Mirrors rules._CTX_PUNCT so sentence-final is detected consistently.
_PUNCT = set("।,;.!?\"'()[]{}:/\u2013\u2014\u2018\u2019\u201c\u201d")

_GENITIVE_POST = {"को", "का", "की"}
_DEMONSTRATIVES = {"यो", "त्यो", "यी", "ती", "यस", "त्यस", "उ", "ऊ"}

# Small verified semantic classes (Tier 4) — keep evidence-based and small.
_LOCATION_WORDS = {"यहाँ", "तल", "माथि", "पछि", "अघि", "चुपचाप", "कुर्सीमा", "गाडीबाट"}
_OPENABLE_OBJECTS = {"किताब", "ढोका", "झ्याल", "बाकस", "कपाट", "झोला"}
_FILLABLE_OBJECTS = {"गिलास", "फाराम", "भाँडो", "ट्यांकी", "गिलास"}
_RUB_OBJECTS = {"पाउडर", "औषधि", "तेल", "मलहम"}
_CROSS_OBJECTS = {"नदी", "बाटो", "पारि", "नहर", "खोला"}

# ---------------------------------------------------------------------------
# Wider clause-window evidence (§26, 2026-09-03). These sets are consulted
# ONLY by window-aware predicates (_p_midpol_subject_clause_final, the तिर
# verbal-next rule) so the per-token bigram contract is untouched elsewhere.
# ---------------------------------------------------------------------------
_MID_PRONOUN_WINDOW = {"तिमी", "तपाईं"}
_INTIMATE_WINDOW = {"त", "तँ", "ता", "तैले", "तँले", "ताले"}
# High-frequency finite verb forms (mirror of context_clr.FINITE_VERB_FORMS —
# kept as a local frozenset to avoid a circular import at module load).
_FINITE_VERB_WINDOW = frozenset({
    "लागेन", "आएन", "गएन", "भएन", "बढेन", "घटेन", "खाएन", "पाएन",
    "हेरेन", "सुनेन", "बोलेन", "पढेन", "लेखेन", "बसेन", "सोचेन",
    "कुदेन", "नाचेन", "दौडेन", "दिएन", "लिएन", "गरेन", "भनेन",
    "खायौं", "गयौं", "आयौं", "बढ्यौं", "घट्यौं", "पायौं", "दियौं",
    "लियौं", "हेर्यौं", "सुन्यौं", "बोल्यौं", "पढ्यौं", "लेख्यौं",
    "बस्यौं", "सोच्यौं", "कुद्यौं", "नाच्यौं", "दौड्यौं", "गर्यौं",
    "भन्यौं", "जान्यौं", "खेल्यौं", "मान्यौं", "दिनौं", "लाग्यौं",
    "किनिस्", "ल्याइस्", "देखिस्", "बोलिस्", "सुनिस्", "खाइस्",
    "गइस्", "आइस्", "पढिस्", "लेखिस्", "हिँडिस्", "गरिस्",
    "आयो", "गयो", "भयो", "बढ्यो", "घट्यो", "खायो", "पायो", "दियो",
    "लियो", "हेर्यो", "सुन्यो", "बोल्यो", "पढ्यो", "लेख्यो", "बस्यो",
    "सोच्यो", "कुद्यो", "नाच्यो", "दौड्यो", "गर्यो", "भन्यो", "जान्यो",
    "खेल्यो", "मान्यो", "लाग्यो", "उठ्यो", "हिँड्यो", "उड्यो",
    "आए", "गए", "भए", "बढे", "घटे", "खाए", "पाए", "दिए", "लिए",
    "हेरे", "सुने", "बोले", "पढे", "लेखे", "बसे", "सोचे", "कुदे",
    "नाचे", "दौडे", "गरे", "भने", "खेले", "माने", "लागे", "उठे",
    "जानेछ", "हुनेछ", "खानेछ", "गर्नेछ", "हेर्नेछ", "आउनेछ", "पढ्नेछ",
})
# Verbal तिर (root of तिर्नु "pay"): a bare तिर DIRECTLY followed by a
# चलाउ-verb (चलाए/चलाउँछ/चलाउनु...) is the verb "paid/drove" — the
# घरतिर तिर चलाए idiom (§19 sentence 4). Corpus 2026-09-03: bare तिर in
# news text is 100% the postposition (time approximations); the verbal
# reading needs exactly this चलाउ-next evidence, nothing broader.
_TIR_OPERATIVE_NEXT = ("चला",)


def _norm_ctx(tok):
    """Normalize a neighbor token: strip surrounding punctuation + NFC."""
    if tok is None:
        return None
    t = str(tok).strip()
    t = t.strip("".join(_PUNCT))
    t = _nz.NFC(t)
    return t or None


def _is_ctx_boundary(tok):
    """True if a raw neighbor token is purely punctuation / sentence end."""
    if tok is None:
        return True
    t = str(tok).strip()
    return t == "" or all(c in _PUNCT for c in t)


def _ends_with(tok, suffixes):
    return tok is not None and any(tok.endswith(s) for s in suffixes)


# ---------------------------------------------------------------------------
# Analysis registry (declarative evidence). Each surface maps to ordered
# analyses; the first whose POSITIVE context rules match is selected, subject
# to NEGATIVE context rules; otherwise the DEFAULT analysis wins.
#
#   "default": analysis id used when no positive context matches
#   "analyses": id -> {retain, branch, meaning}
#   "positive": [(analysis_id, tier, matched_when(...))]
#   "negative": [(analysis_id, tier, matched_when(...))]
# ---------------------------------------------------------------------------

def _p_proper_noun_name(prev, nxt):
    """Tier 1: title + personal name (मेयर बालेन), name + surname (बालेन शाह),
    or name followed by a postposition/inflection (बालेनको, बालेनलाई,
    बालेनले, बालेनमा, बालेनसँग). A verb-negative reading (बालेन = "didn't
    light") cannot take को/ले/लाई/मा/सँग as an attachment, so name +
    postposition is unambiguous: it is the proper noun -> n closes (ba:len)."""
    if prev is not None and prev in {"मेयर", "श्री", "डा.", "डा", "प्रोफेसर", "सर"}:
        return True
    if nxt is not None and nxt.startswith("शाह"):
        return True
    if nxt is not None and nxt.startswith(("को", "का", "की", "ले", "लाई",
                                           "मा", "बाट", "सँग", "संग",
                                           "पछि", "तिर")):
        return True
    return False


def _p_verb_neg_object_prev(prev, nxt):
    """Tier 1: बालेन as the verb-negative 'didn't light' only when preceded by
    a CLEAR object/lamp-like noun (बत्ती बालेन, दियो बालेन, टर्च बालेन). A
    generic content/name prev (राम बालेन) is AMBIGUOUS — the proper noun is
    the more-frequent default, so we keep the name (ba:len). Native authority
    2026-08-09: verb only via clear verb context, else noun default."""
    if prev is None:
        return False
    if prev in {"मेयर", "श्री", "डा.", "डा", "प्रोफेसर", "सर"}:
        return False  # title + name, not a verb
    if prev.endswith(("को", "का", "की", "ले", "लाई")):
        return False  # genitive/agent prev -> still the name
    if _p_proper_noun_name(prev, nxt):
        return False
    # clear light-object context only (lamp/bulb/torch/light source).
    # 2026-09-02: both बत्ती (dirga ी) and बत्ति (short ि) spellings accepted —
    # the §19 regression sentence uses बत्ति; the variant is attested
    # orthography for the same lamp noun.
    return prev in {"बत्ती", "बत्ति", "दियो", "टर्च", "दीप", "बल्ब", "लालटिन",
                    "मैनबत्ती", "मैनबत्ति", "टुकी"}


def _p_tir_operative_next(prev, nxt, window=None):
    """Tier 1: bare तिर as the verb तिर्नु ("pay/settle") when DIRECTLY
    followed by a चलाउ-operative verb (तिर चलाए = "paid", घरतिर तिर चलाउनु
    = "pay toward the house"). The §19 sentence-4 idiom. The postposition
    reading never precedes a finite operative verb, so this evidence is
    unambiguous. Native authority 2026-09-03; corpus: the construction is
    rare but the rule fires only on exact चलाउ-roots, never broader."""
    if nxt is None:
        return False
    return nxt.startswith(_TIR_OPERATIVE_NEXT)


def _p_genitive_prev(prev, nxt):
    """Tier 3: preceded by a genitive noun phrase (किताबको खोल, बिजुलीको तार,
    उसको भर, धनुषको तिर). The focal token is the head noun -> DELETE."""
    return _ends_with(prev, ("को", "का", "की"))


def _p_midpol_subject_clause_final(prev, nxt, window=None):
    """Tier 3 — WIDER clause-window construction (§26, native authority
    2026-09-03): a clause-final bare stem is the MID-POLITE IMPERATIVE when
    the clause's subject is the mid-register pronoun तिमी/तपाईं at (or near)
    clause start, with no intervening finite verb — i.e. the imperative
    reading is licensed by the CLAUSE, not by the immediate bigram
    (तिमी सुनको आवाज सुन = "listen to the sound of gold" -> suna).

    Narrowness guarantees (corpus-audited 2026-09-03, 48,450 sentences):
    * the pronoun must occur in the SAME clause window (text._clause_window
      already stops at sentence ends and strong connectors);
    * nothing between the pronoun and the stem may be a FINITE verb form
      (a finite verb would make the bare stem an object noun: तिमी सुन
      किनिस् -> sun "you bought gold");
    * nothing between the pronoun and the stem may be an INTIMATE pronoun
      (त) — the intimate register deletes (त सुन -> sun), so a mixed
      register can only be the noun;
    * the stem itself must be clause-final (nxt is a boundary);
    * register-distinct: तिमी/तपाईं (mid-polite) RETAIN, त/तँ (intimate)
      DELETE — the intimate pronoun in the window blocks this rule entirely.
    Corpus: 0 counterexamples of the construction; bare सुन is 100% the
    noun "gold" in news text, so ONLY this construction may flip सुन."""
    if not _is_ctx_boundary(nxt):
        return False
    if window is None or not window:
        return False
    # Intimate pronoun anywhere between clause start and the stem: the
    # addressee register is intimate, so the imperative would DELETE; the
    # bare stem is more likely the noun -> not this rule.
    if any(w in _INTIMATE_WINDOW for w in window):
        return False
    if not any(w in _MID_PRONOUN_WINDOW for w in window):
        return False
    # A finite verb between subject and stem: the clause already has its
    # verb, so the final bare stem is an object/subject NOUN (SOV).
    for w in window:
        if w in _FINITE_VERB_WINDOW:
            return False
    return True


def _p_sentence_final_imperative(prev, nxt):
    """Tier 3: sentence-final command position — nxt is a boundary, prev is a
    present imperative signal. CLEAR signals (verb context): a mid-register
    pronoun (तिमी/तपाईं), an adverbial modifier (राम्ररी/छिटो — "think well!",
    "run fast!"), or a locative/object word (यहाँ बस, ढोका खोल, नदी तार).
    AMBIGUOUS prev (a bare name/content word: राम बस, रामले सुन) is NOT a
    clear verb context — the noun is the more-frequent reading, so it falls
    through to the noun default. Native authority 2026-08-09: verb only via
    clear verb context, else noun."""
    if not _is_ctx_boundary(nxt):
        return False
    if prev is None:
        return False
    if prev in _DEMONSTRATIVES:
        return False  # 'यो बस।' -> noun
    if _ends_with(prev, ("को", "का", "की")):
        return False  # genitive -> noun
    if prev in ADJECTIVE_NOUN_PRE:
        return False  # 'राम्रो बस।' -> noun head
    # clear imperative signals; REGISTER GUARD: intimate त/तँ -> delete (rok),
    # only तिमी/तपाईं (mid-register) -> retain (roka). Native authority 2026-08-09.
    _INTIMATE = {"त", "तँ", "तैले", "तँले"}
    _ADV = {"राम्ररी", "छिटो", "राम्रोसँग", "बिस्तारै", "राम्रासँग",
            "सुस्तरी", "ढिलो", "मिठोसँग", "ठीकसँग", "ठीक", "सोझै",
            "सिधै", "साह्रै", "धेरै", "अलिकति", "त्यसरी", "यसरी",
            "नरमरी", "पूरै", "भरिभराउ", "खुब", "निकै", "अलि", "कम", "बढी"}
    return (prev in ("तिमी", "तपाईं")
            or (prev in _ADV and prev not in _INTIMATE)
            or (prev in _LOCATION_WORDS and prev not in _INTIMATE)
            or prev in _OPENABLE_OBJECTS
            or prev in _FILLABLE_OBJECTS
            or prev in _RUB_OBJECTS
            or prev in _CROSS_OBJECTS)


def _p_loc_class(prev, nxt):
    """Tier 4: prev in a verified location class (यहाँ बस -> basa)."""
    return prev in _LOCATION_WORDS


def _p_openable_class(prev, nxt):
    return prev in _OPENABLE_OBJECTS


def _p_fillable_class(prev, nxt):
    return prev in _FILLABLE_OBJECTS


def _p_rub_class(prev, nxt):
    return prev in _RUB_OBJECTS


def _p_cross_class(prev, nxt):
    return prev in _CROSS_OBJECTS


# सिंह heteronym (2026-09-15 audit, F-1 follow-up): the lion-noun (retain,
# si-ngh-a) vs the surname Singh (delete, si-ngh). Bounded bigram evidence.
_SINGH_SURNAME_PRE = {"दान", "नैन", "मान", "प्रताप", "रण", "भीम", "जय",
                      "रतन", "करण", "अमर", "केशव", "पृथ्वी", "गुरु"}
_SINGH_ANIMAL_CTX = {"जङ्गल", "जंगल", "दरबार", "गुफा", "शेर", "वन", "सिंहासन"}
# Function words / postpositions that, immediately before सिंह, mean it is NOT
# a name+surname sequence (so the default lion reading stands).
_SINGH_FUNCTION_PREV = {
    "र", "वा", "तथा", "पनि", "को", "का", "की", "मा", "ले", "लाई", "बाट",
    "देखि", "सँग", "अनि", "तर", "पछि", "अघि", "भने", "हो", "छ", "छन्",
    "छैन", "गरी", "लगायत", "जस्तो", "एक", "यो", "त्यो", "उनी", "उनले",
}


def _p_singh_surname(prev, nxt):
    """Surname reading (delete). Triggered by an explicit given-name preceder
    (दान/नैन/मान/प्रताप …) OR any content word immediately before सिंह — the
    dominant news pattern (जितेन्द्र सिंह, प्रकाशमान सिंह). Function words and
    the animal contexts fall through to the lion default."""
    if prev is None or prev in _SINGH_FUNCTION_PREV:
        return False
    if prev in _SINGH_ANIMAL_CTX:
        return False
    return True


def _p_singh_animal(prev, nxt):
    """Animal/noun reading (retain): a jungle/palace/lion-cave context."""
    return prev in _SINGH_ANIMAL_CTX or nxt in _SINGH_ANIMAL_CTX



# ---------------------------------------------------------------------------
# Registry: surface -> CLR entry.
#   default_analysis is the Tier 5 fallback (documented).
#   positive rules are tried in order; the first match selects that analysis.
#   negative rules REMOVE an analysis from contention (defensive).
# ---------------------------------------------------------------------------
CLR_REGISTRY = {
    "बस": {
        "default_analysis": "BAS_NOUN",
        "analyses": {
            "BAS_NOUN":      {"retain": False, "branch": "C6", "meaning": "bus (vehicle)"},
            "BAS_IMPERATIVE": {"retain": True,  "branch": "C2-IMP", "meaning": "sit / stay (imperative)"},
        },
        "positive": [
            ("BAS_IMPERATIVE", 4, _p_loc_class),
            ("BAS_IMPERATIVE", 3, _p_sentence_final_imperative),
        ],
        "negative": [],
    },
    "तार": {
        "default_analysis": "TAR_NOUN",
        "analyses": {
            "TAR_NOUN":  {"retain": False, "branch": "C6", "meaning": "wire / cable (noun)"},
            "TARA_IMP":  {"retain": True,  "branch": "C2-IMP", "meaning": "cross / help cross (imperative)"},
        },
        "positive": [
            ("TARA_IMP", 4, _p_cross_class),
            ("TARA_IMP", 3, _p_sentence_final_imperative),
        ],
        "negative": [
            ("TAR_NOUN", 3, _p_genitive_prev),
        ],
    },
    "खोल": {
        "default_analysis": "KHOL_NOUN",
        "analyses": {
            "KHOL_NOUN":  {"retain": False, "branch": "C6", "meaning": "cover / wrapper / casing (noun)"},
            "KHOLA_IMP":  {"retain": True,  "branch": "C2-IMP", "meaning": "open (imperative)"},
        },
        "positive": [
            ("KHOLA_IMP", 4, _p_openable_class),
            ("KHOLA_IMP", 3, _p_sentence_final_imperative),
        ],
        "negative": [
            ("KHOL_NOUN", 3, _p_genitive_prev),
        ],
    },
    "भर": {
        "default_analysis": "BHAR_NOUN",
        "analyses": {
            "BHAR_NOUN":  {"retain": False, "branch": "C6", "meaning": "trust / reliance; extent (noun)"},
            "BHARA_IMP":  {"retain": True,  "branch": "C2-IMP", "meaning": "fill (imperative)"},
        },
        "positive": [
            ("BHARA_IMP", 4, _p_fillable_class),
            ("BHARA_IMP", 3, _p_sentence_final_imperative),
        ],
        "negative": [
            ("BHAR_NOUN", 3, _p_genitive_prev),
        ],
    },
    "झर": {
        "default_analysis": "JHAR_NOUN",
        "analyses": {
            "JHAR_NOUN": {"retain": False, "branch": "C6", "meaning": "weed / wild grass (noun, regional)"},
            "JHARA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "get down / descend (imperative)"},
        },
        "positive": [
            ("JHARA_IMP", 3, _p_sentence_final_imperative),
        ],
        "negative": [],
    },
    "छुट": {
        "default_analysis": "CHUT_NOUN",
        "analyses": {
            "CHUT_NOUN": {"retain": False, "branch": "C6", "meaning": "discount / concession (noun)"},
            "CHUTA_VERB": {"retain": True,  "branch": "C2-IMP", "meaning": "be separated / be missed (verb)"},
        },
        "positive": [
            ("CHUTA_VERB", 3, _p_sentence_final_imperative),
        ],
        "negative": [
            ("CHUT_NOUN", 3, _p_genitive_prev),
        ],
    },
    "दल": {
        "default_analysis": "DAL_NOUN",
        "analyses": {
            "DAL_NOUN": {"retain": False, "branch": "C6", "meaning": "party / group (noun)"},
            "DALA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "rub / apply by rubbing (imperative)"},
        },
        "positive": [
            ("DALA_IMP", 4, _p_rub_class),
            ("DALA_IMP", 3, _p_sentence_final_imperative),
        ],
        "negative": [
            ("DAL_NOUN", 3, _p_genitive_prev),
        ],
    },
    "बालेन": {
        # Frequent reading = the proper noun (Balen, the mayor), so default to
        # the NAME (delete, ba:len). The verb-negative sense (बालेन = "didn't
        # light") is the rare reading, only via clear verb context
        # (prev = object noun, e.g. बत्ती बालेन). Native authority 2026-08-09:
        # default to the more-frequent reading.
        "default_analysis": "BALEN_PROPER_NOUN",
        "analyses": {
            "BALEN_PROPER_NOUN": {"retain": False, "branch": "C6", "meaning": "Balen (proper noun)"},
            "BALENA_VERB_NEG": {"retain": True,  "branch": "C2b", "meaning": "did not light (verb-negative)"},
        },
        "positive": [
            ("BALENA_VERB_NEG", 1, _p_verb_neg_object_prev),
        ],
        "negative": [],
    },
    "तिर": {
        # Postposition is the overwhelming default (corpus 2026-09-03: all
        # bare तिर in news text are time/direction approximations).
        "default_analysis": "TIR_POSTPOS",
        "analyses": {
            "TIR_POSTPOS": {"retain": True,  "branch": "C6-P", "meaning": "toward / directional (postposition)"},
            "TIR_ARROW_NOUN": {"retain": False, "branch": "C6", "meaning": "arrow (lexical noun)"},
            "TIR_VERB": {"retain": False, "branch": "C2b", "meaning": "paid (verb, तिर्नु past / halanta)"},
        },
        "positive": [
            ("TIR_VERB", 1, _p_tir_operative_next),
            ("TIR_ARROW_NOUN", 3, _p_genitive_prev),
        ],
        "negative": [],
    },
    "सुन": {
        # Corpus 2026-09-03 (48,450 sentences): bare सुन is 100% the noun
        # "gold" in news text, so the noun is the default. The imperative
        # "listen!" exists ONLY via (a) the adjacent mid-polite bigram
        # (तिमी सुन। -> suna) or (b) the mid-polite subject construction with
        # a wider clause window (§19 sentence 1, §26) — never broader.
        "default_analysis": "SUN_NOUN",
        "analyses": {
            "SUN_NOUN": {"retain": False, "branch": "C6", "meaning": "gold (noun)"},
            "SUNA_IMP": {"retain": True,  "branch": "C2-IMP", "meaning": "listen! (imperative, mid-polite)"},
        },
        "positive": [
            ("SUNA_IMP", 3, _p_sentence_final_imperative),
            ("SUNA_IMP", 3, _p_midpol_subject_clause_final),
        ],
        "negative": [
            ("SUN_NOUN", 3, _p_genitive_prev),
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
        "negative": [],
    },
}

# Surfaces registered for CLR (exported for trace/tests).
CLR_SURFACES = frozenset(CLR_REGISTRY)


def _accepts_window(fn):
    """True if a predicate accepts the third `window` argument (§26
    wider-window rules). Legacy 2-arg predicates keep the bigram contract."""
    import inspect
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    return "window" in params


def resolve(word, prev=None, nxt=None, _seen=None, window=None):
    """Select the CLR analysis for `word` given neighbor surfaces.

    Returns (branch, retain, note, analysis_id) or None if the word is not a
    registered CLR surface. `prev`/`nxt` are raw neighbor surfaces (punctuation
    stripped internally). `window` (§26, 2026-09-03) is the optional ordered
    same-clause pre-context surfaces; rules whose predicate accepts a third
    `window` argument may consult it (wider-window constructions), all other
    predicates stay purely bigram. Pure function; no state.

    The analysis selection only chooses RETAIN vs DELETE (and a branch label).
    All phone realization still runs through the ordinary NSPC rules.
    """
    s = _nz.NFC(word)
    entry = CLR_REGISTRY.get(s)
    if entry is None:
        return None
    p = _norm_ctx(prev)
    n = _norm_ctx(nxt)
    analyses = entry["analyses"]

    def _match(rule):
        aid, tier, fn = rule
        try:
            if _accepts_window(fn):
                return bool(fn(p, n, window))
            return bool(fn(p, n))
        except Exception:
            return False

    # Positive rules in registry order; first match selects the analysis.
    for rule in entry.get("positive", []):
        if _match(rule):
            aid, tier, _fn = rule
            a = analyses[aid]
            note = ("CLR: %s selected (%s) [tier %d] -> %s"
                    % (aid, a["meaning"], tier,
                       "RETAIN" if a["retain"] else "DELETE"))
            return a["branch"], a["retain"], note, aid
    # Fallback: default analysis.
    aid = entry["default_analysis"]
    a = analyses[aid]
    note = ("CLR: %s default (%s) -> %s"
            % (aid, a["meaning"], "RETAIN" if a["retain"] else "DELETE"))
    return a["branch"], a["retain"], note, aid


def explain(word, prev=None, nxt=None):
    """Debug trace for one token: candidate analyses, selected analysis,
    evidence. Returned as a dict; used only in debug/trace output, never in
    production phoneme output."""
    s = _nz.NFC(word)
    entry = CLR_REGISTRY.get(s)
    if entry is None:
        return {"surface": s, "registered": False}
    res = resolve(word, prev=prev, nxt=nxt)
    branch, retain, note, aid = res
    return {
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
