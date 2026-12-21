"""Unit tests for conservative unattended automation; no live mutation."""
import io
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import automation_review as ar
from tools import autonomous_cycle as ac


def test_structure_review_does_not_default_unseen_to_keep():
    anchors = {"नेपाल": "n e p a: l", "ले": "l e"}
    reviewer = ar.StructuralReviewer(
        anchors, phonemize=lambda word: {
            "नेपालले": "n e p a: l l e",
            "एघार": "e g a: r a",
            "नगर": "n a g a r",
            "अज्ञात": "a g y a t",
        }.get(word, "n a m a: i"))
    good = reviewer.review("नेपालले")
    assert good["verdict"] == "KEEP"
    assert good["ruled_by"] == "automatic_rule_review"
    assert good["reading"] == anchors["नेपाल"] + " " + anchors["ले"]
    # A known host plus unvalidated 'a' is not silently named KEEP or CORRECT.
    assert reviewer.review("नगर")["verdict"] == "HOLD"
    assert reviewer.review("अज्ञात")["verdict"] == "HOLD"
    assert reviewer.review("एघार")["verdict"] == "HOLD"
    assert reviewer.review("LATIN")["verdict"] == "HOLD"
    # Neither Google data nor native rule agreement is fetched by this function.
    assert "Google Gold.tsv" not in (Path(ar.__file__).read_text(encoding="utf-8") +
                                    Path(ac.__file__).read_text(encoding="utf-8"))


def _review_root(tmp_path):
    root = tmp_path.resolve()
    for d in (root / "data/gold", root / "data/verified",
              root / "audit/heldout"):
        d.mkdir(parents=True, exist_ok=True)
    (root / "data/gold/gold.tsv").write_text(
        "id\tword\tphones\tipa\tlabels\n1\tनगर\tn a g a r\t\t\n",
        encoding="utf-8-sig")
    (root / "data/verified/review_ledger.tsv").write_text(
        "\t".join(ar.HEADER) + "\n" +
        "नाम\tCORRECT\tn a: m\tknown reading\t\t2026-12-21\towner\treview\n" +
        "गलत\tCORRECT\tn a m\tagent hypothesis only\t\t2026-12-21\tagent\tother\n",
        encoding="utf-8-sig")
    (root / "audit/heldout/HELDOUT_WORDS.tsv").write_text(
        "kind\titem\tear_phones\nword\tशब्द\t\nsentence\tनगर छ\t\n",
        encoding="utf-8-sig")
    return root


def test_only_explicit_owner_fixes_can_pass_and_frozen_heldout_survives(tmp_path):
    root = _review_root(tmp_path)
    assert ar.validate_correction("नाम", "n a: m", str(root)) == ""
    assert "authority" in ar.validate_correction("गलत", "n a m", str(root))
    assert ar.validate_correction("नगर", "n a g a r", str(root)) != ""
    assert ar.load_heldout(str(root)) == {"शब्द"}
    assert ar.validate_correction("नाम", "n a: m", str(root)) == ""
    assert ar.validate_correction("xyz", "e k s", str(root)) != ""


def test_derived_ledger_is_labeled_not_converted_to_authority():
    reviewer = ar.StructuralReviewer({"नेपाल": "n e p a: l", "ले": "l e"},
                                     phonemize=lambda _: "n e p a: l l e")
    result = reviewer.review("नेपालले")
    assert result["ruled_by"] == "automatic_rule_review"
    assert "not a human listening claim" in result["note"]
    assert result["verdict"] != "CORRECT"


def test_stop_is_persistive_and_never_autoerased(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "STOP", str(tmp_path / "STOP"))
    monkeypatch.setattr(ac, "RUN", str(tmp_path / "run"))
    assert ac.main(["--stop"]) == 0
    assert (tmp_path / "STOP").exists()
    assert ac.run_once(SimpleNamespace(apply=False)) == 3
    assert (tmp_path / "STOP").exists()




def test_live_gold_gate_runs_real_measure():
    # Both the actual scorer and its regex/formatting are exercised here.
    ac._score_gold()


def test_second_process_cannot_acquire_same_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "RUN", str(tmp_path))
    held = ac._proc_lock()
    try:
        code = (
            "import sys;sys.path.insert(0,sys.argv[1]);"
            "from tools import autonomous_cycle as A;"
            "A.RUN=sys.argv[2]; A._proc_lock()"
        )
        import subprocess
        result = subprocess.run([sys.executable, "-c", code,
                                 str(Path(ac.__file__).parents[1]), str(tmp_path)],
                                capture_output=True, text=True, timeout=30)
        assert result.returncode != 0
        assert "another automation process" in result.stderr
    finally:
        held.close()


def test_simulated_gate_failure_restores_every_changed_file(tmp_path, monkeypatch):
    root = _review_root(tmp_path)
    monkeypatch.setattr(ac, "ROOT", str(root))
    lex = root / "nspc/data/verified_lexicon.tsv"
    lex.parent.mkdir(parents=True)
    content = "नाम\tn a: m\n"
    lex.write_text(content, encoding="utf-8")
    counter = root / "test_census.py"
    counter.write_text("EXPECTED = 1\n", encoding="utf-8")
    gold = (root / "data/gold/gold.tsv").read_bytes()
    heldout = (root / "audit/heldout/HELDOUT_WORDS.tsv").read_bytes()
    monkeypatch.setattr(ac, "LEX", str(lex))
    monkeypatch.setattr(ac, "MUTATION_SCOPE", [str(lex), str(counter)])


    def fake_command(argv, timeout):
        assert any("apply_oov_attemptB.py" in str(v) for v in argv)
        lex.write_text(content + "नयाँ\tf a k e\n", encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="applied", stderr="")


    def reject():
        raise RuntimeError("simulated gate failure")


    monkeypatch.setattr(ac, "_command", fake_command)
    monkeypatch.setattr(ac, "_post_verify", lambda targets: None)
    monkeypatch.setattr(ac, "_score_gold", lambda: None)
    with pytest.raises(RuntimeError, match="simulated gate failure"):
        ac.transaction([("नयाँ", "f a k e")], "unit_reject", gate=reject)
    assert lex.read_text(encoding="utf-8") == content
    assert counter.read_text(encoding="utf-8") == "EXPECTED = 1\n"
    assert (root / "data/gold/gold.tsv").read_bytes() == gold
    assert (root / "audit/heldout/HELDOUT_WORDS.tsv").read_bytes() == heldout
