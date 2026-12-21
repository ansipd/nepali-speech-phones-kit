"""Portable compact-corpus behavior used by the guarded coordinator."""
from pathlib import Path

import pytest

from tools.autonomous_cycle import refresh_vocabulary
from tools import build_gold_extended as b


def test_missing_corpus_is_optional_for_clean_installs(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "ROOT", str(tmp_path))
    monkeypatch.setattr(b, "CORPUS", str(tmp_path / "corpus_vocabulary.txt"))
    assert b._corpus_paths() == []


def test_compact_vocabulary_is_idempotent_and_cap_rejects_without_data_loss(tmp_path):
    path = tmp_path / "corpus_vocabulary.txt"
    assert refresh_vocabulary(str(path), {"नेपाल", "ले"}) == 2
    assert refresh_vocabulary(str(path), {"नेपाल", "गएर"}) == 1
    first = path.read_bytes()
    assert refresh_vocabulary(str(path), {"नेपाल", "ले", "गएर"}) == 0
    assert path.read_bytes() == first
    with pytest.raises(ValueError, match="limit"):
        refresh_vocabulary(str(path), {"अज्ञात"}, limit=2)
    assert path.read_bytes() == first


def test_vocabulary_addition_is_an_observation_not_gold_promotion(tmp_path):
    path = tmp_path / "vocabulary.txt"
    refresh_vocabulary(str(path), ["नगर"])
    assert path.read_text(encoding="utf-8").strip() == "नगर"
