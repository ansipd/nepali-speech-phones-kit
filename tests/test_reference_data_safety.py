"""Governing checks for reference-data and explicit neural separation."""
import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest
import tomllib

from nspc import phonemize_text
from nspc.neural import load_pure_neural
from tools.export_reviewed_reference import REVIEWED, export

ROOT = Path(__file__).resolve().parents[1]


def test_primary_api_is_deterministic_and_punct_is_metadata():
    rows = phonemize_text("नगर, गएर।")
    assert [r["punct_after"] for r in rows] == [",", "।"]
    assert [r["pause"] for r in rows] == ["short", "long"]


def test_explicit_neural_loader_contains_bundled_assets():
    model = load_pure_neural(use_c_kernel=False)
    assert model is not None
    assert model.backend == "python"
    assert all(model.phonemize_word("नमस्ते"))
    # Importing the primary nspc package does not instantiate this backend.
    assert "pure_neural_g2p" not in json.dumps(phonemize_text("नमस्ते"))


def test_optional_assets_are_packaged():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assets = config["tool"]["setuptools"]["package-data"]["nspc"]
    assert "data/*.b64" in assets
    assert "core/*.c" in assets
    assert "neural/*.md" in assets


def test_extended_builder_never_reads_historical_external_reference():
    code = (ROOT / "tools" / "build_gold_extended.py").read_text(encoding="utf-8")
    assert 'SILVER = os.path.join' not in code
    assert '"D": "silver_match"' not in code
    assert 'r"D:\\workspace"' not in code


def test_extended_file_has_no_silver_match_rows():
    with (ROOT / "data/gold/gold_extended.tsv").open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    assert rows
    assert not any(r["provenance"] == "silver_match" for r in rows)
    assert not any(r["source"] == "Silver agrees with engine" for r in rows)


def test_reviewed_reference_export_is_separate_and_strict(tmp_path):
    source = tmp_path / "extended.tsv"
    rows = [
        ["word", "phones", "ipa", "word_type", "provenance", "source", "freq"],
        ["आमा", "a: m a:", "", "native", "verified", "gold.tsv:1", ""],
        ["खाने", "kh a: n e", "", "native", "lexicon", "generated", ""],
        ["राम", "r a: m", "", "native", "silver_match", "silver", ""],
        ["सुन", "s u n", "", "native", "audit_correction", "review_ledger.tsv", ""],
    ]
    with source.open("w", encoding="utf-8-sig", newline="") as fh:
        fh.write("\n".join("\t".join(r) for r in rows) + "\n")
    target = tmp_path / "reviewed.tsv"
    assert export(str(source), str(target)) == 2
    with target.open(encoding="utf-8-sig", newline="") as fh:
        out = list(csv.DictReader(fh, delimiter="\t"))
    assert {r["word"] for r in out} == {"आमा", "सुन"}
    assert all(r["provenance"] in REVIEWED for r in out)


def test_special_correction_is_not_discarded_by_engine_matching():
    # Pinned owner corrections can legitimately differ from current output.
    from tools.export_reviewed_reference import export
    source = tmp_file("owner.tsv", [
        ["word", "phones", "ipa", "word_type", "provenance", "source", "freq"],
        ["नगर", "n a g a r", "", "native", "owner_correction", "owner_ruling", ""],
    ])
    target = source.with_name("out.tsv")
    assert export(str(source), str(target)) == 1


def tmp_file(name, rows):
    p = ROOT / ".pytest_tmp" / name
    p.parent.mkdir(exist_ok=True)
    p.write_text("\n".join("\t".join(r) for r in rows) + "\n",
                 encoding="utf-8-sig")
    return p
