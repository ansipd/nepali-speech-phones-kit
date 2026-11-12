# -*- coding: utf-8 -*-
"""A6: scheduler-independent launcher code (NOT registered).

The nine historical harvest deaths all had the same cause: the loop was a
WorkBuddy managed background task, so closing the app/session killed it. This
module builds a Windows detached-process launch that survives the launching
session and records a per-launch manifest.

IMPORTANT:
  * This file is launcher CODE, not a scheduler registration.
  * No Windows Scheduled Task, service, or startup entry is created here.
  * Default mode is DRY-RUN. An actual detached launch requires `--execute`.
  * Both WorkBuddy automations remain PAUSED until A5/A6 and N clean local
    cycles are proven.

Usage (dry run, safe default):
    python tools/scheduler_launcher.py --until 07:30

Actual detached launch, only after the gates above are satisfied:
    python tools/scheduler_launcher.py --until 07:30 --execute
"""
import argparse
import io
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SCRIPT = os.path.join(ROOT, "tools", "night_shift.py")
DEFAULT_LOG = os.path.join(ROOT, "audit", "scheduler_launcher.log")
DEFAULT_MANIFEST = os.path.join(ROOT, "audit",
                                "scheduler_launcher_manifest.json")


def build_command(py, script, until, pages, depth, max_pages, sec_per_page):
    """Pure command builder. Always includes `--skip-wait` and a deadline."""
    if not py or not script or not until:
        raise ValueError("py, script and --until are mandatory")
    return [py, script,
            "--until", str(until),
            "--pages", str(pages),
            "--depth", str(depth),
            "--max-pages", str(max_pages),
            "--sec-per-page", str(sec_per_page),
            "--skip-wait"]


def manifest_for(argv, cwd, log_path, pid=None):
    """Pure manifest record. `registered` is deliberately always false."""
    return dict(
        launcher="NSPC-SCHEDULER-INDEPENDENT-LAUNCHER-v1-20261112",
        launched_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        argv=list(argv), cwd=cwd, log=log_path, pid=pid,
        session_independent=True,
        registered=False, scheduler="NONE",
        note=("Launcher code only. No Windows Scheduled Task or service was "
              "registered. WorkBuddy automations remain PAUSED."))


def launch(argv, cwd, log_path, manifest_path):
    """Detach one process on Windows and write a per-launch manifest."""
    if os.name != "nt":
        raise RuntimeError("detached launcher requires Windows (os.name='nt')")
    os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
    os.makedirs(os.path.dirname(manifest_path) or ".", exist_ok=True)
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0x00000008) |
             getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200))
    with io.open(log_path, "ab", buffering=0) as log:
        p = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                             stdout=log, stderr=subprocess.STDOUT,
                             creationflags=flags, close_fds=True)
    manifest = manifest_for(argv, cwd, log_path, p.pid)
    with io.open(manifest_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    return p.pid, manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--py", default=sys.executable)
    ap.add_argument("--script", default=DEFAULT_SCRIPT)
    ap.add_argument("--until", default="07:30")
    ap.add_argument("--pages", type=int, default=60)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--max-pages", type=int, default=8000)
    ap.add_argument("--sec-per-page", type=float, default=3.0)
    ap.add_argument("--cwd", default=ROOT)
    ap.add_argument("--log", default=DEFAULT_LOG)
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST)
    ap.add_argument("--execute", action="store_true",
                    help="actually detach a process; without this it is DRY-RUN")
    a = ap.parse_args()

    argv = build_command(a.py, a.script, a.until, a.pages, a.depth,
                         a.max_pages, a.sec_per_page)
    manifest = manifest_for(argv, a.cwd, a.log)
    if not a.execute:
        print("DRY_RUN: no process launched, no scheduler registered")
        print(json.dumps(manifest, ensure_ascii=False, indent=2,
                         sort_keys=True))
        return 0
    pid, manifest = launch(argv, a.cwd, a.log, a.manifest)
    print("LAUNCHED pid=%d manifest=%s" % (pid, a.manifest))
    print("registered=%s scheduler=%s"
          % (manifest["registered"], manifest["scheduler"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
