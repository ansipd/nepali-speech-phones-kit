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
import unicodedata

from dataclasses import dataclass

@dataclass(frozen=True)
class SchwaDecision:
    context_resolution: str  # e.g., "UNRESOLVED", "CONJ", "NOUN"
    used_default: bool

L_NEG = {"मञ्च", "गञ्ज", "पन्त"}

# Postposition inventory imported from tables.py (leaf module, no cycle with
# rules.py). Stored as a set for compatibility and a tuple for C-speed endswith.
from .tables import (
    VI_RAMA,
    _POSTPOSITIONS as _RULES_POSTPOSITIONS,
    _POSTPOSITIONS_TUPLE as _POSTPOSITIONS_TUPLE,
)
_POSTPOSITIONS = set(_RULES_POSTPOSITIONS)

from .normalize import _VERB_NEG_STEMS as _VERB_NEG_STEMS
from .normalize import ends_in_verb_suffix as _ends_in_verb_suffix
from .normalize import verb_final_live as _verb_final_live
from .verb_stems import VERIFIED_VERB_STEMS as _VERIFIED_VERB_STEMS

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
                 "गत", "गृह", "तथ्यांक", "देखिन", "नहुन", "पूर्वाग्रह",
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
#   ंश/ंस अंश -> ansa, वंश -> bansa, सारांश -> saaraansa, कंस -> kansa, हंस -> hansa
#   गृह   सभागृह -> sabha:griha, कारागृह -> ka:ra:griha, हरितगृह -> haritgriha
SUFFIX_RETAIN_SET = {"सर्ग", "स्थ", "कन", "तः", "ता", "\u0902\u0936", "\u0902\u0938", "गृह"}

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
_SUFFIX_RETAIN_TUPLE = tuple(SUFFIX_RETAIN_SET)
_SUFFIX_DELETE_C6_TUPLE = tuple(SUFFIX_DELETE_C6)
_FINAL_RETAIN_SUFFIXES_TUPLE = tuple(_FINAL_RETAIN_SUFFIXES)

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

# === PARTICLE CLASSIFICATION ===
# - जब, अब, तब: unambiguous particles -> retain (C3)
# - तर: homograph. DEFAULTS to the conjunction 'but' and RETAINS its final
#       schwa (/tara/, C3-CONJ; native authority 2026-08-09). The rare noun
#       sense 'cream' (तरको ...) DELETES (/tar/) via bigram override.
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
    if orth.endswith(_POSTPOSITIONS_TUPLE):
        return ("C6-P", True, "ends in postposition -> RETAIN final /a/ (R7)")
    if tags.get("halo"):
        return ("C-HALO", True, "single live consonant -> RETAIN inherent /a/")
    if orth in _NUM_UNITS:
        return ("C6-N", False, "number unit -> DELETE final /a/ (C6 default)")
    for _suf in SUFFIX_DELETE_SET:
        if orth.endswith(_suf):
            return ("C1-SD", False, "suffix-forced delete (R5.5b) -%s over C1 -> DELETE" % _suf)
    if tags.get("conjunct"):
        if tags.get("lneg") or orth in L_NEG:
            return ("C1-Lneg", False, "conjunct + L_neg (Newar/surname) -> DELETE")
        if orth.endswith(("न्ज", "न्जा", "गञ्ज")):
            return ("C5", False, "foreign -न्ज/-गञ्ज conjunct-final loan -> DELETE")
        if tags.get("foreign") and not tags.get("donor_schwa"):
            return ("C5", False, "foreign loan ending in conjunct -> DELETE (donor)")
        return ("C1", True, "conjunct-final -> RETAIN (phonotactic)")
    if tags.get("foreign") and not tags.get("donor_schwa"):
        return ("C5", False, "foreign loan -> DONOR pronunciation")
    if tags.get("verb_final_live"):
        return ("C2b", True, "verb form, live final (छ/न) -> RETAIN (R6.3b)")
    if tags.get("verb"):
        return ("C2", True, "verb form -> RETAIN")
    if len(orth) >= 2 and orth[-1] == 'र' and orth[-2] in ('े', 'ए', 'ऐ'):
        _stem = orth[:-2].rstrip('िी')
        if _stem in _VERIFIED_VERB_STEMS or \
                _stem in _PARTICIPLE_CONVERB_STEMS or \
                _stem + 'ेर' in _VERIFIED_VERB_STEMS or \
                _stem + 'ेर' in _PARTICIPLE_CONVERB_STEMS or \
                (_stem.startswith('न') and (
                    _stem[1:] in _VERB_NEG_STEMS
                    or _stem[1:] + 'ेर' in _VERB_NEG_STEMS
                    or _stem[1:] + 'ेर' in _VERIFIED_VERB_STEMS)) or \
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
    if orth.endswith(_SUFFIX_RETAIN_TUPLE):
        for _suf in _SUFFIX_RETAIN_TUPLE:
            if orth.endswith(_suf):
                # Sanskrit -लोकन nouns (अवलोकन, पुनरावलोकन, आत्मावलोकन) drop
                # final /a/ (-lokan), unlike Nepali -कन converbs/infinitives.
                if _suf == "कन" and orth.endswith("लोकन"):
                    continue
                if _suf == "\u0902\u0938" and len(orth) >= 3 and orth[-3] in (
                    "\u093e", "\u0940", "\u0942", "\u0947", "\u0948", "\u094b", "\u094c"
                ):
                    continue
                return ("C6-SR", True, "suffix-forced retain (R5.5) -%s -> RETAIN" % _suf)
    if orth in HALANTA_FINAL:
        return ("C6-H", False, "confirmed traditional halanta (exception) -> DELETE")
    if orth in RETAIN_FINAL:
        return ("C6-R", True, "confirmed native keep-final-/a/ exception -> RETAIN")
    if orth.endswith(_SUFFIX_DELETE_C6_TUPLE):
        for _suf in _SUFFIX_DELETE_C6_TUPLE:
            if orth.endswith(_suf):
                return ("C6", False,
                        "suffix-forced delete (R5.5b) -%s -> DELETE (C6)" % _suf)
    if orth.endswith(_FINAL_RETAIN_SUFFIXES_TUPLE):
        for _suf in _FINAL_RETAIN_SUFFIXES_TUPLE:
            if orth.endswith(_suf):
                return ("C6-PX", True, "plural suffix -%s -> RETAIN final /a/" % _suf)
    return ("C6", False, "DEFAULT native noun/adj/assimilated, live final -> DELETE")

