# -*- coding: utf-8 -*-
"""A5/A6 regression guards — full-population finder + repetition + launcher.

2026-11-12. These tests are deliberately pure/network-free. The small driver
run uses a four-word synthetic corpus and two fresh interpreters; no real
crawl, lexicon edit, Gold edit, scheduled task, or detached process is done.
"""
import io
import json
import os
import subprocess
import sys

import pytest

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import tools.full_population_finder as fpf        # noqa: E402
import tools.night_shift as night                # noqa: E402
import tools.repetition_ledger as ledger         # noqa: E402
import tools.scheduler_launcher as launcher      # noqa: E402


def test_policy_is_frozen_and_never_allows_a_systemic_loan_rule():
    p = fpf.load_policy()
    assert p["policy_id"] == "NSPC-INVARIANT-POLICY-v1-20261112"
    assert p["source_registry"] == "NSPC-INVARIANTS-v1-20261112"
    assert set(p["safe_fold_classes"]) == {
        "LONG_SHORT_I", "LONG_SHORT_U", "SHT_ST"}
    for banned in ("VISARGA", "GEMINATE_RT", "CHANDRABINDU",
                   "E_VS_AI", "LAI_VS_LAAI"):
        assert banned in p["unsafe_fold_classes"]
    assert p["promotion"]["systemic_loan_rule"] == "FORBIDDEN"
    assert p["repetition_threshold_K"] == 3
    assert p["min_cycles"] == 2


def test_fold_and_shape_signatures_respect_the_unsafe_classes():
    p = fpf.load_policy()
    key, cls = fpf.fold("काँग्रेस", p)
    assert key == "कांग्रेस"
    assert cls == frozenset({"CHANDRABINDU"})
    _, cls = fpf.fold("पुनः", p)
    assert "VISARGA" in cls
    assert fpf.shape_signature("विषयलाई", frozenset(), p) == "DATIVE:लाई"
    assert fpf.shape_signature("राजनीतीमा",
                               frozenset({"LONG_SHORT_I"}), p) == \
        "FOLD:LONG_SHORT_I|CASE:मा"


def test_known_words_are_not_skipped_and_only_independent_authorities_fix():
    """The A5 defect in one test: Gold/governed words must be visible."""
    p = fpf.load_policy()
    words = ["राजनीति", "राजनीती"]
    readings = {"राजनीति": "r a: j n i t i",
                "राजनीती": "r a: j a n i t i"}
    gold = {"राजनीति": "r a: j n i t i"}
    gmeta = {}
    governed = set(gmeta)
    standalone = set()
    freq = {"राजनीति": 10, "राजनीती": 10}
    groups = fpf.build_groups(words, readings, p)
    assert len(groups) == 1, "long/short I must fold into one parity group"
    rows, ok = fpf.classify_groups(groups, readings, gold, gmeta, governed,
                                   standalone, freq, p)
    by_word = {r["word"]: r for r in rows}
    assert by_word["राजनीति"]["known"] == "GOLD"
    assert by_word["राजनीति"]["verdict"] == "HOLD"
    assert by_word["राजनीति"]["reason"] == "IS_GOLD_EVIDENCE"
    assert by_word["राजनीती"]["verdict"] == "AUTO_FIX"
    assert by_word["राजनीती"]["target"] == "r a: j n i t i"
    assert ok == 0
    # An ECHO / AUTO governed row must never become an authority.
    gmeta = {"राजनीति": dict(phones="r a: j n i t i",
                             engine="r a: j n i t i", batch="auto_x",
                             phones_source="NATIVE", independent=False)}
    rows, _ = fpf.classify_groups(groups, readings, {}, gmeta, set(gmeta),
                                  standalone, freq, p)
    assert all(r["verdict"] == "HOLD" for r in rows)


