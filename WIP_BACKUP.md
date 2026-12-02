# Work in progress — snapshot backup

This branch is a **backup snapshot** of active, uncommitted development work.
It is not a release. It exists so the current state is not lost between sessions.

- Engine accuracy on the 3,684-word Gold set: **92.8%** (rule path 93.0%, morphology 81.7%; lexicon path 100%).
- Measured with `python3 tools/measure_gold_accuracy.py` on this tree.
- `main` (v1.0 initial release) is left untouched; this work lives on branch `wip-2026-12-02`.

Known open items before this can ship:

1. 56 Gold rows in `data/gold/gold.tsv` have stale `ipa` cells (glide removed from `phones` only), so `nspc --self-check` exits 1.
2. `tools/gate_baseline.py` pins the old Gold digest; the daily resolver loop would reject this state.
3. 7 क्ष test expectations use decomposed IPA characters and fail on comparison.
4. `websockets` is missing from the declared `dev` extra.
