"""The extended-corpus writer must never reference an undefined destination."""
from pathlib import Path

import pytest

from tools import build_gold_extended as builder
from tools import safe_corpus_rebuild as safe


def test_atomic_lines_replaces_complete_utf8_file(tmp_path):
    target = tmp_path / "extended.tsv"
    target.write_text("previous content\n", encoding="utf-8")
    builder.atomic_lines(str(target), ["word\tphones\n", "५\tp a N c\n"])
    assert target.read_text(encoding="utf-8") == "word\tphones\n५\tp a N c\n"
    assert not Path(str(target) + ".tmp").exists()


def test_atomic_lines_leaves_previous_file_on_replace_failure(tmp_path, monkeypatch):
    target = tmp_path / "extended.tsv"
    target.write_text("previous content\n", encoding="utf-8")

    def fail_replace(source, destination):
        raise OSError("simulated atomic-replace failure")

    monkeypatch.setattr(builder.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated"):
        builder.atomic_lines(str(target), ["new content\n"])
    assert target.read_text(encoding="utf-8") == "previous content\n"


def test_safe_publisher_preserves_previous_complete_file_on_copy_failure(tmp_path, monkeypatch):
    output = tmp_path / "old.tsv"
    output.write_text("known complete", encoding="utf-8")
    monkeypatch.setattr(safe.shutil, "copyfile", lambda *args: (_ for _ in ()).throw(OSError("copy failed")))
    with pytest.raises(OSError, match="copy failed"):
        safe._atomic_copy(tmp_path / "temporary.tsv", output)
    assert output.read_text(encoding="utf-8") == "known complete"
    assert not list(tmp_path.glob("*.rebuild.tmp"))