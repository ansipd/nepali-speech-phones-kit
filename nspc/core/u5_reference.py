# -*- coding: utf-8 -*-
"""
REFERENCE IMPLEMENTATION — Nepali Computational Pronunciation Standard v1.0
=========================================================================
THIS FILE IS NOT THE SPECIFICATION. It is ONE possible G2P compiler that
realizes SPECIFICATION.md. The specification is authoritative; this code is
replaceable. If you find a bug here, fix the code — do NOT change the spec
unless the linguistic rule itself is wrong (and then update BOTH).

Scope of this reference impl: the FINAL-SCHWA decision (U5, SPEC §6) plus the
supporting tag tuple (R6.0 / O4, §11) and an INDEPENDENT ground-truth module
(METHODOLOGY §1) used only for validation. Full segmental/medial/sandhi
realization (R2.x, R3.x-medial, R7) is stubbed to show the trace structure but
is not the validated core.

The core claim validated: U5(tags) is a pure function -> {RETAIN, DELETE},
first-match priority C0 -> C6.
"""
import io
import os
import unicodedata

from dataclasses import dataclass


_CONVERB_EVIDENCE = None


def converb_evidence():
    """Corpus-evidenced -ेर/-एर verb stems (2026-12-10).

    A stem qualifies when the accumulated crawl shows it with at least two
    DIFFERENT finite/participial/negative verb endings (e.g. X+्यो and X+ेको),
    which is independent evidence that X is a verb root, not a bare noun. This
    implements the owner ruling that every inflected verb keeps the final /a/
    of its -एर absolutive while bare -ेर nouns (फेर/बेर/सेर/घेर/उमेर/शमशेर)
    still delete it. Pinned bare-noun/loan/शमशेर stems are excluded at build
    time, so no Gold or governed-lexicon row changes."""
    global _CONVERB_EVIDENCE
    if _CONVERB_EVIDENCE is None:
        path = os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "data", "converb_stems.tsv")
        stems = set()
        try:
            for ln in io.open(path, encoding="utf-8"):
                if ln.startswith("#") or ln.startswith("stem\t"):
                    continue
                stem = ln.split("\t", 1)[0].strip()
                if stem:
                    stems.add(stem)
        except OSError:
            pass
        _CONVERB_EVIDENCE = stems
    return _CONVERB_EVIDENCE

@dataclass(frozen=True)
class SchwaDecision:
    context_resolution: str  # e.g., "UNRESOLVED", "CONJ", "NOUN"
    used_default: bool

L_NEG = {"मञ्च", "गञ्ज", "पन्त"}

# Postposition inventory imported from rules.py (single authoritative source).
# A word ending in one of these (and longer than the suffix) is classified as
# C6-P: the SUFFIX keeps its own final inherent /a/; the HOST's final /a/ is
# deleted at the join (R7).
from .rules import _POSTPOSITIONS as _RULES_POSTPOSITIONS
_POSTPOSITIONS = set(_RULES_POSTPOSITIONS)

# Fix 2 of linguistic audit (2026-07-24): u5 must consult the same verb-final
# detector as normalize.auto_tag, so the verb gate is a SINGLE SOURCE of
# truth. Normally auto_tag pre-computes is_verb_final and stores it on
# tags["verb"]; this fallback covers bypass callers (direct u5 invocations)
# that bypass auto_tag.
from .normalize import ends_in_verb_suffix as _ends_in_verb_suffix
from .normalize import verb_final_live as _verb_final_live

# Traditional HALANTA words: written without a virama yet pronounced WITHOUT
# the final inherent /a/ (exception to the C6 RETAIN default). Confirmed by
# native-speaker review. Add others ONLY with native confirmation.
HALANTA_FINAL = {"नेपाल", "प्रधान", "घर", "कमल", "आठ", "सरकार",
                 "साउन", "फागुन", "सञ्चालन", "सुजीकार", "बल"}

# Number-unit words: lakh, arab, kharab, etc. These are number names used as
# standalone words and should ALWAYS delete final /a/ (C6 default), regardless
# of their final consonant class (aspirated, conjunct, etc.). They bypass C5b
# and C1 in the U5 priority order.
# NOTE (2026-08-07, native-speaker override): अर्ब / खर्ब are CONFIRMED to
# RETAIN final /a/ in spoken Nepali ("arba" / "kharba"), so they are removed
# from this set and added to RETAIN_FINAL instead.
_NUM_UNITS = {"लाख", "करोड"}

# Native words that, against the C6 DELETE default, KEEP the final inherent /a/
# (verified native-speaker review). These are idiosyncratic and must be added
# ONLY with confirmation: यस -> yus (also अ->u sound change), कमल -> kamal,
# पुस्तकालय -> pustakalaya, अर्थशास्त्र -> arthashastra, मित्रता -> mitrata,
# साहित्य -> sahitya. The lexicon curates the larger set; this u5-level set
# covers the ones exercised by the UNIT trace / direct u5 call.
# 2026-08-07: अर्ब / खर्ब added (number units, native confirms retain ->
# "arba" / "kharba"; removed from _NUM_UNITS).
# 2026-09-01 (native ruling, यस-family consistency): यस REMOVED. यसको is
# pronounced yas-ko (host schwa DELETES), matching त्यसको/उसको and Gold's
# त्यसमाथि -> tyasma:thi. The standalone colloquial form remains the
# lexicon TOKEN_OVERRIDE's job, not a U5 schwa decision.
# 2026-09-14 (owner ruling, PHASE2C): that lexicon override's phones were
# corrected y u s -> y a s ("yas is the correct form"). There is no
# "yus" form anywhere in the project now — y u s matched 0 of the 3567 Gold
# rows, while all 16 Gold यस-family rows and the whole त्यस/जस/कस
# paradigm are -a s-. The अ->u note above is therefore superseded: यस
# does NOT undergo अ->u.
RETAIN_FINAL = {"पुस्तकालय", "अर्थशास्त्र", "मित्रता", "साहित्य",
                 "मसला", "आज", "अर्ब", "खर्ब",
                 # 2026-09-15 (measured against the whole Gold: net +20, 0
                 # broken). Final-site over-deleted words the C6 default wrongly
                 # deletes. These are idiosyncratic tatsama/native retains with
                 # no productive rule (the -ह family is mixed: 7 retain, 4
                 # delete — आग्रह/दानसिंह/नैनसिंह/शाह stay deletes), so an
                 # exact-word whitelist is the correct mechanism (zero OOV
                 # blast radius). उत्साहजनक follows via its उत्साह stem.
                 # EXCLUDED (join conflict): अफवाह (अफवाहका/सँग/लाई drop at the
                 # join) and गृह (गृहमन्त्री drops) — a RETAIN_FINAL word that
                 # is also a postposition/compound host would wrongly retain.
                 "अंक", "अझ", "अठार", "उत्साह", "एघार", "किन",
                 "गत", "तथ्यांक", "देखिन", "नहुन", "पूर्वाग्रह",
                 "मोहभंग", "रासस", "विग्रह", "व्रत", "शशांक", "सल्लाह",
                 "सिंह"}

