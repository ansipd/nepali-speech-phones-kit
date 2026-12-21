"""Explicit full-gate and repository-scope checks for unattended commits."""
from unittest.mock import Mock

import pytest

from tools import autonomous_cycle as ac

ALLOWED = [
    "nspc/data/verified_lexicon.tsv",
    "data/verified/automatic_reviews.tsv",
]


def _prepare(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "ROOT", str(tmp_path))
    monkeypatch.setattr(ac, "_managed_outputs",
                        lambda: [str(tmp_path / p) for p in ALLOWED])


def test_failed_gate_never_reaches_commit(tmp_path, monkeypatch):
    _prepare(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(ac, "_git", lambda *args: calls.append(args) or {
        "diff": "nspc/data/verified_lexicon.tsv\n",
        "ls-files": "data/verified/automatic_reviews.tsv\nnspc/data/unrelated.tsv\n",
        "rev-parse": "a" * 40,
    }[args[0]])
    monkeypatch.setattr(ac, "_full_gate",
                        lambda: (_ for _ in ()).throw(RuntimeError("gate rejected")))
    with pytest.raises(RuntimeError, match="gate rejected"):
        ac._commit_scope("unit_reject")
    assert not any(c[0] in {"add", "commit"} for c in calls)


def test_full_gate_commits_new_provenance_and_returns_real_oid(tmp_path, monkeypatch):
    _prepare(tmp_path, monkeypatch)
    events = []

    def fake_git(*args):
        events.append(args[0])
        if args[:2] == ("diff", "--cached"):
            return "\n".join(ALLOWED) + "\n"
        return {
            "diff": "nspc/data/verified_lexicon.tsv\n",
            "ls-files": "data/verified/automatic_reviews.tsv\n",
            "rev-parse": "a" * 40,
            "add": "",
            "commit": "created",
        }[args[0]]

    monkeypatch.setattr(ac, "_git", fake_git)
    monkeypatch.setattr(ac, "_full_gate", lambda: events.append("gate"))
    assert ac._commit_scope("unit_accept") == "a" * 40
    assert events[-1] == "rev-parse"
    assert events.index("gate") < events.index("add") < events.index("commit")


def test_empty_round_does_not_claim_gate_or_commit_success(tmp_path, monkeypatch):
    _prepare(tmp_path, monkeypatch)
    monkeypatch.setattr(ac, "_git", lambda *args: "")
    gate = Mock(side_effect=AssertionError("unneeded gate call"))
    monkeypatch.setattr(ac, "_full_gate", gate)
    assert ac._commit_scope("empty") == ""
    gate.assert_not_called()
