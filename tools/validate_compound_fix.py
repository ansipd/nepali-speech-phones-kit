# -*- coding: utf-8 -*-
"""Independently validate a compound-schwa fix — NO reliance on detector split.

For each candidate word, find the LONGEST known Gold/lexicon word whose reading
is an exact prefix of the engine reading. That is the true host. Then:
  - if the next engine token is 'a' and the remaining word's own reading matches
    the tail, and the member begins with a consonant -> genuine extra schwa
  - if no such clean split exists -> UNSURE (never auto-applied)

This independently rejected अप्सराकली: longest known prefix is अप्सरा
(a p s a r a:) not अप्स, so the 'a' belongs to अप्सरा -> FAIL.

Usage: python tools/validate_compound_fix.py --compound <tsv> --out <tsv>
"""
import argparse
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text     # noqa: E402

VOWELS = {"a", "a:", "i", "i:", "u", "u:", "e", "ai", "o", "au", "~", "a:~", "e~", "ai~"}


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--compound", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    gold = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            gold[q[1]] = q[2]
    lex = {}
    for ln in io.open(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#"):
            lex.setdefault(q[0], q[1])
    known = dict(gold)
    known.update(lex)
    host_keys = sorted(known, key=len, reverse=True)

    rows = []
    for ln in io.open(args.compound, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if q[0] != "word" and len(q) >= 7:
            rows.append((q[0], q[1], q[6]))

    passed, failed = [], []
    for w, eng, detector_target in rows:
        e = eng.split()
        # find LONGEST known word whose reading is an exact prefix of engine
        best = None
        for host in host_keys:
            if len(host) >= len(w) or not w.startswith(host):
                continue
            hp = known[host].split()
            if hp and e[:len(hp)] == hp:
                best = (host, hp)
                break
        reason = None
        if not best:
            reason = "no known host prefix"
        else:
            host, hp = best
            # if engine continues directly with a consonant after host -> no extra schwa
            if len(e) <= len(hp):
                reason = "engine == host (no join)"
            elif e[len(hp)] != "a":
                reason = "no extra 'a' after longest host"
            else:
                member = w[len(host):]
                tail = e[len(hp) + 1:]
                # member must start with consonant
                mr = rd(member).split()
                if not mr or mr[0] in VOWELS:
                    reason = "member starts with vowel -> 'a' legitimate"
                elif mr != tail:
                    reason = "member reading mismatch"
                else:
                    target = " ".join(hp + tail)
                    passed.append((w, eng, target, "host '%s' + member '%s'" % (host, member)))
                    continue
        failed.append((w, eng, detector_target, reason))

    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\tengine\ttarget\tstatus\treason\n")
        for w, e, t, why in passed:
            fh.write("%s\t%s\t%s\tPASS\t%s\n" % (w, e, t, why))
        for w, e, t, why in failed:
            fh.write("%s\t%s\t%s\tFAIL\t%s\n" % (w, e, t, why))
    print("validated:", len(passed), "PASS /", len(failed), "FAIL ->", out)
    for w, e, t, why in passed[:30]:
        print("  PASS", w, "->", t[:55], "|", why)
    for w, e, t, why in failed[:12]:
        print("  FAIL", w, "-", why)


if __name__ == "__main__":
    main()
