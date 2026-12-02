# -*- coding: utf-8 -*-
"""Summarize the latest forever-loop results for the owner (read-only)."""
import glob
import io
import os
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOP = os.path.join(ROOT, "audit", "loop")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def last(paths):
    return sorted(paths, key=os.path.getmtime)[-1] if paths else None


def main():
    print("=== G2P AUDIT PROGRESS ===")
    print("time:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    census = len([l for l in io.open(LEX, encoding="utf-8")
                  if l.strip() and not l.startswith("#")])
    print("governed entries:", census)

    hb = os.path.join(LOOP, "FOREVER_HEARTBEAT.txt")
    if os.path.exists(hb):
        print("heartbeat:", io.open(hb, encoding="utf-8").read().strip())
    stop = os.path.join(LOOP, "STOP")
    print("STOP file:", "EXISTS (loop will stop)" if os.path.exists(stop) else "absent (loop running)")

    gates = last(glob.glob(os.path.join(LOOP, "BATCH_FOREVER_*_gate.txt")))
    if gates:
        print("\nlast forever gate:", os.path.basename(gates))
        print("\n".join(io.open(gates, encoding="utf-8").read().splitlines()[:7]))

    samples = last(glob.glob(os.path.join(LOOP, "OWNER_SAMPLE_*.tsv")))
    if samples:
        print("\nlatest owner sample:", os.path.basename(samples))
        rows = [ln.rstrip("\n").split("\t") for ln in io.open(samples, encoding="utf-8")][1:]
        print("  rows:", len(rows))

    findings = last(glob.glob(os.path.join(LOOP, "ERROR_HUNT_*.tsv")))
    if findings:
        rows = [ln.rstrip("\n").split("\t") for ln in io.open(findings, encoding="utf-8")][1:]
        from collections import Counter
        print("latest error hunt:", os.path.basename(findings),
              dict(Counter(r[1] for r in rows if len(r) > 1)))

    pend = os.path.join(LOOP, "STRICT_PENDING.txt")
    if os.path.exists(pend):
        print("pending:", io.open(pend, encoding="utf-8").readline().strip())


if __name__ == "__main__":
    main()
