# -*- coding: utf-8 -*-
"""Regression guards for the v4 repetition -> PROPOSAL adapter (2026-11-12).

Owner requirement: "any unseen/unaddressed words/prefixes/suffixes/loans/
compounds are addressed on repetition [so] engine should get them correct",
with NO owner involvement. A5 records shapes; this adapter must turn qualified
shapes plus independent authorities into explicit per-word PROPOSALS, while
never writing to Gold, the engine, or the governed lexicon.

These tests are pure: no network, no crawl, no scheduler, no repo writes.
"""
import hashlib
import io
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools import full_population_finder as finder       # noqa: E402
from tools import night_shift as night                   # noqa: E402
from tools import repetition_ledger as ledger_mod        # noqa: E402
from tools import repetition_promote as promote          # noqa: E402

POLICY = finder.load_policy()
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")

# Synthetic surface form: 2026-11-16 Gold-compound guard rejects real विक,
# because Gold विकल्प/विकसित/विकराल attest the b i k a stem. This test is
# about tier/verdict behaviour, not about that word's phonology.
WEEK = "XYZ_SURFACE"
WEEK_LONG = "\u0935\u0940\u0915"     # वीक
SHAPE = "FOLD:LONG_SHORT_I"


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def row(word=WEEK, verdict="AUTO_FIX", reason="ATTESTED_AUTHORITY",
        known="CORPUS_ONLY", classes="LONG_SHORT_I", shape=SHAPE,
        # 2026-11-16: positive fixtures must use the ONLY admissible delta,
        # SCHWA_DELETE_ONLY. The old "b i k -> w i k" fixture was a /b/ -> /w/
        # phonemic leap, correctly denied by the committed 11-12 guard.
        reading="b i k a", target="b i k", authority="neutral", freq="5"):
    return dict(word=word, reading=reading, target=target,
                authority=authority, verdict=verdict, reason=reason,
                shape=shape, group=word, classes=classes, freq=freq,
                known=known)


def write_rows(path, rows):
    cols = ("word", "reading", "target", "authority", "verdict", "reason",
            "shape", "group", "classes", "freq", "known")
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# " + "\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join(str(r.get(c, "")) for c in cols) + "\n")
    return path


def qualified_ledger(shape=SHAPE, n1=2, n2=2):
    led = ledger_mod.empty()
    ledger_mod.update(led, "cycle_1", {shape: n1}, POLICY)
    ledger_mod.update(led, "cycle_2", {shape: n2}, POLICY)
    return led


def test_policy_freezes_forbidden_systemic_loan_rule():
    assert POLICY["promotion"]["systemic_loan_rule"] == "FORBIDDEN"
    assert POLICY["promotion"]["loan_compound_prefix_suffix"] == (
        "BATCH_PIN_ONLY_ONE_GOVERNED_ROW_PER_ATTESTED_SURFACE_FORM")
    assert POLICY["min_cycles"] == 2
    assert POLICY["repetition_threshold_K"] == 3


def test_direct_authority_promoted_without_repetition():
    proposals, waiting = promote.select([row()], ledger_mod.empty(), POLICY)
    assert len(proposals) == 1, proposals
    assert proposals[0]["tier"] == "DIRECT_AUTHORITY"
    assert proposals[0]["word"] == WEEK
    assert proposals[0]["target"] == "b i k"
    assert proposals[0]["reason"] == (
        "ONE_GOVERNED_ROW_PER_ATTESTED_SURFACE_FORM")
    assert waiting == []


def test_below_freq_hold_waits_until_shape_qualifies_across_two_cycles():
    hold = row(verdict="HOLD", reason="BELOW_FREQ_THRESHOLD", freq="2")
    one_cycle = ledger_mod.empty()
    ledger_mod.update(one_cycle, "cycle_1", {SHAPE: 9}, POLICY)
    p1, w1 = promote.select([hold], one_cycle, POLICY)
    assert p1 == [], "a single cycle must never qualify a shape"
    assert w1[0]["reason"] == "WAIT:BELOW_FREQ_THRESHOLD"

    two_cycles = qualified_ledger()
    assert two_cycles["shapes"][SHAPE]["batch_candidate"] is True
    p2, _w2 = promote.select([hold], two_cycles, POLICY)
    assert len(p2) == 1, p2
    assert p2[0]["tier"] == "REPETITION_FREQ"


