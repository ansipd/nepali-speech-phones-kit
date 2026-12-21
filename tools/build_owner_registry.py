# -*- coding: utf-8 -*-
"""Build the owner-verified registry: one row per owner decision.

The registry is an index/provenance ledger, not a new authority.  It records
where each owner-verified word is stored:

  gold     -> data/gold/gold.tsv            (owner authority / benchmark)
  lexicon  -> nspc/data/verified_lexicon.tsv (engine override)
  none     -> no row needed (engine already correct) or corrupt/unsure
  corrupt  -> audit/loop/CORRUPT_WORDS.tsv   (never pin)

Sources merged (in this order, first wins on the word key):
  1. audit/loop/CORRUPT_WORDS.tsv
  2. data/gold/gold.tsv rows that carry an owner ruling (manual list below)
  3. nspc/data/verified_lexicon.tsv rows whose source_batch mentions "owner"
  4. MANUAL_RULINGS (explicit rulings that left no row, e.g. क्वेर)

Run:  python tools\\build_owner_registry.py
Out:  data/verified/owner_rulings.tsv
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "verified", "owner_rulings.tsv")

# Explicit rulings that are not recoverable from a stored row.
# (word, phones, status, store, canonical, ruled_date, evidence)
MANUAL_RULINGS = [
    ("लाठीचार्ज", "l a: Th i c a: r j", "VERIFIED", "gold", "", "2026-12-06",
     "owner ruling: लाठी + चार्ज, no final schwa; Gold row 2807 amended"),
    ("गद्दीनशीन", "g a d d i n a s i n", "VERIFIED", "gold", "", "2026-12-06",
     "owner ruling: canonical spelling of गद्दीनसीन (गद्दी + नशीन); Gold row 3696"),
    ("क्वेर", "k w e r", "VERIFIED", "none", "", "2026-12-06",
     "owner ruling: valid English loan; engine already produced k w e r, no row needed"),
    ("सिर्ज", "", "CORRUPT", "corrupt", "सृजान", "2026-12-06",
     "owner ruling: corrupt OCR spelling (सिर्ज/सीर्ज); never pin, never pass"),
    ("पर्च्डले", "", "CORRUPT", "corrupt", "", "2026-12-05",
     "owner ruling: corrupt OCR/typo artifact; never pin"),
]


def rows(path):
    out = []
    for ln in io.open(path, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if ln.strip() and q and not q[0].startswith("#"):
            out.append(q)
    return out


def date_from(text):
    m = re.search(r"(20\d\d)[-_]?(\d\d)[-_]?(\d\d)", text)
    if m:
        return "%s-%s-%s" % m.groups()
    return ""


def main():
    reg = {}

    def add(word, phones, status, store, canonical, date, evidence, batch):
        if not word or word in reg:
            return
        reg[word] = [word, phones, status, store, canonical, date, evidence, batch]

    # 1. corrupt registry
    for q in rows(os.path.join(ROOT, "audit", "loop", "CORRUPT_WORDS.tsv"))[1:]:
        add(q[0], "", "CORRUPT", "corrupt", "", q[2] if len(q) > 2 else "", q[1], "")

    # 2. Gold rows with owner rulings (manual provenance)
    gold = {}
    for q in rows(os.path.join(ROOT, "data", "gold", "gold.tsv"))[1:]:
        if len(q) >= 3:
            gold[q[1]] = q[2]

    # 3. lexicon owner batches
    for q in rows(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")):
        batch = q[5] if len(q) > 5 else ""
        if "owner" not in batch.lower():
            continue
        add(q[0], q[1], "VERIFIED", "lexicon", "", date_from(batch),
            "owner batch " + batch, batch)

    # 4. explicit rulings last (they win only if absent)
    for word, phones, status, store, canon, date, ev in MANUAL_RULINGS:
        add(word, phones or gold.get(word, ""), status, store, canon, date, ev, "owner_ruling")

    # Canonical-spelling pointers for variant rows already in the registry.
    if "गद्दीनसीन" in reg:
        reg["गद्दीनसीन"][4] = "गद्दीनशीन"

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with io.open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\tphones\tstatus\tstore\tcanonical\truled_date\truled_by\tevidence\tbatch\n")
        for word in sorted(reg):
            r = reg[word]
            r.insert(6, "owner")
            fh.write("\t".join(r) + "\n")

    from collections import Counter
    print("rows", len(reg))
    print(Counter(r[2] for r in reg.values()))
    print(Counter(r[3] for r in reg.values()))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
