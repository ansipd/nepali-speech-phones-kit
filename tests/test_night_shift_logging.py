# -*- coding: utf-8 -*-
"""tests/test_night_shift_logging.py — the resolve log must expose the guards.

Audit finding E5 (2026-10-01): `tools/night_shift.py` logged only the tools'
`resolved` field. The ingest tools DO print their guard counters
(`discarded (typo/seq)`, `echo-skipped`, `trap discards`) but those lines sat
above the captured tail, so they were written to NO log file at all. The
morning brief's item-2 grep could therefore never confirm the guards had run —
a structural blind spot that reads exactly like a dead guard.

These tests pin the contract of the `count()` helper that fixes it, including
the distinction that matters: a counter the tool does NOT print must surface as
absent (the caller renders `n/a`), never as a genuine `0`.
"""
import importlib.util
import io
import contextlib
import os
import sys
import tempfile

import pytest

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import _ingest_canaries as CANARY                                   # noqa: E402


def _load(name, relpath):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(ROOT, relpath))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ns = _load("_ns_logging", os.path.join("tools", "night_shift.py"))

# A faithful slice of auto_resolve_loans.py's real report block.
REAL_BLOCK = "\n".join([
    "resolved         : 4",
    "skipped (in lexicon): 0",
    "echo-skipped        : 0   (forward-only: resolved == rule path; "
    "never appended)",
    "discarded (typo/seq): 2   (routed to audit/zt_discards.tsv)",
    "schwa-contradicted  : 1   (trap 7: candidate contradicts its pinned "
    "root; never appended)",
])


def test_count_extracts_the_leading_integer():
    assert ns.count(REAL_BLOCK, "discarded (typo/seq)") == "2"
    assert ns.count(REAL_BLOCK, "echo-skipped") == "0"


def test_count_reads_the_trap7_counter():
    """R4: trap 7's own line must be extractable by the log, or the same E5
    blind spot simply reappears one trap later."""
    assert ns.count(REAL_BLOCK, "schwa-contradicted") == "1"
    assert ns.count(REAL_BLOCK, "resolved") == "4"


def test_count_tolerates_the_trailing_prose():
    """`field` keeps everything after the colon; count must stop at the digit."""
    assert ns.count(REAL_BLOCK, "echo-skipped") == "0"       # not "0   (forward..."


def test_absent_counter_is_EMPTY_not_zero():
    """The whole point: 'the tool does not print this' != 'the tool reported 0'.

    auto_resolve_tatsama.py has no echo-skipped counter. Returning "0" would
    silently invent a passing guard check.
    """
    assert ns.count(REAL_BLOCK, "no-such-counter") == ""
    assert ns.count("", "echo-skipped") == ""


def test_count_requires_the_label_at_line_start():
    """`field` is startswith-based: a mid-line mention must not match."""
    mid = "note: echo-skipped is described here"
    assert ns.count(mid, "echo-skipped") == ""


def test_count_takes_the_first_match_only():
    dup = "echo-skipped : 1\nsome noise\necho-skipped : 9"
    assert ns.count(dup, "echo-skipped") == "1"


# ---------------------------------------------------------------------------
# Integration: the labels really are in the live tool output (the E5 proof)
# ---------------------------------------------------------------------------

def test_real_resolver_output_exposes_both_guards(tmp_path):
    """Drive the REAL auto_resolve_loans.py --dry-run and count its guards.

    Uses the NONCE canary. The first version of this test queued `स्मार्टबोर्ड`
    and broke the moment the harvest pinned it -- the same fixture error that
    caused FR-2026-10-01-01, made again. **Any test that drives a real resolver
    must feed it a candidate no corpus can supply.**
    """
    arl = _load("_arl_logging", os.path.join("tools", "auto_resolve_loans.py"))

    qp = str(tmp_path / "q.tsv")
    with io.open(qp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tGenerated_Phones\tFlag_Reason_Category\t"
                 "Suggested_Fix_or_Target_Phones\n")
        fh.write(u"%s\t\tForeign_Loanword_Mishandling\t-\n" % CANARY.NONCE)

    argv = sys.argv
    sys.argv = ["auto_resolve_loans.py", "--queue", qp,
                "--batch", "test_logging", "--dry-run"]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            arl.main()
    finally:
        sys.argv = argv

    out = buf.getvalue()
    # Both counters must be FINDABLE by night_shift.count() -- that is the fix.
    assert ns.count(out, "discarded (typo/seq)") != "", out
    assert ns.count(out, "echo-skipped") != "", out
    # R4 (2026-10-03): trap 7 got its own line for the SAME reason E5 existed --
    # the aggregate above also carries traps 3/6, so it cannot tell an operator
    # whether trap 7 is alive.
    assert ns.count(out, "schwa-contradicted") != "", out
    # ...and the unguarded trap must still resolve the compound.
    assert ns.count(out, "auto-resolved") == "1", out
