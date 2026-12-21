"""Increment trusted case-form evidence without regenerating the whole corpus."""
import csv
from pathlib import Path

import pytest

from nspc.core.text import phonemize_word
from tools import incremental_training as inc


HEADER = "word\tphones\tipa\tword_type\tprovenance\tsource\tfreq\n"


def fixture_root(tmp_path):
    root = tmp_path / "root"
    (root / "data/gold").mkdir(parents=True)
    (root / "data/verified").mkdir(parents=True)
    (root / "audit").mkdir()
    gold_word = "नेपाल"
    gold_phones = phonemize_word(gold_word)["phones"]
    gold_ipa = phonemize_word(gold_word)["ipa"]
    (root / "data/gold/gold.tsv").write_text(f"01\t{gold_word}\t{gold_phones}\tGOLD\n", encoding="utf-8")
    (root / "data/gold/gold_extended.tsv").write_text(
        HEADER + f"{gold_word}\t{gold_phones}\t{gold_ipa}\tnoun\tverified\tfixture\t\n", encoding="utf-8")
    (root / "audit/heldout").mkdir(parents=True)
    (root / "audit/heldout/HELDOUT_WORDS.tsv").write_text("word\n", encoding="utf-8")
    return root


def record(word="", reading=""):
    return {"word": word or "नेपालमा", "verdict": "KEEP",
            "ruled_by": "automatic_rule_review", "source": "gold_host=नेपाल;marker=मा",
            "reading": reading or phonemize_word(word or "नेपालमा")["phones"]}


def rows(root):
    with (root / "data/gold/gold_extended.tsv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def test_increment_adds_verified_form_and_preserves_authoritative_gold(tmp_path):
    root = fixture_root(tmp_path)
    before = (root / "data/gold/gold.tsv").read_bytes()
    result = inc.apply_case_confirmations(root, [record()])
    after = rows(root)
    assert result["added"] == 1
    assert len(after) == 2
    new = [row for row in after if row["word"] == "नेपालमा"][0]
    assert new["provenance"] == "auto_rule_confirmation"
    assert new["phones"] == record()["reading"]
    assert (root / "data/gold/gold.tsv").read_bytes() == before


def test_increment_is_idempotent(tmp_path):
    root = fixture_root(tmp_path)
    first = inc.apply_case_confirmations(root, [record()])
    before = (root / "data/gold/gold_extended.tsv").read_bytes()
    second = inc.apply_case_confirmations(root, [record()])
    assert first["added"] == 1 and second["preserved"] == 1 and second["added"] == 0
    assert (root / "data/gold/gold_extended.tsv").read_bytes() == before


def test_increment_cannot_override_owner_evidence(tmp_path):
    root = fixture_root(tmp_path)
    current = phonemize_word("नेपालमा")
    with (root / "data/gold/gold_extended.tsv").open("a", encoding="utf-8") as file:
        file.write(f"नेपालमा\t{current['phones']}\t{current['ipa']}\tnoun\towner_confirmation\towner-review\t\n")
    before = (root / "data/gold/gold_extended.tsv").read_bytes()
    result = inc.apply_case_confirmations(root, [record()])
    assert result["protected"] == ["नेपालमा"]
    assert result["added"] == 0
    assert (root / "data/gold/gold_extended.tsv").read_bytes() == before


def test_silver_history_requires_full_reviewed_rebuild(tmp_path):
    root = fixture_root(tmp_path)
    with (root / "data/gold/gold_extended.tsv").open("a", encoding="utf-8") as file:
        file.write("old-word\ta b\ta b\tnoun\tsilver_match\tlegacy\t\n")
    before = (root / "data/gold/gold_extended.tsv").read_bytes()
    with pytest.raises(RuntimeError, match="legacy Silver-derived"):
        inc.apply_case_confirmations(root, [record()])
    assert (root / "data/gold/gold_extended.tsv").read_bytes() == before


def test_cli_accepts_a_real_case_ledger(tmp_path):
    root = fixture_root(tmp_path)
    ledger = root / "data/verified/automatic_reviews.tsv"
    with ledger.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["word", "verdict", "reading", "ruled_by", "source"],
                                delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerow(record())
    assert inc.main(["--root", str(root)]) == 0
    assert any(row["word"] == "नेपालमा" for row in rows(root))


def test_hold_removes_only_previous_automatic_derived_row(tmp_path):
    root = fixture_root(tmp_path)
    inc.apply_case_confirmations(root, [record()])
    held = record()
    held["verdict"] = "HOLD"
    held["reading"] = ""
    result = inc.apply_case_confirmations(root, [held])
    assert result["removed_on_hold"] == 1
    assert not any(row["provenance"] == "auto_rule_confirmation" for row in rows(root))


def test_stale_confirmation_is_rejected_before_publish(tmp_path, monkeypatch):
    root = fixture_root(tmp_path)
    before = (root / "data/gold/gold_extended.tsv").read_bytes()
    monkeypatch.setattr(inc, "phonemize_word", lambda word: {"phones": "wrong phones"})
    with pytest.raises(RuntimeError, match="no longer matches"):
        inc.apply_case_confirmations(root, [record()])
    assert (root / "data/gold/gold_extended.tsv").read_bytes() == before
