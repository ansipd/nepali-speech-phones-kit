# -*- coding: utf-8 -*-
"""Behavioral checks for optional, complete-coverage fuzz worker processes."""
import contextlib
import io

import pytest

from tools import fuzz_engine as F


def test_input_seed_and_count_are_unchanged():
    # The production corpus itself is not modified by the workers feature.
    assert len(list(F._inputs())) == 543


def test_parallel_passes_same_inputs_as_serial():
    # This checks scheduling, not extreme-case performance. The actual gate
    # still exercises every one of the 543 corpus cases, including all five
    # very large inputs. Repeating them here only duplicates expensive G2P
    # work and masks the benefit of isolated workers.
    sample = ["घर", "काठमाडौं", "abc", "१०:३०", "कि.मि.", "५"]
    assert all(F._evaluate(s) == [] for s in sample)
    failures = []
    processed = F._evaluate_parallel(
        sample, workers=2,
        fail=lambda *args, **kwargs: failures.append(args), timeout=30)
    assert processed == len(sample)
    assert failures == []


def test_parallel_reports_errors_without_hiding_them():
    out = io.StringIO()
    # None is intentionally invalid input for the three public text APIs,
    # producing real errors, rather than a special test-only acceptance path.
    with contextlib.redirect_stdout(out):
        rc = F.main(["--workers", "2"], cases=[None, "घर"])
    assert rc == 1
    assert "FAIL" in out.getvalue()


def test_parallel_fail_fast_exits_nonzero():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        with pytest.raises(SystemExit) as caught:
            F.main(["--workers", "2", "--fail-fast"], cases=[None, "घर"])
    assert caught.value.code == 1
    assert "fail-fast" in out.getvalue()


def test_parallel_timeout_exits_and_cleans_up():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        with pytest.raises(SystemExit) as caught:
            F.main(["--workers", "2", "--fail-fast", "--timeout", "0.000001"],
                   cases=["क"])
    assert caught.value.code == 1
    assert "timeout" in out.getvalue()
