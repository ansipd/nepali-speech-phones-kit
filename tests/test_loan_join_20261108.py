# -*- coding: utf-8 -*-
"""Owner ruling 2026-11-08 — two English words joined take NO Nepali /a/.

The owner's words: "फुट....बल they are two words.....so futbal is correct......
do this for all loan words", with three exact ear forms:
    ह्वाट्सएप = h w a: T s y e p
    गेटवे     = g e T w e
    आइसिएफसी  = ... ph s i   (the FC part has no /a/)

Mechanism: PER-WORD governed lexicon pins, never a systemic loan rule.
A blanket "delete C-a-C schwa inside a loan" was measured and REJECTED:
2,147 ungoverned loan words carry a real English vowel there (ग्लोबल, डबल,
सेन्टर, टेलिकम, ...). An in-memory _COMPOUND_SUFFIXES registry was also
rejected: it moved native words and destroyed the owner-wanted `y` glide.

Scope guard: the ruling covers LOAN words only. The three native -लाइ/-लाई
spelling-variant words were deliberately HELD here (no owner verdict) —
SUPERSEDED 2026-11-09, when the owner ruled that लाइ is an incorrect spelling
of लाई and that names/nouns do not retain a final schwa. See
tests/test_dative_spelling_20261109.py for the new readings. L4 is not frozen;
these words were L4 candidates, so the 63 pinned words are now IN-SAMPLE and
must be excluded/marked when L4 is eventually frozen.
"""
import io
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _phones(w):
    """Production reading through the public pipeline, ALL occurrences joined."""
    from nspc.core.text import phonemize_text
    return " ".join(
        " ".join(str(r.get("phones", "")).split())
        for r in phonemize_text(w)
    ).strip()


def _lex_rows():
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        return [ln.rstrip("\r\n").split("\t") for ln in fh
                if ln.strip() and not ln.startswith("#")]


@pytest.mark.parametrize("word,expected", [
    ("ह्वाट्सएप", "h w a: T s y e p"),
    ("गेटवे", "g e T w e"),
    ("आइसिएफसी", "a: i s i y e ph s i"),
    ("फुटबल", "ph u T b a l"),
])
def test_owner_ear_exact_forms(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", [
    ("फिनटेक", "ph i n T e k"),
    ("एडटेक", "e D T e k"),
    ("हेल्थटेक", "h e l th T e k"),
    ("हेडलाइन", "h e D l a: i n"),
    ("हेडफोन", "h e D ph o n"),
    ("ब्लकचेन", "b l a k c e n"),
    ("डस्टबिन", "D a s T b i n"),
    ("लिङ्कडिन", "l i ng k D i n"),
    ("स्न्यापच्याट", "s n y a: p c y a: T"),
    ("कोल्डस्टोर", "k o l D s T o r"),
    ("ग्रीनकार्ड", "g r i n k a: r D"),
    ("बेसबल", "b e s b a l"),
    ("ह्याण्डबल", "h y a: N D b a l"),
])
def test_two_english_words_join_without_nepali_junction_schwa(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", [
    ("गुड्स", "g u D s"),
    ("ब्राण्ड", "b r a: N D"),
    ("पोष्ट", "p o s T"),
])
def test_bare_english_stem_never_keeps_a_stray_final_schwa(word, expected):
    # Standing owner ruling 2026-11-06; these three were the survivors.
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", [
    ("एनपिएल", "e n p i e l"),
    ("एनपिएलः", "e n p i e l"),
    ("एनपिएलमा", "e n p i e l m a:"),
    ("एफसी", "e ph s i"),
])
def test_acronym_variants_read_letter_by_letter(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", [
    # F-1 trap: a governed STEM pin does not reach every lexical compound, so
    # the surface forms are pinned individually and guarded here.
    ("फुटबलकर्मी", "ph u T b a l k a r m i"),
    ("फुटबलप्रेमी", "ph u T b a l a p r e m i"),
    ("फुटबलर्स", "ph u T b a l a r s"),
    ("फुटबलाई", "ph u T b l a: i"),
    ("फुटबलबाट", "ph u T b a l b a: T a"),
    ("ह्वाट्सएपले", "h w a: T s y e p l e"),
    ("गेटवेको", "g e T w e k o"),
])
def test_derived_surface_forms_inherit_the_ruling(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", [
    # A real English vowel, or a native/proper-noun compound — the /a/ stays.
    # These are the controls that proved a systemic rule is impossible.
    ("बुटबल", "b u T a b a l"),          # Nepali city, NOT boot+ball
    ("ग्लोबल", "g l o b a l"),
    ("डबल", "D a b a l"),
    ("सेन्टर", "s e n T a r"),
    ("टेलिकम", "T e l i k a m"),
    ("क्यान्सर", "k y a: n s a r"),
    ("फेसन", "ph e s a n"),
    ("खोजबिन", "kh o j a b i n"),
    ("छानबिन", "ch a: n b i n"),
    ("राष्ट्रबैंक", "r a: s T r a b ai ng k"),
    ("बास्केटबल", "b a: s k e T b a l"),  # earlier owner ruling, unchanged
])
def test_native_and_single_english_words_are_untouched(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,expected", [
    ("बालेनलाइ", "b a: l e n l a: i"),
    ("विरोधलाइ", "b i r o dh l a: i"),
    ("सापकोटालाइ", "s a: p k o T a: l a: i"),
])
def test_native_lai_words_after_the_20261109_owner_verdict(word, expected):
    """SUPERSEDES the 2026-11-08 HOLD. Owner verdict 2026-11-09: person
    names / most nouns drop the final schwa, and लाइ is a misspelling of
    लाई. These are NATIVE words, pinned separately from the loan ruling.
    Full evidence: tests/test_dative_spelling_20261109.py."""
    assert _phones(word) == expected


def test_footballers_echo_pin_was_repaired_not_reverted():
    """The one pre-existing row must be an OVERRIDE, never an ECHO duplicate."""
    rows = [r for r in _lex_rows() if r[0] == "फुटबलर्स"]
    assert len(rows) == 1, "a duplicate governed row would be last-wins"
    r = rows[0]
    assert r[1] == "ph u T b a l a r s"          # verified_phones = ruling
    assert r[2] == "ph u T a b a l a r s"        # engine_phones = history
    assert r[1] != r[2], "ECHO pin would freeze the engine-of-the-day"
    assert r[6] == "YES" and r[10] == "NATIVE"


def test_lexicon_shape_after_the_ruling():
    rows = _lex_rows()
    # 9670 at 50561b8 + 13 owner-ruled dative-spelling rows (2026-11-09)
    # + 6 owner-correction rows (2026-11-10, correct -लाई form is the
    # authority) = 9689. All are native words, so is_loanword stays 5345.
    # + 8 autonomous v4 cycle-1 spelling-variant rows (2026-11-12) = 9697,
    # + 31 cycle-2 + 6 cycle-3 spelling-variant rows (+owner review 2026-11-19) = 10499. (+152 auto_094238 2026-12-05) (+119 auto_114235 2026-12-05) (+14 strict review 20261205_194346) (-3 va package prunes 2026-12-05) (+8 compound-schwa fixes 2026-12-06) (+4 owner rulings 2026-12-06)
    # All are tagged lexical_pronunciation, so is_loanword stays 5345.
    # (+14 strict review 20261205_194346)
    assert len(rows) == 14557, len(rows)
    assert all(len(r) == 12 for r in rows)
    words = [r[0] for r in rows]
    assert len(set(words)) == len(words), "duplicate lexicon word rows"
    assert sum(1 for r in rows if r[4] == "is_loanword") == 5345
    # Lexicon-wide convention: a governed reading ending in /a/ is RETAIN.
    # The 4 attested Nepali tails (-बाट/-तर्फ/-मार्फ) on loan stems are the
    # only new rows in that class; marking them DELETE trips the Kala
    # trailing-schwa invariant even though the /a/ is legitimate.
    bad = [r[0] for r in rows if r[1].endswith(" a") and r[7] != "TRUE"]
    assert not bad, ("final-/a/ reading marked DELETE", bad)
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        assert "\r\n" not in fh.read(), "CRLF would inject \\r in col 12"