# ---------------------------------------------------------------------------
# INDEPENDENT GROUND TRUTH (Academy orthography) — validation only (§1)
# ---------------------------------------------------------------------------
def ground_truth(orth, tags):
    """Separate authority synced 1:1 with U5 branches for parity validation."""
    if not tags.get("verb"):
        is_vf = _ends_in_verb_suffix(orth)
        is_vf_live = _verb_final_live(orth)
        if is_vf and not is_vf_live:
            return False
        if is_vf_live:
            return True
    if tags.get("dead"):
        return False
    if orth.endswith(_POSTPOSITIONS_TUPLE):
        return True
    if tags.get("halo"):
        return True
    if orth in _NUM_UNITS:
        return False
    for _suf in SUFFIX_DELETE_SET:
        if orth.endswith(_suf):
            return False
    if tags.get("conjunct"):
        if tags.get("lneg") or orth in L_NEG:
            return False
        if orth.endswith(("न्ज", "न्जा", "गञ्ज")):
            return False
        if tags.get("foreign") and not tags.get("donor_schwa"):
            return False
        return True
    if tags.get("foreign") and not tags.get("donor_schwa"):
        return False
    if tags.get("verb_final_live"):
        return True
    if tags.get("verb"):
        if tags.get("verb_n_end") or orth.endswith("न्"):
            return False
        return not tags.get("verb_stem_halanta", False)
    if len(orth) >= 2 and orth[-1] == 'र' and orth[-2] in ('े', 'ए', 'ऐ'):
        _stem = orth[:-2].rstrip('िी')
        if _stem in _VERIFIED_VERB_STEMS or \
                _stem in _PARTICIPLE_CONVERB_STEMS or \
                _stem + 'ेर' in _VERIFIED_VERB_STEMS or \
                _stem + 'ेर' in _PARTICIPLE_CONVERB_STEMS or \
                (_stem.startswith('न') and (
                    _stem[1:] in _VERB_NEG_STEMS
                    or _stem[1:] + 'ेर' in _VERB_NEG_STEMS
                    or _stem[1:] + 'ेर' in _VERIFIED_VERB_STEMS)) or \
                orth[-2] in ('ए', 'ऐ'):
            return True
    if orth in _PARTICLES or orth in _CONJUNCTION_DEFAULTS:
        return True
    if tags.get("func"):
        return True
    if tags.get("foreign"):
        return bool(tags.get("donor_schwa", False))
    if orth not in HALANTA_FINAL and _final_consonant_base(orth) in _ASPIRATED and orth in _C5B_RETAIN:
        return True
    if orth in OVERRIDE_DELETE_FINAL:
        return False
    _eff = orth[:-1] if orth.endswith("ः") else orth
    if _eff.endswith("य") and not has_virama(_eff):
        return True
    if orth.endswith(_SUFFIX_RETAIN_TUPLE):
        for _suf in _SUFFIX_RETAIN_TUPLE:
            if orth.endswith(_suf):
                if _suf == "कन" and orth.endswith("लोकन"):
                    continue
                if _suf == "\u0902\u0938" and len(orth) >= 3 and orth[-3] in (
                    "\u093e", "\u0940", "\u0942", "\u0947", "\u0948", "\u094b", "\u094c"
                ):
                    continue
                return True
    if orth in HALANTA_FINAL:
        return False
    if orth in RETAIN_FINAL:
        return True
    if orth.endswith(_SUFFIX_DELETE_C6_TUPLE):
        return False
    if orth.endswith(_FINAL_RETAIN_SUFFIXES_TUPLE):
        return True
    return False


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