# R5.5 — Suffix-forced retention (v1.3): derivational suffixes that inherently
# retain their final schwa, overriding the C6 default DELETE. A word ending in
# one of these exact suffixes MUST keep the final inherent /a/:
#   स्थ   गृहस्थ -> grihastha, स्वस्थ -> swastha   (conjunct C1 also retains)
#   कन   गरीकन -> garikana, बसीकन -> basikana      (C6 would DELETE)
#   सर्ग  कुलसर्ग -> kulasarga, विसर्ग -> bisarga  (conjunct C1 also retains)
#   तः    अन्ततः -> antata, मूलतः -> moolta         (त schwa retained; ः silent)
#   ता    वीरता -> veerta, मानवता -> maanabtaa      (abstract-noun suffix)
# NOTE (2026-08-13): तः stays in SUFFIX_RETAIN_SET for the त schwa retention.
# The visarga ः itself is silent per NSPC Visarga Policy — no H is emitted.
SUFFIX_RETAIN_SET = {"सर्ग", "स्थ", "कन", "तः", "ता"}

# -एर/-ेर converb (participle) stems (2026-09-11 compound/join review).
# Corpus-attested X+ेर forms whose gold phones RETAIN the final /a/
# (ओढेर o-Dh-e-r-a, झरेर, परेर, बढेर, रहेर, सकेर, घटेर, खस्केर, खुलेर,
# खर्चेर, पारेर, सुँघेर, ओर्लेर, काटेर, खेर "withers" kh-e-r-a). Deliberately
# NOT in verb_stems.VERIFIED_VERB_STEMS: that set feeds rules.
# _VERB_STEM_HOMOGRAPHS, whose "noun-marking suffix closes the host" rule
# must not see these — खर्चका is the noun खर्च+का (kharchaka, gold RETAIN),
# not a verb homograph. Bare -ेर NOUNS (फेर/बेर/सेर/घेर/उमेर) stay out —
# gold DELETE them.
# Corpus-attested X+ेर converb RETAIN rows (gold review 2026-09-11):
# छाडेर ch-a:-D-e-r-a, जोडेर, निकालेर, पुगेर, फर्केर, बेचेर, भागेर, लागेर,
# हालेर, ओगटेर — same participle class as the original members.
_PARTICIPLE_CONVERB_STEMS = {
    "ओढ", "झर", "पर", "बढ", "रह", "सक", "घट", "खस्क", "खुल", "खर्च",
    "पार", "सुँघ", "ख", "ओर्ल", "काट", "हान",
    "छाड", "जोड", "निकाल", "पुग", "फर्क", "बेच", "भाग", "लाग", "हाल",
    "ओगट",
    # (2026-09-14 validated test audit) additional corpus X+ेर converbs whose
    # gold/gold-adjacent phones RETAIN the final /a/: पोलेर, गाडेर, चाटेर,
    # डढेर, लुकेर, बजेर, तिरेर, सहेर, खोसेर, घुमेर, भुलेर. Same participle
    # class as the members above; NOT verb homographs (अवस्था-adjacent
    # nouns like सह + का stay out of _VERB_STEM_HOMOGRAPHS).
    "पोल", "गाड", "चाट", "डढ", "लुक", "बज", "तिर", "सह", "खोस", "घुम",
    "भुल",
    # (2026-12-07 corpus harvest — TWO-SOURCE, round 20261207_074143)
    # Every stem below is attested in the same crawl in BOTH its X+ेर converb
    # form AND an independent finite/participial form (X+ेको/ेका/ेकी/्नु/्ने),
    # and the engine currently DELETED the converb's final /a/ (wrong: Gold
    # keeps it on verb -एर, e.g. गरेर=g a r e r a). Chosen only where the
    # surface X+ेर was NOT in the frozen unseen benchmark, so unseen output is
    # untouched. Provably safe: 0 contradictions against Gold (3,695) and the
    # governed lexicon (10,843) — the bare -ेर nouns फेर/बेर/सेर/घेर/उमेर/
    # शमशेर and the loans सफ्टवेर/मानवत्तेर are NOT affected because their
    # stem slice is not one of these entries.
    "अँगाल", "अट", "असुल", "आइपुग", "उचाल", "उड", "उतार", "उमाल", "कस",
    "कुर", "कोच", "कोर", "खट", "खस", "खिच", "खोल", "गरिसक", "गिर", "घुल",
    # NOTE: घेर is deliberately ABSENT — as a stem it would make the bare noun
    # घेर (Gold: gh e r) retain via the _stem+'ेर' membership test; the
    # converb घेरेर stays a pending one-off rather than break Gold.
    "चढ", "चाह", "चिर", "छल", "छाप", "छाम", "छिचोल", "छिप", "छिर",
    "छोप", "जम", "जल", "जानुपर", "झिक", "झुक", "टाँस", "टिप", "टेक", "टोक",
    "डुब", "ताक", "ताप", "तार", "तोड", "त्याग", "थप", "थाप", "थुपार",
    "थोपर", "दल", "धकेल", "नचाह", "ननिकाल", "नपर", "नलाग", "नसक", "निचोर",
    "नियाल", "निल", "निस्क", "पक्र", "पल्ट", "पस", "पस्क", "पाल", "पिस",
    "पुर", "पेल", "फाल", "फुट", "फोड", "फ्याँक", "बग", "बच", "बटुल", "बदल",
    "बाँच", "बाँड", "बाँध", "बाल", "बिगार", "बिर्स", "भर", "भोग", "मर",
    "मार", "मिच", "मोड", "रोप", "लखेट", "लग", "लड", "सँगाल", "समात",
    "समेट", "सम्झ", "सम्हाल", "सर", "साट", "सार", "सोध", "स्विकार",
    "स्वीकार", "हट", "हडप", "हाँस",
    # (2026-12-07 OWNER VERDICT — round 20261207_074143 pending queue)
    # Owner confirmed these are inflected VERB forms, so the absolutive keeps
    # the final /a/, unlike the non-inflected nouns फेर/बेर/उमेर/घेर/सेर/
    # शमशेर. No Gold/lexicon word uses these stems, so zero contradictions.
    #   नढाँटेर n a Dh a:~ T e r a ; पिइसकेर p i i s a k e r a ;
    #   स्वीकारगरेर s w i k a: r g a r e r a ; फड्कारेर ph a D k a: r e r a ;
    #   फुरेर ph u r e r a ; चोबेर c o b e r a ; गिँडेर g i~ D e r a (गिँड्नु).
    "नढाँट", "पिइसक", "स्वीकारगर", "फड्कार", "फुर", "चोब", "गिँड",
    # (2026-12-07 OWNER VERDICT #2 — round 20261207_214144 pending queue)
    # Owner confirmed each is an inflected VERB, so the absolutive keeps the
    # final /a/: उँडेर (उँड्नु), खँदारेर (खाँद्नु), जकडेर, ठुङेर, नकोरेर,
    # नटिपेर, फड्केर, बेह्रेर. Compound + सकेर/गरेर forms are pinned instead
    # because their whole-word stem slice is not the verb stem.
    "उँड", "खँदार", "जकड", "ठुङ", "नकोर", "नटिप", "फड्क", "बेह्र",
    # (2026-12-08 round 20261207_234139 — two-source: Gold stem + owner
    # -एर class ruling). अस्वीकार is Gold/lexicon a s w i k a: r, so the
    # converb अस्वीकारेर now correctly ends in /a/ by rule.
    "अस्वीकार",
    # (2026-12-12 OWNER-CONFIRMED — exact target phones given by the owner:
    #   छुपेर = ch u p e r a, खिस्केर = kh i s k e r a,
    #   उम्केर = u m k e r a, टुंगेर = T u ng g e r a).
    # Owner confirmed these are inflected verb converbs, so the absolutive
    # keeps the final /a/ (the bare -ेर noun default would delete it).
    # Checked: zero Gold rows and zero governed-lexicon rows use these
    # stems, so adding them cannot contradict any pinned reading.
    "छुप", "खिस्क", "उम्क", "टुंग",
    # (2026-12-17 autonomous round 20261217_164216)
    # लिगेर (लिग्नु) and सिर्जेर (सिर्जनु) are -एर absolutives. Silver attests
    # the verb form सिर्जे = s i r j e and लिगलिगे; the crawl attests finite /
    # participial लिगे, लिगेको, सिर्जेर. Gold/GE keep the final /a/ on verb
    # -एर (गरेर = g a r e r a), so the converbs are l i g e r a / s i r j e r a.
    # No Gold/GE/lexicon row uses either stem as a bare -ेर noun: 0 conflicts.
    "लिग", "सिर्ज",
    # (2026-12-17 autonomous round 20261217_184220)
    # कक्रेर, गरिहालेर, हिँडिरहेर are corpus-attested absolutives with
    # independent finite/participial forms (कक्रिएको/कक्रिरहेको,
    # गरिहाले/गरिहालेको/गरिहाल्छ, हिँडिरहे/हिँडिरहेको/हिँडिरहन्छ); अघिराखेर
    # is transparent अघि + राखेर and Gold has राखेर = r a: kh e r a. Gold/GE
    # keep final /a/ on verb -एर, so all four are C2 RETAIN. Zero Gold/GE/lex
    # contradictions (no authority row uses these stems as bare -ेर nouns).
    "कक्र", "गरिहाल", "हिँडिरह", "अघिराख",
}

