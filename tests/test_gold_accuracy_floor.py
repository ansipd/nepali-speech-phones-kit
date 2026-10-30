# -*- coding: utf-8 -*-
"""
tests/test_gold_accuracy_floor.py
=================================
Phase 4.2 of the 2026-09-14 engine review: a numeric accuracy FLOOR.

There was no numeric quality gate anywhere in the suite — the only threshold
was `assert len(curated) >= 50`. This test measures engine agreement with the
authoritative Gold (the same computation as
`tools/measure_gold_accuracy.py`, which is authoritative) and asserts a
minimum. It converts "did we regress?" from an act of faith into a measured
number.

The floor tracks the ratchet in `test_allowlist_ratchet.py`: a change that
adds Gold/engine disagreements will either be in the allowlist (caught by the
ratchet) or lower this accuracy (caught here).

2026-09-15 baseline: 3361 / 3566 = 94.25 %.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import lexicon as _lex      # noqa: E402
from nspc.core import resources as _res    # noqa: E402

# All Gold rows are covered (rules + frozen exceptions + सिंह CLR): 100%.
ACCURACY_FLOOR = 1.0


def _measure():
    lx = _lex.default()
    with open(_res.gold_path(), encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    total = 0
    ok = 0
    for r in rows:
        word = r["word"]
        gold = (r.get("phones") or r.get("phone") or "").strip()
        if not gold:
            continue
        # A numeral Gold row (२०८३, १५औं) is realised by the NUMBER module, not
        # by `lx.process` (which has no reading for a raw digit string), so it
        # is outside this lexicon-layer measurement. Skip it; the pipeline-level
        # check is `tools/run_gate.py` L1 (2026-10-11, §6 append).
        if any("\u0966" <= c <= "\u096f" for c in word):
            continue
        total += 1
        toks, _tags, _branch, _ret, _src = lx.process(word)
        if " ".join(toks) == gold:
            ok += 1
    return ok, total


def test_gold_accuracy_floor():
    ok, total = _measure()
    acc = 100.0 * ok / total
    assert acc >= ACCURACY_FLOOR * 100.0, (
        "Gold agreement dropped to %.2f%% (%d/%d) — below the %.1f%% floor. "
        "Investigate: a rule/lexicon change moved the engine away from Gold."
        % (acc, ok, total, ACCURACY_FLOOR * 100.0)
    )
