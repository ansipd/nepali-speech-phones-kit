# -*- coding: utf-8 -*-
"""Batch 001 pins: the two words initially judged WRONG were both protected.

The gate caught that neither should have been changed in that batch:
  * खोज was a pinned generic root — isolated khoja at the time. The owner
    reversed that default on 2026-12-05 (isolated खोज = kh o j, the noun);
    the contextual imperative reading is still khoja and is guarded by
    tests/test_clr_adversarial.py.
  * विषय has an explicit owner ruling: its /a/ survives every suffixed form,
    including विषयमा (tests/test_dative_spelling_20261109.py).
Both batch-001 rejections stand; only the later owner ruling moved खोज.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_001_rejected_fixes_stay_unchanged():
    # OWNER RULING 2026-12-05: the isolated noun खोज is kh o j (was khoja).
    assert phones("खोज") == "kh o j"
    assert phones("विषयमा") == "b i s a y a m a:"
    assert phones("विषय") == "b i s a y a"


def test_batch_001_contextual_khoj_still_works():
    recs = T.phonemize_text("खोज सकियो")
    assert " ".join(p for r in recs for p in r["phones"].split()) == "kh o j s a k i y o"
