# -*- coding: utf-8 -*-
"""
tests/test_registry_consistency.py
==================================
Audit 3.7 (safe part). The attached-form / postposition knowledge is declared
in several places; two hazards the review found were:

  * `u5_reference._POSTPOSITIONS` is an import-time COPY of
    `rules._POSTPOSITIONS` — it must not drift from the source; and
  * `composition._rules_postpos_union()` was memoised on the function object,
    so it FROZE after first use and later registry edits were invisible
    (the "unlocatable sixth split source").

These guards pin both: the copy matches, and the union is computed live (so a
registry edit is reflected immediately).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import rules as _rules              # noqa: E402
from nspc.core import u5_reference as _u5          # noqa: E402
from nspc.core import composition as _comp         # noqa: E402


def test_u5_postposition_copy_matches_source():
    assert set(_u5._POSTPOSITIONS) == set(_rules._POSTPOSITIONS), (
        "u5_reference._POSTPOSITIONS drifted from rules._POSTPOSITIONS"
    )


def test_union_equals_the_two_registries():
    union = _comp._rules_postpos_union()
    expect = set(_rules._POSTPOS_SET) | set(_rules._MORPH_POSTPOSITIONS)
    assert union == expect, (
        "postpos union is not the live union of _POSTPOS_SET and "
        "_MORPH_POSTPOSITIONS"
    )


def test_union_is_not_frozen():
    """A registry edit must be visible on the next union call (regression
    guard for the memo-on-function freeze)."""
    sentinel = "\u0938\u093f\u0924ZZZ"
    _rules._MORPH_POSTPOSITIONS = frozenset(
        set(_rules._MORPH_POSTPOSITIONS) | {sentinel})
    try:
        assert sentinel in _comp._rules_postpos_union()
    finally:
        _rules._MORPH_POSTPOSITIONS = frozenset(
            x for x in _rules._MORPH_POSTPOSITIONS if x != sentinel)
