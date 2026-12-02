# -*- coding: utf-8 -*-
"""Run every regression check for one autonomous-loop batch and write a report.

Usage:
    python tools/run_batch_regression.py 001

The report is written to audit/loop/BATCH_NNN_gate.txt. A batch is ACCEPTED
only when every check passes: no unintended snapshot changes, 100% Gold,
unseen score not lower than the frozen 85.89%, 0 fuzz crashes, and a clean
pytest run.
"""
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOP = os.path.join(ROOT, "audit", "loop")
BASE = os.path.join(LOOP, "BASE.tsv")
BASE_UNSEEN = 85.89


def run(cmd):
    print("+ " + " ".join(cmd))
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (p.stdout or "") + (p.stderr or "")


def load(path):
    d = {}
    with io.open(path, encoding="utf-8") as fh:
        fh.readline()
        for ln in fh:
            q = ln.rstrip("\n").split("\t")
            if len(q) == 4:
                d[(q[0], q[1])] = (q[2], q[3])
    return d


def main():
    batch = sys.argv[1] if len(sys.argv) > 1 else "001"
    os.makedirs(LOOP, exist_ok=True)
    report = []
    ok = True

    after = os.path.join(LOOP, "BATCH_%s_after.tsv" % batch)
    run([sys.executable, os.path.join(ROOT, "tools", "snapshot_outputs.py"), after])
    a, b = load(BASE), load(after)
    changed = [(k, a[k], b.get(k)) for k in a if a[k] != b.get(k)]
    from collections import Counter
    bykind = Counter(k[0] for k, _, _ in changed)
    allowed = set()
    allow_path = os.path.join(LOOP, "BATCH_%s_allowed.tsv" % batch)
    if os.path.exists(allow_path):
        with io.open(allow_path, encoding="utf-8") as fh:
            for ln in fh:
                w = ln.strip()
                if w and not w.startswith("#"):
                    allowed.add(w)
    unexpected = [(k, v, x) for k, v, x in changed
                  if k[0] in ("corpus", "gold") and k[1] not in allowed]
    corpus = sum(1 for k, _, _ in unexpected if k[0] == "corpus")
    gold = sum(1 for k, _, _ in unexpected if k[0] == "gold")
    invalid = 0
    empty = 0
    try:
        sys.path.insert(0, ROOT)
        from nspc.core import inventory as INV
        invalid = sum(1 for v in b.values()
                      if any(t not in INV.VALID for t in v[0].split()))
        empty = sum(1 for v in b.values() if not v[0].strip())
    except Exception as exc:                                # noqa: BLE001
        report.append("inventory check failed: %r" % exc)
        ok = False
    report.append("SNAPSHOT changed by kind: %s" % dict(bykind))
    report.append("SNAPSHOT corpus changed=%d (unexpected; allowed=%d) gold changed=%d empty=%d invalid=%d"
                  % (corpus, len(allowed), gold, empty, invalid))
    if unexpected:
        report.append("SNAPSHOT unexpected corpus changes: %s" %
                      ", ".join("%s: %s => %s" % (k[1], v[0], (x or ("",))[0])
                                for k, v, x in unexpected[:10]))
    if corpus or gold or empty or invalid:
        ok = False

    pt = run([sys.executable, "-m", "pytest", "-q"])
    m = re.findall(r"(\d+) passed", pt)
    failed = re.findall(r"\b(\d+) failed\b", pt)
    errors = re.findall(r"\b(\d+) error", pt)
    report.append("PYTEST %s passed, %d failed, %d errors"
                  % (m[-1] if m else "0", int(failed[-1]) if failed else 0,
                     int(errors[-1]) if errors else 0))
    report.append("PYTEST tail: " + " | ".join(pt.strip().splitlines()[-3:]))
    if not m or failed or errors:
        ok = False

    fz = run([sys.executable, os.path.join(ROOT, "tools", "fuzz_engine.py")])
    fm = re.search(r"crashes:\s*(\d+)", fz)
    crashes = int(fm.group(1)) if fm else -1
    report.append("FUZZ crashes=%d" % crashes)
    if crashes != 0:
        ok = False

    ga = run([sys.executable, os.path.join(ROOT, "tools", "measure_gold_accuracy.py")])
    gm = re.findall(r"^ALL\s+(\d+)\s+(\d+)\s+([\d.]+)%", ga, re.M)
    report.append("GOLD " + "; ".join("%s/%s=%s%%" % (x[1], x[0], x[2]) for x in gm))
    if not gm or gm[0][1] != gm[0][0]:
        ok = False

    bu = run([sys.executable, os.path.join(ROOT, "tools", "benchmark_unseen.py"),
              "--words", os.path.join(LOOP, "BASE_unseen.tsv"),
              "--out", os.path.join(LOOP, "BATCH_%s_unseen.tsv" % batch)])
    um = re.search(r"exact matches:\s*(\d+)\s*/\s*(\d+)\s*=\s*([\d.]+)%", bu)
    score = float(um.group(3)) if um else -1.0
    report.append("UNSEEN %.2f%% (frozen 85.89%%)" % score)
    if score < BASE_UNSEEN - 0.001:
        ok = False

    report.insert(0, "BATCH %s GATE: %s" % (batch, "ACCEPT" if ok else "REJECT"))
    path = os.path.join(LOOP, "BATCH_%s_gate.txt" % batch)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(report) + "\n")
    print("\n".join(report))
    print("report:", path)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
