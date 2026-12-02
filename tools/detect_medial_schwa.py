# -*- coding: utf-8 -*-
"""Detect compound-schwa errors at INTERNAL junctions — the blind spot.

For a word with no outside reference, use known Gold hosts: if the word starts
with a known host whose governed reading ends in a consonant, the engine
should DELETE the schwa at the join. If the engine instead emits an extra 'a'
right after the host reading, flag it.

Example: स्वरूप = s w a r u p (no final a); Gold स्वरूपमा = s w a r u p m a:
  स्वरूपहाम्रा engine s w a r u p a h a: m r a: -> extra 'a' after host -> FLAG.

Usage: python tools/detect_medial_schwa.py --words <file> --out <tsv> [--limit N]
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


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--sample", type=int, default=40)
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
    silver = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "Google Gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2:
            silver.setdefault(q[0], q[1])

    # known hosts: words whose governed reading ends in a consonant
    VOWELS = {"a", "a:", "i", "i:", "u", "u:", "e", "ai", "o", "au", "~", "a:~"}
    hosts = {}
    for w, p in list(gold.items()) + list(lex.items()):
        toks = p.split()
        if len(w) >= 3 and toks and toks[-1] not in VOWELS:
            hosts[w] = p
    # sort hosts longest-first for greedy prefix matching
    host_keys = sorted(hosts, key=len, reverse=True)

    words = [ln.strip().split("\t")[0] for ln in io.open(args.words, encoding="utf-8")
             if ln.strip() and not ln.startswith("#")]
    if args.limit:
        words = words[:args.limit]

    findings = []
    checked = 0
    for w in words:
        if w in silver or w in gold or w in lex or not DEV.fullmatch(w):
            continue
        checked += 1
        e = rd(w).split()
        if not e:
            continue
        for host in host_keys:
            if len(host) >= len(w) or not w.startswith(host):
                continue
            hp = hosts[host].split()
            if e[:len(hp)] != hp:
                continue
            # engine has extra 'a' right after the host reading
            if len(e) > len(hp) and e[len(hp)] == "a":
                # is the next governed token a consonant-initial suffix?
                rest = e[len(hp) + 1:]
                if rest and rest[0] not in VOWELS:
                    findings.append((w, " ".join(e), host, hosts[host], " ".join(rest)))
                break

    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\tengine\thost\thost_reading\trest\n")
        for row in findings:
            fh.write("\t".join(row) + "\n")
    print("checked:", checked, "medial-schwa findings:", len(findings))
    for row in findings[:args.sample]:
        print("  %-20s host=%-12s (%s) engine=%s" %
              (row[0], row[2], row[3], row[1][:55]))
    print("wrote", out)


if __name__ == "__main__":
    main()
