# -*- coding: utf-8 -*-
"""
tests/test_lexicon_load_diagnostics.py
======================================
Audit P2-4 d/e: the lexicon loaders used to drop malformed rows and duplicate
seed words with NO signal. They now record a bounded sample + total and warn
once per process. This test exercises both diagnostics without leaking the
module-level counters into other tests.
"""
import os
import sys
import warnings

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import lexicon as _lex      # noqa: E402


def _snapshot():
    return (_lex._MALFORMED_LEXICON_COUNT, list(_lex._MALFORMED_LEXICON_SAMPLE),
            _lex._DUPLICATE_SEED_COUNT, list(_lex._DUPLICATE_SEED_SAMPLE),
            set(_lex._LOAD_DIAG_WARNED))


def _restore(s):
    _lex._MALFORMED_LEXICON_COUNT = s[0]
    _lex._MALFORMED_LEXICON_SAMPLE[:] = s[1]
    _lex._DUPLICATE_SEED_COUNT = s[2]
    _lex._DUPLICATE_SEED_SAMPLE[:] = s[3]
    _lex._LOAD_DIAG_WARNED.clear()
    _lex._LOAD_DIAG_WARNED.update(s[4])


def test_record_helpers_track_sample_and_total():
    snap = _snapshot()
    try:
        m0 = _lex._MALFORMED_LEXICON_COUNT
        _lex.record_malformed_lexicon_row(7, 3)
        assert _lex._MALFORMED_LEXICON_COUNT == m0 + 1
        assert (7, 3) in _lex._MALFORMED_LEXICON_SAMPLE

        d0 = _lex._DUPLICATE_SEED_COUNT
        _lex.record_duplicate_seed("परीक्षण")
        assert _lex._DUPLICATE_SEED_COUNT == d0 + 1
        assert "परीक्षण" in _lex._DUPLICATE_SEED_SAMPLE
    finally:
        _restore(snap)


def test_duplicate_seed_word_warns(tmp_path):
    snap = _snapshot()
    try:
        seed = tmp_path / "seed.tsv"
        seed.write_text(
            "word\tpos\torigin\tbranch\tpred\n"
            "गर\ta\t\tC6\tY\n"
            "गर\ta\t\tC6\tN\n",   # duplicate: first wins, second ignored
            encoding="utf-8")
        # deterministic: no prior duplicate seen, warn flag clear
        _lex._DUPLICATE_SEED_COUNT = 0
        _lex._DUPLICATE_SEED_SAMPLE[:] = []
        _lex._LOAD_DIAG_WARNED.discard("dup")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            _lex.Lexicon(path=str(seed))
        assert _lex._DUPLICATE_SEED_COUNT >= 1
        msgs = [str(w.message) for w in caught
                if issubclass(w.category, RuntimeWarning)]
        assert any("duplicate word" in m for m in msgs), msgs
    finally:
        _restore(snap)
