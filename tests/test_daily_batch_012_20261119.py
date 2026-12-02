# -*- coding: utf-8 -*-
"""Batch 012 pin: खतिवडा = खति + वडा → khatiwāḍā (the medial व keeps wa)."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_012_khatiwada():
    assert phones("खतिवडा") == "k h a t i w a D a:"
    assert phones("वडा") == "w a D a:"
