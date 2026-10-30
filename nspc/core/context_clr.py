# -*- coding: utf-8 -*-
"""
nspc/core/context_clr.py
=====================================================================
SHARED generic Contextual CLR classifier — the ONE source of truth for
the context-sensitive noun/verb resolution of VERIFIED-but-unregistered
verb stems (workflow §13 "one source of truth").

Both the production engine (rules.bigram_context_override) and the
validation tool (tools/validate_text.py) consult this same classifier,
so a HIGH-confidence decision alters production output exactly as it is
reported, and a MEDIUM / POSSIBLE / UNRESOLVED decision preserves the
ordinary NSPC fallback in both places (§14 "HIGH alters output, MEDIUM
logged, UNRESOLVED fallback").

Precision policy (workflow §15 mandatory blockers):
  * only a root in verb_stems.VERIFIED_VERB_STEMS may ever be probed
    with a verb interpretation — invented tokens never are;
  * the specialized negative allowlist normalize._VERB_NEG_STEMS is
    NEVER consulted here, so a negative-form-only stem cannot enable
    generic CLR (§9);
  * attached nominal morphology on the surface excludes an imperative;
  * a copular/auxiliary next-word makes noun vs verb BOTH plausible ->
    UNRESOLVED (never alters output);
  * every decision is pattern-based (modifier+verb, object+verb,
    genitive-prev noun head, mid-register pronoun), never phrase
    mapping.
"""
from .verb_stems import VERIFIED_VERB_STEMS

# Genuine noun-verb homographs (native authority 2026-08-09): stems that have
# a REAL noun reading AND a verb reading. ONLY these can form a V-O double
# (खेल खेल = "play the game", दौड दौड = "run the race", नाच नाच = "dance a
# dance", सुन सुन = "listen to gold"? no — सुन सुन = "sun suna"). A verb-ONLY
# stem (कुद, गर, बोल, पढ, रोक, ...) has NO noun reading, so "कुद कुद" (run
# run) is nonsense and is NOT a V-O double. This set drives the V-O double
# object-guard and sentence-final rules.
_NOUN_HOMOGRAPH_STEMS = {
    # R8 heteronym trio (noun + verb readings).
    "खेल", "मान", "दिन",
    # 2nd-expansion native noun-verb homographs (नाच/जित/हार/सोच/खोज/दौड/
    # नाप/तौल/लुट/ठग — noun "dance/win/defeat/thought/search/race/measure/
    # weight/loot/cheat" + verb).
    "नाच", "जित", "हार", "सोच", "खोज", "दौड", "नाप", "तौल", "लुट", "ठग",
    # सुन (noun "gold" + verb "listen"), बस (noun "bus" + verb "stay"),
    # तार (noun "wire" + verb "cross"), तर (noun "cream" + conjunction),
    # खोल/भर/झर/छुट/दल/बालेन (CLR noun/name + verb).
    "सुन", "बस", "तार", "तर", "खोल", "भर", "झर", "छुट", "दल", "बालेन",
}


# Attached nominal morphology on the SURFACE excludes a bare imperative
# (नाचको, सोचमा, ...). A token carrying one of these is a noun phrase.
NOMINAL_SUFFIXES = ("को", "का", "की", "ले", "मा", "बाट", "सँग", "लाई", "हरू")

# Copular / auxiliary next-word: can be a copula (noun reading, DELETE)
# or a verb auxiliary (RETAIN). Both strongly supported -> UNRESOLVED,
# preserve the fallback (never alter output on a coin flip).
COPULA_WORDS = ("छ", "छन्", "छौ", "थियो", "थिए", "हो", "है")

