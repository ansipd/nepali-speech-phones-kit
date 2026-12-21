# Scoped Swar backport — implementation record

## Scope and authority

- Branch: `nspc-swar-structured-improvements`
- Starting head: `3bc8be4ed6689bae10b65a4b554b4b814a6da80d`
- Isolation: a separate worktree; no shared-checkout production writes.
- Structured version: `swar_text_v1`
- Donor under review: `arjanchaudharyy/swar@6385d4cc7993e8d65e99e97d0269d473c8d9067f`, MIT (actual root license checked).
- Canonical NSPC inventory, CLR/U5, morphology and lexicon precedence are unchanged. No neural model is included.

## Changes

1. `nspc/core/structured_text.py` recognizes URLs/emails, clock times, Latin SI units, and `+ & =` symbols before generic Roman conversion. Numeric digits remain for the existing `numbers.py` layer.
2. `nspc/core/mixed_script.py` adds seven explicitly attributed loan spellings: `feedback`, `deadline`, `section`, `expected`, `active`, `example`, `tough`.
3. `nspc/core/normalize.py` tags exactly `फिडब्याक` and `डेडलाइन` foreign, allowing the pre-existing loan-cluster code to realize them. It adds no general cluster heuristic or attached-form policy.
4. `pyproject.toml` and `nspc/data/licenses/SWAR-MIT.txt` ship the attribution/license with the implementation.
5. `tests/test_inspired_patterns.py` covers borrowed fixture cases, production-path wiring, canonical validity, idempotence, and current non-goals.
6. `tools/align_silver.py` reproduces the necessary untracked shared test dependency after byte-for-byte verification; see `../logs/ENVIRONMENT.md`.

## Measured rollout

- Before: 22 focused tests + production self-check passed; before-case captures in `../baseline/`.
- During implementation: one time-layering issue was found. The structured prepass now preserves digit literals for the already existing number stage, rather than verbalizing them twice.
- After: 102 focused tests passed on the guarded loan/structured implementation. An additional edge-case probe also protects `C++` from being rewritten as mathematical `C जोड जोड`; `+`/`=` expansion is now numeric-only.
- Current coverage: 8 intended structural recognitions; 4 explicit non-goals unchanged; 7 bounded loan mappings and canonical foreign branches checked. These are feature cases, **not an accuracy claim**.
- `feedback`: `ph i D b y a: k`; `deadline`: `D e D l a: i n`, both through ordinary rule processing, not pinned token overrides.
- Owner-Gold in the normal production configuration: **3,721/3,721** with zero disagreement classes. This is retained-reference validation, not unseen-word evidence.
- Before/after feature census: **8/8 intended structured changes, 4/4 non-goal cases unchanged, 7/7 bounded loan mappings changed**. See `metrics.json`.
- Wheel packaging: `nspc/core/structured_text.py` and `nspc/data/licenses/SWAR-MIT.txt` present. The FINAL guarded wheel passed an isolated installed-wheel smoke test for `C++`, time normalization and loan realization; see `final_wheel_build.log`.
- FINAL `run_tests.bat`: **1,414 passed, 2 skipped, 1 xfailed** in 384.63s; **543 fuzz inputs, 0 crashes** in 27.7s. See `full_gate.log`. The pre-guard green run is preserved separately in `initial_full_gate.log`.
- Production self-check: active `nspc/data/verified_lexicon.tsv`; lexicon and Gold schemas valid; 48 canonical tokens; all smoke cases pass.

**Accepted implementation.** Everything above ran on the final checkout. No commit, merge or PR was requested or made.

## Explicit evidence boundary

This is a structural rollback-free backport, not a new pronunciation oracle. The original owner-Gold and full-suite invariances must pass after each final edit. The blind hard-review was not fully labeled and therefore cannot support a general accuracy winner claim. CMU/frequency models, whole-Swar phonology and neural replacements stay in `../rejected/`.
