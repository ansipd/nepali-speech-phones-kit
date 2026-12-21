# Swar-borrowed G2P evaluation improvements (2026-12-20)

## Source and licensing

Reviewed the public `arjanchaudharyy/swar` repository (MIT License,
Copyright (c) 2026 Naamche Labs) as a design reference for Nepali G2P/TTS
tooling. No code or data was copied into this repository. The only shared
data is the upstream Google Nepali lexicon that both projects consume under
its own license. The implementation below was written from scratch for
NSPC's canonical token inventory and existing frozen-unseen benchmark.

## Borrowed ideas implemented

### 1. Shared-phone-view evaluation with explicit fold layers

Inspired by Swar's `pipeline/eval_g2p.py`, which maps both the reference and
hypothesis phone strings onto one shared token view and reports word
accuracy plus an error breakdown. NSPC already reported strict and
owner-ruled b<->w accuracy; `tools/unseen_error_taxonomy.py` now adds
transparent, cumulative diagnostic folds so convention mismatches can be
separated from genuine engine errors:

| layer | matches / 8,000 | % |
|---|---|---:|
| strict raw exact | 6,946 | 86.83% |
| `owner_bw` (owner b<->w free variation; benchmark headline) | 6,996 | 87.45% |
| `+ksha` (क्ष orthographic-convention fold) | 7,029 | 87.86% |
| `+nasal_h` (सिंह-type `ng h` / `m h` fold) | 7,036 | 87.95% |
| `+loan_final_schwa` (optional final /a/; diagnostic floor only) | 7,473 | 93.41% |

These layers are diagnostic only. They do not modify the engine, lexicon,
Gold or Silver, and the official headline remains the owner-ruled 87.45%
from `tools/benchmark_unseen.py`. The `loan_final_schwa` layer reflects the
owner's existing "loan final/coda schwa is lexicon-only" ruling and must
never be treated as permission for a blanket rule.

### 2. Structural error taxonomy

Inspired by Swar's error classifier (`extra/missing final/medial schwa`,
single substitution, insertion, deletion, multiple). On the current frozen
8,000-word unseen batch, the 1,004 residual errors at the official
`owner_bw` layer break down as:

| class | count | share of errors |
|---|---:|---:|
| final schwa extra in engine | 371 | 37.0% |
| final schwa missing in engine | 65 | 6.5% |
| medial schwa extra in engine | 20 | 2.0% |
| medial schwa missing in engine | 404 | 40.2% |
| single phone substitution | 17 | 1.7% |
| non-schwa insertion | 13 | 1.3% |
| non-schwa deletion | 40 | 4.0% |
| multi-token replacement | 7 | 0.7% |
| multiple edit blocks | 67 | 6.7% |

Top single substitutions are nasal-place differences (`m->n` 7, `m->ng`
7, `n->m` 2). Non-schwa deletions are dominated by the documented क्ष
convention (`ch y` vs `k ch`), which is already represented by the
diagnostic fold above.

## Outcome

- Engine/lexicon/Gold outputs are unchanged; the official unseen score
  remains 87.45% (flat across the last sixteen gated ACCEPT batches).
- The diagnostic quantifies a large convention floor: 93.41% under
  convention + loan-final-schwa folds, leaving 527 residual rows (mostly
  medial schwa placement/lexical compounds) for future rule investigation.
- No zero-contradiction rule candidate emerged from the residual taxonomy
  this round; one-off pins would only raise lexicon census, not frozen
  unseen accuracy.
- Ideas reviewed but not implemented (require licenses/resources or model
  infrastructure beyond this repository): ASR-in-the-loop pronunciation
  respelling miners, English/code-switch evaluation corpora with
  attribution, and Ampixa minimal-pair/phone-alias resources.

## Tests

`tests/test_unseen_error_taxonomy_20261220.py` covers fold-layer
semantics, taxonomy classes, residual-layer behavior, and the CLI contract.
