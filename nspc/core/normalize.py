# -*- coding: utf-8 -*-
"""
nspc/core/normalize.py
=====================================================================
Orthographic normalization + automatic tag inference for Nepali
Devanagari (R1.1-R1.4, O4). This module turns RAW unicode text into
the tag tuple (R6.0) that U5 consumes. It is the piece the reference
impl left to "the caller": here we make it deterministic and automatic
so the frontend needs no hand-supplied tags.

Design: pure, no pretrained model, no external resources. Everything
is derivable from Unicode + the Standard v1.0 facts.

Functions:
  NFC(text)                 -> NFC-normalized string (R1.3)
  is_dead(s)                -> ends in virama U+094D (R1.4)
  split_chars(s)            -> list of unicode chars
  detect_conjuncts(s)       -> set of conjunct clusters (dead C + live C)
  auto_tag(word, **etym)    -> tag dict for U5 (R6.0)
  analyze(word)             -> dict of structural facts (debug/trace)
"""
import unicodedata
import re
import warnings

# Visible diagnostic for a broken boundary-classifier import. See auto_tag():
# the `morph_boundary`/`relational` tags degrade to a tolerant default when
# the classifier cannot be imported, and "none" is a MEANINGFUL value, so the
# failure must not be indistinguishable from a real "no boundary".
_BOUNDARY_CLASSIFY_FAILED = []

VI_RAMA = "\u094d"  # U+094D halanta (dead consonant marker)

# Devanagari consonant base range (without inherent vowel / matra).
# We treat any char followed by a virama as "dead", then a following
# live consonant = conjunct. A simpler, robust heuristic for Nepali:
#   - a virama followed by another consonant => conjunct context
#   - trailing virama => dead final
# We do NOT need the full consonant set; we detect by virama presence.

# English "-land" calque suffix (ल्याण्ड = ल ् य ा ण ् ड). The retroflex
# ण्-ड conjunct-final sequence is orthographically UNIQUE to the English
# "-land" loan ending (इंग्ल्याण्ड, थाइल्याण्ड, पोल्याण्ड, न्युजिल्याण्ड,
# स्विट्जरल्याण्ड, ...). No native/tatsama Nepali word ends in -ल्याण्ड, so
# any word with this suffix is a foreign loan and its final ड deletes the
# inherent /a/ (U5.C5 donor-schwa). General rule — not per-word lexicon.
LAND_SUFFIX = "\u0932\u094d\u092f\u093e\u0923\u094d\u0921"  # ल्याण्ड (retroflex)
LAND_SUFFIX_N = "\u0932\u094d\u092f\u093e\u0928\u094d\u0921"  # ल्यान्ड (dental)

# English "-ers/-ars/-ors/-s" plural/possessive loan ending (र्स = र् + स).
# Native ear (2026-08-08): नर्स (nurse) -> nars, मास्टर्स (masters) -> maastars,
# कम्प्युटर्स (computers) -> kamphyuTars, डलर्स (dollars) -> Dalars — the final
# स is a CODA (no schwa). Orthographically this ending is UNIQUE to English
# loanwords: native/Tatsama words use र्ष (वर्ष -> barsa, कर्ष -> karsa) NOT र्स.
# So any word ending in र्स is a foreign loan whose final स deletes (U5.C5
# donor-no-schwa) — general orthographic rule, not per-word lexicon. Also
# covers the plural suffix (मास्टर -> मास्टर्स, नर्स -> नर्स) and forms
# followed only by case suffixes / postpositions.
RS_SUFFIX = "\u0930\u094d\u0938"  # र् स (dead र + live dental स)

# English "-ence/-ance/-ense/-ns" loan ending (न्स = न् + स). Native ear
# (2026-08-08): इन्टेलिजेन्स (intelligence) -> intelijens, एम्बुलेन्स
# (ambulance) -> ambulens, लाइसेन्स (licence) -> laisens — the final स is a
# CODA (no schwa). Native/Tatsama words never write an explicit न्+स conjunct
# word-finally: they use the anusvara ं (हंस -> hamsa, संस्कृति -> samskriti).
# So any word ending in न्स is a foreign loan whose final स deletes (U5.C5
# donor-no-schwa) — general orthographic rule, not per-word lexicon.
NS_SUFFIX = "\u0928\u094d\u0938"  # न् स (dead न + live dental स)

# English "-ms" loan ending (म्स = म् + स): Times, games, dreams, James.
# Same orthographic uniqueness as न्स: native/Tatsama words use the anusvara ं
# before स (हंस, संस्कार) — never a word-final म्+स conjunct. So any word
# ending in म्स is a foreign loan whose final स deletes (U5.C5 donor-no-schwa).
MS_SUFFIX = "\u092e\u094d\u0938"  # म् स (dead म + live dental स)

# English "-ds / -ngs / -ts / -ks / -ls" loan codas (owner ruling 2026-11-26):
# बिसाइड्स (ड्स), वार्निङ्स (ङ्स), हजार्ड्स (ड्स), ब्लग्स/लेग्स etc. A dead
# consonant + live dental स word-finally is a loan marker; native words that
# keep final schwa (नबस, रासस, फ्वास्स) end in बस/सस/स्स — NOT in these codas,
# so they are unaffected. Gold screen: every such coda word drops final schwa.
DS_SUFFIX = "\u0921\u094d\u0938"   # ड्स (-ds): बिसाइड्स, हजार्ड्स
NGS_SUFFIX = "\u0919\u094d\u0938"  # ङ्स (-ngs): वार्निङ्स (ङ=U+0919)
TS_SUFFIX = "\u0924\u094d\u0938"   # ट्स (-ts)
KS_SUFFIX = "\u0915\u094d\u0938"   # क्स (-ks)
LS_SUFFIX = "\u0932\u094d\u0938"   # ल्स (-ls)

# Any word-final dead-C + live-स loan coda. These are orthographically UNIQUE
# to English loanwords (native Nepali uses र्ष / anusvara ं instead), so every
# such word is a foreign loan whose final स deletes its inherent /a/.
# STRICT word-end C+virama+स loan coda (owner ruling 2026-11-30).
# Whitelisted preceding consonant ONLY — never [क-ह]: that would wrongly
# include स (ideophones झस्स/फुस्स), त (Sanscript वत्स/बीभत्स — owner rules
# these KEEP final schwa: वत्स = batsa), and ख/द/ह (Perso-Arabic शख्स/बह्स).
# The old table mistakenly encoded dental त्स (U+0924) instead of retroflex
# ट्स (U+092C); English /ts/ loans use ट्स (नोट्स, स्पोर्ट्स, आर्ट्स).
_LOAN_S_CODAS = tuple(
    c + "\u094d\u0938" for c in
    "\u0915\u0917\u0919\u091f\u0921\u0925\u0928\u092a\u092b\u092c\u092d\u092e\u0930\u0932\u0935"
)  # क ग ङ ट ड थ न प फ ब भ म र ल व + ् + स (owner's exact list)
# Note: ण is NOT a Sanskrit marker here — English loans like हाउण्ड्स/
#वार्निङ्स legitimately contain it. Dental त is excluded by the whitelist
# itself (वत्स keeps its schwa), so the character gate only needs the truly
# Tatsama-only markers.
_STRICT_S_SANSKRIT = ("ष", "ऋ", "क्ष", "ज्ञ", "ः", "ँ")
_STRICT_S_NATIVE_EXCL = {
    "बिर्स", "नबिर्स", "तर्स", "नतर्स", "बर्स", "घर्स",
    "पल्स", "नपल्स", "अक्स",
}


# Bounded English loan suffixes whose join schwa is deleted by rule (Option B).
# Each was verified against ALL Gold + governed rows: zero contradictions.
LOAN_JOIN_SUFFIXES = {
    "मेन्ट": "m e n T", "मेन्टस": "m e n T s",
    "बिल्डर्स": "b i l D a r s", "बिल्डर": "b i l D a r",
    "ल्डर्स": "l D a r s", "ल्डर": "l D a r",
    "वर्कर्स": "w a r k a r s", "वर्कर": "w a r k a r",
    "टर्स": "T a r s", "डर्स": "D a r s",
}
_VOWEL_TOKENS = {"a", "a:", "i", "i:", "u", "u:", "e", "ai", "o", "au"}


def loan_join_schwa_fix(word, tokens):
    """Return tokens with the extra join 'a' removed for a bounded English
    loan suffix, else None. Only fires on the RULE path (never on governed or
    Gold rows) — callers must check source == 'rule'. Word-end only."""
    for suf, sread in LOAN_JOIN_SUFFIXES.items():
        if not word.endswith(suf) or len(word) <= len(suf) + 1:
            continue
        sr = sread.split()
        n = len(sr)
        if len(tokens) <= n + 1 or tokens[-n - 1] != "a" or tokens[-n:] != sr:
            continue
        if tokens[-n - 2] in _VOWEL_TOKENS:
            continue
        return tokens[:-n - 1] + sr
    return None


def has_rs_loan_suffix(s):
    """True when `s` ends in an English loan coda र्स / न्स / म्स (dead र/न/म +
    live dental स): नर्स, मास्टर्स, कम्प्युटर्स, डलर्स, कोर्स (र्स);
    इन्टेलिजेन्स, एम्बुलेन्स, लाइसेन्स, डान्स (न्स); टाइम्स, गेम्स,
    ड्रिम्स (म्स). The sequences are orthographically UNIQUE to English
    plural/possessive/singular loans — native/Tatsama words use the retroflex
    र्ष (वर्ष, कर्ष) or the anusvara ं (हंस), never र्स/न्स/म्स.
    Every such word is a foreign loan whose final स is a coda and deletes its
    inherent /a/ (U5.C5 donor-no-schwa).

    STRICT 2026-11-30: $-anchored only, whitelisted C, Sanskrit/native guards.
    Dental -त्स words (वत्स, बीभत्स) are NOT loans and keep final /a/."""
    s = s.replace("\u200c", "").replace("\u200d", "")
    if s in _STRICT_S_NATIVE_EXCL:
        return False
    if any(m in s for m in _STRICT_S_SANSKRIT):
        return False
    return s.endswith(_LOAN_S_CODAS)


