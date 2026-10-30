# -*- coding: utf-8 -*-
"""WIRING test for the forward-only ECHO-skip.

WHY THIS EXISTS
---------------
`tests/test_echo_skip_intake.py` (commit ccae178) proves the *predicate* and the
*pinned censuses*, but all five of its tests key off the local helper
`_would_skip()`, which is nothing more than

    ap.bypassed_reading(lx, word) == target

That is a mirror of the rule, **not** evidence that the append loop consults it.
Delete the guard in `tools/apply_oov_attemptB.py` --

    if bypassed_reading(lx, w) == ph:
        echo_skipped.append(w)
        continue

-- and every one of those five tests still passes, because none of them ever
calls `main()`. The protection would be silently gone with a green suite.

This file closes that hole. It drives the REAL `main()` in `--dry-run` mode over
a synthetic targets file holding one ECHO candidate and one OVERRIDE candidate,
and asserts on what the tool actually reports. `--dry-run` returns before the
write (`apply_oov_attemptB.py:192-193`), so the lexicon is never touched.

The two runs are deliberately separate and single-candidate, so the outcome is
unambiguous: one target in, one observable decision out.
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

from nspc.core import lexicon as _lex                      # noqa: E402
from nspc.core.normalize import canonicalize               # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")

# Suffixes used to synthesise words that are absent from both the lexicon and
# Gold. The rule path for them is therefore fully defined and un-masked.
_SUFFIXES = ("हरु", "लाई", "बाट")


def _load_ingest_module():
    spec = importlib.util.spec_from_file_location(
        "_apply_oov_attemptB", os.path.join(ROOT, "tools",
                                            "apply_oov_attemptB.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _lexicon_rows():
    with io.open(LEX, encoding="utf-8-sig") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 9 and p[0].strip():
                yield p[0].strip()


def _gold_words():
    g = set()
    with io.open(GOLD, encoding="utf-8-sig") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) > 1:
                g.add(p[1])
    return g


def _absent_canonical_words(n):
    """Words absent from the lexicon AND Gold, in canonical form.

    Derived from the lexicon by suffixation, so each has a well-defined rule
    path. Canonicality matters: the tool aborts on a non-canonical target key.
    """
    lx_keys = set(_lexicon_rows())
    gold = _gold_words()
    out, seen = [], set()
    for w in _lexicon_rows():
        for suf in _SUFFIXES:
            c = canonicalize(w + suf)
            if not c or c in lx_keys or c in gold or c in seen:
                continue
            if canonicalize(c) != c:
                continue
            seen.add(c)
            out.append(c)
            break
        if len(out) >= n:
            return out
    return out


def _run_dry(targets_path, batch):
    """Drive the real main() with --dry-run; return its stdout."""
    ap = _load_ingest_module()
    argv = sys.argv
    sys.argv = ["apply_oov_attemptB.py", "--targets", targets_path,
                "--batch", batch, "--dry-run"]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            ap.main()
    finally:
        sys.argv = argv
    return buf.getvalue()


def _count(out, label):
    m = re.search(r"%s\s*:\s*(\d+)" % re.escape(label), out)
    assert m, "could not find %r in tool output:\n%s" % (label, out)
    return int(m.group(1))


def _write_targets(path, rows):
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\ttarget\n")                 # load_targets skips line 1
        for w, t in rows:
            fh.write("%s\t%s\n" % (w, t))


@pytest.fixture(scope="module")
def probe_words():
    lx = _lex.default()
    ap = _load_ingest_module()
    words = _absent_canonical_words(4)
    assert len(words) >= 2, (
        "could not synthesise two absent canonical probe words; the suffix set "
        "may have collided with the lexicon")
    return ap, lx, words


def test_echo_candidate_is_actually_not_appended(probe_words, tmp_path):
    """The REAL append loop must refuse a candidate whose target equals its
    rule-path reading. This is the assertion the ccae178 suite is missing."""
    ap, lx, words = probe_words
    w = words[0]
    target = ap.bypassed_reading(lx, w)            # == rule path -> ECHO
    assert target, "rule path for %r was empty" % w

    tp = str(tmp_path / "targets_echo.tsv")
    _write_targets(tp, [(w, target)])
    out = _run_dry(tp, "test_wiring_echo")

    assert _count(out, "echo-skipped") == 1, (
        "ECHO candidate %r was NOT skipped by the real append loop:\n%s"
        % (w, out))
    assert _count(out, "appended (new)") == 0, (
        "ECHO candidate %r was APPENDED — the guard is not wired in:\n%s"
        % (w, out))
    assert w in out, "skipped word not reported: %r" % w


def test_override_candidate_is_actually_appended(probe_words, tmp_path):
    """And the guard must not swallow genuine knowledge: a candidate whose
    target differs from the rule path must reach the append list."""
    ap, lx, words = probe_words
    w = words[1]
    rule = ap.bypassed_reading(lx, w)
    target = rule + " a"                           # differs -> OVERRIDE
    assert target != rule

    tp = str(tmp_path / "targets_override.tsv")
    _write_targets(tp, [(w, target)])
    out = _run_dry(tp, "test_wiring_override")

    assert _count(out, "appended (new)") == 1, (
        "OVERRIDE candidate %r was NOT appended — the guard is over-firing:\n%s"
        % (w, out))
    assert _count(out, "echo-skipped") == 0, (
        "OVERRIDE candidate %r was wrongly skipped:\n%s" % (w, out))


def test_dry_run_did_not_touch_the_lexicon(probe_words, tmp_path):
    """Guard the guard: the wiring tests must be incapable of writing."""
    before = os.path.getmtime(LEX)
    size_before = os.path.getsize(LEX)
    ap, lx, words = probe_words
    tp = str(tmp_path / "targets_noop.tsv")
    _write_targets(tp, [(words[0], ap.bypassed_reading(lx, words[0]))])
    _run_dry(tp, "test_wiring_noop")
    assert os.path.getmtime(LEX) == before and os.path.getsize(LEX) == size_before, (
        "dry-run modified the lexicon — the test is not safe to run")
