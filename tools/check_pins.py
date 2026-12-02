# -*- coding: utf-8 -*-
"""Mandatory pin check before accepting a WRONG verdict (autonomous loop).

Usage:
    python tools/check_pins.py खोज विषयमा

Prints every test line that mentions the word. If any line pins a pronunciation
or names an owner ruling, the word must be marked DISPUTED, not WRONG — the
tests and the owner rulings are the final authority.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")
DOCS = [os.path.join(ROOT, "AUDIT_2026-11-19.md"),
        os.path.join(ROOT, "SCHWA_AUDIT_2026-11-19.md"),
        os.path.join(ROOT, "REGRESSION_2026-11-19.md")]


def main():
    words = sys.argv[1:]
    for w in words:
        print("=== %s ===" % w)
        hits = 0
        for name in sorted(os.listdir(TESTS)):
            if not name.endswith(".py"):
                continue
            path = os.path.join(TESTS, name)
            for n, ln in enumerate(io.open(path, encoding="utf-8", errors="replace"), 1):
                if w in ln:
                    print("  %s:%d: %s" % (name, n, ln.strip()[:200]))
                    hits += 1
        for path in DOCS:
            if not os.path.exists(path):
                continue
            for n, ln in enumerate(io.open(path, encoding="utf-8", errors="replace"), 1):
                if w in ln:
                    print("  %s:%d: %s" % (os.path.basename(path), n, ln.strip()[:200]))
                    hits += 1
        print("  hits: %d" % hits)


if __name__ == "__main__":
    main()
