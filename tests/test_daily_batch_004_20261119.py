# -*- coding: utf-8 -*-
"""Batch 004 pins, updated by the owner review of 2026-11-19.

  * अजय is now ajaya: the -जय family (अजय, विजय, पराजय ...) retains the final
    schwa. The earlier अजय override was removed entirely.
  * जीवनी is now jiwani (w, not b), matching the owner ruling
    जीवन/जिवन = jiwan, जीवनी/जिवनी = jiwani.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_004_owner_rulings():
    assert phones("अजय") == "a j a y a"
    assert phones("जीवनी") == "j i w a n i"
