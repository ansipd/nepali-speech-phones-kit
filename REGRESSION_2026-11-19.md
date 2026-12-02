# Regression record — 2026-11-19

This file records the before/after checks for the approved fixes. The engine
changes are in `nspc/core/mixed_script.py`, `normalize_text.py`, `numbers.py`
and `text.py`; the measurement changes are in `tools/`.

## 1. Full test suite

| run | result |
|---|---|
| before | 1,102 passed, 2 skipped, 1 expected failure, 256.29 s |
| after | **1,109 passed, 2 skipped, 1 expected failure, 172.12 s** |

The 7 new tests are in `tests/test_english_and_currency.py`. One existing
expectation was updated: `tests/test_clr_adversarial.py` used to pin the old
broken output `dance -> डअण्चए`; it now pins the corrected `dance -> डान्स`.
No accuracy gate, Gold row, or owner ruling was relaxed.

## 2. Frozen output snapshot

A snapshot of 74,404 rows was captured before any change and again after:

* 60,000 random words from the news corpus,
* every word in `data/gold/gold.tsv`,
* every word in the packaged word list,
* 50 English / mixed-script probes,
* 30 number, date and currency probes.

Result:

* **0 of 60,000 corpus rows changed**
* **0 of 3,684 Gold rows changed**
* 35 English probes changed (all intentional — the old output was broken)
* 4 number probes changed (all intentional — dot date and currency)
* 9 English label rows inside the seed data changed (those rows are
  statistics labels such as `TOTAL`/`Nouns`, not Nepali words)
* 0 crashes, 0 empty readings, 0 invalid phone tokens after the change

## 3. Fuzz

| run | result |
|---|---|
| before | 543 pathological inputs, 0 crashes, 30.1 s |
| after | 543 pathological inputs, **0 crashes**, 20.1 s |

## 4. Accuracy — two honest numbers

`python tools/measure_gold_accuracy.py` now reads the same pipeline users get
and prints both numbers:

| mode | before | after |
|---|---|---|
| with word list | tool said 3,673/3,684 (99.7%) because it could not read digits | **3,684/3,684 = 100.0%** |
| rules only | 3,416/3,684 = 92.7% (measured by ablation) | **3,416/3,684 = 92.7%** (now printed by the tool) |

## 5. Unseen words

`python tools/benchmark_unseen.py` scores a fixed 8,000-word sample of words
that are in neither the Gold nor the word list:

| run | exact match |
|---|---|
| before | 6,871 / 8,000 = 85.89% |
| after | **6,871 / 8,000 = 85.89%** |

The per-word result file is byte-identical before and after. This is expected
and desirable: the approved fixes target English/mixed input, currency and
dot dates, not the Nepali schwa system.

## 6. What deliberately did not change

Anusvara, क्ष, the `…ाए` glide, number ranges, text-mode minus, mobile `नौं`,
dash-format dates, clock times, `Dr.`/`Mr.`, ₹ and `रु.`, and the entire
schwa system. The last one has its own review: `SCHWA_AUDIT_2026-11-19.md`.
