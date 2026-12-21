"""Observed news frequency influences review order, never pronunciation truth."""
from types import SimpleNamespace

from tools import autonomous_cycle as ac


def test_crawler_counts_prioritize_general_words_over_alphabetical_order(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "ROOT", str(tmp_path))
    monkeypatch.setattr(ac, "authoritative_words", lambda root: set())
    monkeypatch.setattr(ac, "load_heldout", lambda root: set())
    monkeypatch.setattr(ac.LEXICON, "default", lambda: SimpleNamespace(_entries={}))
    monkeypatch.setattr(ac, "latest_phrase_records", lambda path: {})
    monkeypatch.setattr(ac.corrupt_words, "load", lambda: set())
    corpus = tmp_path / "corpus.txt"
    counts = tmp_path / "words.txt"
    corpus.write_text("कलम\nअज्ञात\nसरकार\nअकबर\n", encoding="utf-8")
    counts.write_text("अकबर\t100\nसरकार\t9\nअज्ञात\t50\nकलम\t2\n", encoding="utf-8")
    assert ac.select_words(str(corpus), 3, str(counts)) == ["अकबर", "अज्ञात", "सरकार"]


def test_inline_counts_remain_supported_when_table_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "ROOT", str(tmp_path))
    monkeypatch.setattr(ac, "authoritative_words", lambda root: {"जीवन"})
    monkeypatch.setattr(ac, "load_heldout", lambda root: set())
    monkeypatch.setattr(ac.LEXICON, "default", lambda: SimpleNamespace(_entries={}))
    monkeypatch.setattr(ac, "latest_phrase_records", lambda path: {})
    monkeypatch.setattr(ac.corrupt_words, "load", lambda: set())
    corpus = tmp_path / "words.tsv"
    corpus.write_text("कलम\t8\nजीवन\t100\nअकबर\t10\n", encoding="utf-8")
    assert ac.select_words(str(corpus), 2) == ["अकबर", "कलम"]