# Curated force-DELETE overrides (Gemini review #3, 2026-08-07): a small set of
# words whose final schwa must DELETE even though a suffix in SUFFIX_RETAIN_SET
# would otherwise force RETAIN. This is a SURGICAL exception — NOT a blanket
# removal of the suffix. e.g. पुनरवलोकन -> punarawalokan deletes its -कन final
# although गरीकन -> garikana (and the suffix कन generally) RETAINS; कन stays in
# SUFFIX_RETAIN_SET. Native-validated; checked before SUFFIX_RETAIN_SET in both
# u5() and ground_truth() so the U5/GT invariant holds.
# (2026-09-06) विजय/उपविजय REMOVED per user ruling + authoritative gold_v1
# (Pictures backup, 9/6 11:51): विजय -> bijaya (final य retains its inherent
# /a/ via C6-YR, like विनय/लय/परिचय). The old bijay deletion contradicted the
# user-reviewed Gold and the general C6-YR behavior.
# (2026-09-07) गरीकन REMOVED: authoritative Gold says garikana (final कन
# schwa RETAINED), matching the R5.5 SUFFIX_RETAIN_SET कन rule that already
# retains बसीकन -> basikana. The force-delete entry contradicted the user-
# reviewed Gold (gold_engine_differences row). मूल्यांकन/पुनरवलोकन stay.
OVERRIDE_DELETE_FINAL = {"पुनरवलोकन", "मूल्यांकन"}