KSH_AMENDMENTS = [('1179\tक्षेत्र\tch y e t r a\ttʃʰ j e t̪ r ə\t[0]\n', '1179\tक्षेत्र\tch e t r a\ttʃʰ j e t̪ r ə\t[0]\n'), ('1898\tक्षेत्रमैत्री\tch y e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n', '1898\tक्षेत्रमैत्री\tch e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n'), ('1899\tक्षेत्रीय\tch y e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n', '1899\tक्षेत्रीय\tch e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n'), ('1233\tप्रतीक्षा\tp r a t i k ch y a:\tp r ə t̪ i k tʃʰ j aː\t[1]\n', '1233\tप्रतीक्षा\tp r a t i k ch a:\tp r ə t̪ i k tʃʰ j aː\t[1]\n'), ('1234\tसुरक्षा\ts u r a k ch y a:\ts u r ə k tʃʰ j aː\t[1]\n', '1234\tसुरक्षा\ts u r a k ch a:\ts u r ə k tʃʰ j aː\t[1]\n'), ('1578\tदक्षिणपूर्वी\td a k ch y i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n', '1578\tदक्षिणपूर्वी\td a k ch i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n'), ('1823\tकक्षा\tk a k ch y a:\tk ə k tʃʰ j aː\t[1]\n', '1823\tकक्षा\tk a k ch a:\tk ə k tʃʰ j aː\t[1]\n'), ('1824\tकक्षाकोठा\tk a k ch y a: k o Th a:\tk ə k tʃʰ j aː k o ʈʰ aː\t[1]\n', '1824\tकक्षाकोठा\tk a k ch a: k o Th a:\tk ə k tʃʰ j aː k o ʈʰ aː\t[1]\n'), ('2175\tदक्षिण\td a k ch y i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n', '2175\tदक्षिण\td a k ch i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n'), ('2269\tनिक्षेप\tn i k ch y e p\tn i k tʃʰ j e p\t[0]\n', '2269\tनिक्षेप\tn i k ch e p\tn i k tʃʰ j e p\t[0]\n'), ('2341\tपरीक्षा\tp a r i k ch y a:\tp ə r i k tʃʰ j aː\t[1]\n', '2341\tपरीक्षा\tp a r i k ch a:\tp ə r i k tʃʰ j aː\t[1]\n'), ('2738\tरक्षा\tr a k ch y a:\tr ə k tʃʰ j aː\t[1]\n', '2738\tरक्षा\tr a k ch a:\tr ə k tʃʰ j aː\t[1]\n'), ('2787\tलक्षित\tl a k ch y i t\tl ə k tʃʰ j i t̪\t[1][0]\n', '2787\tलक्षित\tl a k ch i t\tl ə k tʃʰ j i t̪\t[1][0]\n'), ('2863\tविपक्षी\tb i p a k ch y i\tb i p ə k tʃʰ j i\t[1]\n', '2863\tविपक्षी\tb i p a k ch i\tb i p ə k tʃʰ j i\t[1]\n'), ('2917\tशिक्षामन्त्री\ts i k ch y a: m a n t r i\ts i k tʃʰ j aː m ə n t̪ r i\t[1]\n', '2917\tशिक्षामन्त्री\ts i k ch a: m a n t r i\ts i k tʃʰ j aː m ə n t̪ r i\t[1]\n'), ('2925\tशैक्षिक\ts ai k ch y i k\ts aɪ k tʃʰ j i k\t[0]\n', '2925\tशैक्षिक\ts ai k ch i k\ts aɪ k tʃʰ j i k\t[0]\n'), ('3025\tसमीक्षा\ts a m i k ch y a:\ts ə m i k tʃʰ j aː\t[1]\n', '3025\tसमीक्षा\ts a m i k ch a:\ts ə m i k tʃʰ j aː\t[1]\n'), ('3107\tसुरक्षित\ts u r a k ch y i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n', '3107\tसुरक्षित\ts u r a k ch i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n'), ('3175\tहस्तक्षेप\th a s t a k ch y e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n', '3175\tहस्तक्षेप\th a s t a k ch e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n'), ('3316\tकक्षागत\tk a k ch y a: g a t\tk ə k tʃʰ j aː ɡ ə t̪\t[1][1][0]\n', '3316\tकक्षागत\tk a k ch a: g a t\tk ə k tʃʰ j aː ɡ ə t̪\t[1][1][0]\n'), ('3493\tविवक्षित\tb i b a k ch y i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n', '3493\tविवक्षित\tb i b a k ch i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n'), ('3625\tकक्षाकोठाबाहिर\tk a k ch y a: k o Th a: b a: h i r a\tk ə k tʃʰ j aː k o ʈʰ aː b aː ɦ i r ə\t[1][1]\n', '3625\tकक्षाकोठाबाहिर\tk a k ch a: k o Th a: b a: h i r a\tk ə k tʃʰ j aː k o ʈʰ aː b aː ɦ i r ə\t[1][1]\n')]
KSH_RESTORE_AMENDMENTS = [('1179\tक्षेत्र\tch e t r a\ttʃʰ j e t̪ r ə\t[0]\n', '1179\tक्षेत्र\tch y e t r a\ttʃʰ j e t̪ r ə\t[0]\n'), ('1233\tप्रतीक्षा\tp r a t i k ch a:\tp r ə t̪ i k tʃʰ j aː\t[1]\n', '1233\tप्रतीक्षा\tp r a t i k ch y a:\tp r ə t̪ i k tʃʰ j aː\t[1]\n'), ('1234\tसुरक्षा\ts u r a k ch a:\ts u r ə k tʃʰ j aː\t[1]\n', '1234\tसुरक्षा\ts u r a k ch y a:\ts u r ə k tʃʰ j aː\t[1]\n'), ('1578\tदक्षिणपूर्वी\td a k ch i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n', '1578\tदक्षिणपूर्वी\td a k ch y i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n'), ('1823\tकक्षा\tk a k ch a:\tk ə k tʃʰ j aː\t[1]\n', '1823\tकक्षा\tk a k ch y a:\tk ə k tʃʰ j aː\t[1]\n'), ('1824\tकक्षाकोठा\tk a k ch a: k o Th a:\tk ə k tʃʰ j aː k o ʈʰ aː\t[1]\n', '1824\tकक्षाकोठा\tk a k ch y a: k o Th a:\tk ə k tʃʰ j aː k o ʈʰ aː\t[1]\n'), ('1898\tक्षेत्रमैत्री\tch e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n', '1898\tक्षेत्रमैत्री\tch y e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n'), ('1899\tक्षेत्रीय\tch e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n', '1899\tक्षेत्रीय\tch y e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n'), ('2175\tदक्षिण\td a k ch i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n', '2175\tदक्षिण\td a k ch y i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n'), ('2269\tनिक्षेप\tn i k ch e p\tn i k tʃʰ j e p\t[0]\n', '2269\tनिक्षेप\tn i k ch y e p\tn i k tʃʰ j e p\t[0]\n'), ('2341\tपरीक्षा\tp a r i k ch a:\tp ə r i k tʃʰ j aː\t[1]\n', '2341\tपरीक्षा\tp a r i k ch y a:\tp ə r i k tʃʰ j aː\t[1]\n'), ('2738\tरक्षा\tr a k ch a:\tr ə k tʃʰ j aː\t[1]\n', '2738\tरक्षा\tr a k ch y a:\tr ə k tʃʰ j aː\t[1]\n'), ('2787\tलक्षित\tl a k ch i t\tl ə k tʃʰ j i t̪\t[1][0]\n', '2787\tलक्षित\tl a k ch y i t\tl ə k tʃʰ j i t̪\t[1][0]\n'), ('2863\tविपक्षी\tb i p a k ch i\tb i p ə k tʃʰ j i\t[1]\n', '2863\tविपक्षी\tb i p a k ch y i\tb i p ə k tʃʰ j i\t[1]\n'), ('2917\tशिक्षामन्त्री\ts i k ch a: m a n t r i\ts i k tʃʰ j aː m ə n t̪ r i\t[1]\n', '2917\tशिक्षामन्त्री\ts i k ch y a: m a n t r i\ts i k tʃʰ j aː m ə n t̪ r i\t[1]\n'), ('2925\tशैक्षिक\ts ai k ch i k\ts aɪ k tʃʰ j i k\t[0]\n', '2925\tशैक्षिक\ts ai k ch y i k\ts aɪ k tʃʰ j i k\t[0]\n'), ('3025\tसमीक्षा\ts a m i k ch a:\ts ə m i k tʃʰ j aː\t[1]\n', '3025\tसमीक्षा\ts a m i k ch y a:\ts ə m i k tʃʰ j aː\t[1]\n'), ('3107\tसुरक्षित\ts u r a k ch i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n', '3107\tसुरक्षित\ts u r a k ch y i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n'), ('3175\tहस्तक्षेप\th a s t a k ch e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n', '3175\tहस्तक्षेप\th a s t a k ch y e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n'), ('3316\tकक्षागत\tk a k ch a: g a t\tk ə k tʃʰ j aː ɡ ə t̪\t[1][1][0]\n', '3316\tकक्षागत\tk a k ch y a: g a t\tk ə k tʃʰ j aː ɡ ə t̪\t[1][1][0]\n'), ('3493\tविवक्षित\tb i b a k ch i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n', '3493\tविवक्षित\tb i b a k ch y i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n'), ('3625\tकक्षाकोठाबाहिर\tk a k ch a: k o Th a: b a: h i r a\tk ə k tʃʰ j aː k o ʈʰ aː b aː ɦ i r ə\t[1][1]\n', '3625\tकक्षाकोठाबाहिर\tk a k ch y a: k o Th a: b a: h i r a\tk ə k tʃʰ j aː k o ʈʰ aː b aː ɦ i r ə\t[1][1]\n')]
IPA_FIX_AMENDMENTS = [('51\tआएन\ta: e n a\taː j e n ə\t[1]\n', '51\tआएन\ta: e n a\taː e n ə\t[1]\n'), ('214\tखाएन\tkh a: e n a\tkʰ aː j e n ə\t[1]\n', '214\tखाएन\tkh a: e n a\tkʰ aː e n ə\t[1]\n'), ('221\tगएन\tg a e n a\tɡ ə j e n ə\t[1][1]\n', '221\tगएन\tg a e n a\tɡ ə e n ə\t[1][1]\n'), ('222\tगएर\tg a e r a\tɡ ə j e r ə\t[1][1]\n', '222\tगएर\tg a e r a\tɡ ə e r ə\t[1][1]\n'), ('251\tगहिरिएर\tg a h i r i e r a\tɡ ə ɦ i r i j e r ə\t[1][1]\n', '251\tगहिरिएर\tg a h i r i e r a\tɡ ə ɦ i r i e r ə\t[1][1]\n'), ('270\tग्र्याजुएट\tg r y a: j u e T\tɡ r j aː dʒ u j e ʈ\t[0]\n', '270\tग्र्याजुएट\tg r y a: j u e T\tɡ r j aː dʒ u e ʈ\t[0]\n'), ('691\tभएन\tbh a e n a\tbʱ ə j e n ə\t[1][1]\n', '691\tभएन\tbh a e n a\tbʱ ə e n ə\t[1][1]\n'), ('692\tभएयता\tbh a e y a t a:\tbʱ ə j e j ə t̪ aː\t[1][1]\n', '692\tभएयता\tbh a e y a t a:\tbʱ ə e j ə t̪ aː\t[1][1]\n'), ('808\tलिएयता\tl i e y a t a:\tl i j e j ə t̪ aː\t[1]\n', '808\tलिएयता\tl i e y a t a:\tl i e j ə t̪ aː\t[1]\n'), ('1179\tक्षेत्र\tch e t r a\ttʃʰ j e t̪ r ə\t[0]\n', '1179\tक्षेत्र\tch e t r a\ttʃʰ e t̪ r ə\t[0]\n'), ('1578\tदक्षिणपूर्वी\td a k ch i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n', '1578\tदक्षिणपूर्वी\td a k ch i N p u r b i\td̪ ə k tʃʰ i ɳ p u r b i\t[1][0]\n'), ('1703\tआएनन्\ta: e n a n\taː j e n ə n\t[1]\n', '1703\tआएनन्\ta: e n a n\taː e n ə n\t[1]\n'), ('1704\tआएपछि\ta: e p a ch i\taː j e p ə tʃʰ i\t[1]\n', '1704\tआएपछि\ta: e p a ch i\taː e p ə tʃʰ i\t[1]\n'), ('1705\tआएर\ta: e r a\taː j e r ə\t[1]\n', '1705\tआएर\ta: e r a\taː e r ə\t[1]\n'), ('1898\tक्षेत्रमैत्री\tch e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n', '1898\tक्षेत्रमैत्री\tch e t r a m ai t r i\ttʃʰ e t̪ r ə m aɪ t̪ r i\t[0]\n'), ('1899\tक्षेत्रीय\tch e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n', '1899\tक्षेत्रीय\tch e t r i y a\ttʃʰ e t̪ r i j ə\t[0]\n'), ('1920\tगए\tg a e\tɡ ə j e\t[1]\n', '1920\tगए\tg a e\tɡ ə e\t[1]\n'), ('1936\tगराए\tg a r a: e\tɡ ə r aː j e\t[1]\n', '1936\tगराए\tg a r a: e\tɡ ə r aː e\t[1]\n'), ('1937\tगरिए\tg a r i e\tɡ ə r i j e\t[1]\n', '1937\tगरिए\tg a r i e\tɡ ə r i e\t[1]\n'), ('2170\tथिएन\tth i e n a\tt̪ʰ i j e n ə\t[1]\n', '2170\tथिएन\tth i e n a\tt̪ʰ i e n ə\t[1]\n'), ('2171\tथिएनन्\tth i e n a n\tt̪ʰ i j e n ə n\t[1]\n', '2171\tथिएनन्\tth i e n a n\tt̪ʰ i e n ə n\t[1]\n'), ('2175\tदक्षिण\td a k ch i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n', '2175\tदक्षिण\td a k ch i N\td̪ ə k tʃʰ i ɳ\t[1][0]\n'), ('2194\tदिएर\td i e r a\td̪ i j e r ə\t[1]\n', '2194\tदिएर\td i e r a\td̪ i e r ə\t[1]\n'), ('2269\tनिक्षेप\tn i k ch e p\tn i k tʃʰ j e p\t[0]\n', '2269\tनिक्षेप\tn i k ch e p\tn i k tʃʰ e p\t[0]\n'), ('2361\tपाइएपछि\tp a: i e p a ch i\tp aː i j e p ə tʃʰ i\t[1]\n', '2361\tपाइएपछि\tp a: i e p a ch i\tp aː i e p ə tʃʰ i\t[1]\n'), ('2512\tबताए\tb a t a: e\tb ə t̪ aː j e\t[1]\n', '2512\tबताए\tb a t a: e\tb ə t̪ aː e\t[1]\n'), ('2565\tभए\tbh a e\tbʱ ə j e\t[1]\n', '2565\tभए\tbh a e\tbʱ ə e\t[1]\n'), ('2566\tभएपछि\tbh a e p a ch i\tbʱ ə j e p ə tʃʰ i\t[1][1]\n', '2566\tभएपछि\tbh a e p a ch i\tbʱ ə e p ə tʃʰ i\t[1][1]\n'), ('2567\tभएर\tbh a e r a\tbʱ ə j e r ə\t[1][1]\n', '2567\tभएर\tbh a e r a\tbʱ ə e r ə\t[1][1]\n'), ('2787\tलक्षित\tl a k ch i t\tl ə k tʃʰ j i t̪\t[1][0]\n', '2787\tलक्षित\tl a k ch i t\tl ə k tʃʰ i t̪\t[1][0]\n'), ('2788\tलगाए\tl a g a: e\tl ə ɡ aː j e\t[1]\n', '2788\tलगाए\tl a g a: e\tl ə ɡ aː e\t[1]\n'), ('2812\tलिएर\tl i e r a\tl i j e r ə\t[1]\n', '2812\tलिएर\tl i e r a\tl i e r ə\t[1]\n'), ('2827\tल्याएर\tl y a: e r a\tl j aː j e r ə\t[1]\n', '2827\tल्याएर\tl y a: e r a\tl j aː e r ə\t[1]\n'), ('2863\tविपक्षी\tb i p a k ch i\tb i p ə k tʃʰ j i\t[1]\n', '2863\tविपक्षी\tb i p a k ch i\tb i p ə k tʃʰ i\t[1]\n'), ('2925\tशैक्षिक\ts ai k ch i k\ts aɪ k tʃʰ j i k\t[0]\n', '2925\tशैक्षिक\ts ai k ch i k\ts aɪ k tʃʰ i k\t[0]\n'), ('2958\tसकिएपछि\ts a k i e p a ch i\ts ə k i j e p ə tʃʰ i\t[1][1]\n', '2958\tसकिएपछि\ts a k i e p a ch i\ts ə k i e p ə tʃʰ i\t[1][1]\n'), ('3107\tसुरक्षित\ts u r a k ch i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n', '3107\tसुरक्षित\ts u r a k ch i t\ts u r ə k tʃʰ i t̪\t[1][0]\n'), ('3175\tहस्तक्षेप\th a s t a k ch e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n', '3175\tहस्तक्षेप\th a s t a k ch e p\tɦ ə s t̪ ə k tʃʰ e p\t[1][1][0]\n'), ('3226\tखाएर\tkh a: e r a\tkʰ aː j e r ə\t[1]\n', '3226\tखाएर\tkh a: e r a\tkʰ aː e r ə\t[1]\n'), ('3493\tविवक्षित\tb i b a k ch i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n', '3493\tविवक्षित\tb i b a k ch i t\tb i b ə k tʃʰ i t̪\t[1][0]\n'), ('3642\tबढाइएको\tb a Dh a: i e k o\tb ə ɖʱ aː i j e k o\t[1]\n', '3642\tबढाइएको\tb a Dh a: i e k o\tb ə ɖʱ aː i e k o\t[1]\n'), ('3643\tसजाएको\ts a j a: e k o\ts ə dʒ aː j e k o\t[1]\n', '3643\tसजाएको\ts a j a: e k o\ts ə dʒ aː e k o\t[1]\n'), ('3644\tबचाएको\tb a c a: e k o\tb ə tʃ aː j e k o\t[1]\n', '3644\tबचाएको\tb a c a: e k o\tb ə tʃ aː e k o\t[1]\n'), ('3645\tहराएको\th a r a: e k o\tɦ ə r aː j e k o\t[1]\n', '3645\tहराएको\th a r a: e k o\tɦ ə r aː e k o\t[1]\n'), ('3646\tनदिएको\tn a d i e k o\tn ə d̪ i j e k o\t[1]\n', '3646\tनदिएको\tn a d i e k o\tn ə d̪ i e k o\t[1]\n'), ('3647\tगरिएको\tg a r i e k o\tɡ ə r i j e k o\t[1]\n', '3647\tगरिएको\tg a r i e k o\tɡ ə r i e k o\t[1]\n'), ('3648\tगराइएको\tg a r a: i e k o\tɡ ə r aː i j e k o\t[1]\n', '3648\tगराइएको\tg a r a: i e k o\tɡ ə r aː i e k o\t[1]\n'), ('3649\tलगाइएको\tl a g a: i e k o\tl ə ɡ aː i j e k o\t[1]\n', '3649\tलगाइएको\tl a g a: i e k o\tl ə ɡ aː i e k o\t[1]\n'), ('3650\tजनाएको\tj a n a: e k o\tdʒ ə n aː j e k o\t[1]\n', '3650\tजनाएको\tj a n a: e k o\tdʒ ə n aː e k o\t[1]\n'), ('3651\tचलाएको\tc a l a: e k o\ttʃ ə l aː j e k o\t[1]\n', '3651\tचलाएको\tc a l a: e k o\ttʃ ə l aː e k o\t[1]\n'), ('3655\tलगाएको\tl a g a: e k o\tl ə ɡ aː j e k o\t[1]\n', '3655\tलगाएको\tl a g a: e k o\tl ə ɡ aː e k o\t[1]\n'), ('3658\tबनाइएको\tb a n a: i e k o\tb ə n aː i j e k o\t[1]\n', '3658\tबनाइएको\tb a n a: i e k o\tb ə n aː i e k o\t[1]\n'), ('3660\tबढाएको\tb a Dh a: e k o\tb ə ɖʱ aː j e k o\t[1]\n', '3660\tबढाएको\tb a Dh a: e k o\tb ə ɖʱ aː e k o\t[1]\n'), ('3661\tहडपिएको\th a D a p i e k o\tɦ ə ɖ ə p i j e k o\t[1][1]\n', '3661\tहडपिएको\th a D a p i e k o\tɦ ə ɖ ə p i e k o\t[1][1]\n'), ('3662\tबनाएको\tb a n a: e k o\tb ə n aː j e k o\t[1]\n', '3662\tबनाएको\tb a n a: e k o\tb ə n aː e k o\t[1]\n'), ('3663\tबताएको\tb a t a: e k o\tb ə t̪ aː j e k o\t[1]\n', '3663\tबताएको\tb a t a: e k o\tb ə t̪ aː e k o\t[1]\n')]
KSH_REFINE_AMENDMENTS = [('1179\tक्षेत्र\tch y e t r a\ttʃʰ j e t̪ r ə\t[0]\n', '1179\tक्षेत्र\tch e t r a\ttʃʰ j e t̪ r ə\t[0]\n'), ('1578\tदक्षिणपूर्वी\td a k ch y i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n', '1578\tदक्षिणपूर्वी\td a k ch i N p u r b i\td̪ ə k tʃʰ j i ɳ p u r b i\t[1][0]\n'), ('1898\tक्षेत्रमैत्री\tch y e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n', '1898\tक्षेत्रमैत्री\tch e t r a m ai t r i\ttʃʰ j e t̪ r ə m aɪ t̪ r i\t[0]\n'), ('1899\tक्षेत्रीय\tch y e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n', '1899\tक्षेत्रीय\tch e t r i y a\ttʃʰ j e t̪ r i j ə\t[0]\n'), ('2175\tदक्षिण\td a k ch y i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n', '2175\tदक्षिण\td a k ch i N\td̪ ə k tʃʰ j i ɳ\t[1][0]\n'), ('2269\tनिक्षेप\tn i k ch y e p\tn i k tʃʰ j e p\t[0]\n', '2269\tनिक्षेप\tn i k ch e p\tn i k tʃʰ j e p\t[0]\n'), ('2787\tलक्षित\tl a k ch y i t\tl ə k tʃʰ j i t̪\t[1][0]\n', '2787\tलक्षित\tl a k ch i t\tl ə k tʃʰ j i t̪\t[1][0]\n'), ('2863\tविपक्षी\tb i p a k ch y i\tb i p ə k tʃʰ j i\t[1]\n', '2863\tविपक्षी\tb i p a k ch i\tb i p ə k tʃʰ j i\t[1]\n'), ('2925\tशैक्षिक\ts ai k ch y i k\ts aɪ k tʃʰ j i k\t[0]\n', '2925\tशैक्षिक\ts ai k ch i k\ts aɪ k tʃʰ j i k\t[0]\n'), ('3107\tसुरक्षित\ts u r a k ch y i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n', '3107\tसुरक्षित\ts u r a k ch i t\ts u r ə k tʃʰ j i t̪\t[1][0]\n'), ('3175\tहस्तक्षेप\th a s t a k ch y e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n', '3175\tहस्तक्षेप\th a s t a k ch e p\tɦ ə s t̪ ə k tʃʰ j e p\t[1][1][0]\n'), ('3493\tविवक्षित\tb i b a k ch y i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n', '3493\tविवक्षित\tb i b a k ch i t\tb i b ə k tʃʰ j i t̪\t[1][0]\n')]
GLIDE_AMENDMENTS = [('51\tआएन\ta: y e n a\taː j e n ə\t[1]\n', '51\tआएन\ta: e n a\taː j e n ə\t[1]\n'), ('214\tखाएन\tkh a: y e n a\tkʰ aː j e n ə\t[1]\n', '214\tखाएन\tkh a: e n a\tkʰ aː j e n ə\t[1]\n'), ('221\tगएन\tg a y e n a\tɡ ə j e n ə\t[1][1]\n', '221\tगएन\tg a e n a\tɡ ə j e n ə\t[1][1]\n'), ('222\tगएर\tg a y e r a\tɡ ə j e r ə\t[1][1]\n', '222\tगएर\tg a e r a\tɡ ə j e r ə\t[1][1]\n'), ('251\tगहिरिएर\tg a h i r i y e r a\tɡ ə ɦ i r i j e r ə\t[1][1]\n', '251\tगहिरिएर\tg a h i r i e r a\tɡ ə ɦ i r i j e r ə\t[1][1]\n'), ('270\tग्र्याजुएट\tg r y a: j u y e T\tɡ r j aː dʒ u j e ʈ\t[0]\n', '270\tग्र्याजुएट\tg r y a: j u e T\tɡ r j aː dʒ u j e ʈ\t[0]\n'), ('691\tभएन\tbh a y e n a\tbʱ ə j e n ə\t[1][1]\n', '691\tभएन\tbh a e n a\tbʱ ə j e n ə\t[1][1]\n'), ('692\tभएयता\tbh a y e y a t a:\tbʱ ə j e j ə t̪ aː\t[1][1]\n', '692\tभएयता\tbh a e y a t a:\tbʱ ə j e j ə t̪ aː\t[1][1]\n'), ('808\tलिएयता\tl i y e y a t a:\tl i j e j ə t̪ aː\t[1]\n', '808\tलिएयता\tl i e y a t a:\tl i j e j ə t̪ aː\t[1]\n'), ('1703\tआएनन्\ta: y e n a n\taː j e n ə n\t[1]\n', '1703\tआएनन्\ta: e n a n\taː j e n ə n\t[1]\n'), ('1704\tआएपछि\ta: y e p a ch i\taː j e p ə tʃʰ i\t[1]\n', '1704\tआएपछि\ta: e p a ch i\taː j e p ə tʃʰ i\t[1]\n'), ('1705\tआएर\ta: y e r a\taː j e r ə\t[1]\n', '1705\tआएर\ta: e r a\taː j e r ə\t[1]\n'), ('1920\tगए\tg a y e\tɡ ə j e\t[1]\n', '1920\tगए\tg a e\tɡ ə j e\t[1]\n'), ('1936\tगराए\tg a r a: y e\tɡ ə r aː j e\t[1]\n', '1936\tगराए\tg a r a: e\tɡ ə r aː j e\t[1]\n'), ('1937\tगरिए\tg a r i y e\tɡ ə r i j e\t[1]\n', '1937\tगरिए\tg a r i e\tɡ ə r i j e\t[1]\n'), ('2170\tथिएन\tth i y e n a\tt̪ʰ i j e n ə\t[1]\n', '2170\tथिएन\tth i e n a\tt̪ʰ i j e n ə\t[1]\n'), ('2171\tथिएनन्\tth i y e n a n\tt̪ʰ i j e n ə n\t[1]\n', '2171\tथिएनन्\tth i e n a n\tt̪ʰ i j e n ə n\t[1]\n'), ('2194\tदिएर\td i y e r a\td̪ i j e r ə\t[1]\n', '2194\tदिएर\td i e r a\td̪ i j e r ə\t[1]\n'), ('2361\tपाइएपछि\tp a: i y e p a ch i\tp aː i j e p ə tʃʰ i\t[1]\n', '2361\tपाइएपछि\tp a: i e p a ch i\tp aː i j e p ə tʃʰ i\t[1]\n'), ('2512\tबताए\tb a t a: y e\tb ə t̪ aː j e\t[1]\n', '2512\tबताए\tb a t a: e\tb ə t̪ aː j e\t[1]\n'), ('2565\tभए\tbh a y e\tbʱ ə j e\t[1]\n', '2565\tभए\tbh a e\tbʱ ə j e\t[1]\n'), ('2566\tभएपछि\tbh a y e p a ch i\tbʱ ə j e p ə tʃʰ i\t[1][1]\n', '2566\tभएपछि\tbh a e p a ch i\tbʱ ə j e p ə tʃʰ i\t[1][1]\n'), ('2567\tभएर\tbh a y e r a\tbʱ ə j e r ə\t[1][1]\n', '2567\tभएर\tbh a e r a\tbʱ ə j e r ə\t[1][1]\n'), ('2788\tलगाए\tl a g a: y e\tl ə ɡ aː j e\t[1]\n', '2788\tलगाए\tl a g a: e\tl ə ɡ aː j e\t[1]\n'), ('2812\tलिएर\tl i y e r a\tl i j e r ə\t[1]\n', '2812\tलिएर\tl i e r a\tl i j e r ə\t[1]\n'), ('2827\tल्याएर\tl y a: y e r a\tl j aː j e r ə\t[1]\n', '2827\tल्याएर\tl y a: e r a\tl j aː j e r ə\t[1]\n'), ('2958\tसकिएपछि\ts a k i y e p a ch i\ts ə k i j e p ə tʃʰ i\t[1][1]\n', '2958\tसकिएपछि\ts a k i e p a ch i\ts ə k i j e p ə tʃʰ i\t[1][1]\n'), ('3226\tखाएर\tkh a: y e r a\tkʰ aː j e r ə\t[1]\n', '3226\tखाएर\tkh a: e r a\tkʰ aː j e r ə\t[1]\n'), ('3642\tबढाइएको\tb a Dh a: i y e k o\tb ə ɖʱ aː i j e k o\t[1]\n', '3642\tबढाइएको\tb a Dh a: i e k o\tb ə ɖʱ aː i j e k o\t[1]\n'), ('3643\tसजाएको\ts a j a: y e k o\ts ə dʒ aː j e k o\t[1]\n', '3643\tसजाएको\ts a j a: e k o\ts ə dʒ aː j e k o\t[1]\n'), ('3644\tबचाएको\tb a c a: y e k o\tb ə tʃ aː j e k o\t[1]\n', '3644\tबचाएको\tb a c a: e k o\tb ə tʃ aː j e k o\t[1]\n'), ('3645\tहराएको\th a r a: y e k o\tɦ ə r aː j e k o\t[1]\n', '3645\tहराएको\th a r a: e k o\tɦ ə r aː j e k o\t[1]\n'), ('3646\tनदिएको\tn a d i y e k o\tn ə d̪ i j e k o\t[1]\n', '3646\tनदिएको\tn a d i e k o\tn ə d̪ i j e k o\t[1]\n'), ('3647\tगरिएको\tg a r i y e k o\tɡ ə r i j e k o\t[1]\n', '3647\tगरिएको\tg a r i e k o\tɡ ə r i j e k o\t[1]\n'), ('3648\tगराइएको\tg a r a: i y e k o\tɡ ə r aː i j e k o\t[1]\n', '3648\tगराइएको\tg a r a: i e k o\tɡ ə r aː i j e k o\t[1]\n'), ('3649\tलगाइएको\tl a g a: i y e k o\tl ə ɡ aː i j e k o\t[1]\n', '3649\tलगाइएको\tl a g a: i e k o\tl ə ɡ aː i j e k o\t[1]\n'), ('3650\tजनाएको\tj a n a: y e k o\tdʒ ə n aː j e k o\t[1]\n', '3650\tजनाएको\tj a n a: e k o\tdʒ ə n aː j e k o\t[1]\n'), ('3651\tचलाएको\tc a l a: y e k o\ttʃ ə l aː j e k o\t[1]\n', '3651\tचलाएको\tc a l a: e k o\ttʃ ə l aː j e k o\t[1]\n'), ('3655\tलगाएको\tl a g a: y e k o\tl ə ɡ aː j e k o\t[1]\n', '3655\tलगाएको\tl a g a: e k o\tl ə ɡ aː j e k o\t[1]\n'), ('3658\tबनाइएको\tb a n a: i y e k o\tb ə n aː i j e k o\t[1]\n', '3658\tबनाइएको\tb a n a: i e k o\tb ə n aː i j e k o\t[1]\n'), ('3660\tबढाएको\tb a Dh a: y e k o\tb ə ɖʱ aː j e k o\t[1]\n', '3660\tबढाएको\tb a Dh a: e k o\tb ə ɖʱ aː j e k o\t[1]\n'), ('3661\tहडपिएको\th a D a p i y e k o\tɦ ə ɖ ə p i j e k o\t[1][1]\n', '3661\tहडपिएको\th a D a p i e k o\tɦ ə ɖ ə p i j e k o\t[1][1]\n'), ('3662\tबनाएको\tb a n a: y e k o\tb ə n aː j e k o\t[1]\n', '3662\tबनाएको\tb a n a: e k o\tb ə n aː j e k o\t[1]\n'), ('3663\tबताएको\tb a t a: y e k o\tb ə t̪ aː j e k o\t[1]\n', '3663\tबताएको\tb a t a: e k o\tb ə t̪ aː j e k o\t[1]\n')]