# General English-loan coda: word-final dead-C + live RETROFLEX stop (ट/ड) is a
# loan marker because native Nepali uses the DENTAL त/द in those conjuncts.
# Native ear (2026-08-08): रिसोर्ट -> risorT, कोर्ट -> korT, डकुमेन्ट ->
# DakumeNT, चाइल्ड -> cailD, गोल्डकोस्ट -> golDakosT, स्ट्यानफोर्ड ->
# sTy:anaphorD. Orthographic uniqueness:
#   र्ट (र्ट)  native uses र्त (अर्थ -> artha, सर्त -> sarta)
#   न्ट (न्ट)  native uses न्त (शान्त -> sha:nta, दन्त -> danta)
#   ल्ड (ल्ड)  native uses ल्द (गल्द -> ...) / retroflex ड after ल is loan-only
#   स्ट (स्ट)  native uses स्त (वस्तु -> vastu, अस्ति -> asti)
#   र्ड (र्ड)  native uses र्द (विश्वर्द -> bishvarda, अर्द्ध -> arddha)
# EXCLUDED: न्ड (झुन्ड -> jhuNDa native!), ण्ड/ण्ट (खण्ड -> khaNDa native) —
# a retroflex nasal first member is native, so those must keep their schwa.
_LOAN_RT_CODAS = (
    "\u0930\u094d\u091f",  # र्ट  (dead र + live retroflex ट)
    "\u0928\u094d\u091f",  # न्ट  (dead न + live retroflex ट)
    "\u0932\u094d\u0921",  # ल्ड  (dead ल + live retroflex ड)
    "\u0938\u094d\u091f",  # स्ट  (dead स + live retroflex ट)
    "\u0930\u094d\u0921",  # र्ड  (dead र + live retroflex ड)
)

# Native word ending in the पार्क tail that must NOT be treated as the
# English "park" loan (2026-09-03 loan-suffix gate): मधुपर्क is the Vedic
# ritual drink (Sanskrit madhu-parka), the only native पार्क-tail word in
# the Setopati corpus. It keeps the native C1 conjunct-final RETAIN.
_NATIVE_PARK_TAIL_EXCLUDE = {"मधुपर्क"}


def has_park_loan_tail(s):
    """True when `s` ends in the English "park" loan tail पार्क (dead र +
    live क) as a COMPOUND tail — i.e. a word LONGER than पार्क itself:
    बसपार्क, रत्नपार्क, मित्रपार्क, फनपार्क, स्मृतिपार्क, शहीदपार्क,
    नयाँबसपार्क, ड्रिमपार्क, त्रिभुवनपार्क. Corpus blast radius (Setopati,
    2026-09-03): 444 tokens / 30 distinct र्क-tail park words, ALL loan
    compounds except मधुपर्क (excluded above — Vedic ritual, native).
    The final र्क cluster is an English coda: the क closes and drops its
    inherent /a/ (U5.C5 donor-no-schwa), standalone AND at suffix joins
    (रत्नपार्कमा = ratnapa:rkma:)."""
    return (len(s) > 3 and s.endswith("\u092a\u093e\u0930\u094d\u0915")
            and s not in _NATIVE_PARK_TAIL_EXCLUDE)


def has_loan_rt_coda(s):
    """True when `s` ends in a general English-loan retroflex coda (र्ट / न्ट /
    ल्ड / स्ट / र्ड): रिसोर्ट, कोर्ट, स्पोर्ट, डकुमेन्ट, असिस्टेन्ट, चाइल्ड,
    गोल्ड, गोल्डकोस्ट, अगस्ट, कम्युनिस्ट, स्ट्यानफोर्ड, फोर्ड, कार्ड, गार्ड.
    Native Nepali spells these conjuncts with the DENTAL त/द (र्त/न्त/ल्द/स्त/
    र्द), so the retroflex variant is orthographically unique to English loans;
    the final ट/ड is a coda and deletes its inherent /a/ (U5.C5 donor-no-schwa).
    NOT न्ड/ण्ड/ण्ट — those are native (झुन्ड, खण्ड) and retain. General rule,
    not per-word lexicon."""
    return s.endswith(_LOAN_RT_CODAS)


