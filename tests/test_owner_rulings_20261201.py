# -*- coding: utf-8 -*-
"""Owner ruling 2026-12-06 (late): ONLY क्षा retains the क coda.

Every other क्ष is just ch (chhy where the glide surfaces). क्षा keeps
k ch y a: (कक्षा -> k a k ch y a:, सुरक्षा -> s u r a k ch y a:), while
all other forms drop the क (पक्ष -> p a ch y a, दक्षिण -> d a ch i N,
लक्ष्मी -> l a ch m i, अध्यक्ष -> a dh y a ch y a). This supersedes the
2026-12-02 medial-coda refinement.
"""
import pytest

from nspc.core.text import phonemize_text


def _p(word):
    return " ".join(t["phones"] for t in phonemize_text(word))


@pytest.mark.parametrize("word,expected", [
    # word-initial: no क coda, no glide
    ("क्षेत्र", "ch e t r a"),
    ("क्षेम", "ch e m"),
    ("क्षार", "k ch y a: r"),
    ("क्षिप्र", "ch i p r a"),
    ("क्षोभ", "ch o bh"),
    # medial: क coda kept, glide dropped
    ("कक्षा", "k a k ch y a:"),
    ("शिक्षा", "s i k ch y a:"),
    ("प्रतीक्षा", "p r a t i k ch y a:"),
    ("सुरक्षा", "s u r a k ch y a:"),
    ("रक्षा", "r a k ch y a:"),
    ("दक्षिण", "d a ch i N"),
    ("लक्षित", "l a ch i t"),
    ("हस्तक्षेप", "h a s t a ch e p"),
    ("निक्षेप", "n i ch e p"),
    ("साक्षात्कार", "s a: k ch y a: t k a: r"),
])
def test_ksh_plus_matra_drops_the_glide(word, expected):
    assert _p(word) == expected


@pytest.mark.parametrize("word,expected", [
    # no matra directly after क्ष -> ch reading (glide only in open chya)
    ("क्षमा", "ch y a m a:"),
    ("पक्ष", "p a ch y a"),
    ("लक्ष्य", "l a ch y a"),
    ("लक्ष्मी", "l a ch m i"),
    ("अध्यक्ष", "a dh y a ch y a"),
    ("क्षत्री", "ch y a t r i"),
])
def test_ksh_without_matra_keeps_the_glide(word, expected):
    assert _p(word) == expected