GOLD_APPENDED_20261205 = (
    "3686\tबिजनेस\tb i j n e s\tb i dʒ n e s\t[0][0]\n"
    "3687\tब्रेनवास\tb r e n w a: s\tb r e n w aː s\t[0][0]\n"
    "3688\tवारेन\tw a: r e n\tw aː r e n\t[0]\n"
    "3689\tगृहकार्य\tg ri h a k a: r y a\tɡ ri ɦ ə k aː r j ə\t[1][1]\n"
    "3690\tव्यवसायिक\tb y a b a s a: y i k\tb j ə b ə s aː j i k\t[1][1][0]\n"
)

# 2026-12-06: append-only owner-ruled Gold promotion (gold_owner_20261206).
GOLD_APPENDED_20261206 = (
    "3691\tतर्ज\tt a r j\tt̪ ə r dʒ\t[1][0]\n"
    "3692\tबाइकर्ज\tb a: i k a r j\tb aː i k ə r dʒ\t[1][0]\n"
    "3693\tमेघाहर्ज\tm e gh a: h a r j\tm e ɡʱ aː ɦ ə r dʒ\t[1][0]\n"
    "3694\tभोल्ज\tbh o l j\tbʱ o l dʒ\t[0]\n"
    "3695\tवाल्ट्ज\tw a: l T j\tw aː l ʈ dʒ\t[0]\n"
    "3696\tगद्दीनशीन\tg a d d i n a s i n\tɡ ə d̪ d̪ i n ə s i n\t[1][1][0]\n"
)

