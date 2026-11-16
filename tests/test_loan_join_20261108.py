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
    # authority) = 9689. All are native words, so is_loanword stays 5579.
    # + 8 autonomous v4 cycle-1 spelling-variant rows (2026-11-12) = 9697,
    # + 31 cycle-2 + 6 cycle-3 spelling-variant rows = 9734 (2026-11-16).
    # All are tagged lexical_pronunciation, so is_loanword stays 5579.
    assert len(rows) == 9734, len(rows)
    assert all(len(r) == 12 for r in rows)
    words = [r[0] for r in rows]
    assert len(set(words)) == len(words), "duplicate lexicon word rows"
    assert sum(1 for r in rows if r[4] == "is_loanword") == 5579
    # Lexicon-wide convention: a governed reading ending in /a/ is RETAIN.
    # The 4 attested Nepali tails (-बाट/-तर्फ/-मार्फ) on loan stems are the
    # only new rows in that class; marking them DELETE trips the Kala
    # trailing-schwa invariant even though the /a/ is legitimate.
    bad = [r[0] for r in rows if r[1].endswith(" a") and r[7] != "TRUE"]
    assert not bad, ("final-/a/ reading marked DELETE", bad)
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        assert "\r\n" not in fh.read(), "CRLF would inject \\r in col 12"


def test_gold_evidence_was_not_rewritten():
    """Gold is absolute: this ruling must not have touched any Gold line."""
    import subprocess
    out = subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "--", "data/gold/gold.tsv"],
        cwd=ROOT, capture_output=True, timeout=60)
    assert out.returncode == 0, "Gold was modified"
