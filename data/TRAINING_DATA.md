# Nepali G2P training data

This directory holds the data used to train a neural Nepali G2P model. It is
**separate from engine tuning**: a row can be correct training data even when
the live engine still reads the word differently.

## Files

| File | Role | Rows |
|---|---|---|
| `gold/gold.tsv` | authoritative Gold (id, word, phones, ipa, schwa labels) | 3,721 |
| `gold/gold_extended.tsv` | review-derived training/reference rows with distinct provenance tiers; rebuilt from live inputs, never an alternate Gold | — |
| `gold/reviewed_reference.tsv` | only authoritative Gold plus explicit owner/audit decisions; excludes derived expansion and Silver agreement | — |
| `gold/Google Gold.tsv` | archived historical Silver comparison only; NOT read by the active builder and NEVER promoted by agreement | — |
| `verified/owner_rulings.tsv` | historical owner rulings (VERIFIED / CORRUPT) | 521 |
| `verified/owner_review_*.tsv` | per-session owner review verdicts | — |
| `verified/review_ledger.tsv` | append-only ledger of every reviewed word (KEEP / CORRECT / HOLD / CORRUPT) | — |
| `verified/automatic_reviews.tsv` | bounded machine confirmations and unresolved HOLDs; HOLD is excluded from training and no word is treated as reviewed merely by engine agreement | — |
| `verified/owner_conflicts.tsv` | owner readings that did **not** override Gold or a later ruling; kept for the record | — |
| `verified/corpus_quarantine.tsv` | operational HOLD cases encountered during native fault isolation; **never** automatic pronunciation labels or training references | — |

## Precedence

1. `gold.tsv` rows are emitted byte-for-byte and are never overwritten.
2. Owner rulings and the review ledger (`owner_ruling`, `owner_correction`,
   `owner_confirmation`, `owner_target`).
3. Derived rows: inflections, compounds, converbs, variants,
   bounded `auto_rule_confirmation` structural observations, governed lexicon
   rows and numerals. These are derived annotations, not human Gold.
4. Historical Google/Silver agreement is excluded from the active build;
   its known errors do not become labels through engine agreement.

`reviewed_reference.tsv` is an intentionally smaller export, produced by
`tools/export_reviewed_reference.py`. It is useful when a downstream model
needs explicit reviewed rows. Authoritative Gold is unchanged; retaining the
trained neural model does not imply retraining on these additions.

A `CORRUPT` or `HOLD` verdict removes the word from the training set. A
correction target (`correction_of`) is added so the model learns the real word
(e.g. `उर्फेर` → `उफ्रेर`).

## Invariants (enforced by `tests/test_gold_extended_20261210.py`)

- one schema, one row per word;
- every Gold row present exactly;
- every **derived** row equals the live engine output (owner rows may differ by
  design — that is the correction);
- every phone token is in `nspc.core.inventory.VALID`;
- stale variant corruptions, numeral losses, and converb-final-/a/ regressions
  stay absent.

## Workflow

Add a review (owner or audit agent):

```powershell
python tools\record_review.py --file new_review.tsv      # validate + append
python tools\build_gold_extended.py                      # rebuild WITHOUT Silver
python tools\export_reviewed_reference.py                 # explicit reference export
python -m pytest tests\test_gold_extended_20261210.py -q  # guard
```

`new_review.tsv` header: `word  verdict  reading  note  correction_of  [source]`.

Engine fixes accepted during an audit round already reach the training set:
the applier writes them to `nspc/data/verified_lexicon.tsv`, and the builder
re-emits governed lexicon rows.

A bounded Gold-host case ending (`automatic_rule_confirmation`) may instead
use `tools/incremental_training.py`. It verifies the complete phoneme sequence
against both the authoritative host and the live engine, then atomically adds or
deduplicates only that case row. It does not rewrite owner rulings or require a
whole-corpus rebuild for an independent addition. Explicit corrections still
use the complete reviewed rebuild. A crash outside a traceable word, or on a
protected word, stops acceptance; it is not silently converted into training data.

`HOLD` rows are the only reviewed words that wait: they are recorded in full
but excluded until the conflict is resolved.
