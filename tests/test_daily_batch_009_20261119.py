# -*- coding: utf-8 -*-
"""Batch 009: proposed दिलाउन fix was REJECTED (same -ाउन family as batch 008).

Gold keeps the final schwa on every -ाउन row; the outside list is inconsistent.
The engine's reading is kept.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_009_dilaun_unchanged():
    assert phones("दिलाउन") == "d i l a: u n a"
