# NSPC-Kit autonomous production-readiness plan — v5 (continuation of v4, 2026-11-12)

**Status:** DRAFT — continuation of v4 addressing remaining open items.
**Supersedes:** `20261112_autonomous_plan_v4.md` for pending work only.
**Base commit:** `6cbe27d492be60b2deaadb62b8d659b25b6f3b85` (after v4 hardening commit)
**Owner directive:** *"you shouldnt involve me anywhere"* — no owner questions, no approvals.

---

## 0. What v4 accomplished

From v4's **Execution update bb686e2**:
- ✅ A3 & A4: Fixed `scrape_corpus.py` union + `night_shift.py` counts-out
- ✅ R9: A3/A4 fixes proved with full gate PASS
- ✅ R10: PAUSED automation prompts refreshed to current constants
- ✅ Repetition hardening in `repetition_promote.py` (NEW: word-specific exception guard)

**Still open from v4 §7 & §10:**
| # | item | status |
|---|------|--------|
| A5 | `oov_flag_corpus.py:221` skips known words | ❌ OPEN |
| A6 | Scheduler-independent launcher | ❌ OPEN |
| Rep | Repetition generalization wired into `night_shift.py` | ❌ OPEN |

---

## 1. Current engine state (as of v5 draft)

| metric | value | source |
|---|---|---|
| HEAD | `6cbe27d492be60b2deaadb62b8d659b25b6f3b85` | git log |
| Gate | PASS (L1 3684/3684, L3 `5e8d8dcc…`) | v4 audit §0 |
| Lexicon | 9,697 rows, SHA `1459e49f…` | v4 audit §0 |
| Gold | 3,684 rows, SHA `b7fc2ffd…` | v4 audit §0 |
| Tests | 987 passed / 2 skipped / 1 xfailed | v4 audit §0 |
| Corpus | 205,504 words, 21 batches | v4 audit §0 |
| AIV | 1,086 | v4 audit §3 |
| WAIV | 2,428.2032 | v4 audit §3 |

**Frozen artifacts unchanged from v4:**
- `20261112_invariant_registry.json` (`bbdd22fc…`)
- `20261112_quarantine_frozen.tsv` (`a42d3778…`)
- `audit/corpus_freq_baseline_20261106.tsv` (`63256463…`)

---

## 2. Open items — detailed scope

### A5. Fix `oov_flag_corpus.py:221` skip known words

**Problem:** Line 221 skips words in `gold` and `lx.lookup(w)`, making the OOV flag loop harvest only truly OOV words, missing errors in known words.

**Fix:** Replace the skip logic with the S2 invariant finder from `nspc_cycle_filter_20261112.py`, which processes the full population.

**Files:** `tools/oov_flag_corpus.py`
**Impact:** Enables full-population OOV detection, not just OOV-only.

### A6. Create scheduler-independent launcher

**Problem:** Current `harvest_launcher.py` is session-bound (WorkBuddy automations died 9 times).

**Fix:** Build a launcher that:
1. Accepts `--until HH:MM` deadline argument
2. Runs cycles in a loop until deadline or saturation
3. Logs each cycle to `audit/harvest_YYYYMMDD.log`
4. Restores from S0 checkpoint on any REJECT
5. Writes final summary to `audit/harvest_summary_YYYYMMDD.md`

**Files:** `tools/harvest_launcher.py` (new)
**Impact:** Enables unattended multi-day harvest runs.

### Repetition → night_shift.py wiring

**Problem:** `night_shift.py` lacks repetition ledger integration (v4 §6 R11–R14).

**Fix:** Add stages to night_shift:
1. After S1 (resolve), check `audit/repetition_ledger.json` for new shapes with K≥3
2. Feed shape candidates to `repetition_promote.py` (read-only mode)
3. On ACCEPT, re-run harvest with promoted pins
4. On HOLD, log reason and continue