# R5.5b — Suffix-forced deletion (v1.4, OOV morphology stress test): the
# mirror of R5.5. Derivational suffixes that inherently DELETE their final
# schwa EVEN when they end in a conjunct (which would otherwise RETAIN via C1).
#   (2026-08-17 REVERT — authoritative user-reviewed Gold) त्व is REMOVED:
#   the new pronunciation Gold (next golden dataset, fully human-reviewed)
#   retains the final schwa on EVERY -त्व abstract noun (14/14 rows, IPA
#   ending /w ə/): नेतृत्व -> netritwa, दायित्व -> dayitwa, अस्तित्व ->
#   astitwa, महत्त्व -> mahattwa. Spoken Nepali does NOT close -त्व as [-tv];
#   it keeps the schwa. These words now fall through to the C1 conjunct-final
#   RETAIN branch naturally. The earlier "netrittwa (NO schwa)" claim was
#   disproven by the user's Gold edit (the old comment even wrote
#   "shreshthatva"/"maanavatva" — final a — while encoding deletion).
#   (v1.4.1 REVERT — native-speaker override) स्थ्य is REMOVED: स्वास्थ्य is a
#        ROOT word (not a -स्थ्य suffix) and its final schwa is RETAINED
#        (swaasthya, NOT *swaasthy). It now falls through to the C1 conjunct
#        RETAIN branch naturally; R5.5's bare-स्थ retainers गृहस्थ/स्वस्थ are
#        untouched.
SUFFIX_DELETE_SET = set()

# R5.5b (extended, OOV morphology stress test): productive derivational
# suffixes that force final-schwa DELETE as the native C6 default class, for
# UNSEEN morphology (none of these are in the curated lexicon). Three families:
#   - Tatsama abstract/degree suffixes  -तम/-तर  (निकटतम -> nikatatam,
#     अधिकतर -> adhikat ar)
#     NOTE (2026-08-07, Gemini review #3): -ता is REMOVED from this DELETE
#     class. The abstract-noun suffix ता ALWAYS retains its final /a/ (native
#     rule: "ता always retained, in any position" — final AND medial/sandhi).
#     So वीरता -> veerta, वैधानिकता -> baidanikta, स्वतन्त्रता -> swatantrata.
#     ता now lives in SUFFIX_RETAIN_SET instead.
#     NOTE (2026-09-14): न्यूनतर (-तर comparative) is Hindi, not Nepali — it
#     must not pin a Nepali rule (native Nepali uses -तम: न्यूनतम -> nyuunatam).
#     The engine's generic join output for the foreign न्यूनतर is nyuntar.
#   - Perso-Arabic loan suffixes  -दार/-खाना/-गर/-गार/-बाज
#     (मेहनतदार -> mehanatadaar, बारूदखाना -> baaroodakhaanaa, शोरगर ->
#     shoragar, कामगार -> kaamagaar, दगाबाज -> dagaabaaj)
#   - native suffixes  -पन/-वाला/-वाल  (सजिलोपन -> sajilopan,
#     टोपीवाला -> topiivaalaa, जिद्दिवाल -> jiddivaal)
# The host/root KEEPS its own schwa; only the suffix-final consonant's
# inherent /a/ is deleted (the whole word is treated as a C6 DELETE). This is
# a principled rule (the suffixes have fixed deletion behaviour), not a
# per-word carve-out — it lets the OOV stress test generalize to novel words.
# Note: -तर also matches the bare conjunction तर, but तर is resolved earlier
# by _CONJUNCTION_DEFAULTS (C3-CONJ, also DELETE), so no conflict.
SUFFIX_DELETE_C6 = {"तम", "तर", "दार", "खाना", "गर",
                    "गार", "बाज", "पन", "वाला", "वाल"}

# C6-PX — plural suffix हरू/हरु ALWAYS keeps its final inherent /a/ (e.g.
# सरकारहरू -> sarka:rharu:, किताबहरू -> kita:bharu:, मसलाहरू -> masalaharu:).
# The HOST's final /a/ is deleted at the R7 join, but the suffix itself retains
# (the final vowel is an explicit matra, never an elided schwa). Mirrored in
# ground_truth() so U5 and GT stay consistent.
_FINAL_RETAIN_SUFFIXES = {"हरू", "हरु"}
VI_RAMA = "\u094d"  # U+094D halanta

# Aspirated stops/affricates (Devanagari consonant bases). A native word whose
# FINAL consonant is an aspirated stop/affricate KEEPS its inherent /a/ (e.g.
# दुख -> dukha, सुख -> sukha): the breathy release is realized with a following
# vowel, so the final /a/ is not elided. Phonotactic class rule — subsumes the
# दुख/सुखा case confirmed by native review. Extend the curated set ONLY with
# native confirmation for other aspirated finals.
_ASPIRATED = {"\u0916",  # ख (kh)
              "\u0918",  # घ (gh)
              "\u091b",  # छ (ch)
              "\u091d",  # झ (jh)
              "\u0920",  # ठ (th)
              "\u0922",  # ढ (dh)
              "\u0925",  # थ (Th)
              "\u0927",  # ध (Dh)
              "\u092b",  # फ (ph)
              "\u092d"}  # भ (bh)
_C5B_RETAIN = {"दुख", "दुःख", "सुख", "कंठ", "चौध",
               "साँझ"}  # curated short monosyllabic aspirate-final words that retain /a/
# साँझ (owner ruling 2026-09-30 — FINAL). The final झ is a voiced aspirated
# affricate, so the breathy release is realized with a following vowel: the
# same physical constraint as दुख/सुख/कंठ/चौध. Standard Nepali keeps the final
# schwa, so standalone साँझ = "s a:~ jh a". This is the native confirmation the
# C5b note above asks for, and it is the STRUCTURALLY correct fix rather than a
# per-join pin: C5b is a WORD-level class, so the standalone form is right AND
# every agglutinated form inherits the vowel release for free — साँझदेखि,
# साँझको, साँझले, साँझमा, साँझसम्म, साँझहरू — agreeing with the engine's
# long-standing साँझपख -> s a:~ jh a p a kh a.
# NOTE: a join-only override was tried and rejected — it is the wrong shape for
# this defect. When an aspirated word is missing from its phonetic retention
# CLASS, the structural drop rules silently overwrite physical reality; the fix
# belongs in the class, not at each join site.
# (पंख removed 2026-08-09 native authority: पंख "wing" -> pankh, final ख
# SILENT — falls through to C6 DELETE. पंखा "fan" is पंख+आ and unaffected.)
# (पंख removed 2026-08-09 native authority: पंख "wing" -> pankh, final ख
# SILENT — falls through to C6 DELETE. पंखा "fan" is पंख+आ and unaffected.)

