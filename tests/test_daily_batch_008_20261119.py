# -*- coding: utf-8 -*-
"""Batch 008: proposed जुटाउन fix was REJECTED after the gate.

The outside list drops the final schwa on most -ाउन words, but the project's
own Gold keeps it on all 23 -ाउन rows (e.g. गराउन = g a r a: u n a) and the
daily-Gold set pins लगाउन = l a g a: u n a. The outside list is inconsistent
on this family, so the engine's reading is kept.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_008_jutaun_unchanged():
    assert phones("जुटाउन") == "j u T a: u n a"
