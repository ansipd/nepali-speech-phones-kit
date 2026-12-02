# -*- coding: utf-8 -*-
"""Strict triage for one audit round — CLASSIFICATION ONLY, never applies.

Inputs (tag supplied on CLI):
  OWNER_SAMPLE_<tag>.tsv  — 40 random held-out readings
  PRODUCTIVE_<tag>.tsv    — compound-schwa shortlist
  COMPOUND_<tag>.tsv      — greedy compound detector (review queue only)
  NAMESUF_<tag>.tsv       — bounded name-suffix detector (safe class)

For compound candidates, independently re-find the LONGEST known Gold/lexicon
word whose reading is an exact engine prefix. This catches the अप्सराकली class
where the detector picked a shorter, wrong split.

Outputs: audit/loop/REVIEW_<tag>.md with per-section counts and word lists.
"""
import argparse
import io
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text     # noqa: E402
from nspc.core import inventory as INV        # noqa: E402

VOWELS = {"a", "a:", "i", "i:", "u", "u:", "e", "ai", "o", "au", "~", "a:~", "e~", "ai~"}
LOOP = os.path.join(ROOT, "audit", "loop")


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def load_known():
    gold, lex = {}, {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            gold[q[1]] = q[2]
    for ln in io.open(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#"):
            lex.setdefault(q[0], q[1])
    known = dict(gold)
    known.update(lex)
    return gold, lex, known


def rows_of(fn):
    p = os.path.join(LOOP, fn)
    if not os.path.exists(p):
        return []
    out = []
    for ln in io.open(p, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if q[0] not in ("word", "Word") and q[0]:
            out.append(q)
    return out


def classify(w, eng, known, host_keys):
    """Return (status, reason, target)."""
    e = eng.split()
    best = None
    for h in host_keys:
        if len(h) >= len(w) or not w.startswith(h):
            continue
        hp = known[h].split()
        if hp and e[:len(hp)] == hp:
            best = (h, hp)
            break
    if not best:
        return "UNSURE", "no known host prefix", ""
    host, hp = best
    if len(e) <= len(hp) or e[len(hp)] != "a":
        return "KEEP", "no extra 'a' after longest host '%s'" % host, ""
    member = w[len(host):]
    tail = e[len(hp) + 1:]
    mr = rd(member).split()
    if not mr or mr[0] in VOWELS:
        return "KEEP", "member '%s' starts with vowel -> 'a' legitimate" % member, ""
    if mr != tail:
        return "UNSURE", "member '%s' reading %s != tail %s" % (member, " ".join(mr), " ".join(tail)), ""
    target = " ".join(hp + tail)
    if any(t not in INV.VALID for t in target.split()):
        return "UNSURE", "non-canonical target", ""
    return "CANDIDATE", "host '%s' + member '%s'" % (host, member), target


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    args = ap.parse_args()
    tag = args.tag
    gold, lex, known = load_known()
    host_keys = sorted(known, key=len, reverse=True)

    out = []
    out.append("# Strict round review %s\n" % tag)

    # 1. owner sample
    sample = rows_of("OWNER_SAMPLE_%s.tsv" % tag)
    out.append("## OWNER_SAMPLE: %d rows (manual read)\n" % len(sample))
    for q in sample:
        out.append("- %s | %s" % (q[0], " ".join(q[1:])[:90]))

    # 2. productive shortlist
    prod = rows_of("PRODUCTIVE_%s.tsv" % tag)
    cnt = Counter()
    prod_rows = []
    for q in prod:
        st, why, tgt = classify(q[0], q[1] if len(q) > 1 else "", known, host_keys)
        cnt[st] += 1
        prod_rows.append((q[0], st, why, tgt))
    out.append("\n## PRODUCTIVE shortlist: %d rows | %s\n" % (len(prod), dict(cnt)))
    for w, st, why, tgt in prod_rows:
        if st != "KEEP":
            out.append("- [%s] %s | %s | target=%s" % (st, w, why[:65], tgt[:55]))

    # 3. compound detector
    comp = rows_of("COMPOUND_%s.tsv" % tag)
    cnt2 = Counter()
    comp_rows = []
    for q in comp:
        st, why, tgt = classify(q[0], q[1] if len(q) > 1 else "", known, host_keys)
        cnt2[st] += 1
        comp_rows.append((q[0], st, why, tgt))
    out.append("\n## COMPOUND (review queue only): %d rows | %s\n" % (len(comp), dict(cnt2)))
    for w, st, why, tgt in comp_rows:
        if st != "KEEP":
            out.append("- [%s] %s | %s | target=%s" % (st, w, why[:65], tgt[:55]))

    # 4. name-suffix (bounded safe class)
    ns = rows_of("NAMESUF_%s.tsv" % tag)
    fixrows = [q for q in ns if len(q) > 3 and q[3] == "FIX"]
    unsurerows = [q for q in ns if len(q) > 3 and q[3] == "UNSURE"]
    out.append("\n## NAMESUF: %d FIX / %d UNSURE\n" % (len(fixrows), len(unsurerows)))
    for q in fixrows:
        ok = all(t in INV.VALID for t in q[2].split()) and q[0] not in known
        out.append("- %s | %s | canonical+new=%s | %s" % (q[0], q[2], ok, q[4] if len(q) > 4 else ""))
    for q in unsurerows[:15]:
        out.append("- UNSURE %s | %s" % (q[0], q[4] if len(q) > 4 else ""))

    p = os.path.join(LOOP, "REVIEW_%s.md" % tag)
    io.open(p, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
    print("wrote", p)
    print("productive:", dict(cnt), "compound:", dict(cnt2),
          "namesuf FIX:", len(fixrows), "UNSURE:", len(unsurerows))


if __name__ == "__main__":
    main()