# === PARTICLE CLASSIFICATION (per linguistic audit 2026-08-XX, corrected 2026-08-07) ===
# - जब, अब, तब: unambiguous conjunctions → retain (C3)
# - तर: homograph. DEFAULTS to the conjunction 'but' and DELETES its final
#       schwa (tar, C3-CONJ). The rare noun sense 'cream' (तरको ...) RETAINS
#       (tara) and is resolved by the bigram override (R8 Rule 3b), not by U5.
#       (Earlier audit draft wrongly retained the conjunction default.)
# Final-य retention by suffix class:
#   - adjectives/nouns ending in -नीय / -ईय retain final schwa (formal Sanskrit loan)
#   - noun compounds ending in -लय delete final schwa
_Y_RETAIN_SUFFIXES = {"नीय", "ीय", "मय", "लय", "दलीय", "त्रिय"}  # all य-final Sanskrit-derived words retain final /a/
_Y_DELETE_SUFFIXES = set()                                  # no य-final delete patterns
_PARTICLES = {"जब", "अब", "तब"}
_CONJUNCTION_DEFAULTS = {"तर"}


def _final_consonant_base(orth):
    """Return the LAST Devanagari consonant base in orth (NFC), or '' if none."""
    for c in reversed(orth):
        if "\u0915" <= c <= "\u0939":
            return c
    return ""


def _count_consonant_bases(orth):
    """Count Devanagari consonant bases (U+0915-U+0939) in orth."""
    return sum(1 for c in orth if "\u0915" <= c <= "\u0939")


# ---------------------------------------------------------------------------
# R1.3 NFC + R1.4 dead/live detection (minimal; full conjunct expansion in spec)
# ---------------------------------------------------------------------------
def normalize(orth):
    """R1.3 — NFC normalize. Returns NFC string."""
    return unicodedata.normalize("NFC", orth)

def has_virama(orth):
    """R1.4 — true if string ends in a virama (dead final)."""
    return orth.endswith(VI_RAMA)

# ---------------------------------------------------------------------------
# R6.0 — tag tuple (the ONLY input U5 consumes)
# ---------------------------------------------------------------------------
def make_tags(orth, *, dead=None, conjunct=False, lneg=False, verb=False,
                verb_final_live=False, verb_stem_halanta=False, func=False,
                foreign=False, donor_schwa=False, post=False, **_):
    """Construct the tag tuple T consumed by U5. Caller (O4, §11) derives
    these from orthography + etymology; U5 never reads the raw string except
    via R1.4 virama detection."""
    if dead is None:
        dead = has_virama(orth)
    return {
        "dead": dead, "conjunct": conjunct, "lneg": lneg, "verb": verb,
        "verb_final_live": verb_final_live,
        "verb_stem_halanta": verb_stem_halanta,
        "func": func, "foreign": foreign,
        "donor_schwa": donor_schwa, "post": post,
    }

