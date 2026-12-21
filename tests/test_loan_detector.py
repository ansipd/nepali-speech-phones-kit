# -*- coding: utf-8 -*-
"""Tests for nspc.core.loan_detector — the single source of truth for the loan
marker set, and the ावर (-wer/-ower) marker added 2026-09-30.

Two kinds of test here:

  * BEHAVIOURAL — the marker fires on loans, never on natives.
  * STRUCTURAL — the consumers (rules._is_foreign_loan_host, the OOV resolver)
    delegate to this module. A behaviour-neutral refactor cannot be pinned by a
    behavioural test (removing the delegation changes no output), so the shape
    of the source is asserted instead.
"""
import pathlib

import pytest

from nspc.core import loan_detector as LD
from nspc.core import normalize as NZ
from nspc.core import rules as R

REPO = pathlib.Path(__file__).resolve().parent.parent


def _gold_words():
    rows = []
    for ln in (REPO / "data" / "gold" / "gold.tsv").read_text(
            encoding="utf-8").splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        f = ln.split("\t")
        if len(f) >= 2 and f[0] != "id" and f[1] != "word":
            rows.append(f[1].strip())
    return rows


def _lexicon_words():
    rows = []
    for ln in (REPO / "nspc" / "data" / "verified_lexicon.tsv").read_text(
            encoding="utf-8").splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        f = ln.split("\t")
        if f and f[0].strip():
            rows.append(f[0].strip())
    return rows


# ---------------------------------------------------------------------------
# the ावर marker (the 2026-09-30 addition)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("w", ["पावर", "टावर", "सावर", "फ्लावर"])
def test_avar_loan_is_flagged(w):
    assert LD.has_avar_loan_suffix(w)
    assert LD.is_loan_word(w)
    assert LD.is_engine_loan_host(w)


@pytest.mark.parametrize("w", ["ईश्वर", "महेश्वर", "स्वर", "कुँवर", "वर", "तवर",
                               "परमेश्वर", "किताब", "घर", "नेपाल"])
def test_native_words_not_flagged(w):
    assert not LD.has_avar_loan_suffix(w)
    assert not LD.is_loan_word(w)
    assert not LD.is_engine_loan_host(w)


def test_avar_constant_is_the_single_source_of_truth():
    """The suffix string lives once, in normalize, and the affix tuple reuses
    the constant — not a second literal."""
    assert NZ.AVAR_SUFFIX == "\u093e\u0935\u0930"
    assert NZ.AVAR_SUFFIX in NZ.LOAN_AFFIX_SIGNATURES
    assert NZ.has_avar_loan_suffix("सावर")
    assert not NZ.has_avar_loan_suffix("ईश्वर")


def test_gold_avar_screen_is_loan_only():
    """Exactly two Gold words end in ावर and both are genuine English loans —
    the screen that authorised the marker. If a native row ever lands here the
    marker must be narrowed."""
    gold = _gold_words()
    # 2026-10-05: 3566 -> 3671 (owner-directed coverage extension, ids
    # 3568..3672). Re-checked: none of the 105 appended rows ends in ावर, so the
    # loan-only screen below still holds unchanged.
    # 2026-10-11: 3671 -> 3684 (owner ruling §6: 13 numeral/acronym 0-slot rows,
    # ids 3673..3685). Re-checked: none of the 13 ends in ावर either (they are
    # digit strings, ओसीए and भीआईपी), so the screen still holds.
    # 2026-11-06: OWNER GOLD AMENDMENT corrected row 2743 (रहन) IN PLACE. The
    # row count is unchanged at 3684 and रहन is not an ावर word, so the loan-only
    # screen is unaffected. Re-checked, not re-baselined — see
    # D:\nspc_output\20261106_gold_amendment.md.
    # 2026-12-05: +5 owner-approved rows (3686..3690). None ends in ावर,
    # so the loan-only screen is unaffected.
    assert len(gold) == 3721, "Gold row count changed — re-check the screen"
    av = sorted(w for w in gold if LD.has_avar_loan_suffix(w))
    assert set(av) == {"पावर", "टावर"}, "unexpected Gold ावर words: %s" % av


# ---------------------------------------------------------------------------
# the engine host set — exact-set regression pin
# ---------------------------------------------------------------------------
def test_engine_host_set_equals_historical_inline_set_plus_avar():
    """is_engine_loan_host() must reproduce the EXACT inline set that
    rules._is_foreign_loan_host used before the 2026-09-30 refactor —
    is_loanword_signature OR has_land_suffix OR has_rs_loan_suffix OR
    has_loan_rt_coda OR has_park_loan_tail — with ावर the ONLY addition."""
    words = _gold_words() + _lexicon_words()
    for w in words:
        old = (NZ.is_loanword_signature(w) or NZ.has_land_suffix(w)
               or NZ.has_rs_loan_suffix(w) or NZ.has_loan_rt_coda(w)
               or NZ.has_park_loan_tail(w))
        expected = old or NZ.has_avar_loan_suffix(w)
        assert LD.is_engine_loan_host(w) == expected, w


def test_resolver_set_is_engine_set_plus_english_ending():
    assert set(LD.RESOLVER_MARKERS) == set(LD.ENGINE_HOST_MARKERS) | {"english_ending"}
    # resolver is a superset: never narrower than the engine
    for w in _gold_words() + _lexicon_words():
        if LD.is_engine_loan_host(w):
            assert LD.is_loan_word(w), w


def test_loan_markers_diagnostic_is_total():
    assert LD.loan_markers("") == {n: False for n, _ in LD.LOAN_MARKERS}
    m = LD.loan_markers("रिपोर्ट")
    assert m["rt_coda"] and m["english_ending"]


# ---------------------------------------------------------------------------
# STRUCTURAL guards — the refactor is behaviour-neutral, so pin the shape
# ---------------------------------------------------------------------------
def test_rules_foreign_loan_host_delegates_to_loan_detector():
    src = pathlib.Path(R.__file__).read_text(encoding="utf-8")
    assert "is_engine_loan_host" in src, "rules must delegate to loan_detector"
    # the historical inline predicate imports must be gone
    for stale in ("from .normalize import is_loanword_signature",
                  "from .normalize import has_loan_rt_coda",
                  "from .normalize import has_park_loan_tail"):
        assert stale not in src, "stale inline loan predicate: %s" % stale


def test_oov_resolver_is_loan_delegates_to_loan_detector():
    src = (REPO / "tools" / "auto_resolve_loans.py").read_text(encoding="utf-8")
    assert "loan_detector" in src, "resolver must delegate to loan_detector"
    # the hand-maintained mirror list must be gone
    assert "_nz.is_loanword_signature(w)" not in src, "resolver still mirrors the list"