# 2026-09-15 WS-D: high-specificity English loan ENDINGS (owner guardrail 1 —
# must not false-flag Tatsama/native). Each sequence is orthographically unique
# (or near-unique) to English loans vs Tatsama/native:
#   ट्स् / ट्स  English -ts        (एथलेट्स्, प्रोजेक्ट्स); native uses ष्ट/स्त
#   इज        English -age/-ise   (एक्सपर्टिज); native writes ीज (बीज), not इज
#   बुक       English -book        (फेसबुक, ईबुक); no native tail
#   सिप       English -ship        (फ्रेन्डसिप); no native tail
#   लिङ       English -ing/-ling   (मोडलिङ, कर्लिङ); EXCLUDE the native place
#             name फुङलिङ (the one attested native collision).
# NOT added: रूम (English -room) — a validated pin (बेडरूम) keeps the host
# schwa, and the (ड,र) loan cluster would wrongly drop it; too collision-prone.
_ENGLISH_LOAN_ENDINGS = (
    "\u091f\u094d\u0938\u094d",  # ट्स्
    "\u091f\u094d\u0938",        # ट्स
    "\u0907\u091c",              # इज
    "\u093f\u091c",              # िज  (matra form: एक्सपर्टिज, प्रोजेक्टिज)
    "\u092c\u0941\u0915",        # बुक
    "\u0938\u093f\u092a",        # सिप
    "\u0932\u093f\u0919",        # लिङ
    # 2026-09-19 Torture Test (fix #6): English loan codas. क्ट (ct) and the
    # DENTAL न्ड (nd) are orthographically unique to English loans — native
    # तatsama uses the retroflex conjuncts ष्ट / ण्ड (कष्ट, दण्ड), never क्ट /
    # न्ड. Fires the foreign tag so _LOAN_CLUSTERS applies. Native झुन्ड is
    # excluded below. फर्म/फर्मर (firm) and ग्रेड (grade) are loan-only tails.
    "\u0915\u094d\u091f",        # क्ट  (ct): कन्ट्र्याक्ट, डिटेक्ट
    "\u0928\u094d\u0921",        # न्ड  (nd): ब्रोडब्यान्ड, ग्राउन्ड
    "\u092b\u0930\u094d\u092e",  # फर्म (firm): प्लेटफर्म
    "\u092b\u0930\u094d\u092e\u0930",  # फर्मर (firmer): ट्रान्सफर्मर
    "\u0917\u094d\u0930\u0947\u0921",  # ग्रेड (grade): अपग्रेड
    # 2026-09-19 everyday-loan ingestion: retroflex-coda loan endings. Each is
    # attested in the Gold on LOANS ONLY (no native word ends in these): the
    # native/tatsama counterpart uses the DENTAL conjunct (न्ट vs न्त, र्ट vs
    # र्त) or the retroflex SIBILANT ष्ट (native), so these are loan-unique.
    # NOT added (native collisions): स्त (व्यस्त/प्रशस्त), ष्ट (स्पष्ट/श्रेष्ठ),
    # म्प (भूकम्प).
    "\u0928\u094d\u091f",        # न्ट (nt): इन्टरनेट, पोइन्ट, घन्टा
    "\u0930\u094d\u091f",        # र्ट (rt): रिजल्ट, एक्सपर्ट, रिपोर्ट
    "\u0930\u094d\u0921",        # र्ड (rd): कार्ड, बोर्ड, रेकर्ड
    "\u0932\u094d\u0921",        # ल्ड (ld): गोल्ड, फिल्ड, बाल्ड
    "\u0938\u094d\u091f",        # स्ट (st): टेस्ट, लिस्ट, पोस्ट
    "\u092a\u094d\u091f",        # प्ट (pt): इजिप्ट
    "\u0915\u094d\u0938",        # क्स (ks): इन्डेक्स, बक्स, लिनक्स
    "\u0928\u094d\u0938",        # न्स (ns): डान्स, इभिडेन्स, अलाइन्स
    "\u0930\u094d\u0938",        # र्स (rs): कोर्स, एफेयर्स, केयर्स
    "\u0932\u094d\u0938",        # ल्स (ls): चार्ल्स
    "\u091f\u094d\u0938",        # ट्स (ts): इमिरेट्स, एथलेट्स
    # 2026-09-19 custom 1,000-loan ingestion: further loan-unique codas with
    # ZERO native/Gold collision (checked against every Gold word ending in
    # each). Native Nepali uses the palatal ञ्च, never dental न्च.
    "\u092b\u094d\u091f",        # फ्ट (ft): लिफ्ट, सिफ्ट, क्राफ्ट
    "\u0928\u094d\u091a",        # न्च (nch): लन्च, रेन्च
    "\u092a\u094d\u0938",        # प्स (ps): चिप्स, वाइप्स
    "\u0932\u094d\u092c",        # ल्ब (lb): बल्ब
    "\u0928\u094d\u0925",        # न्थ (nth): मन्थ
    "\u0932\u094d\u092d",        # ल्भ (lbh): भल्भ
    "\u092c\u094d\u0938",        # ब्स (bs): ग्लोब्स
    # 2026-09-19 high-confidence loanword suffixes (owner directive). The
    # े-matra forms (ेशन, ेबल) were chosen to avoid bare-nucleus Tatsama
    # collisions (दर्शन is र्शन, not ेशन); screened against the full Gold.
    "\u091f\u0947\u0921",        # टेड (ted): डाउनलोडेड
    "\u0921\u0947\u0921",        # डेड (ded): इन्कोडेड
    "\u0938\u0947\u0921",        # सेड (sed): प्रोसेस्ड
    "\u0915\u0947\u0921",        # केड (ked): ह्याकेड
    "\u092a\u0947\u0921",        # पेड (ped): टाइपेड
    "\u092c\u0947\u0921",        # बेड (bed): बेड
    "\u0915\u094d\u0936\u0928",  # क्शन (ction): फिक्शन, सेक्शन
    "\u0947\u0936\u0928",        # ेशन (ation/otion): इन्फर्मेसन
    "\u0928\u0947\u0938",        # नेस (ness): ह्याप्पीनेस, बिजनेस
    "\u0947\u092c\u0932",        # ेबल (able/ible): कम्फर्टेबल
    "\u0947\u091c",              # ेज (age/ege): प्याकेज, म्यासेज
    # 2026-09-19 high-precision suffixes (owner directive, zero native
    # collision — Gold screens empty except loans). The े/ि MATRA forms are
    # the actual orthography (पसिबल, बिल्डिङ), not independent vowels.
    "\u093f\u092c\u0932",        # िबल (-ible): पसिबल, फ्लेक्सिबल
    "\u093f\u0919",              # िङ (-ing, ङ form): बिल्डिङ, ट्रेनिङ, टेस्टिङ
    "\u093f\u0902\u0917",        # िंग (-ing, anusvara form): टेस्टिंग
    "\u093f\u092d",              # िभ (-ive): एक्टिभ, पोजिटिभ, नेगेटिभ
    "\u093f\u0915\u0932",        # िकल (-ical): प्राक्टिकल, लजिकल
    "\u0947\u0928\u094d\u0938",  # ेन्स (-ence): साइलेन्स, डिफेन्स
    # 2026-09-19 corpus audit: dental न्ज word-final (exchange / -ganj place
    # names). The only Gold words ending in न्ज are loans (गन्ज, नेपालगन्ज,
    # वीरगन्ज); native तatsama uses the palatal ञ्ज (मञ्जु, सञ्जय).
    "\u0928\u094d\u091c",        # न्ज (-nge/-nj): एक्सचेन्ज, नेपालगन्ज
    # 2026-12-06 (owner ruling): word-final र्ज / ल्ज / ट्ज are loan codas
    # (Persian/English); native and tatsama only use र्ज INTERNALLY (मार्जन,
    # अर्जुन) and never word-finally. The owner ruled लाठीचार्ज = लाठी+चार्ज
    # with NO final schwa and gave the same reading for कर्ज/दर्ज/मर्ज/लार्ज/
    # डिस्चार्ज/हर्ज, वाल्ट्ज, भोल्ज, बाइकर्ज, मेघाहर्ज ("English loan does not
    # retain the last schwa"). Gold screen: adding these changes exactly ONE
    # Gold word — लाठीचार्ज, the row the owner amended the same day — and ten
    # corpus words, every one a loan.
    "\u0930\u094d\u091c",        # र्ज (rj): चार्ज, कर्ज, दर्ज, मर्ज, लार्ज
    "\u0932\u094d\u091c",        # ल्ज (lj): भोल्ज
    "\u091f\u094d\u091c",        # ट्ज (tj): वाल्ट्ज
    # 2026-09-20 (owner suggestion): -वेट (weight/wait) is a loan-only coda
    # (स्वेट is the only Gold word ending in वेट, already foreign) — useful for
    # future loans like प्राइवेट/हेवीवेट.
    "\u0935\u0947\u091f",        # वेट (-weight/-wait): प्राइवेट, हेवीवेट
    # -ance is already covered by the existing "\u0928\u094d\u0938" (न्स).
    # 2026-09-25 (owner directive, Batch 16): close the "-land" / plural-s
    # classifier gap. The ENGINE already handles both — has_land_suffix
    # (ल्याण्ड/ल्यान्ड) and has_rs_loan_suffix (_LOAN_S_CODAS incl. म्स) — so the
    # engine's OUTPUT is correct; but the OOV flagger/resolver only consulted
    # THIS list, so होमल्याण्ड/इङ्गल्याण्ड/रुटल्याण्ड/हाइल्याण्ड and
    # पिटूरुम्स/कोलोसियम्स were flagged yet never auto-resolved. Listing the two
    # forms here makes has_english_loan_ending() agree with the engine.
    # Gold-neutral (measured, tools/_probe_loan_endings.py): L1 3566/3566, 0
    # Gold words change — Gold's ल्याण्ड/ग्रीनल्याण्ड/थाइल्याण्ड already carry
    # is_land_loan and एम्स/गेम्स/टाइम्स already carry is_rs_loan, so the added
    # is_eng_loan tag is redundant there.
    "\u0932\u094d\u092f\u093e\u0923\u094d\u0921",  # ल्याण्ड (-land, retroflex ण्ड)
    "\u092e\u094d\u0938",        # म्स (-ms plural): टाइम्स, गेम्स, पिटूरुम्स
    # 2026-09-26 (owner directive, Batch 17): close further loan-cluster gaps.
    # ट्स and र्ट were ALREADY present (checked); these four are new.
    "\u0930\u094d\u0915\u094d\u0938",  # र्क्स (-rks): वर्क्स (headworks, autoworks)
    "\u0928\u094d\u0938\u094d\u091f",  # न्स्ट (-nst): कन्स्ट्रक्सन, इन्स्टल
    "\u0915\u094d\u0938\u0928",        # क्सन (-ction/-xion): रिकन्स्ट्रक्सन
    "\u092e\u0947\u0928\u094d\u091f",  # मेन्ट (-ment): कमेन्ट, डकुमेन्ट (also in
                                       # LOAN_AFFIX_SIGNATURES; listed here so the
                                       # END-anchored lane agrees)
    # 2026-09-26 (owner directive, Batch 18): the English "park" loan tail.
    # NOTE: for TAGGING this is REDUNDANT — every पार्क-ending word already
    # carries is_park_loan (has_park_loan_tail, len>3, minus मधुपर्क which does
    # NOT end in पार्क), so auto_tag's `foreign` OR (line ~950) is unchanged.
    # It is listed so has_english_loan_ending() — which the OOV resolver
    # consults — agrees with the engine, exactly as Batch 16 did for ल्याण्ड/म्स.
    # Gold screen (tools/_snap_engine.py diff): 3 Gold words end in पार्क
    # (पार्क, बसपार्क, ड्रिमपार्क), all already foreign loans.
    "\u092a\u093e\u0930\u094d\u0915",  # पार्क (-park): फुडपार्क, बसपार्क, ड्रिमपार्क
)
# Rejected destructive candidates (owner directive 2026-09-19), NOT added:
#   -ली/-अल्ली (नेपाली, खाली, जङ्गली), -इक (दैनिक, आर्थिक, सामाजिक),
#   -चर (समाचार, विचार, प्रचार), -सन (प्रशासन, शासन, आसन),
#   -अस (मानस, कर्कश, सरस), -जन (जन, सज्जन).
_NATIVE_LOAN_ENDING_EXCLUDE = {
    "\u092b\u0941\u0919\u0932\u093f\u0919",  # फुङलिङ
    "\u091d\u0941\u0928\u094d\u0921",        # झुन्ड (native: keeps its schwa)
}

# Orthographic foreign-character guard (owner directive 2026-09-19; the
# Candra-O pair was removed 2026-09-28). Hindi Nuqta letters (precomposed फ़/ज़
# or any nuqta U+093C) are guaranteed non-native — standard Nepali does not use
# them — so their presence marks a foreign loan regardless of the ending.
#
# REMOVED 2026-09-28 — the Candra-O pair: independent ऑ (U+0911) and matra ॉ
# (U+0949). They mark HINDI orthography, not a Nepali loan. This tuple is read
# downstream as *definitive loan evidence* (tools/auto_resolve_loans.py:187,
# `corpus_fragment` -> return None -> accept), so their presence made the
# resolver auto-ACCEPT and PIN the Hindi spelling (रिकॉर्ड, ऑफिस) — 454 such
# rows were purged (393 with ॉ, 61 with ऑ). Nepali writes रेकर्ड / अफिस.
# Candra-E ॅ (U+0945) was never in this tuple.
_FOREIGN_ORTHO_CHARS = ("\u095e", "\u095b", "\u093c")  # फ़ ज़ nuqta


def has_foreign_orthography(s):
    """True when `s` contains a Nuqta letter (precomposed या decomposed) —
    guaranteed foreign origin. Candra-O is deliberately NOT a marker here: it
    signals Hindi orthography, not a Nepali loan (owner ruling 2026-09-28)."""
    return any(c in s for c in _FOREIGN_ORTHO_CHARS)


# Exact words introduced by the bounded Swar-English backport in
# mixed_script.py. These marks carry NO independent pronunciation decision;
# the normal loan phonology still owns it. Attached forms need separate
# evidence before extending this allowlist.
_SWAR_BACKPORT_EXACT_LOANS = frozenset({"फिडब्याक", "डेडलाइन"})


def has_english_loan_ending(s):
    """True for a guaranteed-foreign orthographic form or loan ending.

    The two exact Swar backport spellings below are deliberately NOT a
    generalized cluster heuristic or a suffix/attached-form rule. Their
    foreign tag activates the EXISTING native-loan (ड,ल) / (ड,ब) cluster
    handling, which was already used by ब्रोडब्यान्ड and मोडलिङ. Everything
    else continues through the existing ending/orthography classifiers.
    """
    if s in _SWAR_BACKPORT_EXACT_LOANS:
        return True
    if has_foreign_orthography(s):
        return True
    # Native guard (owner ruling 2026-09-19): तेज and its derivatives are
    # native, never a loan — even though the word ends in the ेज suffix.
    if s == "\u0924\u0947\u091c" or s.startswith("\u0924\u0947\u091c"):
        return False
    return s not in _NATIVE_LOAN_ENDING_EXCLUDE and s.endswith(_ENGLISH_LOAN_ENDINGS)


# ---------------------------------------------------------------------------
# -ावर (English -wer / -ower) loan coda  —  added 2026-09-30
# ---------------------------------------------------------------------------
# The English -wer/-ower loan family writes its coda with the long-ā matra
# before व: पावर (power), टावर (tower), सावर (shower), फ्लावर (flower). Native
# वर-tail words — ईश्वर, महेश्वर, स्वर, कुँवर, वर, तवर — carry NO ā matra before
# व, so the ावर anchor is already exclusive of every native collision (the
# [^श] guard gemini proposed is therefore unnecessary). Gold screen
# (tools/audit_loan_detector.py, 2026-09-30): exactly TWO Gold words end in ावर
# (पावर, टावर), both genuine English loans; 0 native rows flagged. The
# independent-vowel spelling आवर (hour) is a different codepoint (आ U+0906 vs
# ा U+093E) and is out of scope.
AVAR_SUFFIX = "\u093e\u0935\u0930"  # ा व र (matra ā + va + ra)

