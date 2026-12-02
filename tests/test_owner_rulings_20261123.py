# -*- coding: utf-8 -*-
"""Owner rulings 2026-11-23: four words are engine-correct.

ह्वाइटहाउस is two English loan words (ह्वाइट + हाउस = white + house);
noted as a useful pattern for future English-loanword detection.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T

EXPECTED = {
    "हितकर": "h i t k a r",
    "हिमालहरूमा": "h i m a: l h a r u m a:",
    "हृदयराज": "h ri d a y a r a: j",
    "ह्वाइटहाउस": "h w a: i T h a: u s",
}


def test_owner_rulings():
    for word, expected in EXPECTED.items():
        got = " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())
        assert got == expected, "%s: got %r expected %r" % (word, got, expected)
