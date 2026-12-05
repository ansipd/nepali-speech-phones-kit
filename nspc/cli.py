# -*- coding: utf-8 -*-
"""
nspc/cli.py — command line frontend for the NSPC-Kit.

Examples
--------
  nspc --text "नमस्ते" --format ipa
  nspc --text "विकास" --format json
  nspc --file sentences.txt --format json
  nspc --tokens-file            # print the canonical inventory tokens
  nspc --self-check             # validate a production release (PASS/FAIL)

The CLI is a thin consumer of the core + adapters. It NEVER contains
linguistic rules. All text processing goes through the SINGLE public pipeline
(nspc.core.text.phonemize_text) shared with the validation tools and tests.
"""
import sys
import argparse

from .core import trace as _trace
from .core import text as _text
from .core.adapters import ipa as _ipa
from .core.adapters import json as _json


def _ensure_utf8_stdout():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _process_text(text, fmt, debug_clr=False):
    """Run the single public pipeline. Returns occurrence records (ordered,
    per-token) ready for the ipa/json adapters."""
    results = _text.phonemize_text(text)
    for r in results:
        if debug_clr:
            tr = _trace.trace_word_context(
                r["text"], prev=r["prev"], nxt=r["nxt"], window=r.get("window"))
            r["trace"] = tr["steps"]
            r["clr"] = tr["clr"]
        else:
            r["trace"] = ["pipeline: phonemize_text (shared public path)"]
    return results


def main(argv=None):
    _ensure_utf8_stdout()
    ap = argparse.ArgumentParser(prog="nspc", description="Nepali Speech Phones Kit")
    ap.add_argument("--text", help="Devanagari (or mixed) text")
    ap.add_argument("--file", help="path to a text file")
    ap.add_argument("--format", choices=["ipa", "json"],
                    default="ipa")
    ap.add_argument("--tokens-file", action="store_true",
                    help="print canonical inventory tokens and exit")
    ap.add_argument("--debug-clr", action="store_true",
                    help="print CLR (Contextual Lexical Resolution) debug trace "
                         "per token; does not change phoneme output")
    ap.add_argument("--self-check", action="store_true",
                    help="validate the production release and exit")
    args = ap.parse_args(argv)

    if args.tokens_file:
        from .core import inventory as _inv
        print(" ".join(sorted(_inv.ALL_TOKENS)))
        return 0

    if args.self_check:
        from . import selfcheck as _sc
        ok = _sc.run()
        return 0 if ok else 1

    if not args.text and not args.file:
        ap.error("provide --text or --file (or a --* meta flag)")

    text = args.text or ""
    if args.file:
        with open(args.file, encoding="utf-8-sig") as f:
            text = f.read()

    results = _process_text(text, args.format, debug_clr=args.debug_clr)

    if args.format == "ipa":
        for r in results:
            line = r["text"] + " -> " + _ipa.convert(r["tokens"])
            if args.debug_clr and r["clr"]:
                c = r["clr"]
                line += "   [CLR " + c["selected"] + " -> " + c["schwa action"] + "]"
            print(line)
    elif args.format == "json":
        print(_json.dumps(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
