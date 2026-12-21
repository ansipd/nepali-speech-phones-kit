# -*- coding: utf-8 -*-
"""
nspc/core/rules.py
=====================================================================
The G2P compiler: Devanagari word -> canonical phone tokens (Phase 1).

It combines:
  (1) orthographic pre-normalization + tag inference  (normalize.py)
  (2) the Unified Priority Rule U5 for final-schwa    (port of u5_reference)
  (3) principled segmental realization:
        - single consonant -> token (+ inherent /a/ unless dead)
        - virama conjunct clusters -> mapped via CLUSTER_MAP (क्ष, त्र, ज्ञ, ...)
        - matras -> vowels
        - anusvara/chandrabindu -> nasalization
  (4) deterministic trace (SPEC §12)

The validated core is the final-schwa decision (U5). Segmental mapping here
is the principled, 1:1-with-orthography realization; it is NOT a black box.
Every step is logged in the trace.

All output tokens are canonical (inventory.py). Adapters translate later.
"""
import re
import unicodedata
from . import normalize as _nz
from . import inventory as _inv
from . import boundary as _boundary
from . import composition as _composition
from . import tatsama as _tatsama

# NOTE (2026-09-15, audit 3.3): symbols from u5_reference (u5,
# _PARTICIPLE_CONVERB_STEMS) are imported LAZILY at their call sites, not here.
# This is forced, not stylistic: u5_reference does `from .rules import
# _POSTPOSITIONS` at module scope, so a module-scope `from .u5_reference ...`
# here would be a circular import. Do not hoist these; lexicon.py had no such
# constraint and its five lazy u5 imports were collapsed to one at module scope.

VI_RAMA = "\u094d"

# ---------------------------------------------------------------------------
# ACTION 2 — -ing LOANWORD PRE-NORMALIZER (owner directive 2026-09-25)
# ---------------------------------------------------------------------------
# English gerunds borrowed into Nepali are conventionally written with
# anusvara + ग (िंग) or the explicit conjunct िङ्ग, but the intended reading is
# a BARE velar nasal /...iŋ/ (मार्केटिंग -> m a: r k e T i ng, not ...i ng g).
# The engine is orthographically faithful, so ं before ग assimilates to ŋ and
# the ग is then realized as well -> the spurious doubled "ng g".
#
# This pre-normalizer rewrites the LOANWORD spelling convention to the native
# ङ form:  िंग / िङ्ग  ->  िङ, but ONLY at word end or immediately before a
# native suffix मा / को / ले (owner scope).
#
# GOLD GUARD: two Gold rows GENUINELY contain /ŋɡ/ and are spelled िंग —
#   Gold 2172 थेदिंग  th e d i ng g   (IPA ... i ŋ ɡ)
#   Gold 2774 रुइसिंग  r u i s i ng g  (IPA ... i ŋ ɡ)
# They are the ONLY Gold rows with िंग (verified by a full-Gold scan), and
# rewriting them would drop Layer 1 by 2 -> Fatal Rollback. They are excluded
# here; every OTHER िंग word in the corpus is an OOV English loan and is
# corrected. If the owner later authorises a Gold change for these two rows,
# delete them from this guard.
_ING_VELAR_GOLD = frozenset({"\u0925\u0947\u0926\u093f\u0902\u0917",          # थेदिंग
                             "\u0930\u0941\u0907\u0938\u093f\u0902\u0917"})   # रुइसिंग
_ING_RE = re.compile("\u093f(?:\u0902|\u0919\u094d)\u0917"
                     "(?=$|\u092e\u093e|\u0915\u094b|\u0932\u0947)")


def _normalize_ing(s):
    """Rewrite the English -ing loan spelling (िंग / िङ्ग -> िङ) at word end or
    immediately before the native suffixes मा / को / ले. Gold /ŋɡ/ rows are
    left untouched so the transform stays Layer-1-neutral."""
    if s in _ING_VELAR_GOLD:
        return s
    return _ING_RE.sub("\u093f\u0919", s)


# Owner ruling 2026-12-04: संग (anusvara) is an INCORRECT SPELLING of the
# postposition सँग. Word-final संग folds to सँग so the existing सँग join
# behavior (_SUFFIX_BEHAVIORS, host-final schwa deletion) owns it:
#   घरसंग -> gh a r s a~ g a  (exactly घरसँग)
# EXCEPT lexical words where संग is the Sanskrit सङ्ग, not the postposition —
# those keep their ng-g coda (Gold convention: थेदिंग/रुइसिंग = ...ng g).
# The fold is word-final only, so संगठन / संगीत / संगम are untouched.
_SANG_LEXICAL = frozenset({"प्रसंग", "सत्संग", "असंग"})


def _normalize_sang(s):
    """Fold word-final संग -> सँग (owner ruling 2026-12-04)."""
    if s.endswith("संग") and s not in _SANG_LEXICAL:
        return s[:-3] + "सँग"
    return s


# Weekday व-spellings (owner ruling 2026-12-10): सोमवार/मंगलवार/... are
# standard orthographic variants of the Gold बार rows (सोमवार = s o m b a: r,
# NOT ...v a: r), so the lexicalized suffix वार is realized as बार after a
# weekday stem only. The seven बार readings are the authoritative Gold ones, so
# folding the variant onto the canonical spelling reuses that path (including
# सोमबार's spoken-schwa override) and keeps inflected forms
# (सोमवारमा -> sombarma:) consistent. Non-weekday वार words (उम्मेदवार,
# सिंहदरवार, भेटवार्ता) are untouched.
_WEEKDAY_VA_RE = re.compile(
    "(?:सोम|मंगल|मङ्गल|बुध|बिही|बिहि|शुक्र|शनि|आइत|रवि|रवी)वार"
    "(?:हरूलाई|हरूले|हरूको|हरूका|हरू|हरु|लाई|बाट|सँगै|सँग|सम्मै|सम्म"
    "|तिर|पनि|मा|को|का|ले)?$"
)


def _normalize_weekday_va(s):
    """Fold a weekday वार spelling onto its canonical बार form."""
    if not _WEEKDAY_VA_RE.match(s):
        return s
    return s.replace("वार", "बार", 1)


# ---------------------------------------------------------------------------
# Matra (dependent vowel) -> canonical vowel token
# ---------------------------------------------------------------------------
MATRA_TO_VOWEL = {
    "\u093e": "a:",   # ा  -> a: (long vowel)
    "\u093f": "i",    # ि  -> i
    "\u0940": "i",    # ी  -> i (REDESIGN: ई collapsed to i — length not contrastive)
    "\u0941": "u",    # ु  -> u
    "\u0942": "u",    # ू  -> u (REDESIGN: ऊ collapsed to u — length not contrastive)
    "\u0943": "ri",   # ृ  -> ri (modern Nepali, was r~ Sanskrit vocalic r)
    "\u0947": "e",    # े  -> e
    "\u0948": "ai",   # ै  -> ai (the Sanskrit diphthong ऐ is ai in Nepali)
    "\u094b": "o",    # ो  -> o
    "\u094c": "au",   # ौ  -> au  (au-kar; e.g. सम्झौता -> samjhauta)
    # ॉ (U+0949) and ॅ (U+0945) are HINDI candra matras, not Nepali.
    # OWNER RULING 2026-12-04 (late): "बॉबी is hindi.....esp बॉ the above
    # sign is hindi nepali has ँ zero occurence as it is hindi". A candra
    # mapping was briefly added earlier the same day and is now REMOVED.
    # Zero occurrences in Gold (3,684 rows), the governed lexicon and the
    # tests; the only Silver occurrence is बॉस, which is Hindi there too.
    # Nepali nasalised बाँ is written with candrabindu ँ and is unaffected.
}

# Independent vowels (word-initial)
INDEP_VOWEL = {
    "\u0905": "a",   # अ
    "\u0906": "a:",  # आ
    "\u0907": "i",   # इ
    "\u0908": "i",   # ई (REDESIGN: collapsed to i)
    "\u0909": "u",   # उ
    "\u090a": "u",   # ऊ (REDESIGN: collapsed to u)
    "\u090b": "ri",  # ऋ (modern Nepali)
    "\u090f": "e",   # ए
    "\u0910": "ai",  # ऐ (independent vowel, same as matra ै)
    "\u0913": "o",   # ओ (independent vowel, same as matra ो)
    "\u0914": "au",  # औ (independent vowel, same as matra ौ)
}

# ---------------------------------------------------------------------------
# Single consonant base -> canonical token
# ---------------------------------------------------------------------------
CONSONANT_BASE = {
    "\u0915": "k", "\u0916": "kh", "\u0917": "g", "\u0918": "gh", "\u0919": "ng",
    "\u091a": "c", "\u091b": "ch", "\u091c": "j", "\u091d": "jh", "\u091e": "n",
    "\u091f": "T", "\u0920": "Th", "\u0921": "D", "\u0922": "Dh", "\u0923": "N",
    "\u0924": "t", "\u0925": "th", "\u0926": "d", "\u0927": "dh", "\u0928": "n",
    "\u092a": "p", "\u092b": "ph", "\u092c": "b", "\u092d": "bh", "\u092e": "m",
    "य": "y", "र": "r", "ल": "l", "व": "b", "स": "s",
    # REDESIGN: व maps to 'b' (the R2.3 native default). The special व
    # branch in segment() overrides this for /w/ environments (conjuncts,
    # -वान्, Perso-Arabic, English loans). The 'v' (/ʋ/) token is DELETED —
    # व is never a labiodental fricative in spoken Nepali (b or w only).
    # REDESIGN (Sibilant Merge Charter): श ष स -> ONE sibilant token 's'.
    # Spoken Nepali has no /ʃ/ (श) or /ʂ/ (ष) — देश = दोष = /des/. All three
    # graphemes map to 's'. (The old engine had sh/S; they are deleted.)
    "श": "s", "ष": "s", "ह": "h",
}

# Conjunct clusters (dead C + live C) -> canonical token(s). These are the
# principled multi-char realizations (R7). A conjunct is formed by a DEAD
# consonant (halanta) joined to a LIVE consonant; the LIVE second consonant
# retains its inherent /a/ (verified native: त्र=tra, प्र=pra, क्र=kra, द्र=dra,
# श्र=sra, स्त=sta, स्म=sma, ज्ञ=gyan/gya). So every conjunct here
# emits the second consonant PLUS an 'a', unless the orthography already
# carries an explicit matra after the conjunct (handled by the segmenter), in
# which case the matra supplies the vowel and no trailing 'a' is added.
#
# KSH REDESIGN (2026-09-08, spoken-register charter): क्ष -> छ्य (chhy =
# aspirated palatal छ + य glide). The 2026-08-10 Tatsama /kʂ/ (k S) ruling is
# REPLACED by the owner's spoken forms: कक्षा=kakchhya, पक्ष=pakchhya,
# शिक्षा=sikchhya, लक्ष्य=lakchhya, क्षमा=chhyama, क्षेत्र=chhyetra,
# मोक्ष=mokchhya, लक्ष्मी=lakchhmi. Rule shape (ALL positions, deterministic):
#   - क् of क्ष stays a 'k' coda:  medial कक्षा -> k a k ch y a:
#   - WORD-INITIAL क्ष drops the क: क्षमा -> ch y a m a: (chhyama)
#   - The य glide rides on the inherent-a slot: any matra after क्ष REPLACES
#     the glide+vowel per the segmenter's standard matra rule (क्षेत्र =
#     ch e t r a — the glide is sub-phonemic after the palatal [tʃʰ], so
#     chhyetra == chhetra in synthesis; we keep the uniform ch y mapping).
#   - क्ष्म (ष dead before म्): no glide (a glide cannot sit in a consonant
#     cluster): लक्ष्मी -> l a k ch m i (lakchhmi).
#   - क्ष्य (य orthographic and LIVE): the live य supplies the y: लक्ष्य ->
#     l a k ch y a (lakchhya) — the cluster emits k ch only.
# Implementation: KSH is handled by a dedicated context function
# (_ksh_tokens) in the segment loop, NOT by a single CLUSTER_MAP row,
# because the expansion depends on what follows (matra/live-C/य/म्/end).
CLUSTER_MAP = {
     ("\u0915", "\u094d", "\u0937"): ["k", "ch", "y", "a"],  # क्ष -> kchya BASE (medial; see _KSH charter block in segment loop: initial drops क, क्ष्य/क्ष्म drop the glide)
     ("\u091c", "\u094d", "\u091e"): ["g", "y", "a"],  # ज्ञ (ज+्+ञ) -> gya (ज्ञान=gyan; यज्ञ=yagya)
     ("\u0924", "\u094d", "\u0930"): ["t", "r", "a"],   # त्र -> Tra (dental t)
     ("\u0936", "\u094d", "\u0930"): ["s", "r", "a"],  # श्र -> sra (REDESIGN: श -> s)
     ("\u0938", "\u094d", "\u0924"): ["s", "t", "a"],   # स्त -> sta
     ("\u0938", "\u094d", "\u0924", "\u094d", "\u0930"): ["s", "t", "r", "a"],  # स्त्र -> stra (dental t)
     ("\u0938", "\u094d", "\u092e"): ["s", "m", "a"],   # स्म -> sma
     ("\u0926", "\u094d", "\u0930"): ["d", "r", "a"],   # द्र -> dra
     ("\u0915", "\u094d", "\u0930"): ["k", "r", "a"],   # क्र -> kra
     ("\u0917", "\u094d", "\u0930"): ["g", "r", "a"],   # ग्र -> gra
     ("\u092a", "\u094d", "\u0930"): ["p", "r", "a"],   # प्र -> pra
("\u0928", "\u094d", "\u0921"): ["n", "D", "a"],   # न्ड -> nda  (dental nasal + retroflex d + a)
     ("\u0928", "\u094d", "\u0926", "\u094d", "\u0930"): ["n", "d", "r", "a"],  # न्द्र -> ndra
     # ---- ञ-before-palatal assimilation (Rule: ञ्+C palatal -> n + C) ----
     # REDESIGN NOTE: ञ -> n everywhere (CONSONANT_BASE). The palatal nasal
     # [ɲ] of Sanskrit surfaces as dental [n] in spoken Nepali — this was
     # ALREADY the engine's behavior; the redesign just deletes the unused
     # 'ny' token. Examples (native-validated):
     #   सञ्चालन  = s a n c a l a n    (sanchalan, NOT sa-nycha-lan)
     #   मञ्च      = m a n c            (manch)
     #   पञ्चायती = p a n c a y a t i  (panchayati)
     # The nasal is DENTAL [n] (token 'n', NOT retroflex 'N'); म+n+च = manc.
     ("\u091e", "\u094d", "\u091a"): ["n", "c", "a"],   # ञ्च -> ncha
     ("\u091e", "\u094d", "\u091b"): ["n", "ch", "a"],  # ञ्छ -> ncha (aspirated)
     ("\u091e", "\u094d", "\u091c"): ["n", "j", "a"],   # ञ्ज -> nja
     ("\u091e", "\u094d", "\u091d"): ["n", "jh", "a"],  # ञ्झ -> njha
     ("\u091e", "\u094d", "\u0936"): ["n", "s", "a"],   # ञ्श -> nsa (rare; श->s)
     ("\u091e", "\u094d", "\u0937"): ["n", "s", "a"],   # ञ्ष -> nsa (rare; ष->s)
     ("\u092a", "\u094d", "\u0930", "\u0947"): ["p", "r", "e"],  # प्रे -> pre (matra replaces र's अ)
}
# Valid conjunct pairs (C1, C2) where C1 + virama + C2 forms a valid conjunct
# Derived from CLUSTER_MAP for efficient lookup
_VALID_CONJUNCT = set()
for item in CLUSTER_MAP:
    key = item[0]
    # Only consider keys that are 3-tuples representing C1 + virama + C2
    if len(key) == 3:
        c1, virama, c2 = key
        if virama == VI_RAMA:
            _VALID_CONJUNCT.add((c1, c2))

# Nasalization markers
ANUSVARA = "\u0902"      # ं
CHANDRABINDU = "\u0901"  # ँ
# REDESIGN: ः (visarga, U+0903) is DROPPED — speakers ignore it entirely in
# speech (मूलतः = moolata, दुःख = dukha). The engine handles ः as a silent
# character at segmentation (skipped, never a token); it is stripped at
# normalization in normalize.py. No VISARGA constant, no H token.

# Anusvara (ं) -> nasal consonant
#
# TOKEN CONVENTION (inventory.py): 'n' = dental न [n]; 'N' = retroflex ण [ɳ].
#
# NSPC Anusvara Rule Architecture (2026-08-16):
#
# (1) Lexical spoken overrides (highest precedence — checked in segment())
# (2) Word-final anusvara -> nasalized vowel (separate path)
# (3) Canonical शिरविन्दु: ं before य र ल व श ष स ह -> m
#     Source: Bhattarai, "तत्सम शब्दमा शिरविन्दु" — शिरविन्दु in these
#     environments is "सामान्यत: म् को रूपमै हुन्छ" (generally pronounced m).
# (4) Pancham-varna normalization: ं before stop classes -> class nasal
#     क->ng, च->n, ट->N, त->n, प->m
# (5) Fallback
#
# Pancham-varna nasal map (MECHANISM A) + canonical शिरविन्दु default (MECHANISM B).
#
# MECHANISM A — Pancham-varna: ं before STOP-class consonants inherits the
# class nasal. This is inherited Sanskrit sandhi, not a lexical exception.
#   velar  (कखगघङ) -> ng
#   palatal(चछजझञ) -> n
#   dental (तथदधन) -> n
#   retroflex(टठडढण) -> N
#   labial (पफबभम) -> m
#
# MECHANISM B — Canonical शिरविन्दु: ं before NON-STOP consonants defaults to m.
#   यरलवशषसह -> m
#   Source: Bhattarai, PS_327, native-speaker review.
#   Only verified spoken lexical overrides (in _ANUSVARA_LEXICAL_OVERRIDES) diverge.
#
# CRITICAL DISTINCTION:
#   श/स/ह are NOT stop-class. Their n/ng in specific words (अंश, संसार, सिंह)
#   are LEXICAL EXCEPTIONS, not Pancham-varna assimilation.
#
# REVERT NOTE (2026-09-10): an experimental S1/S2/S3 productive-rule system
# (स/श/ष->n, ह->ng) was implemented and reverted the same day by user
# ruling — default m stands; n/ng words are lexical exceptions needing
# individual ruling (संसार=sansar confirmed n; संशोधन=samshodhan m).
#
# This map covers rules (3) and (4). Rule (1) is handled in segment() via
# _ANUSVARA_LEXICAL_OVERRIDES. Rule (2) is handled in segment() via the
# word-final branch.
_ANUSVARA_NASAL = {
    # velar stops -> velar nasal (Pancham normalization)
    "k": "ng", "kh": "ng", "g": "ng", "gh": "ng", "ng": "ng",
    # palatal stops -> dental nasal (REDESIGN: no /ɲ/ phoneme; ञ -> n)
    "c": "n", "ch": "n", "j": "n", "jh": "n",
    # dental stops -> dental nasal (Pancham normalization)
    "t": "n", "th": "n", "d": "n", "dh": "n", "n": "n",
    # retroflex stops -> retroflex nasal (Pancham normalization)
    "T": "N", "Th": "N", "D": "N", "Dh": "N", "N": "N",
    # labial stops -> labial nasal (Pancham normalization)
    "p": "m", "ph": "m", "b": "m", "bh": "m", "m": "m",
    # canonical शिरविन्दु: ं before non-stop consonants -> m
    # (Bhattarai; PS_327; native-speaker review). 'w' added: व surfaces as
    # b/w in the redesign (never /ʋ/), so the व environments key on w.
    "y": "m", "r": "m", "l": "m", "w": "m",
    "s": "m", "h": "m",
}

# Lexical spoken overrides for canonical शिरविन्दु environment.
# These are verified exceptions where contemporary Nepali pronunciation
# diverges from the canonical m default in NON-STOP environments.
# Checked BEFORE the general map.
#
# MECHANISM DISTINCTION:
#   - Pancham-varna (stops): handled by _ANUSVARA_NASAL map (mechanism A).
#   - शिरविन्दु (non-stops): handled here (mechanism B).
#   These are NOT the same rule. An override here does NOT justify
#   changing the Pancham behavior for the same character sequence.
#
# OVERRIDE TYPES:
#   LEXICAL_ROOT: standalone lexical item with verified spoken form
#   INFLECTIONAL: grammatical extension of a known stem (same nasal)
#   DERIVATIONAL: morphological derivative preserving stem pronunciation
#   COMPOUND: second element of a compound preserving stem pronunciation
#   PROPER_NAME: proper noun with verified pronunciation
#
# Format: {word_surface: nasal_token}
_INDEP_VOWEL_DELETE = {
    # Words whose pre-इ/उ inherent schwa STILL deletes: genuine compound
    # boundaries where the independent vowel begins a distinct lexical element
    # (संस्थापन + इतर). The fix-#1 retain is suppressed here to keep Gold 1545
    # (s a n s th a: p a n i t a r). Native ruling 2026-09-19 (Torture Test).
    "संस्थापनइतर",
}

_ANUSVARA_LEXICAL_OVERRIDES = {
    # ---- संसार family (spoken n) ----
    # Type: LEXICAL_ROOT + INFLECTIONAL
    # NepaliSabda confirms "sansar". Stem: संसार. Inflectional suffixes
    # preserve the stem pronunciation. NOT Pancham-varna (स is not त-वर्ग).
    "संसार": "n",         # LEXICAL_ROOT
    "संसारको": "n",       # INFLECTIONAL (genitive)
    "संसारमा": "n",       # INFLECTIONAL (locative)
    "संसारले": "n",       # INFLECTIONAL (ergative)
    "संसारबाट": "n",      # INFLECTIONAL (ablative)
    "संसारका": "n",       # INFLECTIONAL (plural genitive)
    "संसारी": "n",        # DERIVATIONAL (adjective: "worldly")
    "संसारकै": "n",       # INFLECTIONAL (genitive emphasis)
    "संसारभर": "n",       # INFLECTIONAL (all over the world)
    "संसारलाई": "n",      # INFLECTIONAL (dative)
    # ---- संस्था family (spoken n) ----
    # Type: LEXICAL_ROOT + INFLECTIONAL + DERIVATIONAL
    # Native review: "sanstha". Stem: संस्था. All forms preserve stem.
    # NOT Pancham-varna (स is not त-वर्ग, थ is not त-वर्ग).
    "संस्था": "n",           # LEXICAL_ROOT
    "संस्थान": "n",          # DERIVATIONAL (संस्था + ान)
    "संस्थापक": "n",         # DERIVATIONAL (संस्था + पक)
    "संस्थापन": "n",         # DERIVATIONAL (संस्था + पन)
    "संस्थागत": "n",         # DERIVATIONAL (संस्था + गत)
    "संस्थाले": "n",         # INFLECTIONAL (ergative)
    "संस्थामा": "n",         # INFLECTIONAL (locative)
    "संस्थाको": "n",         # INFLECTIONAL (genitive)
    "संस्थाका": "n",         # INFLECTIONAL (plural genitive)
    "संस्थालाई": "n",        # INFLECTIONAL (dative)
"संस्थासंग": "n",         # INFLECTIONAL (comitative)
    "संस्थासमेत": "n",       # INFLECTIONAL (inclusive, संस्था + समेत)
    "संस्थाहरुका": "n",      # INFLECTIONAL (plural genitive, संस्था + हरु + का)
    "संस्थाहरू": "n",       # INFLECTIONAL (plural, संस्था + हरू)
    "संस्थाहरूले": "n",     # INFLECTIONAL (plural ergative, संस्था + हरू + ले)
    "संस्थाहरुले": "n",     # INFLECTIONAL (plural ergative, अ-omitted)
    "संस्थाहरूबाट": "n",    # INFLECTIONAL (plural ablative, संस्था + हरू + बाट)
    "संस्थानमा": "n",       # INFLECTIONAL (संस्थान + मा)
    "संस्थापनइतर": "n",     # COMPOUND (संस्थापन + इतर, derivational stem preserved)
    # ---- संसद / सांसद family (user ruling 2026-09-11: m EVERYWHERE) ----
    # Type: LEXICAL_ROOT + INFLECTIONAL + COMPOUND
    # REVERSED (was spoken-n since Gold 2026-08-17): user now rules that
    # BOTH संसद and सांसद spellings surface m in ALL forms. The ंस is
    # treated as canonical शिरविन्दु m, exactly like संयोग/संहार — NOT
    # like the संसार/संस्था n-families. संसदीय stays m (Section 9).
    "संसद": "m",            # LEXICAL_ROOT (common halanta-omitted spelling)
    "संसद्": "m",           # LEXICAL_ROOT (dictionary form)
    "संसदको": "m",          # INFLECTIONAL (genitive)
    "संसद्को": "m",         # INFLECTIONAL (genitive, halanta retained)
    "संसदमा": "m",          # INFLECTIONAL (locative)
    "संसद्मा": "m",         # INFLECTIONAL (locative, halanta retained)
    "संसदले": "m",          # INFLECTIONAL (ergative)
    "संसदबाट": "m",         # INFLECTIONAL (ablative)
    "संसदतिर": "m",         # INFLECTIONAL (directional)
    "संसदप्रति": "m",       # INFLECTIONAL (respect-direction)
    "संसदमै": "m",          # INFLECTIONAL (locative emphasis)
    "संसदभित्र": "m",       # INFLECTIONAL (inside parliament)
    "संसद्बाट": "m",        # INFLECTIONAL (ablative, halanta retained)
    "सांसद": "m",           # LEXICAL_ROOT (member of parliament)
    "सांसद्": "m",          # LEXICAL_ROOT (dictionary form)
    "सांसदको": "m",         # INFLECTIONAL (genitive)
    "सांसदले": "m",         # INFLECTIONAL (ergative)
    "सांसददेखि": "m",       # INFLECTIONAL (elative)
    "सांसदलाई": "m",        # INFLECTIONAL (dative)
    "सांसदसँग": "m",        # INFLECTIONAL (comitative)
    "सांसदरूले": "m",       # INFLECTIONAL (plural ergative)
    "सांसदहरू": "m",        # INFLECTIONAL (plural)
    "सांसदहरूको": "m",      # INFLECTIONAL (plural genitive)
    "सांसदहरूले": "m",      # INFLECTIONAL (plural ergative)
    "सांसदहरूलाई": "m",     # INFLECTIONAL (plural dative)
    "सांसदहरुले": "m",      # INFLECTIONAL (plural ergative, अ-omitted)
    "सांसदहरु": "m",        # INFLECTIONAL (plural, अ-omitted)
    "सांसदअन्तर्गत": "m",   # COMPOUND (सांसद + अन्तर्गत)
    "सांसद्हरूलाई": "m",    # INFLECTIONAL (plural dative, halanta variant)
    "सांसदीय": "m",        # DERIVATIONAL (सांसद + ईय)
    "सांसदता": "m",        # DERIVATIONAL (सांसद + ता)
    "पूर्वसांसद": "m",     # COMPOUND (पूर्व + सांसद, ex-member)

    # ---- अंश family (spoken n) ----
    # Type: LEXICAL_ROOT + INFLECTIONAL
    # अंश is NOT from सम्-. The nasal is inherent in the root.
    # NOT Pancham-varna (श is not च-वर्ग).
    # CONSERVATIVE: no compound propagation (X+अंश not covered).
    "अंश": "n",             # LEXICAL_ROOT
    "अंशको": "n",           # INFLECTIONAL (genitive)
    "अंशमा": "n",           # INFLECTIONAL (locative)
    "अंशले": "n",           # INFLECTIONAL (ergative)
    "अंशलाई": "n",          # INFLECTIONAL (dative)
    "अंशतः": "n",           # INFLECTIONAL (ablative/qualitative)
    "अंशबन्डा": "n",        # COMPOUND (अंश + बन्डा, verified)
    "अंशबन्डाको": "n",      # COMPOUND + INFLECTIONAL
    "अंशबन्डामा": "n",      # COMPOUND + INFLECTIONAL
    "अंशचाहिँ": "n",        # COMPOUND (अंश + चाहिँ, verified)
    "अंशमात्र": "n",        # COMPOUND (अंश + मात्र, verified)
    "अंशमात्रै": "n",       # COMPOUND + INFLECTIONAL
    "अंशसँग": "n",          # INFLECTIONAL (comitative)
    "अंशबाट": "n",          # INFLECTIONAL (ablative)
    "अंशियार": "n",         # DERIVATIONAL (अंश + ियार, surname/family)
    "अंशियारका": "n",       # DERIVATIONAL + INFLECTIONAL
    "अंशदान": "n",          # COMPOUND (अंश + दान, authoritative: anshadan)
    # ---- वंश family (spoken n) ----
    # Type: LEXICAL_ROOT + INFLECTIONAL + COMPOUND
    # Lexical exception (NOT from Pancham — श is not च-वर्ग).
    # IMPORTANT: ंश -> n is NOT a general rule. Only verified spoken family.
    "वंश": "n",              # LEXICAL_ROOT (authoritative: bansha)
    "वंशमा": "n",            # INFLECTIONAL (locative)
    "वंशको": "n",            # INFLECTIONAL (genitive)
    "वंशले": "n",            # INFLECTIONAL (ergative)
    "वंशबाट": "n",           # INFLECTIONAL (ablative)
    "वंशाणुगत": "n",         # COMPOUND (वंश + आणुगत)
    # ---- लाभांश (spoken n) ----
    # Type: COMPOUND (लाभ + अंश)
    # Lexical exception (NOT from Pancham — श is not च-वर्ग).
    "लाभांश": "n",           # COMPOUND (authoritative: labhansha)
    "लाभांशका": "n",         # INFLECTIONAL (plural genitive)
    "लाभांशमा": "n",         # INFLECTIONAL (locative)
    # ---- अधिकांश family (spoken n; user ruling 2026-09-06) ----
    # Type: LEXICAL_ROOT + DERIVATIONAL/INFLECTIONAL
    # gold_v1 authority: अधिकांश = adhikansha (n). तः-derivation preserves
    # the stem nasal exactly like अंशतः. NOT Pancham-varna (श non-stop).
    "अधिकांश": "n",          # LEXICAL_ROOT (gold_v1: adhikansha)
    "अधिकांशतः": "n",        # DERIVATIONAL (अधिकांश + तः, stem nasal kept)
    "अधिकांशले": "n",        # INFLECTIONAL (ergative)
    "अधिकांशको": "n",        # INFLECTIONAL (genitive)
    "अधिकांशमा": "n",        # INFLECTIONAL (locative)
    "अधिकांशलाई": "n",       # INFLECTIONAL (dative)
    "अधिकांशका": "n",        # INFLECTIONAL (plural genitive)
    "अधिकांशजसो": "n",       # INFLECTIONAL (approximative)
    "अधिकांशसँग": "n",       # INFLECTIONAL (comitative)
    # ---- सिंह family (spoken ng) ----
    # Type: LEXICAL_ROOT + INFLECTIONAL + COMPOUND + PROPER_NAME
    # Lexical exception (Pāṇinian metathesis, NOT from सम्-).
    # NOT Pancham-varna (ह is not क-वर्ग).
    # IMPORTANT: ंह -> ng is NOT a general rule. Only सिंह family.
    "सिंह": "ng",            # LEXICAL_ROOT
    "सिंहले": "ng",          # INFLECTIONAL (ergative)
    "सिंहको": "ng",          # INFLECTIONAL (genitive)
    "सिंहमा": "ng",          # INFLECTIONAL (locative)
    "सिंहबाट": "ng",         # INFLECTIONAL (ablative)
    "सिंहलाई": "ng",         # INFLECTIONAL (dative)
    "सिंहका": "ng",          # INFLECTIONAL (plural genitive)
    "सिंहसँग": "ng",         # INFLECTIONAL (comitative)
    "सिंहदरबार": "ng",       # COMPOUND (सिंह + दरबार, verified)
    "सिंहदरबारमा": "ng",     # COMPOUND + INFLECTIONAL
    "सिंहदरबारको": "ng",     # COMPOUND + INFLECTIONAL (genitive)
    "सिंहदरबारस्थित": "ng",  # COMPOUND + INFLECTIONAL (located at)
    "दानसिंह": "ng",         # COMPOUND (दान + सिंह, proper name)
    # ---- संज्ञा (spoken ng) ----
    # Type: LEXICAL_ROOT
    # Authoritative: sangya. Nasal = ng. NOT Pancham (ज्ञ is not च-वर्ग).
    # NOT a productive rule for ंज्ञ. Only this verified spoken form.
    # No family inheritance — one word is evidence for that word only.
    "संज्ञा": "ng",           # LEXICAL_ROOT (authoritative: sangya)
    # ---- 2026-09-10 post-revert rulings: assimilation-become-standard ----
    # User rulings after the S-rule revert (canonical m default STANDS;
    # these words' fast-speech assimilation IS their spoken standard).
    # Principle: the ROOT word carries the ruling; family forms inherit.
    # See RESEARCH_anusvara_avargiya_2026_09_10.txt section 8.
    # हिंसा family (root -> n; Hindi /hin.sa:/, universal "hinsa")
    "हिंसा": "n",             # LEXICAL_ROOT
    "हिंसाको": "n",           # INFLECTIONAL
    "हिंसामा": "n",           # INFLECTIONAL
    "हिंसात्मक": "n",         # DERIVATIONAL
    "हिंसाविरूद्ध": "n",      # COMPOUND (हिंसा + विरूद्ध)
    "अहिंसा": "n",            # DERIVATIONAL (अ- + हिंसा)
    "हिंस्रता": "n",          # DERIVATIONAL
    # Owner ruling 2026-12-04: all हिंसा -> hinsa (n). Gold हिंसात्मक = n.
    "हिंसक": "n",             # DERIVATIONAL
    "यौनहिंसा": "n",          # COMPOUND
    "हत्याहिंसा": "n",        # COMPOUND
    "महाहिंसा": "n",          # COMPOUND
    "घरेलुहिंसा": "n",        # COMPOUND
    "प्रतिहिंसा": "n",        # DERIVATIONAL
    # अंश-family extensions (root अंश -> n)
    "अंशी": "n",              # DERIVATIONAL
    "अंशदार": "n",            # COMPOUND
    "अंशभार": "n",            # COMPOUND
    "आंशिक": "n",             # DERIVATIONAL (अंश + इक)
    "आंशिकरूपमा": "n",        # DERIVATIONAL + INFLECTIONAL
    "महांश": "n",             # COMPOUND (महा + अंश)
    "अवांश": "n",             # COMPOUND (अव + अंश)
    # वंश-family extensions (root वंश -> n)
    "वंशज": "n",              # DERIVATIONAL
    "सूर्यवंशीले": "n",       # COMPOUND + INFLECTIONAL (सूर्यवंशी + ले)
    # संसार-family gap forms (root संसार -> n)
    "संसारसँग": "n",          # INFLECTIONAL (comitative)
    "संसारवाला": "n",         # COMPOUND (संसार + वाला)
    "संसारभरि": "n",          # INFLECTIONAL (संसार + भरि)
    "संसारभरिका": "n",        # INFLECTIONAL (plural genitive)
    # संस्था-family gap forms (root संस्था -> n)
    "संस्थासँग": "n",          # INFLECTIONAL (comitative, ँ spelling)
    "संस्थाहरूको": "n",       # INFLECTIONAL (plural genitive)
    "संस्थाबाट": "n",         # INFLECTIONAL (ablative)
    "संस्थामध्ये": "n",       # COMPOUND (संस्था + मध्ये)
    # संस्कृति family (user ruling: "sanskriti")
    "संस्कृत": "n",           # LEXICAL_ROOT
    "संस्कृति": "n",          # DERIVATIONAL
    "संस्कृतिको": "n",        # INFLECTIONAL
    "संस्कृतिमा": "n",        # INFLECTIONAL
    "सांस्कृतिक": "n",        # DERIVATIONAL (सां- variant spelling)
    # संस्कार (user ruling: ONLY संस्कार joins n — संसाधन/संस्करण/
    # संसर्ग/संसूचना/प्रसंस्करण deliberately stay m)
    "संस्कार": "n",           # LEXICAL_ROOT
    # ध्वंस family (user ruling n; matches sibling विध्वंश n)
    "ध्वंस": "n",             # LEXICAL_ROOT
    "ध्वंसात्मक": "n",        # DERIVATIONAL
    # सारांश family (stays m — ा+ं+श tatsama, user ruling 2026-09-10).
    # The long-matva ं->ँ rule below would nasalize ा+ं+श; सारांश is a
    # ruled-m tatsama (lexicon pins the bare form; these override pins
    # cover the inflections). Cf. अधिकांश/लाभांश n above.
    "सारांश": "m",           # LEXICAL_ROOT (lexicon-pinned; belt+braces)
    "सारांशको": "m",         # INFLECTIONAL (genitive)
    "सारांशका": "m",         # INFLECTIONAL (plural genitive)
    "सारांशमा": "m",         # INFLECTIONAL (locative)
    "सारांशले": "m",         # INFLECTIONAL (ergative)
    "सारांशलाई": "m",        # INFLECTIONAL (dative)
    # वाक्यांश: same ा+ं+श tatsama environment as सारांश — stays m
    # (conservative — no अंश n-propagation), protected from the
    # long-vowel ं->ँ rule below.
    "वाक्यांश": "m",          # LEXICAL_ROOT (वाक्य + अंश)
    # खोंच (user ruling 2026-09-10): ो+ं+च — real-ं word (khonch),
    # NOT a ँ-misspelling. Lexical pin; the ो+ं rule would nasalize.
    "खोंच": "n",              # LEXICAL_ROOT
    "खोंचमा": "n",            # INFLECTIONAL (locative)
    "खोंचको": "n",            # INFLECTIONAL (genitive)
    # सिंह-family extensions (root सिंह -> ng)
    "नैनसिंह": "ng",          # PROPER_NAME (नैन + सिंह, "Nain Singh")
    "सिंहदरवार": "ng",        # COMPOUND (व-spelling of सिंहदरबार, which is ng)
    # ---- 2026-09-15 word-final tatsama ं -> m (Gold) ----
    # एवं is a rule-path word (no lexicon row). स्वयं/स्वयंले are fixed at
    # their source instead — the stale स्वयं lexicon tokens were corrected to
    # `s w a y a m` (verified_lexicon.tsv), and स्वयंले composes from it — so
    # they are deliberately NOT duplicated here.
    "एवं": "m",               # LEXICAL_ROOT (evam)
}

# MEDIAL matching is SCOPED (owner ruling 2026-12-14): only a ruled stem that
# CONTAINS सिंह may donate its nasal from the middle of a word. Unscoped medial
# matching was tried first and rejected by the gate: it also re-decided
# संसार/संस्कार/संस्था/वंश inside compounds (70 unexpected corpus changes,
# unseen 87.85 -> 87.75, and frozen validated texts राजसंस्थासँग/शाहवंशीय broke
# m -> n). Scope keeps the owner ruling (290 सिंह words fixed) and leaves every
# other ं+ह / ं+स decision exactly as it was.
_MEDIAL_STEM_KEYS = frozenset(k for k in _ANUSVARA_LEXICAL_OVERRIDES
                              if "\u0938\u093f\u0902\u0939" in k)

# (The retroflex-nasal assimilation skip list that used to live here was
# removed 2026-09-14 together with the productive rule it exempted: nasal
# place is orthographic — न is always 'n', ण is always 'N' — so there is
# nothing left to skip. See the nasal-place note in segment().)

# Spoken schwa reduction: words where the naturally reduced spoken form
# (medial schwa deleted between consonants) is the preferred TTS target.
#
# Phase 2A (2026-09-14): खतरा, सपना and ममता were REMOVED. The authoritative
# Gold (user full-review 2026-09-11, schwa_master.tsv) marks BOTH schwa slots
# RETAINED for all three, and its IPA agrees:
#   खतरा  kh a t a r a:   kʰ ə t̪ ə r aː   [1][1]
#   सपना  s a p a n a:    s ə p ə n aː    [1][1]
#   ममता  m a m a t a:    m ə m ə t̪ aː   [1][1]
# The reduced forms were the engine's own preference, not the reviewed truth;
# the allowlist carried all three as "engine rule catch-up pending". With the
# override gone the general pipeline produces the retained form directly (no
# medial rule fires on these shapes).
#
# सोमबार STAYS: its Gold row is `s o m b a: r` with labels [0][0] - both
# schwas deleted - so the reduced form IS the reviewed pronunciation here.
# Format: word -> reduced tokens list
_SPOKEN_SCHWA_REDUCTION = {
    # सोमबार (native weekday ruling 2026-09-03): the ONE cluster-form weekday
    # (sombar) — आइतबार/मङ्गलबार/बुधबार/बिहीबार/शुक्रबार/शनिबार all retain
    # the host schwa (aitabar/mangalbar/budhabar/bihibar/sukrabar/sanibar)
    # and are produced by the general rule.
    "\u0938\u094B\u092E\u092C\u093E\u0930": ["s", "o", "m", "b", "a:", "r"],  # सोमबार: sombar
}
# Postpositions / derivational suffixes that trigger R7 join-schwa deletion
# when attached to a host stem (verified native: the JOIN schwa drops, the
# suffix keeps its own final अ). Longest-first for greedy matching. Both
# नुक्ता and plain-u forms are included (corpus uses हरु, not हरू).
#
# Unified suffix dictionary (Fix 4 of linguistic audit, 2026-07-24):
# replaces the previous split between _POSTPOSITIONS and the lex-side
# _TRAILING_DELETE_SUFFIXES ["दार"]. Each entry declares its class and
# whether the suffix's own final inherent /a/ is RETAINed at the boundary.
# All other Internally-consumed: R7 join-schwa deletion logic still uses
# the subset keys; nothing downstream references the old split list.
_SUFFIX_BEHAVIORS = {
    "पछि":     {"type": "postposition", "retain_schwa": True},
    "अघि":     {"type": "postposition", "retain_schwa": True},
    "भरि":     {"type": "postposition", "retain_schwa": True},
    "सम्म":    {"type": "postposition", "retain_schwa": True},
    "पहिले":   {"type": "postposition", "retain_schwa": True},
    "सँग":     {"type": "postposition", "retain_schwa": True},
    # सँगै (2026-09-07, comitative+emphatic): सँग + emphatic ै — SAME join
    # behavior as सँग (मलिकसँगै -> malik-sa~gai, the host's क closes; probe
    # verified मलिक drops=True). Standalone सँगै keeps sa~gai via its own
    # segment path; only the host-final schwa is affected.
    "सँगै":    {"type": "postposition", "retain_schwa": True},
    # सम्मै (2026-09-25, owner ruling): सम्म + emphatic ै — SAME join behavior as
    # सम्म. It was missing from this registry while "सम्म" was present, so the
    # splitter fell through to the shorter "मै" and took "…सम्" as the host
    # (नेपालसम्मै -> host नेपालसम्), false-flagging the whole -सम्मै family.
    # Registering the full suffix makes the host नेपाल (a real word), so the
    # INTERNAL_SCHWA heuristic no longer fires.
    "सम्मै":   {"type": "postposition", "retain_schwa": True},
    "बाट":     {"type": "postposition", "retain_schwa": True},
    "तिर":     {"type": "postposition", "retain_schwa": True},
    "पनि":     {"type": "postposition", "retain_schwa": True},
    "सित":     {"type": "postposition", "retain_schwa": True},
    # पटक/पल्ट are NOT postpositions: they are lexical counters / nouns
    # ("दुई पटक" = twice, "एक पल्ट" = once, "पहिलो पटक" = first time) and as
    # standalone/head tokens DELETE their final schwa like any native noun
    # (पटक -> patak, पल्ट -> palt), exactly parallel to फरक -> pharak.
    # पति is likewise NOT a postposition (taxonomy fix 2026-08-25): it is a
    # lexical/compound-forming element of lordship/headship (राष्ट्रपति,
    # सभापति, दलपति...) and lives in _COMPOUND_SUFFIXES below. Removing it
    # from this dict ends the POSTPOS_SHADOWS_COMPOUND conflict; phone
    # behavior for the compound family is pinned by tests.
    # Owner ruling 2026-12-04: साथै is a postposition — host + साथै
    # and delete the host-final schwa at the join.
    "साथै":    {"type": "postposition", "retain_schwa": False},
    "बिना":    {"type": "postposition", "retain_schwa": True},
    # विना (2026-09-03, routing-gap fix): free spelling variant of बिना
    # ("without") — SAME word, so it owns the SAME join behavior
    # (host-state preservation: रामविना = ra:m-bina:, identical to रामबिना).
    # Corpus protection: the only विना-final corpus words are the borrowed
    # names सविना/रविना/रुविना, whose single-consonant hosts keep their
    # inherent vowel via the _host_drops_at_join monosyllabic-host rule
    # (सविना -> sa-bina:, byte-stable).
    "विना":    {"type": "postposition", "retain_schwa": True},
    "पछाडि":   {"type": "postposition", "retain_schwa": True},
    "मा":      {"type": "postposition", "retain_schwa": True},
    "मै":      {"type": "postposition", "retain_schwa": True},
    "ले":      {"type": "postposition", "retain_schwa": True},
    "को":      {"type": "postposition", "retain_schwa": True},
    "का":      {"type": "postposition", "retain_schwa": True},
    "की":      {"type": "postposition", "retain_schwa": True},
    "लाई":     {"type": "postposition", "retain_schwa": True},
    "कै":      {"type": "postposition", "retain_schwa": True},
    "भित्र":   {"type": "postposition", "retain_schwa": True},
    "देखि":    {"type": "postposition", "retain_schwa": True},
    "तर्फ":    {"type": "postposition", "retain_schwa": True},
    "विरुद्ध": {"type": "postposition", "retain_schwa": True},
    # ---- compound-final suffix: DELETE on the HOST's final /a/ (R6.4) ----
    # Used in compounds like ठूलादार where the head's stem-final inherent
    # schwa is dropped at the join boundary, overriding the head's own U5
    # decision.
    "दार":     {"type": "compound-suffix", "retain_schwa": False},
    # ---- number-compound suffixes (R7 NUM): host ALWAYS drops ----
    "तीस":     {"type": "number-compound", "retain_schwa": False, "host_drop": True},
    "चालीस":   {"type": "number-compound", "retain_schwa": False, "host_drop": True},
    "पन्न":    {"type": "number-compound", "retain_schwa": False, "host_drop": True},
    "सट्ठी":   {"type": "number-compound", "retain_schwa": False, "host_drop": True},
    "हत्तर":   {"type": "number-compound", "retain_schwa": False, "host_drop": True},
}
_POSTPOSITIONS = [k for k, v in _SUFFIX_BEHAVIORS.items() if v["type"] == "postposition"]
_POSTPOS_SET = set(_POSTPOSITIONS)

# Noun-morphology suffixes (native authority 2026-08-09, Gemini review): case
# markers and postpositions that can ONLY attach to a noun / name, never to a
# verb. When a homograph host carries one of these, the suffix proves the noun
# reading -> the host's final consonant closes (बालेनले -> ba:len-le, not
# ba:lena-le). This is the general "suffix -> noun" rule, not a per-name list.
_NOUN_MARKING_SUFFIXES = (
    # case markers (विभक्ति)
    "ले", "लाई", "को", "का", "की", "कै", "मा", "बाट", "देखि",
    # postpositions (नामयोगी)
    "सँग", "सित", "तिर", "तर्फ", "भन्दा", "सम्म", "विना", "बाहेक",
    "मार्फत", "द्वारा", "जस्तो", "जस्तै", "झैँ", "सहित", "अनुसार",
    "विरुद्ध", "प्रति", "पश्चात्", "बमोजिम", "अनुसार",
    # particles / plural
    "हरू", "हरु", "नै", "मात्र", "पनि",
)
# Postpositions that may attach to a LETTER ACRONYM. Kept separate from the
# general noun list because only _letter_acronym_len consults it: an acronym
# stem must stay atomic, so these must be stripped and the acronym re-tested
# instead of letting the whole surface re-parse as ordinary syllables
# (एमबीपीएसलगायत -> e m b i p i e s l a g a: y a t, not ...m a b i...).
# 2026-12-08: लगायत, समेत, रहित, बिना, माथि, साथ, जन्य were the attested
# gaps; सहित/तर्फ/प्रति/सँग/बाट/लाई/ले/को/मा/हरू already worked.
_ACRONYM_ATTACH_SUFFIXES = _NOUN_MARKING_SUFFIXES + (
    "लगायत", "समेत", "रहित", "बिना", "माथि", "साथ", "जन्य",
)
# Verb-stem homographs that would otherwise retain their final schwa (because
# their standalone reading is a verb) but must close when carrying a noun
# suffix. These are the 'did X' vs 'X-noun' collisions: बालेन, सुन, खेल, दिन,
# मान, जित, बस, सार, etc. We match against the verified verb stems so the
# override is principled, not an arbitrary name list.
from .context_clr import VERIFIED_VERB_STEMS as _VVS
_VERB_STEM_HOMOGRAPHS = set(_VVS)
# Alias for the नेर participle guard in _find_relational_boundary (same set).
_VS = _VVS

_COMPOUND_DELETE_SUFFIXES = {k for k, v in _SUFFIX_BEHAVIORS.items()
                             if v["type"] == "compound-suffix"}
_NUM_COMPOUND_SUFFIXES = {k for k, v in _SUFFIX_BEHAVIORS.items()
                          if v["type"] == "number-compound"}

# General compound suffixes: common second elements of Nepali compounds
# that trigger R7-style medial schwa deletion on the preceding stem.
# (e.g. राज-मार्ग, समाज-वाद, भग-वान). These are NOT postpositions; they
# are content words that commonly appear as second elements in compounds.
# The set is curated to common patterns and may be extended as needed.
_COMPOUND_SUFFIXES = {
    "मार्ग", "कुमार", "वाद", "वान", "पति", "दर्शन",
    "बहादुर", "कहानी", "वती", "धर्म", "भक्ति",
    "हरु", "हरू", "हरुले", "हरुमा", "कर्मी", "साधारण",
    # Batch 20 (owner directive 2026-09-26, Fix E): the plural-genitive and
    # plural-dative inflections were missing while हरु/हरू/हरुले/हरुमा were
    # already present, so a plural-genitive join (स्रोताहरूको, उनीहरूको,
    # उहाँहरुलाई) could not peel in one pass and fell back to a shallow split.
    "हरुको", "हरूको", "हरुलाई",
    "काज", "घडेरी", "भोलि", "बाहेक",
    "जस्तै", "वाला", "आदि",
    # जस्ता (native review 2026-08-09): "like/such-as" suffix — the plural form
    # of जस्तै (चीनजस्ता -> ci:n-jasta:, नेपालजस्ता -> nepa:l-jasta:). The
    # host's final consonant closes before the ज onset (रामजस्तै -> ra:m-jastai).
    "जस्ता",
    # जस्तो (native ruling 2026-09-03): the "like" postposition behaves as a
    # CLUSTER join — the host's final consonant closes before the ज onset
    # (चीनजस्तो -> ci:n-jasto, एलजस्तो -> el-jasto, पहाडजस्तो -> paha:D-jasto).
    # Supersedes the earlier schwa-resurrect reading of the पहाडजस्तो
    # validated pin. Standalone जस्तो keeps its C6 DELETE (jasto).
    "जस्तो",
    # Gemini review #2 (2026-08-07): extend the curated compound-second-element
    # set so the host's final /a/ deletes at the join (fluent norm, parallel to
    # the already-handled postpositions). These are content-word second elements
    # of common Nepali compounds:
    #   मन्त्री  (अर्थमन्त्री -> arthmantri:, पर्यटनमन्त्री -> paryatanmantri:)
    #   स्तर    (प्रदेशस्तरमा -> pradesstarma:, केन्द्रीयस्तर -> kendriyastar)
    #   विपरीत  (कानुनविपरीत -> kananviparit, आदेशविपरीत -> adesviparit)
    #   पत्र    (राजपत्र -> rajpatra, अनुज्ञापत्र -> anugyapatra) — also fixes the
    #            ज-schwa inside राजपत्रमा (liquid र still retains per design).
    "मन्त्री", "स्तर", "विपरीत", "पत्र",    # Module 2 (G2P overhaul, 2026-08-02): compound/place-name second elements
    # that trigger host-final syncope (the host's final consonant drops its
    # /a/ at the join): विराट+नगर, भरत+पुर, वीर+गन्ज, कम+जोर, मुलुक+मध्ये,
    # युनिट+भन्दा. The बर्दघाट negative control (र्द conjunct host) is
    # unaffected because _host_drops_at_join rejects a virama-backed join.
    "नगर", "पुर", "गन्ज", "जोर", "मध्ये", "भन्दा",
    # 2026-09-20 (owner place-name audit): spelling variants of the -गन्ज
    # place suffix (palatal गञ्ज / anusvara गंज) and the -गढी variant -गढ.
    # These drop the host's final schwa exactly like गन्ज/गढी
    # (नेपालगञ्ज -> n e p a: l g a n j, चितवनगढ -> c i t a b a n g a Dh).
    "गञ्ज", "गंज", "गढ",
    # स्थित — "situated in X" (owner ruling 2026-11-06: "ललित पुर स्थित,
    #   three words are joined together"). Registered here so the compound
    #   suffix loop PEELS the guest and re-derives the HOST from its standalone
    #   reading (F-1): ललितपुर = l a l i t p u r ⇒ ललितपुरस्थित =
    #   l a l i t p u r s th i t, not *l a l i t a p u r s th i t.
    #   ⚠ THIS SUFFIX IS HOST-GUARDED in the compound loop below: it fires only
    #   when the host is an ATTESTED STANDALONE word. A blanket registration
    #   breaks four Gold rows whose "host" is a bound Sanskrit prefix —
    #   उपस्थित (u p a s th i t), अनुपस्थित, व्यवस्थित, अव्यवस्थित — none of
    #   उप/अनुप/व्यव/अव्यव is in standalone_words.tsv. Same class as the
    #   excluded स्थिति (see the 2026-08-09 note above).
    "स्थित",
    # मूलक (native review 2026-08-09): the productive "-oriented/-based" second
    # element (उत्पादनमूलक -> utpa:danmu:lak, विकासमूलक -> bika:smu:lak,
    # सेवामूलक -> seba:mu:lak). The host's final consonant closes as a coda at
    # the join, so उत्पादन's न drops its /a/ before the म onset.
    "मूलक",
    # रहित "without X" (owner approval 2026-12-05): productive privative
    # second element. Registering it here makes the loop PEEL the host and
    # re-derive BOTH readings standalone (F-1), so रहित keeps its own
    # `r a h i t` instead of losing the र schwa at the join:
    #   पानीरहित   p a: n i r a h i t   (was *p a: n i r h i t)
    #   धुलोरहित  dh u l o r a h i t   (was *dh u l o r h i t)
    #   प्रदूषणरहित p r a d u s a N r a h i t
    # Gold has zero contradictions (0 Gold words end in रहित); 44 existing
    # lexicon rows pinned the same `... r a h i t` target and can be pruned
    # later once the rule is proven in production.
    "रहित",
    # पार्क (native ruling 2026-09-03, buspark): English "park" as a compound
    # second element is cluster-faithful — the host's final consonant closes
    # before the प onset (बसपार्क -> bas-pa:rk, राष्ट्रिय पार्क family).
    # Standalone पार्क stays C5 foreign (pa:rk).
    "पार्क",
    # Module 7 (2026-08-02): postposition-like second elements that trigger the
    # same R7 host-final syncope as भन्दा/मध्ये: माथि (on/above: इरानमाथि ->
    # ira:nmathi, राममाथि -> ra:mmathi) and लगायत (including: पाकिस्तानलगायत
    # -> pa:kista:nlaga:yat). Kept OUT of _SUFFIX_BEHAVIORS/postpositions so the
    # STANDALONE forms keep their C6 DELETE (लगायत -> laga:yat, not laga:yata);
    # only the joined host-final /a/ is dropped.
    "माथि", "लगायत",
    # जात/जाति (native review 2026-08-15): reduplicative compound second
    # elements (जात+जाति+हरू -> jaat-jaati-haru: the host's final त closes
    # before ज). Zero words in the Setopati corpus end in जात/जाति.
    "जात", "जाति",
    # बीच (native review 2026-08-09): "between/among" postposition-like second
    # element (इरानबीच -> ira:n-bi:c, नेपालबीच -> nepa:l-bi:c, दुईबीच). The
    # host's final consonant closes as a coda before the ब onset — parallel to
    # माथि/भन्दा/जस्तै.
    "बीच",
    # धनी / मैत्री (native ruling 2026-09-19, Torture Test, fix #4): content-word
    # second elements driving host-final syncope in heavy compounds
    # (सेयरधनी -> seyar-dhani, वातावरणमैत्री -> ba:tabaran-maitri). Standalone
    # forms are unaffected (the len guard requires a non-empty host).
    "धनी", "मैत्री",
    # Gemini review #3 (2026-08-07): ता is the abstract-noun suffix and ALWAYS
    # retains its own final /a/ (native rule: "ता always retained, in any
    # position"). Treating it as a derivational compound suffix lets the HOST
    # drop its stem-final schwa before ता (वैधानिक -> baidanik, so
    # वैधानिकता -> baidanikta, वैधानिकतासमेत -> baidaniktasamet).
    #
    # CORRECTION (2026-09-15, owner ruling + full-Gold measurement). The
    # original note here claimed "the host-drop is forced for polysyllabic
    # hosts; monosyllabic hosts like पता keep their /a/". That prose is
    # WRONG and misleading — it describes a syllable-count rule that the
    # code does not implement and that scores only 22/47 against Gold.
    # The actual mechanism is _host_drops_at_join (rules.py), whose
    # decisive test is `if _host_final_live(host): return False` — i.e.
    # the host keeps its join schwa exactly when it keeps that schwa
    # STANDALONE. That is the owner's stated rule ("वीर itself doesn't
    # retain its last schwa; सतर्क retains it, satarka + ta = satarkata —
    # so ता is following the main root word"), and it scores 44/47 on the
    # 47 Gold -ता words whose host is also a Gold word (the syllable-count
    # reading scores 22/47). The engine already follows the owner's rule:
    # it is correct on 45/47 (वीरता is covered by a LEX-SCHWA override).
    # The only 3 Gold rows that break the rule are एकता, जनता and वीरता —
    # hosts dead-final standalone (एक/जन/वीर) but schwa-retaining before
    # ता. Do NOT "fix" these by a rule change; they are lexical exceptions.
    "ता",
    # समेत ("along with", a postposition-like enclitic) so that a ता-host
    # embedded before it recurses correctly (वैधानिकतासमेत -> baidaniktasamet:
    # the loop strips समेत, then detects the ता boundary and drops वैधानिक's
    # final schwa). Without this, वैधानिकतासमेत leaves the क's /a/ intact.
    "समेत",
    # प्रिय (native review 2026-08-08): "dear/beloved" as a compound second
    # element (लोकप्रिय, जनप्रिय, देवप्रिय). The HOST's final schwa drops at
    # the join iff the host is dead-final standalone (लोक -> lok, so
    # लोकप्रिय -> lokpriya, लोकप्रियता -> lokpriyata); live-final hosts
    # (सर्व, कर्ण, सुख) keep their peak (सर्वप्रिय -> sarvapriya).
    "प्रिय",
    # रत (native review 2026-08-08): the "engaged in" / "devoted to" suffix —
    # अध्ययनरत -> adhyayanrat, कार्यरत -> kaaryarat, सेवारत -> sevaarat. The
    # HOST's final schwa drops at the join (the host-final consonant closes
    # before the र onset). Genuine nouns with रत as a whole root (कसरत ->
    # kasrat) get the same drop, which is correct for the Arabic loan too.
    # True Tatsama roots where रत is part of the stem are excluded by
    # _RAT_NOT_COMPOUND below (अनवरत -> anavarat keeps its schwas).
    "रत",
    # ---- प्रत्यय / compound second-elements added in ONE batch (native review
    #      2026-08-09). Each was empirically validated against the full test
    #      corpus: every word ending in the suffix that changes does so
    #      CORRECTLY (host is a dead-final standalone stem, so R7 drops the join
    #      schwa). Suffixes that caused FALSE syncope were excluded (e.g. स्थिति
    #      breaks उपस्थिति -> upsthitī; नाफा breaks गैरनाफामूलक).
    # कर्ता "doer/agent" (शोधकर्ता -> shodhkarta, प्रयोगकर्ता -> prayogkarta,
    #   विकासकर्ता -> bika:skarta, निर्यातकर्ता -> nirya:tkarta, खोजकर्ताले ->
    #   khojkartale): the host's final consonant closes before the क onset.
    "कर्ता",
    # धानी (native review 2026-08-09): "seat/capital" compound second element
    # (राजधानी -> ra:j-dha:n i:, राजधानीको -> ra:j-dha:n i:ko). The host's
    # final consonant closes as a coda before the ध onset — parallel to काज/
    # नीति/सभा. Native-validated: ज closes (rāj-dhānī), NOT rājā-dhānī.
    "धानी",
    # सेवा (native review 2026-08-09): "service" compound second element
    # (लोकसेवा -> lok-seba:, समाजसेवा -> sama:j-seba:, श्रमसेवा, स्वास्थ्यसेवा).
    # Host-final consonant closes before the स onset (लोक's क, समाज's ज).
    "सेवा",
    # स्रोत (native review 2026-08-09): "source" compound second element
    # (जलस्रोत -> jalsrot, ऊर्जास्रोत, आयस्रोत). Host-final consonant closes
    # (जल's ल). 
    "स्रोत",
    # बजार (native review 2026-08-09): "market" compound second element
    # (सेयरबजार -> seyar-baja:r, पूँजीबजार, श्रमबजार). Host-final consonant
    # closes (सेयर's र).
    "बजार",
    # वादी "-ist/-ite" (समाजवादी -> sama:jbadi:, मधेसवादी -> madhesbadi:;
    #   राष्ट्रवादी -> raaSTrabadi:, whose conjunct राष्ट्र correctly keeps its
    #   own peak and only the join closes). Fires AFTER the वाद/वादी root
    #   exclusion so अपवाद/संवाद family stay intact.
    "वादी",
    # नीति "policy" (राजनीति -> ra:jniti:, रणनीति -> raNniti:, भूराजनीति ->
    #   bhu:ra:jniti:): the host's final consonant closes before the न onset.
    "नीति",
    # सभा "assembly/council" (लोकसभा -> loksabha:): लोक's क closes before स.
    "सभा",
    # संस्था "institution" (राजसंस्था -> ra:jsanstha:): राज's ज closes before स.
    "संस्था",
    # खर्च "expense" (घरखर्च -> gharkharca): घर's र closes before ख.
    "खर्च",
    # जनक "-producing/-causing" (रोगजनक -> rogjanak, संक्रमणजनक -> saNkramaNjanak,
    #   सूचनाजनक -> su:canajanak): the host's final consonant closes before the
    #   ज onset — parallel to मूलक (उत्पादनमूलक -> utpa:danmu:lak).
    "जनक",
    # Module 9 (2026-08-09, native review): English loanword compound second
    # elements whose HOST-final consonant closes at the join (software/hardware
    # style compounds): सफ्टवेयर (सफ्ट+वेयर "soft-ware") -> saphT-berar (the
    # ट closes), हार्डवेयर -> ha:rD-berar (ड closes), पासवर्ड (पास+वर्ड
    # "pass-word") -> pa:s-varD (स closes). The वेयर/वर्ड elements are
    # orthographically transparent English loans and are curated here exactly
    # like the native compound second elements above.
    "वेयर", "वर्ड",
    # ठगबाज (ठग+बाज "thag-baaj"): native noun+बाज compound — the host ठग's
    # final ग closes before the ब onset (Thag-ba:j, not Thaga-ba:j).
    "बाज",
    # Native noun+noun compounds (2026-08-09 review): the FIRST member's final
    # consonant closes at the join:
    #   चिनजान  (चिन+जान "chin-jaan") — न closes before ज
    #   कुटपिट  (कुट+पिट "kut-pit")  — ट closes before प
    #   दुकानदार (दुकान+दार "du-kaan-daar") — न closes before द
    #   जवाफदार (जवाफ+दार "ja-waaf-daar") — फ closes before द
    "जान", "पिट", "दार",
    # ---- native review 2026-08-12 (verified-w-stem compound continuations) --
    # These second elements must close the host-final consonant at the join so
    # the verified /w/ stem keeps its standalone shape in a compound:
    #   श्रवणशक्ति      -> shravan shakti (ण closes; no "shravana shakti")
    #   नेवारक्षत्रीहरू -> newaar kshatri (र closes; no "newaara kshatri")
    #   भगवानचन्द्र     -> bhagwan chandra (न closes; no "bhagwana chandra")
    #   नवलपरासी       -> nawal parasi (ल closes; no "nawala parasi")
    "शक्ति", "क्षत्री", "चन्द्र", "परासी",
    # ---- F2 curated compound second elements (native rulings 2026-09-04) --
    # Each closes the host-final consonant at the join (Gold-verified in
    # gold.tsv; corpus blast radius scanned against Setopati):
    #   खोर  (हाडखोर -> ha:D-khor, गोताखोर, सुदखोर...)   93 tokens
    #   घोर  (घनघोर -> ghan-ghor; अघोर is a single root,  8 tokens
    #         protected by the monosyllabic/vowel-host guards)
    #   फल  (छलफल -> chal-phal, योगफल, क्षेत्रफल...;      9029 tokens
    #         सफल/असफल/विफल/प्रतिफल are single Tatsama
    #         roots — host vowel/matra guards keep them intact)
    #   स्थल (विमानस्थल -> bima:n-sthal, जलस्थल, घटनास्थल) 1572 tokens
    #   थाप (हानथाप -> ha:n-tha:p)                           7 tokens
    #   छेक (थुनछेक -> thun-chek)                            80 tokens
    #   गढी (धनगढी -> dhan-gaDhi (native ruling 2026-09-04),
    #         गमगढी -> gam-gaDhi, अमरगढी, रसुवागढी...)    1322 tokens
    #   भग  (लगभग -> lag-bhag)                              262 tokens
    #   चर्या (दिनचर्या -> din-carya:)                        19 tokens
    #   धुप (दौडधुप -> DauD-dhup)                             28 tokens
    #   तीर्थ (राजतीर्थ -> ra:j-ti:rtha, मातातीर्थ)           41 tokens
    #   वृक्ष (राजवृक्ष -> ra:j-brikSa)                       11 tokens
    #   शील (विवेकशील -> bibek-shi:l, क्रियाशील,         1176 tokens
    #         संवेदनशील, प्रगतिशील...; सुशील is a single
    #         name root, protected by the host guards)
    #   पर्छ (भरपर्छ -> bhar-parcha, मनपर्छ...)             1355 tokens
    #   हरा (बेलहरा -> bel-hara:)                             686 tokens
    #   राज (पदमराज -> padam-ra:j, गहतराज, देवराज,         6345 tokens
    #         खगराज...; युवराज is EXCLUDED — user prefers
    #         yuba-raj (युव keeps its vowel); दराज is a
    #         single root protected by the host guards)
    #   गायक (पपगायक -> pap-ga:yak, लोकगायक)                 26 tokens
    #   गार्ड (रेडगार्ड -> reD-ga:rD, सुरक्षागार्ड)          55 tokens
    #   जसो (दिनजसो -> din-jaso, धेरैजसो, सबैजसो...)        325 tokens
    #   गरी (खासगरी -> kha:s-gari, यसैगरी, त्यसैगरी,           18479 tokens
    #         यस्तैगरी, त्यस्तैगरी, विशेषगरी, खासगरी...;
    #         native ruling 2026-09-04: khas-ga-ri, NOT khaasa-ga-ri.
    #         गरीएको/गरीरहेको/गरीने/गरीब/गरीबी/गरीन्छ are गर्+ा inflections
    #         of गर्नु (participle suffix -िएको), NOT गरी compounds — the
    #         host guards keep them: गरीएको host गरी is a single verbal
    #         stem, and the गरी-final corpus words with verbal hosts
    #         (हुनेगरी, गर्नेगरी, बस्नेगरी = गर् + ई gerund) are excluded
    #         via _GARI_VERB_HOSTS check — hosts ending in े/ै gerund
    #         matra are गर्नु-inflections and keep their shape.
    #         महानगरीय/नगरी/नागरीक/महासागरीय are नगर/सागर derivatives
    #         with गरी as part of the root — protected because their
    #         hosts (महान, न, नाग, महासाग) are not real compound hosts
    #         under the monosyllabic-host guard, EXCEPT महानगरीय/
    #         महासागरीय whose गरी-derivative गरीय/सागरीय is adjectival
    #         -iya:, handled by नगरी/सागरी not being in this set.
    #         Actually: नगरी/नागरीक/महानगरीय contain गरी as suffix-like
    #         ending but are city adjectives (नगर्+ईय) — गरी is not their
    #         final string after canonicalization: they end in रीय/रीक.
    # NOT added (Gold/data conflicts): मान (तापमान closes but सरसामान
    #   keeps — सर+सामान coordination), दत्त (केशवदत्त drops but निमदत्त
    #   keeps), तन्त्र (गणतन्त्र
    #   keeps internal schwa — already correct), बद्ध (आबद्ध/सम्बद्ध keep —
    #   already correct).
    "खोर", "घोर", "फल", "स्थल", "थाप", "छेक", "गढी", "भग",
    "चर्या", "धुप", "तीर्थ", "वृक्ष", "शील", "पर्छ", "हरा",
    "राज", "गायक", "गार्ड", "जसो", "गरी",
    # शेर/सेन (native ruling 2026-09-04): name second elements where BOTH
    # the host closes AND the element's own final schwa deletes —
    # शमशेर = sham-sher (NOT shama-shera), भीमसेन = bhi:m-sen (NOT
    # bhi:ma-sena), तानसेन = ta:n-sen, चित्रसेन, मंगलसेन. These need the
    # special _COMPOUND_FINAL_DELETE set below: standalone शेर/सेन RETAIN
    # their final schwa (era/ena reading via C2/C2b), but as a compound's
    # second element they close.
    "शेर", "सेन",
    # 2026-09-07 C1 compound review (Gold-verified, corpus blast radius clean):
    #   पश्चिम  (सुदूरपश्चिम -> sudu:r-pashcim; उत्तरपश्चिम/दक्षिणपश्चिम/
    #            रुकुमपश्चिम/नवलपरासीपश्चिम family — सुदूर drops, पूर्व/
    #            मध्य hosts are virama-backed and keep via the join guard)
    #   मनी    (अनारमनी -> ana:r-mani:; name second element. कन्थमनी/थुमनी/
    #            यज्ञमनी monosyllabic/virama hosts keep via host guards)
    # NOT added: प्रसाद (धनप्रसाद Gold dhan-prasa:d closes धन, but validated
    #   pins मनोहरप्रसाद manohara-prasa:d and होमप्रसाद homa-prasa:d KEEP the
    #   host schwa — gold-contradictory family, stays lexicon-pinned) and
    #   मान (तापमान Gold closes, अपमानकै/रूपमा retain — same conflict).
    "पश्चिम", "मनी",
    # ---- 2026-09-15 measured batch (rule-path allowlist review) ------------
    # Each suffix was added and the WHOLE authoritative Gold re-measured:
    # net +24 fixed / 0 broken (3398 -> 3422 / 3566). All are productive or
    # common compound second elements whose host closes at the join.
    # NOTE: प्रसाद supersedes the stale "NOT added" note above — the current
    # Gold DROPS the host in होमप्रसाद/मीनप्रसाद (hom-prasa:d). मान stays
    # excluded (still Gold-contradictory: तापमान closes but अपमान retains).
    # NOTE: प्रसाद and नीतिक are NOT added — their families are genuinely
    # inconsistent (Gold drops होमप्रसाद/राजनीतिक but validated pins retain
    # मनोहरप्रसाद/रणनीतिक), so a blanket suffix over-fires. Those words stay
    # lexicon-pinned / allowlisted instead.
    #   मुखी (परिणाममुखी, वितरणमुखी)     शाला (प्रयोगशाला, वधशाला)
    #   गारी (रोजगारी, बेरोजगारी)        तान्त्रिक (लोकतान्त्रिक)
    #   बद्ध (चरणबद्ध)                   बन्धन (गठबन्धन)
    #   वार्ता (भेटवार्ता)  घाट (भेटघाट)  भेद (मतभेद)  गर्जन (मेघगर्जन)
    #   पसार (ओसारपसार)    कुटा (धनकुटा)  भूषा (वेशभूषा)  पाट (लुटपाट)
    #   फोड (तोडफोड)       माफी (आममाफी)
    # NOT added: गार alone — रोजगार drops (roj-ga:r) but कामगार/मददगार
    # RETAIN (kaamagaar, per the Perso-Arabic loan-suffix rule), so the family
    # is gold/OOV-contradictory; रोजगार stays lexicon-pinned instead.
    "मुखी", "शाला", "गारी", "तान्त्रिक", "बद्ध",
    "बन्धन", "वार्ता", "घाट", "भेद", "गर्जन", "पसार",
    "कुटा", "भूषा", "पाट", "फोड", "माफी",
    # ---- 2026-09-15 WS-C batch 2 (tools/propose_rule.py screened) ----------
    # Gold +7 / broke 0 / OOV PASS:
    #   दारी (इमानदारी, फौजदारी)  काल (वर्तमानकाल)  यापन (जीवनयापन)
    #   व्यापी (देशव्यापी)         ग्राही (लाभग्राही)  बाबु (नवीनबाबु)
    "दारी", "काल", "यापन", "व्यापी", "ग्राही", "बाबु",
    # ---- 2026-09-15 WS-C owner-ruled families (decision 2) ------------------
    # Owner ruling: uniform structural rule (host DROPS) + a hardcoded
    # RETAIN whitelist for the entrenched lexicalized forms
    # (_COMPOUND_RETAIN_WORDS below).
    #   -कारी  (कल्याणकारी ...); retain: कार्यकारी; force-drop: तरकारी
    #   -नीतिक (कूटनीतिक, राजनीतिक); retain: रणनीतिक
    #   -प्रसाद (होमप्रसाद, मीनप्रसाद); retain: मनोहरप्रसाद
    #   -मान   (गणेशमान, प्रकाशमान); retain: the noun-मान whitelist
    "कारी", "नीतिक", "प्रसाद", "मान",
    # ---- 2026-09-15 exhaustive morphology audit (Phase 1) ------------------
    # Case marker / postpositions that were declared in _MORPH_POSTPOSITIONS /
    # _NOUN_MARKING_SUFFIXES but NOT in any JOIN registry, so an OOV dead-final
    # host failed to close before them (पुस्तकद्वारा -> *pustak-a-dwa:ra:).
    # Adding them here closes the host (screened: 0 Gold change, OOV PASS):
    "द्वारा",    # तृतीया instrumental case marker
    "बमोजिम",    # "according to" (बमोजिम)
    "मार्फत",    # "through/via" (मार्फत)
    "झैँ",       # "like" (झैँ)
    # ---- 2026-09-30 owner IPA review (X-सम्बन्धी family) ---------------------
    # सम्बन्धी ("relating to") is a productive compound second element whose
    # join was ONLY covered by the general decomposable-join rule (GDJ), which
    # requires BOTH sides to be attested Gold words. That left every X-सम्बन्धी
    # whose host is a LOAN (or any OOV stem) with the host-final schwa
    # RESURRECTED at the join:
    #   सर्भेयरसम्बन्धी -> *s a r bh e y a r a s a m b a n dh i
    #                      (must be s a r bh e y a r s a m b a n dh i)
    # The authoritative Gold DELETES the host-final schwa at this join
    # (उद्योगसम्बन्धी u d y o g s..., बजेटसम्बन्धी b a j e T s...,
    # विस्फोटसम्बन्धी b i s ph o T s..., निर्माणसम्बन्धी n i r m a: N s...,
    # ग्याजेटसम्बन्धी g y a: j e T s..., महाधिवेशनसम्बन्धी ... b e s a n s...;
    # see the Phase-2A note at _JOIN_TATSA_LINKING_GUESTS). Registering सम्बन्धी
    # here routes EVERY X-सम्बन्धी through the compound-suffix loop, which
    # applies the same _host_drops_at_join formula as GDJ — so Gold words are
    # unchanged (their hosts are dead-final -> already dropped) while OOV/loan
    # hosts now close correctly. Live-final hosts (विषयसम्बन्धी,
    # व्यवसायसम्बन्धी) still RETAIN via _host_final_live, matching the engine's
    # pre-existing output. Screened: Gold 3566/3566, 0 diffs on the 29,910-
    # output behaviour baseline.
    "सम्बन्धी",
    # ---- 2026-12-17 owner ruling (-हीन/-विहीन, रत्न, -देव) -----------------
    # Suffix does not change the pronunciation of the host word while joining
    # (host-preserving): register these productive compound second elements so
    # the host-final /a/ deletes at the join, matching the owner examples:
    #   सहयोगहीन -> s a h a y o g h i n
    #   सेनरत्न -> s e n r a t n a, सेनरत्नले -> s e n r a t n a l e
    #   राजदूतविहीन -> r a: j d u t b i h i n
    "हीन", "विहीन", "रत्न", "देव",
    # ---- 2026-12-17 long-token compound segmenter fix ----------------------
    # Productive second elements of long place/name/honorific compounds whose
    # join was missed by the segmenter (screened: 0 Gold changes, 0 lexicon
    # conflicts; matches Silver on धाम/वर्थ/जी families):
    #   जनकपुरधाम -> j a n a k p u r dh a: m
    #   नेटवर्थ -> n e T b a r th a
    #   राजदुतज्युहरु -> r a: j d u t j y u h a r u
    #   मदनज्यु -> m a d a n j y u
    # (जी is deliberately NOT registered: Gold सहजीकर्ता retains सहज /a/
    #  = s a h a j i k a r t a:, so a blanket -जी join would regress Gold.)
    "धाम", "वर्थ", "दुत", "ज्यू", "ज्यु",
    # ---- 2026-12-17 autonomous round 20261217_164216 ----------------------
    # Let `_remaining` peel the guest and re-derive the host's standalone
    # reading (same F-1 lever as स्थित/सम्बन्धी). Measured over Gold + GE +
    # verified lexicon + batch baseline + round queue: every suffix below has
    # ZERO Gold/GE/lexicon contradictions; direct queue improvements are
    # documented in audit/loop/LEDGER.md.
    #   बिच     (variant of बीच; already registered above; नेदरल्याण्ड्सबिचको
    #            is a single host-preservation exception pinned in lexicon)
    #   सरह, सापेक्ष, कल्याण, सहित, ध्वज, मार्फत्, तरंग, साम्यवाद,
    #   विध्वंसक, धक्का, बार्ता, बिपरीत (variant of विपरीत), गुठी,
    #   लङ, माण्डु, पुल, फाम, बादु, कामायण, बोरो, ड्रिक, जिरोलिंक,
    #   ब्लूएच, डाउन्स
    # (चन्द is deliberately NOT registered: it breaks दशरथचन्द/लालचन्द/
    #  दीपचन्द whose hosts retain their own final /a/; तारा breaks
    #  महतारा/शुभतारा/हरिततारा; युक्त breaks Gold उपयुक्त and matra-final
    #  hosts; जंग is mixed in Silver/GE. Those words are lexicon-pinned.)
    "बिच", "सरह", "सापेक्ष", "कल्याण", "सहित", "ध्वज", "मार्फत्",
    "तरंग", "साम्यवाद", "विध्वंसक", "धक्का", "बार्ता", "बिपरीत",
    "गुठी", "लङ", "माण्डु", "पुल", "फाम", "बादु", "कामायण", "बोरो",
    "ड्रिक", "जिरोलिंक", "ब्लूएच", "डाउन्स",
    # यता ("since") is HOST-GUARDED in the compound loop: only an attested
    # standalone host may shed its join schwa. This excludes abstract nouns
    # ending -यता (लोकप्रियता, नाटकीयता, सहयता -> host slice is not a word).
    "यता",
    # ---- 2026-12-17 autonomous round 20261217_184220 ----------------------
    # Measured over Gold + GE + verified lexicon with zero contradictions;
    # queue improvements are recorded in audit/loop/LEDGER.md. देवी is
    # guarded to consonant-final hosts below (GE धनकीदेवी retains its host
    # vowel). चौकी relies on the postposition-loop guard that keeps की from
    # stealing चौकी (जाँचचौकी -> j a:~ c c au k i).
    "नाथ", "दिल", "सिंघे", "फर्म", "स्टेट", "गद्दी", "मन्थन", "शमन",
    "स्तोत्र", "स्वीकृत", "हकप्रद", "सडक", "हाइड्रो", "फोटो", "स्टिक",
    "बोली", "माथी", "मुखि", "धारक", "रूपी", "कोरुवा", "कम्बली", "देवी",
    "चौकी", "हुँदा",
    # ---- 2026-12-17 autonomous round 20261217_224242 ----------------------
    # Measured over Gold + GE + verified lexicon: zero contradictions.
    # सिटी (pet city / city compounds), बलि (मानवबलि, नरबलि), कटान
    # (रुखकटान, वनकटान) and बेंसी (धादिङबेंसीका via suffix then का).
    # Blanket बापत/सम्बन्धि/संगै/प्रतिको entries were rejected after
    # screening (locked GE/Silver KEEP conflicts); those queue words are
    # pinned individually in audit/loop/AUTO_FIX_20261217_224242_targets.tsv.
    "सिटी", "बलि", "कटान", "बेंसी",
    # ---- 2026-12-18 autonomous round 20261218_004217 ----------------------
    # Measured over Gold + GE + verified lexicon: zero contradictions.
    # तलासी fixes खानतलासीदेखि and the खानतलासी/खोजतलासी compound class
    # (host खान drops its join schwa: kh a: n t a l a: s i ...).
    # Blanket कालिका/खालका/कारक/स्वरुप/बोध entries did not fire or conflicted
    # with Silver/GE; those queue words are pinned individually in
    # audit/loop/AUTO_FIX_20261218_004217_targets.tsv.
    "तलासी",
}

# ---- English-loan compound second elements ----------------------------------
# 2026-10-02 owner ruling (X-इन्जिनियर family). इन्जिनियर ("engineer", English
# loan) is a productive compound second element. Its join was ONLY covered by
# the general decomposable-join rule (GDJ) -- which registers a SINGLE join and
# is gated by `not join_idxs`. Consequence: the STANDALONE सबइन्जिनियर dropped
# the host schwa correctly (GDJ splits सब+इन्जिनियर), but the moment a
# postposition attached, the postposition's own join was registered FIRST, GDJ
# was gated out, and the inner सब|इन्जिनियर boundary was lost -- the host-final
# /a/ was resurrected:
#   सबइन्जिनियर      -> s a b i n j i n i y a r          (correct)
#   सबइन्जिनियरमा    -> *s a b a i n j i n i y a r m a:  (wrong)
#   सबइन्जिनियरको    -> *s a b a i n j i n i y a r k o   (wrong)
# Owner ruling: "loan words don't retain schwa -- it gets the transliterated
# form", so every inflected form must drop it too. Registering इन्जिनियर here
# routes EVERY X-इन्जिनियर (inflections included) through the compound-suffix
# loop, which applies the SAME _host_drops_at_join formula as GDJ -- so the
# standalone reading is unchanged and the inflected forms agree with it (F-1).
# Identical lever to the 2026-09-30 owner-approved सम्बन्धी registration.
#
# This frozenset is the SINGLE SOURCE OF TRUTH for the postgen Check-C
# exemption: a loan junction legitimately drops the host-final /a/, so the
# NATIVE independent-vowel retention rule must not fire. postgen_audit imports
# this set -- the audit exempts exactly what the engine deliberately changed,
# never a blanket silence.
_LOAN_COMPOUND_ELEMENTS = frozenset({
    "इन्जिनियर",   # engineer
})
_COMPOUND_SUFFIXES |= _LOAN_COMPOUND_ELEMENTS

# Whole words ending in रत where रत is NOT the "engaged in" suffix but part of
# the Tatsama/loan stem; the compound-join must not fire and the final schwa
# stays native (अनवरत -> anavarat, not anabrat). Native review (2026-08-08).
_RAT_NOT_COMPOUND = {"अनवरत"}

# Root lexemes ending in -वाद/-वादी where वाद is the root "speech/word"
# (from वद्), NOT the productive "-ism" suffix. The compound-join must not
# fire, so the host-final schwa stays native (अपवाद -> apabad, not apbad).
# The -ism suffix words (समाजवाद -> samaajbad, राष्ट्रवाद -> raaStrabad) DO
# drop the host-final at the join — only these fixed lexemes are protected.
# Native review (2026-08-08).
_VAD_NOT_COMPOUND = {
    "अपवाद", "विवाद", "बिवाद", "अनुवाद", "संवाद", "सम्वाद", "धन्यवाद",
    "प्रतिवाद", "निर्विवाद", "वादविवाद", "बादविवाद", "अभिवादन", "परिवाद",
    "आशीर्वाद", "आशिर्वाद", "आर्शिवाद", "आर्शीवाद", "स्वाद", "आवाद",
    "जवाद", "जिन्दावाद", "बर्वाद", "हैदरावाद", "समावादी",
}

# Coordination compounds ending in -माथि where the host's final consonant
# retains its inherent /a/ — NOT a head-modifier compound (तलमाथि is
# "down+up" = a fixed coordination, not "Ram-above"). The compound-join must
# not fire so the host-final schwa stays native (तलमाथि -> t a l a m a: th i).
# Native review (2026-08-21).
_MATHI_NOT_COMPOUND = {"तलमाथि"}
# Similarly, समता is a native noun (samatā) — the host म retains its inherent
# /a/ (samataa, not samtaa). The ता suffix matches but the compound-join must
# not fire.  Native review (2026-08-21).
_TAA_NOT_COMPOUND = {"समता", "क्षमता"}
# गुणस्तर (Gold g u N a s t a r) is a lexical whole whose ण schwa is retained
# (lexicon note: matches गुणस्तरीय). When an outer suffix like हीन/विहीन is
# peeled, the inner स्तर suffix must NOT re-split it as गुण+स्तर (which would
# delete the ण schwa -> *g u N s t a r h i n). Owner followup 2026-12-17.
_STAR_NOT_COMPOUND = {"गुणस्तर"}
# राज compounds: the host keeps its OWN lexical vowel, not a blanket join
# deletion. गहत/पदम are independent words pronounced gahat/padam (no final
# schwa), so गहतराज = gahat-raj, पदमराज = padam-raj. युव is bound (no
# standalone meaning) but is pronounced yuba, and नव is naba, so युवराज =
# yuba-raj and नवराज = naba-raj. Owner re-audit 2026-12-05 (held-out rows
# 0267 and 0351). The exception set skips the राज compound join for hosts
# whose lexical vowel survives; the general join still closes गहत/पदम/etc.
_RAJ_NOT_COMPOUND = {"युवराज", "नवराज"}
# मान (owner ruling 2026-09-15, WS-C): the -मान DROP rule must not fire inside a
# noun that merely ENDS in -मान as part of a larger noun. असमानता strips ता,
# leaving असमान which ends in मान — but असमान is अ+समान (the noun समान), not
# X+मान, so the मान join must be skipped (otherwise *asma:ntaa).
_MAN_NOT_COMPOUND = {"असमान"}

# शेर/सेन (native ruling 2026-09-04): as a compound's second element these
# name elements DELETE their own final schwa — शमशेर = sham-sher (not
# shera), भीमसेन = bhi:m-sen (not sena), तानसेन = ta:n-sen. Standalone
# शेर (sher, the C2 era-reading) and सेन keep their current behavior.
# Mirrors the जस्तो/पार्क pattern: joined form closes, standalone form
# keeps its own rule-path output.
_COMPOUND_FINAL_DELETE = {"शेर", "सेन"}

# पख (native ruling 2026-09-08): as a compound's second element the
# time-of-day element पख KEEPS its own final schwa — बेलुकीपख =
# beluki:-pakh-a (Gold b e l u k i: p a kh a), साँझपख, बिहानीपख, दिउँसोपख.
# पख (side/flank, छोरापख-type kinship side) is a noun element, not a
# suffixal second element like शेर/सेन, so the joined form does NOT close.
# Mirrors शेर/सेन but with retention. Corpus-verified: all 12 X+पख tokens
# are time-of-day compounds; standalone पख (pa-kh) keeps its own path.
_COMPOUND_FINAL_RETAIN = {"पख"}

# Productive relational elements (postpositions / नामयोगी) that attach to a
# host noun stem inside the same orthographic token.  When the engine sees a
# word ending in one of these, it should process the HOST independently (U5
# determines host-final liveness) and then concatenate the relational element's
# pronunciation — NOT reprocess the whole word as a single unit.  This
# prevents host-final schwa resurrection at the relational boundary.
# Native review (2026-08-21).
_RELATIONAL_ELEMENTS = {
    # direction / location
    "समक्ष", "सामु", "तिर", "तर्फ", "पट्टि",
    # relative location
    "माथि", "मुनि", "भित्र", "बाहिर", "अगाडि", "पछाडि", "अघि", "पछि",
    # spatial relation
    # नेर participle conflict (2026-09-11 compound/join review): X+नेर is
    # ambiguous between the locative postposition (यसनेर = यस+नेर "near
    # this") and the -एर/-ेर verb converb whose stem ends in न (सुन+ेर =
    # सुनेर, बनेर, भनेर, ठानेर, मानेर — all gold RETAIN). The
    # boundary function guards this by reconstituting host+न as a verb
    # stem before accepting the relational split.
    "वारि", "पारि", "बीच", "माझ", "वरिपरि", "नजिक", "निर", "नेर",
    # limit / extent
    "सम्म", "तक",
    # comparison
    "भन्दा",
    # accompaniment
    "सँग", "सित",
    # inclusion
    "समेत", "लगायत",
    # exclusion
    "बाहेक", "बिना",
    # rule / conformity
    # अनुरुप (2026-09-03, routing-gap fix): free spelling variant of अनुरूप
    # ("in accordance with") — same relational behavior, so the host is
    # split off and processed independently (नियमहरूअनुरुप = niyam-haru
    # +anurup, host-final म stays dead exactly like the अनुरूप join).
    "अनुसार", "मुताबिक", "अनुरूप", "अनुरुप", "अन्तर्गत",
    # topic / reference
    # प्रति (promotion 2026-08-25): polyfunctional — relational नामयोगी
    # X+प्रति vs standalone lexical noun "copy". Registered here so genuine
    # X+प्रति takes the host-preservation composition path; every split is
    # now gated by nspc.core.boundary (HOST_EVIDENCE), and standalone प्रति
    # is protected by the length guard. No blanket retain_schwa.
    "प्रति",
    # बारे — ADDED 2026-09-15 (owner ruling). Formerly omitted as "too
    # ambiguous (प्रयोगबारे retains host-final schwa per validated text
    # tests, but other contexts may differ)". The owner ruled the family
    # explicitly: शिक्षणबारे = "sikchyanbare" and त्यसबारे = "tyasbare",
    # i.e. the host-final schwa DELETES — exactly as it does before बाट,
    # which is already registered above. So बारे is an ordinary
    # consonant-initial relational postposition and is registered here.
    #
    # Gold evidence after the ruling: 3 delete vs 0 retain
    #   यसबारे      y a s b a: r e           (Gold already)
    #   शिक्षणबारे   s i k ch y a N b a: r e  (Gold already)
    #   त्यसबारे     t y a s b a: r e         (Gold row CORRECTED from
    #                                         t y a s a b a: r e)
    # and the two vowel-final hosts are unaffected by construction
    #   घटनाबारे     gh a T a n a: b a: r e
    #   पृष्ठभूमिबारे p ri s Th a bh u m i b a: r e
    # The old प्रयोगबारे validated-text fixture pinned the retained form;
    # that expectation was engine-derived (प्रयोगबारे is NOT a Gold row)
    # and has been updated to the deleted form, consistent with प्रयोग's
    # own dead-final standalone realisation p r a y o g.
    "बारे",
    # extent
    "भर", "भरि",
}


def _find_relational_boundary(cps):
    """If the word ends with a relational element, return (host_len, rel_len).
    Otherwise return None.

    This detects the boundary between a host noun stem and a productive
    relational postposition so the engine can process the host independently.
    Comparison uses NFD to handle conjunct normalization differences between
    standalone and embedded forms (e.g. अन्तर्गत has virama in NFD, but
    NFC inside a compound loses it to ligature formation).
    """
    import unicodedata
    s = unicodedata.normalize("NFD", "".join(cps))
    for rel in sorted(_RELATIONAL_ELEMENTS, key=len, reverse=True):
        rel_nfd = unicodedata.normalize("NFD", _nz.canonicalize(rel))
        if s.endswith(rel_nfd) and len(s) > len(rel_nfd):
            orig_rel = _nz.canonicalize(rel)
            orig_s = "".join(cps)
            host = orig_s[:len(orig_s) - len(orig_rel)]
            # नेर ambiguity (2026-09-11): सुनेर is the सुन+ेर converb, not
            # सु+नेर "near S.U.". If host+न reconstitutes a VERIFIED verb
            # stem (सुन, बन, भन...) or a converb stem (हान of हानेर, see
            # u5_reference._PARTICIPLE_CONVERB_STEMS), the participle
            # reading wins and the relational split must NOT fire.
            if rel == "नेर":
                from .u5_reference import _PARTICIPLE_CONVERB_STEMS
                _st = host + "न"
                if _st in _VS or _st in _PARTICIPLE_CONVERB_STEMS:
                    continue
            # Return lengths in the ORIGINAL (NFC) string
            return (len(orig_s) - len(orig_rel), len(orig_rel))
    return None

# Compound second elements whose onset is the glide व (Perso-Arabic वाला/वाल):
# the HOST's final consonant becomes a CODA before the व onset and MUST drop
# its inherent /a/ at the join (दूधवाला -> duudhvaalaa, not duudhavaalaa;
# गोठवाला -> gothvaalaa; घरवाला -> gharva:la:). For matra-final hosts
# (टोपीवाला, लुगावाला) the host keeps its vowel naturally, so forcing the drop
# is a benign no-op there. The join is detected like any compound, but the
# host-final liveness mirror (which would otherwise RETAIN a live-final host)
# is overridden for these glide-onset suffixes.
_COMPOUND_HOST_DROP = {"वाला", "वाल",
                       # English loanword second elements (2026-08-09): the
                       # host-final consonant closes before the loan onset
                       # regardless of the host's standalone liveness
                       # (सफ्टवेयर -> saphT-berar "soft-ware", सफ्ट standalone
                       # keeps ट; हार्डवेयर -> ha:rD-berar; पासवर्ड ->
                       # pa:s-varD).
                       "वेयर", "वर्ड",
                       # 2026-09-15 (WS-C -कारी): force the host to drop at a
                       # -कारी join (तरकारी = tar-ka:ri, not tara-ka:ri);
                       # कार्यकारी is restored by _COMPOUND_RETAIN_WORDS.
                       "कारी"}

# Open TATSAMA compound heads (owner ruling 2026-09-19): standard Sanskrit
# tatpurusha/dvandva and institutional/cabinet titles keep the head's inherent
# schwa before a compound suffix — गृहमन्त्री -> g r i h a m a n t r i (Nepali,
# not the Hindi grihmantri). Only LIVE-final Tatsama heads qualify (श्रम is
# dead-final "s r a m" and still drops: श्रममन्त्री -> s r a m m a n t r i);
# native rhyming/reduplicative pairs (भेटघाट, लुटपाट) are NOT in this set and
# keep the R7 close.
_TATSAMA_OPEN_HEADS = {"गृह", "जन"}

# Host-PRESERVE at a पार्क join (native ruling 2026-09-03, loan-suffix
# gate): the बस of a बसपार्क compound KEEPS its inherent /a/ even when
# prefixed (नयाँबसपार्क = naya-bas-pa:rk, not naya-bs-pa:rk) — बसपार्क is
# a fused place-name element, and the user's earlier बसपार्क = bas-pa:rk
# ruling extends to its prefixed family. Without this, the polysyllabic
# dead-final host mirror (नयाँबस ends in dead स) drops the स schwa at the
# internal join. Keyed by suffix; hosts ending in बस only.
_COMPOUND_HOST_PRESERVE = {"पार्क": ("बस",)}

# Exact-word RETAIN whitelist at a compound-suffix join (owner ruling
# 2026-09-15, WS-C decision 2). These lexicalized forms KEEP the host-final
# schwa even though the structural rule would drop it. Consulted AFTER
# _COMPOUND_HOST_DROP, so it wins over the force-drop. The split mirrors the
# owner's ruling: the productive suffix drops; the closed-class entrenched
# vocabulary retains.
_COMPOUND_RETAIN_WORDS = {
    # -कारी : the complex ry liquid cluster needs the schwa
    "\u0915\u093e\u0930\u094d\u092f\u0915\u093e\u0930\u0940",       # कार्यकारी
    # -नीतिक : ṇ-n nasal cluster resisted
    "\u0930\u0923\u0928\u0940\u0924\u093f\u0915",                   # रणनीतिक
    # -प्रसाद : heavy polysyllabic host
    "\u092e\u0928\u094b\u0939\u0930\u092a\u094d\u0930\u0938\u093e\u0926",  # मनोहरप्रसाद
    # -मान : the noun मान (respect/measure) family (owner list)
    "\u0905\u092a\u092e\u093e\u0928",       # अपमान
    "\u0935\u093f\u092e\u093e\u0928",       # विमान
    "\u0938\u092e\u093e\u0928",             # समान
    "\u0938\u093e\u092e\u093e\u0928",       # सामान
    "\u0938\u092e\u094d\u092e\u093e\u0928",  # सम्मान
    "\u0935\u0930\u094d\u0924\u092e\u093e\u0928",  # वर्तमान
    "\u0935\u093f\u0926\u094d\u092f\u092e\u093e\u0928",  # विद्यमान
    "\u0905\u0928\u0941\u092e\u093e\u0928",  # अनुमान
    "\u0905\u092d\u093f\u092e\u093e\u0928",  # अभिमान
    "\u092f\u091c\u092e\u093e\u0928",       # यजमान
    # -कारी non-agentive conflict: सहकारी is सहकार+ी (cooperative), not
    # X+कारी; it retains.
    "\u0938\u0939\u0915\u093e\u0930\u0940",  # सहकारी
    # noun-मान inflections (explicit — see the exact-match note above)
    "\u0905\u092a\u092e\u093e\u0928\u0915\u0948",  # अपमानकै
}

# Gemini review #3 (2026-08-07) — curated host-drop joins the suffix lists don't
# cover, mirroring R7's host-final schwa deletion at a compound join.
#   #1  संवाददाता family: the host संवाद's final द (index 4) drops its schwa
#       before the second-member दाता, so संवाददाता -> "sambad data". The index
#       is constant across all संवाददाता* inflections (the prefix is fixed).
_CC_HOST_DROP_PREFIXES = {"संवाददाता": 4}
#   #2  Low-numeral prefixes drop their final schwa before a following member
#       (एकपटक -> ek paṭak). The value is the numeral's final consonant index.
#       दुई ends in a vowel (ई) so needs no deletion; oneक/तीन/चार are live-final.
_NUMERAL_PREFIX_HOST_DROP = {"एक": 1, "तीन": 2, "चार": 2}

# ---------------------------------------------------------------------------
# GENERAL DECOMPOSABLE-JOIN RULE (2026-09-11 compound/join review)
# ---------------------------------------------------------------------------
# Evidence: the full join survey over the Gold (224 decomposable host+
# guest pairs). C6-dead POLYSYLLABIC hosts drop their final schwa at a content
# compound join exactly as they do before postpositions — the R7 mirror
# formula applies to CONTENT guests too, not only registered suffixes:
#   सन्तोष+भक्त -> santosbhakta (सन्तोष standalone "santos", C6 dead)
#   बाघ+चाल -> ba:ghca:l        (बाघ standalone "ba:gh", C6 dead)
#   इरान+बीच -> ira:nbi:c       (same rule, already correct via बीच registry)
# The rule fires ONLY when BOTH sides are attested standalone words (the
# runtime standalone_words.tsv vocabulary) so it never touches true
# non-compound stems, and only at the OUTERMOST host|guest split (longest
# host, one split) to avoid re-segmenting lexicon-pinned families.
# Verified-RETAIN linking families where the host KEEPS its schwa at the
# join (gold-verified exceptions; each pair is gold-attested):
_JOIN_PRESERVE_PAIRS = {
    ("जन", "जीवन"), ("जन", "मत"), ("जन", "तन्त्र"),   # जनजीवन/जनमत/जनतन्त्र
    # Owner ruling 2026-10-03 (W6 GDJ pins): of the six GDJ hosts the W6 F-1 fix
    # implicated, ONLY जन retains its join schwa before a content guest; the
    # other five (घर/राज/कपिल/छलफल/यस) DROP and their pins were corrected to the
    # rule path instead. जनप्रतिनिधि -> janapratinidhi, matching the existing
    # जनजीवन/जनमत/जनतन्त्र retention family.
    ("जन", "प्रतिनिधि"),                              # जनप्रतिनिधि
    ("पर", "राष्ट्र"),                                # परराष्ट्र
    ("मत", "दान"), ("वर", "पर"),                       # मतदान/वरपर
    ("न्यून", "तम"), ("संस्थापन", "इतर"),              # न्यूनतम/संस्थापनइतर
    ("अमर", "त्व"), ("एक", "त्व"), ("वीर", "त्व"),     # -त्व abstractions
    ("राज", "त्व"), ("राज", "स्व"),                    # राजत्व/राजस्व
    ("उत्साह", "जनक"), ("देश", "भर"), ("यस", "पटक"),  # misc
    ("सिंह", "दरबार"), ("समूह", "बीच"),                # सिंहदरबार/समूहबीच
    ("अंश", "तः"),                                     # अंशतः tatsama adverb
    ("अंश", "दान"),                                    # अंशदान spoken-n retain
    ("सल्लाह", "कार"),    # सल्लाहकार gold s a l l a: h a k a: r (noun+कार)
    ("किन", "भने"),       # किनभने gold k i n a b h a n e (conjunction)
}
# Tatsama LINKING guests: X+guest compounds where gold RETAINS the host's
# join schwa across ALL dataset families (2026-09-11 join survey, 37 words):
#   तः     — 12/12 gold hosts retain (मूलतः, फलतः, विशेषतः, अंशतः, ...); only
#            र-final hosts close (आधारतः, व्यवहारतः — rule 2b) and the
#            lexicon-pinned परिणामतः (म) drop — both predate GDJ.
#   सम्बन्धी — 4/4 retain (उद्योगसम्बन्धी, बजेटसम्बन्धी, विस्फोटसम्बन्धी, ग्याजेटसम्बन्धी)
#   मार्फत  — 3/3 retain (विज्ञप्तिमार्फत, प्लाटफर्ममार्फत, कार्डमार्फत, ट्रेकिङमार्फत)
#   पश्चात् — 1/1 retain (उपचारपश्चात्), plus समायोजनहरूपश्चात्
#   मन्त्रालय — गृहमन्त्रालय(ले) retain (institutional compounds)
# GDJ must never register a host-drop join at these guests.
_JOIN_TATSA_LINKING_GUESTS = {"तः", "मार्फत", "मन्त्रालय"}
# Phase 2A (2026-09-14): सम्बन्धी and पश्चात् were REMOVED from this set — the
# authoritative Gold deletes the host-final schwa at both, so they are not
# linking guests:
#   उद्योगसम्बन्धी   u d y o g s a m b a n dh i   (ग | स, no host schwa)
#   बजेटसम्बन्धी     b a j e T s a m b a n dh i
#   विस्फोटसम्बन्धी  b i s ph o T s a m b a n dh i
#   निर्माणसम्बन्धी  n i r m a: N s a m b a n dh i
#   ग्याजेटसम्बन्धी  g y a: j e T s a m b a n dh i
#   महाधिवेशनसम्बन्धी m a h a: dh i b e s a n s a m b a n dh i
#   उपचारपश्चात्     u p a c a: r p a s c a: t     (र | प, no host schwa)
# The two survivors are Gold-supported RETAIN cases: तः (अन्ततः a n t a t a,
# धर्मतः dh a r m a t a, मूलतः m u l a t a ...) and मार्फत (पत्रमार्फत्
# p a t r a m a: r ph a t). मन्त्रालय has no compound Gold row; kept as-is.
_JOIN_GUEST_BLOCKLIST = set()

# Valid MEDIAL consonant clusters (C1 + C2) where the inherent /a/ of C1 is
# deleted (the pair forms a single onset/cluster in Nepali). R7-general:
# principled cluster inventory, not per-word. Currently covers the
# fricative+stop class (श/ष + stop -> श्प, ष्ट, ...), verified native
# (आकाशपति -> a-kas-pa-ti). Extended conservatively to avoid over-deletion.
_FRICATIVE = {"\u0936", "\u0937", "\u0938", "\u0939"}   # श (palatal fricative), ष (retroflex fricative), स (dental fricative), ह (glottal fricative)
_STOP = {"\u0915", "\u0916", "\u0917", "\u0918",  # क ख ग घ
         "\u091f", "\u0920", "\u0921", "\u0922",  # ट ठ ड ढ
         "\u0924", "\u0925", "\u0926", "\u0927",  # त थ द ध
         "\u092a", "\u092b", "\u092c", "\u092d"}  # प फ ब भ
# Velar stops: the ONLY consonants ङ (U+0919, velar nasal) can directly precede.
# ङ never carries inherent /a/ before a consonant — writers routinely omit the
# virama (हङकङ == हङ्कङ, रङगशाला == रङ्गशाला). See the homorganic-nasal rule
# in _medial_coda_schwa.
_VELAR_STOP = {"\u0915", "\u0916", "\u0917", "\u0918"}  # क ख ग घ


# Liquids / glides as MEDIAL CODAS: in native compounds C1-liquid-V the liquid
# (र/ल/व/य) is a coda and DROPS its inherent /a/; the vowel belongs to the next
# consonant. See _ohala_internal_schwa.
_LIQUID_GLIDE = {"\u0930", "\u0932", "\u0935", "\u092f"}  # र ल व य

# Trill + lateral only: the consonants that close a syllable as a coda before a
# NON-liquid (सरकार र-क, वीरता र-त, मालखाना ल-ख, खेलकुद ल-क). The glides य/व
# are never codas: a live य/व before a stop keeps its /a/ (नियमावली य-म,
# अवकाश व-क); glide codas before another GLIDE are owned by _ohala_internal_schwa.
_LIQUID_CODA = {"\u0930", "\u0932"}  # र ल
# ---------------------------------------------------------------------------
# Va/b mapping (v1.2, spoken-register; Nepal Law Commission Ch.4 + 2026-08-01
# decisions + Perso-Arabic/-वान् rulings). Eight-step hierarchy implemented
# in the व branch:
#   1. Spoken-register fixed lexemes (_VA_SPOKEN_KEEP_V, now empty)  -> /v/
#   2. Tatsama -वत् suffix (decision 4: आत्मवत्)                    -> /b/
#   3. Tatsama -वान्/-वान suffix (v1.2: spoken Nepali realizes the
#      -vant suffix as /w/ universally — bhagwan, vidwan, gunwan)  -> /v/
#   4. Conjunct exception: व after virama (Sanskrit स्व/द्व/...)    -> /v/
#   5. वाला/वाल/वारी Persian suffix (decision 3: घरवाला)            -> /v/
#   6. Perso-Arabic root substrings (v1.2 decision 1: सवा/हवा/दिवा/
#      जवा/रवा/वज/वक -> सवाल, हवाला, दिवाली, रवाफ, वजन, वकालत)     -> /v/
#   7. Aagantuk / foreign tag (decision 2: वजन, पावर, वकिल)         -> /v/
#   8. Global Nepalization default (native/tatsama व)               -> /b/
# Words that KEEP /v/ as spoken-register carve-outs. सेवा (decision 1):
# universal spoken "sewa" — kept /w/ despite tatsama orthography (the ONLY
# word the Law Commission standard would harden but spoken register keeps).
# (भगवान्/भगवान moved to the general -वान् -> /w/ rule, v1.2; the hardcoded
# carve-out is removed.)
_VA_SPOKEN_KEEP_V = set()  # Cleared: सेवा removed — Gold लोकसेवा/समाजसेवा both have /w/

# English-w loanwords whose word-initial व (transliterated from Roman w) is the
# glide /v/, NOT the native /b/. The mixed-script path maps w->व (wait -> वेट,
# web -> वेब, win -> विन, water -> वाटर), so the phonology must read those व as
# /v/ — exactly like the general foreign -> /v/ branch (वाटर/वेस्ट/वाइफ/वर्ड
# already fire it via their loan coda / diphthong tags). This carve-out covers
# the w-loans WITHOUT those orthographic foreign markers (वेट, वेब, विन, वाट,
# वेभ, विन्डो, वेबसाइट, वर्कशप, वेल, वीक, वीकेन्ड). Native व words (वेला,
# विश्व, विना, वन, विकास) stay /b/. Stem-only; suffixes follow via
# _va_loan_word_stem below.
_VA_LOAN_W_STEMS = {
    "वेट", "वेब", "विन", "वाट", "वेभ", "विन्डो", "वेबसाइट", "वर्कशप",
    "वेल", "वीक", "वीकेन्ड", "विन्डिङ", "विन्डोज",
    # Native-verified /w/ (2026-08-18): authoritative native speaker review.
    "विकेट",      # wicket (cricket)
    "वानप्लस",    # OnePlus (brand) — exact + prefix match for -ले etc.
    "वान",        # OnePlus prefix (fallback)
    "जाव",        # Jawalakhel (place: जावलाखेल); जावा (Java)
    "सुनव",       # Sunawal (place: सुनवल)
}

# VA-LEXICON ARCHITECTURE (user ruling 2026-09-09): the rule hierarchy above
# is RETIRED. /w/ knowledge lives ONLY in the packaged lexicon
# (nspc/data/verified_lexicon.tsv, VA_EXCEPTION / TOKEN_OVERRIDE rows).
# _VERIFIED_W_STEMS is now DERIVED from that TSV at import so the attachment
# composition (_compose_verified_stem: पावरमा, तलवारको, सम्भावनामा ...)
# keeps working from the same single source of truth.
def _load_va_lexicon_stems():
    """Stem set = every word whose lexicon row declares /w/ in its verified
    phones (any TOKEN_OVERRIDE exception_type: VA_EXCEPTION, SCHWA_EXCEPTION,
    LEXICAL_PRONUNCIATION, ...). Read directly from the packaged TSV (comment
    lines skipped); import-safe (resources.py imports nothing from this
    package). Composition threads eval_mode, so GOLD_DERIVED stems stay
    disabled inside NO_GOLD_DERIVED / RULE_GENERALIZATION evaluation."""
    try:
        from . import resources as _res
    except Exception:  # pragma: no cover
        return frozenset()
    stems = set()
    try:
        with open(_res.resource_path("verified_lexicon.tsv"),
                  encoding="utf-8") as fh:
            for ln in fh:
                if ln.startswith("#") or not ln.strip():
                    continue
                p = ln.rstrip("\n").split("\t")
                if len(p) < 11:
                    continue
                if p[8].strip() == "TOKEN_OVERRIDE" and p[1].strip() \
                        and "w" in p[1].split():
                    stems.add(p[0].strip())
    except Exception:  # pragma: no cover - missing resource = no stems
        return frozenset()
    return frozenset(stems)


_VERIFIED_W_STEMS = _load_va_lexicon_stems()



def _va_loan_word_stem(s, i=None):
    """True if `s` is (or is a suffixed form of) an English-w loanword whose
    initial व -> /w/: वेट, वेटमा, वेटले, वेबको, विन्डोमा. The stem is matched
    prefix-wise; only productive attachments are allowed after it (the stem is
    short, so a bare prefix match is safe for these rare loans). `i` (optional)
    restricts the match to a व inside the stem span."""
    for stem in _VA_LOAN_W_STEMS:
        if s == stem:
            return True
        if s.startswith(stem):
            if i is not None and i >= len(stem):
                return False
            rest = _strip_boundary_viramas(s[len(stem):])
            if rest == "":
                return True
            if _is_productive_attachment(rest):
                return True
    return False

# Tatsama suffix वत् (decision 4): formal Sanskrit-derived words ending in
# the -vat suffix realize the व as /b/ (आत्मवत् -> aatmabat, पूर्ववत् ->
# purvabat). DOES NOT include -वान्: spoken Nepali realizes -वान्/-वान as
# /w/ universally (v1.2 veto of the earlier -वान् -> /b/ ruling).
_VA_VAT_SUFFIX = ("वत्",)

# Persian derivational suffixes वाला/वाल/वारी (decision 3): the व is the
# onset of the suffix and retains /w/ (घरवाला -> gharwa:la:, सवाल -> sawa:l).
# Word-final or followed only by a case suffix/postposition. -वाइ/-वाइँ are the
# native Nepali abstract-noun suffix (सुनुवाइ -> sunuwai, सुनुवाइँ) added in
# v1.3; their व is /w/ in speech.
_VA_AGANTUK_SUFFIXES = ("वाला", "वारी", "वाल", "वाइ", "वाइँ")

# Words whose whole-word stem keeps /w/ against the Tatsama /b/ default
# (v1.3 decision 1 + v1.4.1 native-speaker overrides): proper nouns / surnames
# रावल -> Rawal, the native root निवास -> niwaas (NOT *nibaas), and
# आवश्यक -> aawashyak. Whole-word stems; case suffixes / plurals are tolerated
# via _is_native_w_whitelist (रावलले -> Raawalle, निवासमा -> niwaasma).
# Intervocalic व in आवश्यक is pronounced /w/ in standard spoken Nepali despite
# its Tatsama origin. Isolated exception; similar Tatsama words (विशेष,
# आविष्कार) correctly remain /b/.
# जुवा (native ruling 2026-09-03): "gambling" — u-context व is the glide /w/
# (juwaa), parallel to बुवा/खुवा. Covers जुवाजस्तो/जुवामा/जुवै.
# सेवा (native ruling 2026-09-06): universal spoken "sewa". NOT a general
# intervocalic-व->w rule — the va regression (audit/va_regression_2026_09_06)
# confirmed intervocalic व stays /b/ in 28 native words (अनुवाद, अपवाद,
# धन्यवाद, प्रवेश, विवाद, संवाद...); सेवा is a lexical exception like
# भवन/सम्भावना. Covers सेवामा/सेवाको/लोकसेवा via _VERIFIED_W_STEMS.
_NATIVE_W_WHITELIST = {"रावल", "निवास", "आवश्यक", "जुवा", "सेवा"}

# ---------------------------------------------------------------------------
# Controlled morphological attachment analysis (post-red-team repair 2026-08-12)
# ---------------------------------------------------------------------------
# A verified /w/ stem must keep its FULL pronunciation under productive
# attachment. The attachment grammar below is EXACT (whole-remainder match at
# every step) — deliberately NOT `startswith()` expansion, so:
#   * पावरमाला / पावरमान (मा is a mere prefix of माला/मान) do NOT match;
#   * देवानन्द (देव+आनन्द, not देवान+attachment) does NOT match;
#   * स्वजन / शिवजन / हाइड्रोपावर (stem substrings elsewhere) never match.
# Supported classes (corpus-evidenced + native review): single postposition /
# particle, plural marker, plural+postposition, derivative suffix
# (ई/वाला/वाल/वारी), derivative+postposition, postposition+postposition
# (अनुसारको). Boundary viramas (stem-final conjunct orthography) are inert.
_MORPH_PLURAL = frozenset({"हरू", "हरु"})

_MORPH_POSTPOSITIONS = frozenset({
    # case markers / postpositions / particles (productive, corpus-evidenced)
    "मा", "को", "का", "की", "कै", "मै", "ले", "लाई", "बाट", "देखि", "सम्म",
    "तिर", "तर्फ", "सँग", "सित", "पनि", "नै", "पछि", "पछाडि", "भरि",
    "भित्र", "बिना", "विना", "अघि", "पहिले", "विरुद्ध", "भन्दा",
    "समेत", "बारे", "अनुसार", "अनुरूप", "अनुरुप", "बीच", "मध्ये", "सहित", "समक्ष",
    "जस्तै", "जस्ता", "जस्तो", "माथि", "लगायत", "मात्र", "प्रति", "मार्फत",
    "द्वारा", "बाहेक", "बमोजिम", "पश्चात्", "झैँ",
    # 2026-09-02: "संग" (anusvara spelling variant of सँग) REMOVED — zero
    # संग-final attachment types in both corpora; संग words (संगठन, प्रसंग,
    # संगम, संगीत) are lexical and never compose with the postposition
    # mechanism. सँग owns the join behavior (_SUFFIX_BEHAVIORS) exclusively.
})

_MORPH_DERIVATIVES = frozenset({"ी", "वाला", "वाल", "वारी", "वाइ", "वाइँ", "ता",
                                "ीय"})

# Curated compound continuations for verified /w/ stems (native review
# 2026-08-12). A verified stem that is the FIRST member of a genuine compound
# keeps its full /w/ pronunciation (नवलपरासी -> n a w a l..., पावरफुल ->
# p a: w a r..., रावलपिण्डी -> r a: w a l...). The continuation is a KNOWN
# second element — a real word, place suffix, or proper-name element. This is
# deliberately NOT a generic prefix rule: देवानन्द's 'न्द' is not a
# continuation, and परिवेष्टित does not START with वेष्ट (so its व stays /b/).
# Only corpus-attested + user-decided continuations are listed.
_COMPOUND_CONTINUATIONS = frozenset({
    # नवल family (नवलपरासी / नवलपुर / नवलकिशोर)
    "परासी", "किशोर", "पुर",
    # पावर family (पावरफुल / पावरहाउस / पावरलाइन / पावरट्रेन)
    "फुल", "हाउस", "लाइन", "ट्रेन",
    # रावल family (रावलपिण्डी = Rawalpindi)
    "पिण्डी",
    # जिम्मेवार family (जिम्मेवारीबोध / जिम्मेवारपूर्ण / जिम्मेवारीपन /
    # जिम्मेवारीपूर्वक)
    "बोध", "वोध", "पूर्ण", "पन", "पूर्वक",
    # सम्भावना family (सम्भावनायुक्त / सम्भावनामाझ)
    "युक्त", "माझ",
    # श्रवण family (श्रवणकुमार / श्रवणशक्ति)
    "कुमार", "शक्ति",
    # भगवान family — name compounds (भगवानचन्द्र / भगवानलाल ...); verified
    # in corpus context before any Gold candidacy
    "चन्द्र", "लाल", "पुत्र", "दूत",
    # नेवार family (नेवारक्षत्रीहरू)
    "क्षत्री",
    # निवास family (निवासचाहिँ)
    "चाहिँ",
    # वेष्ट family — English/proper-name West (वेष्टमिडस्थित)
    "मिड", "मिडस्थित", "स्थित", "मिनिष्टर",
    # सलवार family (सलवारकुर्ता)
    "कुर्ता",
    # उम्मेदवार family (उम्मेदवारचलचित्र — corpus-verified before Gold)
    "चलचित्र",
})


def _compound_continuation_after(stem, word):
    """If `word` = verified stem + derivative? + known compound continuation
    (+ attachments), return the FULL remainder (incl. derivative); else None.
    The continuation must be a curated second element — never a bare conjunct
    fragment (देवानन्द -> 'न्द' rejected)."""
    rest = _strip_boundary_viramas(word[len(stem):])
    if not rest or _is_productive_attachment(rest):
        return None
    for d in sorted(_MORPH_DERIVATIVES, key=len, reverse=True):
        if rest.startswith(d):
            rest = rest[len(d):]
            break
    if rest and any(rest.startswith(c) for c in _COMPOUND_CONTINUATIONS):
        return word[len(stem):]
    return None


def _strip_boundary_viramas(rest):
    """Remove leading viramas from an attachment remainder. A virama directly
    after the stem binds the stem-final consonant (भगवान्को = भगवान + ् + को);
    it is a boundary orthographic mark, phonologically inert for the stem."""
    j = 0
    while j < len(rest) and rest[j] == "\u094d":
        j += 1
    return rest[j:]


def _is_attachment_tail(tail):
    """A valid non-derivative attachment tail: a postposition, a plural, a
    plural+postposition, or a postposition+postposition chain (अनुसारको)."""
    if not tail:
        return False
    if tail in _MORPH_POSTPOSITIONS or tail in _MORPH_PLURAL:
        return True
    if len(tail) > 1 and tail.endswith("\u0948") and \
            tail[:-1] in _MORPH_POSTPOSITIONS:
        return True
    for pl in _MORPH_PLURAL:
        if tail.startswith(pl) and tail[len(pl):] in _MORPH_POSTPOSITIONS:
            return True
    for p in _MORPH_POSTPOSITIONS:
        if tail.startswith(p) and tail[len(p):] in _MORPH_POSTPOSITIONS:
            return True
    return False


def _is_productive_attachment(rest):
    """True if `rest` (already stripped of boundary viramas) is a confident
    productive attachment: plural, derivative, postposition, or a nested
    combination (plural+postposition, derivative+postposition,
    postposition+postposition, derivative+plural(+postposition),
    derivative+postposition-chain, postposition+emphatic-ऐ). Every step is an
    EXACT whole-string match."""
    if not rest:
        return False
    if rest in _MORPH_PLURAL or rest in _MORPH_DERIVATIVES:
        return True
    if rest in _MORPH_POSTPOSITIONS:
        return True
    # postposition + emphatic -ऐ (सँगै, बाटै, तिरै) — ऐ here is the MATRA U+0948
    if len(rest) > 1 and rest.endswith("\u0948") and \
            rest[:-1] in _MORPH_POSTPOSITIONS:
        return True
    for pl in _MORPH_PLURAL:
        after = rest[len(pl):] if rest.startswith(pl) else None
        if after is not None and after in _MORPH_POSTPOSITIONS:
            return True
    for d in _MORPH_DERIVATIVES:
        after = rest[len(d):] if rest.startswith(d) else None
        if after is None:
            continue
        if after in _MORPH_POSTPOSITIONS or after in _MORPH_PLURAL:
            return True
        if _is_attachment_tail(after):
            return True
    for p in _MORPH_POSTPOSITIONS:
        after = rest[len(p):] if rest.startswith(p) else None
        if after is not None and after in _MORPH_POSTPOSITIONS:
            return True
    return False


def _verified_stem_attachment(word, i=None):
    """If `word` is a verified /w/ stem with a confident productive attachment
    OR a known compound continuation (or the bare stem in halant-final
    orthography), return (stem, remainder) where remainder is the attachment /
    continuation (possibly ""). Otherwise None.
    Used by BOTH the व-branch fallback and the word-level composition.
    `i` (optional): the व index being classified in the व branch. When given,
    only matches where the व is INSIDE the stem span count — a व inside the
    ATTACHMENT (रावलविरुद्ध's विरुद्ध व) or continuation must be classified by
    its own rules (/b/), not by the stem's /w/ property."""
    for stem in _MORPH_STEM_ORDER:
        if word == stem:
            continue
        if word.startswith(stem):
            if i is not None and i >= len(stem):
                return None
            rest = _strip_boundary_viramas(word[len(stem):])
            if rest == "":
                return (stem, "")
            if _is_productive_attachment(rest):
                return (stem, rest)
            # compound-first fallback (native review 2026-08-12)
            cont = _compound_continuation_after(stem, word)
            if cont:
                return (stem, cont)
    return None


def _compose_verified_stem(word, lx=None, eval_mode="NORMAL"):
    """Word-level morphological composition (post-red-team repair 2026-08-12).
    If `word` = verified /w/ stem + productive attachment, rebuild it as
    AUTHORITATIVE stem phones (lexicon override tokens when the stem has them,
    else the engine's own stem output) + the engine's in-context attachment
    output, so the FULL stem phone structure is preserved:
      सम्भावनामा -> s a m bh a: w a n a: m a:   (stem schwa preserved)
      उम्मेदवारले -> u m m e d w a: r l e       (no epenthetic schwa)
      भगवान्को  -> bh a g w a: n k o           (halant boundary inert)
      भगवान्    -> bh a g w a: n               (bare halant stem)
    Returns the composed token list, or None if no confident attachment.

    N1 evaluation-integrity fix (promotion 2026-08-25): `eval_mode` threads
    the leakage-free evaluation contract into the STEM realization. A stem
    override disabled by the evaluation mode (NO_GOLD_DERIVED /
    RULE_GENERALIZATION) is now also disabled here - the composed form can
    no longer resurrect GOLD_DERIVED information that the mode disables
    standalone (previously: परिवारप्रति kept /w/ in NO_GOLD_DERIVED while
    standalone परिवार correctly fell back to /b/). NORMAL production
    behavior is untouched."""
    ana = _verified_stem_attachment(word)
    if ana is None:
        return None
    stem, rest = ana
    # 1) Authoritative stem phones — through the FULL lexicon path so curated
    #    etymology tags (पावर/नेवार/जिम्मेवार foreign -> /w/) and verified
    #    token overrides (सम्भावना/उम्मेदवार/नवल/आवश्यकता) are both honored.
    #    lx.process(stem) never recurses: the stem itself matches no
    #    stem+attachment analysis (word == stem is skipped).
    if lx is not None:
        stem_tokens, _, _, _, _ = lx.process(stem, eval_mode=eval_mode)
    else:
        stem_tokens, _ = segment(stem, _nz.auto_tag(stem),
                                 eval_mode=eval_mode)
    if rest == "":
        return stem_tokens
    # 2) Attachment Phones: the engine's in-context output for the whole word,
    #    sliced to the attachment length (the stem region is replaced).
    #    A COMPOUND continuation (नेवार+क्षत्रीहरू) is segmented with
    #    compound_continuation=True so its initial क्ष keeps the क coda and
    #    the length-slice aligns with the whole-word segmentation.
    whole_tokens, _ = segment(word, _nz.auto_tag(word), eval_mode=eval_mode)
    is_compound = _compound_continuation_after(stem, word) is not None
    attach_tokens, _ = segment(rest, _nz.auto_tag(rest),
                                compound_continuation=is_compound,
                                eval_mode=eval_mode)
    if not attach_tokens or len(whole_tokens) < len(attach_tokens):
        return None
    tail = whole_tokens[len(whole_tokens) - len(attach_tokens):]
    return stem_tokens + tail


def _compose_schwa_inherit_stem(word, lx=None, eval_mode="NORMAL"):
    """R3 - SCHWA INHERITANCE (owner-authorised 2026-10-03).

    `_compose_verified_stem` above inherits a stem's full phone structure, but
    only for the /w/ stem set (`_MORPH_STEMS`, derived from the व-lexicon).
    The SCHWA has no such inheritance, so a derived form RE-DERIVES its root's
    medial schwa by rule and the rule over-deletes it: व्यवसाय is pinned
    correctly, but an unpinned व्यवसाय* derivation loses the /a/.

    This generalises the SAME mechanism to any PINNED lexicon root:
        word = root + productive attachment  ->  pin(root) + engine_tail(rest)

    MEASURED (audit/probe_r3_production_20261003.py, held-out decomposition of
    1,395 pinned words, PYTHONHASHSEED=0, fresh process per run):
        rule path   656/1395 = 47.0 %
        inheritance 1334/1395 = 95.6 %   ->  706 fixed, 28 regressed (net +678)

    DESIGN, also measured (audit/probe_r3_strategy_20261003.py):
      * the ROOT need NOT be curated - "longest pinned prefix" is the best
        selector, and no curated whitelist is required;
      * the EXISTING `_is_productive_attachment` gate is the safety lever:
        without it the same rule loses 156-182 words (spurious splits such as
        अचिभर्स -> अचिभ + र्स); with it, 0 losses on the conditioned set.
        The charter's "Correction 2" predicted the opposite - widening the
        ATTACHMENT set is worth only +6 wins, so it is NOT done here;
      * LONGEST root wins, mirroring `_MORPH_STEM_ORDER`.

    Runs LAST in lexicon.process, so the /w/ path and the composition-host
    path keep priority and their existing behaviour is untouched."""
    if lx is None or len(word) < 6:
        return None
    entries = getattr(lx, "_entries", None)
    if not entries:
        return None
    for k in range(len(word) - 1, 3, -1):        # longest root first
        root, rest = word[:k], word[k:]
        if root not in entries:
            continue
        rest = _strip_boundary_viramas(rest)
        if not rest or not _is_productive_attachment(rest):
            continue
        try:
            stem_tokens, _, _, _, _ = lx.process(root, eval_mode=eval_mode)
            whole_tokens, _ = segment(word, _nz.auto_tag(word),
                                      eval_mode=eval_mode)
            attach_tokens, _ = segment(rest, _nz.auto_tag(rest),
                                       eval_mode=eval_mode)
        except Exception:                        # noqa: BLE001
            return None
        if not attach_tokens or len(whole_tokens) < len(attach_tokens):
            return None
        tail = whole_tokens[len(whole_tokens) - len(attach_tokens):]
        stem_out = list(stem_tokens)
        # A MATRA-initial attachment REPLACES the root's final inherent /a/
        # rather than appending to it: क्षेत्र + ीय -> ch y e t r i y a (Gold),
        # NOT ...t r a i y a. Same class: आकांक्ष + ी -> ...ch y i,
        # विश्वविद्यालय + ीय -> ...l a y i y a. Without this the root's schwa
        # survives in front of the matra and one Gold row breaks (क्षेत्रीय).
        if stem_out and stem_out[-1] == "a" and _is_matra(rest[0]):
            stem_out.pop()
        composed = stem_out + list(tail)
        # ONE-WAY MANDATE GUARD -- REMOVED 2026-10-03 by OWNER RULING.
        # A short-lived guard declined the composition whenever it was SHORTER
        # than the engine's own whole-word reading, on the theory that R3 is a
        # schwa-RETENTION repair. The owner ruled that theory wrong: the
        # morphological root is the ABSOLUTE source of truth, so a derived form
        # inherits its root whether that keeps OR drops the schwa. Measured on
        # the held-out set (audit/probe_r3_guards_20261003.py): the guard COST
        # 6 of 742 readings (95.4 % -> 94.6 %) -- removing it is strictly more
        # accurate. It existed only to keep three stale passage pins green; per
        # the ruling those pins were corrected instead (see
        # tests/test_validated_texts.py, PIN UPDATE 2026-10-03 F-1 AUTHORITY).
        # NO-OP GUARD (2026-10-03): if the engine's own reading of the whole
        # word is ALREADY identical, do NOT hijack the routing. The relational
        # / postposition splitters own those words and carry their own tags
        # (जनताप्रति must stay `relational`, not become a generic MORPH row) --
        # an inheritance that changes no phone has no value and costs metadata.
        # R3 therefore fires ONLY where it genuinely changes the reading, which
        # is exactly the measured win set (47.0 % -> 95.6 %).
        if composed == list(whole_tokens):
            return None
        return composed
    return None


_MORPH_STEMS = frozenset(_VERIFIED_W_STEMS) | frozenset(_NATIVE_W_WHITELIST)

# DETERMINISTIC stem order (owner ruling 2026-10-02, Gemini review).
# `_verified_stem_attachment` returns the FIRST matching stem, so iterating
# `_MORPH_STEMS` -- a frozenset of str -- made the reading depend on the
# PER-PROCESS HASH SEED: Python randomises str hashing, so when more than one
# stem matches, the winner flipped run to run. Measured on the UNMODIFIED
# engine: पावरट्रेनसँगै alternated between ('पावर','ट्रेनसँगै') and
# ('पावरट्रेन','सँगै') across four consecutive processes, and stabilised only
# under PYTHONHASHSEED=0. That breaks the repo's core evidentiary rule -- a diff
# is only evidence if the engine is reproducible.
# LONGEST STEM WINS, ties broken lexicographically: the linguistically correct
# answer (आवश्यकताको -> stem आवश्यकता, not आवश्यक; पावरट्रेनसँगै -> पावरट्रेन, not
# पावर). 37 corpus words were exposed; see audit/nondeterminism_20261002.tsv.
_MORPH_STEM_ORDER = tuple(sorted(_MORPH_STEMS, key=lambda s: (-len(s), s)))

# Module 4 (G2P overhaul, 2026-08-02): curated व -> /w/ set. Place names and
# English loans whose spoken Nepali realizes the व as a labial-velar /w/ rather
# than the /b/ default or the /v/ of the R11 hierarchy: इनरूवा, बुटवल, वे, आवर
# (English 'over') and नियमावली (-आवली suffix, intervocalic व -> /w/). This is
# a NARROW curated carve-out: existing R11 /v/ loans (सलवार/तलवार/पावर/वजन/
# वकिल) and native तत्सम /b/ words (वस्तु/वातावरण/विद्यालय) are untouched.
# Case suffixes / plurals are tolerated via _is_curated_w (बुटवलमा, वेको).
# 2026-08-08 (native-ear): the बुवा/खुवा family. An intervocalic व that follows
# उ (a labial vowel) is realized as a labial-velar /w/ in spoken Nepali:
#   बुवा (father)   -> buwaa  [buwaː]  (NOT Hindi "bubaa")
#   बुवाआमा (parents) -> buwaa aamaa
#   खुवा (milk-sweet/khoya) -> khuwaa [kʰuwaː]
#   जिजुबुवा (grandfather) -> jijubuwaa
#   धुवाँ (smoke)   -> dhuwaa~ [d̪ʱuwaː]  (NOT "dhuwaa~" with b)
#   गबुवा (vessel)  -> gabuwaa [ɡəbuwaː]
# This is the /w/ (glide) realization, distinct from the /v/ (fricative) of
# रावल/निवास and from the default /b/. Case suffixes tolerated (खुवाको,
# जिजुबुवालाई). Words where the same व stays /b/ (सुविधा, नुवाकोट, वन,
# विकास) are deliberately NOT here.
_CURATED_W = {"इनरूवा", "बुटवल", "वे", "आवर", "नियमावली",
              "बुवा", "बुवाआमा", "खुवा", "जिजुबुवा", "धुवाँ", "गबुवा",
              # नर्वे (Norway): foreign proper noun whose र्व -> /w/ (narwe),
              # exempt from the native र्व -> b rule (va audit 2026-08-11).
              "नर्वे"}

# English loanwords where व maps to /w/ (English 'w'), not /b/ (native 'v').
# Curated from native review of 200-word validation set (2026-08-15).
_ENGLISH_LOAN_W_WORDS = {
    "अल्ट्रावाइड",   # 'ultra-wide': व represents English /w/
}



# ---------------------------------------------------------------------------
# CANONICAL DETERMINISM DOCTRINE (owner ruling, 2026-09-13 V8 freeze)
# ---------------------------------------------------------------------------
# Canonical NSPC pronunciation is deterministic. व defaults to /b/; /w/ must
# be EARNED by a higher-priority verified rule, a productive family, or an
# explicit lexical exception. Speaker variation (अवधारणा awa/aba,
# परिवार pariwar/paribar) does NOT create alternate engine outputs — the
# engine selects exactly one canonical form via this cascade. New /w/ is
# added by extending a principled rule or a governed lexicon row, never by
# accumulating per-word anecdotes. The same doctrine governs the schwa
# subsystem: one deterministic canonical output per word.
# ---------------------------------------------------------------------------
# VA CASCADE V8 (user-approved 2026-09-12): deterministic व -> /b//w/ rules
# for the RULE path (lexicon TOKEN_OVERRIDEs still win via lexicon.process).
# Derived from the 873-occurrence Gold audit; every layer is 100% on its
# Gold slice except the lexicon-residual layer (words the rules cannot see:
# तस्वीर स्व->b, हार्वर्ड र्व->w, प्रस्तावना -ावना->b, आईतवार -वार->b,
# दूतावास -वास->b, अनुवाद -ुवा->b, त्रिभुवन -ुव->b, युवती -ुवती->b,
# भगवानचन्द्र compound-join). Ordered layers:
#   R0 word-level /b/ exception (stem + productive attachments)
#   R0b सुकुमवासी -> b;  R0c exact English-loan stems -> w
#   R1a post-virama conjunct र्व -> b;  R1b other C्व -> w
#   R2 pre-virama व् -> b;  R3 word-initial -> b (English-w loan stems -> w)
#   R4 medial /w/ word set (V8 audit)
#   R4b loan -वार -> w (native day names / परिवार -> b)
#   R5 व+front-vowel matra -> b
#   R6 native suffix families (word-end) -> w;  R7 अव- prefix -> w
#   R8 default -> b
# ---------------------------------------------------------------------------
_VA_MEDIAL_W_EXACT = frozenset({
    # आव- native family (non-deterministic: आवेदन आवेश आवरण are b)
    "आवश्यक", "आवश्यकता", "आवश्यकताको", "आवश्यकतामा", "आवश्यकताभन्दा",
    "आवश्यकीय", "अत्यावश्यक", "अद्यावधिक", "आवर", "आवाज", "आवासीय",
    "आत्मवत्", "यथावत्", "गर्भवती", "कलावती", "सम्भवतः", "सम्भावित",
    "चेतावनी", "जवाफदार", "जवाफदेहिता", "सवाल", "गिरावट", "चुहावट",
    "आविष्कार",  # owner ruling 2026-09-19 (Torture Test): /w/, not /b/
    "जरिवाना", "हवाई", "तवर", "धवल", "लवण", "श्रवण", "श्रवणकुमार",
    "श्रवणशक्ति", "चितवन", "दिवाकर", "दिवान", "एकदिवसीय",
    "नवल", "नवलकिशोर", "नवलपरासी", "नवलपुर", "नवलपुरको", "नवलपुरलगायतमा",
    "रावल", "अग्रवाल", "वंशावली", "सिलवालजी", "गढवाल", "लोकसेवा",
    "समाजसेवा", "सेवा", "सीमावर्ती", "भागवत", "वृद्धावस्था",
    "सम्भावना", "भावना", "भावनाको", "भावनात्मक", "भावनाभन्दा",
    "सम्भावनायुक्त", "सम्भावनामाझ",
    # -ुवा/-ुवात/-ुवाट lexicalized family (सुरुवात, बालुवाटार; गेहूं-type
    # -ुवा nouns) — not a productive suffix, so listed as words
    "सरुवा", "कछुवा", "मरुवा", "करुवा", "भतुवा", "खजुवा", "हलुवा",
    "गहुवा", "चटुवा", "पटुवा", "कटुवा", "छरुवा", "बलुवा", "डडुवा",
    "सुरुवात", "सुरुवातको", "बालुवाटार",
    # English medial loans
    "पावर", "पावरट्रेन", "पावरफुल", "पावरपोइन्ट", "टावर", "नेटवर्क",
    "पासवर्ड", "हार्डवेयर", "सफ्टवेयर", "हवार्ड", "डेवाल्ड",
})

_VA_INIT_W_EXACT = frozenset({
    "वेब", "वेभ", "विग", "विन्डोज", "विन्डसिल्ड", "वान", "वाक", "वाकिङ",
    "वारेन्ट", "वारेन्टमा", "वार्ड", "वार्स", "वाट", "वाटर", "वाटरकलर",
    "वाटरप्रुफ", "वाट्सएप", "वाट्सएपमा", "वासिङ", "वासिङ्टन", "वासिङ्टनमा",
    "वासिङमेसिन", "वाइन", "वाइफ", "वाइपर", "वायर", "वायर्ड", "वाल",
    "वालपेपर", "वार्मअप", "वेल्डिङ", "वेल्डिङमा", "वल्ड", "वल्भ्स",
    "वल्भ्सले", "वेष्ट", "वेष्टमिडस्थित", "वेस्टमिन्स्टर",
    "वकालत", "वकिल", "वजन", "वजनदार", "वरपर", "वटा", "वासेपुर",
    "वाङचुक", "वाङचुकको", "वाङचुकले", "वाकयुद्ध",
})
_VA_INIT_W_PREFIX = ("वेबपेज", "वेबसाइट", "वेबिनार")

# Word-level rule exceptions that must stay /b/ despite an R1/R6 shape
# match (Gold-adjudicated; only the empirically load-bearing entries —
# empty-R0 classification is identical for all other candidate words):
#   दूतावास — -वास family but b (user ruling 2026-09-12)
#   तस्वीर  — स्व conjunct but Persian tasvir, b
# Productive attachments inherit the stem decision (R0 is a stem
# exception, not a surface-string exception): दूतावासको/दूतावासमा/
# दूतावासहरू all stay /b/, exactly like तस्वीरको. Compounds that are not
# productive attachments (e.g. दूतावास+गाउँ) are NOT covered here; they
# fall to the ordinary cascade.
_VA_RULE_B_EXCEPTIONS = frozenset({
    "दूतावास",
    "तस्वीर",
})

# ---------------------------------------------------------------------------
# व package (owner-approved 2026-12-05) -- narrow, Gold + Silver validated
# ---------------------------------------------------------------------------
# Only these English loan stems are hard /w/. A broad loan-prefix rule was
# tried and reverted earlier because it broke वाक्य/विनय/वास्तविक; these
# three stems are exact donor forms and both references agree.
_VA_LOAN_W_STEMS = (
    "फारवेस्ट",   # far-west (Gold + Silver /w/)
    "हार्वर्ड",   # Harvard  (Gold + Silver /w/)
    "वारेन",      # Warren / warrant family (Gold + Silver /w/)
)

# -वार -> /w/ is a LOAN-suffix rule: उम्मेदवार, तलवार, सलवार, सवार,
# शुक्रवार, सिंहदरवार. It is NOT valid for the native day-name family
# (सोमवार/मङ्गलवार/बुधवार are /b/ in the independent cross-check) or for
# परिवार. Those stems stay /b/ explicitly; a blanket -वार rule would flip
# them. -वत् and -वली were left lexical: Gold gives them no gain and the
# blanket shapes break more Silver words than they fix.
_VA_WAR_B_STEMS = (
    "आईतवार", "आइतवार", "सोमवार", "मङ्गलवार", "मङ्लवार", "बुधवार",
    "परिवार",
)

# R0b: सुकुमवासी is /b/ despite the -वास suffix shape (Gold authority).
_VA_SUKUMVAS_B_STEM = "सुकुमवास"


def _va_rule_b_exception(word):
    """True when `word` is an R0 /b/ exception stem, or a productive
    attachment of one (दूतावासको, तस्वीरहरू). The exception is a lexical
    STEM decision, so grammatical attachment must not change the व
    realization (canonical output cannot flip b->w merely by adding a
    case marker)."""
    if word in _VA_RULE_B_EXCEPTIONS:
        return True
    for stem in _VA_RULE_B_EXCEPTIONS:
        if word.startswith(stem):
            rest = _strip_boundary_viramas(word[len(stem):])
            if _is_productive_attachment(rest):
                return True
    return False

_VA_FRONT_MATRAS = frozenset({
    "\u093f",  # ि
    "\u0940",  # ी
    "\u0947",  # े
    "\u0948",  # ै
})

# R6b (owner ruling 2026-11-06): a vowel+वा sequence is /w/, NOT /b/, in
# native phonology — "कुवा, खुवा, रुवा, मेवा are all pronounced as wa".
# ONLY the two matras the owner named are promoted. Evidence (ear-backed rows
# only: Gold + lexicon rows with phones_source=NATIVE), counting every word
# carrying a <matra>वा shape:
#     ु  -> 116 W / 1 B      े  -> 19 W / 2 B     ⇒ 135 W / 3 B overall
# The other matras are deliberately NOT included: ि has 25 W / 13 B
# (परिवार, अनिवार्य, सचिवालय ...), ा has 16 W / 2 B (दूतावास, आवागमन),
# ी has 10 W / 2 B. Promoting those would trade real Gold /b/ rows for guesses.
_VA_W_MATRAS = frozenset((
    "\u0941",  # ु
    "\u0947",  # े
))

# The ONLY three attested /b/ rows carrying this shape. Prefix form (not exact
# match) protects their spelling variants and morphological derivatives:
# अनुवादक/अनुवादन/अनुवादित, बेवारिसे/बेवास्तापूर्ण, देवानगञ्जको. Verified:
# zero attested /w/ rows start with any of these stems.
_VA_W_B_STEMS = frozenset((
    "अनुवाद",    # Gold  अनुवाद   a n u b a: d
    "बेवा",     # Gold  बेवारिस  b e b a: r i s
    "देवानग",  # NATIVE देवानगन्ज d e b a: n g a n j
))


def _va_wa_b_exception(word):
    """True when a <ु/े>वा word belongs to an attested /b/ stem family and
    must keep /b/ despite R6b. Curated from evidence, never from engine output."""
    return any(word.startswith(s) for s in _VA_W_B_STEMS)


def _va_seq(cps, i, pat):
    """True when the tuple `pat` matches cps at index i."""
    if i + len(pat) > len(cps):
        return False
    return tuple(cps[i:i + len(pat)]) == pat


def _va_tail_word_end(cps, i, pat):
    """True when `pat` matches at i AND the word ends at pat's tail —
    allowing a FINAL virama (बलवान् = व+ा+न+्) or a productive attachment
    after the tail (विश्वासको = वास + को; गोठवालाहरू = वाला + हरू).
    Anything else is a compound continuation, NOT the suffix family
    (सचिवालय = सचिव + आलय — the य is internal, so -वाल does not fire)."""
    if not _va_seq(cps, i, pat):
        return False
    j = i + len(pat)
    if j >= len(cps):
        return True
    if cps[j] == VI_RAMA:
        # Allow a word-final virama (the halanta spelling of the suffix:
        # -वान्). A mid-word virama starts a conjunct, so it is not the
        # suffix tail -- EXCEPT when a zero-width non-joiner/joiner follows
        # the virama (भगवान्‌को): the ZWNJ marks a real boundary, and the
        # remainder must still pass the attachment test below.
        k = j + 1
        saw_zw = False
        while k < len(cps) and cps[k] in ("\u200c", "\u200d"):
            saw_zw = True
            k += 1
        if not saw_zw:
            return k >= len(cps)
        rest = "".join(cps[k:]).replace("\u200c", "").replace("\u200d", "")
    else:
        rest = "".join(cps[j:]).replace("\u200c", "").replace("\u200d", "")
    if not rest:
        return True
    if rest in _MORPH_PLURAL or rest in _MORPH_POSTPOSITIONS:
        return True
    if any(rest.startswith(p) for p in _POSTPOS_SET):
        return True
    # Structured productive-attachment grammar (native ruling 2026-09-19,
    # Torture Test): the whole-string prefix test above misses PLURAL-FIRST
    # remainder chains, so -वाला fell back to /b/ before हरूसमेत / हरूको /
    # हरूलाई (सरोकारवालाहरूसमेत). _is_productive_attachment already encodes
    # plural+postposition and postposition+postposition combinations.
    return _is_productive_attachment(rest)


# ---------------------------------------------------------------------------
# व -> /w/ AS A RULE - TRIED AND REVERTED (owner directive 2026-09-28)
# ---------------------------------------------------------------------------
# A host-aware "loan व -> /w/" rule was implemented, measured, and REVERTED.
# It cannot be made correct -- a linguistic reason, not a tuning one: in a
# Devanagari loan the व spells English 'w' (winning), English 'v' (navigation),
# OR English 'b' (business -> बिजनेस /b/), and native तत्सम व is /b/ too
# (अधिवेशन, दस्तावेज, वामपन्थ). The ENDING carries no information about which,
# so no end-anchored predicate can separate them.
#
# Evidence (tools/mine_loan_endings.py, lexicon bypassed -- the Gold ∪ corpus
# neutrality diff CANNOT see this, because governed lexicon rows mask the rule):
#   * best predicate (normalize.has_english_loan_ending) reproduced 146/152
#     target rows but OVER-FIRED on 96 rows whose verified reading is /b/
#     (अधिवेशन महाधिवेशन दस्तावेज वामपन्थ विजनेस ...), and UNDER-fired the 6
#     medial-व loans (सफ्टवेर माइक्रोवेभ स्मार्टवाच ...).
#   * rules._is_foreign_loan_host was worse: +4 native compounds
#     (इन्टरनेटविहीन डिजिटलविरुद्ध पूर्वसर्वोच्च सर्वौच्च).
#   * it broke Gold वीरगन्ज (/b/) and needed a per-word native guard.
# The over-fires were masked ONLY by governed lexicon rows -- so the rule would
# make CORRECTNESS DEPEND ON THE LEXICON, the opposite of shrinking it.
# This is why the owner's 2026-09-09 ruling stands: /w/ knowledge lives in the
# packaged lexicon (TOKEN_OVERRIDE / VA_EXCEPTION rows), one governed row per
# word. Do not re-attempt without a word-level English-source signal.
# ---------------------------------------------------------------------------


def _classify_va(cps, i, tags=None):
    """VA CASCADE V8: the deterministic rule-path realization of the व at
    cps[i]. Returns 'b' or 'w'. Lexicon TOKEN_OVERRIDE rows take precedence
    over this function via lexicon.process()."""
    n = len(cps)
    prev = cps[i - 1] if i > 0 else None
    nxt = cps[i + 1] if i + 1 < n else None
    word = "".join(cps)
    # R0 word-level exceptions (Gold-adjudicated b despite rule shape);
    # productive attachments inherit the stem decision (दूतावासको -> b)
    if _va_rule_b_exception(word):
        return "b"
    # R0b सुकुमवासी family -> b (Gold; -वास shape but native /b/)
    if word.startswith(_VA_SUKUMVAS_B_STEM):
        return "b"
    # R0c exact English-loan stems -> w. Must precede R3 (वारेन is
    # word-initial) and R5 (हार्वर्ड has a front-vowel matra after व).
    if any(word.startswith(s) for s in _VA_LOAN_W_STEMS):
        return "w"
    # R1a र्व conjunct -> b (पूर्व सर्व गर्व निर्वाचन)
    if prev == VI_RAMA:
        if i >= 2 and cps[i - 2] == "\u0930":  # र
            return "b"
        # R1b other conjunct C्व -> w (स्व द्व त्व ज्व क्व ध्व ह्व श्व न्व)
        return "w"
    # R2 pre-virama व् -> b (कर्तव्य भव्य तीव्र)
    if nxt == VI_RAMA:
        return "b"
    # R3 word-initial -> b; English-w loan stems -> w
    if i == 0:
        if word in _VA_INIT_W_EXACT or \
                any(word.startswith(p) for p in _VA_INIT_W_PREFIX):
            return "w"
        return "b"
    # R4 medial /w/ families (V8 audit set)
    if word in _VA_MEDIAL_W_EXACT:
        return "w"
    # R4b post-consonant -वार -> w (loan suffix: उम्मेदवार, तलवार, सवार,
    # शुक्रवार, सिंहदरवार). The र must be LIVE: भेटवार्ता (वार्+ता) is not
    # the -वार suffix. Native day names and परिवार stay /b/ (R4b-b).
    if prev and prev in CONSONANT_BASE and \
            _va_tail_word_end(cps, i, ("\u0935", "\u093e", "\u0930")):
        live_ra = not (i + 3 < n and cps[i + 3] == VI_RAMA)
        if live_ra and not any(word.startswith(s) for s in _VA_WAR_B_STEMS):
            return "w"
    # R5 व + front-vowel matra -> b
    if nxt in _VA_FRONT_MATRAS:
        return "b"
    # R6 native suffix families -> w (word-end or attachment tail)
    if _va_tail_word_end(cps, i, ("\u0935", "\u093e", "\u0932", "\u093e")):  # -वाला
        return "w"
    if _va_tail_word_end(cps, i, ("\u0935", "\u093e", "\u0932")):           # -वाल(्)
        return "w"
    if _va_tail_word_end(cps, i, ("\u0935", "\u093e", "\u0928", "\u093e")):  # -वाना
        return "w"
    if _va_tail_word_end(cps, i, ("\u0935", "\u093e", "\u0928", "\u0940")):  # -वानी
        return "w"
    if _va_tail_word_end(cps, i, ("\u0935", "\u093e", "\u0928")):           # -वान(्)
        return "w"
    if _va_tail_word_end(cps, i, ("\u0935", "\u093e", "\u0930", "\u0940")):  # -वारी
        return "w"
    if _va_tail_word_end(cps, i, ("\u0935", "\u093e", "\u0938")):           # -वास
        return "w"
    if _va_tail_word_end(cps, i, ("\u0935", "\u091f", "\u093e")):            # -वटा
        return "w"
    if prev == "\u0941" and nxt == "\u093e":  # -ुवा family
        j = i + 2
        if j >= n:
            return "w"
        rest = "".join(cps[j:]).replace("\u200c", "").replace("\u200d", "")
        # STRUCTURED attachment test (NOT prefix): 'कोट' must not count as
        # postposition 'को' (नुवाकोट -> nubaaT), while सरुवाको/सरुवाहरू do.
        if _is_productive_attachment(rest):
            return "w"
    # R6b (owner ruling 2026-11-06) — vowel+वा is /w/ EVEN MEDIALLY.
    # The old R6 fired only at word end or before a productive attachment, so
    # झरुवारासीमा read *jh a r u b a: r a: s i m a: and the rule path of
    # जिम्मेवार / नेवार / सुनुवाइ / देवान्स read /b/ — the latter were hidden by
    # GOLD_DERIVED / NATIVE pins (gate blind-spot 9). Pure rule-path capture
    # over 27,026 व-words: 784 rows move /b/→/w/, 17 attested /w/ rows repaired,
    # 0 attested /b/ rows broken; every exception family stays /b/.
    if prev in _VA_W_MATRAS and nxt == "\u093e" and \
            not _va_wa_b_exception(word):
        return "w"
    # R7 अव- prefix -> w (user ruling 2026-09-12)
    if prev == "\u0905" and i == 1:
        return "w"
    # R8 default -> b
    return "b"


# (2026-09-15, audit 3.2) A byte-identical duplicate of this function used to
# sit above the CANONICAL DETERMINISM block. It was dead (Python keeps the
# last binding at module scope) and has been removed; keep this the only def.
def _is_ware_suffix_ya(cps, i):
    """True when the य at cps[i] is the silent glide of the English compound
    suffix -वेयर ("ware"): in सफ्टवेयर -> sapht-wer, the य is a PURE glide
    merging े + र ("wer", /wɛr/), carrying NO separate /a/ (not "we-yar")."""
    if i < 2 or cps[i] != "\u092f":
        return False
    return (cps[i - 2] == "\u0935" and cps[i - 1] == "\u0947"
            and i + 1 < len(cps) and cps[i + 1] == "\u0930")



def _is_curated_w(s):
    """True if the whole word's stem is in _CURATED_W, optionally followed by a
    case suffix / plural marker (बुटवल, बुटवलमा, वेको, इनरूवाको)."""
    for stem in _CURATED_W:
        if s == stem:
            return True
        if s.startswith(stem):
            rest = s[len(stem):]
            if rest in {"हरू", "हरु"}:
                return True
            if any(rest.startswith(p) for p in _POSTPOS_SET):
                return True
    return False


def _curated_w_coda_indexes(s):
    """For a curated-w word, the index of any LIVE consonant that DIRECTLY
    precedes the व glide and must drop its inherent /a/ (the consonant closes
    the preceding syllable before the /w/ onset): बुटवल -> buTwal (the ट is a
    coda before व). Consonants carrying an explicit matra (इनरूवा -> रू, ा) are
    not live and are skipped."""
    idxs = set()
    if not _is_curated_w(s):
        return idxs
    vi = s.find("व")
    while vi != -1:
        if vi > 0 and _is_consonant_base(s[vi - 1]):
            idxs.add(vi - 1)
        vi = s.find("व", vi + 1)
    return idxs

# Perso-Arabic root substrings (v1.2 decision 1): the व of Arabic/Persian و
# (waw) words keeps /w/ without a fragile etymology tagger. Matra-ending
# roots (सवा/हवा/दिवा/जवा/रवा) cannot collide with a conjunct; the
# consonant-ending roots वज/वक are matched WORD-INITIAL only and require the
# FOLLOWING char to NOT be a virama, so conjuncts stay /b/ (वज्र -> bajra,
# वक्र -> bakra, वक्त -> bakt). The word-initial guard keeps native tatsama
# compounds (प्रभावकारी, अवकाश, आवक) on /b/.
_VA_PERSO_ARABIC = ("सवा", "हवा", "दिवा", "जवा", "रवा", "वज", "वक")


def _va_tatsama_suffix_dir(cps, i):
    """Direction for a word-final Tatsama suffix whose onset is व at i:
    'w' for -वान्/-वान (व+ा+न[+्]; v1.2 + va audit 2026-08-11 — spoken Nepali
    realizes -वान् as /w/ universally: भगवान/बलवान्/ऊर्जावान् all w in the
    authoritative Gold, ZERO b counterexample) AND for -वत् (final native
    review 2026-08-12: वत् = wat — आत्मवत् -> aatmawat; the earlier /b/ ruling
    was corrected). None otherwise.
    Orthographic spellings: वत् = व+त+् (3 chars), वान् = व+ा+न+्
    (4 chars), वान = व+ा+न (3 chars, non-halanta variant like भगवान)."""
    n = len(cps)
    if i < 0 or i >= n or cps[i] != "व":
        return None
    if i + 3 == n and cps[i + 1] == "त" and cps[i + 2] == VI_RAMA:
        return "w"  # -वत् -> wat (final native review 2026-08-12)
    if i + 4 == n and cps[i + 1] == "ा" and cps[i + 2] == "न" and cps[i + 3] == VI_RAMA:
        return "w"
    if i + 3 == n and cps[i + 1] == "ा" and cps[i + 2] == "न":
        return "w"
    return None


def _is_perso_arabic_va(s, i=None):
    """True if the व at index `i` belongs to a Perso-Arabic root substring that
    marks it as /w/ (v1.2 decision 1): सवा/हवा/दिवा/जवा/रवा/वज/वक.

    The check is POSITION-AWARE: the substring must contain the व being
    classified. This prevents false matches at compound/suffix junctions
    (विकास+वाला -> the junction स...वा forms a spurious 'सवा', which must NOT
    turn विकास's native initial व into /w/). The matra-ending roots
    (सवा/हवा/दिवा/जवा/रवा) still fire on genuine Perso-Arabic and native
    दिवा "day" compounds (दिवाकर -> diwaakar) as long as the व at i is inside
    the matched substring.

    The consonant-ending roots वज/वक are matched WORD-INITIAL only (वकालत,
    वकिल, वजन) and require the char after the substring to NOT be a virama,
    so conjuncts stay /b/ (वज्र -> bajra, वक्र -> bakra, वक्त -> bakt)."""
    if i is not None:
        # Position-aware: only a substring that contains index i counts.
        for sub in ("सवा", "हवा", "दिवा", "जवा", "रवा"):
            pos = s.find(sub)
            while pos != -1:
                if pos <= i < pos + len(sub):
                    return True
                pos = s.find(sub, pos + 1)
        for sub in ("वज", "वक"):
            if s.startswith(sub) and (len(s) == len(sub) or s[len(sub)] != VI_RAMA):
                if i < len(sub):
                    return True
        return False
    # Backward-compatible whole-string check (position unknown).
    for sub in ("सवा", "हवा", "दिवा", "जवा", "रवा"):
        if sub in s:
            return True
    for sub in ("वज", "वक"):
        if s.startswith(sub) and (len(s) == len(sub) or s[len(sub)] != VI_RAMA):
            return True
    return False


def _is_va_agantuk_suffix(cps, i):
    """True if व at i is the onset of a Persian suffix वाला/वाल/वारी
    (decision 3) appearing word-finally or followed only by a case suffix /
    plural marker. Word-initial व (i==0) is never a suffix."""
    n = len(cps)
    if i <= 0 or i >= n or cps[i] != "व":
        return False
    tail = "".join(cps[i:])
    for suf in _VA_AGANTUK_SUFFIXES:
        if tail.startswith(suf):
            rest = tail[len(suf):]
            if rest == "":
                return True
            if rest in {"हरू", "हरु"}:
                return True
            if any(rest.startswith(p) for p in _POSTPOS_SET):
                return True
    return False


def _is_va_vad_suffix(cps, i):
    """True if व at i is the onset of the -वाद/-वादी suffix (the "-ism"/"-ist"
    derivational ending: राष्ट्रवाद, समाजवादी, हिन्दुत्ववाद) appearing
    word-finally or followed only by a case suffix / plural marker. Native
    review (2026-08-08): the suffix onset व is ALWAYS /b/ (राष्ट्रवाद ->
    raaStrabad, समाजवाद -> samaajbad), never the /v/ that the Perso-Arabic
    root match (रवा/जवा) would otherwise give for राष्ट्र/समाज hosts.
    Word-initial व (i==0) is never a suffix (वाद alone -> baad)."""
    n = len(cps)
    if i <= 0 or i >= n or cps[i] != "व":
        return False
    if i + 3 > n:
        return False
    tail = "".join(cps[i:])
    if not (tail.startswith("वाद") or tail.startswith("वादी")):
        return False
    rest = tail[3:]  # after वाद
    if tail.startswith("वादी"):
        rest = tail[4:]  # after वादी
    if rest == "":
        return True
    if rest in {"हरू", "हरु"}:
        return True
    if any(rest.startswith(p) for p in _POSTPOS_SET):
        return True
    return False


def _is_native_w_whitelist(s, i=None):
    """True if the whole word's stem is in _NATIVE_W_WHITELIST (proper nouns /
    surnames whose व stays /w/ against the Tatsama /b/ default), optionally
    followed by a productive attachment: रावल, रावलले, रावलसमेत, निवासमा,
    आवश्यक. Matched via the controlled attachment grammar. `i` (optional)
    restricts the match to a व inside the stem span (a व inside an attachment
    like विरुद्ध stays on its own rules -> /b/)."""
    for stem in _NATIVE_W_WHITELIST:
        if s == stem:
            return True
        if s.startswith(stem):
            if i is not None and i >= len(stem):
                return False
            rest = _strip_boundary_viramas(s[len(stem):])
            if rest == "":
                return True
            if _is_productive_attachment(rest):
                return True
    return False


def _apply_phonetic_cleanup(tokens):
    """Phonetic-mode post-processing (REDESIGN): a: -> a (optional spoken
    register). The i:/u: and N neutralizations moved INTO the core maps in
    the redesign (they are no longer post-processing — the segmenter never
    emits i:/u:, and ण->N stays DISTINCT by owner ruling).
    """
    result = []
    for t in tokens:
        if t == "a:":
            result.append("a")
        elif t == "a:~":
            result.append("a~")
        else:
            result.append(t)
    return result



def _ohala_internal_schwa(cps, i, _ohala_boundary):
    """
    Ohala internal schwa deletion: a live consonant followed by a
    liquid/glide that begins a new syllable drops its /a/.
    Returns True if schwa should be deleted, False otherwise.

    Only fires for liquid/glide -> liquid/glide neighborhoods (सलवार ->
    salva:r, तलवार -> talva:r, राम्ररी -> ra:mrr i:). Liquid -> STOP coda
    deletion (सरकार -> sarka:r) is handled by _medial_coda_schwa. A liquid
    whose preceding consonant carries its own matra is a syllable onset and
    keeps its /a/ (नियमावली, हरियाली).
    """
    n = len(cps)
    
    # If there are joins and we're at or past the first join, don't apply Ohala rule
    # (restrict to stem only)
    if _ohala_boundary >= 0 and i >= _ohala_boundary:
        return False  # Do not delete via Ohala rule
        
    # Helper to check if a character is a vowel nucleus
    def is_vowel(ch):
        return ch in INDEP_VOWEL or ch in MATRA_TO_VOWEL
    
    # Check if current position has a live consonant
    if i < 0 or i >= n or cps[i] not in CONSONANT_BASE:
        return False  # Not a consonant we can delete schwa from
    # Module 1 liquid-onset guard: when the consonant BEFORE this liquid
    # carries its OWN matra, the liquid is a syllable ONSET and keeps its /a/
    # (नियमावली -> niyamaawali, हरियाली -> hariyaali). Without this guard the
    # liquid would drop /a/ purely because the next consonant is also a liquid.
    # NOTE: no conjunct live-second guard here -- a conjunct liquid followed by
    # a liquid DOES drop its /a/ (राम्ररी -> ra:mrr i:, not ra:mra ri:).
    c1_pos = i - 1
    while c1_pos >= 0 and (_is_matra(cps[c1_pos]) or cps[c1_pos] in (ANUSVARA, CHANDRABINDU, VI_RAMA)):
        c1_pos -= 1
    if c1_pos >= 0 and _is_consonant_base(cps[c1_pos]) and \
            c1_pos + 1 < n and _is_matra(cps[c1_pos + 1]):
        return False
    # Word-initial consonants are always syllable ONSETS (their inherent /a/
    # is never elided unless in a conjunct): गरिएको -> gariyeko (ग keeps /a/),
    # गराउनु -> garaaunu. Loanword patterns like अनलाइन -> anlaain delete the
    # WORD-SECOND consonant न (coda before ल+वोअल), which is unaffected here.
    if i <= 0:
        return False
        
    # Find next consonant (skip matras/nasals/virama)
    j = i + 1
    while j < n and (_is_matra(cps[j]) or cps[j] in (ANUSVARA, CHANDRABINDU, VI_RAMA)):
        j += 1
        
    # If we ran out of characters, no liquid/glide found
    if j >= n:
        return False  # No liquid/glide to trigger Ohala
        
    # Check if the next consonant is a liquid/glide
    if cps[j] not in _LIQUID_GLIDE:
        return False  # Next consonant is not a liquid/glide

    # c+l guard (owner followup 2026-12-17): a live च immediately preceded by
    # another consonant base (e.g. नचलाउन = न+चलाउन, कामचलाउ = काम+चलाउ)
    # keeps its inherent /a/. Deleting it would produce an impossible *c+l
    # onset (नचलाउन -> *n a c l a: u n a); the च is the onset of the चल verb
    # stem, not a coda. Coda च before ल (खर्चलाई, पाँचलाख, टर्चलाइट) has a
    # virama/matra/nasal before it, not a bare consonant base, so it still
    # deletes.
    if cps[i] == "\u091a" and cps[j] == "\u0932" and \
            i > 0 and cps[i - 1] in CONSONANT_BASE:
        return False

    # Check if this liquid/glide is followed by a vowel nucleus
    # (indicating it's likely acting as a syllable onset). Either the liquid
    # DIRECTLY carries its own vowel (राम्ररी -> ra:mrri:, सलवार -> salva:r) --
    # but only when the CURRENT consonant is itself a liquid/glide (a plain
    # consonant before a liquid carrying its own matra keeps /a/: इनरूवा ->
    # inaru:wa:) -- or a vowel follows it after any intervening nasals
    # (अनलाइन -> anlaain, स्वर्णिम -> sarna...).
    if cps[i] in _LIQUID_CODA and _next_char_is_vowel(cps, j):
        # Word-onset glide after an INDEPENDENT vowel is a syllable ONSET and
        # keeps its /a/ (अवरूद्ध -> avaruddha, अवलोकन -> avalokana,
        # अवकाश -> abakaash). Mirrors the _medial_coda_schwa guard: a व that
        # follows an independent vowel (word-onset) keeps /a/.
        if i - 1 >= 0 and cps[i - 1] in INDEP_VOWEL:
            return False
        return True  # Delete schwa via Ohala rule
    k = j + 1
    while k < n and (_is_matra(cps[k]) or cps[k] in (ANUSVARA, CHANDRABINDU, VI_RAMA)):
        k += 1

    # If we found a vowel after the liquid/glide, it's likely an onset
    if k < n and is_vowel(cps[k]):
        return True  # Delete schwa via Ohala rule
        
    return False  # Do not delete via Ohala rule





# Matra + nasal diacritics: characters that can follow a consonant WITHOUT
# blocking a join boundary (vowel signs and nasal marks).
_MATRA_NASAL_SET = set(MATRA_TO_VOWEL.keys()) | {ANUSVARA, CHANDRABINDU}

# Medial (current-consonant C, next-consonant c2) pairs where C is a CONFIRMED
# CODA and drops its inherent /a/ even though the medial default is to RETAIN
# (SPEC R3.1-R3.5 PRONOUNCE; Academy varnavinyas keeps native medial schwas).
# Keyed on (C, c2) because the same (c1, c2) neighborhood can keep or delete
# depending on the current consonant. These are the non-liquid codas; liquid
# codas (र/ल/व/य before a directly vowel-bearing consonant: सरकार, तलवार) are
# handled by the Ohala branch in _medial_coda_schwa.
_DELETE_SCHWA = {
    ("न", "स"),  # सुनसरी    -> sunsari   (nasal coda before sibilant)
    ("ध", "स"),  # लागुऔषधसहित -> ...dh sahit (compound-join coda)
    ("ठ", "म"),  # काठमाडौं  -> kaaThmaaDau (place-name coda)
    ("म", "क"),  # कामकाज    -> kaamkaaj (compound-join coda)
}

# Words where the (म,क) compound coda must NOT fire (native authority
# 2026-08-09): the -क agentive/adjectival suffix (नामक = "named" -> naa-mak,
# म retains) is NOT a compound join, unlike कामकाज (काम+काज) and भीमकुमारी
# (भीम+कुमारी) where the म closes. Checked before the _DELETE_SCHWA pair.
_MCK_KEEP_RETAIN = {"नामक", "संक्रामक", "चमक", "दमक"}

# Curated 4-consonant ECHO / RHYME reduplications (native authority
# 2026-08-09): C₁aC₂ + C₃aC₄ onomatopoeic / echo pairs whose medial consonant
# (the first copy's final) is a CODA and drops its /a/:
#   खटपट -> khat-pat, मखमल -> mak-mal, झलमल -> jhal-mal, हलचल -> hal-chal.
# These are CURATED (not pattern-derived) because a pure C₁==C₃ / C₂==C₄ rule
# also matches non-reduplicative rhyming words (छलफल = chalaphal "discussion",
# लगभग) that must keep the medial. The class is small and closed; new members
# are added here only after native verification (see _is_joined_reduplication).
_ECHO_REDUPLICATION_4 = {
    "खटपट",  # khat-pat
    "मखमल",  # mak-mal
    "झलमल",  # jhal-mal
    "हलचल",  # hal-chal
}

# Module 3 (G2P overhaul, 2026-08-02): curated LOANWORD medial-cluster pairs.
# English-loan words realize these as single onsets (the first consonant drops
# its inherent /a/): लोडसेडिङ ड-स (loadsheding), ट्रान्सफर्मर स-फ (transformer),
# टेक्सटायल/टेक्सटाइल/सबस्टेसन स-ट (textile/substation), बिटकोइन ट-क (bitcoin).
# These fire ONLY for words tagged foreign (lexicon-curated loans), so native
# pairs (सट्टा, कमजोर, बसन) are untouched. The pair is keyed on (C1, C2)
# Devanagari characters, matching _DELETE_SCHWA's convention.
_LOAN_CLUSTERS = {
    ("ड", "स"),
    ("स", "फ"),
    ("स", "ट"),
    ("ट", "क"),
    ("ब", "स"),
    ("न", "ल"),  # डाउनलोड -> daun-loD (download: न closes the first syllable)
    ("ड", "म"),  # ट्रेडमार्क -> TreDma:rk (trademark: ड coda before मा)
    # 2026-08-09 review — more English loanword internal clusters where the
    # first consonant closes before a conjunct second element:
    # REMOVED 2026-09-14 (Phase 2 Track A): ("म","न") and ("ब","म") were both
    # contradicted by the authoritative Gold, and the Gold is the evidence:
    #   * (म,न) — the old note claimed "डायमन्ड -> Daay-manD (म closes)".
    #     The Gold says the OPPOSITE for BOTH spellings:
    #       डायमन्ड  D a: i m a n D  labels [0][1][0]  -> म RETAINS
    #       डाइमन्ड  D a: i m a n D  labels [1][0]     -> म RETAINS
    #     The pair's own EXCEPT (dead-न only) was therefore backwards; removing
    #     the pair fixes डायमन्ड and leaves the live-न case (ग्रिजमन) on the
    #     default RETAIN path it already used.
    #   * (ब,म) — the old note claimed "गूजबम्प -> gu:z-bamp (ब closes)".
    #     The Gold says the opposite: गूजबम्प g u j b a m p labels [0][1][0],
    #     i.e. ज closes and ब RETAINS.
    #   * (ज,ब) added below: it is the pair the Gold actually wants for
    #     गूजबम्प (ज closes before ब). Latent blast radius = 1 word.
    ("ज", "ब"),  # गूजबम्प -> guj-bamp (goosebump: ज closes before बा)
    ("च", "र"),  # फिचर्ड -> phi-c rD (featured: च closes before र्ड;
                # NOTE डिनेचर्ड denatured keeps its a — lexicon override)
    ("ल", "त"),  # वकालत -> va-kaa-lat (Arabic wakalat: ल closes before त)
    # 2026-09-04 F1 loan review — English loans where a medial single
    # consonant closes before a following single consonant (Gold-verified
    # in gold.tsv). These fire ONLY for foreign-tagged words,
    # so native lookalikes are untouched:
    ("भ", "म"),  # मुभमेन्ट -> mu-bh-meNT (movement)
    ("र", "ह"),  # ओभरहेड -> o-bh-ar-heD (overhead: र closes before ह)
    ("ज", "म"),  # ग्रिजमन -> gri-j-man (Guzman: ज closes before म)
    ("ड", "क"),  # पडकास्ट -> paD-ka:sT (podcast: ड closes before क)
    ("प", "स"),  # डिपसिक -> Dip-sik (dipstick: प closes before स)
    ("न", "ट"),  # अनटेस्ट -> an-TesT (untested: न closes before ट)
    ("स", "प"),  # एक्सपर्ट -> eks-parT (expert: क्स closes before प)
    ("ड", "र"),  # अर्डर -> ar-Dr (order: र्ड closes before final र)
    ("द", "न"),  # नर्दन -> nar-dn (Nardan/name: र्द closes before न)
    # 2026-09-07 L1 loan review — Gold-verified loan clusters where a medial
    # single consonant closes before a following single consonant. Fire ONLY
    # for foreign-tagged words (native lookalikes untouched):
    ("ग", "ब"),  # एगबर्ट -> eg-barT (Egbert: ग closes before ब; native ठगबाज
                # ग-ब is NOT foreign so the native compound-suffix path owns it)
    ("न", "प"),  # एनपीसर्ट -> en-pi:sarT (NPSRT loan: न closes before पी;
                # native नपर/गर्नपर्छ are not foreign and keep the न)
    ("भ", "र"),  # एभरेष्ट/एभरेस्ट -> ebh-resT (Everest: भ closes before रे;
                # native भ-र words — देशभरि/निर्भरता — keep the भ via C1)
    ("ढ", "व"),  # गढवाल -> gaDh-wa:l (Garhwal name: ढ closes before वा;
                # va->w policy still applies on top)
    ("प", "म"),  # शिपमेन्ट -> ship-meNT (shipment: प closes before मे);
                # डिपमाइन्ड -> Dip-mainD (DeepMind: प closes before मा)
    ("म", "ल"),  # होमलोन -> hom-lon (home loan: म closes before लो)
    # 2026-09-08 round-3 loan review — Gold अपलोडसमेत = ap-loD-samet: the
    # English 'upload' loan has प closing before लो (u-pload). Fires ONLY
    # for foreign-tagged words; native प-ल sequences (उपलब्ध u-pa-la-bdha,
    # उपलक्ष, पुष्पलाल, अपल) keep the प live. Foreign blast verified empty
    # in the full Setopati corpus + Gold set.
    ("प", "ल"),  # अपलोड -> ap-loD (upload: प closes before लो)
    # 2026-09-14 Phase 2 Track A — two more foreign-only clusters, established
    # by exhaustive foreign-context search over the whole Gold + standalone
    # vocabulary + curated lexicon (4146 candidate words). Each pair is added
    # only after enumerating EVERY foreign word it can fire in:
    ("न", "म"),  # असाइनमेन्ट -> as-sain-meNT, डेनमार्क -> Den-ma:rk
                # (न closes before मे/मा). LATENT blast radius = 2 words
                # {असाइनमेन्ट, डेनमार्क}; both are Gold [0], so 2 fixed.
    ("र", "ल"),  # नेदरल्यान्ड्स -> ne-dar-lya:nDs (Netherlands: र closes
                # before ल्य). LATENT blast radius = 3 words. Two of them
                # (चार्ल्स र्ल, वर्ल्ड र्ल) have a DEAD र, so the pair fires as
                # a no-op there (a dead consonant has no inherent /a/ to
                # suppress) — verified byte-identical output. Only
                # नेदरल्यान्ड्स changes, and it is Gold [1][0][0] -> fixed.
    # 2026-09-15 WS-D loan review (tools/propose_rule.py screened: +5, 0
    # broken, OOV PASS). Foreign-gated medial clusters in English loans whose
    # first consonant closes before the next (Gold-verified):
    ("ट", "म"),  # अपार्टमेन्ट / डिपार्टमेन्ट -> ...T-meNT (apartment)
    ("स", "म"),  # असेसमेन्ट -> a-ses-meNT (assessment)
    ("ट", "ज"),  # पेटजोल्ड -> peT-jolD (Petzold, name)
    ("ट", "स"),  # हटस्पर्स -> haT-spars (Hotspurs: ट closes before स्प)
    # 2026-09-15 WS-D (harness-screened +3/0/OOV PASS), fire ONLY for
    # foreign-tagged words (the new has_english_loan_ending detector tags
    # फेसबुक/मोडलिङ/एथलेट्स् as foreign):
    ("स", "ब"),  # फेसबुक -> phes-buk (facebook)
    ("ड", "ल"),  # मोडलिङ -> moD-ling (modelling)
    ("थ", "ल"),  # एथलेट्स् -> eth-leTs (athlete)
    # 2026-09-19 Torture Test (fix #6) — foreign-gated medial clusters for
    # English loans whose first consonant closes before the next:
    ("प", "ग"),  # अपग्रेड -> ap-greD (upgrade: प closes before ग)
    ("ट", "फ"),  # प्लेटफर्म -> pleT-pharm (platform: ट closes before फ)
    ("ड", "ब"),  # ब्रोडब्यान्ड -> broD-bya:nD (broadband: ड closes before ब)
}

# Loan compound boundary clusters: fire when the word contains an English
# loan marker (ट्र/ड्र/ल्ट्र). These pairs represent consonant boundaries
# between English loan components where the first consonant closes its syllable.
# Gated on the word containing a retroflex cluster to avoid false positives
# on native words like कपडा (प+ड) and कुकुरसहित (स+ह).
_LOAN_COMPOUND_CLUSTERS = {
    ("स", "ह"),  # क्रसहोल्डिङ -> kras-holDing (cross-holding)
    ("प", "ड"),  # स्न्यापड्रेगन -> snyap-Dregan (snap-dragon)
    ("ट", "फ"),  # स्मार्टफोनमा -> smarT-phonmaa (smart-phone)
}
# English loan markers: retroflex consonant clusters in Devanagari. These are
# written as C1+virama+C2 (e.g. र्ट = ra+virama+Ta for "rt" in "smart").
# The check is on the actual Devanagari sequences, NOT reversed English order.
_ENGLISH_LOAN_MARKERS = ("\u0930\u094d\u091f",   # र्ट (smart, part)
                         "\u0930\u094d\u0921",   # र्ड (card, hard)
                         "\u0921\u094d\u0930",   # ड्र (dragon, drive)
                         "\u0932\u094d\u0921")   # ल्ड (hold, field)


def _next_char_is_vowel(cps, pos):
    """True if the character immediately after position `pos` is a vowel
    nucleus (a matra or an independent vowel). Used to decide whether the
    consonant at `pos` directly carries a vowel (i.e. is a live syllable
    onset)."""
    j = pos + 1
    if j < len(cps):
        ch = cps[j]
        if _is_matra(ch) or ch in INDEP_VOWEL:
            return True
    return False


def _is_exact_reduplication(cps):
    """True when `cps` is an EXACT two-half copy (X+X, halves byte-identical),
    e.g. ठमठम, खलखल, थरथर. Used to enforce syllable symmetry across the two
    halves of a joined reduplication."""
    n = len(cps)
    if n < 4 or n % 2 != 0:
        return False
    half = n // 2
    return cps[:half] == cps[half:]


def _medial_coda_schwa(cps, i, join_idx=None, foreign=False, tatsama=False,
                        word=None, exact_redup=None):
    """
    Returns True if schwa should be deleted (coda), False otherwise.

    Default: RETAIN the medial inherent /a/. This matches the Academy
    varnavinyas principle that native words keep their medial schwas and the
    SPEC R3.1-R3.5 rules, which all PRONOUNCE the medial /a/ (e.g. रचना ->
    racana, चकमन्न -> chakamanna). Deletion is the narrow, evidence-backed
    exception:

      0. LOANWORD clusters (Module 3): in a word tagged foreign, a consonant
         that starts a curated foreign cluster (लोडसेडिङ ड-स, सबस्टेसन स-ट,
         बिटकोइन ट-क, ...) drops its /a/ -- _LOAN_CLUSTERS. Takes precedence
         over the conjunct live-second guard below because English loans are
         realized as tight consonant clusters.
      1. A virama between the current consonant and c2 forming a VALID
         conjunct ligature -> delete (cluster formation). (Reached rarely:
         the segment loop handles a directly-following virama as a dead
         consonant.)
      1b. CONJUNCT live-second guard (Module 1): a live consonant that is the
         SECOND member of a conjunct (directly after a virama, e.g. त् य in
         अत्यधिक, द् य in यद्यपि, त् म in बाध्यात्मक) is a syllable ONSET, not
         a coda -- it keeps its /a/. This prevents the over-deletion that the
         liquid-coda rule below would otherwise apply to य/व.
      2. LIQUID CODA (Ohala): the current consonant is a liquid/glide
         (र/ल/व/य) and the following consonant DIRECTLY carries a vowel
         (its own matra or an independent vowel). The liquid closes the
         preceding syllable and drops /a/ (सरकार -> sarka:r, तलवार ->
         talva:r). A liquid before a consonant that is itself word-final or
         before a further consonant is NOT a coda and keeps /a/ (भारत ->
         bhaarat, करणबाट -> karanbata, कमल -> kamal). EXCEPTION (Module 1):
         when the consonant before the liquid carries its OWN matra (नियमावली
         -> नि-य), the liquid is a syllable ONSET and keeps its /a/.
      3. Curated native coda-deletion pairs in _DELETE_SCHWA (non-liquid
         codas at compound joins and place names), where a native speaker
         confirmed the medial consonant is a coda: सुनसरी, काठमाडौं,
         लागुऔषधसहित, कामकाज, उसले.
    """
    n = len(cps)
    if i <= 0 or i >= n - 1:
        return False
    if join_idx is not None and join_idx >= 0 and i >= join_idx:
        return False
    if cps[i] not in CONSONANT_BASE:
        return False

    # (0i) Infinitive suffix -नु (owner ruling 2026-12-05). The verb infinitive
    # ending ...C+नु is a separate morpheme, so the root-final consonant keeps
    # its inherent /a/:
    #     चिप्लनु -> ciplanu   (not ciplnu)
    #     फिस्लनु -> phislanu  (not phislnu)
    #     सम्झनु  -> samjhanu  (not samjhnu)
    #     निस्कनु -> niskanu   (not nisknu),  उम्कनु -> umkanu
    # The four GOLD words of this shape (चाहनु, धनु, रहनु, गरिरहनु) already
    # retain, so this guard is Layer-1 neutral; it only stops the liquid /
    # curated-coda branches below from over-deleting in the non-Gold verbs.
    # A DEAD root (गर्नु, बोल्नु, चल्नु) is NOT affected: its virama sits at
    # i+1, so i != len(cps)-3 and this guard cannot fire.
    if len(cps) >= 3 and cps[-2] == "\u0928" and cps[-1] == "\u0941" \
            and i == len(cps) - 3:
        return False

    # PERF (2026-10-03): the whole-word string is computed ONCE by the
    # caller (_segmental_loop) instead of being rebuilt at every position.
    _w = word if word is not None else "".join(cps)

    # (0j) English "-soft" (owner correction 2026-12-10): the स of a word-final
    # सफ्ट keeps its inherent /a/ -- मेगासफ्ट -> m e g a: s a ph T. The curated
    # (स,फ) loan cluster must not close it: "soft" has a vowel between s and f
    # (सफ्ट), unlike "transformer"/"transfer" where s+f are a true cluster.
    if cps[i] == "\u0938" and _w.endswith("\u0938\u092b\u094d\u091f"):
        return False

    # (3b) Symmetry guard (native ruling 2026-09-19): in an EXACT-copy
    # reduplication X+X, only the FIRST copy's final consonant may close (the
    # CVC.CVC coda rhythm); the second copy must mirror the first, so a
    # _DELETE_SCHWA pair inside the second half must NOT fire. Without this,
    # ठमठम picked up the (ठ,म) काठमाडौं pair on its SECOND ठ -> "Th a m Th m";
    # the guard yields the symmetric "Th a m Th a m" (cf. खलखल/झमझम).
    if i >= len(cps) // 2 and (exact_redup if exact_redup is not None
                               else _is_exact_reduplication(cps)):
        return False

    # --- Dhakal morphology Phase 2 (2026-09-19): upasarga boundary ---------
    # Prakritibhava: prefixation does NOT change the root, so a recognized
    # tatsama upasarga protects its own final inherent /a/ at the prefix-root
    # boundary (सहपाठी, पुनर्निर्माण, अन्तर्जातीय). The prefix list lives in
    # morphology.UPASARGA (single declarative source).
    from . import morphology as _morph
    _pfx = _morph.prefix_of(_w)
    if _pfx is not None and i < len(_pfx):
        _is_tat = (_pfx in _morph.DOUBLE_PREFIXES) or \
            _morph.UPASARGA_REGISTRY.get(_pfx, {}).get("is_tatsama", False)
        if _is_tat and not any(_is_consonant_base(cps[j])
                               for j in range(i + 1, len(_pfx))):
            return False

    # (4) Joined full reduplication fires FIRST (before the following-
    # consonant guard): the CVC.CVC coda rhythm is purely STRUCTURAL, so it
    # applies even when the next syllable is vowel-initial (एकएक = ए-क + ए-क
    # -> ek-ek: the first क closes despite the following ए). Exact copies and
    # the curated echo pairs (see _is_joined_reduplication) both qualify.
    if _is_joined_reduplication(cps, i, _w):
        return True

    # Find next consonant (skip matras/nasals/virama) and remember if we passed a virama
    c2_pos = i + 1
    passed_virama = False
    while c2_pos < n:
        if cps[c2_pos] == VI_RAMA:
            passed_virama = True
            c2_pos += 1
            continue
        if _is_matra(cps[c2_pos]) or cps[c2_pos] in (ANUSVARA, CHANDRABINDU):
            c2_pos += 1
            continue
        break
    if c2_pos >= n or not _is_consonant_base(cps[c2_pos]):
        # No valid following consonant, retain schwa (safer default)
        return False
    c2 = cps[c2_pos]

    # (0b) Loan compound boundary clusters: fire when the word contains an
    # English loan marker (ट्र/ड्र/ल्ट्र) and the consonant pair matches a
    # known loan compound boundary. This avoids false positives on native
    # words like कपडा (प+ड) and कुकुरसहित (स+ह).
    if (cps[i], c2) in _LOAN_COMPOUND_CLUSTERS:
        s_full = _w
        if any(m in s_full for m in _ENGLISH_LOAN_MARKERS):
            return True
    # (0) Foreign loanword clusters (Module 3) -- fires BEFORE the preceding-
    # consonant gate and the conjunct live-second guard: in सबस्टेसन the ब्-स
    # is itself a foreign cluster, and in डाउनलोड the न्-ल is a coda+onset even
    # though the preceding char is the coalesced independent vowel उ (the ा+उ
    # diphthong rule consumed डा+उ as "au"). A curated loan cluster is
    # unambiguous, so it overrides the "needs a live preceding consonant" rule.
    # REMOVED 2026-09-14 (Phase 2 Track A): the (म,न) EXCEPT branch that used
    # to sit here ("only a loan cluster when the न is DEAD — the न्ड of
    # डायमन्ड") is gone, because the pair itself was removed from
    # _LOAN_CLUSTERS: the Gold retains म in BOTH डायमन्ड and डाइमन्ड
    # (D a: i m a n D, labels [0][1][0] / [1][0]). The branch was therefore
    # both dead (no pair can reach it) and backwards (it deleted exactly the
    # case the Gold retains). Deleting it is provably output-neutral.
    # EXCEPT (ड,क): only a LIVE single ड closes before क (पडकास्ट
    # paD-ka:sT); a conjunct-second ड (गोल्डकोस्ट ल्-ड) is a compound
    # boundary keeping its a (golDakosT).
    # EXCEPT (ड,र): the र्ड closes only before a LIVE र (अर्डर ar-Dr,
    # word-final); बिल्डर्स has र्स (dead र in the र्स coda) and keeps
    # the a (bil-Dars).
    if foreign and (cps[i], c2) in _LOAN_CLUSTERS:
        if (cps[i], c2) == ("\u0921", "\u0915") and \
                cps[i - 1] == VI_RAMA:
            return False
        if (cps[i], c2) == ("\u0921", "\u0930") and \
                c2_pos + 1 < n and cps[c2_pos + 1] == VI_RAMA:
            return False
        # EXCEPT (भ,र): the भ closes only before a MATRA-CARRYING live र
        # that starts a fresh syllable (एभरेष्ट/एभरेस्ट: भ-रे, the रे is
        # the 'er' of Everest). A BARE र before another consonant (ओभरहेड
        # भ-र-ह 'over': the र is itself a coda in 'ver', NOT a fresh onset)
        # and a conjunct-second र (गभर्नर्स भ-र्न 'govern') keep the भ's
        # /a/ — the same liveness mirror as the (ड,र) guard.
        if (cps[i], c2) == ("\u092d", "\u0930") and \
                not _next_char_is_vowel(cps, c2_pos):
            return False
        return True

    # Find previous consonant (skip matras/nasals/virama). If there is no
    # preceding consonant (e.g. word starts with an independent vowel), retain.
    c1_pos = i - 1
    while c1_pos >= 0 and (_is_matra(cps[c1_pos]) or cps[c1_pos] in (ANUSVARA, CHANDRABINDU, VI_RAMA)):
        c1_pos -= 1
    if c1_pos < 0 or not _is_consonant_base(cps[c1_pos]):
        # No valid preceding consonant, retain schwa (safer default)
        return False
    if passed_virama:
        return (cps[i], c2) in _VALID_CONJUNCT
    # (1a) HOMORGANIC NASAL CONJUNCT (orthographic, no virama): ङ is a
    # DEPENDENT nasal — it only ever precedes velar stops and NEVER carries
    # inherent /a/ before a consonant. Writers routinely omit the virama, so
    # हङकङ == हङ्कङ, रङगशाला == रङ्गशाला, मङगलबार == मङ्गलबार. The ङ closes
    # the preceding syllable (a coda) and drops its /a/. Guard: ङ carrying its
    # own matra (ङा/ङि) is a syllable onset, not a conjunct. Not extended to
    # ञ/ण/न/म: those DO occur as standalone syllables with /a/ (कमल, जनता).
    if cps[i] == "\u0919" and c2 in _VELAR_STOP and \
            not (i + 1 < n and _is_matra(cps[i + 1])):
        return True
    # (1b-verb) CONJUNCT-FINAL VERB STEM before -नु/-ने (native-ear, E005):
    # a verb infinitive/future built on a conjunct-final stem closes the stem's
    # final consonant (the conjunct second member) as a coda before the -न
    # suffix: पर्खनु/पर्खने -> parkhnu/parkhne [pərkʰnu] (NOT parkhanu).
    # This is the general -नु/-ने/-नेछ/-न forms: पर्खने, पर्खनु, पर्खनेछ,
    # फर्कनु, फर्कने. The conjunct live-second guard below must NOT apply here
    # (that guard is for medial conjuncts like अत्यधिक's त्य, which DO keep
    # their schwa). Trigger: current consonant is a conjunct second member
    # (directly after a virama) and the next consonant is न followed by the
    # -उ/-े/-ेछ verb-suffix vowel.
    if cps[i - 1] == VI_RAMA and c2 == "\u0928" and \
            c2_pos + 1 < n and cps[c2_pos + 1] in ("\u0941", "\u0947"):
        return True
    # (1b) Conjunct live-second guard (Module 1): य/र/ल/व/छ etc. that directly
    # follow a virama are syllable onsets (अत्यधिक त्य, यद्यपि द्य, बाध्यात्मक
    # त्म) -- they keep their /a/ and are never a coda.
    if cps[i - 1] == VI_RAMA:
        return False
    # (2) LIQUID CODA (Ohala): the current consonant is a liquid/glide and the
    # FOLLOWING consonant is a NON-liquid that directly carries a vowel. The
    # liquid closes the preceding syllable and drops /a/ (सरकार -> sarka:r,
    # वीरता -> veertaa, मालखाना -> maalkhaanaa, खेलकुद -> khelkud).
    #   - Trills/laterals र/ल are ALWAYS codas here (सरकार, वीरता, मालखाना),
    #     regardless of whether the preceding consonant carries a matra.
    #   - The glide व is a coda whenever a consonant precedes it (देवता -> devtaa,
    #     प्रभावकारी -> prabhaabkaari, मानवता -> maanabtaa, व्यवहारतः); a व that
    #     follows an independent vowel (word-onset) keeps /a/ (अवकाश -> abakaash,
    #     अवतार -> abataar).
    #   - The glide य is NEVER a rule-2 coda: a live य before a stop keeps /a/
    #     (नियमावली य-म -> niyamaawali); conjunct य (त्य/द्य) is protected by
    #     guard 1b. य-as-/ai/ in foreign loans is the separate Module-3 rule.
    #   - A liquid before a consonant that is itself word-final or before a
    #     further consonant WITHOUT a vowel is NOT a coda and keeps /a/
    #     (भारत -> bhaarat, करणबाट -> karanbata, कमल -> kamal).
    #   - Liquid-before-LIQUID (सलवार ल-व, नियमावली व-ल, राम्ररी र-र) is owned
    #     by _ohala_internal_schwa, which keeps the /a/ when the preceding
    #     consonant carries its own matra.
    # (WS-B, 2026-09-15) Tatsama derivational-suffix layer. Owner ruling: the
    # stem vowels of a Sanskrit suffix survive, so the native coda deletions
    # below (rule 2 liquid/glide coda, rule 2b -तः, rule 3 curated pairs) must
    # NOT fire inside a tatsama derivative (भारतीय bhaaratīya not *bhaartīya;
    # देवता debata: not *debta:). Suppression is gated on the whole word ending
    # in a tatsama suffix; native joins are unaffected (they are join_idx /
    # _DELETE_SCHWA contexts, not suffix-final whole words).
    if tatsama:
        return False
    if c2 not in _LIQUID_GLIDE and _next_char_is_vowel(cps, c2_pos):
        if cps[i] in _LIQUID_CODA:
            return True
        elif cps[i] == "\u0935":  # व coda before a stop (a consonant already
            # PRODUCTIVE -वटा SUFFIX (owner ruling 2026-11-19): Gold वटा =
            # w a T a: (with the व's schwa). In तीसवटा/दसवटा the medial व was
            # treated as a coda and lost that schwa (w T a:). When व is followed
            # by ट + ा and only a productive attachment remains, it is the
            # suffix onset, not a coda — keep the /a/. This is a schwa decision,
            # not a व->b/w decision (which stays lexicon-owned per 2026-09-28).
            if c2 == "\u091f" and c2_pos + 1 < n and cps[c2_pos + 1] == "\u093e":
                rest = "".join(cps[c2_pos + 2:])
                if not rest or _is_productive_attachment(rest):
                    return False
            return True
    # (2b) -तः ablative suffix (native authority 2026-08-09; revised against the
    # authoritative Gold 2026-08-11): the Tatsama suffix -तः (visarga-ending
    # "by means of", e.g. आधारतः "based on") is a real suffix boundary. The
    # authoritative Gold shows the HOST-final behavior is NOT uniform across
    # liquids: a र host-final CLOSES before तः (आधारतः -> a: dh a: r t a,
    # label [0]) while a ल host-final RETAINS (मूलतः -> m u: l a t a,
    # label [1]). The rule therefore fires for र only. Non-liquid host-finals
    # RETAIN (पूर्णतः -> p u: r N a t a, परिणामतः -> ... m t a).
    # NOTE (2026-08-13): ः → ∅ per NSPC Visarga Policy; the trailing H is gone.
    if cps[i] == "\u0930" and c2_pos + 1 < n and \
            cps[c2_pos + 1] == "\u0903" and c2_pos == n - 2:
        return True
    # (3) Curated native coda-deletion pairs (non-liquid codas). Module 8
    # (2026-08-02): suppressed for FOREIGN contexts so a loanword keeps its
    # separating schwa where a native pair would form a cluster (सोसलमा ->
    # sosalma:, not soslma: — the (स,ल) pair stays open in the loan 'social').
    # Native words (उसले -> usle, बस्ला -> busla) are never foreign and are
    # unaffected.
    if not foreign and (cps[i], c2) in _DELETE_SCHWA:
        # (म,क) exception: -क suffix words (नामक -> naa-mak, संक्रामक ->
        # sankraamak) keep the म; the pair only fires for genuine compounds
        # (कामकाज, भीमकुमारी) where the म closes the preceding syllable.
        if (cps[i], c2) == ("म", "क") and "".join(cps) in _MCK_KEEP_RETAIN:
            return False
        # (म,क) agentive -क guard (owner ruling 2026-09-19): the sequence is
        # the agentive/adjectival -क suffix (नियामक, ग्रामक, आक्रामक) when क is
        # word-FINAL or carries only a productive attachment (नियामकको,
        # नियामकले); म then KEEPS its schwa. The pair is reserved for true
        # compounds whose क is followed by lexical material (कामकाज,
        # भीमकुमारी). A written conjunct म्क (धम्की -> dhamki) is unaffected.
        if (cps[i], c2) == ("\u092e", "\u0915"):
            _rest = "".join(cps[c2_pos + 1:])
            if c2_pos == n - 1 or _is_productive_attachment(_rest):
                return False
        # (न,स) word-final guard (sibling branch fresh-crawl fix 2026-12-04):
        # when स is word-FINAL or carries only a productive attachment (पानस,
        # मानस, बोनस, भेनस, वीनस, बिजनस, पानसको), स is itself a dead coda so न
        # MUST keep its vowel (p a: n a s, not p a: n s). Medial compounds/stems
        # where स opens a new syllable (सुनसरी, मनसुनी, विधानसभा, विमानस्थल)
        # keep the coda deletion unchanged.
        if (cps[i], c2) == ("\u0928", "\u0938"):
            _rest = "".join(cps[c2_pos + 1:])
            if c2_pos == n - 1 or _is_productive_attachment(_rest):
                return False
        # (म,क) onset guard: when म is preceded by a consonant WITHOUT a
        # matra between them, it is a syllable ONSET, not a coda. The pair
        # should not fire (दुश्मनसमक्ष: म is onset of समक्ष, not coda before क).
        # But if the preceding consonant carries a matra (भीमकुमारी: भ+ी then म),
        # म is still a coda and the pair fires.
        if (cps[i], c2) == ("\u092e", "\u0915"):
            prev = i - 1
            while prev >= 0 and (cps[prev] == VI_RAMA or
                                 cps[prev] in (ANUSVARA, CHANDRABINDU)):
                prev -= 1
            if prev >= 0 and _is_consonant_base(cps[prev]) and \
                    (prev + 1 >= i or not _is_matra(cps[prev + 1])):
                return False
        # (न,स) conjunct guard: when स is followed by virama (स is part of a
        # conjunct like स्प in वनस्पति), the pair must NOT fire. The (न,स) pair
        # was curated for free-स onsets (सुनसरी -> sunsari) where न closes before
        # a fresh syllable; but before a conjunct the स is NOT a fresh onset and
        # the न must retain its schwa (वनस्पति -> banaspati, not banspati).
        # Echo-nasal extension (native ruling 2026-08-30): when स is followed
        # by the ECHO NASAL ङ carrying a virama (स + ङ + ् in जनसङ्ख्या,
        # जीवनसङ्गिनी), the स is the onset of a closed syllable (saṅ), not a
        # fresh open onset; the न retains (जनसङ्ख्या -> janasaṅkhyā). Only ङ:
        # a NON-nasal-onset म in धनसम्पत्ति still closes the न (dhansampatti,
        # Gold [0]). Free-स words (सुनसरी: स + र + ी) are untouched.
        if (cps[i], c2) == ("\u0928", "\u0938"):
            if c2_pos + 1 < n and cps[c2_pos + 1] == VI_RAMA:
                return False
            if c2_pos + 2 < n and cps[c2_pos + 1] == "\u0919" \
                    and cps[c2_pos + 2] == VI_RAMA:
                return False
        return True
    # (4) Joined full reduplication (CVC.CVC): the first copy's final consonant
    # closes the first syllable and is a coda (थरथर -> tharthar, बारबार ->
    # ba:rba:r). Exact-copy CVC shapes only (see _is_joined_reduplication).
    if _is_joined_reduplication(cps, i, _w):
        return True
    return False   # Default: retain the medial inherent /a/


# Curated non-standard letter-name acronyms whose Devanagari spelling
# doesn't match the strict V-C-V-C-V pattern. Each consonant closes
# (all schwas silent), same as the classic pattern. Expand this set when
# new attested acronyms are found in real Nepali text.
_LETTER_ACRONYM_SET = {
    "एएफसी",      # AFC (Asian Football Confederation)
    # 2026-11-07 (owner ruling): "एफसी is [an] acronym" -> FC, read
    # letter-by-letter e ph s i. The general letter-name test deliberately
    # requires >= 3 units (so a native string starting with a letter-name
    # cannot over-fire), and FC tiles into only TWO units (एफ + सी). It
    # therefore fell through to the ordinary path, which kept a spurious
    # inherent /a/ after फ: e ph a s i. Curating the two-letter acronym here
    # also fixes every case-marked form via `_letter_acronym_len`'s suffix
    # strip (एफसीले -> e ph s i l e, एफसीबाट -> e ph s i b a: T a, ...).
    # Gold control: एएफसी = e e ph s i. Never lower the >= 3 unit threshold.
    "एफसी",       # FC (owner ruling 2026-11-07)
    # Two attested corpus forms whose trailing material is NOT in
    # `_NOUN_MARKING_SUFFIXES` (visarga ः, and the postposition माथि). Curating
    # the whole surface form follows the existing सीएसआरमा precedent. Explicit
    # matras in the trailing material (मा, थि) keep their vowels regardless of
    # the all-final closing, so only the acronym's फ/स close.
    "एफसीः",      # FC: (visarga) - owner's "address all spelling variants"
    "एफसीमाथि",   # FC + माथि (postposition)
    "एनडीआईएस",   # NDIS
    "एमएएच",      # MAH
    "सीएसआर",     # CSR (also handles सीएसआरमा via suffix strip)
    "सीएसआरमा",   # CSR + मा (detected before suffix strip)
    # 2026-10-05 (owner review): ओसीए = OCA (Olympic Council of Asia). The
    # V-C-V-C-V test misses it because सी carries an explicit ी (not a bare
    # consonant), so the ordinary path inserted an epenthetic glide:
    #   o s i y e  ->  o s i e
    "ओसीए",
    # 2026-10-05 (owner review): आईपीएल = IPL (Indian Premier League) and
    # एनटिए = NTA (Nepal Telecommunications Authority). Both are read
    # letter-by-letter (owner ruling 2026-10-05). आईपीएल has an even
    # codepoint count (आ-ई-प-ी-ए-ल = 6) so the odd-length V-C-V-C-V test
    # cannot see it, and the ordinary path inserted the R7.5 glide:
    #   a: i p i y e l  ->  a: i p i e l
    # एनटिए previously reached its correct reading only through a
    # GOLD_DERIVED lexicon pin; listing it here makes that structural.
    "आईपीएल",
    "एनटिए",
    # 2026-12-09 (owner-approved acronym batch, narrow form): the observed
    # defect आईएससीएससी was read on the ordinary path (a: i e s i e s a s i)
    # because the strict V-C-V-C-V alternation does not cover repeated letter
    # names. Curated here so the whole word closes its consonants. The general
    # detector stays greedy + >= 3 units: validated-text pin v22 (आरजेडी =
    # a: r a j e D i) must not move without an owner ruling.
    "आईएससीएससी",
    # 2026-12-09 (owner-approved acronym batch): attested TWO-letter acronyms
    # over the current crawl. The general test stays at >= 3 units (pinned by
    # test_acronym_is_curated_not_a_threshold_change), so these are curated
    # exactly like एफसी. Each is a plain concatenation of two letter names and
    # every one was observed in the 2026-12-09 crawl.
    "आरसी", "आरजी", "आरबी", "आरपी", "आईटी", "आईडी", "आइडी", "आइए",
    "एमटी", "एमबी", "एमभी", "एमडी", "एमजी", "एफजेड", "एफसी", "एक्सटी",
    "एलसी", "एलपी", "टीबी", "टीभी", "टीआर", "बीएस", "बीपी", "भीएस",
    "सीटी", "सीडी", "सीजी", "केके", "केजी", "केसी", "पीएम", "पीआर",
    "पीके", "एचपी", "एचआर", "एनटी", "एनपी", "एससी", "एसी", "एसवाई",
    "जेएन", "जेपी", "जीबी", "डीबी", "ओएस", "एपी", "एआर", "एसपी",
}

# Devanagari letter-names of the Latin alphabet, LONGEST-FIRST so the
# segmentation below is greedy-unambiguous. This is the GENERAL form of the
# letter-acronym test (2026-10-11 owner review): a word whose spelling is
# entirely a concatenation of letter-names IS a letter-by-letter acronym.
# The earlier tests could not see a matra-bearing letter (सी = स + ी breaks the
# codepoint V-C-V-C-V alternation), an even-length acronym (आईपीएलसी = I-P-L-C)
# or a consonant-cluster letter (क्युएफएक्स = Q-F-X).
_LETTER_NAME_UNITS = (
    "आई",      # I  (long ī — आईपीएलसी = I-P-L-C)
    "आइ",      # I  (SHORT i — the same letter, the other common spelling.
               #     2026-10-11 owner item 7: without this, FDI/ISP/IMF/INGO…
               #     silently miss the acronym path and are read by the ordinary
               #     rules, e.g. एफडीआइ -> e ph a D i a: i (spurious /a/).
               #     Measured: 45 corpus words repaired, 0 native words and 0
               #     Gold rows touched — audit/measure_ai_unit_20261011.py.)
    "एक्स",    # X
    "क्यु",    # Q
    "डब्ल्यु",  # W
    "वाई",     # Y
    "जेड",     # Z
    "ओ",       # O
    "एच",      # H
    "एफ",      # F
    "एम",      # M
    "एन",      # N
    "एल",      # L
    "एस",      # S
    "आर",      # R
    "सी",      # C
    "पी",      # P
    "टी",      # T
    "डी",      # D
    "जी",      # G
    "के",      # K
    "जे",      # J
    "भी",      # B / V (both spellings occur: भीएफएक्स = BFX, भीआईपी = BIP)
    "बी",      # B
    "वी",      # V
    "यु",      # U
    "ए",       # A
)


def _letter_name_segmentation(s):
    """Return the list of letter-name units covering ALL of `s`, else None.
    Greedy longest-first; None as soon as a position starts no known unit."""
    units = []
    i = 0
    n = len(s)
    while i < n:
        for u in _LETTER_NAME_UNITS:      # longest-first
            if s.startswith(u, i):
                units.append(u)
                i += len(u)
                break
        else:
            return None
    return units


def _acronym_core_len(cps):
    """Length of the bare (unsuffixed) acronym occupying ALL of `cps`, else 0.
    Either a strict V-C-V-C-V alternation or a curated `_LETTER_ACRONYM_SET`
    member. See `_letter_acronym_len` for the suffix-aware wrapper."""
    n = len(cps)
    if n < 3:
        return 0
    # Classic V-C-V-C-V pattern (original logic)
    if n >= 5 and n % 2 == 1:
        classic = True
        for idx, c in enumerate(cps):
            if idx % 2 == 0:
                if c not in INDEP_VOWEL:
                    classic = False
                    break
            else:
                if not _is_consonant_base(c):
                    classic = False
                    break
        if classic:
            return n
    # Curated non-standard acronyms
    if "".join(cps) in _LETTER_ACRONYM_SET:
        return n
    # General form: the whole word is a concatenation of >= 3 letter-names.
    # Requires >= 3 units so a short native string that happens to start with a
    # letter-name (जेठ -> जे, पीडा -> पी) cannot over-fire; measured ZERO native
    # collateral over the 196,842-type corpus + Gold (2026-10-11).
    units = _letter_name_segmentation("".join(cps))
    if units is not None and len(units) >= 3:
        return n
    return 0


def _letter_acronym_len(cps):
    """Length of the LETTER-BY-LETTER acronym at the START of `cps`, or 0 when
    the word is not an acronym. Returning the LENGTH (not a bool) lets the
    caller scope the letter-by-letter closing to the acronym itself, so a
    suffix's own consonants are pronounced normally
    (सीएसआरहरु -> s i e s a: r h a r u, not ... r h r u).

    The Devanagari script has no explicit letter boundaries, making automatic
    detection of non-standard patterns (एएफसी = AFC, एनडीआईएस = NDIS)
    unreliable. The curated set covers attested acronyms whose Devanagari
    spelling doesn't match the strict V-C-V-C-V pattern.

    A case suffix / postposition attached to an acronym does NOT cancel the
    letter-by-letter reading (ओसीएको -> o s i e k o, एएफसीको -> e e ph s i k o).
    The noun-morphology suffix strip runs LATER, in `_segmental_loop` /
    `_compound_joins`, so the suffixed form has to be recognised HERE.
    Without this the R7.5 glide re-appeared inside the acronym — the same
    defect the hand-written सीएसआरमा set entry used to patch for one word
    (owner ruling 2026-10-05: ओसीए/आईपीएल/एनटिए read letter-by-letter)."""
    m = _acronym_core_len(cps)
    if m:
        return m
    s = "".join(cps)
    # Strip noun-marking suffixes ITERATIVELY: a case marker can stack on a
    # postposition (एमएएच + सम्म + को -> strip को, then सम्म). Return the acronym
    # PREFIX length so the caller closes consonants only inside the acronym.
    for _ in range(3):
        stripped = False
        for suf in _ACRONYM_ATTACH_SUFFIXES:
            if len(s) > len(suf) + 1 and s.endswith(suf):
                stem = s[:-len(suf)]
                if _acronym_core_len(list(stem)):
                    return len(stem)
                s = stem
                stripped = True
                break
        if not stripped:
            break
    return 0


def _acronym_unit_final_idxs(cps, acronym_len):
    """Character indices of the consonants that CLOSE their own letter name
    inside the acronym prefix `cps[:acronym_len]`.

    WHY THIS EXISTS (owner ruling 2026-10-27, native ear: "the /a/ in डब्ल्यु
    is always pronounced"). Inside a letter acronym every consonant is forced
    word-final so each letter reads on its own
    (एमएएच -> e m e e c, no stray /a/). That is right for a ONE-consonant
    letter name, but `डब्ल्यु` ("double-u") is a TWO-syllable name whose first
    consonant ड carries the /a/ of the NAME ITSELF — it is not a letter
    boundary. Forcing it final deleted that /a/:
        डब्ल्युएचओ -> D b l y u e c o    (want D a b l y u e c o)
        जीडब्ल्युएम  -> j i D b l y u e m  (want j i D a b l y u e m)
    so the closing is now scoped to the unit-final consonant only. Every other
    unit has exactly one consonant, so nothing else changes; measured over the
    196,842-word corpus the diff is confined to the `डब्ल्यु` family.

    Returns an EMPTY frozenset when the prefix does not tile into letter names
    (a curated `_LETTER_ACRONYM_SET` member with a non-standard spelling). The
    caller reads that as "no information" and keeps the old all-final
    behaviour, so this helper can only ever relax the closing where the tiling
    is known.
    """
    if not acronym_len:
        return frozenset()
    units = _letter_name_segmentation("".join(cps[:acronym_len]))
    if not units:
        return frozenset()
    idxs = set()
    pos = 0
    for u in units:
        cons = [pos + k for k, ch in enumerate(u) if _is_consonant_base(ch)]
        if cons:
            idxs.add(cons[-1])
        pos += len(u)
    return frozenset(idxs)


def _is_letter_acronym(cps):
    """True when `cps` is a Devanagari LETTER-BY-LETTER acronym. Thin boolean
    wrapper over `_letter_acronym_len` (kept for external callers)."""
    return bool(_letter_acronym_len(cps))


def _is_joined_reduplication(cps, i, word=None):
    """True when `cps[i]` is the FIRST-copy-final consonant of a joined full
    reduplication (X+X written together, e.g. थरथर, सरसर, बारबार, कलकल,
    चकचक). Joined reduplications follow a CVC.CVC coda rhythm: the first
    copy's final consonant closes the first syllable and drops its inherent
    /a/ (थरथर -> tharthar, not tharathar; सरसर -> sarsar). Two shapes:
      * EXACT copies (X+X, halves identical): कलकल, चकचक, थरथर, सरसर, हरहर;
      * CURATED echo/rhyme pairs (C₁aC₂ + C₃aC₄, native authority 2026-08-09):
        the halves are a closed class of attested echo-reduplications that
        share a consonant position — खटपट (ट=ट), मखमल (म=म), झलमल (ल=ल),
        हलचल (ल=ल). These are CURATED, not pattern-derived, because a pure
        C₁==C₃ / C₂==C₄ pattern also matches non-reduplicative rhyming words
        (छलफल = chalaphal "discussion", लगभग) that MUST keep the medial.
    Excluded by construction:
      - dead copies (छन्छन्: the copy-final consonant carries a virama and is
        never reached as a live consonant here);
      - matra-carrying copies (हाहा: no live consonant with inherent /a/);
      - unverified C-C-C copies (पटकपटक) keep the medial default.
    """
    n = len(cps)
    if n < 4:
        return False
    _res = _joined_redup_core(cps, i)
    if _res:
        return True
    # 2026-09-07: a trailing postposition (मा/मै/नै/को...) glued to an
    # exact-copy reduplication (घरघरमै = घरघर + मै) breaks the half-split:
    # the स्टेम halves match only after the postposition is stripped
    # (घ-र-घ-र + म-ै, n=6: cps[:3] != cps[3:]). Strip ONE trailing
    # postposition and retry the copy check on the reduced stem; the coda
    # rhythm belongs to the stem (ghargharmai = ghar-ghar-mai, first copy
    # still closes).
    _s = word if word is not None else "".join(cps)
    for _p in sorted(_POSTPOS_SET, key=len, reverse=True):
        if len(_p) < len(_s) and _s.endswith(_p):
            _stem = _s[:-len(_p)]
            if len(_stem) >= 4:
                return _joined_redup_core(list(_stem), i)
            return False
    return False


def _joined_redup_core(cps, i):
    """Half-split copy check on the exact cps given (no postposition logic)."""
    n = len(cps)
    if n < 4 or n % 2 != 0:
        return False
    half = n // 2
    if i != half - 1:
        return False
    # exact copy (X+X) — both halves byte-identical
    if cps[:half] == cps[half:]:
        # the copy-final consonant (the potential coda slot) must be a base
        # consonant; the copy may START with an independent vowel (एकएक =
        # ए-क + ए-क -> ek-ek) as long as its final member is a consonant.
        if not _is_consonant_base(cps[half - 1]):
            return False
        if not all(_is_matra(c) for c in cps[1:half - 1]):
            return False
        # a leading independent vowel in each copy is fine (एकएक); a leading
        # consonant base is fine too (कलकल). Reject only if the first member
        # is neither (should not happen for a real copy).
        c0 = cps[0]
        if not (_is_consonant_base(c0) or c0 in INDEP_VOWEL):
            return False
        return True
    # curated echo/rhyme 4-consonant pairs (C₁aC₂ + C₃aC₄)
    if n == 4 and all(_is_consonant_base(c) for c in cps):
        return "".join(cps) in _ECHO_REDUPLICATION_4
    return False


def _is_consonant_base(cp):
    return cp in CONSONANT_BASE


def _next_consonant_token(cps, i):
    """Return the canonical consonant token immediately following position i,
    skipping any virama (conjunct join) and matras, stopping at the next base
    consonant. Used by the anusvara assimilation rule. Returns None if none.

    CRITICAL: when the next consonant is itself the SECOND member of a conjunct
    (e.g. the र of त्र), the anusvara place is determined by the conjunct's OWN
    base (त of त्र), NOT by the second member (र). So if position i+1 is a
    virama introducing a conjunct, we return the current base's token (the
    conjunct head), which is what the place map keys on. Without this,
    संत्रास (ं before त्र) would wrongly see 'r' and mis-assimilate."""
    n = len(cps)
    j = i + 1
    # If the next char is a virama, the following base may form a conjunct
    # whose head is the base AT position i (e.g. त् + र). The anusvara at i
    # targets that head (त), so return it.
    if j < n and cps[j] == VI_RAMA:
        return CONSONANT_BASE[cps[i]] if _is_consonant_base(cps[i]) else None
    while j < n:
        cp = cps[j]
        if cp == VI_RAMA:
            j += 1
            continue
        if _is_matra(cp):
            j += 1
            continue
        if _is_consonant_base(cp):
            return CONSONANT_BASE[cp]
        # skip other marks (chandrabindu/anusvara/visarga) and move on
        j += 1
    return None


def _is_matra(cp):
    return cp in MATRA_TO_VOWEL


def _cluster_key(cps, i):
    """Build a cluster key from position i if a conjunct starts there."""
    for length in (5, 4, 3):
        if i + length <= len(cps):
            key = tuple(cps[i:i + length])
            if key in CLUSTER_MAP:
                return key
    return None


# ---------------------------------------------------------------------------
# Bigram heteronym disambiguation (context window, R8 / audit 2026-08-01)
# ---------------------------------------------------------------------------
# A minimal LEFT/RIGHT neighbor window resolves the bare-stem heteronyms whose
# final-schwa decision depends on sentence context. The window applies ONLY to
# this known set; every other word continues to run the pure per-token rule
# engine (U5). Rules are narrow and native-audited:
#   Rule 1 (mid-register imperative): तिमी/तपाईं + {खेल, मान}  -> RETAIN
#            (तिमी खेल -> khela, NOT khel; distinct from तँ bare stem गर/खेल)
#   Rule 2 (verb stem before auxiliary): {खेल, मान, दिन} + aux -> RETAIN
#            (म दिन सक्छु -> dina, NOT din)
#   Rule 3b (तर cream-noun before genitive): तर + {को, का, की} -> RETAIN
#            (तरको -> tara: 'cream' noun, overrides conjunction DELETE default).
#            तिर's homograph is owned by the CLR registry (clr.py), not R8.
# This is NOT a sequence tagger and NOT lexicon context pronunciations; it is
# a bounded bigram rule set for a fixed vocabulary.
_HETERO_VERB_STEMS = {"खेल", "मान", "दिन"}
_HETERO_IMP_STEMS = {"खेल", "मान"}
_MID_PRONOUNS = {"तिमी", "तपाईं"}
_AUX_PREFIXES = ("सक्", "पर्", "चाह")
_AUX_WORDS = {"छ", "छु", "छन्"}
_GENITIVE_POST = {"को", "का", "की"}
_CTX_PUNCT = set("।,;.!?\"'()[]{}:/\u2013\u2014\u2018\u2019\u201c\u201d")


def _norm_ctx(tok):
    """Normalize a neighbor token: NFC + strip surrounding punctuation."""
    if tok is None:
        return None
    t = str(tok).strip()
    t = t.strip("".join(_CTX_PUNCT))
    t = _nz.NFC(t)
    return t or None


def bigram_context_override(word, prev=None, nxt=None, window=None):
    """Return (branch, retain, note) if a bigram rule resolves a known
    heteronym; else None. `word` must be NFC-canonical; prev/nxt are the raw
    neighbor surfaces (punctuation is stripped before comparison).

    window (§26, 2026-09-03): optional ordered same-clause pre-context
    surfaces from text.phonemize_text. Forwarded to CLR only; the legacy R8
    bigram rules stay purely bigram.

    CLR (Contextual Lexical Resolution) runs FIRST: the declarative registry
    in nspc/core/clr.py resolves the pronunciation-sensitive homographs
    (बस/तार/खोल/भर/झर/छुट/दल/बालेन/तिर) via bounded context. The legacy R8
    bigram rules (खेल/मान/दिन/तर/तिर) run second for backward compatibility.
    The SHARED generic classifier (nspc/core/context_clr.py, workflow §13) runs
    last for every VERIFIED-but-unregistered verb stem: a HIGH-confidence
    contextual noun/verb decision alters output; every other category preserves
    the U5 fallback. Engine and tools/validate_text.py consult the same
    classifier, so what is reported is what is produced (§14).
    """
    from . import clr as _clr
    from . import context_clr as _ctxcls
    _clr_res = _clr.resolve(word, prev=prev, nxt=nxt, window=window)
    if _clr_res is not None:
        branch, retain, note, _aid = _clr_res
        return (branch, retain, note)
    s = _nz.canonicalize(word)
    p = _norm_ctx(prev)
    n = _norm_ctx(nxt)
    if s in _HETERO_IMP_STEMS and p in _MID_PRONOUNS:
        # Object-position guard (mixed-occurrence audit 2026-08-02 + SOV finite
        # verb guard): a bare stem IMMEDIATELY followed by another verified
        # bare verb stem (तिमी खेल खेल) OR a non-auxiliary finite verb (तिमी
        # खेल जित्यौ, तिमी मान राख्यौ) is the OBJECT NOUN, NOT an imperative ->
        # DELETE. Auxiliaries (तिमी खेल सक्छौ) stay verb + aux -> RETAIN.
        if n is not None and (
            n in _ctxcls.VERIFIED_VERB_STEMS
            or (_ctxcls.is_finite_verb_form(n)
                and not n.startswith(_AUX_PREFIXES)
                and n not in _AUX_WORDS)
        ):
            return ("C6", False,
                    "object noun before a verb -> DELETE (R8 Rule 1 object guard)")
        return ("C2-IMP", True,
                "mid-register imperative (तिमी/तपाईं) -> RETAIN (R8 Rule 1)")
    if s in _HETERO_VERB_STEMS and n is not None and \
            (n.startswith(_AUX_PREFIXES) or n in _AUX_WORDS):
        # R8 Rule 2 noun-context guard (native review 2026-08-02, Part D): with
        # a genitive postposition (उसको मान छ -> maan) or an attributive
        # adjective (आज राम्रो दिन छ -> din) on the PREVIOUS word the surface
        # is a noun head, not a verb before its auxiliary -> DELETE. A
        # demonstrative prev (यो खेल छ -> khel, "this is a game") likewise
        # reads as a noun head before the copula. Genuine verb cases keep
        # RETAIN (म दिन सक्छु -> dina, तिमी दिन सक्छौ -> dina, यो खेल सक्छु ->
        # khela "can play this").
        if p is not None and (any(p.endswith(x) for x in _GENITIVE_POST)
                              or p in _ctxcls.ADJECTIVE_NOUN_PRE
                              or (n in _AUX_WORDS
                                  and p in _ctxcls.DEMONSTRATIVES)):
            return ("C6", False,
                    "noun head before copula/auxiliary -> DELETE "
                    "(R8 Rule 2 noun-context guard)")
        return ("C2-INF", True,
                "verb stem before auxiliary -> RETAIN (R8 Rule 2)")
    # R8 Rule 3b — तर cream-noun before a genitive postposition DELETES
    # (तरको -> tar). The common conjunction 'but' (-> tara, RETAIN) is the
    # default; the rare noun 'cream' is the context-driven DELETE variant.
    # (Reversed 2026-08-09 by native authority: pick the more-common-in-usage
    # reading as default.) तिर's homograph is fully handled by the CLR registry.
    if s == "तर" and n in _GENITIVE_POST:
        return ("C3-CONJ", False,
                "तर cream-noun before genitive -> DELETE (R8 Rule 3b, reversed)")
    # Generic CLR (shared classifier, §13/§14): HIGH only alters output.
    _g = _ctxcls.classify_context(s, prev=p, nxt=n)
    if _g["category"] == _ctxcls.GENERIC_CLR_HIGH:
        return (_g["branch"], _g["retain"], "generic CLR: " + _g["note"])
    return None


def _host_final_live(host):
    """R7 mirror (liveness): whether the HOST's final consonant carries a live
    inherent /a/ STANDALONE per U5, EXCLUDING the C6-P postposition exemption.

    The postposition C6-P branch is a standalone-only artifact: clitics like
    तिर/बाट/सँग are 'retained' in isolation (tira, baTa, sãga) yet attach to a
    following suffix via their coda (तिरको -> tirko, बाटको -> batko, सँगले ->
    sangle). So postposition-final hosts are NEVER live at a join.

    Every other U5 branch (C5b aspirate सुख/दुख, C3 particle अब, C6-YR
    य-final साहित्य) reflects real phonological liveness, so the host KEEPS
    its join schwa before a suffix (सुखको -> sukhako, दुखले -> dukhale,
    अबहरू -> abaharu). A dead-final host (कलम/घर/दिन/विकास) drops it
    (कलमले -> kalamle, घरहरू -> gharharu, विकासको -> vikasko).
    """
    _tags = _nz.auto_tag(host)
    if _tags["post"]:
        return False
    # Honor a CLR word's standalone final-schwa decision (its DEFAULT analysis
    # when no context is supplied): a CLR DELETE default means the host drops
    # its join schwa (बसबाट -> basba:Ta), a CLR RETAIN default keeps it
    # (बालेनले -> ba:lenale). This keeps R7 host-syncope consistent with the
    # isolated CLR reading instead of the bare U5 default.
    from . import clr as _clr
    _cr = _clr.resolve(host)
    if _cr is not None and not _cr[1]:
        return False
    from .u5_reference import u5
    _branch, _retain, _note = u5(host, _tags)
    return _retain


def _is_foreign_loan_host(word):
    """True when `word` is a foreign-loan HOST at a join: either a curated
    foreign loan with donor_schwa=False (lexicon) OR a rule-detected English
    loan coda (र्स/न्स/म्स, र्ट/न्ट/ल्ड/स्ट, ल्याण्ड) OR a conjunct-final
    loan stem ending in C+virama+च (इन्च, बेन्च — zero native counterexamples
    in the full Setopati corpus). Such hosts are NEVER phonologically live at
    a join — they drop their join schwa before postpositions even when the
    orthography ends in a dead-consonant conjunct."""
    # Action 4 (owner directive 2026-09-25): loan-classifier lane. A host that
    # STARTS with a high-confidence English stem (इन्टर / स्मार्ट / माइक्रो / एप
    # / वेब / डिजिटल / सफ्ट / हार्ड / युज[र]) or ENDS in an English affix
    # (-मेन्ट / -सिप / -पार्क / -ावर) is a foreign loan and drops its join
    # schwa. The CLUSTER family (normalize.LOAN_CLUSTER_SIGNATURES) is
    # deliberately NOT consulted — its retroflex half drops 3 validated pins
    # (इन्फ्रास्ट्रक्चरमा, पोडकास्टरले, स्ट्याटसमा). Stems are START-anchored
    # because "contains" false-flagged the native जलवायुजन्य (वा|युज|न्य).
    # Screened: L1 3566/3566 + full pytest green.
    #
    # 2026-09-30: the orthographic marker set now lives in ONE place —
    # nspc.core.loan_detector (ENGINE_HOST_MARKERS) — shared with the OOV
    # resolver (tools/auto_resolve_loans.is_loan) so the two consumers can no
    # longer drift (Batch-18 had to re-sync them by hand). is_engine_loan_host()
    # is EXACTLY the set this function used to inline; the delegation is
    # behaviour-neutral (verified: 0 diffs / 29,910 outputs).
    from . import loan_detector as _ld
    if _ld.is_engine_loan_host(word):
        return True
    # Conjunct-final loan stem: C+virama+च at word end (zero native examples
    # in the Setopati corpus for words NOT in the curated native exclusion set).
    # The exclusion set contains native Sanskrit-derived words ending in च
    # (खर्च=expense, मार्च=March, उच्च=high, सर्वोच्च=highest) that must NOT
    # be classified as foreign loan hosts.
    _NATIVE_CH_END_EXCLUDE = {"खर्च", "उच्च", "सर्वोच्च"}
    _w_cps = list(word)
    if (len(_w_cps) >= 3 and _w_cps[-1] == "\u091a"
            and _w_cps[-2] == VI_RAMA
            and word not in _NATIVE_CH_END_EXCLUDE):
        return True
    from .lexicon import default as _default_lex
    _ent = _default_lex().lookup(word)
    if _ent is None:
        return False
    _t = _ent.get("tags", {})
    return bool(_t.get("foreign")) and not _t.get("donor_schwa", True)


def _host_drops_at_join(host, join):
    """R7 mirror formula: whether the HOST's final consonant's inherent /a/
    drops at a compound/suffix join. A host drops its join schwa iff it is
    POLYSYLLABIC (more than one base consonant / independent vowel) AND its
    final consonant is DEAD standalone per U5 (liveness via _host_final_live),
    OR it ends in a virama dead consonant. Monosyllabic single-base hosts keep
    their /a/ at the join (संवाद -> samva:d, मलाई -> malai); a virama conjunct
    (सम्म -> sam.ma) keeps too.

    Module 7 (2026-08-02): a curated FOREIGN loan host (donor_schwa=False)
    ALWAYS drops its join schwa before the postpositions/suffixes ले, सँग,
    माथि, लगायत — overriding the virama-backed-join keep. A conjunct-final
    proper-noun loan like ट्रम्प otherwise reads as a native C1 conjunct RETAIN
    and keeps an over-vocalized /a/ (ट्रम्पले -> Trampale). Native conjunct
    hosts (बर्दघाट बर्द) are untouched by the foreign check.

    Verified against the seed lexicon: live-final hosts keep their schwa before
    suffixes (सुखको -> sukhako, दुखले -> dukhale, अबहरू -> abaharu,
    साहित्यले -> sahityale), dead-final hosts drop it regardless of their
    orthographic syllable count (कलमले -> kalamle, घरहरू -> gharharu,
    दिनहरू -> dinharu, विकासको -> vikasko, तिरवाला -> tirva:la:,
    सरकारवाला -> sarka:rva:la:, नेपालको -> nepalko).

    VALIDATION (2026-09-15, full-Gold measurement, owner ruling on the -ता
    family): the two-clause formula above is CONFIRMED and is the rule the
    owner independently described. Restricted to the 47 Gold -ता words whose
    host is itself a Gold word, "host keeps iff host-final is live
    standalone" (the `_host_final_live` clause) predicts Gold 44/47 = 93.6%,
    versus 22/47 = 46.8% for a pure syllable-count rule. Of the 3 misses,
    2 are still engine errors (एकता, जनता) and 1 (वीरता) is already covered
    by a LEX-SCHWA override. The 3 are lexical exceptions in Gold, not
    evidence against the rule.
    """
    _host_bases = sum(1 for c in host if _is_consonant_base(c) or c in INDEP_VOWEL)
    if _host_bases <= 1:
        return False
    if _is_foreign_loan_host(host):
        return True
    if join > 0 and host[join - 1] == VI_RAMA:
        return False
    if host.endswith(VI_RAMA):
        return True
    if _host_final_live(host):
        return False
    return True


# ---------------------------------------------------------------------------
# Standalone-word vocabulary for the general decomposable-join rule.
# Loaded once from the packaged standalone_words.tsv (Gold-derived
# master lexemes). Used ONLY to decide whether an orthographic split
# host|guest is a real compound of two attested words.
# ---------------------------------------------------------------------------
_STANDALONE_VOCAB = None


def _standalone_vocab():
    """Lazily load the attested standalone-word set.

    FAILS LOUDLY. `standalone_words.tsv` is a REQUIRED packaged runtime
    resource (see nspc/core/resources.py, "Failure policy": *a required
    resource that is missing or corrupt must raise clearly*). This function
    previously caught every exception and returned an empty set, which
    silently disabled the general decomposable compound-join rule for every
    word while still returning plausible phones - precisely the silent
    continuation the resource layer forbids. `read_text` already raises with
    an actionable message, so the exception is allowed to propagate.
    """
    global _STANDALONE_VOCAB
    if _STANDALONE_VOCAB is None:
        from . import resources as _res
        _v = set()
        _txt = _res.read_text("standalone_words.tsv")
        for _ln in _txt.splitlines():
            _ln = _ln.strip()
            if not _ln or _ln.startswith("#"):
                continue
            _w = _ln.split("\t")[0].strip()
            if _w:
                _v.add(_w)
        _STANDALONE_VOCAB = _v
    return _STANDALONE_VOCAB


def _general_decomposable_join(s):
    """2026-09-11 general compound-join rule. If the canonical word splits at
    an akshara boundary as HOST|GUEST where BOTH are attested standalone
    words, the guest is >= 2 aksharas, and the pair is not preserve-listed,
    register the host's final-consonant join with the standard R7 mirror
    formula (_host_drops_at_join). Returns the host-final index to mark as a
    join, or -1 when no general split applies.

    Scope guards:
      * longest-host split only (first split from the RIGHT: shortest guest),
        one boundary per word — the outer suffix loop already handled the
        registered suffix/postposition families.
      * the split must sit at a LIVE consonant (host-final C with inherent
        /a/) — virama-final hosts have no join schwa to delete.
      * preserve-listed (gold-verified linking-RETAIN) families are exempt.
    """
    voc = _standalone_vocab()
    if not voc or len(s) < 4:
        return -1
    n = len(s)
    # guest candidates from shortest (2 chars) to longer; take the FIRST
    # (shortest guest = longest host) valid split only.
    for glen in range(2, n - 1):
        guest = s[n - glen:]
        if guest not in voc:
            continue
        k = n - glen
        host = s[:k]
        if host not in voc or len(host) < 2:
            continue
        if (host, guest) in _JOIN_PRESERVE_PAIRS:
            return -1
        # Tatsama linking guests force host-RETAIN (see class comment): GDJ
        # must not register a drop join at these suffix-like elements.
        if guest in _JOIN_TATSA_LINKING_GUESTS:
            return -1
        # Postposition-carrying guests are not true second members: a vocab
        # hit like मन्त्रालयले (inflected form of मन्त्रालय) must not make
        # गृहमन्त्रालयले split as गृह|मन्त्रालयले — the real boundary is
        # गृह+मन्त्रालय followed by the ले postposition, which the suffix
        # loop already peels. Require the guest to be a bare content word.
        if any(guest.endswith(_p) and len(guest) > len(_p)
               for _p in _POSTPOS_SET):
            continue
        # host-final live consonant?
        j = -1
        for jx in range(len(host) - 1, -1, -1):
            if _is_consonant_base(host[jx]) and \
                    (jx + 1 >= len(host) or host[jx + 1] != VI_RAMA):
                j = jx
                break
        if j < 0:
            continue
        # an independent vowel or non-matra char between join C and split?
        for kk in range(j + 1, len(host)):
            if host[kk] not in _MATRA_NASAL_SET:
                j = -1
                break
        if j < 0:
            continue
        if not _host_drops_at_join(host, j):
            return -1
        return j
    return -1


# ---------------------------------------------------------------------------
# WS-G (2026-09-15): named post-segmental stages extracted from segment().
# These are the R7.5/R7.6 passes that run after the segmental loop; each is a
# pure transform over the token list `out` (plus the dead-र position set), so
# extraction is behaviour-preserving and covered by
# tools/segment_snapshot.py (Gold x 3 eval modes, byte-identical gate).
# ---------------------------------------------------------------------------
_GLIDE_HOST = {"a", "a:", "i", "u", "e", "o",
               "a~", "a:~", "i~", "u~", "e~", "o~"}


def _r75_glide_epenthesis(out, dead_r_positions, is_acronym):
    """R7.5 — Epenthetic glide (hiatus resolution): Nepali forbids a bare V+V
    hiatus across a morpheme boundary; a vowel directly followed by /e/
    surfaces an intervocalic [j] glide (गरिएको -> gariyeko, भए -> bhaye).
    Diphthong hosts (ai/au) do not take the glide, and neither does a
    NASALISED /e/ (the trigger is the exact token "e", so पढाएँ -> ... a: e~).
    A nasalised HOST still does (भासिँएको -> ... s i~ y e k o) — the
    `_GLIDE_HOST` set lists a~ / i~ / u~ / e~ / o~ deliberately. The glide
    token is "y"; "j" is the affricate ज. Returns (out, dead_r_positions)
    with the dead-र positions shifted past every inserted glide."""
    _gi = 1
    while _gi < len(out):
        if out[_gi] == "e" and out[_gi - 1] in _GLIDE_HOST and not is_acronym:
            out.insert(_gi, "y")
            # A glide insertion shifts every recorded dead-र token position
            # that comes after it (R7.6 consults this set later).
            dead_r_positions = {d + 1 for d in dead_r_positions if d >= _gi}
            _gi += 1
        _gi += 1
    return out, dead_r_positions


def _r76_r_epenthesis(out, dead_r_positions, foreign):
    """R7.6 — र-onset schwa epenthesis, SCOPED to the progressive-participle
    suffix -रहेको/-रहेछ/-रहेका: a bare र before a bare ह whose NEXT token is
    'e' is an ONSET and gains an epenthetic /a/ (गरिरहेको -> g a r i r a h e k o,
    not *r h). Guards: the र must be LIVE (not a dead coda र् in
    dead_r_positions: पर्खेर parkhera stays), and a FOREIGN word's bare "r h e"
    is an English coda cluster (ओभरहेड), never the participle suffix.
    Returns (out, dead_r_positions)."""
    _ei = 0
    while _ei < len(out) - 2:
        if out[_ei] == "r" and out[_ei + 1] == "h" and \
                out[_ei + 2] == "e" and _ei not in dead_r_positions and \
                not foreign:
            out.insert(_ei + 1, "a")
            # The inserted schwa shifts any later dead-र token position.
            dead_r_positions = {d + 1 for d in dead_r_positions if d > _ei}
            _ei += 2
        else:
            _ei += 1
    return out, dead_r_positions


def _segmental_loop(cps, n, out, tags, retain, is_postposition,
                    join_idxs, host_drops, cc_coda_idxs, forced_coda,
                    dead_r_positions, _foreign_host, _acronym_len,
                    compound_continuation):
    """WS-G (2026-09-15): the segmental character loop extracted from
    segment(). Walks `cps`, builds canonical tokens in `out`, and records
    dead-र positions. Reads the U5 decision (`retain`), the join state
    (`join_idxs`/`host_drops`/`cc_coda_idxs`), the prefix guards
    (`is_postposition`/`_foreign_host`/`_acronym_len`/`forced_coda`) and
    the flags (`tags`/`compound_continuation`). Mutates `cps`, `out` and
    `dead_r_positions` in place and returns them. Behaviour-preserving;
    gated by tools/segment_snapshot.py."""
    # PERF (2026-10-03): hoisted out of the per-character loop. The word
    # string, the first-join boundary and the exact-reduplication flag are
    # loop invariants; rebuilding them per position made the scan O(n^2).
    _word = "".join(cps)
    _ohala_boundary = min(join_idxs) if join_idxs else -1
    _exact_redup = _is_exact_reduplication(cps)
    # Hoisted: the acronym's letter-final consonants (see the helper). Empty
    # when the acronym prefix does not tile into letter names, in which case
    # the old "close every consonant" behaviour is kept.
    _acronym_close = _acronym_unit_final_idxs(cps, _acronym_len)
    i = 0
    while i < n:
        cp = cps[i]

        # 1) independent vowel (initial)
        if cp in INDEP_VOWEL:
            out.append(INDEP_VOWEL[cp])
            i += 1
            continue

        # 2) conjunct cluster?
        ckey = _cluster_key(cps, i)
        if ckey is not None:
            tokens = list(CLUSTER_MAP[ckey])
            # ---- क्ष छ्य CHARTER (2026-09-08 redesign) ------------------
            # क्ष -> छ्य (chhy) in ALL positions, context-refined:
            #   medial/final: क् coda + छ + य-glide  (पक्ष p a k ch y a,
            #                कक्षा k a k ch y a:, शिक्षा s i k ch y a:)
            #   word-INITIAL: क dropped            (क्षमा ch y a m a:)
            #   + matra:      glide slot replaced by the matra vowel
            #                (क्षेत्र ch y e t r a; chhyetra == chhetra in
            #                synthesis — glide sub-phonemic after [tʃʰ])
            #   क्ष्य (य live): live य supplies the y; cluster emits k ch only
            #                (लक्ष्य l a k ch y a = lakchhya)
            #   क्ष्म (ष dead): NO glide (a glide cannot sit in a consonant
            #                cluster): लक्ष्मी l a k ch m i = lakchhmi
            # The base CLUSTER_MAP row is ["k", "ch", "y", "a"]; the context
            # adjustments happen HERE, before the generic matra/virama logic.
            if ckey == ("\u0915", "\u094d", "\u0937"):
                nxt_cp = cps[i + len(ckey)] if i + len(ckey) < n else None
                # word-initial: drop the क coda (क्षमा -> chhyama).
                # compound_continuation: the क्ष opens a compound's second
                # element (नेवार+क्षत्री) — it is NOT a word onset, so the
                # क coda stays (charter block at _COMPOUND_CONTINUATIONS).
                # OWNER RULING 2026-12-02: restore the original क्ष glide.
                # The 11-30 ruling covered ONLY क्षे -> छे; the 12-01
                # generalisation to every matra was an agent inference and is
                # reverted. Medial क्ष + matra reads k ch y + vowel
                # (कक्षा k a k ch y a:), word-initial reads ch y + vowel
                # (क्षेत्र ch y e t r a). cha and chya are different
                # pronunciations. क्ष् + ् (लक्ष्मी/लक्ष्य) is not a matra.
                # word-initial: drop the क coda (क्षमा -> chhyama).
                # compound_continuation: the क्ष opens a compound's second
                # element (नेवार+क्षत्री) — it is NOT a word onset, so the
                # क coda stays (charter block at _COMPOUND_CONTINUATIONS).
                # OWNER RULING 2026-12-02 (refined): क्षा keeps the glide
                # (सुरक्षा surakchya); EVERY OTHER matra drops it
                # (क्षेत्र chetra, कक्षि kachhi). cha and chya differ.
                # OWNER RULING 2026-12-06 (late): ONLY क्षा retains the क coda
                # (कक्षा = kakchya, सुरक्षा = surakchya). EVERY other क्ष
                # form is just ch (chhy): पक्ष pakchhya -> p a ch y a,
                # दक्षिण -> d a ch i N, शिक्षक -> s i ch y a k, निक्षेप ->
                # n i ch e p, लक्ष्य -> l a ch y a, लक्ष्मी -> l a ch m i.
                # This supersedes the 2026-12-02 "medial keeps k" refinement.
                if nxt_cp == "\u093e" and _is_matra(nxt_cp):
                    tokens = ["k", "ch", "y", "a"]
                elif _is_matra(nxt_cp):
                    tokens = ["ch", "a"]
                # क्ष् + live य (लक्ष्य): the live य carries the y — drop
                # the cluster's glide and let the य supply it. The trailing
                # 'a' pop below (virama guard) removes the inherent vowel.
                elif nxt_cp == VI_RAMA and i + len(ckey) + 1 < n and \
                        cps[i + len(ckey) + 1] == "\u092f":
                    tokens = ["ch", "a"]
                # क्ष् + म (क्ष्म, लक्ष्मी/लक्ष्मण/सूक्ष्म): half-क्ष closes
                # before म and the glide is dropped; no क coda.
                # The generic virama pop below removes the trailing 'a'.
                elif nxt_cp == VI_RAMA and i + len(ckey) + 1 < n and \
                        cps[i + len(ckey) + 1] == "\u092e":
                    tokens = ["ch", "a"]
                else:
                    tokens = ["ch", "y", "a"]
            # If the conjunct is immediately followed by a dependent vowel
            # (matra), that matra REPLACES the conjunct's inherent /a/ (e.g.
            # त्र + ई -> "tri", not "trai"; प्र + े -> "pre", not "prae"). Drop
            # the trailing 'a' we would otherwise have emitted so the matra
            # (handled in step 4) supplies the vowel instead.
            nxt = cps[i + len(ckey)] if i + len(ckey) < n else None
            if nxt is not None and _is_matra(nxt) and tokens and tokens[-1] == "a":
                tokens.pop()
            # Fix (2026-08-09): when the conjunct's final member is itself DEAD
            # (a virama + consonant follows, e.g. न्ड् in झुन्ड्याइएको -> ड्+य),
            # drop the conjunct's trailing /a/ just like a dead consonant in step 3.
            # The dead ड् surfaces as a coda: झुन्ड्याइएको -> jhuNDyāiyeko (NOT
            # jhuNDayāiyeko). झुन्ड (word-final न्ड) still RETAINS (native C1).
            # Applies to EVERY conjunct when its second member is dead — including
            # single-phoneme क्ष (लक्ष्य -> l a ch y a = lachya, क्ष=[tʃʰ]) and
            # liquid-र conjuncts (ग्र्याजुएट -> g r y a: = gryā, महालक्ष्मी ->
            # mahālachmi) — matching the Google-review standard that a dead
            # conjunct member closes as a coda (cluster not broken).
            if nxt is not None and nxt == VI_RAMA and \
                    tokens and tokens[-1] == "a":
                tokens.pop()
            # Fix 5+ (2026-07-24): if the cluster is the FINAL item AND U5
            # says DELETE on the L_NEG / foreign conjunct-final class
            # (C1-Lneg / C5 with conjunct-final), drop the trailing 'a'.
            # E.g. मञ्च -> m a N c   (NOT m a N c a).
            if nxt is None and not retain and tokens and tokens[-1] == "a":
                tokens.pop()
            # Module 8 (2026-08-02): the dental न्-ड conjunct that spells the
            # English "-land" calque (ल्यान्ड) must realize the ड as a coda
            # exactly like the retroflex ण्-ड, which is NOT a conjunct and so
            # flows through step 3 where the join logic and the (ड,स) foreign
            # loan cluster apply. A न्-ड conjunct directly preceded by the
            # sequence ल ् य ा IS the -ल्यान्ड suffix ड (orthographically
            # unique to the -land loan; कल्याण's ल्य conjunct is ल ् य, not
            # न ् ड, and इन्डस्ट्री's न्ड has i<4 so the guard never fires).
            # When a consonant follows -- a postposition join (इंग्ल्यान्डका,
            # स्कटल्यान्डको) or the Netherlands-style plural tail (नेदरल्यान्डस्,
            # नेदरल्यान्ड्स) -- the ड is a coda and its inherent /a/ drops.
            _is_land_dd = (ckey == ("\u0928", "\u094d", "\u0921") and i >= 4 and
                           "".join(cps[i - 4:i]) == "\u0932\u094d\u092f\u093e")
            if _is_land_dd and tokens and tokens[-1] == "a":
                _nxt_idx = i + len(ckey)
                while _nxt_idx < n and cps[_nxt_idx] == "\u094d":
                    _nxt_idx += 1
                if _nxt_idx < n and _is_consonant_base(cps[_nxt_idx]):
                    tokens.pop()
            # R7-JOIN ON A CONJUNCT-FINAL HOST (2026-09-03, loan-suffix gate
            # fix): when the recorded R7 join lands on the conjunct's own
            # final consonant (host ends in a CONJUNCT: ग्राउन्ड+मा, बसपार्क+
            # को, बैङ्क+हरू), this step-2 path never consults the join
            # suppression that step 3 applies — the conjunct's trailing /a/
            # was resurrected before the suffix (ग्राउन्डमा -> g r au N D a
            # ma:, wrong). The R7 loop records the join index as the LAST
            # consonant base of the host; for a conjunct-final host that is
            # the cluster's second member (ड of न्ड, क of र्क/ङ्क). If the
            # join position falls INSIDE this cluster (== the final member)
            # and the host drops there, the cluster's trailing /a/ drops —
            # mirroring the step-3 suppression exactly.
            if tokens and tokens[-1] == "a" and join_idxs:
                _last_c = ckey[-1]
                _join_pos = i + len(ckey) - 1
                if _join_pos in join_idxs and host_drops.get(_join_pos):
                    tokens.pop()
            # ज्ञ-host closure at a join (Gold V3 2026-09-07): a host whose
            # final conjunct is ज्ञ closes it before a consonant-initial
            # suffix — the ज्ञ's trailing /a/ drops (विज्ञहरू -> bigy-haru:,
            # विज्ञका -> bigy-ka:, विज्ञप्ति -> bigyapti), mirroring the
            # शेर/सेन joined-closure pattern. Standalone ज्ञ finals RETAIN
            # (यज्ञ -> yagya, बिशेषज्ञ -> bishesagyaa, C1); only the JOIN
            # closes. Gold-clean: every ज्ञ+suffix Gold pin closes.
            if ckey == ("\u091c", "\u094d", "\u091e") and tokens and \
                    tokens[-1] == "a" and i + len(ckey) < n and \
                    _is_consonant_base(cps[i + len(ckey)]):
                tokens.pop()
            out.extend(tokens)
            i += len(ckey)
            continue

        # 3) consonant base
        if _is_consonant_base(cp):
            loan_diph = False  # Module 3: य->/i/ already supplies a vowel
            if cp == "व":  # Devanagari 'व'
                # VA CASCADE V8 (user-approved 2026-09-12, 99.89% on the
                # 873-occurrence Gold audit — 872/873 exact; full derivation
                # in audit/va_occurrences.tsv + va_final.py):
                #   R1a conjunct र्व -> /b/ (पूर्व सर्व गर्व निर्वाचन)
                #   R1b other conjunct C्व -> /w/ (स्व द्व त्व ज्व क्व ध्व)
                #   R2 pre-virama व् -> /b/ (कर्तव्य भव्य तीव्र)
                #   R3 initial -> /b/; English-w loan stems -> /w/
                #   R4 word lexicon (medial /w/ families — engine now
                #       RULES these: आवाज गिरावट गर्भवती ... per V8 audit)
                #   R5 व + front-vowel matra (ि ी े ऐ) -> /b/
                #   R6 native suffix families: -वाल(ा), -वान(्), -वाना,
                #       -वानी, -वार(ी), -वास, -वटा, वस्था, -ुवा -> /w/
                #   R7 prefix अव- -> /w/ (user ruling 2026-09-12)
                #   R8 default -> /b/
                # Exceptions carried as lexicon rows (retained from the
                # VA-LEXICON architecture): तस्वीर (स्व→b, Persian),
                # हार्वर्ड (र्व→w, English), प्रस्तावना (ावना→b),
                # आईतवार (वार→b, user-ruled days family).
                va_cls = _classify_va(cps, i, tags)
                out.append(va_cls)
            elif cp == "\u092d":  # Devanagari 'भ' (bh)
                # R7.1 REPEALED (native-speaker override): voiced aspirates are
                # retained post-vocalically in standard Nepali (सुबोध=subodh,
                # अनुभव=anubhab, सुलभ=sulabh). No de-aspiration.
                out.append("bh")
            else:
                # Module 3 loanword phonotactic: in a foreign word, य after a
                # long -ा matra before a consonant realizes the English /ai/
                # diphthong as /i/ (टेक्सटायल -> TekSTa:il, स्टायल -> sTa:il).
                # Native words (कायम, न्याय, माया) are never foreign, so they
                # keep य as /j/.
                if cp == "य" and tags.get("foreign") and i > 0 and \
                        cps[i - 1] == "\u093e" and i + 1 < n and \
                        _is_consonant_base(cps[i + 1]):
                    out.append("i")
                    loan_diph = True
                else:
                    # -वेयर ("ware") silent-glide य (2026-08-09): in
                    # सफ्टवेयर -> sapht-wer the य is a pure transition into
                    # र ("wer", /wɛr/), so it emits NO token (not "we-yar").
                    if _is_ware_suffix_ya(cps, i):
                        pass  # य silent; े + र carry the syllable
                    else:
                        out.append(CONSONANT_BASE[cp])
            nxt = cps[i + 1] if i + 1 < n else None
            if nxt == VI_RAMA:
                # dead consonant (halanta): no inherent vowel; skip virama.
                # A dead र् is a CODA (e.g. पर्खेर = प र् ख ...), NOT the live
                # onset of the -रहेको suffix — R7.6 must not epenthesize on it.
                if cp == "र" and out and out[-1] == "r":
                    dead_r_positions.add(len(out) - 1)
                i += 2
                continue
            if nxt is not None and _is_matra(nxt):
                # followed by a matra: the matra supplies the vowel, so do
                # NOT add the inherent 'a'. The matra is emitted in step 4.
                i += 1
                continue
            if nxt is not None and nxt in INDEP_VOWEL:
                # Independent vowels अ (U+0905), आ (U+0906), ऋ (U+090B)
                # REPLACE the consonant's inherent /a/ (e.g. न+अ -> n).
                #
                # 2026-09-30 (owner IPA review): ई (U+0908) and ऊ (U+090A) were
                # ALSO in this replace set — an ASYMMETRY, because इ/ई collapse
                # to one token 'i' and उ/ऊ to one token 'u' (length is not
                # contrastive — README). The 2026-09-19 native ruling already
                # made इ/उ RETAIN (भ+इ -> "bh a i"); ई/ऊ must behave the same.
                # Gold evidence: नभई -> n a bh a i (the ONLY Gold row with a
                # consonant directly before independent ई) RETAINS. So ई/ऊ now
                # fall through to the ordinary schwa decision exactly like इ/उ.
                if nxt in ("\u0905", "\u0906", "\u090b"):
                    # VOWEL-JOIN GUARD (merged 2026-12-05). The REPLACE /
                    # coalesce behaviour is right in general (न+अ -> n), but
                    # two cases must RETAIN the host /a/:
                    #   1) a WORD-INITIAL consonant before independent अ/आ/ऋ
                    #      (negative prefix न: नआउने -> n a a: u n e), and
                    #   2) a registered join whose HOST keeps its final /a/
                    #      (host_drops[i] is False: वर्षअघि -> b a r s a a gh i).
                    # Dropping hosts (दिन/त्यस/यस, host_drops True) keep the old
                    # REPLACE path unchanged. Falling through lets the schwa
                    # decision append the host /a/, then the next iteration
                    # emits the independent vowel.
                    _keep_host_a = (i == 0) or (
                        i in join_idxs and not host_drops.get(i, False))
                    if not _keep_host_a:
                        i += 1
                        continue
                # इ/ई (U+0907/U+0908) / उ/ऊ (U+0909/U+090A) after a live
                # consonant base RETAIN the inherent /a/ (native ruling
                # 2026-09-19, Torture Test fix #1): भ+इ -> "bh a i" (bhaireko),
                # ग+इ -> "g a i", भ+ई -> "bh a i" (भई, 2026-09-30). Falls
                # through so the ordinary schwa decision runs — a registered
                # compound join still drops it. _INDEP_VOWEL_DELETE lists the
                # genuine compound boundaries where the old delete is kept.
                if nxt in ("\u0907", "\u0908", "\u0909", "\u090a") and \
                        _word in _INDEP_VOWEL_DELETE:
                    i += 1
                    continue
            # live consonant with inherent /a/ UNLESS it is the FINAL consonant
            # and U5 decided DELETE (C6/C0/C1-Lneg), OR it is the host-final
            # consonant at a compound join (R7), OR it forms a medial cluster
            # with the following consonant (R7-general: fricative+stop etc.).
            # A word-final visarga (ः) is silent per NSPC Visarga Policy
            # (2026-08-13) and does not host a schwa slot, so a consonant
            # directly before a word-final ः counts as word-final for the
            # schwa decision. तः-final words (मूलतः) likewise: the त closes
            # (label [1]) and the visarga is silent (∅).
            # NATIVE RULING (2026-09-03, visarga retention): a word ending in
            # a TATSAMA ADVERBIAL visarga ending — तः/शः/नः/यः — RETAINS the
            # pre-visarga schwa (क्रमशः -> kramasha, पुनः -> puna, प्रायः ->
            # praaya, मूलतः -> mu:lata). All 27 ः-final Gold words and all 12
            # corpus ः-words carry these endings (zero counterexamples).
            # Decorative ः after ANY other consonant (headline colon
            # उछालः -> ucha:l; foreign title डकः -> Dak) keeps the old
            # silent-drop behavior — the native ruling applies only to the
            # genuine Tatsama endings.
            _visarga_final = (i == n - 2 and cps[i + 1] == "\u0903")
            _tatsama_visarga = _visarga_final and cps[i] in (
                "\u0924",   # त:  मूलतः, विशेषतः, अन्तः, परिणामतः
                "\u0936",   # श:  क्रमशः
                "\u0928",   # न:  पुनः
                "\u092F",   # य:  प्रायः, असम्भवप्रायः
            )
            is_final = (i == n - 1) or (_visarga_final and not _tatsama_visarga)
            # LETTER ACRONYM (2026-08-09, native authority): a strict
            # V-C-V-C-V letter sequence (एनआरएनए = N-R-N-A) is read
            # letter-by-letter with EVERY consonant closing (e n a: r e n e),
            # not as a continuous word. Force its consonants word-final —
            # but only the UNIT-FINAL consonant of each letter NAME
            # (2026-10-27): डब्ल्यु is a two-syllable name, so its ड keeps the
            # /a/ of the name itself (डब्ल्युएचओ -> D a b l y u e c o).
            # See `_acronym_unit_final_idxs`.
            # Scoped to the ACRONYM ITSELF (`i < _acronym_len`), never to a
            # trailing case suffix — otherwise सीएसआरहरु would close the ह of
            # हरु (... r h r u instead of ... r h a r u).
            _in_acronym = bool(_acronym_len) and i < _acronym_len
            if _in_acronym and (not _acronym_close or i in _acronym_close):
                is_final = True
            # An acronym's letters close even when the word carries a case
            # suffix. U5 returns C6-P / RETAIN for ANY word ending in a
            # postposition string, and that word-global retain would otherwise
            # leave a stray /a/ inside the acronym:
            #   एएफसीको -> e e ph a s i k o   (want e e ph s i k o)
            #   एमएएचको -> e m a e e c k o    (want e m e e c k o)
            # Owner ruling 2026-10-05 (ओसीए/आईपीएल/एनटिए read letter-by-letter).
            _retain_eff = retain and not _in_acronym
            medial = False
            if not (is_final and not _retain_eff) and i not in join_idxs:
                # Ohala internal schwa deletion: a live consonant followed by a
                # liquid/glide that begins a new syllable drops its /a/.
                medial = _ohala_internal_schwa(cps, i, _ohala_boundary)
                # Fix 5+ generalized medial-coda rule: any consonant C1
                # preceding a vowel-bearing C2 becomes a coda and drops /a/.
                if not medial:
                    medial = _medial_coda_schwa(
                        cps, i, _ohala_boundary,
                        foreign=bool(tags.get("foreign")) or _foreign_host,
                        tatsama=_tatsama.is_tatsama_suffixed(_word),
                        word=_word, exact_redup=_exact_redup)
            # `is_postposition` is True for ANY word ending in a postposition
            # string, so a case-marked ACRONYM (एएफसीको) would otherwise be
            # exempted from the letter-by-letter closing and keep a stray /a/
            # (e e ph a s i k o). The acronym flag overrides that exemption —
            # every letter of the acronym still closes (owner ruling 2026-10-05).
            if (is_final and not _retain_eff
                    and (not is_postposition or _in_acronym)) or \
                    (i in join_idxs and host_drops.get(i, False)) or medial or \
                    loan_diph or i in forced_coda or \
                    _is_ware_suffix_ya(cps, i):
                pass  # suppress inherent /a/
            else:
                out.append("a")
            i += 1
            continue

        # 4) matra (dependent vowel)
        if _is_matra(cp):
            # C-C join syncope (Gemini review #3, #1 संवाददाता): at a compound
            # join, a HOST-final matra vowel is dropped and the host's final
            # consonant becomes a coda. संवाद ends in दा (matra आ); before the
            # consonant-initial दाता the आ is suppressed -> संवाददाता ->
            # sambad da:ta: (not samba:da:). Scoped STRICTLY to the curated
            # cc_coda_idxs joins so stable-vowel hosts like टोपी (टोपीवाला ->
            # topiivaalaa, keeping ई) are never affected.
            if (i - 1) in cc_coda_idxs:
                _nxt2 = cps[i + 1] if i + 1 < n else None
                if _nxt2 is not None and _is_consonant_base(_nxt2):
                    i += 1
                    continue  # suppress the matra: host final consonant -> coda
            # R9 REPEALED 2026-09-15 (owner ruling — Option A: strict
            # composition).
            #
            # R9 (native-ear audit 2026-08-08) coalesced, in words flagged
            # foreign (tags["foreign"] or _foreign_host):
            #     ा + इ/ई  ->  "ai"   (अनलाइन -> anlain, मोबाइल -> mobail)
            #     ा + उ/ऊ  ->  "au"   (डाउन -> daun)
            #
            # The owner ruled that EVERY word must follow the engine's base
            # character mapping: one written unit -> one phone.  ा is "a:",
            # इ/उ are "i"/"u", so ा + इ composes to "a: i" and ा + उ to
            # "a: u".  R9's coalescence is not part of that mapping.
            #
            # Two things forced the decision:
            #
            # 1. The trigger was never one auditable signal.
            #    auto_tag("राउन्ड")["foreign"] is False, yet R9 fired on it.
            #    डाइमन्ड / मोबाइल / साइकल / भ्वाइस / ग्रेनाइट / ताइवान /
            #    इसराइली are English loans that were never tagged foreign, so
            #    they split; हाउस split while साउथ coalesced.
            #
            # 2. Gold contradicted itself on ाइ.
            #    अनलाइन (id 8)        = a n l ai n
            #    अनलाइनखबर (id 1615)  = a n l a: i n kh a b a r   <- same word
            #    साइकल (id 949)       = s a: i k a l
            #    मोटरसाइकल (id 2697)  = m o T a r s ai k a l      <- same substring
            #    डाइमन्ड (id 371)     = D a: i m a n D
            #    माइन्ड (id 726)      = m ai n D                  <- both English
            #    Removing R9 makes every one of those internally consistent.
            #
            # MEASURED (authoritative Gold, 3566 rows). Two stages, because
            # the Gold was corrected in the same change:
            #
            #   stage 1 — repeal R9 alone, Gold untouched:
            #       FIXED 1 (राउन्ड) / BROKE 22, accuracy 3360 -> 3339
            #   stage 2 — correct the 22 offending Gold rows + 2 lexicon rows
            #             (वाइफ, हाइकर्स) + their 2 Gold rows to the
            #             compositional value:
            #       accuracy 3339 -> 3361
            #
            # NET vs the pre-repeal baseline: 3360 -> 3361 (FIXED 1 /
            # BROKE 0), allowlist 206 -> 205.  The accuracy gain is only +1
            # because 24 of the 25 moved rows were moved in Gold as well —
            # the real win there is that the Gold stopped contradicting
            # itself, not a raw accuracy rise.  Do not quote "+23".
            #
            # Backup of this file:
            # nspc/core/rules.py.pre_r9repeal_20260915.bak
            #
            # Do NOT reintroduce a ा+इ / ा+उ coalescence here.  If English
            # loans need the diphthong, that is a Gold/lexicon decision, not a
            # rule that silently fires on an unreliable tag.
            out.append(MATRA_TO_VOWEL[cp])
            i += 1
            continue

        # 5) nasalization
        if cp == CHANDRABINDU:
            # Chandrabindu (ँ): PURE vowel nasalization. No consonant is
            # realized; the preceding vowel is marked nasal (~). e.g. सँ -> sa~,
            # सँगै -> sa~ + gai = "sagai" (न silent). Rule-based, distinct from
            # anusvara below.
            if out and out[-1] in _inv.VOWELS and not out[-1].endswith("~"):
                out[-1] = out[-1] + "~"
            else:
                out.append("a~")  # rare: standalone chandrabindu
            i += 1
            continue
        if cp == ANUSVARA:
            # Anusvara (ं) — TWO DISTINCT MECHANISMS:
            #
            # MECHANISM A — Pancham-varna / Parasvarna sandhi:
            #   Underlying सम् before STOP-class consonants surfaces as the
            #   corresponding fifth nasal (Pancham):
            #     क-वर्ग (कखगघङ) -> ng   (संगीत = sangit)
            #     च-वर्ग (चछजझञ) -> n    (संज्ञ = sangy)
            #     ट-वर्ग (टठडढण) -> N    (संढ = saNdh..)
            #     त-वर्ग (तथदधन) -> n    (संतति = santati)
            #     प-वर्ग (पफबभम) -> m    (संभव = sambhav)
            #   This is inherited sandhi behavior, NOT a lexical exception.
            #
            # MECHANISM B — Canonical शिरविन्दु (non-stop default):
            #   ं before non-stop consonants (यरलवशषसह) defaults to m.
            #   Source: Bhattarai, "तत्सम शब्दमा शिरविन्दु".
            #   Only verified spoken lexical/family overrides may diverge.
            #   IMPORTANT: श/स/ह are NOT stop-class. Their n/ng realizations
            #   in specific words (अंश, संसार, सिंह) are LEXICAL EXCEPTIONS,
            #   not Pancham-varna assimilation.
            #
            # MECHANISM C — Word-final anusvara -> nasalized vowel:
            #   औं/ौं -> ãu (काठमाडौं = kaThamãu, गरौं = garãu)
            #   ऐं/ैं -> ãi (हैं = hãi)
            #   ईं/ऊं/आं -> ã/ĩ/ũ (long vowels)
            nxt_cons = _next_consonant_token(cps, i)
            if nxt_cons is None:
                # Word-final anusvara
                # (2026-09-15) Lexical overrides fire FIRST here too: a ruled
                # word-final nasal surfaces as the consonant, not as vowel
                # nasalization. Verified tatsama cases एवं -> e b a m and
                # स्वयं -> s w a y a m (Gold) would otherwise nasalize the
                # preceding inherent /a/ (e b a~ / s w a y a~). The medial
                # branch below already consults this map; the word-final
                # branch did not, so the overrides were silently unreachable
                # for word-final ं.
                _ws_final = _word
                if _ws_final in _ANUSVARA_LEXICAL_OVERRIDES:
                    out.append(_ANUSVARA_LEXICAL_OVERRIDES[_ws_final])
                # Check if previous token is a diphthong or long vowel
                elif out:
                    prev = out[-1]
                    # Diphthongs
                    if prev.startswith("au"):
                        out[-1] = "au~"
                    elif prev.startswith("ai"):
                        out[-1] = "ai~"
                    # Long vowels (REDESIGN: i:/u: collapsed — only a: remains)
                    elif prev == "a:":
                        out[-1] = "a:~"
                    # Short vowels
                    elif prev in ["i", "u", "a", "e", "o"]:
                        out[-1] = prev + "~"
                    else:
                        # Fallback to dental n (stray word-final ं after a
                        # consonant; no vowel to nasalize and no following
                        # stop to target — dental [n] is the native default)
                        out.append("n")
                else:
                    out.append("n")
            else:
                # Diphthong nasalization (2026-08-15): when anusvara directly
                # follows the diphthong matra ौ (au) and is word-final OR
                # followed by a liquid/glide (not a stop or nasal), nasalize
                # the vowel. भेटौंला (ौ+ं+ल) -> bhetau~laa.
                # खर्बौंको (ौ+ं+क) -> standard homorganic before stop.
                # काठमाडौंमा (ौ+ं+म) -> standard homorganic before nasal.
                # ौ/औ + ं = UNCONDITIONAL nasalized diphthong au~ (2026-09-10
                # user orthography ruling). The correct spelling of the
                # गरौं/जाऔं verb class and काठमाडौं place-name class is ँ
                # (गरौँ, जाऔँ, काठमाडौँ); ं here is ALWAYS an interchangeable
                # misspelling of ँ. Orthographic principle: ं (शिरबिन्दु)
                # is legitimate only before CONSONANTS (pancham-varna +
                # शिरबिन्दु m before ह र ल व श ष स ज्ञ); after a diphthong
                # it can only mark vowel nasalization. The nasalization is
                # a property of the stem vowel and survives suffix attach:
                #   गरौंला/गरौँला = g a r au~ l a:
                #   काठमाडौंको = k a: Th m a: D au~ k o   (was au ng ko)
                #   जाऔंला/जाऔँला = j a: au~ l a:           (was au m la)
                #   गौंथली = g au~ th a l i                 (was au n)
                # NOTE the boundary: ै/ऐ + ं (बैंक = b ai ng k) is a REAL
                # homorganic coda (Pancham before क-वर्ग) and stays.
                if i > 0 and cps[i - 1] in ("\u094c", "\u0914") and out \
                        and out[-1].startswith("au"):
                    out[-1] = "au~"
                    i += 1
                    continue
                # ै/ऐ + ं = ँ-pronunciation (user ruling 2026-09-10):
                # native/dialectal words spelled with ं after ै/ऐ are
                # ALWAYS spoken with vowel nasalization — भैंसी, रुपैंया,
                # गलैंचा, अलैंची, पैंसट्ठी = ai~, never a consonant nasal.
                # EXCEPTION: before क-वर्ग the loanword velar coda is REAL
                # (बैंक/टैंक = ङ्क adaptation of English [æŋk], same
                # principle as सङ्गीत) — Pancham ng applies there.
                if i > 0 and cps[i - 1] in ("\u0948", "\u0910") and out \
                        and out[-1].startswith("ai") \
                        and nxt_cons not in ("k", "kh", "g", "gh", "ng"):
                    out[-1] = "ai~"
                    i += 1
                    continue
                # PARSING ORDER (mechanisms are distinct, not one generic map):
                #
                # 1. Lexical spoken overrides — verified exceptions where
                #    contemporary Nepali diverges from canonical m.
                #    These are independent of Pancham-varna; they apply in
                #    non-stop environments (यरलवशषसह) where canonical m
                #    would otherwise fire.
                #
                # 2. Word-final anusvara -> nasalized vowel (handled above).
                #
                # 3. Pancham-varna (stop classes): ं before stops inherits
                #    the class nasal. This is sandhi, NOT a lexical exception.
                #
                # 4. Canonical शिरविन्दु: ं before non-stops -> m (default).
                word_surface = _word
                _ov = _ANUSVARA_LEXICAL_OVERRIDES.get(word_surface)
                if _ov is None:
                    # Compound / attachment form (native ruling 2026-09-19,
                    # Torture Test): a ruled stem is a PREFIX of the surface
                    # and spans the ं at index i, so the stem's nasal decision
                    # governs the compound (संस्थापकहरूबीचको -> sanstha:pak...,
                    # not sam...; सांसद्ले -> s a: m s a d l e). Exact-match
                    # still wins above. DO NOT remove this prefix pass: replacing
                    # it with a medial-only scan on 2026-12-14 silently re-decided
                    # every word whose prefix is a non-सिंह key (सांसद्ले m -> ~,
                    # सांस्कृतिका n -> ~, 88 unexpected snapshot changes).
                    for _k in _ANUSVARA_LEXICAL_OVERRIDES:
                        if len(_k) > i and word_surface.startswith(_k):
                            _ov = _ANUSVARA_LEXICAL_OVERRIDES[_k]
                            break
                if _ov is None:
                    # MEDIAL सिंह (owner ruling 2026-12-14): सिंह is one word in
                    # both senses — a lion ("singha") and a surname ("singh") —
                    # and is always ŋ; Gold is 4/4 ng h (सिंह, सिंहदरबार,
                    # दानसिंह, नैनसिंह). The prefix pass above cannot see a stem
                    # in the middle, which left अमरसिंह reading "... s i m h"
                    # while the identical stem at offset 0 read ng h. This pass
                    # is deliberately SCOPED to ruled stems containing सिंह
                    # (_MEDIAL_STEM_KEYS): unscoped medial matching also
                    # re-decided संसार/संस्कार/संस्था/वंश inside compounds and
                    # broke frozen texts + unseen. Alignment test: the stem's
                    # own anusvara must BE the ं at index i.
                    _best = None
                    for _k in _MEDIAL_STEM_KEYS:
                        if len(_k) <= 1:
                            continue
                        _p = word_surface.find(_k)
                        while _p != -1:
                            if (_p <= i < _p + len(_k)
                                    and _k[i - _p] == "\u0902"):
                                if _best is None or len(_k) > len(_best):
                                    _best = _k
                                break
                            _p = word_surface.find(_k, _p + 1)
                    if _best is not None:
                        _ov = _ANUSVARA_LEXICAL_OVERRIDES[_best]
                if _ov is not None:
                    nasal = _ov
                # LONG-VOWEL ं = ँ-PRONUNCIATION (user ruling 2026-09-10):
                # ं after a LONG vowel (ा ी ू े ो and their independent
                # counterparts) is an interchangeable ँ-misspelling when NOT
                # followed by a velar: the vowel nasalizes, no consonant
                # surfaces. Native verb classes आउंछ/गराउंछु/जांदा and
                # nouns गांसो/बांसुरी/सांस/पहेंलो are ALWAYS spoken with
                # vowel nasalization:
                #   आउंछ     = a: u~ ch a      (was a: u n ch a)
                #   जांदा     = j a:~ d a:       (was j a: n d a:)
                #   बांसुरी   = b a:~ s u r i    (was b a: m s u r i)
                #   पहेंलो    = p a h e~ l o     (was p a h e m l o)
                #   गईंको     = g i~ k o         (was g i ng k o)
                # ी/ई + ं is UNCONDITIONAL (तपाईं precedent: गईं, भईं,
                # चापागाईं — every ी+ं word is a ँ-misspelling).
                # SAFETY: overrides above fire first, so pinned tatsama
                # keep their ruled nasals (सारांश m, अधिकांश n, सांसद n).
                # SHORT ि/अ ं (सिंह ng, हिंसा n, अंश n) and the velar
                # coda (क-वर्ग: नांग्लो/ढुंगा/कांग्रेस/मूल्यांकन ङ्क)
                # are untouched — real-ं territory.
                elif i > 0 and out and out[-1] in _inv.VOWELS \
                        and not out[-1].endswith("~") \
                        and (cps[i - 1] in ("\u0940", "\u0908")
                             or (cps[i - 1] in ("\u093e", "\u0906", "\u0941",
                                                "\u0909", "\u0942", "\u090a",
                                                "\u0947", "\u090f",
                                                "\u094b", "\u0913")
                                 and nxt_cons not in ("k", "kh", "g",
                                                      "gh", "ng"))):
                    out[-1] = out[-1] + "~"
                    i += 1
                    continue
                # Narrow exception: anusvara before ज्ञ (ज+्+ञ) → ng (velar).
                # ज्ञ is realized by NSPC as gy; therefore anusvara immediately
                # before this cluster assimilates to its velar onset g → ng.
                # NOT [ndʒ] from orthographic ज.
                elif (i + 3 < len(cps)
                      and cps[i + 1] == "\u091c"   # ज
                      and cps[i + 2] == "\u094d"   # ्
                      and cps[i + 3] == "\u091e"):  # ञ
                    nasal = "ng"
                else:
                    nasal = _ANUSVARA_NASAL.get(nxt_cons, "n")
                out.append(nasal)
            i += 1
            continue

        if cp == "\u0903":
            # Visarga (ः) — REDESIGN (was NSPC Visarga Policy 2026-08-13):
            # orthographic ः is DROPPED — speakers ignore it in speech.
            # No surface phone, no token, stripped at segmentation. The तः
            # RETAIN rules above still see the raw codepoint for the schwa
            # decision; only the phone realization is silent.
            #   अन्ततः  -> a n t a t a      (तः silent)
            #   क्रमशः  -> k r a m a sh a   (शः silent)
            #   प्रायः   -> p r a: y a       (यः silent)
            #   दुःख    -> d u kh a         (ः before consonant, silent)
            #
            # The visarga is NOT a schwa slot and receives no schwa label.
            # ः is silent in ALL positions: word-final, before consonant,
            # and medial.
            i += 1
            continue

        # 6) unknown char (punctuation/Latin) -> skip (normalize_text handles)
        i += 1
    return cps, out, dead_r_positions


def _u5_decide(s, tags, override):
    """WS-G (2026-09-15): the U5 final-schwa decision extracted from
    segment(). `tags` is defaulted via auto_tag when None;
    branch/retain/note come from the caller's `override` or u5(), then are
    adjusted for the joined शेर/सेन (delete) and पख (retain) elements.
    Returns (tags, branch, retain, note, step)."""
    if tags is None:
        tags = _nz.auto_tag(s)

    # --- U5 decision on final schwa -----------------------------------------
    from .u5_reference import u5
    if override is not None:
        branch, retain, note = override
    else:
        branch, retain, note = u5(s, tags)
    # शेर/सेन as a compound's second element (native ruling 2026-09-04):
    # the element's OWN final schwa deletes — शमशेर = sham-sher (not
    # shera), भीमसेन = bhi:m-sen (not sena). Standalone शेर/सेन keep their
    # rule-path output. Applied BEFORE the join loop so the final-schwa
    # decision reflects the joined reading regardless of u5's verb/C2b
    # participle misreading of the era/ena sequence.
    if s in _RAJ_NOT_COMPOUND:
        pass  # युवराज: host preserve handled in the join loop
    elif any(s.endswith(_e) and len(s) > len(_e)
             for _e in _COMPOUND_FINAL_DELETE):
        retain = False
        note = note + " [joined शेर/सेन: final schwa deletes]"
        branch = branch + "-JD"
    elif any(s.endswith(_e) and len(s) > len(_e)
             for _e in _COMPOUND_FINAL_RETAIN):
        # Joined पख (2026-09-08): the time-of-day element keeps its final
        # schwa in compounds (बेलुकीपख = beluki:-pakha).
        retain = True
        note = note + " [joined पख: final schwa retains]"
        branch = branch + "-JR"
    step = "U5." + branch + " -> " + ("RETAIN" if retain else "DELETE") + \
        " (" + note + ")"
    return tags, branch, retain, note, step


def _host_force_drop(host):
    """2006-09-19 corpus audit (Category E): a host that is DEAD-FINAL in
    production (an exact lexicon TOKEN_OVERRIDE ending in a consonant) or a
    rule-detected English loan must close its final consonant before an
    attached postposition, even when the rule-path liveness would over-retain.
    Examples: ऐनको -> ai n k o, अवलोकनबाट, पुनरावलोकनको, ब्रान्डलाई,
    फिजिक्सको, रोसनेफ्टको."""
    from .normalize import has_english_loan_ending
    if has_english_loan_ending(host):
        return True
    from . import lexicon as _lex
    try:
        e = _lex.default().lookup(host)
    except Exception:                                  # noqa: BLE001
        return False
    return bool(e and e.get("tokens") and e["tokens"][-1] not in _inv.VOWELS)


def _host_production_live(host):
    """The host's PRODUCTION final-schwa liveness (lexicon override,
    morphological composition, seed, or CLR) — the single authority.
    Returns True/False, or None when production is unavailable. Used ONLY for
    oblique-postposition joins (owner ruling 2026-09-19, F-1 invariant):
    production-live hosts keep (तलको -> t a l a k o, अंशको -> a n s a k o,
    भेटको -> bh e T a k o), production-dead hosts drop (ऐनको -> ai n k o).
    Content-word compounds keep the R7 formula (भेटघाट -> bh e T gh a: T)."""
    try:
        from . import lexicon as _lex
        toks = _lex.default().process(host)[0]
    except Exception:                                  # noqa: BLE001
        return None
    if not toks:
        return None
    return toks[-1] in _inv.VOWELS


def _compound_joins(s, cps):
    """WS-G (2026-09-15): postposition/compound suffix-join analysis
    extracted from segment(). Walks the word's suffix boundaries and the
    curated C-C / numeral-prefix joins, returning the join state:
    (join_idxs, host_drops, cc_coda_idxs, _foreign_host)."""
    join_idxs: set[int] = set()
    host_drops: dict[int, bool] = {}
    # Curated C-C joins (Gemini review #3 #1) whose HOST-final matra vowel is
    # suppressed to a coda (संवाददाता -> sambad). Scoped separately so the
    # general C-C matra-drop rule below never touches stable-vowel hosts like
    # टोपी (टोपीवाला must keep its ई: topiivaalaa).
    cc_coda_idxs: set[int] = set()
    # Module 8: set when any join HOST is a curated foreign loan. Inside a
    # foreign host, the curated-native _DELETE_SCHWA coda pairs must not fire
    # (सोसलमा: the medial स before ल keeps its /a/ because the loan 'social'
    # does not form an s-l cluster). Passed to _medial_coda_schwa below.
    _foreign_host = False
    _remaining = s
    while True:
        matched = False
        for suf in sorted(_POSTPOS_SET, key=len, reverse=True):
            # 2026-12-17 round 184220: की inside चौकी is not the genitive
            # postposition; skip it so the चौकी compound suffix can fire.
            if suf == "की" and _remaining.endswith("चौकी"):
                continue
            # Postposition + emphatic -ऐ (बाटै, तिरै, भित्रै, ...): strip the
            # emphatic TOGETHER with the postposition. Otherwise the whole
            # chain is skipped and the host is over-vocalized (शिक्षकहरूबाटै,
            # रामबाटै, रामतिरै had NO joins). Only सँगै was special-cased
            # before. Native ruling 2026-09-19 (Torture Test, fix #4).
            if _remaining.endswith(suf + "\u0948") and \
                    len(_remaining) > len(suf) + 1:
                _eff = suf + "\u0948"
            elif _remaining.endswith(suf) and len(_remaining) > len(suf):
                _eff = suf
            else:
                continue
            _host = _remaining[:len(_remaining) - len(_eff)]
            if _is_foreign_loan_host(_host):
                _foreign_host = True
            _join = -1
            for j in range(len(_host) - 1, -1, -1):
                if _is_consonant_base(_host[j]) and \
                        (j + 1 >= len(_host) or _host[j + 1] != VI_RAMA):
                    _join = j
                    break
            if _join < 0:
                matched = False
                break  # no consonant found in host, skip
            # Block the join if an independent vowel sits between the
            # consonant and the suffix (e.g. भए + को -> भएको: ए between
            # भ and को means no schwa deletion on भ).
            _suf_start = len(_host)
            _blocked = False
            for _k in range(_join + 1, _suf_start):
                if _host[_k] not in _MATRA_NASAL_SET:
                    _blocked = True
                    break
            if _blocked:
                matched = False
                break  # skip this suffix, don't record join
            join_idxs.add(_join)
            # Determine the host's standalone final-vowel behaviour. The host
            # KEEPS its final inherent /a/ at the join iff, pronounced standalone,
            # it retains its final schwa per U5 — UNLESS the host is a single
            # live consonant (e.g. म -> "ma"), which always keeps its inherent
            # /a/ regardless of the C6 default. Examples:
            #   म     -> ma     (single live C, keeps) -> मलाई   = malai
            #   घर    -> ghar   (U5 RETAIN, keeps)      -> घरलाई  = gharlai
            #   यस    -> yas    (U5 RETAIN, keeps)      -> यसलाई  = yaslai
            #   नेपाल -> nepal  (U5 DELETE, drops)      -> नेपालको = nepalko
            #   साउन  -> saun   (U5 DELETE, drops)      -> साउनलाई = saunlai
            #   करण   -> karan  (U5 DELETE, drops)      -> करणबाट = karanbata
            # At a compound join the host's final inherent /a/ is deleted UNLESS
            # the host-final consonant is a liquid/glide, which surfaces as a
            # syllable PEAK and is retained (नेपाल->Nepa:l, घर->ghar before a
            # suffix). This generalizes R7: a polysyllabic host drops its final
            # schwa at the boundary regardless of its standalone U5 decision
            # (so समाज->sama:j, सिमेन्ट->simenT, पार्क->pa:rk lose their final
            # /a/ before वाला, while नेपाल/घर keep the liquid peak). Monosyllabic
            # hosts (उस/कस/...) are handled by the curated list, not here.
            host_drops[_join] = _host_drops_at_join(_host, _join)
            # सँगै reduplication guard (2026-09-07): सँगसँगै = सँग + सँगै
            # is a joined-reduplicated postposition ('along with, too').
            # Both copies keep their standalone shape (sa~ga-sa~gai: the
            # first ग RETAINS) — unlike a noun host where सँगै closes the
            # host-final (मलिकसँगै -> malik-sa~gai). Postposition hosts
            # would otherwise always drop via the C6-P mirror rule.
            if suf == "सँगै" and _host.endswith("सँग"):
                host_drops[_join] = False
            # शेर/सेन member + postposition (2026-09-11 gold review,
            # चन्द्रशमशेरले = candra-sam-sera-le): the joined-element
            # final delete (शमशेर = sam-ser) does NOT survive a
            # postposition attaching to the member itself — सेन
            # already behaves this way (भीमसेनले = bhim-sena-le via
            # the C2b न-liveness); this makes शेर symmetric.
            if len(_host) > 3 and _host.endswith(("शेर", "सेन")):
                host_drops[_join] = False
            # a word carrying a case-marker / postposition suffix (ले, को,
            # लाई, मा, बाट, सँग, भन्दा, सम्म ...) is UNAMBIGUOUSLY a NOUN
            # (or name) — verbs do not take these suffixes. So if the host
            # is a verb-stem homograph (e.g. बालेनले: बालेन = name vs
            # verb 'did not light'), the suffix proves the noun reading
            # -> the host's final consonant closes (ba:len-le). This is the
            # general "suffix -> noun" rule, NOT a per-name exception.
            _suf_host_noun = suf in _NOUN_MARKING_SUFFIXES
            if _suf_host_noun and _host in _VERB_STEM_HOMOGRAPHS:
                host_drops[_join] = True
            # F-1 invariant for OBLIQUE POSTPOSITIONS (owner ruling
            # 2026-09-19) is the FINAL authority: a production-live host keeps
            # its inherent schwa (तलको -> t a l a k o, समूहको -> s a m u h a k o,
            # अंशको -> a n s a k o, भेटको -> bh e T a k o); a production-dead
            # host drops (ऐनको -> ai n k o, ब्रान्डलाई). This overrides the
            # verb-stem-homograph force (भेट/सोच read as live nouns).
            _plive = _host_production_live(_host)
            if _plive is not None:
                host_drops[_join] = not _plive
            _remaining = _host
            matched = True
            break
        if not matched:
            # Intermediate PLURAL boundary (native ruling 2026-09-19, Torture
            # Test, fix #4): strip a trailing हरू/हरु and register the host
            # join so a stem embedded before a plural+postposition chain still
            # drops its join schwa (शिक्षकहरूबाटै -> sikchhyak-haru-baaTai,
            # not ...k-a-haru...; सेयरधनीहरूबाट, वातावरणमैत्री, करणबाटै).
            # Previously the outer postposition registered a join, which gated
            # the general decomposable join out, so the inner stem boundary was
            # never evaluated. Gold विश्वविद्यालयहरूले is unaffected: its host
            # विश्वविद्यालय is live-final, so _host_drops_at_join returns False.
            for suf in sorted(_MORPH_PLURAL, key=len, reverse=True):
                if _remaining.endswith(suf) and len(_remaining) > len(suf):
                    _host = _remaining[:len(_remaining) - len(suf)]
                    if _is_foreign_loan_host(_host):
                        _foreign_host = True
                    _join = -1
                    for j in range(len(_host) - 1, -1, -1):
                        if _is_consonant_base(_host[j]) and \
                                (j + 1 >= len(_host) or _host[j + 1] != VI_RAMA):
                            _join = j
                            break
                    if _join < 0:
                        continue
                    _suf_start = len(_host)
                    _blocked = False
                    for _k in range(_join + 1, _suf_start):
                        if _host[_k] not in _MATRA_NASAL_SET:
                            _blocked = True
                            break
                    if _blocked:
                        continue
                    join_idxs.add(_join)
                    host_drops[_join] = _host_drops_at_join(_host, _join)
                    # Owner ruling 2026-10-01 (E2): this branch was missing the
                    # two corrections its neighbours apply. `_join` is the LAST
                    # consonant index, so the `host[join-1] == VI_RAMA -> keep`
                    # clause inside `_host_drops_at_join` fired for EVERY
                    # cluster-final host and forced KEEP even when the host is
                    # production-dead (बल्बहरू -> balbaharu; correct balbharu).
                    # Mirror the compound-suffix loop (4153) and the
                    # postposition loop (4034-4036): force-drop for a
                    # rule-detected loan / production-dead lexicon override,
                    # then the F-1 invariant as the FINAL authority.
                    # This also fixes the plural+case-marker chain
                    # (बल्बहरूको -> balbharuko): the outer postposition peels
                    # first and the while-loop re-enters HERE for the inner
                    # हरू boundary.
                    if _host_force_drop(_host):
                        host_drops[_join] = True
                    _plive = _host_production_live(_host)
                    if _plive is not None:
                        host_drops[_join] = not _plive
                    _remaining = _host
                    matched = True
                    break
        if not matched:
            # Check number-compound suffixes (e.g. चालीस, हत्तर). These also
            # trigger R7 join schwa deletion at the prefix boundary. Unlike the
            # old "prefix ALWAYS drops" rule, the HOST keeps its peak when it is
            # live standalone — a monosyllabic single consonant (बहत्तर ->
            # bahattar, not bhattar) keeps its /a/ (native review 2026-08-08).
            # Number suffixes do NOT set is_postposition — number words use C6
            # default DELETE.
            for suf in sorted(_NUM_COMPOUND_SUFFIXES, key=len, reverse=True):
                if _remaining.endswith(suf) and len(_remaining) > len(suf):
                    _host = _remaining[:len(_remaining) - len(suf)]
                    _join = -1
                    for j in range(len(_host) - 1, -1, -1):
                        if _is_consonant_base(_host[j]) and \
                                (j + 1 >= len(_host) or _host[j + 1] != VI_RAMA):
                            _join = j
                            break
                    if _join < 0:
                        continue  # no consonant in host, try next suffix
                    _suf_start = len(_host)
                    _blocked = False
                    for _k in range(_join + 1, _suf_start):
                        if _host[_k] not in _MATRA_NASAL_SET:
                            _blocked = True
                            break
                    if _blocked:
                        continue  # try next suffix
                    join_idxs.add(_join)
                    host_drops[_join] = _host_drops_at_join(_host, _join)
                    _remaining = _host
                    matched = True
                    break
        if not matched:
            # Check general compound suffixes (e.g. मार्ग, वाद). These trigger
            # medial schwa deletion like number compounds but are not numbers.
            # The host drops its join schwa via the SAME mirror formula as the
            # postposition branch (a monosyllabic host like सं keeps its /a/:
            # संवाद -> samva:d, not smva:d).
            for suf in sorted(_COMPOUND_SUFFIXES, key=len, reverse=True):
                if _remaining.endswith(suf) and len(_remaining) > len(suf):
                    if suf == "रत" and _remaining in _RAT_NOT_COMPOUND:
                        continue
                    if suf in ("वाद", "वादी") and _remaining in _VAD_NOT_COMPOUND:
                        continue
                    if suf == "माथि" and _remaining in _MATHI_NOT_COMPOUND:
                        continue
                    if suf == "ता" and _remaining in _TAA_NOT_COMPOUND:
                        continue
                    if suf == "राज" and _remaining in _RAJ_NOT_COMPOUND:
                        continue
                    if suf == "मान" and _remaining in _MAN_NOT_COMPOUND:
                        continue
                    if suf == "स्तर" and _remaining in _STAR_NOT_COMPOUND:
                        continue
                    _host = _remaining[:len(_remaining) - len(suf)]
                    # स्थित (owner ruling 2026-11-06): productive ONLY after an
                    # ATTESTED STANDALONE host. "ललित पुर स्थित" is three joined
                    # WORDS; उप/अनुप/व्यव/अव्यव are bound Sanskrit PREFIXES, not
                    # words, and their Gold rows must keep the host schwa. The
                    # guard is HOST-based (not a whole-word blacklist) so every
                    # inflected/derived form with the same bound head is covered.
                    # Measured: plain registration = 4 Gold + 293 corpus diffs;
                    # guarded = 0 Gold + 8 corpus diffs, all place-name joins.
                    if suf == "स्थित" and _host not in _standalone_vocab():
                        continue
                    # यता (2026-12-17): abstract nouns ending -यता (लोकप्रियता,
                    # नाटकीयता, सहयता) coincide with the suffix orthographically;
                    # only an attested standalone host (निर्माण, वैशाख, ...) is a
                    # real X-यता compound.
                    if suf == "यता" and _host not in _standalone_vocab():
                        continue
                    # देवी (2026-12-17 round 184220): join only after a
                    # consonant-final host; vowel/matra-final hosts like
                    # धनकीदेवी keep their own final vowel.
                    if suf == "देवी" and (not _host or
                            not _is_consonant_base(_host[-1])):
                        continue
                    if _is_foreign_loan_host(_host):
                        _foreign_host = True
                    _join = -1
                    for j in range(len(_host) - 1, -1, -1):
                        if _is_consonant_base(_host[j]) and \
                                (j + 1 >= len(_host) or _host[j + 1] != VI_RAMA):
                            _join = j
                            break
                    if _join < 0:
                        continue
                    _suf_start = len(_host)
                    _blocked = False
                    for _k in range(_join + 1, _suf_start):
                        if _host[_k] not in _MATRA_NASAL_SET:
                            _blocked = True
                            break
                    if _blocked:
                        continue
                    join_idxs.add(_join)
                    host_drops[_join] = _host_drops_at_join(_host, _join)
                    # Category E (corpus audit 2026-09-19): a production-dead
                    # host (lexicon override) or a rule-detected loan closes
                    # before a COMPOUND SUFFIX too (ऐनमार्फत -> ainmarphat,
                    # एक्समार्फत -> eksmarphat).
                    if _host_force_drop(_host):
                        host_drops[_join] = True
                    if _host in _TATSAMA_OPEN_HEADS:
                        # Open Tatsama head in an institutional/standard
                        # compound: the stem stays open (गृहमन्त्री ->
                        # g r i h a m a n t r i). Curated heads only; native
                        # rhyming pairs (भेटघाट, लुटपाट) keep the R7 close.
                        host_drops[_join] = False
                    if suf in _COMPOUND_HOST_DROP:
                        # Glide-onset suffix (वाला/वाल): the host's final
                        # consonant is a coda before the व onset, so it drops
                        # its join schwa regardless of standalone liveness.
                        host_drops[_join] = True
                    if suf in _COMPOUND_HOST_PRESERVE and \
                            any(_host.endswith(_h) and len(_host) > len(_h)
                                for _h in _COMPOUND_HOST_PRESERVE[suf]):
                        # Host-PRESERVE (native ruling 2026-09-03): the host
                        # KEEPS its join schwa (नयाँबसपार्क = naya-bas-pa:rk)
                        # — overrides both the dead-final drop and the
                        # _COMPOUND_HOST_DROP force above.
                        host_drops[_join] = False
                    if s in _COMPOUND_RETAIN_WORDS:
                        # 2026-09-15 (WS-C decision 2): exact-word RETAIN
                        # whitelist (inflections are listed explicitly — a
                        # `startswith` test over-fires on compounds like
                        # विमानस्थल, which must DROP). Overrides the structural
                        # drop and the _COMPOUND_HOST_DROP force above.
                        host_drops[_join] = False
                    if suf == "प्रिय" and _host == "जन":
                        # जन+प्रिय (Gold ruling 2026-09-08): जनप्रिय =
                        # jana-priya (Gold j a n a p r i y a) — जन keeps its
                        # inherent /a/ at the प्रिय join, matching the जन
                        # family compounds (जनशक्ति = janashakti,
                        # जनआन्दोलन = jana:ndolan). जन is exactly the host
                        # (len(_host) == len("जन")), so the पार्क-style
                        # endswith guard above cannot host it. Dead-final
                        # hosts still drop (लोकप्रिय = lokpriya); live-final
                        # सर्व keeps (सर्वप्रिय = sarvapriya).
                        host_drops[_join] = False
                    if suf == "ता":
                        # Abstract-noun suffix (Gemini review #3): the HOST
                        # drops its stem-final schwa before ता (वैधानिकता ->
                        # baidāniktā) ONLY when the host-final consonant is a
                        # dead/non-liquid coda (क in वैधानिक, ल in गतिशील).
                        # Live-final hosts (glide य in लोकप्रिय, aspirate ख in
                        # सुख) KEEP their peak at the join (लोकप्रियता ->
                        # lokapriyatā, सुखता -> sukhatā) — _host_drops_at_join
                        # already encodes this, so the ता branch must NOT force
                        # an override. Native review (2026-08-08).
                        pass
                    _remaining = _host
                    matched = True
                    break
        if not matched:
            # --- GENERAL DECOMPOSABLE-JOIN RULE (2026-09-11 review; W6 2026-10-03) --
            # No registered suffix matched this pass, so the RESIDUAL host is
            # the innermost stem. If it splits as two attested standalone words
            # at an akshara boundary and the host drops its join schwa per the
            # R7 mirror formula, register that join (सन्तोषभक्त -> santosbhakta,
            # बाघचाल -> ba:ghca:l).
            #
            # W6 (F-1 systemic fix, owner Option B 2026-10-02): the rule is now
            # applied to `_remaining` (the residual host) instead of the whole
            # word `s`, and it is NO LONGER gated on `not join_idxs`.
            #
            # Previously the FIRST peel to register a join (a postposition /
            # compound suffix) suppressed the inner compound join entirely —
            # `_general_decomposable_join` was never consulted — so a word whose
            # STANDALONE join came from here lost it in every inflected form and
            # the host-final schwa was resurrected (an F-1 violation):
            #     अंशमात्र     -> a n s m a: t r a            (correct, standalone)
            #     अंशमात्रको   -> *a n s a m a: t r a k o      (wrong, +को)
            # Re-deriving the join from the residual host restores the invariant:
            # the inflected form now agrees with its standalone. The join index
            # is a coordinate of the SAME canonical string, so it is valid in
            # `join_idxs`; the `_gj not in join_idxs` guard keeps a residual that
            # itself ends in a registered join from double-registering.
            _gj = _general_decomposable_join(_remaining)
            if _gj >= 0 and _gj not in join_idxs:
                join_idxs.add(_gj)
                # Open Tatsama head keeps its inherent /a/ at a content-word
                # compound join too (owner approval 2026-12-05). This mirrors
                # the curated-suffix guard above (`_TATSAMA_OPEN_HEADS`), which
                # previously only covered suffixes in `_COMPOUND_SUFFIXES`.
                # Gold evidence: जनआक्रोश j a n a a:..., जनजीवन j a n a...,
                # जनसंख्या j a n a..., जनमत j a n a... — the जन head is OPEN.
                #   जनसम्पर्क -> j a n a s a m p a r k a (Silver agrees)
                #   जनयुद्ध   -> j a n a y u d dh a       (Silver agrees)
                #   जनसरकार   -> j a n a s a r a k a: r   (Silver agrees)
                # Case-marker postpositions are handled by the OTHER loop, so
                # जनको still closes (j a n k o) exactly as before.
                _gj_host = _remaining[:_gj + 1]
                host_drops[_gj] = (
                    False if _gj_host in _TATSAMA_OPEN_HEADS else True)
            break

    # --- Curated compound joins (Gemini review #3, user-authorized) ----------
    # #1 संवाददाता family: a constant C-C join at संवाद's final द (index 4).
    #     संवाददाता -> "sambad data": the host-final matra vowel of संवाद is
    #     dropped (coda द) before the consonant-initial दाता. The index is
    #     constant across all संवाददाता* inflections.
    for _pfx, _j in _CC_HOST_DROP_PREFIXES.items():
        if s.startswith(_pfx) and len(s) > _j + 1:
            join_idxs.add(_j)
            host_drops[_j] = True
            cc_coda_idxs.add(_j)
    # #2 Low-numeral prefixes drop their final schwa before a following member
    #    (एकपटक -> ek paṭak). The value is the numeral's final consonant index;
    #    only register the join at a C-C boundary (next char is a base cons).
    for _pfx, _j in _NUMERAL_PREFIX_HOST_DROP.items():
        if s.startswith(_pfx) and len(s) > _j + 1 and \
                _is_consonant_base(cps[_j + 1]):
            join_idxs.add(_j)
            host_drops[_j] = True

    # Exact-copy reduplications (X+X): only the FIRST copy's final coda join
    # (index half-1) is legitimate; a second-half join is a spurious
    # suffix decomposition — कताकता was split as कताक + ता, dropping the 2nd
    # copy's onset ("k a t a: k t a:"). Suppress joins at i >= half. Native
    # ruling 2026-09-19 (corpus audit Category A). The half-1 join is kept,
    # so फरकफरक -> ph a r a k ph a r a k (Gold).
    if _is_exact_reduplication(cps):
        _half = len(cps) // 2
        join_idxs = {j for j in join_idxs if j < _half}
        for _j in list(host_drops):
            if _j not in join_idxs:
                del host_drops[_j]

    # --- Action 3 (owner directive 2026-09-25): Tatsama-base boundary --------
    # A join strictly INSIDE a registered Tatsama base is not a real morpheme
    # boundary. The numeral-prefix rule (एक/तीन/चार) otherwise over-fires:
    # एकलवाद is एकल+वाद, not एक+लवाद, so the spurious join at क (index 1) must
    # be vetoed while the base's own final join at ल (index 2) is kept.
    # Declarative registry: morphology.TATSAMA_BASES (no list hardcoded here).
    from .morphology import tatsama_base_of as _tbase_of
    _tb = _tbase_of(s)
    if _tb is not None and (len(_tb) - 1) in join_idxs:
        # A join at the base's OWN edge (len(base)-1) means a recognized
        # suffix/compound member follows the base — only then is the base a
        # real morpheme and a join strictly inside it spurious. A lexicalized
        # unit with no following suffix (एकलकाँटे, pinned e k l a k a:~ T e)
        # has no boundary join and is left untouched.
        for _j in list(join_idxs):
            if _j < len(_tb) - 1:
                join_idxs.discard(_j)
                host_drops.pop(_j, None)

    return join_idxs, host_drops, cc_coda_idxs, _foreign_host


def _relational_split(s, steps, override, eval_mode):
    """WS-G (2026-09-15): relational-boundary (नामयोगी) detection and the
    recursive host/relation split, extracted from segment(). Returns the
    (tokens, steps) to return early when a genuine relational boundary is
    split, else None (caller continues normal segmentation). May append the
    REJECTED-gate diagnostic to `steps`.

    When a productive relational postposition attaches to a host inside the
    same orthographic token, the host is processed independently (U5 decides
    its final liveness) and the element's pronunciation is concatenated, so
    host-final schwa cannot be resurrected at the boundary. Elements already
    handled by _POSTPOS_SET / _COMPOUND_SUFFIXES are excluded. Native review
    2026-08-21."""
    _rel_boundary = _find_relational_boundary(list(s))
    if _rel_boundary is not None:
        _host_len, _rel_len = _rel_boundary
        _host_word = s[:_host_len]
        _rel_word = s[_host_len:]
        # Promotion 2026-08-25: only the NEW gated admission (प्रति) is
        # boundary-checked; legacy members keep validated behavior.
        if _nz.canonicalize(_rel_word) in _boundary.NEW_GATED_RELATIONAL \
                and _boundary.classify(s) != "relational":
            steps.append("relational_boundary REJECTED by gate: " + s)
            _rel_boundary = None
    if _rel_boundary is not None:
        _rel_canon = _nz.canonicalize(_rel_word)
        # Only split if the relational element is NOT already handled by an
        # existing mechanism (_POSTPOS_SET or _COMPOUND_SUFFIXES).
        _already_handled = any(
            _rel_canon.endswith(_nz.canonicalize(p))
            for p in _POSTPOS_SET
        ) or any(
            _rel_canon.endswith(_nz.canonicalize(c))
            for c in _COMPOUND_SUFFIXES
        )
        if not _already_handled:
            # P2 inert lexical-host composition layer (promotion
            # 2026-08-25): host realization is routed through
            # nspc.core.composition. With the explicit policy registry
            # EMPTY this returns EXACTLY the legacy segment() call -
            # byte-stable phones and traces - while carrying the
            # evaluation-mode context for future policy activation.
            _host_tokens, _host_steps, _host_meta = \
                _composition.relational_host_realization(
                    _host_word, override=override, eval_mode=eval_mode)
            # नेर postposition tail (2026-09-11): the standalone noun नेर
            # "moment" deletes (C6), but the postposition reading near/by
            # RETAINS its final schwa (यसनेर = yas-nera). Ambiguity with
            # the -ेर converb is resolved by the host+न guard above, so
            # reaching here means the POSTPOSITION reading won.
            if _rel_word == "नेर":
                _rel_tokens, _rel_steps = segment(
                    _rel_word, tags=None, override=("C2", True,
                                                    "नेर postposition -> RETAIN"),
                    eval_mode=eval_mode)
            else:
                # F-1 guest fix (2026-10-04): the GUEST is realized through
                # the composition layer, mirroring the host's 2026-09-15
                # exact-override fix. A raw segment() here silently bypassed
                # a guest's lexicon TOKEN_OVERRIDE, so बाहिर (Gold
                # `b a: h i r a`) dropped its final /a/ inside यसबाहिर.
                # Measured surface: 1 of 39 relational elements.
                _rel_tokens, _rel_steps = \
                    _composition.relational_guest_realization(
                        _rel_word, eval_mode=eval_mode)
            steps.extend(_host_steps)
            steps.append("relational_boundary: " + _host_word + " + " + _rel_word)
            steps.extend(_rel_steps)
            return _host_tokens + _rel_tokens, steps

    return None


def _restore_embedded_relational_overrides(s, out, steps, eval_mode):
    """F-1 sub-word override — the `C6-P` expansion hook (2026-10-04).

    An exact lexicon TOKEN_OVERRIDE declared on a RELATIONAL ELEMENT must be
    honoured in EVERY shape, not just the two the existing machinery covers:

      * `REL`                  -> relational splitter (`relational_guest_realization`)
      * `REL + POSTPOSITION`   -> MORPH path (`_compose_verified_stem`)
      * `HOST + REL + POSTPOSITION` -> **this function** (the C6-P shape)

    The third shape is realized by the whole-word orthographic path, which
    performs no sub-word lexicon lookup, so `यसवरिपरि` read /w/ while
    `यसवरिपरिको` fell back to /b/ — an F-1 break (standalone != embedded).

    Deliberately narrow. Applies only when ALL hold:
      * the word carries no override of its own (owned upstream), and
      * some `REL` in `_RELATIONAL_ELEMENTS` occurs with a non-empty HOST
        before it and non-empty material after it (so the relational
        splitter and the MORPH path do NOT own the word), and
      * that REL carries an exact, mode-permitted TOKEN_OVERRIDE whose
        standalone realization differs from the raw rule path, and
      * the REL's rule-path tokens occur CONTIGUOUSLY in `out` (so the
        splice is anchored, never guessed).

    Measured qualifying surface: exactly ONE element today (वरिपरि).
    """
    from . import lexicon as _lx
    from . import normalize as _nz
    from . import composition as _comp
    lx = _lx.default()
    if (lx._entries.get(_nz.canonicalize(s)) or {}).get("tokens") is not None:
        return out, steps
    for rel in sorted(_RELATIONAL_ELEMENTS, key=len, reverse=True):
        idx = s.find(rel)
        if idx <= 0:
            continue                     # no host before it, or absent
        end = idx + len(rel)
        if end >= len(s):
            continue                     # REL is word-final -> splitter owns it
        entry = lx._entries.get(_nz.canonicalize(rel))
        if entry is None or entry.get("tokens") is None:
            continue
        if _comp.override_disabled_in_mode(entry, eval_mode):
            continue
        override_toks = list(lx.process(rel, eval_mode=eval_mode)[0])
        rule_toks = list(segment(rel, tags=None, override=None,
                                 eval_mode=eval_mode)[0])
        if override_toks == rule_toks:
            continue                     # nothing to restore
        # GUARD 1 — only a VOWEL-FINAL element has a context-invariant
        # embedded realization. A schwa-final element (e.g. बाहिर, whose
        # standalone rule run is `b a: h i r`) gains its medial /a/ inside
        # the word (`... h i r a k o`), so its standalone run is a PREFIX of
        # the embedded run and a naive splice DUPLICATES the vowel —
        # measured 2026-10-04: `y a s b a: h i r a a k o`.
        if rule_toks[-1] not in _inv.VOWELS:
            continue
        n = len(rule_toks)
        for i in range(0, len(out) - n + 1):
            if out[i:i + n] != rule_toks:
                continue
            # GUARD 2 — the match must end on a token boundary. A following
            # vowel means we matched a prefix of a longer realization.
            if i + n < len(out) and out[i + n] in _inv.VOWELS:
                continue
            out = out[:i] + override_toks + out[i + n:]
            steps.append("sub-word relational override: %s -> %s"
                         % (rel, " ".join(override_toks)))
            break
    return out, steps


def segment(word, tags=None, override=None, eval_mode="NORMAL",
            compound_continuation=False):
    """Core: Devanagari word -> list of canonical tokens, applying U5 to the
    FINAL schwa. Returns (tokens, trace_steps) — and since Fix 3 of the
    linguistic audit (2026-07-24), also surfaces the canonical U5 branch in
    a 3-tuple via the new optional `branch` field on a parallel dictionary;
    callers who need branch+retain stack-must compute it once via u5().

    `override` is an optional (branch, retain, note) tuple produced by the
    bigram context disambiguator (bigram_context_override). When supplied it
    REPLACES the U5 final-schwa decision for this single word (the word is one
    of the known bare-stem heteronyms); all segmental realization still runs
    through the same principled rules.

    `compound_continuation=True` marks this word as the SECOND element of a
    compound (नेवार+क्षत्रीहरू): its initial क्ष keeps the क coda — the
    word-initial क drop (क्षमा -> chhyama) applies only to a TRUE word
    onset, not to a compound-internal join.

    This realization is conservative: it maps orthography 1:1 to canonical
    tokens, deleting the inherent /a/ on a FINAL dead or halanta-shape
    consonant per U5. Medial dead consonants (conjuncts) are NOT given an
    inherent vowel.

    R7 (compound-boundary schwa deletion): when a live consonant is the final
    consonant of a HOST that is followed by a known postposition/suffix, its
    inherent /a/ is deleted at the join (e.g. नेपाल+को -> ne-pal-ko, not
    ne-pa-la-ko). The schwa is dropped at the STEM JOIN, not at the suffix's
    own end (postpositions keep their own final अ, verified native).
    """
    s = _nz.canonicalize(word)
    steps = ["NFC: " + s]
    # Action 2 (-ing loan pre-normalizer, 2026-09-25): िंग/िङ्ग -> िङ at word
    # end or before मा/को/ले. Gold /ŋɡ/ rows (थेदिंग, रुइसिंग) are guarded.
    _s_ing = _normalize_ing(s)
    if _s_ing != s:
        s = _s_ing
        steps.append("-ing normalize: ing/ingg -> ing (loan convention)")
    # Action 3 (owner ruling 2026-12-04): संग is an incorrect spelling of the
    # postposition सँग — fold word-final संग so सँग's join behavior owns it.
    _s_sang = _normalize_sang(s)
    if _s_sang != s:
        s = _s_sang
        steps.append("संग -> सँग fold (owner ruling 2026-12-04)")
    # Weekday वार -> बार (owner ruling 2026-12-10): सोमवार = sombar, not somvar.
    _s_wd = _normalize_weekday_va(s)
    if _s_wd != s:
        s = _s_wd
        steps.append("weekday वार -> बार fold (owner ruling 2026-12-10)")

    # --- Relational boundary detection (नामयोगी attachment) -----------------
    # When a productive relational postposition attaches to a host inside the
    # same orthographic token, process the host independently (U5 determines
    # host-final liveness) and concatenate the relational element's
    # pronunciation.  This prevents host-final schwa resurrection at the
    # relational boundary — the host's pronunciation is frozen before the
    # relational element is attached.  Elements already handled by _POSTPOS_SET
    # or _COMPOUND_SUFFIXES are excluded — those mechanisms already produce
    # correct results.  Native review (2026-08-21).
    _rel_split = _relational_split(s, steps, override, eval_mode)
    if _rel_split is not None:
        return _rel_split

    tags, branch, retain, note, _u5_step = _u5_decide(s, tags, override)
    steps.append(_u5_step)

    cps = list(s)
    out = []
    # LETTER ACRONYM (2026-08-09, native authority): strict V-C-V-C-V letter
    # sequence (एनआरएनए = N-R-N-A) read letter-by-letter, every consonant
    # closes. Computed once. `_acronym_len` is the acronym PREFIX length
    # (0 = not an acronym); the loop closes consonants only inside that span.
    _acronym_len = _letter_acronym_len(cps)
    _acronym_word = bool(_acronym_len)
    # Token positions in `out` produced by a DEAD र् (halanta coda), e.g. the र्
    # in पर्खेर/अत्तरखेलमा. R7.6 epenthesis (r + h/kh + e -> r a h) must ONLY
    # fire on a LIVE onset र (the -रहेको/-राखेको suffix, गरिरहेको), never on a
    # dead coda र्. The main loop records these positions; R7.5/R7.6 keep the
    # set index-aligned as they insert tokens.
    dead_r_positions: set[int] = set()

    # Postpositions / derivational suffixes (नामयोगी / सम्बन्धवाचक) are never
    # pronounced in isolation; they always attach to a preceding host word and
    # KEEP their final inherent /a/ (e.g. सँग -> "saga", not "sag"). They are
    # therefore exempt from the C6 final-schwa DELETE that applies to bare nouns.
    # An explicit bigram override (R8) may supersede this exemption: e.g. the
    # noun sense of the postposition-shaped heteronym तर/तिर before a genitive
    # (तरको -> tar) forces the DELETE, overriding the standalone retention.
    is_postposition = ((s in _POSTPOS_SET) or
                       any(s.endswith(p) for p in _POSTPOS_SET if len(p) < len(s))) \
                      and not (override is not None and not retain)
    i = 0
    n = len(cps)

    # Module 4: in a curated-v->w word, the live consonant DIRECTLY before the
    # व closes the preceding syllable (बुटवल -> buTwal, the ट is a coda before
    # the /w/ onset). These positions drop their inherent /a/.
    forced_coda = _curated_w_coda_indexes(s)

    # R7: find the host-final consonant index if the word ends in a known
    # postposition. The join schwa (host's last consonant's inherent /a/) is
    # deleted when joining -- but ONLY when the host itself, pronounced
    # standalone, already drops that final consonant's inherent /a/ (i.e. the
    # host ends in a halanta/dead consonant). E.g. नेपाल -> nepal (ल drops),
    # so नेपालको -> nepalko (no extra schwa); साउन -> saun (न drops), so
    # साउनलाई -> saunlai. But म -> ma (लाई keeps its /a/), so मलाई -> malai
    # (the host's final /a/ is retained, NOT deleted at the join).
    # R7 recursive: find ALL suffix/postposition boundaries from the tail inward
    # (e.g. जवानहरूकै has boundaries at न before हरू and र before कै).
    join_idxs, host_drops, cc_coda_idxs, _foreign_host = \
        _compound_joins(s, cps)

    cps, out, dead_r_positions = _segmental_loop(
        cps, n, out, tags, retain, is_postposition, join_idxs, host_drops,
        cc_coda_idxs, forced_coda, dead_r_positions, _foreign_host,
        _acronym_len, compound_continuation)

    # Spoken schwa reduction: replace full token stream with pre-validated
    # reduced forms for preferred spoken targets. PREFERRED_SPOKEN_REDUCTION
    # (not ONLY_CORRECT_PRONUNCIATION). Fuller forms remain acceptable.
    if s in _SPOKEN_SCHWA_REDUCTION:
        out = list(_SPOKEN_SCHWA_REDUCTION[s])

    # Nasal place is ORTHOGRAPHIC, not assimilatory (owner ruling 2026-09-14):
    # a written न is dental [n] (token 'n') and a written ण is retroflex [ɳ]
    # (token 'N'), in every position. The previous productive rule
    # (n -> N before a retroflex stop ट/ठ/ड/ढ) was a Sanskrit/Hindi Pancham
    # process that Nepali orthography does not encode; it contradicted this
    # module's own CLUSTER_MAP (न्ड -> n D) and the authoritative Gold
    # (अन्डरपास a n D a r p a: s, झन्डा jh a n D a:, हन्ट h a n T,
    # पेमेन्ट p e m e n T, इन्डेक्स i n D e k s). ण already reaches 'N' through
    # CONSONANT_BASE, so genuine retroflex nasals are unaffected — note the
    # Gold's minimal pair एण्ड e N D (ण) vs एन्ड e n D (न).
    # Anusvara (ं) assimilation to a following stop is a SEPARATE mechanism
    # (_ANUSVARA_NASAL, applied in the anusvara branch above) and is
    # unchanged: कंठ -> k a N Th a.

    # R7.5 (WS-G extraction): DISABLED by owner ruling 2026-11-30.
    # Nepali native speaker ruling: a bare vowel+e sequence has NO glide
    # (गए = g a e, not gaye). Frozen unseen benchmark: +148 fixed, -8 broken
    # (net 87.60% -> 89.35%). Main Gold's 47 glide-bearing words are updated
    # to the owner's convention in data/gold/gold.tsv.
    # out, dead_r_positions = _r75_glide_epenthesis(
    #     out, dead_r_positions, _acronym_word)

    # R7.6 (WS-G extraction): named post-segmental stage.
    out, dead_r_positions = _r76_r_epenthesis(
        out, dead_r_positions, bool(tags.get("foreign")) or _foreign_host)

    # --- Dhakal morphology Phase 1 (2026-09-19): pratyaya terminal schwa ----
    # A recognized HEAVY tatsama pratyaya RETAINS its terminal schwa; a LIGHT
    # pratyaya DELETES it. `morphology.PRATYAYA` is the single declarative
    # source (no hardcoded list here); the policy is screened to agree with
    # the whole Gold set (199/199 recognized-suffix Gold words). Descriptive
    # Gold strictly overrides the book's prescriptive rule.
    from . import morphology as _morph
    _pol, _suf = _morph.suffix_policy(s)
    if _pol == "retain" and out and out[-1] not in _inv.VOWELS:
        out.append("a")
        steps.append("morphology: heavy pratyaya -" + _suf +
                     " retains terminal /a/")
    elif _pol == "delete" and out and out[-1] == "a":
        out.pop()
        steps.append("morphology: light pratyaya -" + _suf +
                     " deletes terminal /a/")

    # C6-P expansion override hook (2026-10-04): honour an exact lexicon
    # TOKEN_OVERRIDE declared on an embedded RELATIONAL ELEMENT when the
    # whole word is realized by the orthographic path (X + REL + POSTPOSITION).
    out, steps = _restore_embedded_relational_overrides(s, out, steps, eval_mode)

    steps.append("tokens: " + " ".join(out))
    steps.append("final-schwa: " + ("kept" if retain else "deleted"))
    return out, steps


def g2p(word, eval_mode="NORMAL", **etym):
    """Public: word -> canonical tokens. etym passed to auto_tag.

    `eval_mode` is forwarded to segment() so this wrapper cannot become a
    hole in the evaluation-integrity contract (every segment() call site in
    this module forwards the mode; see tests/test_phase1_contracts.py).
    """
    s = _nz.NFC(word)
    tags = _nz.auto_tag(s, **etym)
    tokens, steps = segment(s, tags, eval_mode=eval_mode)
    return tokens, tags, steps
