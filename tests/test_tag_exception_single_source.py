# -*- coding: utf-8 -*-
"""
tests/test_tag_exception_single_source.py
=========================================
TAG_EXCEPTION single-source invariant (production-readiness §14).

Whole-phone duplication was already removed: verified pronunciation overrides
live ONLY in data/gold/verified_lexicon.tsv (TOKEN_OVERRIDE), compiled at load
time. But the TAG_EXCEPTION tag knowledge currently exists in BOTH the lexicon
registry (rows with entry_kind=TAG_EXCEPTION) AND the hand-maintained
_curated() dict in nspc/core/lexicon.py.

Until the registry-only migration is done with zero output diff, this test
enforces the EXACT consistency between the two: the curated tag-behavior set
in lexicon.py MUST be identical to the registry's TAG_EXCEPTION rows. Any
drift fails loudly — the two sources can never silently diverge.
"""
import sys, os, csv
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import lexicon as _lex
from nspc.core import resources as _res


def _curated_tag_words():
    """Words whose tag behavior is curated in lexicon.py _load_curated()
    (tag-based entries, NOT seed and NOT gold token overrides)."""
    lx = _lex.Lexicon()
    return set(w for w, e in lx._entries.items()
               if not e.get("seed") and not e.get("gold_verified"))


def _registry_tag_words():
    """Words whose entry_kind is TAG_EXCEPTION in the registry."""
    path = _res.resource_path("verified_lexicon.tsv")
    words = set()
    with open(path, encoding="utf-8") as f:
        header = f.readline()
        cols = [c.strip() for c in header.lstrip("#").strip().split("\t")]
        for r in csv.DictReader(f, delimiter="\t", fieldnames=cols):
            if (r.get("entry_kind") or "").strip() == "TAG_EXCEPTION":
                words.add(r["word"])
    return words


def test_curated_tag_set_matches_registry():
    curated = _curated_tag_words()
    registry = _registry_tag_words()
    only_curated = sorted(curated - registry)
    only_registry = sorted(registry - curated)
    assert not only_curated, (
        "TAG_EXCEPTION words in lexicon.py _load_curated() but NOT in the "
        "registry (data/gold/verified_lexicon.tsv entry_kind=TAG_EXCEPTION): "
        "%s" % only_curated)
    assert not only_registry, (
        "TAG_EXCEPTION words in the registry but NOT in lexicon.py "
        "_load_curated(): %s" % only_registry)
    assert len(curated) == len(registry), (
        "curated=%d registry=%d" % (len(curated), len(registry)))


def test_curated_set_is_nonzero_and_bounded():
    """Sanity guard: the curated TAG_EXCEPTION set must be present (81 rows)
    and must NOT balloon — a large curated set would signal that verified
    exceptions are leaking back into code instead of the registry."""
    curated = _curated_tag_words()
    assert len(curated) >= 50, "curated tag set unexpectedly small: %d" % len(curated)
    assert len(curated) <= 150, "curated tag set unexpectedly large: %d" % len(curated)