# Native words ending in the *string* ावर that must NOT be treated as loans.
# Gold screen is empty (no native ावर word exists); kept explicit + tested so a
# future collision is a one-line fix rather than a hunt.
_NATIVE_AVAR_EXCLUDE = frozenset()


def has_avar_loan_suffix(s):
    """True when `s` ends in the English -wer/-ower loan coda ावर (matra ā +
    व + र): पावर (power), टावर (tower), सावर (shower), फ्लावर (flower).
    Orthographically exclusive of native वर-tail words (ईश्वर, स्वर, कुँवर,
    वर, तवर) — none carries the long-ā matra before व. Gold-verified:
    2/2 Gold ावर words are loans, 0 native collisions."""
    return s.endswith(AVAR_SUFFIX) and s not in _NATIVE_AVAR_EXCLUDE


# ---------------------------------------------------------------------------
# ACTION 4 — LOANWORD CLASSIFIER LANE (owner directives 2026-09-25, extended)
# ---------------------------------------------------------------------------
# Three declarative signature families. WIRED = start-anchored English stems +
# end-anchored English affixes (see is_loanword_signature below).
#
# ---------------------------------------------------------------------------
# (a) CLUSTER signatures — *** STATUS: NOT WIRED *** (kept as documentation)
# ---------------------------------------------------------------------------
# A mid-word cluster classifier was implemented and tested, then the WIRING was
# rolled back. Evidence:
#   * the coda-स half is a NO-OP — every coda-स signature is already
#     END-anchored in _ENGLISH_LOAN_ENDINGS above (स्ट/न्ट/र्ट/र्ड/ल्ड/क्स/न्स/
#     ट्स/प्स/ब्स all present), so mid-word matching changes zero outputs;
#   * the retroflex half DROPS Layer 2 by 3 validated pins —
#     इन्फ्रास्ट्रक्चरमा, पोडकास्टरले, स्ट्याटसमा — whose native-ear
#     pronunciations RETAIN schwas the "aggressive lane" deletes.
# Layer 1 was unaffected (3566/3566); the strict gate also requires L2, so the
# cluster lane stays off. See audit/action234_report_2026-09-25.md.
#
# EXCLUDED — native, never loan markers (owner instruction + engine Gold
# screen): र्म / र्ब / र्ष (कर्म, वर्ब, वर्ष) and न्ड (झुन्ड, झन्डा, अन्डरपास —
# the engine's _LOAN_RT_CODAS already excludes न्ड for exactly this reason; the
# END-anchored न्ड rule in _ENGLISH_LOAN_ENDINGS still catches the loans).
LOAN_CLUSTER_SIGNATURES = (
    # retroflex loan conjuncts
    "\u0938\u094d\u091f",  # स्ट  (st): स्टार्ट, सिस्टम, बस्ट
    "\u0928\u094d\u091f",  # न्ट  (nt): इन्टरनेट, कन्टेन्ट, पोइन्ट
    "\u0930\u094d\u091f",  # र्ट  (rt): रिपोर्ट, सपोर्ट, कोर्ट
    "\u0930\u094d\u0921",  # र्ड  (rd): कार्ड, बोर्ड, रेकर्ड
    "\u0932\u094d\u0921",  # ल्ड  (ld): गोल्ड, फिल्ड, चाइल्ड
    # coda-स clusters (dead C + live dental स)
    "\u0928\u094d\u0938",  # न्स  (ns): डान्स, इभिडेन्स, लाइसेन्स
    "\u092e\u094d\u0938",  # म्स  (ms): टाइम्स, गेम्स, ड्रिम्स
    "\u0915\u094d\u0938",  # क्स  (ks): इन्डेक्स, बक्स, लिनक्स
    "\u092a\u094d\u0938",  # प्स  (ps): चिप्स, वाइप्स
    "\u091f\u094d\u0938",  # ट्स  (ts): इमिरेट्स, एथलेट्स
    "\u092c\u094d\u0938",  # ब्स  (bs): ग्लोब्स
)

# ---------------------------------------------------------------------------
# (b) HIGH-CONFIDENCE ENGLISH STEMS — *** WIRED ***, START-anchored
# ---------------------------------------------------------------------------
# Owner spec said "starts with OR CONTAINS". CONTAINS is unsafe and was
# rejected on corpus evidence: `युज` matched the native तatsama जलवायुजन्य
# (जलवायु + जन्य → वा|युज|न्य) and dropped its schwa. Start-anchoring removes
# the false positive and every remaining match is a genuine loan
# (इन्टरनेट, एप्पल, माइक्रोबस, डिजिटल, स्मार्टफोन, वेबसाइट, सफ्टवेयर, हार्डवेयर).
# NOTE: `एप` is start-anchored for the same reason — the native sequence
# …ए+पछि (आएपछि, भएपछि, सकिएपछि) contains `एप` as a boundary artifact.
LOAN_STEM_SIGNATURES = (
    "\u092f\u0941\u091c",              # युज   (use): युजर, युजेज
    "\u092f\u0941\u091c\u0930",        # युजर  (user): युजरहरू
    "\u092e\u093e\u0907\u0915\u094d\u0930\u094b",  # माइक्रो (micro)
    "\u0938\u094d\u092e\u093e\u0930\u094d\u091f",  # स्मार्ट (smart)
    "\u0907\u0928\u094d\u091f\u0930",  # इन्टर (inter)
    "\u0921\u093f\u091c\u093f\u091f\u0932",         # डिजिटल (digital)
    "\u0938\u092b\u094d\u091f",        # सफ्ट  (soft)
    "\u0939\u093e\u0930\u094d\u0921",  # हार्ड  (hard)
    "\u0935\u0947\u092c",              # वेब   (web)
    "\u090f\u092a",                    # एप    (app)
)

# ---------------------------------------------------------------------------
# (c) HIGH-CONFIDENCE ENGLISH AFFIXES — *** WIRED ***, END-anchored
# ---------------------------------------------------------------------------
# NOTE on नेस (owner directive 2026-09-25, gemini review): -नेस (ness) is added
# here for explicitness, but it is ALREADY covered — _ENGLISH_LOAN_ENDINGS above
# contains नेस (line ~215, "नेस (ness): ह्याप्पीनेस, बिजनेस"), so the engine
# already tags विकनेस / म्याडनेस / बिजनेस as loans. Measured: adding this entry
# changes ZERO outputs over the 31 corpus नेस bases × 7 suffix forms (217 forms).
# Gold screen: exactly ONE Gold row contains नेस (id 1753 इन्टरनेसनल) and it does
# NOT end in नेस, so Layer 1 is untouched.
LOAN_AFFIX_SIGNATURES = (
    "\u092e\u0947\u0928\u094d\u091f",  # -मेन्ट (ment): डकुमेन्ट, पेमेन्ट
    "\u0938\u093f\u092a",              # -सिप  (ship): फ्रेन्डसिप, लिडरसिप
    "\u0928\u0947\u0938",              # -नेस  (ness): विकनेस, म्याडनेस (redundant — see note)
    # 2026-09-26 (owner directive, Batch 18): -पार्क (park). Redundant for the
    # engine — _is_foreign_loan_host already returns True for any पार्क-ending
    # host via has_park_loan_tail (rules.py:3014) — but listed so the OOV
    # resolver's is_loanword_signature() lane agrees with has_english_loan_ending().
    "\u092a\u093e\u0930\u094d\u0915",  # -पार्क (park): फुडपार्क, बसपार्क
    # 2026-09-30 (gemini review, owner-approved screen): -ावर (wer/ower).
    # The English -wer/-ower coda (पावर power, टावर tower, सावर shower,
    # फ्लावर flower) is written with the long-ā matra before व. Native
    # वर-tail words (ईश्वर, स्वर, कुँवर, वर, तवर, महेश्वर) carry NO ā matra
    # before व, so the anchor is already exclusive of every native collision.
    # Gold screen (tools/audit_loan_detector.py): exactly 2 Gold ावर words
    # (पावर, टावर), both genuine loans; 0 native rows flagged. The constant is
    # defined with has_avar_loan_suffix() above (single source of truth).
    AVAR_SUFFIX,  # ावर (-wer/-ower): पावर, टावर, सावर, फ्लावर
)


def is_loanword_signature(s):
    """WIRED loan-classifier lane: True when `s` starts with a high-confidence
    English stem (LOAN_STEM_SIGNATURES) or ends with a high-confidence English
    affix (LOAN_AFFIX_SIGNATURES). Routed by rules._is_foreign_loan_host to the
    loan join-schwa-syncope lane. Screened: L1 3566/3566, full pytest green.
    The CLUSTER family is deliberately NOT consulted here (see the note above)."""
    return (any(s.startswith(x) for x in LOAN_STEM_SIGNATURES)
            or any(s.endswith(x) for x in LOAN_AFFIX_SIGNATURES))




def has_land_suffix(s):
    """True when `s` ends in the English "-land" calque suffix ल्याण्ड/ल्यान्ड
    (retroflex OR dental nasal), optionally followed by the "Netherlands"-style
    plural tail स् (dead) or स (conjunct): थाइल्याण्ड, इंग्ल्यान्ड,
    नेदरल्याण्डस्, नेदरल्यान्ड्स, स्कटल्यान्ड. The ण्-ड/न्-ड conjunct-final
    sequence is orthographically UNIQUE to the English "-land" loan ending (no
    native/tatsama word ends in -ल्याण्ड/-ल्यान्ड or their स्-tailed forms), so
    every such word is a foreign loan whose final ड deletes its inherent /a/
    (U5.C5 donor-no-schwa)."""
    if s.endswith(LAND_SUFFIX) or s.endswith(LAND_SUFFIX_N):
        return True
    if s.endswith((LAND_SUFFIX + "\u0938\u094d", LAND_SUFFIX_N + "\u0938\u094d",
                   LAND_SUFFIX + "\u0938", LAND_SUFFIX_N + "\u0938")):
        return True
    return False


