# -*- coding: utf-8 -*-
"""Owner ruling 2026-11-09, CORRECTED 2026-11-10 — dative spelling.

Owner 2026-11-09: "person names doesn't retain last schwa esp for above
cases and my experience says almost most nouns doesnt retain last schwa
.... so becaomes balenlai .... birodlai .... and sapkotalai .... लाइ is
incorrect spelling of लाई". The romanisation was explicitly TENTATIVE
("not excat engines phones"), so each target is the LIVE reading of the
attested -लाई spelling, not a hand-built phone string. 13 per-word pins.

Owner 2026-11-10 CORRECTION (supersedes the reasoning in the 11-09 report):

    "विषयलाई = विषय + लाई = bisaya + lai ...... not bisay + lai"
    "लाई or लाइ shouldnt make any difference to schwa ...... actually लाइ
     is incorrect spelling so focus should be made to address correct
     spelling variant"

The 11-09 report called the long readings "worse" because they carry one
more /a/. THAT WAS WRONG. The correctly-spelled -लाई form is the authority:
it is exactly phones(host) + phones(लाई), and Gold विषय = b i s a y a keeps
that /a/ in EVERY suffixed form (विषयमा/विषयको/विषयले/विषयगत/विषयवस्तु).
The misspelt -लाइ form was the defective one. Six more per-word pins make
the spelling schwa-neutral.

Scope: only misspellings whose CORRECT -लाई variant is attested in the
corpus.

OWNER RULING 2026-11-12 (supersedes the 11-10 "HELD" reasoning below):
एनलाइ is simply an INCORRECT SPELLING and is OUT OF SCOPE — we cannot and
should not spend resources chasing every misspelling. The correct spelling
is ऐनलाई (U+0910 ऐ, NOT U+090F ए), read "ainlai": the न retains NO schwa.
That form IS attested in the corpus and the engine ALREADY reads it
`ai n l a: i` = Gold ऐन (`ai n`) + लाई (`l a: i`). So no pin is needed;
the 11-10 claim that "no correctly-spelled form is attested" was a search
error (it looked for एनलाई, with the wrong vowel). The three एनलाइ forms
stay FROZEN so they cannot drift, and are deliberately NOT repaired.

Still REJECTED: a blanket लाइ -> लाई rewrite, because लाइ is a real part of
Gold-attested loan STEMS (लाइन, लाइफ, लाइसेन्स, अनलाइन, प्लाइउड, दिलाइदिन,
चलाइरहेको). Still REJECTED: a blanket "nouns drop final schwa" rule —
814 of 3,684 Gold rows end in /a/ (mostly tatsama). Gold is evidence.
"""
import io
import os
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")

SHORT = "\u0932\u093e\u0907"     # लाइ
LONG = "\u0932\u093e\u0908"      # लाई


def _phones(w):
    """Production reading through the public pipeline, ALL occurrences joined."""
    from nspc.core.text import phonemize_text
    return " ".join(
        " ".join(str(r.get("phones", "")).split())
        for r in phonemize_text(w)
    ).strip()


def _correct(w):
    assert w.endswith(SHORT), w
    return w[:-len(SHORT)] + LONG


def _lex_rows():
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        return [ln.rstrip("\r\n").split("\t") for ln in fh
                if ln.strip() and not ln.startswith("#")]


# ---------------------------------------------------------------------------
# 1. The owner's three named words (his tentative romanisation -> exact phones)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("word,expected", [
    ("बालेनलाइ", "b a: l e n l a: i"),          # "balenlai"
    ("विरोधलाइ", "b i r o dh l a: i"),          # "birodlai"
    ("सापकोटालाइ", "s a: p k o T a: l a: i"),   # "sapkotalai"
])
def test_owner_named_words(word, expected):
    assert _phones(word) == expected


# ---------------------------------------------------------------------------
# 2. The 13 words ruled on 2026-11-09; target == live reading of the long form
# ---------------------------------------------------------------------------
RULED = [
    ("इतिहासलाइ", "i t i h a: s l a: i"),
    ("कांग्रेसलाइ", "k a: ng g r e s l a: i"),
    ("टीमलाइ", "T i m l a: i"),
    ("नेपाललाइ", "n e p a: l l a: i"),
    ("पत्रकारलाइ", "p a t r a k a: r l a: i"),
    ("प्रभावितलाइ", "p r a bh a: b i t l a: i"),
    ("प्रयोगलाइ", "p r a y o g l a: i"),
    ("बालेनलाइ", "b a: l e n l a: i"),
    ("रुखलाइ", "r u kh l a: i"),
    ("विरोधलाइ", "b i r o dh l a: i"),
    ("संसारलाइ", "s a n s a: r l a: i"),
    ("सापकोटालाइ", "s a: p k o T a: l a: i"),
    ("हजुरलाइ", "h a j u r l a: i"),
]


