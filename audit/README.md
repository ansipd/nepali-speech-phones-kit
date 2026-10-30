# audit/ — the harvest working folder

This is **not** the development audit trail. That trail (per-change `.bak`
snapshots, before/after capture JSONs, probe scripts, review reports) is
archived outside this repository.

This folder holds only what the running pipeline and the test suite read:

| file | read by | what it is |
|---|---|---|
| `corpus_latest.txt` | `auto_resolve_loans.py`, `oov_flag_corpus.py`, 2 tests | the scraped corpus the resolver sweeps |
| `oov_pending_batch.tsv` | the resolvers, `_zt_generate.py` | words the machine could not settle, waiting for a human ear |
| `oov_pending_batch.tsv.overflow.tsv` | the resolvers | overflow of the same queue |
| `zt_discards.tsv` | `typo_guard`, the resolvers | words discarded as typos or invalid sequences |
| `activation_hosts.json` | `tests/test_composition_policy_activation.py` | the audited host list for composition-policy activation |
| `autonomous_vault.tsv` | `_zt_generate.py` | the autonomous resolver's accumulated targets |
| `zt_targets.tsv` | `_zt_generate.py` | the current target list |
| `oov_suppressed_artifacts.txt` | `autosuppress.py`, `oov_flag_corpus.py` | artefacts already judged and suppressed |

Everything else in this folder is **generated** and is git-ignored: the Latin
and Hindi exclusion logs, the segment snapshots, the per-run flip and
held-for-review tables, and the night-shift log.

The harvest is currently paused, so nothing here grows. When it resumes it
writes into this folder again.