# Matras (dependent vowels) used to detect ajanta vs halanta word shape.
_MATRA_SET = {
    "\u093e", "\u093f", "\u0940", "\u0941", "\u0942", "\u0943",
    "\u0944", "\u0945", "\u0946", "\u0947", "\u0948", "\u0949",
    "\u094a", "\u094b", "\u094c", "\u094d", "\u094e", "\u094f",
    "\u0900", "\u0901", "\u0902", "\u0903",  # chandrabindu, anusvara, visarga
}

# L_neg class (Newar-origin / surname conjunct-final; C1-Lneg -> DELETE).
L_NEG = {"मञ्च", "गञ्ज", "पन्त"}


def NFC(text):
    """R1.3 — canonical composition."""
    return unicodedata.normalize("NFC", text)


# Spelling variants that are phonetically identical (native-confirmed): the same
# word is written two ways. We map the less-common spelling onto the canonical
# one so the rule engine needs only ONE entry. Confirmed by native review:
#   मंच (anusvara ं) == मञ्च (conjunct ञ) -> both "manch".
_SPELLING_VARIANTS = {
    "\u092e\u0902\u091a": "\u092e\u091e\u094d\u091a",  # मंच -> मञ्च
}


def canonicalize(text):
    """R1.3b — NFC + collapse native-confirmed spelling variants to one form.
    Applied at the entry point of both segment() and lexicon.process so the
    engine treats मंच and मञ्च identically."""
    s = NFC(text)
    # Decomposed Devanagari matra fold (Gemini review #3 / TataBox3): some
    # source text writes a vowel as base-consonant + <aa matra> + <e matra>
    # instead of the precomposed vowel matra, e.g. महासंघकाे = क+ा+े (should be
    # क+ो). The sequence <ा U+093E> immediately followed by <े U+0947> is
    # malformed in normal Nepali (a matra is always followed by a consonant or
    # ends the word) so folding it to <ो U+094B> is safe and maps the source
    # onto its canonical golden form (mah asanghko). Covers महासंघकाे->महासंघको,
    # लाेक->लोक, दाेस्रे->दोस्रे.
    if "\u093e\u0947" in s:
        s = s.replace("\u093e\u0947", "\u094b")
    # Sibling fold for the AU vowel (owner authorization 2026-09-28). The same
    # decomposed source encoding writes <au> as base-consonant + <aa matra> +
    # <ai matra> instead of the precomposed <ौ U+094C>, e.g. काठमाडाैँ =
    # क+ा+ठ+म+ा+ड+ा+ै+ँ (should be काठमाडौँ), माैसम = म+ा+ै+स+म (should be
    # मौसम). <ा U+093E> followed by <ै U+0948> is exactly as malformed as the
    # ाे case above (two adjacent matras cannot occur in well-formed Nepali),
    # so folding to <ौ U+094C> is safe. This is the upstream half of the fix
    # for the 136 legacy-au tokens the Step 1a artifact filter was discarding
    # (see audit/step1a_assessment_2026-09-28.md).
    if "\u093e\u0948" in s:
        s = s.replace("\u093e\u0948", "\u094c")
    # Decomposed INDEPENDENT-vowel fold (owner approval 2026-12-05): some
    # source text writes an independent vowel as <अ U+0905> + the dependent
    # matra instead of the precomposed letter, e.g. अावश्यक = अ+ा+व... should
    # be आवश्यक, अोहो = अ+ो+हो should be ओहो. A dependent matra can never
    # legally follow an independent vowel in well-formed Devanagari, so the
    # sequence is always malformed and the fold is safe. Gold contains ZERO
    # words with this shape, so the fold cannot contradict Gold. This is the
    # upstream half of the rule fix; without it the engine reads the two
    # characters as two separate vowels (अावश्यक -> a a: ...).
    if "\u0905" in s:
        for _m, _v in (
            ("\u093e", "\u0906"),  # ा -> आ
            ("\u093f", "\u0907"),  # ि -> इ
            ("\u0940", "\u0908"),  # ी -> ई
            ("\u0941", "\u0909"),  # ु -> उ
            ("\u0942", "\u090a"),  # ू -> ऊ
            ("\u0943", "\u090b"),  # ृ -> ऋ
            ("\u0947", "\u090f"),  # े -> ए
            ("\u0948", "\u0910"),  # ै -> ऐ
            ("\u094b", "\u0913"),  # ो -> ओ
            ("\u094c", "\u0914"),  # ौ -> औ
        ):
            s = s.replace("\u0905" + _m, _v)
    # Spurious zero-width joiner (U+200D) — phonemically inert; strip it so
    # decomposed/ZWJ source variants normalize cleanly (e.g. गर्‍यौं->गर्यौं).
    if "\u200d" in s:
        s = s.replace("\u200d", "")
    # Zero-width non-joiner (U+200C) — typographic shaping control, NOT
    # phonemic in Devanagari orthography. It only suppresses a conjunct
    # ligature (भगवान्+U+200C+को == भगवान्को == भगवानको). Strip it so every
    # shaping variant of a spelling converges on ONE lexical interpretation
    # (post-red-team repair, 2026-08-12).
    if "\u200c" in s:
        s = s.replace("\u200c", "")
    if s in _SPELLING_VARIANTS:
        return _SPELLING_VARIANTS[s]
    return s


def is_dead(s):
    """R1.4 — true if the string ends in a virama (dead final consonant)."""
    return s.endswith(VI_RAMA)


# Devanagari consonant base range (KA..HA, U+0915..U+0939). Excludes matras,
# virama, chandrabindu/anusvara, and independent vowels (अ..औ, U+0905..U+0914).
_CONSONANT_BASE = ("\u0915", "\u0939")


def is_consonant_base(c):
    """True if char c is a Devanagari consonant base (no inherent-vowel mark)."""
    return "\u0915" <= c <= "\u0939"


def is_halo(s):
    """True if the word is a single live consonant with NO matra / vowel mark /
    virama (e.g. म, त, क, स). Such a word is always pronounced with its
    inherent /a/ (ma, Ta, ka, sa) — there is no following syllable to absorb it.
    A consonant WITH a matra (मा, कि) or virama (क्) is NOT a halo."""
    cps = list(NFC(s))
    if len(cps) != 1:
        return False
    return is_consonant_base(cps[0])


def split_chars(s):
    """Return list of unicode characters (Devanagari is not one-codepoint-per-
    grapheme; virama+consonant form conjuncts but we keep raw cps)."""
    return list(s)


def _has_virama_before_letter(s):
    """True if any virama is followed by a non-virama char (i.e. a conjunct or
    dead-and-then-something). Used to detect conjunct clusters."""
    cps = list(s)
    for i, c in enumerate(cps):
        if c == VI_RAMA and i + 1 < len(cps) and cps[i + 1] != VI_RAMA:
            return True
    return False


def detect_conjuncts(s):
    """Return a list of conjunct clusters found as (deadC, liveC) boundaries.
    A conjunct = a dead consonant (C + virama) immediately followed by a live
    consonant. We report each 'X\u094dY' as a conjunct, and also whether the
    final consonant is dead."""
    conjuncts = []
    cps = list(s)
    i = 0
    while i < len(cps):
        if cps[i] == VI_RAMA and i + 1 < len(cps):
            # preceding live char (we may have already consumed the base)
            if i >= 1:
                prev = cps[i - 1]
                nxt = cps[i + 1]
                # prev is the dead consonant base, nxt is the following live consonant
                conjuncts.append((prev, nxt))
                i += 2
                continue
        i += 1
    return conjuncts


def _ends_with_conjunct_final(s):
    """True if the word ends in a conjunct whose SECOND member is the terminal
    (i.e. ...C1 virama C2  and C2 is the last char -> conjunct-final)."""
    cps = list(s)
    n = len(cps)
    if n >= 3 and cps[n - 2] == VI_RAMA:
        # last-char preceded by virama => the last char is a live consonant
        # attached to a dead one -> conjunct-final shape
        return True
    return False


def _word_ends_in_dead(s):
    """True if the final shape is a single dead consonant (...C + virama)."""
    return s.endswith(VI_RAMA)


# Verb-final suffix shapes: the cluster at word-end is a MORPHOLOGICAL boundary
# (stem + verb suffix), NOT a true C1 conjunct that retains its vowel.
# e.g. भन्छ = भन् + छ (न्+छ), सुत्छ = सुत् + छ, हुन्छ = हुन् + छ,
#      भन्एन = भन् + ए + न (ए+न verb-negative), सुतएन = सुत् + ए + न.
# In all these the terminal consonant (छ/न/र) is word-final and its inherent
# schwa is DELETED (C0), exactly as the independent Academy GT dictates.
# Treating न्+छ / ए+न as a plain C1 conjunct would wrongly RETAIN the final
# schwa (the Kala 'r ax' class of defect). We detect this and suppress C1.
_VERB_FINAL_LAST = {"\u091b", "\u0930", "\u0928"}  # छ, र, न
_EE_MATRA = "\u0947"   # े (ए matra)
_EE_INDEP = "\u090f"   # ए (independent vowel)
_EE_AI_MATRA = "\u0948" # ै (ऐ matra)
_EE_AI_INDEP = "\u0910"  # ऐ (independent vowel)


