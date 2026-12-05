# -*- coding: utf-8 -*-
"""Regression pins for the 2026-12-04 linguistic review + fresh-crawl loop.

Covers:
1. Present-negative -दैन verbs (Gold 10/10 RETAIN): passive/long stems like
   सकिँदैन, पाइँदैन, देखिँदैन, चाहिँदैन, बताउँदैन, जानुहुँदैन retain final /a/.
2. Single-onset C(cluster)+े+न nouns/loans (Gold केन = k e n): ट्रेन, प्लेन,
   पेन, चेन, लेन, मेन, येन, फेन, सेन, टेन, क्रेन, ड्रेन delete final /a/.
3. English -own loanwords (Gold डाउन = D a: u n): टाउन, क्राउन, ब्राउन, क्लाउन
   delete final /a/, while native -ाउन verbs (गाउन, पाउन, ल्याउन, बनाउन) keep it.
4. Word-initial consonant before independent अ/आ/ऋ (नआउने, नआएको, नअटेको,
   नआत्तिन) preserves its inherent /a/.
5. Word-final (न, स) guard: पानस, मानस, बोनस, भेनस, बिजनस keep /a/ before
   word-final dead स, while medial compounds (सुनसरी, मनसुनी, विधानसभा) stay unchanged.
6. CLR improvements: locative/ablative imperatives (खाटमा बस।, बसबाट झर।),
   SOV finite-verb object guard (तिमी खेल जित्यौ। -> khel, तिमी खेल सक्छौ। -> khela),
   and wider-window trace consistency (तिमी सुनको आवाज सुन।).
"""
import pytest

from nspc.core import text as ntext
from nspc.core import trace as ntrace


def _phones(word):
    return " ".join(r["phones"] for r in ntext.phonemize_text(word))


