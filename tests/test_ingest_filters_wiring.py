# -*- coding: utf-8 -*-
"""tests/test_ingest_filters_wiring.py — the traps are WIRED into the ingest.

`tests/test_ingest_filters.py` proves the PREDICATES. This file proves the
resolver CONSULTS them, and in the right order -- the distinction that
`tests/test_echo_skip_wiring.py` was written to draw (a predicate test stays
green even when the guard is deleted from the caller).

Owner directive 2026-09-29: "A candidate must clear the Typo-Guard and Sequence
Sanitizer before it is even evaluated for ECHO-skipping."

It drives the REAL `tools/auto_resolve_loans.py:main()` in `--dry-run` over a
synthetic queue, and asserts on the tool's own reported counters
(`discarded (typo/seq)`, `auto-resolved`).
"""
import contextlib
import importlib.util
import io
import os
import re
import sys

import pytest

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import _ingest_canaries as CANARY                                   # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _load_resolver():
    spec = importlib.util.spec_from_file_location(
        "_arl_wire", os.path.join(ROOT, "tools", "auto_resolve_loans.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_queue(path, words):
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tGenerated_Phones\tFlag_Reason_Category\t"
                 "Suggested_Fix_or_Target_Phones\n")
        for w in words:
            fh.write("%s\t\tForeign_Loanword_Mishandling\t-\n" % w)


def _write_queue_rows(path, pairs):
    """rows: [(word, generated_phones)] — the reading is INJECTED, so a trap
    whose input is the queue's reading can be driven deterministically."""
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tGenerated_Phones\tFlag_Reason_Category\t"
                 "Suggested_Fix_or_Target_Phones\n")
        for w, g in pairs:
            fh.write("%s\t%s\tForeign_Loanword_Mishandling\t-\n" % (w, g))


def _run_dry(queue_path, batch, lex=None):
    arl = _load_resolver()
    if lex is not None:
        # Trap 5's precondition (a pinned dental twin) is injected by pointing
        # the resolver at a temp lexicon; it reads a fixed module-level path.
        arl.LEX = lex
    argv = sys.argv
    sys.argv = ["auto_resolve_loans.py", "--queue", queue_path,
                "--batch", batch, "--dry-run"]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            arl.main()
    finally:
        sys.argv = argv
    return buf.getvalue()


def _count(out, label):
    m = re.search(r"%s\s*:\s*(\d+)" % re.escape(label), out)
    assert m, "could not find %r in tool output:\n%s" % (label, out)
    return int(m.group(1))


def test_invalid_sequence_is_discarded_not_appended(tmp_path):
    """Trap 3 must fire BEFORE the ECHO-skip: बे्रन्ट has no valid reading."""
    qp = str(tmp_path / "q_seq.tsv")
    _write_queue(qp, [u"बे्रन्ट"])
    out = _run_dry(qp, "test_seq")
    assert _count(out, "discarded (typo/seq)") == 1, out
    assert _count(out, "auto-resolved") == 0, out


def test_compound_candidate_is_corrected_and_appended(tmp_path):
    """Trap 1 rewrites the target, so the row lands as a real OVERRIDE.

    Uses the NONCE canary, not a real compound: a real one (`स्मार्टबोर्ड`) can
    be pinned by the nightly harvest, after which the resolver skips it
    (`skipped (in lexicon)`) and this test fails for a reason unrelated to the
    trap. See `tests/_ingest_canaries.py` / FR-2026-10-01-01.
    """
    qp = str(tmp_path / "q_comp.tsv")
    _write_queue(qp, [CANARY.NONCE])
    out = _run_dry(qp, "test_comp")
    assert _count(out, "auto-resolved") == 1, out
    assert _count(out, "echo-skipped") == 0, out


def test_clean_loan_is_still_echo_skipped(tmp_path):
    """Guard the guard: a plain loan must still be ECHO-skipped as before."""
    qp = str(tmp_path / "q_clean.tsv")
    _write_queue(qp, [u"फूलकोर्ट"])
    out = _run_dry(qp, "test_clean")
    assert _count(out, "echo-skipped") == 1, out
    assert _count(out, "discarded (typo/seq)") == 0, out


