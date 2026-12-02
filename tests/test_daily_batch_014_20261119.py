# -*- coding: utf-8 -*-
"""Batch 014 pin: लिङ्देन has no final schwa (liṅden)."""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import text as T


def phones(word):
    return " ".join(p for r in T.phonemize_text(word) for p in r["phones"].split())


def test_batch_014_lingden():
    assert phones("लिङ्देन") == "l i ng d e n"
