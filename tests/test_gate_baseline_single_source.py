# -*- coding: utf-8 -*-
"""STRUCTURAL GUARD — the gate baselines have ONE source of truth.

WHY THIS EXISTS
---------------
On 2026-10-04 the night harvest self-halted on **two consecutive tatsama GATE
FAILs** (01:27 and 05:51). The failure was NOT bad data: the three resolvers each
carried a PRIVATE copy of the frozen baselines,

    tools/auto_resolve_loans.py    EXPECTED_L3 = "3aba0c58…"   (updated for W6)
    tools/auto_resolve_tatsama.py  EXPECTED_L3 = "ed45a291…"   (STALE)
    tools/oov_auto_resolve.py      EXPECTED_L3 = "ed45a291…"   (STALE)

When the W6 change legitimately moved L3 `68bb22da…` -> `3aba0c58…`, only the
loans resolver was updated. The other two then computed `l3 = (sha ==
EXPECTED_L3)` = False **by construction**, and their `Fatal Rollback` branch
silently discarded every tatsama and OOV ingest for two full cycles.

The fix is `tools/gate_baseline.py` (the single source). THIS test is the guard:
it is a *structural* check, so a future re-inline is caught even though it would
change no behaviour today (the re-inlined value would be correct the day it is
written and silently wrong the next time L3 moves — exactly the bug above).

Two independent lines of defence:
  * SOURCE   — no resolver inlines the literals; each imports from gate_baseline.
  * RUNTIME  — each resolver's imported value is *identical* to gate_baseline's,
               and all three agree with each other (drift = failure).
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from tools import gate_baseline                                   # noqa: E402

# Every module that participates in the frozen-baseline gate.
RESOLVERS = (
    "tools/auto_resolve_loans.py",
    "tools/auto_resolve_tatsama.py",
    "tools/oov_auto_resolve.py",
)
# The public gate reads the constants off `auto_resolve_loans` (module alias
# `arl`); it must never re-inline them either.
GATE_DRIVER = "tools/run_gate.py"

# Inlined-literal patterns we forbid OUTSIDE gate_baseline.py.
_INLINE_GOLD = re.compile(r"^\s*EXPECTED_GOLD\s*=\s*\d+\s*$", re.M)
_INLINE_L3 = re.compile(r"^\s*EXPECTED_L3\s*=\s*[\"']", re.M)
_IMPORTS_BASELINE = re.compile(
    r"from\s+tools\.gate_baseline\s+import\s+EXPECTED_GOLD\s*,\s*EXPECTED_L3")


def _read(relpath):
    with open(os.path.join(ROOT, relpath), encoding="utf-8") as fh:
        return fh.read()


# --------------------------------------------------------------------------- #
# The single source itself must hold the *current* baselines.                 #
# --------------------------------------------------------------------------- #

def test_gate_baseline_holds_the_current_values():
    # 2026-10-05: owner-directed Gold coverage extension ("we will first extend
    # gold") appended 105 rows (ids 3568..3672). The COUNT is a mechanical
    # consequence of the Gold row count; the substantive Prime Directive
    # invariant is `engine_ok == gold_rows`, i.e. 100 % agreement.
    #
    # 2026-10-11: owner review batch on the 12-item queue — 2 owner-ruled
    # in-place corrections (एकाएक, थिएटर), 1 repaired contaminated auto-derived
    # row (पीडीएनएको) and 13 append-only coverage rows (ids 3673..3685) =>
    # 3671 -> 3684. Again purely a mechanical consequence of the row count.
    #
    # 2026-11-06: OWNER GOLD AMENDMENT — row 2743 (रहन) corrected IN PLACE by
    # the owner's ear (r a h a n -> r a h a n a). Row-count NEUTRAL, so this
    # literal deliberately stays 3684. L3 DID move (ac364d50 -> 5e8d8dcc),
    # proven by a TWO-PROCESS diff; see
    # D:\nspc_output\20261106_gold_amendment.md. Re-checked, not re-baselined.
    # 2026-12-05: 3684 -> 3689 (5 owner-approved sibling rows, ids 3686..3690;
    # the substantive invariant is still engine_ok == gold_rows = 100 %).
    assert gate_baseline.EXPECTED_GOLD == 3721, (
        "Prime Directive: the engine must stay 100 % accurate on Gold.")
    assert re.fullmatch(r"[0-9a-f]{64}", gate_baseline.EXPECTED_L3), (
        "EXPECTED_L3 must be a sha256 hex digest.")


# --------------------------------------------------------------------------- #
# SOURCE guard — no re-inlining.                                             #
# --------------------------------------------------------------------------- #

def test_no_resolver_inlines_the_literals():
    offenders = []
    for rel in RESOLVERS + (GATE_DRIVER,):
        src = _read(rel)
        if _INLINE_GOLD.search(src):
            offenders.append("%s inlines EXPECTED_GOLD" % rel)
        if _INLINE_L3.search(src):
            offenders.append("%s inlines EXPECTED_L3" % rel)
    assert not offenders, (
        "Baselines must live ONLY in tools/gate_baseline.py — found: %s. "
        "A duplicated copy drifts the next time L3 moves and silently discards "
        "the whole night's ingest (2026-10-04 defect)." % offenders)


def test_each_resolver_imports_the_single_source():
    missing = [rel for rel in RESOLVERS
               if not _IMPORTS_BASELINE.search(_read(rel))]
    assert not missing, (
        "These resolvers must `from tools.gate_baseline import EXPECTED_GOLD, "
        "EXPECTED_L3`: %s" % missing)


# --------------------------------------------------------------------------- #
# RUNTIME guard — the imported values are identical, and never drift.        #
# --------------------------------------------------------------------------- #

def test_imported_values_match_the_single_source():
    from tools import auto_resolve_loans as _loans
    from tools import auto_resolve_tatsama as _tatsama
    from tools import oov_auto_resolve as _oov

    mods = {"auto_resolve_loans": _loans,
            "auto_resolve_tatsama": _tatsama,
            "oov_auto_resolve": _oov}
    for name, mod in mods.items():
        assert mod.EXPECTED_GOLD == gate_baseline.EXPECTED_GOLD, name
        assert mod.EXPECTED_L3 == gate_baseline.EXPECTED_L3, (
            "%s.EXPECTED_L3 has drifted from tools/gate_baseline.py — this is "
            "exactly the 2026-10-04 defect that discarded two night cycles." % name)


def test_all_three_resolvers_agree_on_l3():
    from tools import auto_resolve_loans as _loans
    from tools import auto_resolve_tatsama as _tatsama
    from tools import oov_auto_resolve as _oov

    seen = {_loans.EXPECTED_L3, _tatsama.EXPECTED_L3, _oov.EXPECTED_L3}
    assert len(seen) == 1, (
        "The three resolvers disagree on EXPECTED_L3: %s" % sorted(seen))


def test_run_gate_reads_through_the_resolver():
    """`run_gate.py` must consume the constants via the module, not a literal."""
    src = _read(GATE_DRIVER)
    assert "arl.EXPECTED_GOLD" in src and "arl.EXPECTED_L3" in src, (
        "run_gate.py should read EXPECTED_GOLD / EXPECTED_L3 off the resolver "
        "module (which now re-exports the single source).")
