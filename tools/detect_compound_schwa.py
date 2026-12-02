# -*- coding: utf-8 -*-
"""Detect compound-schwa errors automatically — the class missed in UNSURE.

Structure of the error (found 2026-11-29):
  word = HOST + MEMBER, where
    - HOST is a known Gold/lexicon word whose reading ends in a CONSONANT
    - MEMBER (rest of the word) phonemizes to a reading starting with a CONSONANT
    - engine reading = HOST_reading + ['a'] + MEMBER_reading   (extra schwa)
  Correct compound = HOST_reading + MEMBER_reading (schwa deleted at join).

Two independent sources are required:
  1. the governed HOST reading (Gold/lexicon authority), and
  2. the MEMBER reading (its own phonemized reading matches the engine tail).

Words where the member begins with a vowel (e.g. अनुसार = a n u s a: r) are
excluded — their 'a' is the member's own onset, not an extra schwa.

Output: TSV of high-confidence candidates. Nothing is auto-applied.
"""
import argparse
import io
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text     # noqa: E402

DEV = re.compile(r"^[\u0900-\u097f]+$")
VOWELS = {"a", "a:", "i", "i:", "u", "u:", "e", "ai", "o", "au", "~", "a:~", "e~", "ai~"}


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-examples", type=int, default=0,
                    help="require N Gold compound examples of host deleting")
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
    silver = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "Google Gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2:
            silver.setdefault(q[0], q[1])

    words = [ln.strip().split("\t")[0] for ln in io.open(args.words, encoding="utf-8")
             if ln.strip() and not ln.startswith("#") and DEV.fullmatch(ln.strip().split("\t")[0])]
    host_keys = sorted(known, key=len, reverse=True)

    cands = []
    stats = Counter()
    for w in words:
        if w in gold or w in lex or w in silver:
            continue
        stats["checked"] += 1
        e = rd(w).split()
        if not e:
            continue
        for host in host_keys:
            if len(host) < 3 or len(host) >= len(w) or not w.startswith(host):
                continue
            hp = known[host].split()
            # host reading must be consumed exactly and end in a consonant
            if not hp or hp[-1] in VOWELS or e[:len(hp)] != hp:
                continue
            # engine has an extra 'a' right after the host reading
            if len(e) <= len(hp) + 1 or e[len(hp)] != "a":
                continue
            tail = e[len(hp) + 1:]
            if not tail or tail[0] in VOWELS:
                # member begins with a vowel -> 'a' is its own onset, not extra
                continue
            member = w[len(host):]
            # source 2: the member's own reading must match the engine tail
            mr = rd(member).split()
            if not mr or mr != tail:
                continue
            # optional: Gold compound example of this host deleting schwa
            examples = [x for x in gold if x.startswith(host) and len(x) > len(host)
                        and gold[x].split()[:len(hp)] == hp
                        and len(gold[x].split()) > len(hp)
                        and gold[x].split()[len(hp)] != "a"]
            if len(examples) < args.min_examples:
                continue
            target = " ".join(hp + tail)
            cands.append((w, " ".join(e), host, known[host], member,
                          " ".join(mr), target, len(examples)))
            break

    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\tengine\thost\thost_reading\tmember\tmember_reading\ttarget\tgold_examples\n")
        for row in cands:
            fh.write("\t".join(str(x) for x in row) + "\n")
    print("stats:", dict(stats), "candidates:", len(cands))
    for row in cands[:40]:
        print("  %-20s host=%-10s member=%-14s -> %s" %
              (row[0], row[2], row[4], row[6][:60]))
    print("wrote", out)


if __name__ == "__main__":
    main()