def ends_in_verb_suffix(s):
    """True if the word ends in a verb-final suffix whose terminal consonant's
    inherent schwa is deleted (C0/C6), not retained (C1).

    IMPORTANT: a bare conjunct-final noun such as अर्थशास्त्र (ends in त्र =
    त्+र) or ग्रन्थ (ends in न्थ) must NOT be treated as a verb. The verb
    pattern is specific: the verb ENDING छ (after a virama: न्+छ / त्+छ), or a
    negative एन/ऐन (ए/े/ै + न|र). A generic 'virama + {र,न}' match would
    wrongly fire on conjunct-final nouns — that is excluded here."""
    cps = list(s)
    n = len(cps)
    if n < 2:
        return False
    # ends in virama (न्) -> verb negative/final (also caught by C0 dead-final)
    if cps[-1] == VI_RAMA:
        return True
    # Present-negative verb -दैन (10/10 Gold: गर्दैन, हुँदैन, दिँदैन, सक्दैन,
    # ...): passive & long stems like सकिँदैन/पाइँदैन/देखिँदैन/बताउँदैन must not
    # be cut off by the generic stem-length guard below. No Nepali noun ends in
    # दैन. Ported from the sibling branch's 2026-12-04 fresh-crawl fix.
    if n >= 4 and s.endswith("\u0926\u0948\u0928"):
        return True
    # verb ending छ after a virama: न्+छ / त्+छ (भन्छ, सुत्छ, हुन्छ)
    if cps[-2] == VI_RAMA and cps[-1] == "\u091b":
        return True
    # verb negative एन/ऐन: ए/ै (INDEPENDENT vowel only) + (न|र)  e.g. भएन, सुतएन
    # NOTE: matra े (U+0947) is intentionally excluded to avoid mistagging
    # proper names like बालेन (बा+ले+न) as verbs. Only independent vowels
    # ए (U+090F) and ऐ (U+0910/U+0948) trigger verb-final detection.
    # Fix 5+ (stêm-aware guard): only register as verb if the stem before
    # the final vowel+न/र is a registered/honoured verb stem OR is short
    # (≤3 cps). Long stems like "डाउनलाइन" would never trip the verb gate.
    if cps[-2] in (_EE_INDEP, _EE_AI_MATRA, _EE_AI_INDEP) and cps[-1] in _VERB_FINAL_LAST:
        stem = s[:-2]  # strip the (ए/ऐ + न/र) ending
        stem_cps = [c for c in stem if c not in (ANUSVARA, CHANDRABINDU)] if False else list(stem)
        if len(stem_cps) >= 5 and VI_RAMA not in stem_cps:
            return False  # long stem → proper noun, loanword, or compound
        return True
    # verb negative एन with MATRA े (U+0947) + live न: e.g. रहेन (रह्+े+न).
    # The matra form is deliberately NOT handled by the generic ए/ऐ branch
    # (which only fires on INDEPENDENT ए/ऐ) because proper nouns like बालेन
    # (बा+ले+न) would be mistagged as verbs. A dedicated stem allowlist keeps
    # genuine verb-negatives like रहेन (native-speaker confirmed) live-final
    # while leaving बालेन/नरेन/कालेन as non-verbs.
    # Foreign loan guard: words with English-loan retroflex codas, land suffixes,
    # or long stems (≥6 chars) are likely foreign loans, not verb-negatives.
    # (ब्लकचेन stem "ब्लकच" = 5 chars + े+न = 7 total; real verb-negatives
    # like रहेन are short: stem "रह" = 2 chars + े+न = 4 total.)
    if cps[-2] == _EE_MATRA and cps[-1] == "\u0928":
        if has_loan_rt_coda(s) or has_land_suffix(s) or has_rs_loan_suffix(s):
            return False
        _w_cps = list(NFC(s))
        for _wi in range(len(_w_cps) - 1):
            if _w_cps[_wi + 1] == VI_RAMA and _wi + 2 < len(_w_cps):
                _c1 = _w_cps[_wi]
                _c2 = _w_cps[_wi + 2]
                if (_c1 in ("\u092c", "\u0917") and _c2 == "\u0932") or \
                   (_c1 in ("\u0917", "\u0924") and _c2 == "\u0930"):
                    return False
        stem = s[:-2]
        stem_cps = list(stem)
        if len(stem_cps) >= 6:
            return False
        if _stem_is_verb_negative_matra(stem):
            return True
        return False
    # infinitive उन (independent vowel उ + न). Short verbs like आउन (3 cps)
    # must still be caught; only exclude known non-verb nouns like साउन (month).
    _NON_VERB_UN = {"साउन", "फागुन"}
    if cps[-2] == "\u0909" and cps[-1] == "\u0928" and s not in _NON_VERB_UN \
            and not _is_english_own_loan(s):
        return True
    # हुन (matra ु + live न): the infinitive of हुनु (to be). The dead form
    # हुन् is caught above (virama). Only हुन is a verb here; matra-ु+न nouns
    # (सुन, गुन, धुन, जुन) are NOT.
    if s == "हुन":
        return True
    # negative इन (independent vowel इ + ন) e.g. होइन (hoina), पाइन
    # Stem-aware check (Fix 5+): don't classify ANY word ending in इ-न as
    # verb-negative. Only the HONOURED verb-stem list counts, plus a
    # conservative native-verb heuristic (independent vowel prefix).
    # This rules out loanwords such as:
    #   अनलाइन, इनलाइन, एयरलाइन, साइन, डिजाइन, माइन, etc.
    if n >= 3 and cps[-2] == "\u0907" and cps[-1] == "\u0928":
        stem = s[:-2]  # remove इ-न ending
        if _stem_is_verb_negative(stem):
            return True
        return False
    # future copula नेछ (न + े + छ): पुर्याउनेछ, हुनेछ, गर्नेछ. The -नेछ
    # terminal (participle -ने + copula छ) is always the future/auxiliary
    # copula in spoken Nepali, so it is registered as a verb-final.
    if n >= 3 and cps[-3] == "\u0928" and cps[-2] == _EE_MATRA and cps[-1] == "\u091b":
        return True
    return False


# Honest verb-stem set for होइन / पाइन / खाइन / सुतएन / आउन etc. family.
# These are the only stems whose negative / infinitive ...इन / ...एन / ...उन
# forms are recognized as verbs by native speech. Anything outside this list
# ending in इ-न is presumed to be a loanword / proper noun / lexical noun.
# Add entries ONLY with native-ear confirmation; expanding lazily is the
# safe direction (under-classify rather than over-classify).
#
# SCOPE (workflow §9): this resource exists ONLY for the negative-form rule.
# It is NOT the general registry of Nepali verb stems — general verb
# attestation lives in nspc/core/verb_stems.py::VERIFIED_VERB_STEMS. Do NOT
# add a root here merely to make generic CLR (or any context rule) recognize
# it. A root is added here only when its ...इन/...उन negative form is itself
# natively verified as a natural Nepali word.
#
# The noun-verb homograph roots नाच/जित/हार/सोच/खोज/दौड/नाप/तौल/लुट/ठग are
# NOT added here on purpose: they are valid Nepali verb stems (नाच्नु, जित्नु,
# हार्नु, सोच्नु, खोज्नु, दौड्नु, नाप्नु, तौल्नु, लुट्नु, ठग्नु) so they DO
# belong in VERIFIED_VERB_STEMS, but their ...इन negative forms (नाचिन, जितिन,
# हारिन, ...) are not standard natural Nepali (the standard negative-past is
# the matra-े+न form नाचेन/जितेन/हारेन, already productive above). Keeping them
# out of _VERB_NEG_STEMS prevents claiming an unverified negative form.
# Likewise the shared Hindi-Nepali homographs बन (forest), सुत (thread),
# चल (gait), मार (strike), काट (cut), बात (talk), जल (water), रंग (color) are
# NOT added — their NOUN readings are Hindi (Nepali: जङ्गल, धागो, चाल, प्रहार,
# कटाई, कुरा, पानी, रङ) and importing them would silently import Hindi noun
# semantics into the Nepali collision pool (§11 NON_TARGET_NOUN_READING).
_VERB_NEG_STEMS = {
    "हो", "पा", "खा", "गर", "जा", "आउ", "बुझ", "थाह", "राख",
    "तोक", "मिल", "भेट", "पाउ", "लेख", "बोल", "सुन", "हेर",
    "खेल", "बस", "बसाइ", "चल", "चलाइ", "ल्याउ", "छा", "छर",
    "देख", "देखाउ", "भर्न", "रोक", "बन", "बनाउ", "उठ", "थिच",
    "भन", "छोड", "सुत", "रम", "बुझ", "सुन", "चिन", "मेट",
}


# Matra-े+न verb-negatives (native-speaker confirmed): the suffix एन written
# as matra े + live final न (रहेन = रह्+े+न, गरेन = गर्+े+न, झरेन = झर्+े+न)
# is the PRODUCTIVE negative-past marker — almost any verb stem forms it, so
# these words RETAIN the final /a/ (rahena, garena, jharena, ...) exactly like
# गर्दैन/gardaina. The generic ए/ै+न branch fires only on INDEPENDENT ए/ऐ, so
# matra-े+न is handled here. Proper nouns that happen to share the shape
# (नरेन = a person's name, बालेन, कालेन) must NOT be mistagged; they are
# excluded by a stem denylist. Default is therefore RETAIN, denylist is the
# exception — the opposite of the इन/उन allowlist policy, because े+न words
# are overwhelmingly verbs in real text.
# POLICY (grammar > proper nouns): when a productive grammatical form collides
# with a proper noun, default to the grammatical form. Mispronouncing a core
# verb breaks sentence semantics; mispronouncing a proper noun is an acceptable
# context-free-G2P limitation. So बाल (बालेन = past-negative of बाल्नु "to
# light" -> bālena) is NOT in the denylist; only stems with no standard verb
# (नर्नु, काल्नु are not standard verbs) stay as proper-noun exceptions.
_VERB_EN_MATRA_NOUN_STEMS = {
    "नर", "काल",
}


def _is_english_own_loan(word):
    """True for English -own loanwords (टाउन, डाउन, क्राउन, ब्राउन, क्लाउन)
    whose onset is a retroflex stop (ट/ड) or a C+्+(र|ल) cluster before ाउन.
    Native Nepali -ाउन verbs (गाउन, पाउन, ल्याउन, भ्याउन, बनाउन) are untouched.

    Ported from the sibling branch's 2026-12-04 fresh-crawl fix; the -ाउन
    infinitive branch otherwise treats every ा+उ+न word as a live-final verb
    and wrongly retains the final schwa of English loans (टाउन -> T a: u n a).
    """
    if not word.endswith("\u093e\u0909\u0928"):  # ाउन
        return False
    onset = word[:-3]
    if len(onset) == 1 and onset in ("\u091f", "\u0921"):  # ट, ड
        return True
    if len(onset) == 3 and onset[1] == VI_RAMA and onset[2] in ("\u0930", "\u0932"):
        # क्राउन, ब्राउन, क्लाउन, ड्राउन, ग्राउन (ल्याउन/भ्याउन have य)
        return True
    return False