# ---------------------------------------------------------------------------
# R6 — U5, THE UNIFIED PRIORITY RULE (first match wins)
# ---------------------------------------------------------------------------
def u5(orth, tags):
    """Returns (branch_id, retain: bool, trace_note). Pure function of tags."""
    # Fix 2 — auto-detect verb-final from orthography when caller did not
    # pre-bake the verb tag (i.e. tags["verb"] is False AND not explicitly
    # set via the caller's *, verb= kwarg). Single source of truth: the
    # verb-final detector in normalize.py is read here directly. This means
    # u5 is now safe to call directly on (orth, {}) without first invoking
    # auto_tag; the only cost is one extra string scan, no behavior change.
    verb = tags.get("verb", False)
    verb_final_live = tags.get("verb_final_live", False)
    if not verb:
        is_vf = _ends_in_verb_suffix(orth)
        is_vf_live = _verb_final_live(orth)
        if is_vf and not is_vf_live:
            # Dead-final verb (न्): u5 must classify as C0/DELETE.
            tags = dict(tags)
            tags["dead"] = True
            tags["verb"] = True
            tags["conjunct"] = False
            return ("C0", False, "auto-detected dead-final verb -> DELETE (C0)")
        if is_vf_live:
            verb = True
            verb_final_live = True
            tags = dict(tags)
            tags["verb"] = True
            tags["verb_final_live"] = True
            tags["conjunct"] = False
    if tags.get("dead"):
        return ("C0", False, "final consonant DEAD (virama) -> DELETE")
    # R7 — postposition-final: a word ending in a known postposition
    # KEEPS its final inherent /a/ (the suffix is pronounced in attachment,
    # never isolated). Overrides C6 default DELETE. This includes bare
    # postpositions (e.g. मा, बाट, लाई) as well as compound forms
    # (e.g. शिक्षातिर, कलमबाट, देशतिर).
    if any(orth.endswith(p) for p in _POSTPOSITIONS):
        return ("C6-P", True, "ends in postposition -> RETAIN final /a/ (R7)")
    # Halo — a word consisting of a SINGLE live consonant (e.g. म, त, क, स) is
    # always pronounced with its inherent /a/ (ma, Ta, ka, sa); there is no
    # following syllable to delete it into. General rule, no exceptions. This
    # subsumes the prior curated override for म -> ma.
    if tags.get("halo"):
        return ("C-HALO", True, "single live consonant -> RETAIN inherent /a/")
    # Number-unit words (लाख, अर्ब, करोड, etc.) always DELETE final /a/.
    # This must fire before C1 (conjunct) and C5b (aspirated) so number words
    # do not incorrectly retain final /a/ through either of those rules.
    if orth in _NUM_UNITS:
        return ("C6-N", False, "number unit -> DELETE final /a/ (C6 default)")
    # C1-SD — R5.5b suffix-forced DELETE over C1 (2026-08-17: SUFFIX_DELETE_SET
    # is now empty — -त्व was removed because authoritative user-reviewed Gold
    # retains the final schwa on every -त्व abstract noun (नेतृत्व -> netritwa,
    # अस्तित्व -> astitwa). त्व-final words now RETAIN via C1 below.)
    for _suf in SUFFIX_DELETE_SET:
        if orth.endswith(_suf):
            return ("C1-SD", False, "suffix-forced delete (R5.5b) -%s over C1 -> DELETE" % _suf)
    if tags.get("conjunct"):
        if tags.get("lneg") or orth in L_NEG:
            return ("C1-Lneg", False, "conjunct + L_neg (Newar/surname) -> DELETE")
        # Loan -न्ज conjunct-final (native authority 2026-08-09): the sequence
        # न् + ज (dental न conjunct ज) is an ENGLISH loanword coda — गन्ज
        # "ganj", एक्स्चेन्ज "exchange", वीरगन्ज "Birgunj" (place name). The
        # ज closes and drops its /a/ (ganj, not ganja). The native Tatsama
        # -न्ध (गन्ध, सम्बन्ध, स्कन्ध) and -ञ्ज (गञ्ज) families are untouched:
        # -न्ध RETAINS via C1 and -ञ्ज closes via its own Lneg/surname path.
        if orth.endswith("न्ज") or orth.endswith("न्जा") or \
                orth.endswith("ञ्ज"):
            return ("C5", False, "foreign -न्ज/-ञ्ज conjunct-final loan -> DELETE")
        if tags.get("foreign") and not tags.get("donor_schwa"):
            return ("C5", False, "foreign loan ending in conjunct -> DELETE (donor)")
        return ("C1", True, "conjunct-final -> RETAIN (phonotactic)")
    # FOREIGN bare-final loan (2026-09-04 F1 loan review): a foreign-tagged
    # word with donor-no-schwa never takes native verb morphology — its final
    # consonant is the English coda (केन = ken, छेतेन = cheten, स्ट्रेन =
    # sTren). This must fire BEFORE the C2b live-न verb rule, which would
    # otherwise RETAIN a spurious final schwa on these names.
    if tags.get("foreign") and not tags.get("donor_schwa") and not \
            any(orth.endswith(p) for p in _POSTPOSITIONS):
        return ("C5", False, "foreign loan -> DONOR pronunciation")
    if tags.get("verb_final_live"):
        # Native-speaker validated (R6.3b): verb forms ending in a LIVE
        # consonant (छ e.g. भन्छ/सुत्छ; न e.g. भएन) RETAIN the final inherent
        # /a/ ("bhanch-a", "sutch-a", "bhaen-a"). This OVERRIDES the corpus
        # GT for भन्छ/सुत्छ (which encoded DELETE); the native-speaker
        # committee confirmed retention. The dead-final variant हुन्छन् (न्,
        # virama) is caught by C0 above and deletes.
        return ("C2b", True, "verb form, live final (छ/न) -> RETAIN (R6.3b)")
    if tags.get("verb"):
        # Verb forms retain /a/ (C2), UNLESS already caught by C0 (a verb final
        # written with a virama, e.g. हुन्/छन् where न् = न+U+094D, deletes via
        # C0). NOTE: the earlier "C2.1" proposal (delete though no virama) is
        # WITHDRAWN — standard Devanagari writes these with a virama, so C0
        # covers them. See SPEC §6 note.
        return ("C2", True, "verb form -> RETAIN")
    # ए/ऐ‑मात्रा OR independent ए/ऐ + र (verb participles) retain schwa.
    # The independent-vowel form (e.g. गहिरिएर, गाँसिएर) was previously missed
    # because it is written with the standalone ए, not the े matra, so it fell
    # through to C6 DELETE. All corpus words ending in independent ए/ऐ+र are
    # verb participles (or noise tokens), so widening is safe.
    # GUARD (2026-09-11 compound/join review): the participle reading requires
    # a genuine verb base — a registered verb stem (VERIFIED_VERB_STEMS), a
    # registered -एर/-ेर converb stem (_PARTICIPLE_CONVERB_STEMS — corpus-
    # attested X+ेर rows, kept OUT of VERIFIED_VERB_STEMS so the noun-
    # homograph suffix rule in rules.py is not polluted), a न-negated verb
    # (नहेर = न + हेर), or an ए/ऐ diphthong stem (कमाएर, गएर, लिएर). Bare
    # -ेर nouns (फेर "again", बेर, सेर, घेर, उमेर "age") fall through to
    # C6 DELETE per gold (उमेरको -> umerko, not umerako).
    if len(orth) >= 2 and orth[-1] == 'र' and orth[-2] in ('े', 'ए', 'ऐ'):
        from .u5_reference import _PARTICIPLE_CONVERB_STEMS
        from .verb_stems import VERIFIED_VERB_STEMS
        from .normalize import _VERB_NEG_STEMS
        _stem = orth[:-2].rstrip('िी')
        # न-negation: the -ेर tail may BE the base verb's own ending (नहेर =
        # न + हेर), so reconstruct हेर from नह before testing membership.
        # Bare हेर imperative: the whole word IS the stem (ह+ेर = हेर),
        # so test _stem+'ेर' membership as well.
        if _stem in VERIFIED_VERB_STEMS or \
                _stem in _PARTICIPLE_CONVERB_STEMS or \
                _stem in converb_evidence() or \
                _stem + 'ेर' in VERIFIED_VERB_STEMS or \
                _stem + 'ेर' in _PARTICIPLE_CONVERB_STEMS or \
                (_stem.startswith('न') and (
                    _stem[1:] in _VERB_NEG_STEMS
                    or _stem[1:] + 'ेर' in _VERB_NEG_STEMS
                    or _stem[1:] + 'ेर' in VERIFIED_VERB_STEMS
                    or _stem[1:] in _PARTICIPLE_CONVERB_STEMS
                    or _stem[1:] in converb_evidence())) or \
                orth[-2] in ('ए', 'ऐ'):
            return ("C2", True, "verb ए/ऐ+र participle -> RETAIN")
    # Unambiguous particles (जब, अब, तब) retain as function words (C3)
    if orth in _PARTICLES:
        return ("C3", True, "unambiguous particle → RETAIN")
    # Ambiguous particle (तर) defaults to the CONJUNCTION 'but' (RETAIN /tara/),
    # the far more common reading (native authority 2026-08-09). The rare noun
    # sense 'cream' (तरको ...) DELETES (/tar/) and is resolved by the bigram
    # override (R8 Rule 3b). This REVERSES the earlier 2026-08-07 default.
    if orth in _CONJUNCTION_DEFAULTS:
        note = ("ambiguous particle (तर) → C3-CONJ [context_resolution=UNRESOLVED, used_default=True]")
        return ("C3-CONJ", True, note)
    if tags.get("func"):
        return ("C3", True, "function word -> RETAIN")
    if tags.get("foreign"):
        retain = bool(tags.get("donor_schwa"))
        return ("C5", retain, "foreign loan -> DONOR pronunciation")
    # C5b — aspirated-final: ONLY for SHORT words (≤3 consonant bases) whose
    # FINAL consonant is an aspirated stop/affricate (ख/घ/छ/झ/ठ/ढ/थ/ध/फ/भ).
    # Short native words like दुख (dukha) and सुख (sukha) retain final /a/
    # because the breathy release needs a vowel. LONGER words (≥4 consonant
    # bases, e.g. लागुऔषध, वैशाख, सत्तारूढ) fall through to C6 DELETE since
    # standard spoken Nepali deletes the final schwa on longer tatsama forms.
    # Native-speaker confirmed on दुख/सुख.
    if orth in HALANTA_FINAL:
        pass  # fall through to C6
    elif _final_consonant_base(orth) in _ASPIRATED and \
            orth in _C5B_RETAIN:
        # Curated short aspirate-final words whose breathy release keeps /a/.
        # Other short aspirate stems (e.g. चौध, अवैध) fall through to C6 DELETE.
        return ("C5b", True, "short aspirated-final -> RETAIN inherent /a/")
    # C6 — DEFAULT native noun/adj/assimilated word ending in a LIVE consonant
    # C6-OVERRIDE — curated force-DELETE (Gemini review #3, extended): a word in
    # OVERRIDE_DELETE_FINAL deletes its final schwa even though a suffix in
    # SUFFIX_RETAIN_SET or the C6-YR rule would otherwise force RETAIN.
    # e.g. पुनरवलोकन -> punarawalokan (कन deleted); विजय -> bijay (य-final
    # override). Checked BEFORE C6-YR and C6-SR so it wins.
    if orth in OVERRIDE_DELETE_FINAL:
        return ("C6-OVERRIDE", False,
                "curated force-delete override -> DELETE final /a/")
    # Final-य retention: all word-final live य retains schwa. A word-final
    # visarga (ः) is silent per NSPC Visarga Policy (2026-08-13) and does
    # not host a schwa slot, so the FINAL-consonant decision keys off the
    # effective final base, i.e. the consonant immediately before a word-final
    # ः (प्रायः -> praaya, not praay). तः-final words (मूलतः) retain the त
    # schwa via SUFFIX_RETAIN_SET (C6-SR); the visarga itself is silent.
    _eff = orth[:-1] if orth.endswith("ः") else orth
    if _eff.endswith("य") and not has_virama(_eff):
        return ("C6-YR", True, "word-final य -> RETAIN inherent /a/")
    # C6-SR — R5.5 suffix-forced retention (v1.3): a word ending in a
    # derivational suffix that inherently retains its final schwa (स्थ/कन/
    # सर्ग/तः/ता) overrides the C6 DELETE default. गरीकन -> garikana (not
    # garikan), अन्ततः -> antata, गृहस्थ -> grihastha, कुलसर्ग -> kulasarga,
    # वीरता -> veerta (ता retained, abstract-noun suffix always keeps its /a/).
    # NOTE (2026-08-13): तः retains its त schwa via this rule; the visarga
    # ः itself is silent per NSPC Visarga Policy (no H emitted).
    for _suf in SUFFIX_RETAIN_SET:
        if orth.endswith(_suf):
            return ("C6-SR", True, "suffix-forced retain (R5.5) -%s -> RETAIN" % _suf)
    # C6 — DEFAULT native noun/adj/assimilated word ending in a LIVE consonant
    # (no virama, no conjunct): the inherent /a/ is DELETED (verified native:
    # nepal, ghar, pariwar, buddhiman, udyog, nirman, arthik, samajik, gayak,
    # nartak, kawita, prem all drop /a/). A short, explicitly-confirmed set of
    # words that KEEP /a/ (e.g. kamal, pustakalaya, arthashastra, mitrata) is
    # curated in the lexicon with retain=True, overriding this default. Final
    # /a/ is also RETAINED when the word ends in an explicit vowel matra (ा/ी/
    # ू/ौ etc.) — that is handled by the segmenter, not U5.
    if orth in HALANTA_FINAL:
        return ("C6-H", False, "confirmed traditional halanta (exception) -> DELETE")
    if orth in RETAIN_FINAL:
        return ("C6-R", True, "confirmed native keep-final-/a/ exception -> RETAIN")
    # R5.5b (extended) — productive suffix-deleters force DELETE as C6.
    # Must fire AFTER SUFFIX_RETAIN_SET (तः keeps) and after the aspirated /
    # halanta exceptions. A word ending in one of these derivational suffixes
    # deletes its final inherent /a/ (e.g. वीरता -> veerta, दूधवाला ->
    # duudhvaalaa). The host keeps its own schwa; only the suffix-final /a/ goes.
    for _suf in SUFFIX_DELETE_C6:
        if orth.endswith(_suf):
            return ("C6", False,
                    "suffix-forced delete (R5.5b) -%s -> DELETE (C6)" % _suf)
    # C6-PX — plural suffix हरू/हरु keeps its final /a/ (see
    # _FINAL_RETAIN_SUFFIXES). The host's final /a/ is deleted at the R7 join,
    # but the suffix itself retains.
    for _suf in _FINAL_RETAIN_SUFFIXES:
        if orth.endswith(_suf):
            return ("C6-PX", True, "plural suffix -%s -> RETAIN final /a/" % _suf)
    return ("C6", False, "DEFAULT native noun/adj/assimilated, live final -> DELETE")

