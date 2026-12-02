# -*- coding: utf-8 -*-
"""Batch 022 pin: वटै = waṭai (w, consistent with Gold वटा = waṭā)."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_022_vatai():
    assert phones("वटै") == "w a T ai"
