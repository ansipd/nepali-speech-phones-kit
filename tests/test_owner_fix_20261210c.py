# -*- coding: utf-8 -*-
"""Owner corrections 2026-12-10 (second batch).

Covers the five engine/data corrections ruled by the owner:
  1. मेगासफ्ट keeps the inherent /a/ of the स in the English "-soft" coda.
  2. राष्ट्रविरुद्ध keeps राष्ट्र's junction /a/ (the -ई spelling is not the
     canonical word and is deliberately untouched).
  3. सोमवार (and the other weekday वार spellings) read as बार -> sombar.
  4. phonemize_word expands numerals (१४औँ = c au dh a au~), not just the
     sentence pipeline.
  5. लर्खराउँदै keeps the stem's /a/ (l a r kh a r a: u~ d ai) via the lexicon.

The 10 rows are also pinned in the authoritative Gold (see gold.tsv) and the
Gold row count ratchet (3,711 -> 3,721).
"""
import io
import os

import pytest

from nspc.core.text import phonemize_text, phonemize_word

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")


def phones(word):
    return " ".join(phonemize_word(word)["phones"].split())


@pytest.mark.parametrize("word,expected", [
    ("मेगासफ्ट", "m e g a: s a ph T"),
    ("राष्ट्रविरुद्ध", "r a: s T r a b i r u d dh a"),
    ("लर्खराउँदै", "l a r kh a r a: u~ d ai"),
    ("सोमवार", "s o m b a: r"),
    ("मंगलवार", "m a ng g a l b a: r"),
    ("बुधवार", "b u dh a b a: r"),
    ("बिहीवार", "b i h i b a: r"),
    ("शुक्रवार", "s u k r a b a: r"),
    ("शनिवार", "s a n i b a: r"),
    ("आइतवार", "a: i t a b a: r"),
])
def test_owner_readings(word, expected):
    assert phones(word) == expected


@pytest.mark.parametrize("word", ["उम्मेदवार", "सिंहदरवार", "दरवार"])
def test_non_weekday_va_untouched(word):
    # Only the weekday suffix folds; other वार words keep their /w/ (or their
    # own lexical reading) and must not be rewritten to बार.
    assert "b a: r" not in phones(word)


def test_weekday_inflection_follows_bare_form():
    # सोमवारमा must agree with सोमबारमा (same canonical word after the fold).
    assert phones("सोमवारमा") == phones("सोमबारमा")
    assert phones("शनिवारको") == phones("शनिबारको")


def test_soft_coda_only_at_word_final_saft():
    # True s+f clusters are unaffected (ट्रान्सफर), and a bare सफ्ट is unchanged.
    assert phones("सफ्ट") == "s a ph T"
    assert phones("ट्रान्सफर") == "T r a: n s ph a r"


def test_numeral_word_path():
    assert phones("१४औँ") == "c au dh a au~"
    assert phones("१४औं") == "c au dh a au~"
    # The sentence pipeline must agree with the single-word path.
    text = " ".join(o["phones"] for o in phonemize_text("१४औँ पटक"))
    assert text.startswith("c au dh a au~")


def test_gold_rows_present_and_consistent():
    want = {
        "सोमवार", "मंगलवार", "बुधवार", "बिहीवार", "शुक्रवार", "शनिवार",
        "आइतवार", "राष्ट्रविरुद्ध", "लर्खराउँदै", "मेगासफ्ट",
    }
    rows = {}
    for ln in io.open(GOLD, encoding="utf-8-sig"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3 and q[0].isdigit():
            rows[q[1]] = q[2].strip()
    assert want <= set(rows)
    for w in want:
        assert rows[w] == phones(w), w
