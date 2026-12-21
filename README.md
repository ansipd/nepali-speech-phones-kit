# Neural-experimental companion

This branch preserves the original neural G2P engine, bundled model weights,
training sources and validation fixtures. It is **not** the primary toolkit
branch. The improved deterministic NSPC engine is maintained in `main`.

Its models are not silently mixed into the ordinary production pipeline of
`main`, and its older rule-prior test expectations are not promoted as new
Gold truth. It preserves the historical implementation for separate neural
research, not as evidence of an unseen-word accuracy improvement.

The historical README below describes this companion implementation, not the
new synchronized main engine.

---

# NSPC-Kit — Nepali Speech Phones Kit

Rule-based grapheme-to-phoneme (G2P) frontend for **Standard Nepali**. Takes
Devanagari text (with Latin code-switch) and emits a canonical phoneme token
sequence for TTS training. No trained model, no external phonemizer, no
dictionary lookup required at runtime for OOV words.

- **Version:** 1.1.0
- **Python:** >= 3.10
- **Runtime dependencies:** none
- **License:** MIT

## Why this exists

eSpeak's Nepali (`ne`) voice is defective. This kit is a clean-room
replacement: a single deterministic pipeline from orthography to a small,
explicitly documented phone inventory.

Two design commitments follow from that:

1. **One shared pipeline.** Every consumer — the CLI, the validation tools and
   the tests — goes through `nspc.core.text.phonemize_text`. There is exactly
   one production path.
2. **Determinism.** Canonical pronunciation is deterministic by owner ruling.
   Where the orthography is genuinely ambiguous, the decision is recorded in
   data (a lexicon row or a documented rule), never left to a heuristic that
   varies by call.

## Install

```bash
pip install .
```

Runtime data ships inside the package (`nspc/data/*.tsv`) and is located via
`importlib.resources`, so an installed wheel is self-contained.

For development:

```bash
pip install -e ".[dev]"     # pytest + build
python -m pytest -q
```

## Usage

### Command line

```bash
nspc --text "नमस्ते संसार" --format ipa
# नमस्ते -> n ə m ə s t̪ e
# संसार -> s ə n s aː r

nspc --text "विकास" --format json
nspc --file sentences.txt --format json
nspc --tokens-file                 # print the canonical inventory
nspc --debug-clr --text "नमस्ते"   # CLR decision trace (does not change output)
nspc --self-check                  # validate a production release (PASS/FAIL)
```

### Python

```python
from nspc import phonemize_word, phonemize_text

phonemize_word("नमस्ते")           # ['n', 'a', 'm', 'a', 's', 't', 'e']
phonemize_text("नमस्ते संसार")     # per-occurrence records with context
```

`phonemize_text` returns one record per token occurrence, carrying the surface
text, canonical tokens, the resolved branch, and an `oov` flag — context is
resolved per occurrence, so the same surface form can differ by position.

## The canonical inventory

48 tokens, defined in `nspc/core/inventory.py` — the single source of truth.
Every emitted token must be a member; adapters translate tokens to
engine-specific symbols and never invent new ones.

Deliberate collapses for spoken Kathmandu Nepali:

| collapse | why |
|---|---|
| श ष स → `s` | spoken Nepali has one sibilant |
| ञ → `n` | no /ɲ/ phoneme |
| ः → ∅ | visarga is silent |
| इ/ई → `i`, उ/ऊ → `u` | length is not contrastive |
| व → `b` or `w` | never /ʋ/ |

Kept distinct:

| kept | why |
|---|---|
| `n` vs `N` | dental न vs retroflex ण are audibly distinct. **Place is orthographic**: written न is always `n`, written ण is always `N`, in every position |
| `a` vs `a:` | length IS contrastive for a (आमा ≠ अम्मा) |
| क्ष, ज्ञ | realised as their parts via `CLUSTER_MAP` |

Anusvara (ं) is handled by a **separate** mechanism from nasal place: it
assimilates to a following stop (`कंठ` → `k a N Th a`).

## Pipeline

