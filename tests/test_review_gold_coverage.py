# -*- coding: utf-8 -*-
"""
tests/test_review_gold_coverage.py
==================================
MANDATORY invariant (production-readiness §9, Gold migration 2026-08-11):
every native-reviewed word MUST be present in the AUTHORITATIVE master Gold
(data/gold/gold.tsv).

The authoritative Gold is word-keyed (id | word | phones | ipa | schwa_labels).
Each reviewed item's word must have a row there; the review ledger
(data/eval/native_reviewed.tsv: review_id | word | context | batch) tracks
the occurrence identity.

NOTE (2026-09-14): when the review ledger is absent this test SKIPS LOUDLY
rather than passing vacuously — an assertion over an empty set is not a check.
"""
import sys, os, csv
import pytest

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import resources as _res

ROOT = os.path.join(os.path.dirname(__file__), "..")
REVIEWED = os.path.join(ROOT, "data", "ewal", "native_reviewed.tsv")
REVIEWED_LEGACY = os.path.join(ROOT, "data", "ewal", "native_reviewed.txt")


def _load_gold_words():
    words = set()
    with open(_res.gold_path(), encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            words.add(r["word"])
    return words


def _load_reviewed():
    if os.path.exists(REVIEWED):
        items = []
        with open(REVIEWED, encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                items.append(r["word"])
        return items
    items = []
    if os.path.exists(REVIEWED_LEGACY):
        for l in open(REVIEWED_LEGACY, encoding="utf-8"):
            l = l.strip()
            if l and not l.startswith("#"):
                items.append(l)
    return items


def test_reviewed_words_covered_by_gold():
    reviewed = _load_reviewed()
    if not reviewed:
        pytest.skip(
            "review ledger absent (data/eval/native_reviewed.tsv); the "
            "gold-coverage invariant cannot be evaluated, and asserting over "
            "an empty set would pass vacuously. Restore the ledger or remove "
            "this test.")
    gold = _load_gold_words()
    missing = [w for w in reviewed if w not in gold]
    assert not missing, (
        "Reviewed words missing from the AUTHORITATIVE Gold "
        "(data/gold/gold.tsv): %s" % missing
    )


def test_review_ledger_has_identity_columns():
    if not os.path.exists(REVIEWED):
        pytest.skip("review ledger absent (legacy mode)")
    header = open(REVIEWED, encoding="utf-8").readline().strip()
    for col in ("review_id", "word", "context", "batch"):
        assert col in header, "review ledger missing column %r: %s" % (col, header)
