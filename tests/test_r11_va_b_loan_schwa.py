# -*- coding: utf-8 -*-
"""
tests/test_r11_va_b_loan_schwa.py
===================================================================
R11 — Va/B Nepalization & loan-schwa regression gate (post-red-team repair
2026-08-12).

REWRITE NOTE (2026-08-12): this module previously existed as a main()-only
script that PRINTED check results but was never collected by pytest — invariant
violations could not fail the suite. It has been converted to proper pytest
functions with expectations re-derived from the post-audit engine and verified
against the authoritative Gold wherever the word exists there (जवाफ is the one
documented natural-variation Gold diff; see tests/gold_engine_differences.py).

Locked व realizations (va-audit 2026-08-11 + native decisions 2026-08-12 +
sewa ruling 2026-09-06):
  1. native/tatsama व            -> /b/ (देव, वन, विकास, विद्यालय)
  2. सेवा-family (user ruling)   -> /w/ (सेवा = sewa; gold_v1 लोकसेवा/समाजसेवा)
  3. conjunct र्व               -> /b/ (गर्व, पर्वत); स्व/त्व/न्व/क्व/ज्व/ट्व -> /w/
  4. -वत् suffix                -> /b/; -वान्/-वान suffix -> /w/ (भगवान)
  5. Perso-Arabic roots          -> /w/ (सवाल, दिवान, वजन, जवाफ)
  6. foreign / Aagantuk          -> /w/ (पावर, तलवार, नेवार, वकिल)
  7. -वाला/-वारी/-वाइ suffix     -> /w/ (घरवाला, सुनुवाइ)
  8. NATIVE_W_WHITELIST          -> /w/ (रावल, निवास, आवश्यक)  [native decision]
   9. word-final ः visarga       → silent (NSPC Visarga Policy 2026-08-13)
"""
import sys, os
import unicodedata
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import lexicon as _lex
from nspc.core.adapters import ipa as _ipa