```
text
 └─ normalize        NFC, ZWJ/ZWNJ, punctuation, mixed-script split
     └─ tokenize     one record per occurrence, with prev/next context
         └─ CLR      Contextual Lexical Resolution (per-occurrence disambiguation)
             └─ lexicon / rules
                 ├─ verified_lexicon.tsv   labelled pronunciation exceptions
                 ├─ U5 (u5_reference.py)   final-schwa decision, branch-tagged
                 └─ rules.py               segmental realisation + joins
                     └─ canonical tokens → adapters (IPA / JSON)
```

Key modules:

| module | role |
|---|---|
| `nspc/core/text.py` | the one public pipeline |
| `nspc/core/normalize.py` | text normalisation, tagging |
| `nspc/core/rules.py` | segmental rules, compound joins, schwa realisation |
| `nspc/core/u5_reference.py` | final-schwa branch logic (C0–C6 families) |
| `nspc/core/lexicon.py` | seed + verified lexicon, OOV fallback |
| `nspc/core/inventory.py` | canonical token set and IPA mapping |
| `nspc/core/schema.py` | data validation for the lexicon and the Gold |

## The authoritative Gold

`data/gold/gold.tsv` (3,684 rows) is the user-reviewed pronunciation truth:

```
id | word | phones | ipa | schwa_labels
```

- `phones` — space-separated canonical tokens (single-spaced)
- `schwa_labels` — one label per consonant carrying a **full** (live, inherent)
  schwa slot, in order; `1` = retained, `0` = deleted

Standing policy: **Gold is evidence, not engine output.** When production
disagrees with the Gold, investigate the engine first — do not rewrite the
Gold to match the engine.

Current state (2026-10-27): **3,684 / 3,684 = 100.0%**, allowlist still empty.
The 3,566-row / 507-test figures below are the frozen v1.0 milestone, kept for
the record.

## The word list (lexicon)

`nspc/data/verified_lexicon.tsv` — **9,577 rows**. Each row is one word plus the
pronunciation that word must have. Before the rules run, the pipeline looks the
word up here, and a hit wins over the rules. That is all a row does.

A row also records **who vouched for that reading**. This is bookkeeping only:
the engine reads every row the same way and never consults the label when it
decides a pronunciation. The label says where a reading came from — not whether
to believe it.

| label | rows | what it means in plain words |
|---|---|---|
| `YES` | 1,360 | a human decision stands behind this word — your ear, a Gold row, or a documented audit. Not machine output |
| `AUTO` | 8,106 | the machine produced it and accepted it (the autonomous loop). Reviewed in bulk and expected to be right 90–100% of the time, but nobody listened to *this particular* word |
| `LEGACY` | 111 | old curated entries that carry grammar tags only and have no pronunciation written down |

