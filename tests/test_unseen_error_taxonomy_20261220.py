# -*- coding: utf-8 -*-
"""Tests for tools/unseen_error_taxonomy.py (Swar-borrowed evaluation
diagnostics, 2026-12-20).

The tool is read-only and diagnostic: it must not alter engine, lexicon or
Gold/silver behaviour.  These tests pin the fold-layer semantics, the
structural error taxonomy, and the CLI/output contract on a synthetic
batch.
"""
import csv
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import unseen_error_taxonomy as T  # noqa: E402


SYNTH_ROWS = [
    # resolved by owner b<->w free variation
    {"word": "a", "gold_phones": tuple("b a w".split()),
     "engine_phones": tuple("w a b".split())},
    # resolved by क्ष convention fold
    {"word": "b", "gold_phones": tuple("k ch y a".split()),
     "engine_phones": tuple("ch y a".split())},
    # resolved by nasal+h fold
    {"word": "c", "gold_phones": tuple("s i m h a".split()),
     "engine_phones": tuple("s i ng h a".split())},
    # resolved only by optional final schwa
    {"word": "d", "gold_phones": tuple("p a r k a".split()),
     "engine_phones": tuple("p a r k".split())},
    # never resolved by any fold
    {"word": "e", "gold_phones": tuple("k a r".split()),
     "engine_phones": tuple("g a r".split())},
]


def test_cumulative_fold_layers_and_marginals():
    res = T.evaluate_rows(SYNTH_ROWS)
    layers = {x["layer"]: x for x in res["layers"]}
    assert set(layers) == {name for name, _ in T.FOLD_LAYERS}
    assert layers["strict"]["matches"] == 0
    assert layers["owner_bw"]["matches"] == 1
    assert layers["owner_bw"]["marginal"] == 1
    assert layers["owner_bw+ksha"]["matches"] == 2
    assert layers["owner_bw+ksha"]["marginal"] == 1
    assert layers["owner_bw+ksha+nasal_h"]["matches"] == 3
    assert layers["owner_bw+ksha+nasal_h"]["marginal"] == 1
    assert layers["owner_bw+ksha+nasal_h+loan_final_schwa"]["matches"] == 4
    assert layers["owner_bw+ksha+nasal_h+loan_final_schwa"]["marginal"] == 1
    assert res["headline_layer"] == "owner_bw"
    assert res["resolved_by_fold"] == {
        "owner_bw": 1,
        "owner_bw+ksha": 1,
        "owner_bw+ksha+nasal_h": 1,
        "owner_bw+ksha+nasal_h+loan_final_schwa": 1,
    }


def test_owner_bw_fold_only_equates_b_and_w():
    assert T.fold_bw(("b", "a", "w")) == T.fold_bw(("w", "a", "b"))
    assert T.fold_bw(("b", "a")) != T.fold_bw(("p", "a"))
    assert T.fold_bw(("b", "a", "r")) != T.fold_bw(("b", "a"))


def test_ksha_fold_collapses_documented_realizations():
    target = ("KSHA", "a")
    assert T.fold_ksha(("ch", "y", "a")) == target
    assert T.fold_ksha(("k", "ch", "y", "a")) == target
    assert T.fold_ksha(("k", "ch", "a")) == target
    assert T.fold_ksha(("k", "a", "ch", "a")) != target


def test_error_taxonomy_classes():
    assert T.classify_error(("k", "a", "r"), ("k", "a", "r", "a"))[0] == \
        "final_schwa_extra_engine"
    assert T.classify_error(("k", "a", "r", "a"), ("k", "a", "r"))[0] == \
        "final_schwa_missing_engine"
    assert T.classify_error(("k", "a", "r", "m"), ("k", "a", "r", "a", "m"))[0] == \
        "medial_schwa_extra_engine"
    assert T.classify_error(("k", "a", "r", "a", "m"), ("k", "a", "r", "m"))[0] == \
        "medial_schwa_missing_engine"
    assert T.classify_error(("k", "a", "r"), ("g", "a", "r")) == \
        ("single_substitution", "k->g")
    assert T.classify_error(("k", "a", "r"), ("k", "a", "r", "y"))[0] == \
        "insertion"
    assert T.classify_error(("k", "a", "r", "y"), ("k", "a", "r"))[0] == \
        "deletion"
    assert T.classify_error(("k", "a"), ("g", "i"))[0] == "replacement"
    assert T.classify_error(("k", "a", "r", "m"), ("g", "a", "m"))[0] == \
        "multiple"
    assert T.classify_error(("k", "a"), ("k", "a")) == ("", "")


def test_taxonomy_layer_controls_residual_counts():
    res = T.evaluate_rows(SYNTH_ROWS, taxonomy_layer="strict")
    # At strict, row a (b/w), row b (ksha), row c (nasal+h) and row d
    # (final a) are all residual.  Row a is one substitution block (b->w).
    assert sum(res["taxonomy"].values()) == 5
    assert res["taxonomy"].get("single_substitution", 0) >= 1
    res_final = T.evaluate_rows(
        SYNTH_ROWS, taxonomy_layer="owner_bw+ksha+nasal_h+loan_final_schwa")
    assert sum(res_final["taxonomy"].values()) == 1
    assert res_final["taxonomy"] == {"single_substitution": 1}


def test_cli_smoke_writes_tsv_and_json(tmp_path):
    src = tmp_path / "batch_unseen.tsv"
    src.write_text(
        "word\tgold_phones\tengine_phones\tmatch\tclass\n"
        "क\tk a r\ta\t0\t\n"
        "ख\tb a\ta\t0\t\n",
        encoding="utf-8",
    )
    out_tsv = tmp_path / "taxonomy.tsv"
    out_json = tmp_path / "summary.json"
    p = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "unseen_error_taxonomy.py"),
         "--input", str(src), "--show", "0",
         "--out", str(out_tsv), "--json-out", str(out_json)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, p.stderr
    assert "owner_bw" in p.stdout
    with out_tsv.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    assert len(rows) == 2
    assert set(rows[0]) >= {
        "word", "gold_phones", "engine_phones", "strict_match",
        "official_match", "resolved_by_fold", "taxonomy", "taxonomy_detail"}
    summary = json.loads(out_json.read_text(encoding="utf-8"))
    assert summary["total"] == 2
    assert summary["headline_layer"] == "owner_bw"
    assert len(summary["layers"]) == len(T.FOLD_LAYERS)
