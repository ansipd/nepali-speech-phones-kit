# -*- coding: utf-8 -*-
"""Standalone L1-L3 + schema gate.

The resolvers' built-in gate only fires when they actually WRITE lexicon rows
(`bak is None` -> early return), so a DATA-ONLY change (an `apply_oov_attemptB`
update) or a tooling change is never gated by them. This runner gates ANY state
by reusing the exact gate functions from `tools/auto_resolve_loans.py`, so the
verdict is identical to the in-pipeline gate.

Usage:
    python tools/run_gate.py

Exit code: 0 = PASS, 1 = FAIL.
"""
import importlib.util
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _load_arl():
    spec = importlib.util.spec_from_file_location(
        "arl", os.path.join(ROOT, "tools", "auto_resolve_loans.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def schema_check():
    """(ok, [violation, ...], data_rows) over the 12-column lexicon schema."""
    bad = []
    rows = 0
    with io.open(LEX, encoding="utf-8") as fh:
        for i, ln in enumerate(fh, 1):
            if ln.startswith("#") or not ln.strip():
                continue
            rows += 1
            ncols = len(ln.rstrip("\n").split("\t"))
            if ncols != 12:
                bad.append("line %d: %d cols" % (i, ncols))
    return (not bad), bad, rows


def main():
    arl = _load_arl()

    ok, total = arl.gold_accuracy()
    l1 = (ok == arl.EXPECTED_GOLD)
    print("L1 gold      : %d/%d %s" % (ok, total, "OK" if l1 else "FAIL"))

    sha = arl.l3_sha()
    l3 = (sha == arl.EXPECTED_L3)
    print("L3 snapshot  : %s %s" % (sha, "OK" if l3 else "FAIL"))

    l2, tail = arl.l2_ok()
    print("L2 suite     : %s" % ("OK" if l2 else "FAIL"))
    if not l2 and tail.strip():
        print("   ...%s" % tail.strip().splitlines()[-1])

    sok, bad, rows = schema_check()
    print("schema       : %s  (%d data rows, %d violations)"
          % ("OK" if sok else "FAIL", rows, len(bad)))
    for b in bad[:10]:
        print("   %s" % b)

    good = l1 and l2 and l3 and sok
    print("GATE         : %s" % ("PASS" if good else "FAIL"))
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