GOLD_APPENDED_20261209 = (
    "3697	एक्सयुज	e k s y u j	e k s j u dʒ	\n"
    "3698	दस्ताबेजपूर्ण	d a s t a: b e j p u r N a	d̪ ə s t̪ aː b e dʒ p u r ɳ ə	\n"
    "3699	कार्यभारसहितको	k a: r y a bh a: r s a h i t k o	k aː r j ə bʱ aː r s ə ɦ i t̪ k o	\n"
    "3700	पाखेर	p a: k e r a	p aː k e r ə	\n"
    "3701	एक्सचेन्ज	e k s c e n j	e k s tʃ e n dʒ	\n"
    "3702	एन्टिअक्सिडेन्टयुक्त	e n T i a k s i D e n T y u k t a	e n ʈ i ə k s i ɖ e n ʈ j u k t̪ ə	\n"
    "3703	क्युआरकोर्ड	k y u a: r k o r D	k j u aː r k o r ɖ	\n"
    "3704	सिक्सयार्ड	s i k s y a: r D	s i k s j aː r ɖ	\n"
    "3705	इन्टर्नसीपलाई	i n T a r n s i p l a: i	i n ʈ ə r n s i p l aː i	\n"
    "3706	बेडवालको	b e D w a: l k o	b e ɖ w aː l k o	\n"
    "3707	सिलिङबराबरको	s i l i ng b a r a: b a r k o	s i l i ŋ b ə r aː b ə r k o	\n"
    "3708	नेपालगन्जी	n e p a: l g a n j i	n e p aː l ɡ ə n dʒ i	\n"
    "3709	नेटवर्किङसम्बन्धी	n e T w a r k i ng s a m b a n dh i	n e ʈ w ə r k i ŋ s ə m b ə n d̪ʱ i	\n"
    "3710	राजनैतिकरुपमा	r a: j n ai t i k r u p m a:	r aː dʒ n aɪ t̪ i k r u p m aː	\n"
    "3711	त्यसकोलागी	t y a s k o l a: g i	t̪ j ə s k o l aː ɡ i	\n"
    "3712	त्यसकाबिरुद्ध	t y a s k a: b i r u d dh a	t̪ j ə s k aː b i r u d̪ d̪ʱ ə	\n"
)

