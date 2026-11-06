# -*- coding: utf-8 -*-
"""Cluster the most recently APPENDED lexicon rows (Directive 3 preparation).

WHY
---
Adding rows to `verified_lexicon.tsv` is maintenance, not improvement. The only
real improvement is a REDUCTION in the baseline OoV flag rate obtained by
generalising a recurring lexicon pattern into a native ENGINE RULE.

This tool finds the candidate. For the last N data rows (file order == append
order, because the resolver APPENDS and never rebuilds):

  * ECHO      -- the row's stored phones equal the lexicon-bypassed (rule-only)
                 reading. The row re-states the engine's own default, so it
                 contributes NOTHING: it is pure maintenance surface.
  * OVERRIDE  -- the stored phones differ from the rule path. This is a real
                 correction, and the SHAPE of the delta is the rule candidate.

The OVERRIDE deltas are then clustered by their structural signature so the top
cluster can be drafted as a `rules.py` generalisation.

READ-ONLY. Usage:
    python tools/cluster_recent_lexicon.py [--n 1000] [--csv PATH]
"""
import argparse
import collections
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from nspc.core import normalize as _nz          # noqa: E402
from nspc.core import lexicon as _lex           # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def data_rows():
    out = []
    with io.open(LEX, encoding="utf-8-sig") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 12:
                out.append(p)
    return out


def bypass(lx, word):
    s = _nz.canonicalize(word)
    saved = lx._entries.pop(s, None)
    try:
        toks, *_ = lx.process(word)
        return toks
    finally:
        if saved is not None:
            lx._entries[s] = saved


def signature(stored, rule):
    """Structural label for the stored-vs-rule delta.

    Describes WHAT KIND of correction the row makes, which is what a rule would
    have to reproduce. Uses a MULTISET difference, not set membership: `a` is a
    vowel token that occurs many times in a word, so set membership makes a
    plain "the rule drops one schwa" look like a SUBSTITUTION (both sides
    contain `a`) and hides the single largest cluster in the registry.
    """
    cs = collections.Counter(stored)
    cr = collections.Counter(rule)
    extra = sorted((cs - cr).elements())      # in stored, not in rule
    missing = sorted((cr - cs).elements())    # in rule, not in stored
    if not extra and not missing:
        return "IDENTICAL" if stored == rule else "REORDER_ONLY"
    parts = []
    if extra:
        parts.append("RULE_DROPS:%s" % ",".join(extra[:3]))
    if missing:
        parts.append("RULE_INSERTS:%s" % ",".join(missing[:3]))
    if len(stored) != len(rule):
        parts.append("LEN%+d" % (len(stored) - len(rule)))
    return "|".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--csv", default=None)
    args = ap.parse_args()

    lx = _lex.default()
    rows = data_rows()
    recent = rows[-args.n:]
    print("lexicon data rows        : %d" % len(rows))
    print("analysed (last appended) : %d" % len(recent))
    print()

    echo, over = [], []
    for p in recent:
        w, stored = p[0], p[1].split()
        try:
            rule = bypass(lx, w)
        except Exception as e:                          # noqa: BLE001
            rule = ["ERROR:%s" % e]
        rec = (w, " ".join(stored), " ".join(rule),
               p[3], p[4], p[5], p[8], p[10])
        (echo if list(stored) == list(rule) else over).append(rec)

    print("ECHO rows (row == rule path, contributes nothing) : %d  (%.1f%%)"
          % (len(echo), 100.0 * len(echo) / len(recent)))
    print("OVERRIDE rows (real correction)                   : %d  (%.1f%%)"
          % (len(over), 100.0 * len(over) / len(recent)))
    print()

    print("=" * 110)
    print("OVERRIDE clusters by structural signature (the rule candidates)")
    print("=" * 110)
    sig = collections.Counter()
    for _w, s, r, _et, _ph, _b, _ek, _ps in over:
        sig[signature(s.split(), r.split())] += 1
    print("  %-52s %6s" % ("signature", "count"))
    print("  " + "-" * 60)
    for k, c in sig.most_common(15):
        print("  %-52s %6d" % (k, c))
    print()

    print("=" * 110)
    print("OVERRIDE clusters by (exception_type, phenomenon)")
    print("=" * 110)
    ep = collections.Counter((r[3], r[4]) for r in over)
    print("  %-30s %-28s %6s" % ("exception_type", "phenomenon", "count"))
    print("  " + "-" * 68)
    for (et, ph), c in ep.most_common(15):
        print("  %-30s %-28s %6d" % (et[:30], ph[:28], c))
    print()

    print("=" * 110)
    print("ECHO clusters by (exception_type, phenomenon)  <- purge candidates")
    print("=" * 110)
    epe = collections.Counter((r[3], r[4]) for r in echo)
    print("  %-30s %-28s %6s" % ("exception_type", "phenomenon", "count"))
    print("  " + "-" * 68)
    for (et, ph), c in epe.most_common(15):
        print("  %-30s %-28s %6d" % (et[:30], ph[:28], c))

    if args.csv:
        with io.open(args.csv, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("kind\tword\tstored\trule_path\texception_type\tphenomenon\t"
                     "source_batch\tentry_kind\tphones_source\n")
            for tag, rs in (("ECHO", echo), ("OVERRIDE", over)):
                for r in rs:
                    fh.write("\t".join([tag] + list(r)) + "\n")
        print("\nwrote %s" % args.csv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