def _stem_is_verb_negative_matra(stem):
    """Decide whether a stem written with matra-े+न (e.g. झरेन) is a genuine
    verb-negative. Default TRUE (productive suffix); exclude stems with NO
    standard verb (नर्नु, काल्नु) AND single-onset stems with no prior vowel
    (पेन, चेन, येन, केन, फेन, ट्रेन, प्लेन, क्रेन, ड्रेन — Nepali past-negative
    -ेन verbs always have a syllable before the final consonant; monosyllabic
    roots use independent ए: आएन, गएन, खाएन, दिएन, लिएन). बालेन still defaults
    to the verb-negative bālena per the grammar > proper-noun policy."""
    if stem in _VERB_EN_MATRA_NOUN_STEMS:
        return False
    # Single consonant (क, प, च, य, ल, म, फ, स, ...) or single onset cluster
    # (ट्र, प्ल, क्र, ड्र, ब्र, ग्र, स्य, श्य) -> noun/loan, never a -ेन verb.
    if len(stem) == 1:
        return False
    if len(stem) == 3 and stem[1] == VI_RAMA and stem[2] in ("\u092f", "\u0930", "\u0932"):
        return False
    return True


def _stem_is_verb_negative(stem):
    """Decide whether a stem ending in -इन or -एन/ऐन is a legitimate
    negative verb infinitive. Conservative: only TRUE if the stem is
    explicitly registered in _VERB_NEG_STEMS. Anything else falls back to
    the loanword / native-noun path.

    Why allowlist-only and not the length+ending heuristic: a stem like "सा"
    (technically "स" + matra ा) has length 2 and ends in a vowel; that
    shape could be a native verb stem ("सा" हुनु = "to give") OR the start
    of the English loanword "साइन". Without a verb-lemma DB, the safe opera­
    tion is: if not in the allowlist, classify as NON-verb. False-negatives
    (e.g. a real negative form whose stem was never added) are far less
    harmful than false-positives (a loanword mispronounced because the
    engine thinks it's a verb).
    """
    if stem in _VERB_NEG_STEMS:
        return True
    return False


# Vowel-final-stem -न verb forms whose final schwa is RETAINED. CURATED, not a
# productive matra+न rule -- see the comment at the use site. Every entry is a
# word whose ONLY reading is the verb form (or whose verb form is the attested
# one); noun-shaped neighbours are deliberately absent.
#
#   हुन  हुनु (to be)        -> huna    [Gold: h u n a]
#   लिन  लिनु (to take)      -> lina    [Gold: l i n a]
#   रहन  रहनु (to stay)      -> rahana  [Gold 2743: r a h a n a]
#
# लिन added 2026-10-01 (owner report). Without it the U5 default was C6 DELETE,
# so `लिन` read `l i n` in every NON-sentence-final context -- e.g.
# `बिल लिन अर्थ मन्त्रालयले` -> `l i n`, CONTRADICTING Gold. Standalone it read
# `l i n a` only because the CLR imperative rule (_IMP_FREQ in
# context_clr.py) fires on a bare/sentence-final stem; the L1 gate evaluates
# Gold words context-free, so it never saw the divergence.
#
# रहन added 2026-11-06 — OWNER GOLD AMENDMENT, not an engine fix. The owner
# ruled by ear that `रहन` is a verb and retains its final schwa ("rahana").
# Gold 2743 had recorded `r a h a n` AND the engine agreed with it, so the
# owner explicitly chose to AMEND Gold itself (option A, see
# D:\nspc_output\20261106_owner_rulings.md). Gold is EVIDENCE and is never
# rewritten to match the engine; here it was corrected by the owner's ear and
# the engine was moved alongside it. Curated EXACT WORD only — a productive
# matra+न rule is forbidden: सुन/गुन/धुन/जुन/दिन/पान are Gold-verified DELETE.
#
# OWNER CLARIFICATION (same day): "रहन is a verb just like गर्न so rahana, but
# गहन is not a verb so it become gahan". रहन and गहन are ORTHOGRAPHICALLY
# IDENTICAL (C + ह + न) — no spelling signal separates them, so the distinction
# MUST be word-level. Census over Gold + lexicon + corpus: 95 words end in हन,
# exactly ONE (रहन) retains the final /a/, the other 94 (गहन, दहन, वहन,
# प्रोत्साहन, सहन, मोहन ...) DELETE. A productive "-हन -> -hana" rule would
# break all 94. By contrast गर्न / भर्न / चल्न / लेख्न are a DIFFERENT shape
# (dead consonant + न, i.e. a virama); that IS an orthographic signal and U5
# C1 conjunct-final retention handles them without any curated word. See
# tests/test_owner_rulings_20261106.py::VERB_NONVERB_BOUNDARY.
_VERB_FINAL_LIVE_WORDS = frozenset((
    "\u0939\u0941\u0928",   # हुन
    "\u0932\u093f\u0928",   # लिन
    "\u0930\u0939\u0928",   # रहन
))


def verb_final_live(word):
    """True if the word is a verb form whose ABSOLUTE FINAL consonant is LIVE
    (not a virama). Per native-speaker validation these RETAIN the final
    inherent /a/:
        भन्छ  (न्+छ, ends in live छ) -> 'bhanch-a'  (retain)
        सुत्छ  (त्+छ, ends in live छ) -> 'sutch-a'   (retain)
        भएन  (ए+न, ends in live न)  -> 'bhaen-a'    (retain)
    Contrast with हुन्छन् which ends in न् (virama, DEAD) -> deletes (C0).
    NOTE: this OVERRIDES the corpus GT for भन्छ/सुत्छ (which encoded DELETE);
    native-speaker committee confirmed live-final verb endings retain. See
    SPECIFICATION.md R6.3b."""
    cps = list(NFC(word))
    n = len(cps)
    if n < 2:
        return False
    if cps[-1] == VI_RAMA:
        return False  # dead final (न्) -> not live-final-retain
    # Honorific negative verb: (दिनु|हुनु|सक्नु|गर्नु ...) + भएन. Unambiguously a
    # verb-negative (e.g. दिनुभएन -> dinu bhayen-a), so it RETAINs the final
    # inherent /a/. Formerly the stem-length guard below wrongly rejected these
    # compounds (stem "दिनुभ" has >=5 cps with no virama) and they fell to C6
    # DELETE. No Nepali noun ends in भएन, so this is safe.
    if word.endswith("भएन"):
        return True
    # Present-negative verb -दैन (10/10 Gold): passive and causative stems
    # (सकिँदैन, पाइँदैन, देखिँदैन, बताउँदैन, जानुहुँदैन) have >=5 stem codepoints
    # without a virama and were wrongly rejected by the length guard below.
    # No Nepali noun ends in दैन. Ported from the sibling branch (2026-12-04).
    if n >= 4 and word.endswith("\u0926\u0948\u0928"):
        return True
    # live छ after a virama (न्+छ / त्+छ)
    if cps[-2] == VI_RAMA and cps[-1] == "\u091b":
        return True
    # live न/र after ए/ऐ (independent vowel only)  e.g. भएन, छैन
    # NOTE: matra े (U+0947) excluded — see ends_in_verb_suffix for rationale.
    # NOTE (2026-09-07): छ excluded here — the ए/ै+छ shapes (गराउँदैछ,
    # लगाउँदैछ) are progressive-participle+copula verbs whose final /a/
    # retains via the dedicated live-final-छ branch BELOW, not via the
    # stem-guarded भएन/छैन path (whose length guard wrongly rejected
    # गराउँदैछ's 6-cps stem and dropped its final schwa to C6 DELETE).
    if cps[-2] in (_EE_INDEP, _EE_AI_MATRA, _EE_AI_INDEP) and \
            cps[-1] in ("\u0930", "\u0928"):
        # Productive negative-verb suffix दैन / छैन (owner approval
        # 2026-12-05): EVERY negative form keeps its final inherent /a/,
        # regardless of stem length. The old stem-length guard (>=5 cps with
        # no virama -> DELETE) was written to protect foreign loans, but it
        # wrongly caught long verb stems: गराइँदैन, ठानिँदैन, दिइँदैन, सकिंदैन,
        # चाहिँदैन, बदलिँदैन all lost the final a. Two independent sources:
        #   * Gold: all 11 Gold -दैन/-छैन rows keep it (गर्दैन, हुँदैन, ...);
        #   * Silver: the corpus -इँदैन forms (गरिँदैन, चाहिँदैन, ...) all
        #     end `... d ai n a`.
        # दैन/छैन is a bounded orthographic suffix (negative present + the
        # copula negative); no Nepali noun ends in either, so this cannot
        # over-fire. Other ै+न shapes (जैन, हैन) are untouched.
        if word.endswith("\u0926\u0948\u0928") or word.endswith("\u091b\u0948\u0928"):
            return True
        stem = NFC(word)[:-2]
        stem_cps = list(stem)
        if len(stem_cps) >= 5 and VI_RAMA not in stem_cps:
            return False
        return True
    # live न after matra े (U+0947): e.g. रहेन (रह्+े+न) -> rahena.
    # Allowlist-gated (see ends_in_verb_suffix) so proper nouns stay non-verb.
    # Foreign loan guard: long stems (≥6 CPS) are likely foreign loans
    # (ब्लकचेन stem "ब्लकच" = 5 CPS, माउन्टेन stem "माउन्ट" = 6 CPS)
    # or compounds, not verb-negatives (real verb-negatives like रहेन have
    # short stems: "रह" = 2 CPS).
    if cps[-2] == _EE_MATRA and cps[-1] == "\u0928":
        if has_loan_rt_coda(word) or has_land_suffix(word) or has_rs_loan_suffix(word):
            return False
        # English loan cluster guard: words with non-native consonant clusters
        # (ब्ल, ग्र, ट्र, etc.) are foreign loans, not verb-negatives.
        _w_cps = list(NFC(word))
        for _wi in range(len(_w_cps) - 1):
            if _w_cps[_wi + 1] == VI_RAMA and _wi + 2 < len(_w_cps):
                _c1 = _w_cps[_wi]
                _c2 = _w_cps[_wi + 2]
                if (_c1 in ("\u092c", "\u0917") and _c2 == "\u0932") or \
                   (_c1 in ("\u0917", "\u0924") and _c2 == "\u0930"):
                    return False  # English cluster → not a verb
        stem = NFC(word)[:-2]
        stem_cps = list(stem)
        if len(stem_cps) >= 6:
            return False  # long stem → foreign loan or compound, not verb
        if _stem_is_verb_negative_matra(stem):
            return True
        return False
    # infinitive उन (independent vowel उ + live न) -> -उन verb suffix
    # (causative/infinitive: गराउन, बनाउन, जनाउन, आउन, पुर्याउन, ल्याउन,
    # हटाउन, मिलाउन, खुलाउन, बढाउन, सिकाउन, उडाउन, पढाउन, खुवाउन, देखाउन ...).
    # Native-ear rule: the -उन suffix RETAINS its final schwa (garauna, auna,
    # puryauna). This is PRODUCTIVE on verbs, so no stem allowlist is
    # needed. Only exclude the known non-verb months साउन/फागुन (independent उ)
    # and the 2-char pronoun उन (he). Words with the MATRA उ (सुन, गुन, जुन,
    # धुन) use U+0941, not the independent U+0909, so they are untouched.
    _NON_VERB_UN_LIVE = {"साउन", "फागुन"}
    if n >= 3 and cps[-2] == "\u0909" and cps[-1] == "\u0928" and \
            word not in _NON_VERB_UN_LIVE and not _is_english_own_loan(word):
        return True
    # हुन (matra ु + live न): the infinitive of हुनु (to be) -> huna [ɦuna].
    # Distinct from the dead form हुन् (virama) which deletes.
    #
    # CURATED — never a productive matra+न rule. The vowel-final-stem -न verb
    # forms have NO virama, so the C1 conjunct-final retention cannot fire and
    # they fall to the C6 DELETE default. Their noun-looking neighbours are
    # indistinguishable by shape and MUST stay DELETE:
    #     सुन=gold, गुन=quality, धुन=tune, जुन=which, पान=betel, खान=mine,
    #     दिन=day, तिन/जिन/यिन=pronouns
    # All of those are Gold-verified DELETE (`खान` = kh a: n, `पान` = p a: n,
    # `दिन` = d i n), so a shape-based rule would break L1.
    if word in _VERB_FINAL_LIVE_WORDS:
        return True
    # negative इन (independent vowel इ + live न) e.g. होइन (hoina)
    # Stem-aware (Fix 5+): same logic as ends_in_verb_suffix.
    if n >= 3 and cps[-2] == "\u0907" and cps[-1] == "\u0928":
        stem = NFC(word)[:-2]
        if _stem_is_verb_negative(stem):
            return True
        return False
    # future copula नेछ (न + े + छ): पुर्याउनेछ, हुनेछ -> live-final verb,
    # RETAINs the final /a/ (puryaaunecha, hunecha) via R6.3b C2b.
    if n >= 3 and cps[-3] == "\u0928" and cps[-2] == _EE_MATRA and cps[-1] == "\u091b":
        return True
    # Live-final छ after a VOWEL or live consonant (NOT after a virama):
    # the finite verb copula -छ on vowel-final stems — जलाउँछ (jalaauncha),
    # गराउँदैछ (garaaundaicha), लाग्छ (laagcha). Gold-clean generalization
    # (2026-09-07, S2b scan): ALL 18 छ-final Gold words RETAIN the final /a/,
    # zero counterexamples. The virama+छ forms (भन्छ, सुत्छ) are already
    # handled above; this branch catches the remaining vowel+छ shapes.
    # A noun never ends in bare छ in Nepali.
    if cps[-1] == "\u091b" and cps[-2] != VI_RAMA:
        return True
    return False


