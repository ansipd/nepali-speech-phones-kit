# -*- coding: utf-8 -*-
"""Silver (Google Gold.tsv) alignment guards (2026-12-05).

Owner ruling: keep Silver mapped to Gold as the cycle progresses. The
Gold-host pass corrects Silver rows that drift from an attested Gold host,
but must never undo a legitimate R7 consonant-final schwa deletion, never
override a governed lexicon row (the caller enforces that), and never guess
a context-dependent marker tail.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import align_silver as A  # noqa: E402

GOLD = {
    "अगस्ट": "a g a s T",     # host deleted its final a
    "विषय": "b i s a y a",    # glide-final host keeps the a
    "अब": "a b a",            # consonant-final host keeps it standalone
}
TAIL = {"को": "k o", "मा": "m a:", "देखि": "d e kh i"}


def test_spurious_final_a_is_removed():
    assert A._gold_host_fix(
        "अगस्टमा", "a g a s T a m a:", GOLD, TAIL) == "a g a s T m a:"


def test_consonant_final_r7_drop_is_preserved():
    assert A._gold_host_fix(
        "अबदेखि", "a b d e kh i", GOLD, TAIL) is None


def test_glide_final_retention_is_corrected():
    # Gold स्वास्थ्यमा / विश्वविद्यालयको prove य-final hosts keep the a.
    assert A._gold_host_fix(
        "विषयमा", "b i s a y m a:", GOLD, TAIL) == "b i s a y a m a:"


def test_non_gold_host_is_ignored():
    assert A._gold_host_fix(
        "काल्पनिकको", "k a: l p a n i k k o", GOLD, TAIL) is None


def test_context_marker_is_ignored():
    # तिर is not a core marker: its attached tail is context-dependent.
    assert A._gold_host_fix(
        "विषयतिर", "b i s a y t i r", GOLD, {}) is None


def test_gold_silver_overlap_is_exact():
    gold = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"),
                      encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3 and q[0] != "word":
            gold[q[1]] = " ".join(q[2].split())
    silver = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "Google Gold.tsv"),
                      encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and q[0] != "word":
            silver[q[0]] = " ".join(q[1].split())
    # Gold is the authority. Two of the 5 owner-approved rows adopted on
    # 2026-12-05 (ids 3687/3688) deliberately override a drifted Silver row:
    #   ब्रेनवास  Gold b r e n w a: s   Silver b r e n a b a: s
    #   वारेन    Gold w a: r e n       Silver b a: r e n
    # Every other shared word must still agree exactly.
    gold_overrides = {"\u092c\u094d\u0930\u0947\u0928\u0935\u093e\u0938",
                      "\u0935\u093e\u0930\u0947\u0928"}
    bad = [w for w in gold
           if w in silver and gold[w] != silver[w] and w not in gold_overrides]
    assert bad == [], bad[:10]
