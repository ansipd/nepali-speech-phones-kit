# -*- coding: utf-8 -*-
"""Batch 013 pin: ब्राउन (Brown) has no final schwa."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_013_brown():
    assert phones("ब्राउन") == "b r a: u n"
