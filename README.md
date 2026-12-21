# NSPC-Kit — Nepali Speech Phones Kit

Rule-based grapheme-to-phoneme (G2P) frontend for **Standard Nepali**. Takes
Devanagari text (with Latin code-switch) and emits a canonical phoneme token
sequence for TTS training. No external phonemizer is required at runtime for
OOV words. Optional trained neural models are available explicitly; they never
replace the deterministic default pipeline.

- **Version:** 1.1.0
- **Python:** >= 3.10
- **Runtime dependencies:** none
- **License:** MIT

The primary `main` branch of this repository keeps the **deterministic
NSPC rule engine**. Neural code and trained artifacts are retained, but
require an explicit choice. They are not a silent default G2P policy, an
accuracy replacement, or an automatic source of training labels.

The original neural frontend is preserved on the separate
[`neural-experimental`](https://github.com/ansipd/nepali-speech-phones-kit/tree/neural-experimental)
branch, including its training sources, model weights, and original test files.
This avoids mixing the newer primary rules with older frontend-dependent tests.
If you want the primary speech-phones kit, use the normal `main` branch.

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

Runtime data ships inside the package (`nspc/data/*.tsv`), neural models are
included (`nspc/data/*.b64`), and `importlib.resources` locates both so an
installed wheel is self-contained.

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
text, canonical tokens, the resolved branch, tags, occurrence context, and
`punct_after`/`pause` metadata for a TTS adapter. Punctuation never becomes a
phone; `pause` is `none`, `short` or `long`.

## Optional neural backends

The default `nspc` APIs above stay deterministic. The repository also retains
two **explicitly selected, experimentally separate** neural components:

- `nspc.core.pure_neural_g2p`: standalone neural inference with supplied model
  bundles, plus its pure-Python fallback.
- `nspc.core.neural_g2p`: optional neural refinement from a deterministic
  rule prior.

Refinement is **off by default**. Opt in with `use_neural=True` at the lexicon
API or `NSPC_ENABLE_NEURAL=1` for that explicit process. `NSPC_DISABLE_NEURAL=1`
remains an ordinary-mode disable. Calling an experimental model directly
always requires a deliberate loader/inference call. See
[`nspc/neural/README.md`](nspc/neural/README.md) for direct usage, backend
limitations, packaging, and the separate training/evaluation boundary.

```python
from nspc.neural import load_pure_neural
model = load_pure_neural()             # explicit selection only
assert model is not None
print(model.phonemize_word("नमस्ते"))
```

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
             └─ tokenize     per occurrence; punctuation and pause metadata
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

`data/gold/gold.tsv` (3,721 rows) is the user-reviewed pronunciation truth:

```
id | word | phones | ipa | schwa_labels
```

- `phones` — space-separated canonical tokens (single-spaced)
- `schwa_labels` — one label per consonant carrying a **full** (live, inherent)
  schwa slot, in order; `1` = retained, `0` = deleted

Standing policy: **Gold is evidence, not engine output.** When production
disagrees with the Gold, investigate the engine first — do not rewrite the
Gold to match the engine.

Current state (2026-12-21): **3,721 / 3,721 = 100.0%**, allowlist still empty.
The 3,566-row / 507-test figures below are the frozen v1.0 milestone, kept for
the record.

## The word list (lexicon)

`nspc/data/verified_lexicon.tsv` — **14,557 rows**. Each row is one word plus the
pronunciation that word must have. Before the rules run, the pipeline looks the
word up here, and a hit wins over the rules. That is all a row does.

A row also records **who vouched for that reading**. This is bookkeeping only:
the engine reads every row the same way and never consults the label when it
decides a pronunciation. The label says where a reading came from — not whether
to believe it.

| label | what it means in plain words |
|---|---|
| `TOKEN_OVERRIDE` | one stored token pronunciation; presence is not proof of external accuracy |
| `TAG_EXCEPTION` | curated grammatical tags rather than an independent pronunciation ruling |

Provenance remains necessary for review and training. Labels are not a licence
to auto-promote engine output into Gold. The recorded review ledger separates
KEEP/CORRECT from HOLD/CORRUPT, and `gold_extended.tsv` retains its different
annotation tiers. `tools/export_reviewed_reference.py` exports only Gold and
explicit owner/audit reviews, excluding raw Silver agreement and generated
lexicon expansions. See `audit/heldout/PROTOCOL.md` and `data/TRAINING_DATA.md`.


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

The engine agrees with the Gold on **100% of rows (3,721 / 3,721)** as of
2026-12-21, with a **zero-length allowlist** — every disagreement has been
resolved in data or rules, not suppressed. The development audit trail (change
ledger, engine review, per-change before/after captures) is deliberately not
shipped in this repository; it is archived next to it.

## Local CI — the v1.0 regression gate

This public repository uses **local CI safeguards**, not a hosted CI claim.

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

The **local project gate** is a pre-commit safeguard. The unattended worker
runs this full gate **explicitly** before its scoped commits, even when a clean
clone has no `.git/hooks/pre-commit` installed. Local hooks can delegate to the
same runner for manual commits. Parallel tests use `pytest-xdist` when the
`dev` extra provides it; serial execution and the complete fuzz corpus remain
required fallbacks. Coverage is never reduced for a timeout.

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
  cli.py           command line frontend (no linguistic rules)
  core/            normalization, CLR, lexicon, rules and text pipeline
  neural/          explicit experimental neural loaders (not the default)
  data/            runtime TSVs and preserved model bundles
  neural-legacy-tests/ preserved legacy neural fixtures (separate validation track)
data/gold/         the authoritative Gold
audit/             harvest working folder (corpus snapshot, pending queue)
tools/             the gate, the fuzz engine and the harvest pipeline
tests/             test suite
run_tests.bat      local CI gate (Windows)
run_tests.sh       local CI gate (POSIX / Git Bash)
```

`audit/corpus_vocabulary.txt` contains distinct candidate word observations;
it is not Gold. Large historical crawl logs, raw audit output and backup
archives remain local rather than being duplicated into the public toolkit.
The original upstream history and these curated release commits remain in Git.
The corpus/vocabulary rebuild tolerates a missing historical crawl archive,
so clean installations are not tied to the original workspace.

## Guarded corpus automation

The canonical entry point is `tools/autonomous_cycle.py` (or
`tools/forever_loop.py` as its compatibility launcher).

- Read fresh public-news vocabulary, generate observations, and preserve a
  review record. **Default operation is read-only.**
- Gold and the frozen held-out set remain read-only inputs.
- Bounded, independently anchored confirmations and unresolved HOLDs are
  retained in the review ledger. Previously reviewed cases do not block later
  news rounds. Ambiguous words never receive an invented native decision.
- Only explicit owner-recorded corrections can pass the guarded correction
  matrix. Apply, exact target verification, full gate and scoped commit are
  one rollback-protected transaction. Bounded Gold-host case endings update
  the derived dataset incrementally; unlike lexical corrections, those new
  rows do not require invalidating all historical derived rows.
- `data/verified/automatic_reviews.tsv` records machine structural provenance
  and unresolved HOLD cases, not owner or native-speaker authority. Only its
  supported confirmations can enter derived training; it is separate from
  explicit owner/audit judgments.
- `gold_extended.tsv` excludes automatic Google/Silver matches.
  `reviewed_reference.tsv` is the separate explicit-reference export.
- `tools/safe_corpus_rebuild.py` isolates a native-fatal unverified word,
  records it as HOLD in `data/verified/corpus_quarantine.tsv`, and retries
  without inventing a reading or production pin. Gold and explicit owner/audit
  rulings are never skipped. Ordinary errors and protected-word faults abort
  the rebuild; the quarantine is not training-reference data.
- `audit/loop/STOP` requests an orderly stop and is never automatically erased.

Before a continuous launch, run an actual read-only round and validate the
rollback and staging tests. The new process owns an isolated checkout; never
point the applying loop at a checkout containing unrelated work.

Validated worker rounds may publish to the project's `main` as an explicit
operation through `tools/publish_corpus_round.py`. Publication is never forced,
verifies the remote SHA, requires an unchanged protected Gold/held-out baseline,
and preserves the local validated commit on network, permission or divergence
failures (`audit/automation/publication.json`).

## License

MIT. See `LICENSE`.
