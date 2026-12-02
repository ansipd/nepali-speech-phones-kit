# -*- coding: utf-8 -*-
"""Owner ruling 2026-12-01: क्ष + matra is ch (no glide), engine wide.

Owner ruling 2026-12-02: the 2026-12-01 matra-class generalisation was
REVERTED. cha and chya are different pronunciations. The glide is restored:
word-initial क्ष + matra -> ch y + vowel (क्षेत्र -> ch y e t r a); medial
क्ष + matra keeps the क coda -> k ch y + vowel (कक्षा -> k a k ch y a:,
प्रतीक्षा -> p r a t i k ch y a:). क्ष followed by a consonant or by ्
(क्ष्म, क्ष्य) is unchanged.
"""
import pytest

from nspc.core.text import phonemize_text


def _p(word):
    return " ".join(t["phones"] for t in phonemize_text(word))


@pytest.mark.parametrize("word,expected", [
    # word-initial: no क coda, no glide
    ("क्षेत्र", "ch e t r a"),
    ("क्षेम", "ch e m"),
    ("क्षार", "ch y a: r"),
    ("क्षिप्र", "ch i p r a"),
    ("क्षोभ", "ch o bh"),
    # medial: क coda kept, glide dropped
    ("कक्षा", "k a k ch y a:"),
    ("शिक्षा", "s i k ch y a:"),
    ("प्रतीक्षा", "p r a t i k ch y a:"),
    ("सुरक्षा", "s u r a k ch y a:"),
    ("रक्षा", "r a k ch y a:"),
    ("दक्षिण", "d a k ch i N"),
    ("लक्षित", "l a k ch i t"),
    ("हस्तक्षेप", "h a s t a k ch e p"),
    ("निक्षेप", "n i k ch e p"),
    ("साक्षात्कार", "s a: k ch y a: t k a: r"),
])
def test_ksh_plus_matra_drops_the_glide(word, expected):
    assert _p(word) == expected


@pytest.mark.parametrize("word,expected", [
    # no matra directly after क्ष -> charter's ch y reading is unchanged
    ("क्षमा", "ch y a m a:"),
    ("पक्ष", "p a k ch y a"),
    ("लक्ष्य", "l a k ch y a"),
    ("लक्ष्मी", "l a k ch m i"),
    ("अध्यक्ष", "a dh y a k ch y a"),
    ("क्षत्री", "ch y a t r i"),
])
def test_ksh_without_matra_keeps_the_glide(word, expected):
    assert _p(word) == expected
