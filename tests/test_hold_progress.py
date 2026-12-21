"""Unresolved review progress is retained, but is not pronunciation truth."""
import csv
from types import SimpleNamespace

from tools import autonomous_cycle as auto
from tools import incremental_training as inc
from tools import safe_corpus_rebuild as safe


def test_holds_are_retained_without_training_or_native_claims(tmp_path, monkeypatch):
    ledger = tmp_path / "automatic_reviews.tsv"
    audited = tmp_path / "owned_audit.tsv"
    audited.write_text("word\tverdict\treading\tnote\tcorrection_of\truled_date\truled_by\tsource\n", encoding="utf-8")
    monkeypatch.setattr(auto, "DERIVED_LEDGER", str(ledger))
    monkeypatch.setattr(auto, "RUN", str(tmp_path / "runtime"))
    monkeypatch.setattr(auto, "LOOP", str(tmp_path / "loop"))
    monkeypatch.setattr(auto, "STOP", str(tmp_path / "loop" / "STOP"))
    monkeypatch.setattr(auto, "_score_gold", lambda: None)
    monkeypatch.setattr(auto, "_commit_scope", lambda tag: "validated-test-commit")
    held = {"word": "अज्ञात", "verdict": "HOLD", "reading": "",
            "note": "no independent evidence", "correction_of": "",
            "ruled_by": "automatic_rule_review", "source": "unresolved_quarantine"}
    result = auto._apply_batch(SimpleNamespace(), "test-round", [], [], [held], [], str(audited))
    assert result == 0
    with ledger.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    assert len(rows) == 1
    assert rows[0]["word"] == "अज्ञात"
    assert rows[0]["verdict"] == "HOLD"
    assert rows[0]["reading"] == ""
    assert rows[0]["note"] == "no independent evidence"


def test_readonly_quarantine_is_not_last_word_promotion_evidence(tmp_path):
    root = tmp_path / "root"
    (root / "data/verified").mkdir(parents=True)
    safe._record_quarantine(root, {}, "unverified", -1073741819)
    with (root / safe.QUARANTINE_RELATIVE).open(encoding="utf-8", newline="") as file:
        row = next(csv.DictReader(file, delimiter="\t"))
    assert row["verdict"] == "HOLD"
    assert "reading" not in row
