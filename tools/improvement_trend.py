# -*- coding: utf-8 -*-
"""Read-only: report the accuracy/census trend across gated batches.

Used in every hourly report so "is the engine improving?" is answered with
numbers, not impressions. Gate files are the authoritative measurement.
"""
import glob
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOP = os.path.join(ROOT, "audit", "loop")

rows = []
for p in glob.glob(os.path.join(LOOP, "BATCH_*_gate.txt")):
    txt = io.open(p, encoding="utf-8", errors="replace").read()
    if "GATE: ACCEPT" not in txt:
        continue
    name = os.path.basename(p).replace("_gate.txt", "")
    gold = re.search(r"GOLD\s+(\d+)/(\d+)=([\d.]+)%", txt)
    unseen = re.search(r"UNSEEN\s+([\d.]+)%", txt)
    rules = re.search(r"GOLD\s+\d+/\d+=[\d.]+%;\s+(\d+)/", txt)
    tests = re.search(r"PYTEST\s+(\d+) passed", txt)
    m = os.path.getmtime(p)
    rows.append((m, name, unseen.group(1) if unseen else "?",
                 rules.group(1) + "/3684" if rules else "?",
                 tests.group(1) if tests else "?"))

rows.sort()
print("=== gated-batch trend (oldest -> newest) ===")
for _, name, unseen, rules, tests in rows:
    print("  %-32s unseen=%-7s rules-only=%-11s tests=%s" % (name, unseen, rules, tests))
if rows:
    print("\nlatest unseen: %s%% | oldest unseen: %s%%" % (rows[-1][2], rows[0][2]))
    print("gated ACCEPT batches:", len(rows))
