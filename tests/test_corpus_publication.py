"""Publication safety: non-forced, verified, source-preserving synchronization."""
import json
from pathlib import Path
from subprocess import CompletedProcess

from tools import publish_corpus_round as pub


def fixture(tmp_path, commit="a" * 40, status="ACCEPTED"):
    root = tmp_path / "root"
    (root / "audit/automation").mkdir(parents=True)
    (root / "audit/automation/latest.json").write_text(json.dumps({"status": status, "commit": commit}), encoding="utf-8")
    return root


class Git:
    def __init__(self, head, remote_head, diverged=False, protected_diff=0):
        self.head = head
        self.remote_head = remote_head
        self.diverged = diverged
        self.protected_diff = protected_diff
        self.calls = []

    def __call__(self, root, arguments, expected=None):
        self.calls.append(arguments)
        assert not any(a in {"--force", "-f"} for a in arguments)
        if arguments[0] == "merge-base" and self.diverged:
            raise RuntimeError("remote has diverged")
        outputs = {
            ("rev-parse", "HEAD"): self.head,
            ("remote", "get-url", "origin"): pub.REMOTE,
            ("rev-parse", "origin/main"): self.remote_head,
            ("ls-remote", "origin", "refs/heads/main"): self.head + "\trefs/heads/main\n",
            ("push", "origin", self.head + ":main"): "published",
        }
        out = outputs.get(tuple(arguments), "")
        code = self.protected_diff if arguments[:2] == ["diff", "--quiet"] else 0
        return CompletedProcess(args=arguments, returncode=code, stdout=out, stderr="git error" if code else "")


def test_validated_commit_is_pushed_nonforced_and_remote_verified(tmp_path, monkeypatch):
    root = fixture(tmp_path)
    old, new = "b" * 40, "a" * 40
    fake = Git(new, old)
    monkeypatch.setattr(pub, "_execute", fake)
    result = pub.publish(root)
    assert result["status"] == "published"
    assert ["push", "origin", new + ":main"] in fake.calls
    assert ["ls-remote", "origin", "refs/heads/main"] in fake.calls


def test_already_published_does_need_no_push(tmp_path, monkeypatch):
    root = fixture(tmp_path)
    old = "a" * 40
    fake = Git(old, old)
    monkeypatch.setattr(pub, "_execute", fake)
    assert pub.publish(root)["status"] == "published"
    assert not any(command[0] == "push" for command in fake.calls)


def test_divergent_remote_cannot_be_forced_or_discarded(tmp_path, monkeypatch):
    root = fixture(tmp_path)
    fake = Git("a" * 40, "b" * 40, diverged=True)
    monkeypatch.setattr(pub, "_execute", fake)
    assert pub.main(["--root", str(root)]) == 0
    status = json.loads((root / "audit/automation/publication.json").read_text(encoding="utf-8"))
    assert status["status"] == "pending"
    assert status["commit"] == "a" * 40
    assert not any(command[0] == "push" for command in fake.calls)


def test_protected_word_change_blocks_publication(tmp_path, monkeypatch):
    root = fixture(tmp_path)
    fake = Git("a" * 40, "b" * 40, protected_diff=1)
    monkeypatch.setattr(pub, "_execute", fake)
    with pytest.raises(RuntimeError, match="protected Gold"):
        pub.publish(root)
    assert not any(command[0] == "push" for command in fake.calls)


def test_no_unvalidated_round_is_published(tmp_path, monkeypatch):
    root = fixture(tmp_path, status="validating")
    monkeypatch.setattr(pub, "_execute", lambda *args: (_ for _ in ()).throw(AssertionError("unexpected git call")))
    assert pub.publish(root)["status"] == "not_ready"


import pytest