# Common FINITE verb forms (native authority 2026-08-09): a bare homograph
# stem IMMEDIATELY followed by one of these is the object/subject NOUN, because
# Nepali is SOV — the finite verb is clause-final, so the bare stem right
# before it cannot itself be the verb (सुन किनिस् = "bought gold" -> sun,
# तर खायौं = "ate the cream" -> tar, तर लागेन = "no cream formed" -> tar,
# तार ल्याइस् = "brought the wire" -> ta:r). The set is curated to common
# daily past/finite forms; the generic "stem + finite verb -> noun DELETE"
# rule is UNIVERSAL (applies to every VERIFIED stem), not a per-word list.
# auto_tag's verb flag alone is unreliable here (it misses खायो/आयो/बढ्यो),
# so we keep an explicit inventory of high-frequency finite forms.
FINITE_VERB_FORMS = {
    # negative past / perfect (3sg) — लागेन, आएन, गएन, भएन, बढेन, खाएन
    "लागेन", "आएन", "गएन", "भएन", "बढेन", "घटेन", "खाएन", "पाएन",
    "हेरेन", "सुनेन", "बोलेन", "पढेन", "लेखेन", "बसेन", "सोचेन",
    "कुदेन", "नाचेन", "दौडेन", "दिएन", "लिएन", "गरेन", "भनेन",
    # 1pl past — खायौं, गयौं, आयौं, बढ्यौं, कुद्यौं
    "खायौं", "गयौं", "आयौं", "बढ्यौं", "घट्यौं", "पायौं", "दियौं",
    "लियौं", "हेर्यौं", "सुन्यौं", "बोल्यौं", "पढ्यौं", "लेख्यौं",
    "बस्यौं", "सोच्यौं", "कुद्यौं", "नाच्यौं", "दौड्यौं", "गर्यौं",
    "भन्यौं", "जान्यौं", "खेल्यौं", "मान्यौं", "दिनौं", "लाग्यौं",
    # 2sg intimate past — किनिस्, ल्याइस्, देखिस्, बोलिस्, सुनिस्
    "किनिस्", "ल्याइस्", "देखिस्", "बोलिस्", "सुनिस्", "खाइस्",
    "गइस्", "आइस्", "पढिस्", "लेखिस्", "हिँडिस्", "गरिस्",
    # 3sg masculine past — आयो, गयो, भयो, बढ्यो, खायो, कुद्यो
    "आयो", "गयो", "भयो", "बढ्यो", "घट्यो", "खायो", "पायो", "दियो",
    "लियो", "हेर्यो", "सुन्यो", "बोल्यो", "पढ्यो", "लेख्यो", "बस्यो",
    "सोच्यो", "कुद्यो", "नाच्यो", "दौड्यो", "गर्यो", "भन्यो", "जान्यो",
    "खेल्यो", "मान्यो", "लाग्यो", "उठ्यो", "हिँड्यो", "उड्यो",
    # 3pl / honorific past — आए, गए, भए, बढे, खाए
    "आए", "गए", "भए", "बढे", "घटे", "खाए", "पाए", "दिए", "लिए",
    "हेरे", "सुने", "बोले", "पढे", "लेखे", "बसे", "सोचे", "कुदे",
    "नाचे", "दौडे", "गरे", "भने", "खेले", "माने", "लागे", "उठे",
    # future / 3sg present forms that end a clause — जानेछ, हुनेछ, खानेछ
    "जानेछ", "हुनेछ", "खानेछ", "गर्नेछ", "हेर्नेछ", "आउनेछ", "पढ्नेछ",
}

# Mid-register imperative pronoun (R8-aligned): तिमी/तपाईं + bare stem
# is the mid-register imperative -> RETAIN.
MID_IMPERATIVE_PRONOUNS = ("तिमी", "तपाईं")

