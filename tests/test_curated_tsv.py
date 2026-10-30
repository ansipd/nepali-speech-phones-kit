# -*- coding: utf-8 -*-
"""
tests/test_curated_tsv.py
=========================
Phase 3.4 of the 2026-09-14 engine review.

The ~113 hand-curated lexicon entries used to be a Python dict literal inside
`lexicon._load_curated`. They now live in the packaged TSV
`nspc/data/curated_lexicon.tsv` (the single source of truth, validated by
`tools/export_curated_lexicon.py`). This test guards the schema/round-trip so
a bad edit to the TSV cannot silently mis-tag a curated word.

The full behavioural equivalence (all 1987 loaded entries byte-identical
before/after the move) was verified at refactor time; the suite-wide Gold
consistency test keeps it that way for every Gold word.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import lexicon as _lex      # noqa: E402
from nspc.core import resources as _res    # noqa: E402

# Representative curated entries and their exact loaded shape (a mix of the
# tag classes and of note/no-note rows). Values captured post-refactor.
EXPECTED = {
    "पार्क":     {"branch": "C5", "retain": False,
                  "tags": {"foreign": True, "donor_schwa": False}},
    "इन्चार्ज":  {"branch": "C5", "retain": False,
                  "tags": {"foreign": True, "donor_schwa": False}},
    "सेर":      {"branch": "C6", "retain": False, "tags": {"tatsama": True}},
    "बेर":      {"branch": "C6", "retain": False, "tags": {"native": True}},
    "मोबाइल":    {"branch": "C5", "retain": False,
                  "tags": {"foreign": False, "donor_schwa": False}},
}


def test_curated_resource_present():
    p = _res.resource_path("curated_lexicon.tsv")
    assert os.path.exists(p) and os.path.getsize(p) > 0, p


def test_curated_entries_loaded_with_expected_shape():
    lx = _lex.default()
    bad = []
    for w, want in EXPECTED.items():
        e = lx._entries.get(w)
        if e is None:
            bad.append((w, "missing"))
            continue
        got = {"branch": e.get("branch"), "retain": e.get("retain"),
               "tags": e.get("tags")}
        if got != want:
            bad.append((w, got, want))
    assert not bad, "curated TSV round-trip mismatch: %s" % bad


def test_curated_rows_all_reach_entries():
    """Every word in the TSV must exist in the loaded lexicon (a parse failure
    that drops rows would otherwise be invisible)."""
    import io
    lx = _lex.default()
    p = _res.resource_path("curated_lexicon.tsv")
    words = []
    for line in io.open(p, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        words.append(line.split("\t", 1)[0].strip())
    assert words, "curated TSV parsed to zero rows"
    missing = [w for w in words if w not in lx._entries]
    assert not missing, "curated TSV rows not loaded: %s" % missing[:10]
