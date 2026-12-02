# -*- coding: utf-8 -*-
"""Batch 001 pins: the two words initially judged WRONG were both protected.

The gate caught that neither should have been changed:
  * खोज is a pinned generic root — isolated khoja, contextual khoj
    (tests/test_clr_adversarial.py). The outside list reads the contextual form.
  * विषय has an explicit owner ruling: its /a/ survives every suffixed form,
    including विषयमा (tests/test_dative_spelling_20261109.py).
Both were left unchanged. This test now guards that decision.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_001_rejected_fixes_stay_unchanged():
    assert phones("खोज") == "kh o j a"
    assert phones("विषयमा") == "b i s a y a m a:"
    assert phones("विषय") == "b i s a y a"


def test_batch_001_contextual_khoj_still_works():
    recs = T.phonemize_text("खोज सकियो")
    assert " ".join(p for r in recs for p in r["phones"].split()) == "kh o j s a k i y o"