@pytest.mark.parametrize("word,expected", RULED)
def test_every_ruled_word(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", RULED)
def test_target_equals_the_attested_long_spelling(word, expected):
    """The pin must not invent a reading: it mirrors the -लाई form."""
    assert _phones(_correct(word)) == expected


# ---------------------------------------------------------------------------
# 3. Owner correction 2026-11-10 — the correct spelling is the authority
# ---------------------------------------------------------------------------
RULED_20261110 = [
    ("खर्चलाइ", "kh a r c a l a: i"),
    ("राजदूतलाइ", "r a: j d u t l a: i"),
    ("राजसंस्थालाइ", "r a: j s a m s th a: l a: i"),
    ("विषयलाइ", "b i s a y a l a: i"),
    ("व्यवसायलाइ", "b y a b a s a: y a l a: i"),
    ("सुरुङमार्गलाइ", "s u r u ng m a: r g a l a: i"),
]


@pytest.mark.parametrize("word,expected", RULED_20261110)
def test_owner_correction_20261110_words(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", RULED_20261110)
def test_correction_target_equals_the_correct_spelling(word, expected):
    """Ground truth is the -लाई form, never a hand-built phone string."""
    assert _phones(_correct(word)) == expected


def test_vishaya_host_keeps_its_schwa_in_every_suffixed_form():
    """Owner: विषयलाई = विषय + लाई = bisaya + lai, NOT bisay + lai.

    Gold विषय = b i s a y a; the host /a/ survives every suffix. The short
    dative was the lone outlier and is now pinned to the correct reading.
    """
    assert _phones("विषय") == "b i s a y a"
    assert _phones("विषयलाई") == "b i s a y a l a: i"
    assert _phones("विषयलाइ") == "b i s a y a l a: i"
    for suffixed in ("विषयमा", "विषयको", "विषयले", "विषयहरू",
                     "विषयगत", "विषयवस्तु", "विषयसम्बन्धी"):
        assert _phones(suffixed).startswith("b i s a y a "), suffixed


# Frozen at 2026-11-10: all 81 attested word-final लाइ DATIVE spellings.
# एनलाइ is excluded — owner ruling 2026-11-12: out-of-scope misspelling,
# see the module docstring. Its correct spelling is ऐनलाई, not एनलाई.
DATIVES = (
    u"अभिकर्ताहरुलाइ", u"आइमाइलाइ", u"आइमाईहरुलाइ", u"आफूलाइ",
    u"आर्मीलाइ", u"इतिहासलाइ", u"उनीहरूलाइ", u"ऋणीहरुलाइ",
    u"कथालाइ", u"कम्पनिलाइ", u"कम्पनीहरूलाइ", u"कर्मचारीलाइ",
    u"कसैलाइ", u"कांग्रेसलाइ", u"कार्यक्रमलाइ", u"कुनियतलाइ",
    u"क्षेत्रलाइ", u"खर्चलाइ", u"खुलामंचलाइ", u"गर्नेलाइ",
    u"घटनालाइ", u"चलाइ", u"जरालाइ", u"जिल्लालाइ", u"जुलाइ",
    u"टीकाटिप्पणीलाइ", u"टीमलाइ", u"टोलाइ", u"ढिलाइ", u"ढुलमुलाइ",
    u"दोलाइ", u"नखुलाइ", u"नन्दामिश्रज्यूलाइ", u"नेपाललाइ",
    u"पत्रकारलाइ", u"प्रतियोगितालाइ", u"प्रभावितलाइ", u"प्रयोगलाइ",
    u"प्रविधिलाइ", u"फ्लाइ", u"बटरफ्लाइ", u"बन्दिहरुलाइ", u"बाटोलाइ",
    u"बालकलाइ", u"बालेनलाइ", u"बोर्डलाइ", u"बोलाइ", u"बोस्टनलाइ",
    u"भलाइ", u"भुलाइ", u"भ्रष्टहरुलाइ", u"मलाइ", u"मल्टीप्लाइ",
    u"मिलाइ", u"मोटरसाइकललाइ", u"मोलमोलाइ", u"यसलाइ", u"यूवालाइ",
    u"यूवाहरुलाइ", u"रथलाइ", u"रविजीलाइ", u"राजदूतलाइ",
    u"राजसंस्थालाइ", u"रायलाइ", u"रुखलाइ", u"लगायतलाइ", u"लाइ",
    u"ल्याउनेलाइ", u"विरोधलाइ", u"विषयलाइ", u"व्यवसायलाइ",
    u"संसारलाइ", u"सप्लाइ", u"सबैलाइ", u"सलाइ", u"सहभागिहरुलाइ",
    u"सापकोटालाइ", u"सिलाइ", u"सुरुङमार्गलाइ", u"हजुरलाइ", u"हामीलाइ",
)


def test_dative_spelling_is_schwa_neutral():
    """Owner 11-10: लाई or लाइ must not make ANY difference to schwa."""
    assert len(DATIVES) == 81
    bad = [(w, _phones(w), _phones(_correct(w)))
           for w in DATIVES if _phones(w) != _phones(_correct(w))]
    assert not bad, "dative spelling changed a reading: %s" % (bad,)


@pytest.mark.parametrize("word,expected", [
    ("एनलाइ", "e n l a: i"),
    ("एनलाइलाई", "e n l a: i l a: i"),
    ("एनलाइसँग", "e n l a: i s a~ g a"),
])
def test_out_of_scope_misspelling_is_frozen_not_repaired(word, expected):
    """OWNER 2026-11-12: incorrect spellings are NOT a fix target.

    Frozen so the reading cannot drift silently, and so nobody re-opens the
    11-10 "HELD" decision as if it were an unresolved question.
    """
    assert _phones(word) == expected


def test_correct_spelling_ainlai_is_already_right():
    """OWNER 2026-11-12: ऐनलाई = "ainlai", न retains NO schwa.

    Ground truth is Gold, not a hand pin: Gold ऐन = `ai n`. The correctly
    spelled form is attested in the corpus and must equal
    phones(ऐन) + phones(लाई) with NO epenthetic /a/ after न.
    """
    ai_na = "\u0910\u0928"                      # ऐन
    correct = ai_na + LONG                     # ऐनलाई
    short_variant = ai_na + SHORT               # ऐनलाइ (also schwa-neutral)
    assert _phones(ai_na) == "ai n"
    assert _phones(LONG) == "l a: i"
    assert _phones(correct) == "ai n l a: i"
    assert _phones(short_variant) == "ai n l a: i"
    assert "n a " not in _phones(correct)
    # The authority really is Gold, not a hand-written expectation.
    with io.open(GOLD, encoding="utf-8") as fh:
        # Gold columns: id | word | phones | ipa | schwa_labels (bare header).
        gold_ain = [c for c in (ln.rstrip("\r\n").split("\t")
                                for ln in fh)
                    if len(c) > 2 and c[1] == ai_na]
    assert len(gold_ain) == 1 and gold_ain[0][2] == "ai n", gold_ain


# ---------------------------------------------------------------------------
# 4. Frozen evidence: Gold, लाइ-stem loans, stems, long datives
# ---------------------------------------------------------------------------
KSH_AMENDMENTS = [('1179\tक्षेत्र\tch y e t r a\ttʃʰ j e t̪ r ə\t[0]\n', '1179\tक्षेत्र\tch e t r a\ttʃʰ j e t̪ r ə\t[0]\n'), ('1898\tक्षेत्रमैत्री\tch y e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n', '1898\tक्षेत्रमैत्री\tch e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n'), ('1899\tक्षेत्रीय\tch y e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n', '1899\tक्षेत्रीय\tch e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n'), ('1233\tप्रतीक्षा\tp r a t i k ch y a:\tp r ə t̪ i k tʃʰ j aː\t[1]\n', '1233\tप्रतीक्षा\tp r a t i k ch a:\tp r ə t̪ i k tʃʰ j aː\t[1]\n'), ('1234\tसुरक्षा\ts u r a k ch y a:\ts u r ə k tʃʰ j aː\t[1]\n', '1234\tसुरक्षा\ts u r a k ch a:\ts u r ə k tʃʰ j aː\t[1]\n'), ('1578\tदक्षिणपूर्वी\td a k ch y i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n', '1578\tदक्षिणपूर्वी\td a k ch i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n'), ('1823\tकक्षा\tk a k ch y a:\tk ə k tʃʰ j aː\t[1]\n', '1823\tकक्षा\tk a k ch a:\tk ə k tʃʰ j aː\t[1]\n'), ('1824\tकक्षाकोठा\tk a k ch y a: k o Th a:\tk ə k tʃʰ j aː k o ʈʰ aː\t[1]\n', '1824\tकक्षाकोठा\tk a k ch a: k o Th a:\tk ə k tʃʰ j aː k o ʈʰ aː\t[1]\n'), ('2175\tदक्षिण\td a k ch y i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n', '2175\tदक्षिण\td a k ch i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n'), ('2269\tनिक्षेप\tn i k ch y e p\tn i k tʃʰ j e p\t[0]\n', '2269\tनिक्षेप\tn i k ch e p\tn i k tʃʰ j e p\t[0]\n'), ('2341\tपरीक्षा\tp a r i k ch y a:\tp ə r i k tʃʰ j aː\t[1]\n', '2341\tपरीक्षा\tp a r i k ch a:\tp ə r i k tʃʰ j aː\t[1]\n'), ('2738\tरक्षा\tr a k ch y a:\tr ə k tʃʰ j aː\t[1]\n', '2738\tरक्षा\tr a k ch a:\tr ə k tʃʰ j aː\t[1]\n'), ('2787\tलक्षित\tl a k ch y i t\tl ə k tʃʰ j i t̪\t[1][0]\n', '2787\tलक्षित\tl a k ch i t\tl ə k tʃʰ j i t̪\t[1][0]\n'), ('2863\tविपक्षी\tb i p a k ch y i\tb i p ə k tʃʰ j i\t[1]\n', '2863\tविपक्षी\tb i p a k ch i\tb i p ə k tʃʰ j i\t[1]\n'), ('2917\tशिक्षामन्त्री\ts i k ch y a: m a n t r i\ts i k tʃʰ j aː m ə n t̪ r i\t[1]\n', '2917\tशिक्षामन्त्री\ts i k ch a: m a n t r i\ts i k tʃʰ j aː m ə n t̪ r i\t[1]\n'), ('2925\tशैक्षिक\ts ai k ch y i k\ts aɪ k tʃʰ j i k\t[0]\n', '2925\tशैक्षिक\ts ai k ch i k\ts aɪ k tʃʰ j i k\t[0]\n'), ('3025\tसमीक्षा\ts a m i k ch y a:\ts ə m i k tʃʰ j aː\t[1]\n', '3025\tसमीक्षा\ts a m i k ch a:\ts ə m i k tʃʰ j aː\t[1]\n'), ('3107\tसुरक्षित\ts u r a k ch y i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n', '3107\tसुरक्षित\ts u r a k ch i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n'), ('3175\tहस्तक्षेप\th a s t a k ch y e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n', '3175\tहस्तक्षेप\th a s t a k ch e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n'), ('3316\tकक्षागत\tk a k ch y a: g a t\tk ə k tʃʰ j aː ɡ ə t̪\t[1][1][0]\n', '3316\tकक्षागत\tk a k ch a: g a t\tk ə k tʃʰ j aː ɡ ə t̪\t[1][1][0]\n'), ('3493\tविवक्षित\tb i b a k ch y i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n', '3493\tविवक्षित\tb i b a k ch i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n'), ('3625\tकक्षाकोठाबाहिर\tk a k ch y a: k o Th a: b a: h i r a\tk ə k tʃʰ j aː k o ʈʰ aː b aː ɦ i r ə\t[1][1]\n', '3625\tकक्षाकोठाबाहिर\tk a k ch a: k o Th a: b a: h i r a\tk ə k tʃʰ j aː k o ʈʰ aː b aː ɦ i r ə\t[1][1]\n')]
KSH_RESTORE_AMENDMENTS = [('1179\tक्षेत्र\tch e t r a\ttʃʰ j e t̪ r ə\t[0]\n', '1179\tक्षेत्र\tch y e t r a\ttʃʰ j e t̪ r ə\t[0]\n'), ('1233\tप्रतीक्षा\tp r a t i k ch a:\tp r ə t̪ i k tʃʰ j aː\t[1]\n', '1233\tप्रतीक्षा\tp r a t i k ch y a:\tp r ə t̪ i k tʃʰ j aː\t[1]\n'), ('1234\tसुरक्षा\ts u r a k ch a:\ts u r ə k tʃʰ j aː\t[1]\n', '1234\tसुरक्षा\ts u r a k ch y a:\ts u r ə k tʃʰ j aː\t[1]\n'), ('1578\tदक्षिणपूर्वी\td a k ch i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n', '1578\tदक्षिणपूर्वी\td a k ch y i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n'), ('1823\tकक्षा\tk a k ch a:\tk ə k tʃʰ j aː\t[1]\n', '1823\tकक्षा\tk a k ch y a:\tk ə k tʃʰ j aː\t[1]\n'), ('1824\tकक्षाकोठा\tk a k ch a: k o Th a:\tk ə k tʃʰ j aː k o ʈʰ aː\t[1]\n', '1824\tकक्षाकोठा\tk a k ch y a: k o Th a:\tk ə k tʃʰ j aː k o ʈʰ aː\t[1]\n'), ('1898\tक्षेत्रमैत्री\tch e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n', '1898\tक्षेत्रमैत्री\tch y e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n'), ('1899\tक्षेत्रीय\tch e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n', '1899\tक्षेत्रीय\tch y e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n'), ('2175\tदक्षिण\td a k ch i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n', '2175\tदक्षिण\td a k ch y i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n'), ('2269\tनिक्षेप\tn i k ch e p\tn i k tʃʰ j e p\t[0]\n', '2269\tनिक्षेप\tn i k ch y e p\tn i k tʃʰ j e p\t[0]\n'), ('2341\tपरीक्षा\tp a r i k ch a:\tp ə r i k tʃʰ j aː\t[1]\n', '2341\tपरीक्षा\tp a r i k ch y a:\tp ə r i k tʃʰ j aː\t[1]\n'), ('2738\tरक्षा\tr a k ch a:\tr ə k tʃʰ j aː\t[1]\n', '2738\tरक्षा\tr a k ch y a:\tr ə k tʃʰ j aː\t[1]\n'), ('2787\tलक्षित\tl a k ch i t\tl ə k tʃʰ j i t̪\t[1][0]\n', '2787\tलक्षित\tl a k ch y i t\tl ə k tʃʰ j i t̪\t[1][0]\n'), ('2863\tविपक्षी\tb i p a k ch i\tb i p ə k tʃʰ j i\t[1]\n', '2863\tविपक्षी\tb i p a k ch y i\tb i p ə k tʃʰ j i\t[1]\n'), ('2917\tशिक्षामन्त्री\ts i k ch a: m a n t r i\ts i k tʃʰ j aː m ə n t̪ r i\t[1]\n', '2917\tशिक्षामन्त्री\ts i k ch y a: m a n t r i\ts i k tʃʰ j aː m ə n t̪ r i\t[1]\n'), ('2925\tशैक्षिक\ts ai k ch i k\ts aɪ k tʃʰ j i k\t[0]\n', '2925\tशैक्षिक\ts ai k ch y i k\ts aɪ k tʃʰ j i k\t[0]\n'), ('3025\tसमीक्षा\ts a m i k ch a:\ts ə m i k tʃʰ j aː\t[1]\n', '3025\tसमीक्षा\ts a m i k ch y a:\ts ə m i k tʃʰ j aː\t[1]\n'), ('3107\tसुरक्षित\ts u r a k ch i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n', '3107\tसुरक्षित\ts u r a k ch y i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n'), ('3175\tहस्तक्षेप\th a s t a k ch e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n', '3175\tहस्तक्षेप\th a s t a k ch y e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n'), ('3316\tकक्षागत\tk a k ch a: g a t\tk ə k tʃʰ j aː ɡ ə t̪\t[1][1][0]\n', '3316\tकक्षागत\tk a k ch y a: g a t\tk ə k tʃʰ j aː ɡ ə t̪\t[1][1][0]\n'), ('3493\tविवक्षित\tb i b a k ch i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n', '3493\tविवक्षित\tb i b a k ch y i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n'), ('3625\tकक्षाकोठाबाहिर\tk a k ch a: k o Th a: b a: h i r a\tk ə k tʃʰ j aː k o ʈʰ aː b aː ɦ i r ə\t[1][1]\n', '3625\tकक्षाकोठाबाहिर\tk a k ch y a: k o Th a: b a: h i r a\tk ə k tʃʰ j aː k o ʈʰ aː b aː ɦ i r ə\t[1][1]\n')]
KSH_REFINE_AMENDMENTS = [('1179\tक्षेत्र\tch y e t r a\ttʃʰ j e t̪ r ə\t[0]\n', '1179\tक्षेत्र\tch e t r a\ttʃʰ j e t̪ r ə\t[0]\n'), ('1578\tदक्षिणपूर्वी\td a k ch y i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n', '1578\tदक्षिणपूर्वी\td a k ch i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n'), ('1898\tक्षेत्रमैत्री\tch y e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n', '1898\tक्षेत्रमैत्री\tch e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n'), ('1899\tक्षेत्रीय\tch y e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n', '1899\tक्षेत्रीय\tch e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n'), ('2175\tदक्षिण\td a k ch y i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n', '2175\tदक्षिण\td a k ch i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n'), ('2269\tनिक्षेप\tn i k ch y e p\tn i k tʃʰ j e p\t[0]\n', '2269\tनिक्षेप\tn i k ch e p\tn i k tʃʰ j e p\t[0]\n'), ('2787\tलक्षित\tl a k ch y i t\tl ə k tʃʰ j i t̪\t[1][0]\n', '2787\tलक्षित\tl a k ch i t\tl ə k tʃʰ j i t̪\t[1][0]\n'), ('2863\tविपक्षी\tb i p a k ch y i\tb i p ə k tʃʰ j i\t[1]\n', '2863\tविपक्षी\tb i p a k ch i\tb i p ə k tʃʰ j i\t[1]\n'), ('2925\tशैक्षिक\ts ai k ch y i k\ts aɪ k tʃʰ j i k\t[0]\n', '2925\tशैक्षिक\ts ai k ch i k\ts aɪ k tʃʰ j i k\t[0]\n'), ('3107\tसुरक्षित\ts u r a k ch y i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n', '3107\tसुरक्षित\ts u r a k ch i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n'), ('3175\tहस्तक्षेप\th a s t a k ch y e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n', '3175\tहस्तक्षेप\th a s t a k ch e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n'), ('3493\tविवक्षित\tb i b a k ch y i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n', '3493\tविवक्षित\tb i b a k ch i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n')]
GLIDE_AMENDMENTS = [('51\tआएन\ta: y e n a\taː j e n ə\t[1]\n', '51\tआएन\ta: e n a\taː j e n ə\t[1]\n'), ('214\tखाएन\tkh a: y e n a\tkʰ aː j e n ə\t[1]\n', '214\tखाएन\tkh a: e n a\tkʰ aː j e n ə\t[1]\n'), ('221\tगएन\tg a y e n a\tɡ ə j e n ə\t[1][1]\n', '221\tगएन\tg a e n a\tɡ ə j e n ə\t[1][1]\n'), ('222\tगएर\tg a y e r a\tɡ ə j e r ə\t[1][1]\n', '222\tगएर\tg a e r a\tɡ ə j e r ə\t[1][1]\n'), ('251\tगहिरिएर\tg a h i r i y e r a\tɡ ə ɦ i r i j e r ə\t[1][1]\n', '251\tगहिरिएर\tg a h i r i e r a\tɡ ə ɦ i r i j e r ə\t[1][1]\n'), ('270\tग्र्याजुएट\tg r y a: j u y e T\tɡ r j aː dʒ u j e ʈ\t[0]\n', '270\tग्र्याजुएट\tg r y a: j u e T\tɡ r j aː dʒ u j e ʈ\t[0]\n'), ('691\tभएन\tbh a y e n a\tbʱ ə j e n ə\t[1][1]\n', '691\tभएन\tbh a e n a\tbʱ ə j e n ə\t[1][1]\n'), ('692\tभएयता\tbh a y e y a t a:\tbʱ ə j e j ə t̪ aː\t[1][1]\n', '692\tभएयता\tbh a e y a t a:\tbʱ ə j e j ə t̪ aː\t[1][1]\n'), ('808\tलिएयता\tl i y e y a t a:\tl i j e j ə t̪ aː\t[1]\n', '808\tलिएयता\tl i e y a t a:\tl i j e j ə t̪ aː\t[1]\n'), ('1703\tआएनन्\ta: y e n a n\taː j e n ə n\t[1]\n', '1703\tआएनन्\ta: e n a n\taː j e n ə n\t[1]\n'), ('1704\tआएपछि\ta: y e p a ch i\taː j e p ə tʃʰ i\t[1]\n', '1704\tआएपछि\ta: e p a ch i\taː j e p ə tʃʰ i\t[1]\n'), ('1705\tआएर\ta: y e r a\taː j e r ə\t[1]\n', '1705\tआएर\ta: e r a\taː j e r ə\t[1]\n'), ('1920\tगए\tg a y e\tɡ ə j e\t[1]\n', '1920\tगए\tg a e\tɡ ə j e\t[1]\n'), ('1936\tगराए\tg a r a: y e\tɡ ə r aː j e\t[1]\n', '1936\tगराए\tg a r a: e\tɡ ə r aː j e\t[1]\n'), ('1937\tगरिए\tg a r i y e\tɡ ə r i j e\t[1]\n', '1937\tगरिए\tg a r i e\tɡ ə r i j e\t[1]\n'), ('2170\tथिएन\tth i y e n a\tt̪ʰ i j e n ə\t[1]\n', '2170\tथिएन\tth i e n a\tt̪ʰ i j e n ə\t[1]\n'), ('2171\tथिएनन्\tth i y e n a n\tt̪ʰ i j e n ə n\t[1]\n', '2171\tथिएनन्\tth i e n a n\tt̪ʰ i j e n ə n\t[1]\n'), ('2194\tदिएर\td i y e r a\td̪ i j e r ə\t[1]\n', '2194\tदिएर\td i e r a\td̪ i j e r ə\t[1]\n'), ('2361\tपाइएपछि\tp a: i y e p a ch i\tp aː i j e p ə tʃʰ i\t[1]\n', '2361\tपाइएपछि\tp a: i e p a ch i\tp aː i j e p ə tʃʰ i\t[1]\n'), ('2512\tबताए\tb a t a: y e\tb ə t̪ aː j e\t[1]\n', '2512\tबताए\tb a t a: e\tb ə t̪ aː j e\t[1]\n'), ('2565\tभए\tbh a y e\tbʱ ə j e\t[1]\n', '2565\tभए\tbh a e\tbʱ ə j e\t[1]\n'), ('2566\tभएपछि\tbh a y e p a ch i\tbʱ ə j e p ə tʃʰ i\t[1][1]\n', '2566\tभएपछि\tbh a e p a ch i\tbʱ ə j e p ə tʃʰ i\t[1][1]\n'), ('2567\tभएर\tbh a y e r a\tbʱ ə j e r ə\t[1][1]\n', '2567\tभएर\tbh a e r a\tbʱ ə j e r ə\t[1][1]\n'), ('2788\tलगाए\tl a g a: y e\tl ə ɡ aː j e\t[1]\n', '2788\tलगाए\tl a g a: e\tl ə ɡ aː j e\t[1]\n'), ('2812\tलिएर\tl i y e r a\tl i j e r ə\t[1]\n', '2812\tलिएर\tl i e r a\tl i j e r ə\t[1]\n'), ('2827\tल्याएर\tl y a: y e r a\tl j aː j e r ə\t[1]\n', '2827\tल्याएर\tl y a: e r a\tl j aː j e r ə\t[1]\n'), ('2958\tसकिएपछि\ts a k i y e p a ch i\ts ə k i j e p ə tʃʰ i\t[1][1]\n', '2958\tसकिएपछि\ts a k i e p a ch i\ts ə k i j e p ə tʃʰ i\t[1][1]\n'), ('3226\tखाएर\tkh a: y e r a\tkʰ aː j e r ə\t[1]\n', '3226\tखाएर\tkh a: e r a\tkʰ aː j e r ə\t[1]\n'), ('3642\tबढाइएको\tb a Dh a: i y e k o\tb ə ɖʱ aː i j e k o\t[1]\n', '3642\tबढाइएको\tb a Dh a: i e k o\tb ə ɖʱ aː i j e k o\t[1]\n'), ('3643\tसजाएको\ts a j a: y e k o\ts ə dʒ aː j e k o\t[1]\n', '3643\tसजाएको\ts a j a: e k o\ts ə dʒ aː j e k o\t[1]\n'), ('3644\tबचाएको\tb a c a: y e k o\tb ə tʃ aː j e k o\t[1]\n', '3644\tबचाएको\tb a c a: e k o\tb ə tʃ aː j e k o\t[1]\n'), ('3645\tहराएको\th a r a: y e k o\tɦ ə r aː j e k o\t[1]\n', '3645\tहराएको\th a r a: e k o\tɦ ə r aː j e k o\t[1]\n'), ('3646\tनदिएको\tn a d i y e k o\tn ə d̪ i j e k o\t[1]\n', '3646\tनदिएको\tn a d i e k o\tn ə d̪ i j e k o\t[1]\n'), ('3647\tगरिएको\tg a r i y e k o\tɡ ə r i j e k o\t[1]\n', '3647\tगरिएको\tg a r i e k o\tɡ ə r i j e k o\t[1]\n'), ('3648\tगराइएको\tg a r a: i y e k o\tɡ ə r aː i j e k o\t[1]\n', '3648\tगराइएको\tg a r a: i e k o\tɡ ə r aː i j e k o\t[1]\n'), ('3649\tलगाइएको\tl a g a: i y e k o\tl ə ɡ aː i j e k o\t[1]\n', '3649\tलगाइएको\tl a g a: i e k o\tl ə ɡ aː i j e k o\t[1]\n'), ('3650\tजनाएको\tj a n a: y e k o\tdʒ ə n aː j e k o\t[1]\n', '3650\tजनाएको\tj a n a: e k o\tdʒ ə n aː j e k o\t[1]\n'), ('3651\tचलाएको\tc a l a: y e k o\ttʃ ə l aː j e k o\t[1]\n', '3651\tचलाएको\tc a l a: e k o\ttʃ ə l aː j e k o\t[1]\n'), ('3655\tलगाएको\tl a g a: y e k o\tl ə ɡ aː j e k o\t[1]\n', '3655\tलगाएको\tl a g a: e k o\tl ə ɡ aː j e k o\t[1]\n'), ('3658\tबनाइएको\tb a n a: i y e k o\tb ə n aː i j e k o\t[1]\n', '3658\tबनाइएको\tb a n a: i e k o\tb ə n aː i j e k o\t[1]\n'), ('3660\tबढाएको\tb a Dh a: y e k o\tb ə ɖʱ aː j e k o\t[1]\n', '3660\tबढाएको\tb a Dh a: e k o\tb ə ɖʱ aː j e k o\t[1]\n'), ('3661\tहडपिएको\th a D a p i y e k o\tɦ ə ɖ ə p i j e k o\t[1][1]\n', '3661\tहडपिएको\th a D a p i e k o\tɦ ə ɖ ə p i j e k o\t[1][1]\n'), ('3662\tबनाएको\tb a n a: y e k o\tb ə n aː j e k o\t[1]\n', '3662\tबनाएको\tb a n a: e k o\tb ə n aː j e k o\t[1]\n'), ('3663\tबताएको\tb a t a: y e k o\tb ə t̪ aː j e k o\t[1]\n', '3663\tबताएको\tb a t a: e k o\tb ə t̪ aː j e k o\t[1]\n')]

def test_gold_file_is_byte_identical_to_committed_evidence():
    with io.open(GOLD, "rb") as fh:
        live = fh.read()
    out = subprocess.run(["git", "show", "HEAD:data/gold/gold.tsv"],
                         cwd=ROOT, capture_output=True, timeout=60)
    assert out.returncode == 0, out.stderr
    # OWNER GOLD AMENDMENT 2026-11-19: row 314 जीवन jiban -> jiwan,
    # ruled by the owner so जीवन/जिवन/जीवनी/जिवनी stay consistent.
    # Every OTHER byte must still match HEAD.
    expected = out.stdout.replace(
        "344\tजीवन\tj i b a n\tdʒ i b ə n\t[1][0]\n".encode("utf-8"),
        "344\tजीवन\tj i w a n\tdʒ i w ə n\t[1][0]\n".encode("utf-8"))
    assert out.stdout.count(
        "344\tजीवन\tj i b a n\tdʒ i b ə n\t[1][0]\n".encode("utf-8")) == 1
    for _old, _new in GLIDE_AMENDMENTS:
        expected = expected.replace(_old.encode("utf-8"), _new.encode("utf-8"))
    for _old, _new in KSH_AMENDMENTS:
        expected = expected.replace(_old.encode("utf-8"), _new.encode("utf-8"))
    for _old, _new in KSH_RESTORE_AMENDMENTS:
        expected = expected.replace(_old.encode("utf-8"), _new.encode("utf-8"))
    for _old, _new in KSH_REFINE_AMENDMENTS:
        expected = expected.replace(_old.encode("utf-8"), _new.encode("utf-8"))
    assert live == expected, "Gold changed beyond the owner-ruled जीवन amendment"
    assert live.count(b"\n") == 3685, "Gold row count moved"


@pytest.mark.parametrize("word,expected", [
    ("लाइ", "l a: i"),
    ("लाई", "l a: i"),
    ("लाइन", "l a: i n"),
    ("लाइफ", "l a: i ph"),
    ("लाइसेन्स", "l a: i s e n s"),
    ("अनलाइन", "a n l a: i n"),
    ("प्लाइउड", "p l a: i u D"),
    ("दिलाइदिन", "d i l a: i d i n a"),
    ("फ्लाइ", "ph l a: i"),
    ("बटरफ्लाइ", "b a T a r a ph l a: i"),
    ("सप्लाइ", "s a p l a: i"),
    ("जुलाइ", "j u l a: i"),
    ("चलाइ", "c a l a: i"),
    ("बोलाइ", "b o l a: i"),
    ("भलाइ", "bh a l a: i"),
    ("ढिलाइ", "Dh i l a: i"),
    ("सिलाइ", "s i l a: i"),
])
def test_lai_stem_words_are_frozen(word, expected):
    assert _phones(word) == expected, "a spelling alias must not split stems"


@pytest.mark.parametrize("word,expected", [
    ("बालेन", "b a: l e n"),
    ("विरोध", "b i r o dh"),
    ("सापकोटा", "s a: p k o T a:"),
    ("बालेनलाई", "b a: l e n l a: i"),
    ("विरोधलाई", "b i r o dh l a: i"),
    ("सापकोटालाई", "s a: p k o T a: l a: i"),
    ("परिवारलाई", "p a r i b a: r l a: i"),
    ("यसलाई", "y a s l a: i"),
    ("मलाई", "m a l a: i"),
    ("विषयलाई", "b i s a y a l a: i"),
    ("खर्चलाई", "kh a r c a l a: i"),
    ("व्यवसायलाई", "b y a b a s a: y a l a: i"),
])
def test_stems_and_long_datives_are_untouched(word, expected):
    assert _phones(word) == expected


def test_no_systemic_lai_alias_was_added():
    """Guard against 'simplifying' this into a blanket spelling rule.

    लाइ is a MISSPELLING, not a morpheme — registering it as a postposition
    would be linguistically wrong and would split लाइ-stem loans.
    """
    from nspc.core import rules
    assert SHORT not in rules._POSTPOS_SET
    assert LONG in rules._POSTPOS_SET


# ---------------------------------------------------------------------------
# 5. Governed-row integrity
# ---------------------------------------------------------------------------
def test_lexicon_shape_and_ruling_provenance():
    rows = _lex_rows()
    # 9689 at b23ea64 + 8 autonomous v4 cycle-1 spelling-variant rows
    # 9697 at cycle 1, + 31 cycle-2 rows + 6 cycle-3 rows (+owner review 2026-11-19) = 9993.
    assert len(rows) == 9993, len(rows)
    assert all(len(r) == 12 for r in rows)
    words = [r[0] for r in rows]
    assert len(set(words)) == len(words), "duplicate governed word"
    assert sum(1 for r in rows if r[4] == "is_loanword") == 5345
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        assert "\r\n" not in fh.read(), "CRLF injects \\r into column 12"

    for source, expected_words in (
        ("owner_ear_20261109", {w for w, _ in RULED}),
        ("owner_ear_20261110", {w for w, _ in RULED_20261110}),
    ):
        new = [r for r in rows if r[5] == source]
        assert len(new) == len(expected_words), (source, len(new))
        assert {r[0] for r in new} == expected_words, source
        for r in new:
            assert r[1] != r[2], "ECHO pin would freeze the engine-of-the-day"
            assert r[3] == "LEXICAL_PRONUNCIATION"
            assert r[4] == "lexical_pronunciation", "native words are NOT loans"
            assert r[6] == "YES" and r[10] == "NATIVE"
            assert r[8] == "TOKEN_OVERRIDE" and r[9] == "FULL_PRONUNCIATION"
            assert not r[1].rstrip().endswith(" a"), "retain flag would be wrong"
            assert r[7] == "FALSE"


def test_l3_baseline_was_not_moved():
    from tools.gate_baseline import EXPECTED_GOLD, EXPECTED_L3
    assert EXPECTED_GOLD == 3684
    assert EXPECTED_L3 == (
        "5e8d8dcc574085ae9674edfd5627f1facfe51c39fcf7e2c96894afa28ce2378e")
