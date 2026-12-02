# -*- coding: utf-8 -*-
"""Gather a FRESH Nepali corpus from three news sites for a held-out benchmark.

Sites: setopati, onlinekhabar, ekantipur. Uses the existing scrape_corpus
helpers (same canonicalisation, Hindi-bleed and Latin filters). Writes a dated,
deduped word list plus a frequency table. Does NOT touch the existing corpus or
any benchmark — this is a separate, fresh held-out sample.

Usage:
  python tools/crawl_fresh_corpus.py --out audit/fresh_news_corpus_YYYYMMDD.txt \
      --counts-out audit/fresh_news_freq_YYYYMMDD.tsv --max-pages 300 --sleep 1.2
"""
import argparse
import io
import os
import sys
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from tools import scrape_corpus as S          # noqa: E402

HOMES = [
    "https://www.setopati.com/",
    "https://www.onlinekhabar.com/",
    "https://ekantipur.com/",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--counts-out", default="")
    ap.add_argument("--max-pages", type=int, default=300)
    ap.add_argument("--pages-per-home", type=int, default=40)
    ap.add_argument("--sleep", type=float, default=1.2)
    ap.add_argument("--depth", type=int, default=1,
                    help="1 = homepage->articles; 2 = also follow links on articles")
    ap.add_argument("--links-per-article", type=int, default=12)
    ap.add_argument("--deadline-minutes", type=float, default=0,
                    help="stop after this many minutes (0 = no limit)")
    args = ap.parse_args()

    deadline = time.time() + args.deadline_minutes * 60 if args.deadline_minutes else None
    counts = Counter()
    visited, errors = set(), 0
    queue = list(HOMES)
    pages = 0

    def save():
        out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
        with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
            for w in sorted(counts):
                fh.write(w + "\n")
        if args.counts_out:
            cpath = args.counts_out if os.path.isabs(args.counts_out) \
                else os.path.join(ROOT, args.counts_out)
            with io.open(cpath, "w", encoding="utf-8", newline="\n") as fh:
                for w, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
                    fh.write("%s\t%d\n" % (w, n))

    while queue and pages < args.max_pages:
        if deadline and time.time() >= deadline:
            print("deadline reached", flush=True)
            break
        url = queue.pop(0)
        if url in visited:
            continue
        visited.add(url)
        try:
            html = S.fetch(url)
        except Exception as exc:
            errors += 1
            print("ERR %s %r" % (url, exc), flush=True)
            continue
        words, _ignored, _hindi = S.words(html)
        counts.update(words)
        pages += 1
        if pages % 25 == 0:
            print("pages=%d uniq=%d queue=%d errors=%d" %
                  (pages, len(counts), len(queue), errors), flush=True)
            save()   # incremental: never lose data if interrupted
        # collect article links from homepages; optionally deeper from articles
        if pages + len(queue) < args.max_pages:
            if url in HOMES:
                links = S.article_links(html, url)[:args.pages_per_home]
            elif args.depth >= 2:
                links = S.article_links(html, url)[:args.links_per_article]
            else:
                links = []
            for link in links:
                if link not in visited:
                    queue.append(link)
        time.sleep(args.sleep)

    save()
    out = args.out if os.path.isabs(args.out) else os.path.join(ROOT, args.out)
    print("wrote", out, "words:", len(counts))
    print("pages=%d errors=%d" % (pages, errors))


if __name__ == "__main__":
    main()