def test_retroflex_nt_duplicate_is_skipped_not_appended(tmp_path):
    """Trap 5 (E7 option A, owner ruling 2026-10-01) is WIRED into this path.

    An ण्ट spelling whose न्ट twin is already pinned is a legitimate spelling of
    a KNOWN word; appending it adds a duplicate row carrying the wrong reading.
    Both spellings are NONCE canaries, injected via a temp lexicon.
    """
    lex_tmp = str(tmp_path / "lex_nt.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T5_DENTAL, CANARY.t5_twin_reading()))
    qp = str(tmp_path / "q_nt.tsv")
    _write_queue(qp, [CANARY.T5_RETRO])
    out = _run_dry(qp, "test_nt", lex=lex_tmp)
    assert _count(out, "nt-skipped") == 1, out
    assert _count(out, "auto-resolved") == 0, out


def test_retroflex_nt_is_not_skipped_when_the_twin_is_absent(tmp_path):
    """CONTROL: no pinned twin -> the retroflex spelling is not a duplicate."""
    other_dental, other_retro = CANARY.ALTERNATES_T5[0]
    assert other_dental != CANARY.T5_DENTAL and other_retro != CANARY.T5_RETRO
    lex_tmp = str(tmp_path / "lex_nt2.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (other_dental, "x y"))
    qp = str(tmp_path / "q_nt2.tsv")
    _write_queue(qp, [CANARY.T5_RETRO])
    out = _run_dry(qp, "test_nt2", lex=lex_tmp)
    assert _count(out, "nt-skipped") == 0, out


def test_trap7_discards_a_stem_schwa_contradiction(tmp_path):
    """Trap 7 (R4, owner ruling 2026-10-03) is WIRED into this path.

    A candidate that drops a schwa its own PINNED ROOT keeps is the engine's own
    error (the rule path over-deletes); laundering it into the lexicon as
    "verified" is what produced the ECHO rows. It must be DISCARDED.

    Both halves are NONCE canaries (`tests/_ingest_canaries.py`) and the root is
    injected through a TEMP lexicon, so no harvest can disarm this guard
    (FR-2026-10-01-01). The reading is INJECTED via the queue, so the test does
    not depend on the engine's current output for this word.
    """
    lex_tmp = str(tmp_path / "lex_t7.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T7_ROOT, CANARY.t7_root_reading()))
    qp = str(tmp_path / "q_t7.tsv")
    _write_queue_rows(qp, [(CANARY.T7_DERIVED, CANARY.t7_contradicting_reading())])
    out = _run_dry(qp, "test_t7", lex=lex_tmp)
    assert _count(out, "schwa-contradicted") == 1, out
    assert _count(out, "auto-resolved") == 0, out


def test_trap7_accepts_the_root_inherited_reading(tmp_path):
    """CONTROL: the same word with the reading that DOES inherit the root's
    schwa is not a contradiction and must survive trap 7."""
    lex_tmp = str(tmp_path / "lex_t7b.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T7_ROOT, CANARY.t7_root_reading()))
    qp = str(tmp_path / "q_t7b.tsv")
    _write_queue_rows(qp, [(CANARY.T7_DERIVED, CANARY.t7_agreeing_reading())])
    out = _run_dry(qp, "test_t7b", lex=lex_tmp)
    assert _count(out, "schwa-contradicted") == 0, out


def test_dry_run_did_not_touch_the_lexicon(tmp_path):
    before = os.path.getmtime(LEX)
    size_before = os.path.getsize(LEX)
    qp = str(tmp_path / "q_noop.tsv")
    _write_queue(qp, [CANARY.NONCE, u"बे्रन्ट"])
    _run_dry(qp, "test_noop")
    assert os.path.getmtime(LEX) == before and os.path.getsize(LEX) == size_before
