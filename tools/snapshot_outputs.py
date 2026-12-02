# -*- coding: utf-8 -*-
"""Regression snapshot for NSPC-Kit (import-safe copy for the daily loop).

Captures the exact public-pipeline output for a fixed 60,000-word corpus
sample, every Gold word, every lexicon word, and fixed Latin/number probes.
Importing this module must have no side effects (the tool-directory import
test checks that).

Usage: python tools/snapshot_outputs.py OUTPUT.tsv
"""
import csv
import io
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _build():
    sys.path.insert(0, ROOT)
    from nspc.core import text as T
    from nspc.core import lexicon as L
    from nspc.core import resources as R

    random.seed(20261119)
    corpus = [w.strip() for w in io.open(os.path.join(ROOT, "audit", "corpus_latest.txt"),
                                         encoding="utf-8") if w.strip()]
    sample = random.sample(corpus, 60000)

    gold = []
    with io.open(R.gold_path(), encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            w = (r.get("word") or "").strip()
            if w:
                gold.append(w)
    lex = list(L.default()._entries)

    latin = """world Modi TikTok iPhone COVID twitter viber software update download
Windows chocolate note email WhatsApp YouTube Facebook Google Zoom Linux pizza taxi
quiz xylophone van water Omicron USA BBC NEPSE IPO ECL station hello kathmandu
Nepal Pokhara computer mobile phone bus school college online message video number
digital newspaper vaccine south download council cycle line wife down
डिजिटलको फेसबुकमा इन्टरनेट YouTubeको NEPSEमा COVID-19 iPhone15 T20 zzz qwerty
""".split()
    numbers = """२०८१-०५-१२ २०८१/०५/१२ २०८१.०५.१२ २०८१ साउन १२ १५% $5 $ 5 $1,500
₹५०० रु. ५०० रु ५०० -५ ३-४ १०:३० ९८४१२३४५६७ ९८४९६५८४९४ 2026-09-24
01-5429319 १४१७/०७६-२०७७ २०८३-८४ १-५ 12.5 12.55 1,50,000 .5
""".split()

    rows, seen = [], set()

    def add(kind, w):
        key = (kind, w)
        if key in seen:
            return
        seen.add(key)
        try:
            out = " ".join(r["phones"] for r in T.phonemize_text(w))
            err = ""
        except Exception as e:                               # noqa: BLE001
            out, err = "", repr(e)
        rows.append((kind, w, out, err))

    for w in sample:
        add("corpus", w)
    for w in gold:
        add("gold", w)
    for w in lex:
        add("lexicon", w)
    for w in latin:
        add("latin", w)
    for w in numbers:
        add("numbers", w)
    return rows


def main():
    out = sys.argv[1]
    rows = _build()
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("kind\tword\tphones\terror\n")
        for kind, w, phones, err in rows:
            fh.write("%s\t%s\t%s\t%s\n" % (kind, w, phones, err))
    print("wrote %s (%d rows)" % (out, len(rows)))


if __name__ == "__main__":
    main()
