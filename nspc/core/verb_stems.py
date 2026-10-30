# -*- coding: utf-8 -*-
"""
nspc/core/verb_stems.py
=====================================================================
Authoritative general inventory of VERIFIED Nepali verb stems — the ONE
source of truth for the question "is this bare root a genuine, attested
Nepali verb stem?". The generic CLR context classifier, the R8 bigram
rules, and any morphological rule consult this resource instead of
inventing evidence.

Workflow §9 separation (general attestation vs. specialized morphology):
  * VERIFIED_VERB_STEMS  (here)          = GENERAL verb attestation. A
    root belongs here because the verb itself is native Nepali
    (नाच्नु, जित्नु, खेल्नु, ...). Its ...इन/...उन negative form need NOT
    be natural; general attestation is orthogonal to negative form.
  * normalize._VERB_NEG_STEMS            = SPECIALIZED negative-form
    allowlist. A root is added THERE only when its ...इन/...उन negative
    form is itself natively verified. It is NEVER populated merely to
    make a context rule (generic CLR) recognize a root.

Thus the 10 second-expansion noun-verb homographs (नाच/जित/हार/सोच/खोज/
दौड/नाप/तौल/लुट/ठग) belong here (verified verbs) but NOT in
normalize._VERB_NEG_STEMS (their नाचिन/जितिन/हारिन negative forms are
not standard Nepali; the standard negative-past is the matra-े+न form
नाचेन/जितेन/हारेन, already productive). The shared Hindi-Nepali
homographs (बन/सुत/चल/मार/काट/बात/जल/रंग) are likewise verb-eligible
here but get NO noun templates (their noun readings are Hindi —
§11 NON_TARGET_NOUN_READING).
"""
from . import normalize as _nz

# PROVENANCE: drawn from already-verified engine resources (no new
# evidence invented):
#   * rules._HETERO_VERB_STEMS  — native-audited R8 bigram trio.
#   * normalize._VERB_NEG_STEMS — every entry there is a verified verb
#     stem; its GENERAL attestation lives here, while the resource
#     itself stays specialized to the native negative-form rule.
#   * the 10 native noun-verb homograph second-expansion stems.
VERIFIED_VERB_STEMS = {
    # R8 heteronym trio (rules._HETERO_VERB_STEMS, audit 2026-08-01).
    "खेल", "मान", "दिन",
    # Native stems whose ...इन/...उन negative is natively verified
    # (normalize._VERB_NEG_STEMS — general attestation mirrors it).
    "हो", "पा", "खा", "गर", "जा", "आउ", "बुझ", "थाह", "राख", "तोक",
    "मिल", "भेट", "पाउ", "लेख", "बोल", "सुन", "हेर", "बस", "बसाइ",
    "चल", "चलाइ", "ल्याउ", "छा", "छर", "देख", "देखाउ", "भर्न", "रोक",
    "बन", "बनाउ", "उठ", "थिच", "भन", "छोड", "सुत", "रम", "चिन", "मेट",
    # Native Nepali noun-verb homographs, 2nd expansion (नाच्नु, जित्नु,
    # हार्नु, सोच्नु, खोज्नु, दौड्नु, नाप्नु, तौल्नु, लुट्नु, ठग्नु).
    "नाच", "जित", "हार", "सोच", "खोज", "दौड", "नाप", "तौल", "लुट", "ठग",
    # तर is a genuine native verb stem (तर्नु = to cross) added 2026-08-09 so
    # the universal "stem + finite verb -> noun" rule can resolve the
    # noun/cream reading (दुधमा तर लागेन -> tar) against the conjunction
    # 'but' default (tara). The cream-noun DELETE and conjunction RETAIN are
    # both handled by the R8 तर rule; being a VERIFIED stem only lets the
    # generic classifier probe it.
    "तर",
    # कुद (कुद्नु = to jump/run) added 2026-08-09 (native authority): the
    # register-imperative rule must treat bare कुद as the middle-polite
    # imperative कुदा (RETAIN), त कुद as the intimate कुद (DELETE), and
    # तिमी कुद as कुदा (RETAIN). कुद is verb-ONLY (no noun reading), so
    # unlike खेल/सुन it never forms a V-O double ("कुद कुद" = "run run" is
    # nonsense, not "play the game").
    "कुद",
    # लिन (लिनु = to take) and पढ (पढ्नु = to read/study) are frequent native
    # verbs, added 2026-08-10 (native authority / corpus-attested: लिन, लिनु,
    # पढ, पढने, पढाउ). Registering them here lets the GENERAL register-
    # imperative CLR rule cover तँ लिन = lin / तिमी लिन = lina and
    # तँ पढ = paDh / तिमी पढ = paDha instead of per-word patches.
    "लिन", "पढ",
    # पर्ख (पर्खनु = to wait) and हिँड (हिँडनु = to walk) are core native
    # verbs (native authority; the engine's own R7.6 epenthesis guard and
    # the (1b-verb) conjunct-final rule already cite पर्खनु/पर्खने/पर्खेर in
    # their docstrings). Registering them lets the C2 -एर/-ेर converb guard
    # retain the final /a/ (पर्खेर -> parkhera, हिँडेर -> kidhera) and the
    # (1b-verb) rule close the र् coda before -नु/-ने (पर्खने -> parkhne).
    "पर्ख", "हिँड",
    # NOTE (2026-09-11): -एर/-ेर converb stems (ओढ, झर, बढ, रह, सक, घट, खस्क,
    # खुल, खर्च, पार, सुँघ, ओर्ल, काट, ...) are NOT registered here. This set
    # feeds rules._VERB_STEM_HOMOGRAPHS, whose "noun-marking suffix closes the
    # host" rule would wrongly close genuine noun+suffix forms (खर्चका =
    # kharchaka, gold RETAIN). The participle C2 guard consults the dedicated
    # _PARTICIPLE_CONVERB_STEMS set in u5_reference.py instead.
}


def _enforce_superset():
    """Invariant (§9): the specialized negative allowlist must never
    outgrow general attestation. Adding a root to _VERB_NEG_STEMS without
    also registering it here is the exact lexicon-creep the workflow
    forbids, so it is caught at import time."""
    missing = set(_nz._VERB_NEG_STEMS) - VERIFIED_VERB_STEMS
    if missing:
        raise AssertionError(
            "VERIFIED_VERB_STEMS missing native stems from "
            "_VERB_NEG_STEMS: %r (add them to verb_stems.py, not to "
            "_VERB_NEG_STEMS alone)" % sorted(missing))


_enforce_superset()