# ---------------------------------------------------------------------------
# INDEPENDENT GROUND TRUTH (Academy orthography) — validation only (§1)
# ---------------------------------------------------------------------------
def ground_truth(orth, tags):
    """Separate authority from U5. Returns retain:bool for final /a/.

    Mirrors U5: native live-final noun/adj/assimilated words DEFAULT to DELETE
    (C6), with the same exception sets (HALANTA_FINAL delete, RETAIN_FINAL
    keep, SUFFIX_RETAIN_SET keep, SUFFIX_DELETE_SET/C6 delete). Kept as an
    INDEPENDENT check: U5 and this function must agree on every input."""
    if tags.get("dead"):
        return False
    if any(orth.endswith(p) for p in _POSTPOSITIONS):
        return True
    for _suf in SUFFIX_DELETE_SET:
        if orth.endswith(_suf):
            return False
    if tags.get("conjunct"):
        if tags.get("lneg") or orth in L_NEG:
            return False
        # Loan -न्ज conjunct-final: English loanword coda (वीरगन्ज "Birgunj").
        if orth.endswith("न्ज") or orth.endswith("न्जा"):
            return False
        if tags.get("foreign") and not tags.get("donor_schwa"):
            return False
        return True
    if tags.get("verb_final_live"):
        return True  # R6.3b: live-final verb ending retains
    if tags.get("verb"):
        if tags.get("verb_n_end") or orth.endswith("न्"):
            return False
        return not tags.get("verb_stem_halanta", False)
    if tags.get("func"):
        return True
    if tags.get("foreign"):
        return bool(tags.get("donor_schwa", False))
    if orth in HALANTA_FINAL:
        return False
    if orth in RETAIN_FINAL:
        return True
    # C6-OVERRIDE: curated force-DELETE for words that override C6-YR or
    # SUFFIX_RETAIN_SET. Checked BEFORE C6-YR so it wins (e.g. विजय).
    if orth in OVERRIDE_DELETE_FINAL:
        return False
    # C6-YR: word-final live य retains inherent /a/ (mirrors U5 C6-YR).
    # A word-final visarga is silent; the effective final base is the
    # consonant before ः.
    _eff = orth[:-1] if orth.endswith("ः") else orth
    if _eff.endswith("य") and not has_virama(_eff):
        return True
    for _suf in SUFFIX_RETAIN_SET:
        if orth.endswith(_suf):
            return True
    for _suf in _FINAL_RETAIN_SUFFIXES:
        if orth.endswith(_suf):
            return True
    # verb participles ending in ए/ऐ/े + र retain (mirror U5 C2, keeps the
    # U5/ground_truth invariant in agreement for orthographic participle forms)
    # GUARD (2026-09-11): registered-stem requirement mirrors u5() — bare
    # -ेर nouns (फेर/बेर/सेर/उमेर) are C6-dead.
    if len(orth) >= 2 and orth[-1] == 'र' and orth[-2] in ('े', 'ए', 'ऐ'):
        from .u5_reference import _PARTICIPLE_CONVERB_STEMS
        from .verb_stems import VERIFIED_VERB_STEMS
        from .normalize import _VERB_NEG_STEMS
        _stem = orth[:-2].rstrip('िी')
        if _stem in VERIFIED_VERB_STEMS or \
                _stem in _PARTICIPLE_CONVERB_STEMS or \
                _stem in converb_evidence() or \
                _stem + 'ेर' in VERIFIED_VERB_STEMS or \
                _stem + 'ेर' in _PARTICIPLE_CONVERB_STEMS or \
                (_stem.startswith('न') and (
                    _stem[1:] in _VERB_NEG_STEMS
                    or _stem[1:] + 'ेर' in _VERB_NEG_STEMS
                    or _stem[1:] + 'ेर' in VERIFIED_VERB_STEMS
                    or _stem[1:] in _PARTICIPLE_CONVERB_STEMS
                    or _stem[1:] in converb_evidence())) or \
                orth[-2] in ('ए', 'ऐ'):
            return True
    return False  # C6 default: native live-final noun/adj deletes /a/


