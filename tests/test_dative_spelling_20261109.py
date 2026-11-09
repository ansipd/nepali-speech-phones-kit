# -*- coding: utf-8 -*-
"""Owner ruling 2026-11-09 — लाइ is an incorrect spelling of लाई.

Owner's words: "person names doesn't retain last schwa esp for above cases
and my experience says almost most nouns doesnt retain last schwa .... so
becaomes balenlai .... birodlai .... and sapkotalai .... लाइ is incorrect
spelling of लाई". The romanisation was explicitly TENTATIVE ("not excat
engines phones"), so the target for each word is the LIVE reading of its
attested -लाई spelling, not a hand-built phone string.

Mechanism: PER-WORD governed lexicon pins. Two systemic alternatives were
measured and REJECTED:

* A blanket `लाइ -> लाई` spelling alias: 8 corpus words have a LONG spelling
  that reads with MORE schwas (विषयलाई = b i s a y a l a: i while
  विषयलाइ = b i s a y l a: i), and the alias would also split लाइ-stem
  loans (फ्लाइ, सप्लाइ, लाइन, लाइफ, लाइसेन्स, अनलाइन).
* A blanket "nouns drop final schwa" rule: 814 of 3,684 Gold rows end in /a/
  (mostly tatsama/Sanskrit). Gold is evidence and may not be rewritten.

Scope: 13 attested words where the two spellings differ by ONE stray
junction /a/ only. Seven words where they diverge INSIDE THE HOST are HELD —
that needs a separate verdict about the host's own schwa, not this one.
"""
import io
import os
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")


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
# 2. All 13 ruled words; target == live reading of the long spelling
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
    long_form = word[:-3] + "\u0932\u093e\u0908"     # replace लाइ with लाई
    assert _phones(long_form) == expected


# ---------------------------------------------------------------------------
# 3. Frozen evidence: Gold, long spellings, लाइ-stem loans, held words
# ---------------------------------------------------------------------------
def test_gold_file_is_byte_identical_to_committed_evidence():
    with io.open(GOLD, "rb") as fh:
        live = fh.read()
    out = subprocess.run(["git", "show", "HEAD:data/gold/gold.tsv"],
                         cwd=ROOT, capture_output=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert live == out.stdout, "Gold is evidence: it may not be rewritten"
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
    ("एनलाइ", "e n l a: i"),
    ("खर्चलाइ", "kh a r c l a: i"),
    ("राजदूतलाइ", "r a: j a d u t a l a: i"),
    ("राजसंस्थालाइ", "r a: j a s a m s th a: l a: i"),
    ("विषयलाइ", "b i s a y l a: i"),
    ("व्यवसायलाइ", "b y a b s a: y a l a: i"),
    ("सुरुङमार्गलाइ", "s u r u ng a m a: r g l a: i"),
])
def test_host_divergence_words_are_held(word, expected):
    """These diverge INSIDE THE HOST, not at the dative join. No verdict yet."""
    assert _phones(word) == expected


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
])
def test_stems_and_long_datives_are_untouched(word, expected):
    assert _phones(word) == expected


def test_no_systemic_lai_alias_was_added():
    """Guard against 'simplifying' this into a blanket spelling rule."""
    from nspc.core import rules
    assert "\u0932\u093e\u0907" not in rules._POSTPOS_SET
    assert "\u0932\u093e\u0908" in rules._POSTPOS_SET


# ---------------------------------------------------------------------------
# 4. Governed-row integrity
# ---------------------------------------------------------------------------
def test_lexicon_shape_and_ruling_provenance():
    rows = _lex_rows()
    assert len(rows) == 9683, len(rows)
    assert all(len(r) == 12 for r in rows)
    words = [r[0] for r in rows]
    assert len(set(words)) == len(words), "duplicate governed word"
    assert sum(1 for r in rows if r[4] == "is_loanword") == 5579
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        assert "\r\n" not in fh.read(), "CRLF injects \\r into column 12"

    new = [r for r in rows if r[5] == "owner_ear_20261109"]
    assert len(new) == 13
    assert {r[0] for r in new} == {w for w, _ in RULED}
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
