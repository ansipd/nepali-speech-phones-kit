# -*- coding: utf-8 -*-
"""Batch 006 pin: बोनस is spoken with the schwa before s (bonas)."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_006_bonas():
    assert phones("बोनस") == "b o n a s"