# 2026-12-10 owner corrections (second batch): seven weekday व-spellings read
# as बार (सोमवार = sombar), राष्ट्रविरुद्ध keeps राष्ट्र's junction /a/, the
# लर्खराउँदै stem keeps its /a/, and मेगासफ्ट keeps the /a/ of स in "-soft".
GOLD_APPENDED_20261210C = (
    "3713	सोमवार	s o m b a: r	s o m b aː r	\n"
    "3714	मंगलवार	m a ng g a l b a: r	m ə ŋ ɡ ə l b aː r	\n"
    "3715	बुधवार	b u dh a b a: r	b u d̪ʱ ə b aː r	\n"
    "3716	बिहीवार	b i h i b a: r	b i ɦ i b aː r	\n"
    "3717	शुक्रवार	s u k r a b a: r	s u k r ə b aː r	\n"
    "3718	शनिवार	s a n i b a: r	s ə n i b aː r	\n"
    "3719	आइतवार	a: i t a b a: r	aː i t̪ ə b aː r	\n"
    "3720	राष्ट्रविरुद्ध	r a: s T r a b i r u d dh a	r aː s ʈ r ə b i r u d̪ d̪ʱ ə	\n"
    "3721	लर्खराउँदै	l a r kh a r a: u~ d ai	l ə r kʰ ə r aː ũ d̪ aɪ	\n"
    "3722	मेगासफ्ट	m e g a: s a ph T	m e ɡ aː s ə pʰ ʈ	\n"
)