@pytest.mark.parametrize("word,expected", [
    ("सकिँदैन", "s a k i~ d ai n a"),
    ("पाइँदैन", "p a: i~ d ai n a"),
    ("देखिँदैन", "d e kh i~ d ai n a"),
    ("चाहिँदैन", "c a: h i~ d ai n a"),
    ("गरिँदैन", "g a r i~ d ai n a"),
    ("बताउँदैन", "b a t a: u~ d ai n a"),
    ("जानुहुँदैन", "j a: n u h u~ d ai n a"),
    ("फैलिँदैन", "ph ai l i~ d ai n a"),
    ("जोडिँदैन", "j o D i~ d ai n a"),
    # Gold controls
    ("गर्दैन", "g a r d ai n a"),
    ("हुँदैन", "h u~ d ai n a"),
    ("दिँदैन", "d i~ d ai n a"),
])
def test_dain_negative_verbs_retain_final_schwa(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", [
    ("ट्रेन", "T r e n"),
    ("प्लेन", "p l e n"),
    ("पेन", "p e n"),
    ("चेन", "c e n"),
    ("लेन", "l e n"),
    ("मेन", "m e n"),
    ("येन", "y e n"),
    ("फेन", "ph e n"),
    ("सेन", "s e n"),
    ("टेन", "T e n"),
    ("क्रेन", "k r e n"),
    ("ड्रेन", "D r e n"),
    ("केन", "k e n"),
    # Native 2+ syllable past-negative -ेन verb controls stay RETAIN
    ("गरेन", "g a r e n a"),
    ("हेरेन", "h e r e n a"),
    ("सकेन", "s a k e n a"),
    ("लेखेन", "l e kh e n a"),
    ("परेन", "p a r e n a"),
    ("चाहेन", "c a: h e n a"),
])
def test_single_onset_en_nouns_delete_while_verbs_retain(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", [
    ("टाउन", "T a: u n"),
    ("क्राउन", "k r a: u n"),
    ("डाउन", "D a: u n"),
    ("ब्राउन", "b r a: u n"),
    ("क्लाउन", "k l a: u n"),
    # Native -ाउन verb controls stay RETAIN
    ("गाउन", "g a: u n a"),
    ("पाउन", "p a: u n a"),
    ("ल्याउन", "l y a: u n a"),
    ("बनाउन", "b a n a: u n a"),
    ("हटाउन", "h a T a: u n a"),
    ("जुटाउन", "j u T a: u n a"),
])
def test_english_own_loans_vs_native_aun_verbs(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", [
    ("नआउने", "n a a: u n e"),
    ("नआएको", "n a a: e k o"),
    ("नआए", "n a a: e"),
    ("नआउनु", "n a a: u n u"),
    ("नअटेको", "n a a T e k o"),
    ("नआत्तिन", "n a a: t t i n"),
    # Medial compound joins remain unchanged
    ("गैरआवासीय", "g ai r a: w a: s i y a"),
    ("घरआँगनसम्म", "gh a r a:~ g a n s a m m a"),
])
def test_initial_consonant_before_indep_a_vowel_keeps_schwa(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", [
    ("पानस", "p a: n a s"),
    ("पानसको", "p a: n a s k o"),
    ("मानस", "m a: n a s"),
    ("बोनस", "b o n a s"),
    ("भेनस", "bh e n a s"),
    ("बिजनस", "b i j a n a s"),
    # Medial (न, स) compounds stay unchanged
    ("सुनसरी", "s u n s a r i"),
    ("मनसुनी", "m a n s u n i"),
    ("विधानसभा", "b i dh a: n s a bh a:"),
    ("विमानस्थल", "b i m a: n s th a l"),
])
def test_final_nas_guard_preserves_schwa_while_medial_compounds_unchanged(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("sentence,target_idx,expected_phones", [
    ("खाटमा बस।", 1, "b a s a"),
    ("भुइँमा बस।", 1, "b a s a"),
    ("बसबाट झर।", 1, "jh a r a"),
    ("भर्याङबाट झर।", 1, "jh a r a"),
    ("तिमी खेल जित्यौ।", 1, "kh e l"),
    ("तिमी खेल सक्छौ।", 1, "kh e l a"),
    ("तिमी खेल।", 1, "kh e l a"),
    ("तिमी मान राख्यौ।", 1, "m a: n"),
    ("ढोका खोल।", 1, "kh o l a"),
    ("किताबको खोल हटाएर किताब खोल।", 1, "kh o l"),
    ("किताबको खोल हटाएर किताब खोल।", 4, "kh o l a"),
    ("तिमी सुनको आवाज सुन।", 3, "s u n a"),
])
def test_clr_and_r8_improvements(sentence, target_idx, expected_phones):
    recs = ntext.phonemize_text(sentence)
    assert recs[target_idx]["phones"] == expected_phones


def test_trace_word_context_honors_wider_clause_window():
    recs = ntext.phonemize_text("तिमी सुनको आवाज सुन।")
    last = recs[-1]
    tr = ntrace.trace_word_context(
        last["text"], prev=last["prev"], nxt=last["nxt"],
        window=last.get("window"),
    )
    assert tr["tokens"] == ["s", "u", "n", "a"]
    assert tr["clr"]["selected"] == "SUNA_IMP"
    assert tr["clr"]["schwa action"] == "RETAIN"


@pytest.mark.parametrize("word,expected", [
    # 5 owner-approved words added to Gold (ids 3686..3690)
    ("बिजनेस", "b i j n e s"),
    ("ब्रेनवास", "b r e n w a: s"),
    ("वारेन", "w a: r e n"),
    ("गृहकार्य", "g ri h a k a: r y a"),
    ("व्यवसायिक", "b y a b a s a: y i k"),
    # Productive rule-fix family gains (tatsama -िक matra + गृह host retention)
    ("गृह", "g ri h a"),
    ("गृहमन्त्री", "g ri h a m a n t r i"),
    ("गृहप्रवेश", "g ri h a p r a b e s"),
    ("व्यावसायिक", "b y a: b a s a: y i k"),
    ("व्यवहारिक", "b y a b a h a: r i k"),
    ("मानसिक", "m a: n a s i k"),
    ("सावधिक", "s a: b a dh i k"),
])
def test_owner_approved_gold_words_and_rule_families(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("sentence,target_idx,expected_phones", [
    # तर (but vs milk cream)
    ("दूधको तर हटाऊ।", 1, "t a r"),
    ("दहीको तर मिठो छ।", 1, "t a r"),
    ("चियामा तर लाग्यो।", 1, "t a r"),
    ("ऊ आयो तर बसेन।", 2, "t a r a"),
    ("राम गयो तर श्याम आयो।", 2, "t a r a"),
    # बालेन (person name vs didn't light)
    ("उसले आगो बालेन।", 2, "b a: l e n a"),
    ("उसले ग्यास बालेन।", 2, "b a: l e n a"),
    ("उसले मैनबत्ती बालेन।", 2, "b a: l e n a"),
    ("मेयर बालेन शाह आए।", 1, "b a: l e n"),
    ("बालेन शाह काठमाडौँका मेयर हुन्।", 0, "b a: l e n"),
    # सुन (gold vs listen!)
    ("मेरो कुरा सुन।", 2, "s u n a"),
    ("गीत सुन।", 1, "s u n a"),
    ("समाचार सुन।", 1, "s u n a"),
    ("शुद्ध सुन किन्यौ।", 1, "s u n"),
    ("एक तोला सुन किनेँ।", 2, "s u n"),
    ("त सुनको आवाज सुन।", 3, "s u n"),
    # Expanded daily homographs (लेख, काट, मार, बेच, उठ, चढ, खेल, मान)
    ("चिठी लेख।", 1, "l e kh a"),
    ("कापीमा लेख।", 1, "l e kh a"),
    ("राम्रो लेख छापियो।", 1, "l e kh"),
    ("फुटबल खेल।", 1, "kh e l a"),
    ("राम्रो खेल भयो।", 1, "kh e l"),
    ("मेरो कुरा मान।", 2, "m a: n a"),
    ("तरकारी काट।", 1, "k a: T a"),
    ("लामखुट्टे मार।", 1, "m a: r a"),
    ("सामान बेच।", 1, "b e c a"),
    ("बिहानै उठ।", 1, "u Th a"),
    ("बस चढ।", 1, "c a Dh a"),
])
def test_expanded_daily_clr_homographs(sentence, target_idx, expected_phones):
    recs = ntext.phonemize_text(sentence)
    assert recs[target_idx]["phones"] == expected_phones

