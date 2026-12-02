# -*- coding: utf-8 -*-
"""Generate a review sheet for one batch of daily words (autonomous loop).

Reads the real frequency list, skips words already verified in Gold or the
lexicon (and words already judged in an earlier batch), runs each remaining
word through the PUBLIC pipeline, and attaches the independent outside-list
reading when one exists. The assistant fills in verdict / correct_phones /
reason by hand before any fix is applied.

Usage:
    python tools/judge_batch.py --batch 001 --limit 200
"""
import argparse
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import text as T          # noqa: E402
from nspc.core import lexicon as L       # noqa: E402
from nspc.core import resources as R     # noqa: E402

FREQ = os.path.join(ROOT, "audit", "corpus_freq.tsv")
GOOGLE = os.path.join(ROOT, "data", "gold", "Google Gold.tsv")
LEDGER = os.path.join(ROOT, "audit", "daily_judgements.tsv")
OUTDIR = os.path.join(ROOT, "audit", "loop")
DEV = re.compile(r"^[\u0900-\u097f]+$")


def load_freq(path):
    rows = []
    for ln in io.open(path, encoding="utf-8"):
        if ln.startswith("#") or not ln.strip():
            continue
        p = ln.rstrip("\n").split("\t")
        if len(p) == 2 and p[1].isdigit():
            rows.append((p[0], int(p[1])))
    return rows


def load_gold():
    out = set()
    with io.open(R.gold_path(), encoding="utf-8") as fh:
        fh.readline()
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 2:
                out.add(p[1])
    return out


def load_google():
    out = {}
    with io.open(GOOGLE, encoding="utf-8") as fh:
        fh.readline()
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0] not in out:
                out[p[0]] = p[1]
    return out


def load_judged():
    out = set()
    if not os.path.exists(LEDGER):
        return out
    with io.open(LEDGER, encoding="utf-8") as fh:
        fh.readline()
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if p:
                out.add(p[0])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True, help="e.g. 001")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--freq", default=FREQ)
    ap.add_argument("--words", help="use this newline/TSV word list instead of the frequency ranking")
    ap.add_argument("--source", choices=("corpus", "google"), default="corpus",
                    help="google = sample words from the outside list itself (all referenced)")
    args = ap.parse_args()

    os.makedirs(OUTDIR, exist_ok=True)
    gold = load_gold()
    lex = set(L.default()._entries)
    google = load_google()
    judged = load_judged()

    if args.source == "google" and not args.words:
        pool = [(w, 0) for w in google
                if DEV.fullmatch(w) and w not in gold and w not in lex
                and w not in judged]
        with_ref = pool
        without_ref = []
    elif args.words:
        words = []
        seen_words = set()
        for ln in io.open(args.words, encoding="utf-8"):
            w = ln.strip().split("\t")[0]
            if w and w not in seen_words:
                seen_words.add(w)
                words.append((w, 0))
        pool = [(w, n) for w, n in words
                if DEV.fullmatch(w) and w not in gold and w not in lex
                and w not in judged]
    else:
        pool = [(w, n) for w, n in load_freq(args.freq)
                if DEV.fullmatch(w) and w not in gold and w not in lex
                and w not in judged]
    # Prioritise words that actually have an outside-list reference. Without
    # one the judge can only label the word UNVERIFIED, so filling a batch with
    # unreferenced words wastes the review. Keep the pool order deterministic.
    with_ref = [(w, n) for w, n in pool if w in google]
    without_ref = [(w, n) for w, n in pool if w not in google]
    picked = with_ref[args.offset:args.offset + args.limit]
    if len(picked) < args.limit:
        picked += without_ref[:args.limit - len(picked)]

    out = os.path.join(OUTDIR, "BATCH_%s_review.tsv" % args.batch)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("rank\tword\tfreq\tengine_phones\tipa\tsource\t"
                 "outside_phones\toutside_match\tverdict\tcorrect_phones\treason\n")
        for i, (w, n) in enumerate(picked, 1):
            recs = T.phonemize_text(w)
            phones = " ".join(p for r in recs for p in r["phones"].split())
            ipa = " ".join(r["ipa"] for r in recs)
            src = "+".join(sorted({r["source"] for r in recs})) or "rule"
            ext = google.get(w, "")
            match = "yes" if ext and ext == phones else ("no" if ext else "none")
            fh.write("%d\t%s\t%d\t%s\t%s\t%s\t%s\t%s\t\t\t\n" %
                     (i, w, n, phones, ipa, src, ext, match))
    print("picked %d words (pool %d) -> %s" % (len(picked), len(pool), out))


if __name__ == "__main__":
    main()
