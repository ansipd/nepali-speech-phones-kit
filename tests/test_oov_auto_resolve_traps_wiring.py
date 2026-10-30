# -*- coding: utf-8 -*-
"""tests/test_oov_auto_resolve_traps_wiring.py — the four traps are WIRED into
the ACTIVE autonomous-loop ingest (`tools/oov_auto_resolve.py`).

`tools/oov_auto_cycle.py` (the overnight driver) shells out to
`tools/oov_auto_resolve.py`, so this — not Attempt-B — is the path that actually
mutates the lexicon unattended. The directive names it explicitly:

    "Code these four filters directly into the Python ingest paths. A candidate
     must clear the Typo-Guard and Sequence Sanitizer before it is even
     evaluated for ECHO-skipping."

It drives the REAL `main()` in `--dry-run` over a synthetic flag batch and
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
        "_oar_wire", os.path.join(ROOT, "tools", "oov_auto_resolve.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_batch(path, rows):
    """rows: [(word, generated_phones, category)]"""
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tGenerated_Phones\tFlag_Reason_Category\t"
                 "Suggested_Fix_or_Target_Phones\n")
        for w, ph, cat in rows:
            fh.write("%s\t%s\t%s\t-\n" % (w, ph, cat))


def _run_dry(batch_path, tag, lex=None):
    tool = _load_tool()
    if lex is not None:
        # Trap 5's precondition (a pinned dental twin) is injected by pointing
        # the tool at a temp lexicon; it reads a fixed module-level path.
        tool.LEX = lex
    argv = sys.argv
    sys.argv = ["oov_auto_resolve.py", "--batch", batch_path,
                "--tag", tag, "--dry-run"]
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


CAT = "Foreign_Loanword_Mishandling"


def test_compound_target_is_rewritten(tmp_path):
    """Trap 1 deletes the junction schwa in the target reading.

    NONCE canary (`tests/_ingest_canaries.py`): a REAL compound can be pinned by the
    nightly harvest, after which `oov_auto_resolve.py` reports `skipped (exists)`
    and this test fails for a reason unrelated to the trap (FR-2026-10-01-01).
    """
    bp = str(tmp_path / "b_comp.tsv")
    _write_batch(bp, [(CANARY.NONCE, CANARY.naive_reading(), CAT)])
    out = _run_dry(bp, "test_comp")
    assert _count(out, "new lexicon rows") == 1, out
    assert CANARY.corrected_reading() in out, out


def test_echo_row_is_skipped_not_appended(tmp_path):
    """A NEW candidate whose reading IS the rule path is an ECHO: skip it.

    This is the defect class the 2026-10-01 sweep was about: an "output-neutral"
    row (`verified_phones == engine_phones`) freezes the engine's own output as
    VERIFIED data and permanently enlarges the maintenance surface. Measured
    2026-10-01: 7,203/9,386 rows (77.7 %) and 7/7 of the last night-loan batch.

    ECHO canary (`tests/_ingest_canaries.py`): a nonce no trap can rewrite, so
    the target stays equal to the rule path. Its control is
    `test_compound_target_is_rewritten` immediately above — the trap-1 canary's
    target DIFFERS from the rule path and must still be appended, which is what
    proves the skip is targeted rather than a blanket refusal.
    """
    bp = str(tmp_path / "b_echo.tsv")
    _write_batch(bp, [(CANARY.ECHO_NONCE, CANARY.echo_reading(), CAT)])
    out = _run_dry(bp, "test_echo")
    assert _count(out, "echo-skipped") == 1, out
    assert _count(out, "new lexicon rows") == 0, out


def test_retroflex_nt_duplicate_row_is_skipped_not_appended(tmp_path):
    """Trap 5 (E7 option A, owner ruling 2026-10-01) is WIRED into this path.

    An ण्ट spelling whose न्ट twin is already pinned is a legitimate spelling of
    a KNOWN word; appending it adds a duplicate row carrying the wrong reading
    (retroflex + a spurious final /a/). Both spellings are NONCE canaries,
    injected via a temp lexicon.
    """
    lex_tmp = str(tmp_path / "lex_nt.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T5_DENTAL, CANARY.t5_twin_reading()))
    bp = str(tmp_path / "b_nt.tsv")
    _write_batch(bp, [(CANARY.T5_RETRO, CANARY.t5_retro_reading(), CAT)])
    out = _run_dry(bp, "test_nt", lex=lex_tmp)
    assert _count(out, "nt-skipped") == 1, out
    assert _count(out, "new lexicon rows") == 0, out


def test_retroflex_nt_is_not_skipped_when_the_twin_is_absent(tmp_path):
    """CONTROL: no pinned twin -> the retroflex spelling is not a duplicate."""
    other_dental, other_retro = CANARY.ALTERNATES_T5[0]
    assert other_dental != CANARY.T5_DENTAL and other_retro != CANARY.T5_RETRO
    lex_tmp = str(tmp_path / "lex_nt2.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (other_dental, "x y"))
    bp = str(tmp_path / "b_nt2.tsv")
    _write_batch(bp, [(CANARY.T5_RETRO, CANARY.t5_retro_reading(), CAT)])
    out = _run_dry(bp, "test_nt2", lex=lex_tmp)
    assert _count(out, "nt-skipped") == 0, out


def test_invalid_sequence_is_discarded_not_ingested(tmp_path):
    """Trap 3: बे्रन्ट has no valid reading; it must never be appended."""
    bp = str(tmp_path / "b_seq.tsv")
    _write_batch(bp, [(u"बे्रन्ट", "b e r a n T", CAT)])
    out = _run_dry(bp, "test_seq")
    assert _count(out, "discarded (typo/seq)") == 1, out
    assert _count(out, "new lexicon rows") == 0, out


def test_consonant_transposition_typo_is_discarded(tmp_path):
    """Trap 2: अबकर is a transposition of the Gold word अकबर."""
    bp = str(tmp_path / "b_typo.tsv")
    _write_batch(bp, [(u"अबकर", "a b a k a r", CAT)])
    out = _run_dry(bp, "test_typo")
    assert _count(out, "discarded (typo/seq)") == 1, out
    assert _count(out, "new lexicon rows") == 0, out


def test_trap7_discards_a_stem_schwa_contradiction(tmp_path):
    """Trap 7 (R4, owner ruling 2026-10-03) is WIRED into THIS path.

    `tools/oov_auto_cycle.py` shells out to `tools/oov_auto_resolve.py`, so this
    is the loop that actually mutates the lexicon unattended. A candidate that
    drops a schwa its own PINNED ROOT keeps must be DISCARDED, not ingested as a
    "verified" row -- that laundering is what produced the ECHO rows.

    NONCE canaries + a TEMP lexicon (FR-2026-10-01-01): the harvest cannot
    disarm this guard.
    """
    lex_tmp = str(tmp_path / "lex_t7.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T7_ROOT, CANARY.t7_root_reading()))
    bp = str(tmp_path / "b_t7.tsv")
    _write_batch(bp, [(CANARY.T7_DERIVED, CANARY.t7_contradicting_reading(), CAT)])
    out = _run_dry(bp, "test_t7", lex=lex_tmp)
    assert _count(out, "schwa-contradicted") == 1, out
    assert _count(out, "new lexicon rows") == 0, out


def test_trap7_accepts_the_root_inherited_candidate(tmp_path):
    """CONTROL: the inheriting reading is not a contradiction and survives."""
    lex_tmp = str(tmp_path / "lex_t7b.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T7_ROOT, CANARY.t7_root_reading()))
    bp = str(tmp_path / "b_t7b.tsv")
    _write_batch(bp, [(CANARY.T7_DERIVED, CANARY.t7_agreeing_reading(), CAT)])
    out = _run_dry(bp, "test_t7b", lex=lex_tmp)
    assert _count(out, "schwa-contradicted") == 0, out


def test_dry_run_did_not_touch_the_lexicon(tmp_path):
    before = os.path.getmtime(LEX)
    size_before = os.path.getsize(LEX)
    bp = str(tmp_path / "b_noop.tsv")
    _write_batch(bp, [(CANARY.NONCE, CANARY.naive_reading(), CAT),
                      (u"बे्रन्ट", "b e r a n T", CAT)])
    _run_dry(bp, "test_noop")
    assert os.path.getmtime(LEX) == before
    assert os.path.getsize(LEX) == size_before
