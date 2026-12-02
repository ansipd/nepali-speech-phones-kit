# -*- coding: utf-8 -*-
"""Build a CALIBRATED error shortlist from the productive candidates.

Keeps a candidate ONLY if the Gold evidence is strong:
  - the host has Gold compound examples that DELETE the schwa at the join
    (e.g. स्वरूप->स्वरूपमा deletes, मन->मनकुमार deletes), AND
  - the engine has an extra schwa at that join.
Loanwords flagged by has_english_loan_ending are excluded (they keep schwa).
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import normalize as NZ   # noqa: E402
from nspc.core.text import phonemize_text  # noqa: E402


def rd(w):
    return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))


def main():
    cand = ROOT + r"\audit\loop\PRODUCTIVE_test.tsv"
    out = ROOT + r"\audit\loop\ERROR_SHORTLIST.tsv"
    gold = {}
    for ln in io.open(ROOT + r"\data\gold\gold.tsv", encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            gold[q[1]] = q[2]
    lex = {}
    for ln in io.open(ROOT + r"\nspc\data\verified_lexicon.tsv", encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#"):
            lex.setdefault(q[0], q[1])

    # Gold hosts that DELETE schwa: words starting with host where host reading
    # is immediately followed by another consonant token (no 'a' at join)
    delete_hosts = {}
    for w, p in gold.items():
        hp = p.split()
        for n in range(len(w) - 1, 2, -1):
            host = w[:n]
            if host in gold:
                hpr = gold[host].split()
                if hp[:len(hpr)] == hpr and len(hp) > len(hpr) and hp[len(hpr)] != "a":
                    delete_hosts.setdefault(host, []).append((w, p))
                    break

    rows = []
    for ln in io.open(cand, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if q[0] == "word" or len(q) < 3:
            continue
        w, eng, sig = q[0], q[1], q[2]
        if "extra schwa" not in sig:
            continue
        # REMOVED (owner ruling 2026-11-29): the old code excluded loan-ending
        # words assuming they keep schwa. That was WRONG — loans like अवार्डस्
        # and place-names like आइजनकोट DELETE schwa at the join too. Keep them.
        # if NZ.has_english_loan_ending(w):
        #     continue
        e = eng.split()
        m = sig.split("root ")[1].split(":")[0] if "root " in sig else ""
        if m in delete_hosts:
            rows.append((w, eng, m, str(len(delete_hosts[m])),
                         " | ".join("%s=%s" % x for x in delete_hosts[m][:2])))

    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\tengine\thost\tgold_delete_examples\tsignals\n")
        for r in rows:
            fh.write("\t".join(r) + "\n")
    print("calibrated shortlist:", len(rows))
    for w, e, h, n, ex in rows[:40]:
        print("  %-20s host=%-12s gold_examples=%-3s engine=%s" %
              (w, h, n, e[:55]))
    print("wrote", out)


if __name__ == "__main__":
    main()
