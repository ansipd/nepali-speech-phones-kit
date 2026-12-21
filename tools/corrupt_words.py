# -*- coding: utf-8 -*-
"""Corrupt-word registry (owner rulings).

Single source of truth: ``audit/loop/CORRUPT_WORDS.tsv``
(``word <TAB> reason <TAB> ruled``).

A corrupt word is OCR/typo noise, NOT a lexical item. The owner ruled that
such a word must never be pinned into the lexicon/Gold and must never
re-enter an audit review pool (it must not be "passed as correct" either).
Both properties are enforced at the two entry points:

  * ``continuous_audit.build_heldout`` / ``make_owner_sample`` -- exclude it
    from the review pool;
  * ``apply_oov_attemptB`` -- refuse to pin it.

Keeping the list in one committed TSV means a fresh clone keeps the ruling
(the local ``audit/daily_judgements.tsv`` history is not tracked).
"""
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORRUPT = os.path.join(ROOT, "audit", "loop", "CORRUPT_WORDS.tsv")


def load(path=CORRUPT):
    """Return the set of owner-ruled corrupt words (empty when absent)."""
    if not os.path.isfile(path):
        return set()
    out = set()
    with io.open(path, encoding="utf-8-sig") as fh:
        for k, line in enumerate(fh):
            if k == 0 or not line.strip() or line.startswith("#"):
                continue
            p = line.rstrip("\n").split("\t")
            if p and p[0].strip():
                out.add(p[0].strip())
    return out