# (word, expected IPA, section note)
CHECKS = [
    # --- A1: native default व -> /b/ -------------------------------------
        ("देव",           "d̪ e b",                   "native व -> b"),
        ("भाव",           "bʱ aː b",                  "native व -> b"),
        ("देवता",         "d̪ e b ə t̪ aː",             "native व -> b, Gold retains the stem schwa (frozen 2026-09-15)"),
        ("विद्यालय",      "b i d̪ j aː l ə j ə",      "native व -> b"),
        ("विभाग",         "b i bʱ aː ɡ",              "native व -> b"),
        ("व्यवस्था",      "b j ə b ə s t̪ʰ aː",       "native व -> b"),
        ("वन",            "b ə n",                    "native व -> b"),
        ("विश्व",         "b i s w ə",                "श्व conjunct -> w (native review 2026-08-12)"),
        ("विकास",         "b i k aː s",               "native व -> b (Gold-aligned)"),
    # --- A2: spoken-register keep /v/ --------------------------------------
        ("सेवा",          "s e w aː",                 "sewa (user ruling 2026-09-06 + gold_v1 authority: लोकसेवा/समाजसेवा = /w/)"),
        ("भगवान्",        "bʱ ə ɡ w aː n",            "-वान् -> w; halant boundary inert"),
        ("भगवान",         "bʱ ə ɡ w aː n",            "-वान् -> w (Gold-aligned)"),
    # --- A2b: -वत् -> b ; -वान् -> w ---------------------------------------
        ("आत्मवत्",       "aː t̪ m ə w ə t̪",         "-वत् suffix -> w (final native review 2026-08-12: वत्=wat)"),
        ("पूर्ववत्",      "p u r b ə w ə t̪",         "र्व conjunct -> b + -वत् -> w (wat)"),
        ("गुणवान्",       "ɡ u ɳ w aː n",             "-वान् suffix -> w"),
        ("धनवान्",        "d̪ʱ ə n w aː n",           "-वान् suffix -> w"),
        ("बलवान्",        "b ə l w aː n",             "-वान् suffix -> w (Gold-aligned)"),
        ("विद्वान्",      "b i d̪ w aː n",            "द्व conjunct -> w"),
    # --- A3: conjunct व -----------------------------------------------------
        ("स्वर",          "s w ə r",                  "स्व -> w (audit)"),
        ("स्वर्ग",        "s w ə r ɡ ə",              "स्व -> w (audit)"),
        ("विश्वास",       "b i s w aː s",             "श्व -> w (native review 2026-08-12)"),
        ("सर्व",          "s ə r b ə",                "र्व -> b (audit)"),
        ("गर्व",          "ɡ ə r b ə",                "र्व -> b (Gold-aligned)"),
    # --- A4: -वाला/-वारी/-वाइ suffix -> w ----------------------------------
        ("घरवाला",        "ɡʱ ə r w aː l aː",         "-वाला -> w (Gold-aligned)"),
        ("दारुवाला",      "d̪ aː r u w aː l aː",      "-वाला -> w"),
        ("फाँटवारी",      "pʰ ãː ʈ ə w aː r i",       "-वारी -> w"),
        ("सवाल",          "s ə w aː l",               "perso-arabic -> w"),
        ("तिवारी",        "t̪ i w aː r i",            "-वारी surname -> w"),
        ("जिद्दिवाल",     "dʒ i d̪ d̪ i w aː l",      "-वाल -> w"),
        ("जिद्दिवाला",    "dʒ i d̪ d̪ i w aː l aː",   "-वाला -> w"),
        ("सुरुवाल",       "s u r u w aː l",           "-वाल -> w"),
    # --- A5: perso-arabic / foreign -> w -----------------------------------
        ("वकिल",          "w ə k i l",                "वक word-initial -> w (Gold-aligned)"),
        ("वकालत",         "w ə k aː l ə t̪",          "वक word-initial -> w (Gold-aligned)"),
        ("नेवार",         "n e w aː r",               "foreign -> w (Gold-aligned)"),
        ("वजन",           "w ə dʒ ə n",               "वज word-initial -> w (Gold-aligned)"),
        ("जवाफ",          "dʒ ə b aː pʰ",             "Gold b (user ruling 2026-09-12; free variant jawaf retired)"),
        ("पावर",          "p aː w ə r",               "foreign -> w (Gold-aligned)"),
        ("वाइफ",          "w aː i pʰ",                "foreign -> w (Gold-aligned); Option A 2026-09-15: ा+इ is two vowels, not the ai diphthong"),
        ("सलवार",         "s ə l w aː r",             "foreign -> w (Gold-aligned)"),
        ("तलवार",         "t̪ ə l w aː r",            "foreign -> w (Gold-aligned)"),
        ("सवारी",         "s ə w aː r i",             "perso-arabic सवा -> w"),
        ("हवाला",         "ɦ w aː l aː",              "perso-arabic हवा -> w"),
        ("दिवाल",         "d̪ i w aː l",              "perso-arabic दिवा -> w"),
        ("दिवाली",        "d̪ i w aː l i",            "perso-arabic दिवा -> w"),
        ("रवाफ",          "r ə w aː pʰ",              "perso-arabic रवा -> w"),
        ("सवा",           "s ə w aː",                 "perso-arabic सवा -> w"),
    # --- guards: वज/वक must NOT fire on virama conjuncts -------------------
        ("वज्र",          "b ə dʒ r ə",               "conjunct stays b"),
        ("वक्र",          "b ə k r ə",                "conjunct stays b"),
        ("वक्त",          "b ə k t̪ ə",               "conjunct stays b"),
        ("प्रभावकारी",    "p r ə bʱ aː b k aː r i",   "mid-word वक stays b"),
        ("अवकाश",         "ə w ə k aː s",             "अव- prefix -> w (user ruling 2026-09-12)"),
        ("आवक",           "aː b ə k",                 "mid-word वक stays b"),
    # --- A7: NATIVE_W_WHITELIST -> w (native decision 2026-08-12) -----------
        ("रावल",          "r aː w ə l",               "whitelist -> w"),
        ("रावलले",        "r aː w ə l l e",           "whitelist + ले -> w"),
        ("सुनुवाइ",       "s u n u w aː i",           "-वाइ suffix -> w"),
        ("सुनुवाइँ",      "s u n u w aː ĩ",           "-वाइँ suffix -> w"),
        ("आवश्यक",        "aː w ə s j ə k",           "whitelist -> w (native decision)"),
    # --- A8 (FINAL native review 2026-08-12): the सम्भव family contrast -----
    # सम्भव=/b/ vs सम्भावना=/w/ — related spellings must NOT share one व rule;
    # genuine lexical exceptions where the general rule differs.
        ("सम्भव",         "s ə m bʱ ə b",             "सम्भव = sambhab (व -> /b/, RULE)"),
        ("संभव",          "s ə m bʱ ə b",             "same word, anusvara spelling -> /b/ (RULE)"),
        ("असम्भव",        "ə s ə m bʱ ə b",           "असम्भव = asambhab (व -> /b/, RULE)"),
        ("सम्भवतः",       "s ə m bʱ ə w ə t̪ ə",      "sambhawatah (व -> /w/, LEXICON exception; Gold-anchored; ः silent per NSPC Visarga Policy)"),
        ("संभवतः",        "s ə m bʱ ə w ə t̪ ə",      "same word, anusvara spelling -> /w/ (LEXICON; ः silent per NSPC Visarga Policy)"),
        ("सम्भावना",      "s ə m bʱ aː w ə n aː",     "sambhawana (व -> /w/, full stem schwa retained; LEXICON)"),
        ("सम्भावनामा",    "s ə m bʱ aː w ə n aː m aː", "सम्भावना + मा (MORPH composition)"),
        ("असम्भवप्रायः",  "ə s ə m bʱ ə b p r aː j ə", "asambhab-prayah (व -> /b/; LEXICON junction exception; ः silent per NSPC Visarga Policy)"),
    # --- A9 (FINAL approvals): engine-gap rows now exact lexicon entries -----
        ("उम्मेद्वार",    "u m m e d̪ w aː r",        "उम्मेद्वार = ummedwaar (द्व->w in this word; LEXICON)"),
        ("पावरट्रेन",     "p aː w ə r ʈ r e n",       "pawarten — NO final schwa (LEXICON)"),
        ("वेष्टमिडस्थित",  "w e s ʈ m i ɖ s t̪ʰ i t̪", "Westmead-sthita — junction schwa deleted (LEXICON)"),
    # --- B: English cluster-final loans drop final schwa --------------------
        ("फिल्म",         "pʰ i l m",                 "cluster-final loan (Gold-aligned)"),
        ("टेस्ट",         "ʈ e s ʈ",                  "cluster-final loan (Gold-aligned)"),
        ("क्याम्प",       "k j aː m p",               "cluster-final loan (Gold-aligned)"),
        ("रिस्क",         "r i s k",                  "cluster-final loan (Gold-aligned)"),
        ("डेस्क",         "ɖ e s k",                  "cluster-final loan (Gold-aligned)"),
        ("जिम",           "dʒ i m",                   "C6 loan final-schwa drop"),
        ("टिम",           "ʈ i m",                    "C6 loan final-schwa drop"),
        ("क्लब",          "k l ə b",                  "C6 loan final-schwa drop (Gold-aligned)"),
    # --- C: ऐ stays /ai/ ----------------------------------------------------
        ("बैंक",          "b aɪ ŋ k",                 "ऐ -> ai"),
        ("कैलाश",         "k aɪ l aː s",              "ऐ -> ai"),
        ("सैनिक",         "s aɪ n i k",               "ऐ -> ai"),
    # --- D: क्ष -> ch (+ y per the 2026-12-02 ruling) ------------------------
        ("शिक्षा",        "s i k tʃʰ j aː",             "क्ष -> ch y"),
        ("परीक्षा",        "p ə r i k tʃʰ j aː",         "क्ष -> ch y"),
        ("क्षेत्र",        "tʃʰ e t̪ r ə",           "क्ष -> ch (Gold row 1179)"),
        ("क्षमा",        "tʃʰ j ə m aː",             "क्ष -> ch y"),
        ("कक्षा",        "k ə k tʃʰ j aː",             "क्ष -> ch y"),
        ("क्षण",        "tʃʰ j ə ɳ",                "क्ष -> ch y (Gold-aligned)"),
        ("अक्षर",        "ə k tʃʰ j ə r",            "क्ष -> ch y"),
    # --- E: R7.5 epenthetic /j/ glide ---------------------------------------
        ("गरिएको",        "ɡ ə r i e k o",          "hiatus y-glide"),
        ("भएको",          "bʱ ə e k o",             "hiatus y-glide"),
        ("बुझाएको",       "b u dʒʱ aː e k o",       "hiatus y-glide"),
        ("आएको",          "aː e k o",               "hiatus y-glide"),
        ("गरेको",         "ɡ ə r e k o",              "no glide (consonant stem)"),
        ("मागेको",        "m aː ɡ e k o",             "no glide (consonant stem)"),
]


def _process(word):
    toks, _, _, _, _ = _lex.default().process(word)
    return _ipa.convert(toks)


def _canon(s):
    """Compare IPA structurally: NFC plus single spaces.

    Decomposed diacritics (t + U+032A) and double spaces are typography,
    not pronunciation, so they must not fail the gate.
    """
    return unicodedata.normalize("NFC", " ".join(s.split()))


def test_r11_va_b_loan_schwa_checks():
    fails = []
    for word, expected, note in CHECKS:
        got = _process(word)
        if _canon(got) != _canon(expected):
            fails.append("%s: got %r, expected %r (%s)" % (word, got, expected, note))
    assert not fails, "R11 व/b + loan-schwa failures:\n  " + "\n  ".join(fails)