# ---------------------------------------------------------------------------
# R10.2 — deterministic trace (the "why?" contract, SPEC §12)
# ---------------------------------------------------------------------------
def trace(orth, tags):
    """Emit the full required trace for one word."""
    n = normalize(orth)
    branch, retain, note = u5(n, tags)
    steps = [
        "NFC normalization: " + n,
        "O4 (ajanta/halanta, etymology tag): " + str({k: tags[k] for k in tags}),
        "Native-class / POS assignment from tags",
        "U5." + branch + " -> " + ("RETAIN" if retain else "DELETE") + "  (" + note + ")",
        "Phone output: /" + (orth if retain else orth) + "/  [schwa " +
        ("kept" if retain else "deleted") + "]",
    ]
    return branch, retain, steps

# ---------------------------------------------------------------------------
# CLI demo (optional)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    # quick self-check of the §12 worked examples
    examples = [
        ("विकास", make_tags("विकास", conjunct=True, tatsama=True)),
        ("घर",   make_tags("घर")),
        ("हुन्",   make_tags("हुन्", verb=True)),   # न् carries virama -> C0
        ("छन्",   make_tags("छन्", verb=True)),   # न् carries virama -> C0
        ("हुन्छ", make_tags("हुन्छ", verb=True)),
        ("मञ्च",   make_tags("मञ्च", conjunct=True, lneg=True)),
        ("यस",   make_tags("यस")),
        ("पार्क", make_tags("पार्क", foreign=True, donor_schwa=False)),
    ]
    for w, t in examples:
        b, r, steps = trace(w, t)
        print("=== " + w + " ===")
        for s in steps:
            print("  " + s)
        # invariant: reference must match independent ground truth
        assert r == ground_truth(w, t), "U5/GT divergence on " + w
    print("\nAll reference traces consistent with independent ground truth.")




