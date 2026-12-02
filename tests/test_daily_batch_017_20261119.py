# -*- coding: utf-8 -*-
"""Batch 017 pin: गोल्डेन (Golden) has no final schwa."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_017_golden():
    assert phones("गोल्डेन") == "g o l D e n"