def test_repetition_ledger_needs_K_occurrences_across_two_cycles():
    p = fpf.load_policy()
    led = ledger.empty()
    shape = "FOLD:LONG_SHORT_I|CASE:मा"
    ledger.update(led, "c1", {shape: 2}, p)
    assert ledger.batch_candidates(led) == {}
    ledger.update(led, "c1", {shape: 2}, p)   # replay must not double count
    assert led["cycles"] == ["c1"]
    ledger.update(led, "c2", {shape: 2}, p)
    cands = ledger.batch_candidates(led)
    assert shape in cands
    assert cands[shape]["reason"] == \
        "NATIVE_FOLD_REPETITION_NEUTRALITY_PROOF_REQUIRED"

    unsafe = "FOLD:CHANDRABINDU|CASE:मा"
    ledger.update(led, "c3", {unsafe: 10}, p)
    ledger.update(led, "c4", {unsafe: 10}, p)
    assert unsafe not in ledger.batch_candidates(led)
    assert led["shapes"][unsafe]["reason"].startswith("UNSAFE_FOLD_CLASS")


def test_night_shift_wires_the_full_population_finder_as_a_real_stage():
    argv = night.finder_argv(
        "audit/corpus_latest.txt", "audit/full_population_candidates.tsv",
        "audit/full_population_summary.json", "audit/repetition_ledger.json",
        "c1", 2)
    assert argv[0] == "tools/full_population_finder.py"
    assert "--cycle-tag" in argv and "c1" in argv
    assert "--batch-size" in argv and "2" in argv
    assert "--ledger" in argv
    with pytest.raises(ValueError):
        night.finder_argv("corpus", "out", "summary", "ledger", "")


def test_scheduler_launcher_is_dry_run_and_never_registers_a_task():
    cmd = launcher.build_command("PY", "tools/night_shift.py", "07:30",
                                 60, 2, 8000, 3.0)
    assert "--skip-wait" in cmd
    assert "--until" in cmd and "07:30" in cmd
    manifest = launcher.manifest_for(cmd, ROOT, "audit/launcher.log")
    assert manifest["session_independent"] is True
    assert manifest["registered"] is False
    assert manifest["scheduler"] == "NONE"


def test_launcher_cli_default_is_dry_run(tmp_path):
    manifest = tmp_path / "manifest.json"
    log = tmp_path / "launcher.log"
    r = subprocess.run(
        [sys.executable, "tools/scheduler_launcher.py",
         "--until", "07:30", "--manifest", str(manifest), "--log", str(log)],
        cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "DRY_RUN" in r.stdout
    assert not manifest.exists(), "dry run must not write a launch manifest"
    assert not log.exists(), "dry run must not launch or log a process"


def test_driver_includes_known_words_and_writes_a_ledger(tmp_path):
    corpus = tmp_path / "corpus.txt"
    corpus.write_text("कांग्रेस\nकाँग्रेस\nराजनीति\nराजनीती\n",
                      encoding="utf-8")
    freq = tmp_path / "freq.tsv"
    freq.write_text("# word\tfreq\n"
                    "कांग्रेस\t10\nकाँग्रेस\t10\n"
                    "राजनीति\t10\nराजनीती\t10\n", encoding="utf-8")
    out = tmp_path / "candidates.tsv"
    summary = tmp_path / "summary.json"
    led = tmp_path / "ledger.json"
    r = subprocess.run(
        [sys.executable, "tools/full_population_finder.py",
         "--corpus", str(corpus), "--freq", str(freq),
         "--out", str(out), "--summary", str(summary),
         "--ledger", str(led), "--cycle-tag", "c1", "--batch-size", "2"],
        cwd=ROOT, capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr
    text = out.read_text(encoding="utf-8")
    assert "कांग्रेस" in text and "काँग्रेस" in text, \
        "A5 REGRESSION: known Gold word was skipped"
    data = json.loads(summary.read_text(encoding="utf-8"))
    assert data["population"] == 4
    assert data["batches"] == 2
    assert data["known_rows"] >= 1
    assert not any(k.startswith("ERR") for k in data["read_status"])
    l = json.loads(led.read_text(encoding="utf-8"))
    assert l["cycles"] == ["c1"]
    assert "FOLD:CHANDRABINDU" in "|".join(l["shapes"])
