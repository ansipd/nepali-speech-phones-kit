"""Compatibility launcher for the guarded unattended corpus coordinator.

Without --apply this is analysis-only. Existing audit/loop/STOP is preserved.
The legacy --cycle-minutes / --pause switches are accepted for task launch
compatibility but cannot authorize a correction, rule, or Gold change.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.autonomous_cycle import main


def _compat_main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--cycle-minutes", type=float, default=0.0)
    parser.add_argument("--pause", type=int, default=None)
    args, remaining = parser.parse_known_args()
    forwarded = list(remaining)
    if args.pause is not None:
        forwarded += ["--seconds-between-rounds", str(args.pause)]
    if "--once" not in forwarded and "--forever" not in forwarded:
        forwarded.append("--forever")
    return main(forwarded)


if __name__ == "__main__":
    os.environ["NSPC_DISABLE_NEURAL"] = "1"
    sys.exit(_compat_main())
