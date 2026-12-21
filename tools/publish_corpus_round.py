"""Publish only a completed, validated automation commit to the project's main.

Network/permission failure preserves local accepted data as a pending sync, never
an invented success or a destructive merge/force-push. Manual caller --apply alone
never publishes; the scheduled host explicitly invokes this after a successful round.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

REMOTE = "https://github.com/ansipd/nepali-speech-phones-kit.git"
PROTECTED = ("data/gold/gold.tsv", "audit/heldout")


def _execute(root, arguments, expected=None):
    environment = os.environ.copy()
    environment.update(GCM_INTERACTIVE="Never", GIT_TERMINAL_PROMPT="0", NSPC_ENABLE_NEURAL="0")
    result = subprocess.run(["git", *arguments], cwd=root, capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=90, env=environment)
    if expected is not None and result.returncode != expected:
        raise RuntimeError((result.stderr or result.stdout or "git command failed")[-1500:])
    if expected is None and result.returncode:
        raise RuntimeError((result.stderr or result.stdout or "git command failed")[-1500:])
    return result


def _write_state(root, record):
    output = root / "audit/automation/publication.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(output)
    print(json.dumps(record, ensure_ascii=False), flush=True)


def publish(root):
    root = Path(root)
    report = root / "audit/automation/latest.json"
    state = json.loads(report.read_text(encoding="utf-8"))
    if state.get("status") != "ACCEPTED" or not state.get("commit"):
        record = {"status": "not_ready", "reason": "no validated round commit"}
        _write_state(root, record)
        return record
    commit = state["commit"]
    if len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
        raise RuntimeError("refusing an invalid validated commit identifier")
    if _execute(root, ["rev-parse", "HEAD"]).stdout.strip() != commit:
        raise RuntimeError("working-tree HEAD does not match the validated round")
    if _execute(root, ["remote", "get-url", "origin"]).stdout.strip() != REMOTE:
        raise RuntimeError("refusing to publish to an unapproved remote")
    if _execute(root, ["diff", "--quiet", "origin/main..HEAD", "--", *PROTECTED]).returncode:
        raise RuntimeError("protected Gold or held-out changes block publication")
    _execute(root, ["fetch", "origin", "main"])
    before = _execute(root, ["rev-parse", "origin/main"]).stdout.strip()
    if before != commit:
        _execute(root, ["merge-base", "--is-ancestor", before, commit])
        if _execute(root, ["rev-parse", "HEAD"]).stdout.strip() != commit:
            raise RuntimeError("repository changed during guarded publication")
        _execute(root, ["push", "origin", commit + ":main"])
    result = _execute(root, ["ls-remote", "origin", "refs/heads/main"])
    try:
        remote_head = result.stdout.split()[0]
    except IndexError as exc:
        raise RuntimeError("could not verify the remote commit; preserving the validated local commit") from exc
    if remote_head != commit:
        raise RuntimeError("remote main does not match the validated commit; no success claim")
    if _execute(root, ["rev-parse", "HEAD"]).stdout.strip() != commit:
        raise RuntimeError("local HEAD changed during publication")
    record = {"status": "published", "commit": commit, "remote": REMOTE}
    _write_state(root, record)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        publish(root)
        return 0
    except Exception as error:
        # A publication failure never rolls back a local, validated corpus commit.
        try:
            report = json.loads((root / "audit/automation/latest.json").read_text(encoding="utf-8"))
            commit = report.get("commit", "")
        except Exception:
            commit = ""
        _write_state(root, {"status": "pending", "commit": commit,
                            "reason": str(error), "remote": REMOTE})
        return 0


if __name__ == "__main__":
    sys.exit(main())