def test_repetition_never_substitutes_for_authority_or_a_fold_class():
    led = qualified_ledger()
    no_auth = row(verdict="HOLD", reason="BELOW_FREQ_THRESHOLD",
                  authority="", target="")
    unsafe = row(verdict="HOLD", reason="BELOW_FREQ_THRESHOLD",
                 classes="GEMINATE_RT", shape="FOLD:GEMINATE_RT")
    proposals, waiting = promote.select([no_auth, unsafe], led, POLICY)
    assert proposals == []
    assert {w["reason"] for w in waiting} == {
        "HARD_DENY:NO_INDEPENDENT_TARGET",
        "HARD_DENY:UNSAFE_FOLD_CLASS"}


def test_forbidden_deltas_are_denied_for_every_verdict():
    """A 2026-11-12 guard regression: AUTO_FIX must NOT bypass the delta check.

    A forged verdict can never turn a /b/ -> /w/ leap or an added schwa into
    an attested spelling variant. Both tiers stay HOLD with a named reason.
    """
    cases = [
        (row(target="w i k"), "HARD_DENY:DELTA_OTHER_PHONEMIC_CHANGE"),
        (row(reading="b i k", target="b i k a"),
         "HARD_DENY:DELTA_SCHWA_ADD_ONLY"),
        (row(verdict="HOLD", reason="BELOW_FREQ_THRESHOLD",
             target="w i k"), "HARD_DENY:DELTA_OTHER_PHONEMIC_CHANGE"),
    ]
    led = qualified_ledger()
    for candidate, expected in cases:
        proposals, waiting = promote.select([candidate], led, POLICY)
        assert proposals == [], (candidate, proposals)
        assert waiting[0]["reason"] == expected, waiting


def test_hard_denies_are_rechecked_even_when_verdict_is_forged():
    forged = [row(known="GOLD"), row(known="GOVERNED"),
              row(known="STANDALONE")]
    proposals, waiting = promote.select(forged, qualified_ledger(), POLICY)
    assert proposals == [], "a forged AUTO_FIX must never protect Gold/pins"
    assert {w["reason"] for w in waiting} == {
        "HARD_DENY:GOLD", "HARD_DENY:GOVERNED", "HARD_DENY:STANDALONE"}


def test_identical_reading_and_duplicate_surface_form_never_promote():
    same = row(target="b i k a")  # identical to the default reading
    proposals, waiting = promote.select([same], ledger_mod.empty(), POLICY)
    assert proposals == []
    assert waiting[0]["reason"] == "HARD_DENY:NO_INDEPENDENT_TARGET"

    dup = [row(), row()]
    proposals, waiting = promote.select(dup, ledger_mod.empty(), POLICY)
    assert len(proposals) == 1, "one governed row per surface form"
    assert waiting[0]["reason"] == "HARD_DENY:DUPLICATE_SURFACE_FORM"


def test_shape_progress_is_pure_and_reports_the_gap():
    led = ledger_mod.empty()
    ledger_mod.update(led, "cycle_1", {SHAPE: 2}, POLICY)
    progress = promote.shape_progress(led, POLICY)[SHAPE]
    assert progress["occurrences"] == 2
    assert progress["cycles"] == 1
    assert progress["need_cycles"] == 1
    assert progress["batch_candidate"] is False