Honest breakdown of the 1,360: **509 were heard by a human** (Gold rows, the
owner's OOV batches, native rulings); **846 come from documented systematic
decisions** — 726 of them the व → w retirement upgrade, plus audit and sweep
findings; **5 were added 2026-10-27** — 3 reference-derived joins and 2 owner
rulings. None of the three groups is machine output, which is what separates
them from `AUTO`.

**Owner ruling (2026-10-27): the word list is used at full trust.** `AUTO` does
not mean "suspect" and is not a reason to change a reading — it means "trusted,
but not heard by a human ear". Gold stays the only 100%-by-ear source, and the
engine's accuracy is measured against Gold alone.

## Loan words

An English loan is **transliterated**, not run through the Nepali rules. The
written form already carries the vowels, and the Nepali schwa rules do not apply
to it — so a loan's final consonant has no vowel, and a loan's consonant cluster
is not broken by an epenthetic vowel.

| written | read | not |
|---|---|---|
| सर्ट | `s a r T` (sart) | sarta |
| लिस्ट | `l i s T` (list) | lista |
| सर्टलिस्टेड | `s a r T l i s T e D` (sart-listed) | sarṭalisṭeḍ |
| बोर्ड | `b o r D` (bord) | borda |
| फिल्म | `ph i l m` (film) | filma |

Loans are recognised from their clusters — र्ट, र्ड, ड्र, ल्ड
(`rules._ENGLISH_LOAN_MARKERS`) — plus the per-word rows in the word list. सर्ट
and शर्ट are covered by र्ट.

### Auditing

```bash
python tools/audit_gold_vs_mapping.py --write   # does the Gold follow the mapping?
python tools/measure_gold_accuracy.py           # how accurate is the engine, and why not?
```

- `audit_gold_vs_mapping.py` derives the expected consonant skeleton from each
  word's letters and DP-aligns it against the phones. It catches mapping
  errors the engine *shares* with the Gold, which a plain diff cannot see.
  Writes `audit/GOLD_MAPPING_AUDIT.md`.
- `measure_gold_accuracy.py` reports Gold agreement split by resolution path
  (lexicon / rule / morph) and classifies every disagreement by error type.

The documented, reviewed Gold-vs-engine differences live in
`tests/gold_engine_differences.py`. Every disagreement must be listed there or
`tests/test_gold_derived_consistency.py` fails — so any engine change that
breaks a Gold row is a visible, reviewable event.

The engine agrees with the Gold on **100% of rows (3,684 / 3,684)** as of
2026-10-27, with a **zero-length allowlist** — every disagreement has been
resolved in data or rules, not suppressed. The development audit trail (change
ledger, engine review, per-change before/after captures) is deliberately not
shipped in this repository; it is archived next to it.

## Local CI — the v1.0 regression gate

This is a local, unpublished project, so continuous integration is a
**local safeguard** rather than a hosted workflow. The gate runs the full test
suite and then the fuzz engine, and exits non-zero on the first failure.

```bash
# Windows
run_tests.bat

# POSIX / Git Bash
./run_tests.sh

# point at a specific interpreter (e.g. a virtualenv)
PYTHON=/path/to/python ./run_tests.sh
```

The two steps are exactly:

```bash
python -m pytest -q
python tools/fuzz_engine.py --fail-fast --timeout 900
```

`fuzz_engine.py` returns a non-zero exit code on any crash, unhandled exception
or non-canonical output (`--fail-fast` aborts on the first one), and its
`--timeout` arms a wall-clock watchdog that dumps the stacks and exits non-zero
if the run wedges.

A **Git pre-commit hook** (`.git/hooks/pre-commit`) delegates to the same
runner, so a failing suite or fuzz blocks the commit automatically. Bypass it
only in an emergency with `git commit --no-verify`.

### v1.0 benchmark (historical milestone)

The **v1.0 stable benchmark** was the first fully-locked release milestone
(2026-09-19). It is kept here for the record; the current figures are the ones
quoted above.

| metric | value |
|---|---|
| Gold accuracy | **3,566 / 3,566 = 100.0%** |
| Allowlist (suppressed disagreements) | **0** |
| Test suite | **507 passed**, 2 skipped, 1 xfailed |
| Fuzz campaign | **543 inputs, 0 crashes, 0 hangs** |
| Self-check | **PASS** |

## Testing

```bash
python -m pytest -q
python -m nspc.cli --self-check
```

`--self-check` validates the runtime resources, the lexicon, the canonical
inventory, the Gold schema and a set of smoke words, and prints `RESULT: PASS`
or `FAIL`.

For the complete gate (tests **and** fuzzing), use `run_tests.bat` /
`run_tests.sh` — see [Local CI](#local-ci--the-v10-regression-gate) above.

## Layout

```
nspc/              the package
  core/            pipeline, rules, lexicon, inventory, schema
  data/            runtime TSVs (lexicon, hosts, standalone words)
  cli.py           command line frontend (no linguistic rules)
data/gold/         the authoritative Gold
audit/             harvest working folder (corpus snapshot, pending queue)
tools/             the gate, the fuzz engine and the harvest pipeline
tests/             test suite
run_tests.bat      local CI gate (Windows)
run_tests.sh       local CI gate (POSIX / Git Bash)
```

The repository carries a single release commit. The development history and the
per-change audit trail are archived outside the repository.

## License

MIT. See `LICENSE`.
