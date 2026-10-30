# -*- coding: utf-8 -*-
"""tests/test_attemptB_traps_wiring.py — the four traps are WIRED into the
generic Attempt-B ingest (`tools/apply_oov_attemptB.py`).

The loans path (`auto_resolve_loans.py`) is covered by
`tests/test_ingest_filters_wiring.py`. This file proves the SECOND ingest path
consults the same traps, and in the mandated order (Typo-Guard + Sequence
Sanitizer BEFORE the ECHO-skip).

Owner directive 2026-09-29: "Code these four filters directly into the Python
ingest paths. A candidate must clear the Typo-Guard and Sequence Sanitizer
before it is even evaluated for ECHO-skipping."

It drives the REAL `main()` in `--dry-run` over a synthetic targets matrix and
asserts on the tool's own reported counters.
"""
import contextlib
import importlib.util
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import _ingest_canaries as CANARY                                   # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _load_tool():
    spec = importlib.util.spec_from_file_location(
        "_aob_wire", os.path.join(ROOT, "tools", "apply_oov_attemptB.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_targets(path, pairs):
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tTarget_Phones\n")
        for w, t in pairs:
            fh.write("%s\t%s\n" % (w, t))


def _run_dry(targets_path, batch, lex=None):
    tool = _load_tool()
    if lex is not None:
        # The tool reads a fixed lexicon path; trap 5's precondition (a pinned
        # dental twin) is injected by pointing it at a temp lexicon.
        tool.LEX = lex
    argv = sys.argv
    sys.argv = ["apply_oov_attemptB.py", "--targets", targets_path,
                "--batch", batch, "--dry-run"]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            tool.main()
    finally:
        sys.argv = argv
    return buf.getvalue()


def _count(out, label):
    m = re.search(r"%s\s*:\s*(\d+)" % re.escape(label), out)
    assert m, "could not find %r in tool output:\n%s" % (label, out)
    return int(m.group(1))


def test_compound_target_is_rewritten_before_append(tmp_path):
    """Trap 1 deletes the junction schwa in the owner's target.

    NONCE canary (`tests/_ingest_canaries.py`): a REAL compound can be pinned by the
    nightly harvest, after which `apply_oov_attemptB.py` skips it and reports
    `appended (new) == 0` -- a failure that points at the fixture, not the trap
    (FR-2026-10-01-01).
    """
    tp = str(tmp_path / "t_comp.tsv")
    _write_targets(tp, [(CANARY.NONCE, CANARY.naive_reading())])
    out = _run_dry(tp, "test_comp")
    assert _count(out, "targets rewritten") == 1, out
    assert CANARY.corrected_reading() in out, out
    assert _count(out, "appended (new)") == 1, out


def test_invalid_sequence_is_discarded_not_appended(tmp_path):
    """Trap 3 fires before the ECHO-skip: बे्रन्ट has no valid reading."""
    tp = str(tmp_path / "t_seq.tsv")
    _write_targets(tp, [(u"बे्रन्ट", "b e r a n T")])
    out = _run_dry(tp, "test_seq")
    assert _count(out, "discarded (typo/seq)") == 1, out
    assert _count(out, "appended (new)") == 0, out


def test_translit_target_is_rewritten(tmp_path):
    """Trap 4 maps ण्ट -> /n T/ in the owner's target.

    NONCE canary: `कमेण्ट` measured 2026-10-01 as present in the live corpus,
    absent from the lexicon, and `appended (new) == 1` in dry-run — one harvest
    away from pinning itself and breaking this test (FR-2026-10-01-01).
    """
    tp = str(tmp_path / "t_trans.tsv")
    _write_targets(tp, [(CANARY.NONCE_T4, CANARY.naive_t4_reading())])
    out = _run_dry(tp, "test_trans")
    assert _count(out, "targets rewritten") == 1, out
    assert CANARY.corrected_t4_reading() in out, out


def test_retroflex_nt_duplicate_target_is_skipped_not_appended(tmp_path):
    """Trap 5 (E7 option A, owner ruling 2026-10-01) is WIRED into this path.

    An ण्ट spelling whose न्ट twin is already pinned is a legitimate spelling of
    a KNOWN word, so it must be SKIPPED rather than appended as a second row
    carrying the wrong reading (retroflex + a spurious final /a/).

    The tool reads a fixed lexicon path, so the twin is injected by pointing the
    module at a temp lexicon. Both spellings are NONCE canaries
    (`tests/_ingest_canaries.py`) — the harvest cannot supply either.
    """
    lex_tmp = str(tmp_path / "lex_nt.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T5_DENTAL, CANARY.t5_twin_reading()))
    tp = str(tmp_path / "t_nt.tsv")
    _write_targets(tp, [(CANARY.T5_RETRO, CANARY.t5_retro_reading())])
    out = _run_dry(tp, "test_nt", lex=lex_tmp)
    assert _count(out, "nt-skipped") == 1, out
    assert _count(out, "appended (new)") == 0, out


def test_retroflex_nt_is_not_skipped_when_the_twin_is_absent(tmp_path):
    """CONTROL: with no pinned twin the retroflex spelling is NOT a duplicate.

    Without this control the test above would pass even if the trap skipped
    every word containing ण्ट. The temp lexicon here holds a DIFFERENT pair's
    dental form, so T5_RETRO's own twin is absent.
    """
    other_dental, other_retro = CANARY.ALTERNATES_T5[0]
    assert other_dental != CANARY.T5_DENTAL and other_retro != CANARY.T5_RETRO
    lex_tmp = str(tmp_path / "lex_nt2.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (other_dental, "x y"))
    tp = str(tmp_path / "t_nt2.tsv")
    _write_targets(tp, [(CANARY.T5_RETRO, CANARY.t5_retro_reading())])
    out = _run_dry(tp, "test_nt2", lex=lex_tmp)
    assert _count(out, "nt-skipped") == 0, out


def test_trap7_discards_a_stem_schwa_contradiction(tmp_path):
    """Trap 7 (R4, owner ruling 2026-10-03) is WIRED into this path.

    A target that drops a schwa its own PINNED ROOT keeps must be DISCARDED, not
    appended as a "verified" row. Both halves are NONCE canaries and the root is
    injected through a TEMP lexicon, so no harvest can disarm the guard
    (FR-2026-10-01-01).
    """
    lex_tmp = str(tmp_path / "lex_t7.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T7_ROOT, CANARY.t7_root_reading()))
    tp = str(tmp_path / "t_t7.tsv")
    _write_targets(tp, [(CANARY.T7_DERIVED, CANARY.t7_contradicting_reading())])
    out = _run_dry(tp, "test_t7", lex=lex_tmp)
    assert _count(out, "schwa-contradicted") == 1, out
    assert _count(out, "appended (new)") == 0, out


def test_trap7_accepts_the_root_inherited_target(tmp_path):
    """CONTROL: the inheriting reading is not a contradiction and survives."""
    lex_tmp = str(tmp_path / "lex_t7b.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T7_ROOT, CANARY.t7_root_reading()))
    tp = str(tmp_path / "t_t7b.tsv")
    _write_targets(tp, [(CANARY.T7_DERIVED, CANARY.t7_agreeing_reading())])
    out = _run_dry(tp, "test_t7b", lex=lex_tmp)
    assert _count(out, "schwa-contradicted") == 0, out


def test_dry_run_did_not_touch_the_lexicon(tmp_path):
    before = os.path.getmtime(LEX)
    size_before = os.path.getsize(LEX)
    tp = str(tmp_path / "t_noop.tsv")
    _write_targets(tp, [(CANARY.NONCE, CANARY.naive_reading()),
                        (u"बे्रन्ट", "b e r a n T")])
    _run_dry(tp, "test_noop")
    assert os.path.getmtime(LEX) == before
    assert os.path.getsize(LEX) == size_before
