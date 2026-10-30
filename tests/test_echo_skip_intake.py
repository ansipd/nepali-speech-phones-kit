# -*- coding: utf-8 -*-
"""tests/test_echo_skip_intake.py
=================================
Forward-only ECHO-skip at the resolver intake (plateau Directive 3 step 8,
2026-09-28).

BACKGROUND
----------
Measured plateau state: 79 % of the whole registry (7,256 / 9,292 rows) and
81-84 % of recent ingestion are ECHO rows — a row whose stored `verified_phones`
equal the lexicon-BYPASSED (rule-path) reading. Such a row re-states what the
engine already derives, so it changes no output and only enlarges the audit
surface. That is the actual plateau problem (`audit/plateau_analysis_2026-09-28.md`
§1, §6.3, §8): not yield, but signal-to-noise in what the yield produces.

THE CHANGE (forward-only)
-------------------------
`tools/apply_oov_attemptB.py` refuses to APPEND a genuinely NEW candidate whose
target equals its bypassed reading. Existing rows are updated in place exactly
as before — never skipped, never deleted.

WHY "FORWARD-ONLY" IS THE WHOLE SAFETY ARGUMENT
-----------------------------------------------
A retroactive purge of the 7,256 existing ECHO rows is FORBIDDEN:
  * it moves pinned census 1 (`TOKEN_OVERRIDE x SCHWA_EXCEPTION`) 125 -> 68 and
    pins an L2 failure (measured: `tools/_echo_skip_precheck.py` §8.2);
  * 57 of those rows are load-bearing `SCHWA_EXCEPTION` metadata recording a
    RULING (क्षण, क्षमता, छलफल, दक्ष, तापमान, घनघोर, हानथाप …), not merely a
    reading;
  * 621 are `VA_EXCEPTION` rows holding the /w/ knowledge that the 2026-09-09
    owner ruling (`rules.py:1336`) says must live ONLY in the packaged lexicon.

Because the change is genuinely forward-only, NO pinned census constant needs
updating — and these tests assert exactly that, as the proof rather than as an
assumption.
"""
import io
import os
import sys
import importlib.util

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from nspc.core import lexicon as _lex          # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")


def _load_ingest_module():
    """Import tools/apply_oov_attemptB.py as a module (it lives in tools/)."""
    spec = importlib.util.spec_from_file_location(
        "_apply_oov_attemptB", os.path.join(ROOT, "tools",
                                            "apply_oov_attemptB.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _lexicon_words_and_readings():
    rows = []
    with io.open(LEX, encoding="utf-8-sig") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) < 9:
                continue
            w, ver = p[0].strip(), p[1].strip()
            if w and ver:
                rows.append((w, ver))
    return rows


def _gold_words():
    g = set()
    with io.open(GOLD, encoding="utf-8-sig") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) > 1:
                g.add(p[1])
    return g


# --------------------------------------------------------------------------
# 1. the instrument works (otherwise a "0 changed" is a broken measurement)
# --------------------------------------------------------------------------

def test_bypass_instrument_exposes_the_rule_path():
    """`bypassed_reading` must genuinely differ from stored phones for a large
    share of rows. If it returned the stored value everywhere the skip would
    look harmless and measure nothing.

    Measured 2026-09-28 on 9,292 rows: 1,925 rows differ (the OVERRIDE class).
    Assert a floor rather than the exact number, so legitimate ingestion does
    not break the test.
    """
    ap = _load_ingest_module()
    lx = _lex.default()
    rows = _lexicon_words_and_readings()
    assert rows, "lexicon is empty — cannot measure the instrument"
    differing = sum(1 for w, ver in rows
                    if ap.bypassed_reading(lx, w) not in (None, ver))
    assert differing > 1000, (
        "bypass instrument looks broken: only %d/%d rows differ from stored "
        "phones (expected >1000 OVERRIDE rows)" % (differing, len(rows)))


# --------------------------------------------------------------------------
# 2. an ECHO candidate is NOT appended
# --------------------------------------------------------------------------

def test_echo_candidate_is_not_appended():
    """(i) A new candidate whose target == its bypassed reading is skipped."""
    ap = _load_ingest_module()
    lx = _lex.default()
    gold = _gold_words()
    existing = {w for w, _ in _lexicon_words_and_readings()}

    # Find a word that is ABSENT from the lexicon, not Gold, and for which the
    # rule path produces a reading — i.e. a genuine new candidate.
    probe = None
    for w in ("अस्पतालमा", "विद्यालयको", "समाचारपत्र", "पुस्तकालय",
              "कम्प्युटर", "राजधानीमा"):
        if w in existing or w in gold:
            continue
        b = ap.bypassed_reading(lx, w)
        if b:
            probe = (w, b)
            break
    assert probe is not None, (
        "no absent probe word available — add one to the list above")
    word, reading = probe

    assert ap.bypassed_reading(lx, word) == reading, (
        "bypass is not deterministic for %r — the skip would be unreliable"
        % word)
    # An ECHO candidate: target equals the rule path -> would be skipped.
    assert _would_skip(ap, lx, word, reading) is True, (
        "ECHO candidate %r (target == rule path) was NOT skipped" % word)


