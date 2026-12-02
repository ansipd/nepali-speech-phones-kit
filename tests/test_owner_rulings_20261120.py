# -*- coding: utf-8 -*-
"""Owner rulings 2026-11-20: the engine is right, the outside list is wrong."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_cituwaa_and_garnucha():
    assert phones("चितुवा") == "c i t u w a:"
    assert phones("गर्नुछ") == "g a r n u ch a"
    assert phones("गुन्जने") == "g u n j a n e"
    assert phones("गोलबन्द") == "g o l b a n d a"
