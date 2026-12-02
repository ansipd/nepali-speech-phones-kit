# -*- coding: utf-8 -*-
"""Pins for the owner's second review round (2026-11-19)."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_jiwan_family():
    assert phones("जीवन") == "j i w a n"
    assert phones("जिवन") == "j i w a n"
    assert phones("जीवनी") == "j i w a n i"
    assert phones("जिवनी") == "j i w a n i"


def test_four_unsure_rulings():
    assert phones("बिर्सनुभयो") == "b i r s a n u bh a y o"
    assert phones("परिचयपत्र") == "p a r i c a y a p a t r a"
    assert phones("आवाजको") == "a: w a: j k o"
    assert phones("कांस्य") == "k a:~ s y a"
    assert phones("बेन") == "b e n"
    assert phones("किलोवाट") == "k i l o w a: T"


def test_verified_no_change_needed():
    assert phones("लिङ्देन") == "l i ng d e n"


def test_vada_wide_coverage():
    for w in ("वडा", "वडाकाजी", "वडाध्यक्ष", "वडास्तरीय", "वडानम्बर",
              "वडास्तरसम्म", "वडाध्यक्षसहित", "पूर्ववडाध्यक्ष", "भोटेवडार",
              "छवडा", "हावडा", "खतिवडा", "खतिवडाले"):
        assert "w a D" in phones(w), (w, phones(w))


def test_vata_suffix_schwa():
    for w in ("वटा", "तीसवटा", "सत्रवटा", "नौवटा", "दसवटा", "तेह्रवटा",
              "बाह्रवटा", "सोह्रवटा", "धेरैवटा", "कतिवटा", "वटै"):
        assert "w a T" in phones(w), (w, phones(w))