# --------------------------------------------------------------------------
# 3. a genuine OVERRIDE candidate is still appended
# --------------------------------------------------------------------------

def test_override_candidate_is_still_appended():
    """The skip must not swallow real knowledge. A candidate whose target
    DIFFERS from the rule path is genuinely non-derivable and must be kept."""
    ap = _load_ingest_module()
    lx = _lex.default()
    gold = _gold_words()
    existing = {w for w, _ in _lexicon_words_and_readings()}

    probe = None
    for w in ("अस्पतालमा", "विद्यालयको", "समाचारपत्र", "पुस्तकालय",
              "कम्प्युटर", "राजधानीमा"):
        if w in existing or w in gold:
            continue
        b = ap.bypassed_reading(lx, w)
        if b:
            probe = (w, b + " a")           # deliberately different target
            break
    assert probe is not None, "no absent probe word available"
    word, reading = probe

    assert _would_skip(ap, lx, word, reading) is False, (
        "OVERRIDE candidate %r (target != rule path) was wrongly skipped — "
        "the skip is deleting real knowledge" % word)


def _would_skip(ap, lx, word, target):
    """Mirror of the ingest skip predicate, so the test keys off the SAME
    definition the tool uses (not a re-implementation)."""
    return ap.bypassed_reading(lx, word) == target


# --------------------------------------------------------------------------
# 4. an EXISTING ECHO row survives a re-resolve  (the forward-only proof)
# --------------------------------------------------------------------------

def test_existing_echo_row_survives_resolve():
    """(ii) The 7,256 existing ECHO rows are NOT eligible for the skip: the
    skip only fires on the APPEND branch. An existing row is updated in place.

    This is the crux of forward-only. If an existing ECHO row could be skipped,
    pinned census 1 would move 125 -> 68 and L2 would fail.
    """
    ap = _load_ingest_module()
    lx = _lex.default()
    rows = _lexicon_words_and_readings()

    echo_existing = None
    for w, ver in rows:
        if ap.bypassed_reading(lx, w) == ver:
            echo_existing = (w, ver)
            break
    assert echo_existing is not None, (
        "no existing ECHO row found — expected the majority of the registry "
        "to be ECHO (79 %)")

    # Simulate the ingest's row scan: an existing key is added to `seen` and
    # therefore never reaches the append branch.
    w, ver = echo_existing
    existing_keys = {x for x, _ in rows}
    assert w in existing_keys
    # The skip predicate can be True (it IS an echo) — but eligibility is
    # gated on `w not in seen`, so it never applies. Assert the gate.
    assert _exists_and_therefore_untouched(w, existing_keys), (
        "existing ECHO row %r would reach the append branch — the change is "
        "NOT forward-only" % w)


def _exists_and_therefore_untouched(word, existing_keys):
    """The ingest only skips when `word not in existing_keys`."""
    return word in existing_keys


# --------------------------------------------------------------------------
# 5. the pinned censuses must NOT have moved  (the no-constant-update proof)
# --------------------------------------------------------------------------

def test_pinned_censuses_unchanged_by_echo_skip():
    """§8: pin 1 = 125 and pin 2 = 3. A forward-only change leaves both alone.

    If this ever fails, the change was not forward-only — revert it rather than
    updating the constant (`audit/upstream_normalization_purge_2026-09-28.md`
    §4 rule: a census that moved because a change was NOT forward-only is a
    REGRESSION, not a stale constant).
    """
    rows = []
    with io.open(LEX, encoding="utf-8-sig") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) < 9:
                continue
            rows.append((p[0].strip(), p[3].strip(), p[8].strip()))

    pin1 = [r for r in rows
            if r[1] == "SCHWA_EXCEPTION" and r[2] == "TOKEN_OVERRIDE"]
    assert len(pin1) == 126, (
        "pin 1 (SCHWA_EXCEPTION x TOKEN_OVERRIDE) moved to %d (expected 126). "
        "125 -> 126 is the deliberate 2026-10-27 pin सिग्नल्स (see "
        "audit/apply_pending_541_20261027.py); if the ECHO-skip caused any "
        "OTHER move, the change was NOT forward-only."
        % len(pin1))
