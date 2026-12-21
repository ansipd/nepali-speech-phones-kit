# -*- coding: utf-8 -*-
"""Regression guard for the weak areas named in the 2026-12-05 review.

Dates, phone numbers, abbreviations, code switching, quantities and colloquial
speech. Only the *objectively correct* behaviours are asserted here; the
conventions that need the owner's ear (digit-9 name, date wording, abbreviation
expansion) live in ``audit/heldout/HELDOUT_AREAS.tsv`` and are scored by
``tools/score_heldout.py``.

The strict xfail at the bottom records a known open question rather than
passing it as correct.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core.text import phonemize_text  # noqa: E402


def phones(text):
    return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(text))


# --- quantities are arithmetic, not convention ---------------------------
QUANTITY = [
    ("१,५००", "e k h a j a: r p a:~ c s a y a"),
    ("१५००", "e k h a j a: r p a:~ c s a y a"),
    ("१०%", "d a s p r a t i s a t"),
    ("१/२", "e k b a: i d u i"),
    ("२.५", "d u i p o i n T p a:~ c"),
    ("२०८२", "d u i h a j a: r b a y a: s i"),
    ("दुई करोड पचास लाख", "d u i k a r o D p a c a: s l a: kh"),
]


@pytest.mark.parametrize("text,expected", QUANTITY)
def test_quantities(text, expected):
    assert phones(text) == expected


# --- code switching / mixed script ---------------------------------------
MIXED = [
    ("facebook मा", "ph e s b u k m a:"),
    ("NEPSE बजार", "n e p s e b a j a: r"),
    ("होइन नि", "h o i n a n i"),
    ("के भन्नु", "k e bh a n n u"),
    ("अँ", "a~"),
    ("उहाँले भन्नुभयो", "u h a:~ l e bh a n n u bh a y o"),
]


@pytest.mark.parametrize("text,expected", MIXED)
def test_mixed_and_colloquial(text, expected):
    assert phones(text) == expected


def test_date_digit_chunks_are_by_design():
    # YYYY/MM/DD: year and month are digit-by-digit, the day is a quantity
    # (owner ruling 2026-09-24, numbers.py::_is_ymd_date). This has no digit 9,
    # so it does not depend on the open digit-9 question.
    assert phones("२०८२/०५/१९") == (
        "d u i s u n y a a: Th d u i s u n y a p a:~ c u n n a: i s")


def test_phone_digit_nine_matches_the_cardinal():
    # Owner ruling 2026-12-05: the digit-by-digit name of 9 is नौ (n au), the
    # same as the cardinal and Gold/Silver. The old नौं (n au~) is retired.
    first_two = phones("९८४१२३४५६७").split()[:2]
    assert first_two == ["n", "au"]