# Clause-boundary connectors (2026-08-10, §25): markers that end or join a
# clause/action. A bare VERIFIED stem whose NEXT token is one of these is NOT a
# sentence-final bare imperative — it is a non-final element of a coordinated /
# subordinated construction.
#
# STATUS — PREPARATORY / CONTEXT METADATA (honest labeling, production-readiness
# §16): this inventory is currently ONLY DEFINED. It is NOT consumed by the
# production scope logic today (verified: no production code path reads
# CLAUSE_BOUNDARY). No connector-aware scope resolution is claimed or tested.
# It exists as reference/context metadata for the planned WIDER clause-window
# CLR upgrade (§26). When that wider CLR is implemented, STRONG boundaries
# (sentence-final punctuation, coordinating conjunctions) must be
# distinguished from mere contextual markers (पनि, बरे पछि, भने ...) rather
# than treating every item identically.
#
# A connector does NOT by itself change any pronunciation rule.
CLAUSE_BOUNDARY = {
    # coordination / contrast
    "र", "अनि", "तथा", "तर", "भने", "वा", "अथवा", "नत्र",
    # conditional
    "भएमा", "नगरेमा", "नभएमा", "खण्डमा",
    # conjunctive / converbial
    "गरेर", "राखेर", "भनेर", "खसेर", "परेर",
    # negative conjunctive
    "नगरी", "नबसी", "नकुरी", "नभनी", "नगएर",
    # simultaneous / progressive
    "गर्दै", "हुँदै",
    # temporal
    "गरेपछि", "भएपछि", "गर्नुअघि", "पछि",
    # causal / result
    "भएकाले", "भएकोले", "किनभने", "त्यसैले",
    # concessive
    "पनि",
}

# Demonstratives are weak context for a bare-command reading: "त्यो सोच"
# is the noun (that thought), NOT an imperative.
DEMONSTRATIVES = ("यो", "त्यो", "यी", "ती")

# Genitive postpositions on the PREVIOUS word mark the surface as a noun
# head (फुटबलको खेल, उसको सोच) -> DELETE.
GENITIVE_POST = ("को", "का", "की")

# Strict attributive ADJECTIVES on the PREVIOUS word mark the surface as a
# noun head (लामो दौड "long run", राम्रो सोच "good thought", राम्रो नाच
# "good dance", ठूलो हार "big defeat") -> DELETE. Native review (2026-08-02,
# Part B): the imperative reading of adjective+stem is UNNATURAL in Nepali
# ("think well!" is राम्ररी सोच, never राम्रो सोच), so an adjective prev is
# a strong noun signal. This set deliberately EXCLUDES adverbial modifiers
# (राम्ररी, छिटो, राम्रोसँग ...) which license the imperative RETAIN
# (राम्ररी सोच, छिटो दौड). Native-audited; extend only after review.
ADJECTIVE_NOUN_PRE = {
    "राम्रो", "राम्रा", "राम्री", "नराम्रो",
    "लामो", "लामा", "छोटो", "ठूलो", "ठूला", "सानो", "साना",
    "नयाँ", "पुरानो", "पुराना", "गाह्रो", "सजिलो", "अग्लो", "होचो",
}

GENERIC_CLR_HIGH = "GENERIC_CLR_HIGH"
GENERIC_CLR_MEDIUM = "GENERIC_CLR_MEDIUM"
POSSIBLE_COLLISION = "POSSIBLE_COLLISION"
UNRESOLVED_COLLISION = "UNRESOLVED_COLLISION"
NOT_A_COLLISION = "NOT_A_COLLISION"

CATEGORIES = (GENERIC_CLR_HIGH, GENERIC_CLR_MEDIUM, POSSIBLE_COLLISION,
              UNRESOLVED_COLLISION, NOT_A_COLLISION)

_CTX_PUNCT = set("।,;.!?\"'()[]{}:/\u2013\u2014\u2018\u2019\u201c\u201d")


def _norm_ctx(tok):
    """Normalize a context token: strip punctuation (bare NFC surface)."""
    if tok is None:
        return None
    t = str(tok).strip()
    t = t.strip("".join(_CTX_PUNCT))
    return t or None


