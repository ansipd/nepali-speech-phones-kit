# -*- coding: utf-8 -*-
"""Guard the loan-word DETECTOR (queue only — never a pronunciation rule).

Measured 2026-11-07. See D:\\nspc_output\\20261107_loan_schwa_verdict.md and
the module docstring in tools/detect_loanwords.py for the lower-bound caveat:
some Gold words are themselves untagged English loans, so reported precision
understates real precision.
"""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.detect_loanwords import LoanDetector, DEFAULT_THRESHOLD  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Precision-first operating point for the review queue.
PRECISION_THRESHOLD = 14.0

KNOWN_LOANS = (
    "इन्टरनेट", "डिजिटल", "सफ्टबैंक", "अपग्रेड", "इलेक्ट्रोनिक्स",
    "बैंकिङ", "स्मार्टफोन", "कन्टेन्ट", "माइक्रोसाफ्ट",
)
KNOWN_NATIVE = (
    "सम्बन्धी", "राष्ट्रिय", "कार्यालय", "प्रधानमन्त्री", "घर",
    "नेपाल", "गर्ने", "विद्यालय", "अदालत", "कृषि", "अर्को", "सिफारिस",
)


@pytest.fixture(scope="module")
def detector():
    return LoanDetector().fit()


def test_training_evidence_sizes(detector):
    # 5,501 is_loanword rows at the 2026-11-07 measurement, + 5 owner-ear
    # rows from the first ruling, + 11 from the held-out 8-case ruling
    # (9 spelling/pronunciation rows + 2 true भिडिओ compounds) = 5,517,
    # + 62 owner-ruled loan-join rows (2026-11-08) = 5,579.
    # Gold has 3,684 verified words, 3 of them tagged loans -> 3,681 usable
    # negatives (none of the 62 new words is a Gold row).
    # 2026-12-05: +5 Gold rows; बिजनेस is already a loanword positive, so the
    # negative set grows by 4 (3681 -> 3685).
    # 2026-12-06: +6 owner-ruled Gold rows (gold_owner_20261206). None is in the
    # packaged loan-positive set, so all six enter the negative set (3685 ->
    # 3691); five are English loans, joining the documented untagged-loan caveat.
    # 2026-12-09: +16 two-source/owner-ruled Gold rows (gold_admit_20261209).
    # None is in the packaged loan-positive set, so all 16 enter the negative
    # set (3691 -> 3717 after the 2026-12-10 Gold additions).
    # 2026-12-09 (late): row 3701 corrected from corrupt एक्सचेज to canonical
    # एक्सचेन्ज, which IS a packaged loan positive -> negative set 3717 -> 3716
    # (count unchanged at 3,711; the corrupt spelling stays a lexicon override).
    assert len(detector.pos) == 5345
    assert len(detector.neg) == 3716


def test_scores_are_deterministic(detector):
    other = LoanDetector().fit()
    for w in KNOWN_LOANS + KNOWN_NATIVE:
        assert detector.score(w) == other.score(w), w


def test_precision_first_threshold_separates_loans_from_native_words(detector):
    for w in KNOWN_LOANS:
        assert detector.score(w) >= PRECISION_THRESHOLD, (
            "%s missed at the precision-first threshold" % w)
    for w in KNOWN_NATIVE:
        assert detector.score(w) < PRECISION_THRESHOLD, (
            "%s would pollute the owner's review queue" % w)


def test_cross_validated_precision_and_recall_meet_the_measured_floor(detector):
    m = detector.cross_validate(threshold=DEFAULT_THRESHOLD)
    assert m["precision"] >= 0.90, m
    assert m["recall"] >= 0.90, m
    assert m["tp"] > 5000, m
    hi = detector.cross_validate(threshold=PRECISION_THRESHOLD)
    assert hi["precision"] >= m["precision"] - 0.001, (hi, m)
    detector.fit()  # restore full-data model for other tests


def test_detect_returns_ranked_unique_candidates(detector):
    words = ["घर", "इन्टरनेट", "डिजिटल"] * 2
    hits = detector.detect(set(words), PRECISION_THRESHOLD)
    assert [w for w, _ in hits] == ["इन्टरनेट", "डिजिटल"]
    assert hits[0][1] >= hits[1][1]


def test_detector_never_touches_a_pronunciation(detector):
    """A detector is a QUEUE mechanism. Reading before == reading after."""
    from nspc.core.text import phonemize_text

    def reading(w):
        return " ".join(x for o in phonemize_text(w) for x in o["phones"].split())

    probes = ("अपग्रेड", "सोफ्टबैंक", "अपरेशन", "सम्बन्धी")
    before = {w: reading(w) for w in probes}
    for w in probes:
        detector.score(w)
    assert {w: reading(w) for w in probes} == before


def test_self_test_cli_is_wired():
    out = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "detect_loanwords.py"),
         "--self-test"],
        capture_output=True, text=True, encoding="utf-8", timeout=300,
        cwd=ROOT)
    assert out.returncode == 0, out.stderr
    assert "precision" in out.stdout
    assert "positives=5345" in out.stdout
