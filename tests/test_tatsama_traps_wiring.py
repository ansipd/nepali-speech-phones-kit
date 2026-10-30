# -*- coding: utf-8 -*-
"""tests/test_tatsama_traps_wiring.py — the DISCARD traps are WIRED into the
tatsama ingest (`tools/auto_resolve_tatsama.py`).

The tatsama path composes native (Sanskrit-derived) words from an approved host
+ suffix, so the LOAN traps (compound junction schwa, transliteration) do not
apply. The two DISCARD traps do, and the directive mandates them:

    "Code these four filters directly into the Python ingest paths. A candidate
     must clear the Typo-Guard and Sequence Sanitizer before it is even
     evaluated for ECHO-skipping."

This drives the REAL `main()` in `--dry-run` over a synthetic queue and asserts
the Sequence Sanitizer fires.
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
        "_tat_wire", os.path.join(ROOT, "tools", "auto_resolve_tatsama.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_queue(path, words):
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tGenerated_Phones\tFlag_Reason_Category\t"
                 "Suggested_Fix_or_Target_Phones\n")
        for w in words:
            fh.write("%s\t\tGold_Pattern_Mismatch\t-\n" % w)


def _run_dry(queue_path, batch, lex=None):
    tool = _load_tool()
    if lex is not None:
        # Trap 7's precondition (a pinned host reading) is injected by pointing
        # the tool at a temp lexicon; it reads a fixed module-level path.
        tool.LEX = lex
    argv = sys.argv
    sys.argv = ["auto_resolve_tatsama.py", "--queue", queue_path,
                "--batch", batch, "--dry-run", "--no-purge"]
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


def test_invalid_sequence_is_discarded_not_composed(tmp_path):
    qp = str(tmp_path / "q_seq.tsv")
    _write_queue(qp, [u"बे्रन्ट"])
    out = _run_dry(qp, "test_tat_seq")
    assert _count(out, "discarded (typo/seq)") == 1, out
    assert _count(out, "auto-resolved") == 0, out


def test_trap7_discards_a_stem_schwa_contradiction(tmp_path):
    """Trap 7 (R4, owner ruling 2026-10-03) is WIRED into this path.

    Unlike the loans/Attempt-B/oov_auto_resolve paths, THIS tool compares the
    ENGINE's reading of the word against the pinned host's reading (the queue's
    Generated_Phones is ignored). Measured 2026-10-03: with R3 live no natural
    nonce fires here, because R3 composes the derivation from its root and the
    engine therefore inherits it by construction
    (`audit/probe_trap7_tatsama_fixture_20261003.py`: 0 of 20 combinations).
    So the host is pinned with `t7_host_with_retained_schwa()` -- a FIXTURE
    reading that keeps a schwa the rule path drops, which is exactly what an
    over-deletion-prone pin looks like (`व्यवसाय`).

    NONCE canaries + a TEMP lexicon, so no harvest can disarm the guard
    (FR-2026-10-01-01).
    """
    lex_tmp = str(tmp_path / "lex_t7.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T7_ROOT, CANARY.t7_host_with_retained_schwa()))
    qp = str(tmp_path / "q_t7.tsv")
    _write_queue(qp, [CANARY.T7_DERIVED])
    out = _run_dry(qp, "test_tat_t7", lex=lex_tmp)
    assert _count(out, "schwa-contradicted") == 1, out
    assert _count(out, "auto-resolved") == 0, out


def test_trap7_accepts_a_host_the_engine_agrees_with(tmp_path):
    """CONTROL: with the host pinned at the engine's own reading, the
    derivation inherits it and trap 7 must stay silent."""
    lex_tmp = str(tmp_path / "lex_t7b.tsv")
    with io.open(lex_tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\n")
        fh.write("%s\t%s\n" % (CANARY.T7_ROOT, CANARY.t7_root_reading()))
    qp = str(tmp_path / "q_t7b.tsv")
    _write_queue(qp, [CANARY.T7_DERIVED])
    out = _run_dry(qp, "test_tat_t7b", lex=lex_tmp)
    assert _count(out, "schwa-contradicted") == 0, out


def test_dry_run_did_not_touch_the_lexicon(tmp_path):
    before = os.path.getmtime(LEX)
    size_before = os.path.getsize(LEX)
    qp = str(tmp_path / "q_noop.tsv")
    _write_queue(qp, [u"बे्रन्ट"])
    _run_dry(qp, "test_tat_noop")
    assert os.path.getmtime(LEX) == before
    assert os.path.getsize(LEX) == size_before