def test_summary_never_emits_a_systemic_rule_or_a_data_write(tmp_path):
    led = qualified_ledger()
    proposals, waiting = promote.select(
        [row(), row(verdict="HOLD", reason="BELOW_FREQ_THRESHOLD",
                    word="\u092e\u091c\u092c\u0942\u0924", freq="1")],
        led, POLICY)
    summary = promote.build_summary([row(), row()], proposals, waiting,
                                    led, POLICY)
    assert summary["systemic_rule_emitted"] is False
    assert summary["writes_to_gold_or_lexicon"] is False
    assert summary["direct_authority"] == 1
    assert summary["batch_candidates"] == 1
    out = promote.write_proposals(str(tmp_path / "p.tsv"), proposals)
    with io.open(out, encoding="utf-8") as fh:
        head = fh.readline().lstrip("#").strip().split("\t")
    assert head == list(promote.PROPOSAL_COLS)
    assert all("rule" not in c for c in head), "no rule column is allowed"


def _neutral_lexicon(path):
    """A 12-column lexicon whose authority is NOT a VA_EXCEPTION.

    The 11-12 hardening denies word-specific /b/ -> /w/ authorities. This
    CLI test is about READ-ONLY behaviour, not that guard, so it supplies a
    neutral provenance map. The live-lexicon guard has its own dated tests.
    """
    cols = ["", "b i k", "", "LEXICAL_PRONUNCIATION", "frozen_irregularity",
            "test_batch", "YES", "TRUE", "TOKEN_OVERRIDE",
            "FULL_PRONUNCIATION", "NATIVE", "neutral test authority"]
    cols[0] = WEEK_LONG
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# word\tverified_phones\tengine_phones\texception_type\t"
                 "phenomenon\tsource_batch\tnative_verified\tretain\t"
                 "entry_kind\tverification_scope\tphones_source\tnotes\n")
        fh.write("\t".join(cols) + "\n")
    return path


def test_cli_writes_only_proposals_and_never_touches_gold_or_lexicon(tmp_path):
    cand = write_rows(str(tmp_path / "candidates.tsv"), [row()])
    led_path = str(tmp_path / "ledger.json")
    with io.open(led_path, "w", encoding="utf-8") as fh:
        json.dump(ledger_mod.empty(), fh)
    out = str(tmp_path / "proposals.tsv")
    summary = str(tmp_path / "summary.json")
    lex = _neutral_lexicon(str(tmp_path / "lex.tsv"))

    before = (sha(GOLD), sha(LEX))
    p = subprocess.run(
        [sys.executable, "tools/repetition_promote.py",
         "--candidates", cand, "--ledger", led_path, "--lexicon", lex,
         "--out", out, "--summary", summary],
        cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert (sha(GOLD), sha(LEX)) == before, "CLI mutated Gold or lexicon"
    assert os.path.isfile(out) and os.path.isfile(summary)
    with io.open(summary, encoding="utf-8") as fh:
        s = json.load(fh)
    assert s["proposals"] == 1
    assert s["systemic_rule_emitted"] is False
    assert "proposals         : 1" in p.stdout


def test_night_shift_promote_argv_wires_every_path_and_is_pure():
    argv = night.promote_argv("audit/c.tsv", "audit/l.json",
                              "audit/p.tsv", "audit/s.json")
    assert argv[0] == "tools/repetition_promote.py"
    for flag, value in (("--candidates", "audit/c.tsv"),
                        ("--ledger", "audit/l.json"),
                        ("--out", "audit/p.tsv"),
                        ("--summary", "audit/s.json"),
                        ("--policy", "tools/v4_invariant_policy.json")):
        assert flag in argv and argv[argv.index(flag) + 1] == value
    assert night.finder_argv("c", "o", "s", "l", "tag") != argv


def test_promote_argv_rejects_a_missing_path():
    import pytest
    for args in (("", "l", "o", "s"), ("c", "", "o", "s"),
                 ("c", "l", "", "s"), ("c", "l", "o", "")):
        try:
            night.promote_argv(*args)
        except ValueError as exc:
            assert "mandatory" in str(exc)
        else:
            pytest.fail("a missing promotion path must be a hard error")
