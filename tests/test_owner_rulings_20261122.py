# -*- coding: utf-8 -*-
"""Owner rulings 2026-11-22: 13 Group-1 UNSURE words corrected."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T

EXPECTED = {
    "जीवनकथा": "j i w a n k a th a:",
    "नवनिर्माण": "n a b a n i r m a: N",
    "परमात्मा": "p a r a m a: t m a:",
    "परमानन्द": "p a r a m a: n a n d a",
    "नफर्कने": "n a ph a r k a n e",
    "नआई": "n a a: i",
    "नलगाउने": "n a l a g a: u n e",
    "ठिङ्ग": "Th i ng g a",
    "जेहेनदार": "j e h e n d a: r",
    "ट्रयाकसुट": "T r y a: k s u T",
    "ताररहित": "t a: r a r a h i t",
    "दुलही": "d u l a h i",
    "नाचको": "n a: c k o",
}


def test_group1_owner_rulings():
    for word, expected in EXPECTED.items():
        got = " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())
        assert got == expected, "%s: got %r expected %r" % (word, got, expected)