# 2026-12-06 owner क्ष ruling: only क्षा keeps the क coda; every other
# क्ष drops it. Rewrites the pre-ruling HEAD rows (no-op after commit).
KSH_OWNER_20261206_AMENDMENTS = (
    ('5\tअध्यक्ष\ta dh y a k ch y a\tə d̪ʱ j ə k tʃʰ j ə\t[1][1]\n',
     '5\tअध्यक्ष\ta dh y a ch y a\tə d̪ʱ j ə tʃʰ j ə\t[1][1]\n'),
    ('149\tकटाक्ष\tk a T a: k ch y a\tk ə ʈ aː k tʃʰ j ə\t[1][1]\n',
     '149\tकटाक्ष\tk a T a: ch y a\tk ə ʈ aː tʃʰ j ə\t[1][1]\n'),
    ('395\tतक्षण\tt a k ch y a N\tt̪ ə k tʃʰ j ə ɳ\t[1][1][0]\n',
     '395\tतक्षण\tt a ch y a N\tt̪ ə tʃʰ j ə ɳ\t[1][1][0]\n'),
    ('432\tदक्ष\td a k ch y a\td̪ ə k tʃʰ j ə\t[1][1]\n',
     '432\tदक्ष\td a ch y a\td̪ ə tʃʰ j ə\t[1][1]\n'),
    ('509\tनिरपेक्ष\tn i r a p e k ch y a\tn i r ə p e k tʃʰ j ə\t[1][1]\n',
     '509\tनिरपेक्ष\tn i r a p e ch y a\tn i r ə p e tʃʰ j ə\t[1][1]\n'),
    ('510\tनिरीक्षक\tn i r i k ch y a k\tn i r i k tʃʰ j ə k\t[1][0]\n',
     '510\tनिरीक्षक\tn i r i ch y a k\tn i r i tʃʰ j ə k\t[1][0]\n'),
    ('511\tनिरीक्षण\tn i r i k ch y a N\tn i r i k tʃʰ j ə ɳ\t[1][0]\n',
     '511\tनिरीक्षण\tn i r i ch y a N\tn i r i tʃʰ j ə ɳ\t[1][0]\n'),
    ('521\tनिष्पक्ष\tn i s p a k ch y a\tn i s p ə k tʃʰ j ə\t[1][1]\n',
     '521\tनिष्पक्ष\tn i s p a ch y a\tn i s p ə tʃʰ j ə\t[1][1]\n'),
    ('535\tपक्ष\tp a k ch y a\tp ə k tʃʰ j ə\t[1][1]\n',
     '535\tपक्ष\tp a ch y a\tp ə tʃʰ j ə\t[1][1]\n'),
    ('553\tपरिप्रेक्ष्य\tp a r i p r e k ch y a\tp ə r i p r e k tʃʰ j ə\t[1][0]\n',
     '553\tपरिप्रेक्ष्य\tp a r i p r e ch y a\tp ə r i p r e tʃʰ j ə\t[1][0]\n'),
    ('558\tपरीक्षण\tp a r i k ch y a N\tp ə r i k tʃʰ j ə ɳ\t[1][1][0]\n',
     '558\tपरीक्षण\tp a r i ch y a N\tp ə r i tʃʰ j ə ɳ\t[1][1][0]\n'),
    ('559\tपरोक्ष\tp a r o k ch y a\tp ə r o k tʃʰ j ə\t[1][1]\n',
     '559\tपरोक्ष\tp a r o ch y a\tp ə r o tʃʰ j ə\t[1][1]\n'),
    ('604\tप्रत्यक्ष\tp r a t y a k ch y a\tp r ə t̪ j ə k tʃʰ j ə\t[1][1][1]\n',
     '604\tप्रत्यक्ष\tp r a t y a ch y a\tp r ə t̪ j ə tʃʰ j ə\t[1][1][1]\n'),
    ('746\tमोक्ष\tm o k ch y a\tm o k tʃʰ j ə\t[1]\n',
     '746\tमोक्ष\tm o ch y a\tm o tʃʰ j ə\t[1]\n'),
    ('770\tराजवृक्ष\tr a: j b ri k ch y a\tr aː dʒ b ri k tʃʰ j ə\t[0][1]\n',
     '770\tराजवृक्ष\tr a: j b ri ch y a\tr aː dʒ b ri tʃʰ j ə\t[0][1]\n'),
    ('793\tलक्ष्य\tl a k ch y a\tl ə k tʃʰ j ə\t[1][0]\n',
     '793\tलक्ष्य\tl a ch y a\tl ə tʃʰ j ə\t[1][0]\n'),
    ('884\tशिक्षक\ts i k ch y a k\ts i k tʃʰ j ə k\t[1][0]\n',
     '884\tशिक्षक\ts i ch y a k\ts i tʃʰ j ə k\t[1][0]\n'),
    ('903\tसक्षमता\ts a k ch y a m t a:\ts ə k tʃʰ j ə m t̪ aː\t[1][1][0]\n',
     '903\tसक्षमता\ts a ch y a m t a:\ts ə tʃʰ j ə m t̪ aː\t[1][1][0]\n'),
    ('1253\tसमीक्षक\ts a m i k ch y a k\ts ə m i k tʃʰ j ə k\t[1][1][0]\n',
     '1253\tसमीक्षक\ts a m i ch y a k\ts ə m i tʃʰ j ə k\t[1][1][0]\n'),
    ('1254\tपरीक्षक\tp a r i k ch y a k\tp ə r i k tʃʰ j ə k\t[1][1][0]\n',
     '1254\tपरीक्षक\tp a r i ch y a k\tp ə r i tʃʰ j ə k\t[1][1][0]\n'),
    ('1255\tपर्यवेक्षक\tp a r y a b e k ch y a k\tp ə r j ə b e k tʃʰ j ə k\t[1][1][1][0]\n',
     '1255\tपर्यवेक्षक\tp a r y a b e ch y a k\tp ə r j ə b e tʃʰ j ə k\t[1][1][1][0]\n'),
    ('1256\tउपाध्यक्ष\tu p a: dh y a k ch y a\tu p aː d̪ʱ j ə k tʃʰ j ə\t[1][1]\n',
     '1256\tउपाध्यक्ष\tu p a: dh y a ch y a\tu p aː d̪ʱ j ə tʃʰ j ə\t[1][1]\n'),
    ('1442\tअन्तरिक्ष\ta n t a r i k ch y a\tə n t̪ ə r i k tʃʰ j ə\t[1][1]\n',
     '1442\tअन्तरिक्ष\ta n t a r i ch y a\tə n t̪ ə r i tʃʰ j ə\t[1][1]\n'),
    ('1549\tसंरक्षण\ts a m r a k ch y a N\ts ə m r ə k tʃʰ j ə ɳ\t[1][1][1][0]\n',
     '1549\tसंरक्षण\ts a m r a ch y a N\ts ə m r ə tʃʰ j ə ɳ\t[1][1][1][0]\n'),
    ('1578\tदक्षिणपूर्वी\td a k ch i N p u r b i\td̪ ə k tʃʰ i ɳ p u r b i\t[1][0]\n',
     '1578\tदक्षिणपूर्वी\td a ch i N p u r b i\td̪ ə tʃʰ i ɳ p u r b i\t[1][0]\n'),
    ('1822\tकक्ष\tk a k ch y a\tk ə k tʃʰ j ə\t[1][1]\n',
     '1822\tकक्ष\tk a ch y a\tk ə tʃʰ j ə\t[1][1]\n'),
    ('2175\tदक्षिण\td a k ch i N\td̪ ə k tʃʰ i ɳ\t[1][0]\n',
     '2175\tदक्षिण\td a ch i N\td̪ ə tʃʰ i ɳ\t[1][0]\n'),
    ('2269\tनिक्षेप\tn i k ch e p\tn i k tʃʰ e p\t[0]\n',
     '2269\tनिक्षेप\tn i ch e p\tn i tʃʰ e p\t[0]\n'),
    ('2310\tपक्षतः\tp a k ch y a t a\tp ə k tʃʰ j ə t̪ ə\t[1][1][1]\n',
     '2310\tपक्षतः\tp a ch y a t a\tp ə tʃʰ j ə t̪ ə\t[1][1][1]\n'),
    ('2651\tमहानिरीक्षक\tm a h a: n i r i k ch y a k\tm ə ɦ aː n i r i k tʃʰ j ə k\t[1][1][0]\n',
     '2651\tमहानिरीक्षक\tm a h a: n i r i ch y a k\tm ə ɦ aː n i r i tʃʰ j ə k\t[1][1][0]\n'),
    ('2652\tमहालक्ष्मी\tm a h a: l a k ch m i\tm ə ɦ aː l ə k tʃʰ m i\t[1][1]\n',
     '2652\tमहालक्ष्मी\tm a h a: l a ch m i\tm ə ɦ aː l ə tʃʰ m i\t[1][1]\n'),
    ('2759\tराजपक्ष\tr a: j p a k ch y a\tr aː dʒ p ə k tʃʰ j ə\t[0][1][1]\n',
     '2759\tराजपक्ष\tr a: j p a ch y a\tr aː dʒ p ə tʃʰ j ə\t[0][1][1]\n'),
    ('2787\tलक्षित\tl a k ch i t\tl ə k tʃʰ i t̪\t[1][0]\n',
     '2787\tलक्षित\tl a ch i t\tl ə tʃʰ i t̪\t[1][0]\n'),
    ('2863\tविपक्षी\tb i p a k ch i\tb i p ə k tʃʰ i\t[1]\n',
     '2863\tविपक्षी\tb i p a ch i\tb i p ə tʃʰ i\t[1]\n'),
    ('2916\tशिक्षण\ts i k ch y a N\ts i k tʃʰ j ə ɳ\t[1][0]\n',
     '2916\tशिक्षण\ts i ch y a N\ts i tʃʰ j ə ɳ\t[1][0]\n'),
    ('2925\tशैक्षिक\ts ai k ch i k\ts aɪ k tʃʰ i k\t[0]\n',
     '2925\tशैक्षिक\ts ai ch i k\ts aɪ tʃʰ i k\t[0]\n'),
    ('2943\tसंरक्षक\ts a m r a k ch y a k\ts ə m r ə k tʃʰ j ə k\t[1][1][1][0]\n',
     '2943\tसंरक्षक\ts a m r a ch y a k\ts ə m r ə tʃʰ j ə k\t[1][1][1][0]\n'),
    ('2974\tसक्षम\ts a k ch y a m\ts ə k tʃʰ j ə m\t[1][1][0]\n',
     '2974\tसक्षम\ts a ch y a m\ts ə tʃʰ j ə m\t[1][1][0]\n'),
    ('3056\tसहअध्यक्ष\ts a h a a dh y a k ch y a\ts ə ɦ ə ə d̪ʱ j ə k tʃʰ j ə\t[1][1][1][1]\n',
     '3056\tसहअध्यक्ष\ts a h a a dh y a ch y a\ts ə ɦ ə ə d̪ʱ j ə tʃʰ j ə\t[1][1][1][1]\n'),
    ('3070\tसाक्षरता\ts a: k ch y a r t a:\ts aː k tʃʰ j ə r t̪ aː\t[1][0]\n',
     '3070\tसाक्षरता\ts a: ch y a r t a:\ts aː tʃʰ j ə r t̪ aː\t[1][0]\n'),
    ('3107\tसुरक्षित\ts u r a k ch i t\ts u r ə k tʃʰ i t̪\t[1][0]\n',
     '3107\tसुरक्षित\ts u r a ch i t\ts u r ə tʃʰ i t̪\t[1][0]\n'),
    ('3175\tहस्तक्षेप\th a s t a k ch e p\tɦ ə s t̪ ə k tʃʰ e p\t[1][1][0]\n',
     '3175\tहस्तक्षेप\th a s t a ch e p\tɦ ə s t̪ ə tʃʰ e p\t[1][1][0]\n'),
    ('3176\tहस्ताक्षर\th a s t a: k ch y a r\tɦ ə s t̪ aː k tʃʰ j ə r\t[1][1][0]\n',
     '3176\tहस्ताक्षर\th a s t a: ch y a r\tɦ ə s t̪ aː tʃʰ j ə r\t[1][1][0]\n'),
    ('3257\tशिक्षणबारे\ts i k ch y a N b a: r e\ts i k tʃʰ j ə ɳ b aː r e\t[1][0]\n',
     '3257\tशिक्षणबारे\ts i ch y a N b a: r e\ts i tʃʰ j ə ɳ b aː r e\t[1][0]\n'),
    ('3267\tदक्षता\td a k ch y a t a:\td̪ ə k tʃʰ j ə t̪ aː\t[1][1]\n',
     '3267\tदक्षता\td a ch y a t a:\td̪ ə tʃʰ j ə t̪ aː\t[1][1]\n'),
    ('3378\tवक्ष\tb a k ch y a\tb ə k tʃʰ j ə\t[1][1]\n',
     '3378\tवक्ष\tb a ch y a\tb ə tʃʰ j ə\t[1][1]\n'),
    ('3382\tवक्षस्थल\tb a k ch y a s th a l\tb ə k tʃʰ j ə s t̪ʰ ə l\t[1][1][1][0]\n',
     '3382\tवक्षस्थल\tb a ch y a s th a l\tb ə tʃʰ j ə s t̪ʰ ə l\t[1][1][1][0]\n'),
    ('3389\tविपक्ष\tb i p a k ch y a\tb i p ə k tʃʰ j ə\t[1][1]\n',
     '3389\tविपक्ष\tb i p a ch y a\tb i p ə tʃʰ j ə\t[1][1]\n'),
    ('3493\tविवक्षित\tb i b a k ch i t\tb i b ə k tʃʰ i t̪\t[1][0]\n',
     '3493\tविवक्षित\tb i b a ch i t\tb i b ə tʃʰ i t̪\t[1][0]\n'),
)

def test_gold_evidence_was_not_rewritten():
    """Require the reviewed Gold manifest, not stale upstream substitutions."""
    from tools.gold_manifest_guard import assert_reviewed_gold_unchanged
    assert_reviewed_gold_unchanged()