def classify_context(surface, prev=None, nxt=None):
    """Classify a bare surface in its real bigram context.

    Returns a dict:
      {"category", "retain", "branch", "note"}
    where `retain`/`branch` are meaningful ONLY when category is
    GENERIC_CLR_HIGH (the only category that may alter production
    output). Every other category preserves the ordinary U5 fallback.

    category values:
      GENERIC_CLR_HIGH    -> strong contextual evidence; may alter output
      GENERIC_CLR_MEDIUM  -> plausible but not decisive; logged only
      POSSIBLE_COLLISION  -> ambiguous; logged, never alters output
      UNRESOLVED_COLLISION-> contradictory strong evidence; fallback
      NOT_A_COLLISION     -> not a verified stem or not a bare surface
    """
    s = _norm_ctx(surface)
    p = _norm_ctx(prev)
    n = _norm_ctx(nxt)

    if s is None or s not in VERIFIED_VERB_STEMS:
        return {"category": NOT_A_COLLISION, "retain": None, "branch": None,
                "note": "surface is not a VERIFIED verb stem"}
    # Block 1: attached nominal morphology -> noun phrase, not an imperative.
    if any(s.endswith(x) for x in NOMINAL_SUFFIXES):
        return {"category": NOT_A_COLLISION, "retain": None, "branch": None,
                "note": "attached nominal morphology (noun phrase)"}
    # Block 2: copular/auxiliary next -> both readings strongly supported.
    if n in COPULA_WORDS:
        return {"category": UNRESOLVED_COLLISION, "retain": None,
                "branch": None,
                "note": "copula/auxiliary next: noun vs verb both plausible"}
    # Block 3 (native authority 2026-08-09): a bare VERIFIED stem IMMEDIATELY
    # followed by a FINITE VERB FORM is the object/subject NOUN (SOV: the
    # finite verb is clause-final, so the stem right before it cannot itself
    # be the verb). Applies to every verified stem with a noun reading, not a
    # per-word list: सुन किनिस् -> sun "bought gold", तर खायौं -> tar "ate the
    # cream", तर लागेन -> tar "no cream formed", तार ल्याइस् -> ta:r,
    # खेल भयो -> khel. This runs BEFORE the mid-register-pronoun and
    # sentence-final blocks so "तिमी सुन किनिस्" resolves सुन as the object
    # noun (sun), not the imperative (suna).
    #
    # HOMOGRAPH GUARD (owner report 2026-10-01). The premise above — "the stem
    # right before a finite verb cannot itself be the verb" — is sound ONLY for
    # a stem that HAS a noun reading. A verb-ONLY stem has no object-noun
    # reading, so the DELETE is unfounded; and for a NON-FINITE verb form in a
    # serial-verb construction it is positively WRONG: `रूप लिन पाएन` ("could
    # not take form") is लिन (infinitive of लिनु) + the finite पाएन, and Gold
    # fixes लिन = l i n a. This is the SAME class guard the V-O double rule
    # below already carries (`s in _NOUN_HOMOGRAPH_STEMS`, native authority
    # 2026-08-09); Block 3 was simply missing it. With the guard a verb-only
    # stem falls through and keeps its U5 liveness class, which is the single
    # authority for its final schwa (F-1: fix the WORD's class, not the site).
    # Measured footprint over the D:\Test corpus (11 firings): 10 are हो before
    # भने — phone-neutral, हो ends in the vowel ो so U5 = C6 either way — and 1
    # is दिन, a genuine homograph that still DELETEs. Only लिन and हेर (the two
    # verb-only stems whose U5 class is RETAIN) change phones.
    # See audit/capture_lin_fix_20261001.py.
    if n is not None and n in FINITE_VERB_FORMS \
            and s in _NOUN_HOMOGRAPH_STEMS:
        return {"category": GENERIC_CLR_HIGH, "retain": False, "branch": "C6",
                "note": "object/subject noun before a finite verb (SOV) -> DELETE"}
    # Genitive-prev (फुटबलको खेल, उसको सोच) -> noun head -> DELETE.
    if p is not None and any(p.endswith(x) for x in GENITIVE_POST):
        return {"category": GENERIC_CLR_HIGH, "retain": False, "branch": "C6",
                "note": "noun head after genitive postposition -> DELETE"}
    # Attributive adjective prev (लामो दौड, राम्रो सोच, राम्रो नाच, ठूलो
    # हार) -> noun head -> DELETE. Native review (2026-08-02, Part B):
    # adjective + bare stem is a NOUN phrase in Nepali ("good thought",
    # "long run"); the imperative reading is unnatural — "think well!" is
    # राम्ररी सोच, never राम्रो सोच. ADJECTIVE_NOUN_PRE deliberately excludes
    # adverbial modifiers (राम्ररी, छिटो, राम्रोसँग ...) which DO license the
    # imperative RETAIN (राम्ररी सोच, छिटो दौड).
    if p is not None and p in ADJECTIVE_NOUN_PRE:
        return {"category": GENERIC_CLR_HIGH, "retain": False, "branch": "C6",
                "note": "noun head after attributive adjective -> DELETE"}
    # Object-position guard (mixed-occurrence audit 2026-08-02, gated
    # 2026-08-09): a bare verified stem IMMEDIATELY followed by another
    # verified bare verb stem is the OBJECT NOUN of a V-O double construction
    # (खेल खेल = "play the game", दौड दौड = "run the race", नाच नाच = "dance a
    # dance"). The verb is sentence-final; the preceding homograph is the
    # object -> DELETE. IMPORTANT (native authority 2026-08-09): this applies
    # ONLY to genuine noun-verb homographs — a verb-ONLY stem (कुद, गर, बोल,
    # पढ, ...) has no noun reading, so "कुद कुद" (run run) is nonsense and is
    # NOT a V-O double. This runs BEFORE the mid-register-pronoun and
    # sentence-final blocks so "तिमी खेल खेल" resolves the FIRST खेल as the
    # object (DELETE) and the final one as the imperative (RETAIN).
    if n is not None and n in VERIFIED_VERB_STEMS \
            and s in _NOUN_HOMOGRAPH_STEMS:
        return {"category": GENERIC_CLR_HIGH, "retain": False, "branch": "C6",
                "note": "object noun before a bare verb stem (V-O double) -> DELETE"}
    # V-O double, sentence-final verb: a verified bare stem that directly
    # follows ANOTHER verified bare stem at sentence end is the imperative
    # verb of a V-O double (तिमी खेल खेल -> final खेल = khela "play!").
    # Native authority 2026-08-09.
    if n is None and p is not None and p in _NOUN_HOMOGRAPH_STEMS \
            and s in VERIFIED_VERB_STEMS:
        return {"category": GENERIC_CLR_HIGH, "retain": True,
                "branch": "C2-IMP",
                "note": "sentence-final verb of a V-O double -> RETAIN"}
    # Mid-register imperative pronoun + bare stem -> verb -> RETAIN.
    if p is not None and p in MID_IMPERATIVE_PRONOUNS:
        return {"category": GENERIC_CLR_HIGH, "retain": True,
                "branch": "C2-IMP",
                "note": "mid-register imperative (तिमी/तपाईं) -> RETAIN"}
    # Sentence-final command with a locative/object prev -> plausible bare
    # imperative (यहाँ बस -> basa, ढोका खोल -> khola, नदी तार -> ta:ra).
    # SCOPED (native authority 2026-08-09): ONLY a location word or a verified
    # object noun licenses the imperative reading. A generic content/name prev
    # (रामले सुन, राम खेल) is AMBIGUOUS — noun reading is the more-frequent
    # default, so we do NOT flip to verb on it. This implements the rule:
    # "verb only via clear verb context; else default to the noun."
    from . import clr as _CL
    # Adverbial modifiers (राम्ररी सोच "think well!", छिटो दौड "run fast!",
    # राम्रोसँग बोल) license the imperative: they are manner/direction
    # adverbs, NOT adjectives (राम्रो सोच = "good thought", noun head).
    _ADVERBIAL_MODIFIERS = {"राम्ररी", "छिटो", "राम्रोसँग", "बिस्तारै",
                            "राम्रासँग", "सुस्तरी", "ढिलो", "मिठोसँग",
                            "ठीकसँग", "ठीक", "सोझै", "सिधै", "साह्रै",
                            "धेरै", "अलिकति", "त्यसरी", "यसरी", "नरमरी", "पूरै", "भरिभराउ", "खुब", "निकै", "अलि", "कम", "बढी"}
    _imp_prev = (p in _CL._LOCATION_WORDS
                 or p in _CL._OPENABLE_OBJECTS
                 or p in _CL._FILLABLE_OBJECTS
                 or p in _CL._RUB_OBJECTS
                 or p in _CL._CROSS_OBJECTS
                 or p in _ADVERBIAL_MODIFIERS)
    if n is None and p is not None and p not in DEMONSTRATIVES and _imp_prev:
        return {"category": GENERIC_CLR_HIGH, "retain": True,
                "branch": "C2-IMP",
                "note": "sentence-final imperative after locative/object -> RETAIN"}
    # Fallback for ambiguous content-prev: preserve the U5 default (noun), so
    # the frequent noun reading wins when context is not decisive. EXCEPTION
    # (native authority 2026-08-09): for stems whose IMPERATIVE is the more
    # frequent usage (गर "do!", सोच "think!", नाप "measure!", दौड "run!",
    # तौल "weigh!", नाच "dance!", कुद "jump!"), a sentence-final bare stem is
    # the imperative -> RETAIN. This implements "default to the more frequent
    # reading" per stem, and (register principle 2026-08-09) the MIDDLE-POLITE
    # imperative is the default register when the addressee is not explicit
    # (त कुद -> kud intimate DELETE; तिमी कुद -> kuda middle RETAIN; only कुद
    # -> kuda middle-polite default). REGISTER GUARD: the intimate pronoun
    # त (तँ) is NOT mid-register — त गाडी रोक -> rok (delete), only
    # तिमी/तपाईं गाडी रोक -> roka (retain). Native authority 2026-08-09.
    _IMP_FREQ = {"गर", "सोच", "नाप", "तौल", "नाच", "दौड", "जित", "हार",
                 "खोज", "लुट", "ठग", "बोल", "पढ", "लिन", "रोक", "भेट",
                 "मिल", "राख", "कुद", "भन", "हेर"}
    _INTIMATE = {"त", "तँ", "ता", "तैले", "तँले", "ताले"}
    # Intimate 2sg pronoun + frequent-imperative stem -> intimate imperative
    # DELETE (तँ भन = bhan, तँ हेर = her). Explicit so stems whose bare
    # default is RETAIN (भन/हेर, from verified Gold) still close under the
    # intimate pronoun. Native authority 2026-08-10 (general register rule).
    if n is None and p is not None and p in _INTIMATE \
            and s in _IMP_FREQ:
        return {"category": GENERIC_CLR_HIGH, "retain": False,
                "branch": "C2-IMP",
                "note": "intimate 2sg pronoun (तँ/त) + frequent-imperative stem -> intimate imperative DELETE"}
    if n is None and p not in DEMONSTRATIVES \
            and s in _IMP_FREQ and p not in _INTIMATE:
        return {"category": GENERIC_CLR_HIGH, "retain": True,
                "branch": "C2-IMP",
                "note": "sentence-final / bare imperative (imperative-frequent stem, middle-polite default) -> RETAIN"}
    if n is None and p is not None and p not in DEMONSTRATIVES:
        return {"category": POSSIBLE_COLLISION, "retain": None, "branch": None,
                "note": "ambiguous content-prev; preserve noun default"}
    # Isolated, demonstrative-prev, or weak context -> ambiguous.
    return {"category": POSSIBLE_COLLISION, "retain": None, "branch": None,
            "note": "weak/ambiguous context; preserve default"}
