# -*- coding: utf-8 -*-
"""Pins for the owner review of 2026-11-19 (batch 14 preparation)."""
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_w_schwa_family():
    assert phones("जिवनी") == "j i w a n i"
    assert phones("जिवन") == "j i w a n"


def test_owner_unsure_rulings():
    assert phones("दुर्व्यवहार") == "d u r b y a b a h a: r"
    assert phones("नवनियुक्त") == "n a b a n i y u k t a"
    assert phones("परमादेश") == "p a r a m a: d e s"
    assert phones("राजस्थान") == "r a: j a s th a: n"
    assert phones("लेनदेन") == "l e n d e n"
    assert phones("जेन") == "j e n"
    assert phones("ब्रेन") == "b r e n"


def test_already_correct_rulings():
    assert phones("राय") == "r a: y a"
    assert phones("शिक्षा") == "s i k ch y a:"
    assert phones("म्हः") == "m h a"
    assert phones("खतिवडा") == "k h a t i w a D a:"


def test_no_ajay_override_row():
    lex = io.open(os.path.join(os.path.dirname(__file__), "..", "nspc", "data",
                               "verified_lexicon.tsv"), encoding="utf-8")
    assert not any(ln.startswith("अजय\t") for ln in lex)
