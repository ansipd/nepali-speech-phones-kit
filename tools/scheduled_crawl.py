# -*- coding: utf-8 -*-
"""Morning/evening corpus refresh across every portal in scrape_corpus.SOURCES.

Runs one fresh crawl, keeps the dated crawl file, and unions its words into
`audit/crawl_accumulated.txt` so later audit rounds see the growing corpus
instead of only the newest 60-minute sample. Also refreshes
`audit/crawl_latest.txt` with the newest crawl.

Usage:
  python tools/scheduled_crawl.py --slot am
  python tools/scheduled_crawl.py --slot pm --crawl-minutes 60
"""
import argparse
import io
import os
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "audit", "loop", "CORPUS_REFRESH_LOG.txt")
ACCUM = os.path.join(ROOT, "audit", "crawl_accumulated.txt")
LATEST = os.path.join(ROOT, "audit", "crawl_latest.txt")


def log(msg):
    line = "%s %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    with io.open(LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def read_words(path):
    out = set()
    if not os.path.exists(path):
        return out
    with io.open(path, encoding="utf-8") as fh:
        for line in fh:
            w = line.strip()
            if w and not w.startswith("#"):
                out.add(w)
    return out


def write_words(path, words):
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        for w in sorted(words):
            fh.write(w + "\n")
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", choices=["am", "pm"], required=True)
    ap.add_argument("--crawl-minutes", type=float, default=60)
    ap.add_argument("--max-pages", type=int, default=5000)
    ap.add_argument("--pages-per-home", type=int, default=60)
    ap.add_argument("--hub-links", type=int, default=400)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--links-per-article", type=int, default=15)
    ap.add_argument("--sleep", type=float, default=0.6)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    tag = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = "audit/crawl_%s_%s.txt" % (args.slot, tag)
    freq = "audit/crawl_%s_%s_freq.tsv" % (args.slot, tag)

    log("=== %s crawl start tag=%s minutes=%g max_pages=%d ===" %
        (args.slot.upper(), tag, args.crawl_minutes, args.max_pages))
    t0 = time.time()
    import subprocess
    cmd = [sys.executable, os.path.join(ROOT, "tools", "crawl_fresh_corpus.py"),
           "--out", out, "--counts-out", freq,
           "--max-pages", str(args.max_pages),
           "--pages-per-home", str(args.pages_per_home),
           "--hub-links", str(args.hub_links),
           "--depth", str(args.depth),
           "--links-per-article", str(args.links_per_article),
           "--sleep", str(args.sleep),
           "--deadline-minutes", str(args.crawl_minutes)]
    p = subprocess.run(cmd, cwd=ROOT)
    elapsed = time.time() - t0
    if p.returncode != 0:
        log("crawl FAILED rc=%d elapsed=%.1fs" % (p.returncode, elapsed))
        return p.returncode

    new_words = read_words(os.path.join(ROOT, out))
    accum = read_words(ACCUM)
    before = len(accum)
    accum |= new_words
    write_words(ACCUM, accum)
    write_words(LATEST, new_words)

    log("crawl done: words=%d new_to_accum=%d accum=%d (was %d) elapsed=%.1fs"
        % (len(new_words), len(accum) - before, len(accum), before, elapsed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