**Files:** `tools/night_shift.py`
**Impact:** Automated repetition→generalization loop without human intervention.

---

## 3. Execution plan for v5

### Phase 1: A5 fix (estimated 2 hours)

1. Read `tools/oov_flag_corpus.py:221` context
2. Replace skip logic with invariant finder call
3. Write unit test in `tests/test_oov_flag_20261112_v5.py`
4. Run full gate → PASS → commit

### Phase 2: A6 launcher (estimated 3 hours)

1. Create `tools/harvest_launcher.py` with full loop logic
2. Implement S0–S8 cycle harness delegating to existing tools
3. Add `--until` deadline parsing (default 07:30 like night_shift)
4. Add failure recovery (two consecutive failures → stop)
5. Write integration test in `tests/test_harvest_launcher_20261112_v5.py`
6. Run local validation cycle → commit

### Phase 3: Repetition wiring (estimated 2 hours)

1. Modify `night_shift.py` to read `repetition_ledger.json` after each cycle
2. Call `repetition_promote.py --high-only --out audit/repetition_candidates.tsv`
3. On ACCEPT, re-ingest promoted pins; on HOLD, continue
4. Verify no regression in existing night_shift logic
5. Commit

### Phase 4: Validation & freeze (estimated 1 hour)

1. Re-run v4's `nspc_cycle_ledger_v4.py --self-test`
2. Verify all frozen hashes still match
3. Run fresh-interpreter baseline on full corpus (0 ERRs)
4. Finalize v5 plan when all PASS

---

## 4. Acceptance criteria

All three open items must be fixed with:
- Full four-layer gate PASS
- pytest green (987 passed / 2 skipped / 1 xfailed)
- fuzz green (543 / 0 crashes)
- No Gold edits, no systemic loan rules
- Committed diff byte-identical to tested patch

**No accuracy claims.** Only bounded consistency improvement.

---

## 5. Honesty statement

v5 continues v4's bounded improvement model. It does not claim accuracy. The engine core is healthy; corrections are in-sample via Gold parity and invariant registry. Out-of-sample accuracy remains unmeasured because no frozen L4 exists. This constraint is enforced by design, not oversight.

---

## 6. Reproduce

```bash
# A5 fix
python3 tools/oov_flag_corpus.py --help  # verify args
python3 -m pytest -xvs tests/test_oov_flag_corpus.py  # smoke
# edit tools/oov_flag_corpus.py
python3 -m pytest -xvs  # full suite
python3 tools/run_gate.py  # gate

# A6 launcher
python3 tools/harvest_launcher.py --help  # verify --until flag
python3 -m pytest -xvs tests/test_harvest_launcher_20261112_v5.py  # integration

# Repetition wiring
python3 tools/night_shift.py --help  # verify no regressing flags
python3 tools/night_shift.py --until 08:00 --dry-run  # verify logic flow

# Final validation
python3 D:/nspc_output/nspc_cycle_ledger_v4.py --self-test
python3 D:/nspc_output/nspc_batch_baseline_20261112.py --batch-size 10000 --reuse
```

---

## 7. Files to modify/create

| file | action | lines |
|---|---|---|
| `tools/oov_flag_corpus.py` | fix line 221 | ~5 |
| `tools/harvest_launcher.py` | new file | ~200 |
| `tools/night_shift.py` | add repetition stages | ~40 |
| `tests/test_oov_flag_20261112_v5.py` | new | ~30 |
| `tests/test_harvest_launcher_20261112_v5.py` | new | ~80 |

Total: ~315 new/modified lines, no systemic rules, no Gold edits.

---

## 8. Stop conditions

- Any REJECT/REFUSE from ledger valve → restore S0, log, STOP
- Two consecutive NO_OP → SATURATED, log, STOP  
- Gate ≠ PASS → restore, log, STOP
- Fuzz crash → restore, log, STOP

No owner question, review, approval, or ear verdict anywhere in this plan or its execution.