def analyze(word):
    """Return a dict of structural facts for a single word (already NFC).
    Used by trace + tests."""
    s = NFC(word)
    return {
        "nfc": s,
        "codepoints": [hex(ord(c)) for c in s],
        "dead_final": _word_ends_in_dead(s),
        "conjunct_final": _ends_with_conjunct_final(s),
        "conjunct_clusters": detect_conjuncts(s),
        "has_virama": VI_RAMA in s,
        "in_lneg": s in L_NEG,
    }


def auto_tag(word, **etym):
    """auto_tag(word, **etym).

    boundary_gate=False restores LEGACY raw suffix matching — used by
    INTERNAL host/sub-word evaluations whose phone decisions must remain
    byte-stable across the 2026-08-25 boundary promotion."""
    """R6.0 — build the tag tuple for U5 automatically from orthography,
    merging any explicitly supplied etymological overrides (**etym).

    The purely orthographic facts (dead, conjunct, lneg) are inferred here.
    Etymological facts (verb/func/tatsama/foreign) must be supplied by the
    caller (lexicon or classifier) — they cannot be reliably read from the
    script alone. Defaults: everything off except what orthography implies.

    Returns dict suitable for u5(orth, tags).
    """
    s = NFC(word)
    facts = analyze(s)
    # English "-land" calque (ल्याण्ड): an unambiguous orthographic loan
    # marker. Any word ending in this suffix is a foreign loan whose final
    # ड deletes its inherent /a/ (U5.C5 donor-no-schwa). This is a general
    # orthographic rule — the ONLY source of the suffix is the English
    # "-land" loan (no native/tatsama word ends in ल्याण्ड).
    is_land_loan = has_land_suffix(s)
    is_rs_loan = has_rs_loan_suffix(s)
    is_rt_loan = has_loan_rt_coda(s)
    is_eng_loan = has_english_loan_ending(s)
    # English "park" compound tail (बसपार्क/रत्नपार्क/मित्रपार्क...):
    # loan-final र्क coda. मधुपर्क excluded via _NATIVE_PARK_TAIL_EXCLUDE.
    is_park_loan = has_park_loan_tail(s)
    # A final conjunct whose terminal is a verb suffix is NOT a C1 conjunct.
    # Dead-final verb endings (न्) delete (C0); LIVE-final verb endings (छ/न)
    # RETAIN (R6.3b, native-speaker validated). Suppress conjunct so U5 does
    # not wrongly retain/delete via C1.
    is_verb_final = ends_in_verb_suffix(s)
    is_verb_final_live = verb_final_live(s)
    # Postposition detection: a word is a bare postposition if it exactly
    # matches a known postposition, or if it ends in a known postposition
    # suffix with a non-empty stem (e.g. घरमा, रामले). LEGACY semantics are
    # preserved verbatim — the `post` flag feeds u5 phone decisions and must
    # stay byte-stable. Ownership truth lives in `morph_boundary` below.
    _post = False
    # Deferred import on purpose: rules.py imports normalize at module level,
    # so a module-level import here would be circular. It is deliberately NOT
    # wrapped in a bare `except: pass` - `post` feeds u5 phone decisions, so
    # silently continuing with _post=False would change U5 branches with no
    # visible signal, and False is indistinguishable from a real "not a
    # postposition". A broken import must surface.
    from .rules import _POSTPOS_SET as _LOCAL_POSTPOS_SET
    if s in _LOCAL_POSTPOS_SET or \
            any(s.endswith(p) for p in _LOCAL_POSTPOS_SET if len(p) < len(s)):
        _post = True
    # Morphological-ownership classification (promotion 2026-08-25):
    # vibhakti | relational | blocked | none. Diagnostic/ownership layer;
    # does NOT feed u5 or the join loops.
    _morph_boundary = "none"
    try:
        from . import boundary as _boundary
        _morph_boundary = _boundary.classify(s)
    except Exception as _e:
        # Tolerant by design (diagnostic-only layer: it does NOT feed u5 or
        # the join loops), but NOT silent - a broken classifier must be
        # visible, because the "none" fallback is otherwise indistinguishable
        # from a genuine "no boundary" result. Warn once, then stay quiet.
        if not _BOUNDARY_CLASSIFY_FAILED:
            _BOUNDARY_CLASSIFY_FAILED.append(repr(_e))
            warnings.warn(
                "boundary.classify unavailable (%s); morph_boundary tags "
                "degrade to 'none' for every word" % _e,
                RuntimeWarning, stacklevel=2)
    tags = {
        # dead = virama at the very end of the word (single dead final C),
        # OR a dead-final verb suffix (न्).
        "dead": facts["dead_final"] or (is_verb_final and not is_verb_final_live),
        # halo = a single live consonant with no matra/virama (म, त, क, स).
        # Always retains inherent /a/. High priority in U5 (after C0 dead).
        "halo": is_halo(s),
        # conjunct = word ends in a conjunct cluster (...C virama C[final]),
        # EXCEPT when that cluster is a verb-suffix (handled separately).
        "conjunct": facts["conjunct_final"] and not is_verb_final,
        "lneg": facts["in_lneg"],
        # Postposition: detected orthographically from known postposition set.
        "post": _post,
        # Relational (नामयोगी) ownership — new gated प्रति path (2026-08-25).
        "relational": _morph_boundary == "relational",
        # Ownership classification layer (vibhakti/relational/blocked/none).
        "morph_boundary": _morph_boundary,
        # Etymology — supplied by lexicon/classifier, never guessed:
        "verb": etym.get("verb", False) or is_verb_final,
        # NEW: live-final verb ending (भन्छ/सुत्छ/भएन) -> RETAIN (R6.3b).
        "verb_final_live": is_verb_final_live,
        "verb_stem_halanta": etym.get("verb_stem_halanta", False),
        "func": etym.get("func", False),
        "foreign": etym.get("foreign", False) or is_land_loan or is_rs_loan or is_rt_loan or is_park_loan or is_eng_loan,
        "donor_schwa": etym.get("donor_schwa", False),
    }
    # If a conjunct-final word is also in L_neg, tag it; the conjunct flag
    # already set, lneg already set. U5 handles priority.
    # A dead-final (virama at very end) is reported as 'dead' not 'conjunct'.
    return tags


def auto_tag_full(word, **etym):
    """Like auto_tag but also infer conjunct even when not final-position
    (e.g. medial conjuncts). U5 only keys on FINAL schwa, but the trace
    reports all conjuncts for transparency."""
    tags = auto_tag(word, **etym)
    s = NFC(word)
    facts = analyze(s)
    tags["_medial_conjuncts"] = facts["conjunct_clusters"]
    return tags
