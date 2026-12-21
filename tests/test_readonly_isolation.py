"""Read-only corpus runs can coexist safely with the production writer."""
import json
import subprocess
import sys
from pathlib import Path

from tools import autonomous_cycle as ac


def test_readonly_child_uses_separate_runtime_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "RUN", str(tmp_path / "producer-runtime"))
    lock = ac._proc_lock()
    corpus = tmp_path / "words.txt"
    corpus.write_text("नेपालमा\nजीवनको\n", encoding="utf-8")
    isolated = tmp_path / "readonly-runtime"
    root = Path(ac.__file__).parents[1]
    try:
        result = subprocess.run(
            [sys.executable, str(root / "tools" / "forever_loop.py"),
             "--once", "--resume-corpus", str(corpus),
             "--run-dir", str(isolated)],
            cwd=str(root), capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stderr
        status = json.loads((isolated / "latest.json").read_text(encoding="utf-8"))
        assert status["status"].startswith("DRY_RUN")
        assert status["candidates"] > 0
        assert not (isolated / "STOP").exists()
    finally:
        lock.close()


def test_isolated_readonly_does_not_use_production_stop_file(tmp_path, monkeypatch):
    producer_stop = tmp_path / "producer-loop" / "STOP"
    producer_stop.parent.mkdir()
    producer_stop.write_text("orderly production pause", encoding="utf-8")
    monkeypatch.setattr(ac, "STOP", str(producer_stop))
    corpus = tmp_path / "words.txt"
    corpus.write_text("नगर\nकिताब\n", encoding="utf-8")
    isolated = tmp_path / "only-test-runtime"
    result = ac.main(["--once", "--resume-corpus", str(corpus), "--run-dir", str(isolated)])
    assert result == 0
    assert producer_stop.read_text(encoding="utf-8") == "orderly production pause"
    assert not (isolated / "loop" / "STOP").exists()
    status = json.loads((isolated / "latest.json").read_text(encoding="utf-8"))
    assert status["status"].startswith("DRY_RUN")


def test_run_dir_cannot_be_used_to_bypass_production_writer(tmp_path):
    root = Path(ac.__file__).parents[1]
    result = subprocess.run(
        [sys.executable, str(root / "tools" / "forever_loop.py"),
         "--apply", "--run-dir", str(tmp_path)],
        cwd=str(root), capture_output=True, text=True, timeout=30)
    assert result.returncode == 2
    assert "only for isolated readonly" in result.stderr
