# -*- coding: utf-8 -*-
"""Gather a FRESH Nepali corpus from every portal in scrape_corpus.SOURCES.

Owner directive 2026-12-06: the loop must read NEW content every round — the
same homepage vocabulary is worthless. Two mechanisms guarantee that:

  * ALL portals (homepages + long-form/विचार section indexes) are fetched.
  * A persistent frontier (`audit/crawl_frontier.txt`) remembers every URL that
    has been fetched (`audit/crawl_visited.txt`). Each run spends its page
    budget on unseen articles, so successive rounds cannot re-read the same
    pages. Hub pages are re-read every run to discover newly published pieces;
    archive pagination links found on section indexes walk older long-form
    articles (विचार / feature / literature) that news homepages never expose.

Uses the existing scrape_corpus helpers (same canonicalisation, Hindi-bleed and
Latin filters). Writes a dated, deduped word list plus a frequency table. Does
NOT touch the existing corpus or any benchmark.

Usage:
  python tools/crawl_fresh_corpus.py --out audit/fresh_news_corpus_YYYYMMDD.txt \
      --counts-out audit/fresh_news_freq_YYYYMMDD.tsv --max-pages 5000
"""
import argparse
import io
import os
import sys
import time
import urllib.parse
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from tools import scrape_corpus as S          # noqa: E402

# Single source of truth: every portal scrape_corpus knows about, plus the
# long-form / opinion section indexes.
HOMES = list(S.SOURCES)
SECTIONS = [u for u in S.SECTION_SEEDS if u not in HOMES]
SEED_HUBS = HOMES + SECTIONS
SEED_SET = set(SEED_HUBS)


def _path(p):
    return p if os.path.isabs(p) else os.path.join(ROOT, p)


def load_urls(path):
    path = _path(path)
    if not os.path.exists(path):
        return []
    out = []
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            u = ln.strip()
            if u and not u.startswith("#"):
                out.append(u)
    return out


def save_urls(path, urls):
    path = _path(path)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        for u in urls:
            fh.write(u + "\n")
    os.replace(tmp, path)


def host_of(url):
    return urllib.parse.urlsplit(url).netloc.lower()


def is_hub(url):
    return url in SEED_SET or bool(S.HUB_PATH.search(urllib.parse.urlsplit(url).path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--counts-out", default="")
    ap.add_argument("--max-pages", type=int, default=5000)
    ap.add_argument("--pages-per-home", type=int, default=60)
    ap.add_argument("--hub-links", type=int, default=400,
                    help="links taken from each homepage/section index")
    ap.add_argument("--sleep", type=float, default=0.6)
    ap.add_argument("--depth", type=int, default=2,
                    help="1 = hub pages only; 2 = follow links on articles too")
    ap.add_argument("--links-per-article", type=int, default=15)
    ap.add_argument("--deadline-minutes", type=float, default=0,
                    help="stop after this many minutes (0 = no limit)")
    ap.add_argument("--frontier", default="audit/crawl_frontier.txt",
                    help="persistent queue of URLs not yet fetched")
    ap.add_argument("--visited", default="audit/crawl_visited.txt",
                    help="persistent set of URLs already fetched")
    ap.add_argument("--no-frontier", action="store_true",
                    help="ephemeral crawl (no persistent frontier/visited state)")
    args = ap.parse_args()

    deadline = time.time() + args.deadline_minutes * 60 if args.deadline_minutes else None
    counts = Counter()
    errors = 0
    pages = 0

    # ---- persistent crawl state -------------------------------------------
    if args.no_frontier:
        visited, frontier = set(), []
    else:
        visited = set(load_urls(args.visited))
        frontier = [u for u in load_urls(args.frontier) if u not in visited]

    fetched = set()
    scheduled = set(SEED_HUBS) | set(visited)

    # Homepages/sections first; article + archive links are then drawn
    # round-robin per site so a shared budget gives every portal a turn.
    home_queue = list(SEED_HUBS)
    site_links = {}
    site_order = []
    for u in SEED_HUBS:
        h = host_of(u)
        if h not in site_order:
            site_order.append(h)
    for u in frontier:
        h = host_of(u)
        if h not in site_order:
            site_order.append(h)
        site_links.setdefault(h, []).append(u)
    rr = [0]

    def pop_next():
        if home_queue:
            return home_queue.pop(0)
        n = len(site_order)
        for _ in range(n):
            host = site_order[rr[0] % n]
            rr[0] += 1
            bucket = site_links.get(host)
            if bucket:
                return bucket.pop(0)
        return None

    def pending():
        return len(home_queue) + sum(len(v) for v in site_links.values())

    def save_words():
        out = _path(args.out)
        with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
            for w in sorted(counts):
                fh.write(w + "\n")
        if args.counts_out:
            with io.open(_path(args.counts_out), "w", encoding="utf-8",
                         newline="\n") as fh:
                for w, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
                    fh.write("%s\t%d\n" % (w, n))

    def save_state():
        if args.no_frontier:
            return
        remaining = []
        for h in site_order:
            remaining.extend(site_links.get(h, ()))
        save_urls(args.frontier, remaining)
        save_urls(args.visited, sorted(visited))

    while pages < args.max_pages:
        if deadline and time.time() >= deadline:
            print("deadline reached", flush=True)
            break
        url = pop_next()
        if url is None:
            print("frontier exhausted", flush=True)
            break
        if url in fetched:
            continue
        # seed hubs are re-read every run to discover new articles; everything
        # else is fetched exactly once (that is what makes each round new).
        if url in visited and url not in SEED_SET:
            continue
        fetched.add(url)
        try:
            html = S.fetch(url)
        except Exception as exc:
            errors += 1
            print("ERR %s %r" % (url, exc), flush=True)
            continue
        visited.add(url)
        # Extraction is per-page best-effort: one malformed page must never
        # abort the whole crawl (this is what silently killed the 08:41,
        # 10:47 and 12:41 rounds).
        try:
            words, _ignored, _hindi = S.words(html)
            # Hub pages yield many links (sections + archive pagination) and
            # are always expanded — gating them on the page budget would stop
            # after the first few portals. Article pages yield related links.
            if is_hub(url):
                links = S.page_links(html, url)[:args.hub_links]
            elif args.depth >= 2 and pages + pending() < args.max_pages:
                links = S.article_links(html, url)[:args.links_per_article]
            else:
                links = []
        except Exception as exc:
            errors += 1
            print("ERR-EXTRACT %s %r" % (url, exc), flush=True)
            continue
        counts.update(words)
        pages += 1
        if pages % 25 == 0:
            print("pages=%d uniq=%d sites=%d pending=%d errors=%d" %
                  (pages, len(counts), len(site_order), pending(), errors),
                  flush=True)
            save_words()   # incremental: never lose data if interrupted
            if pages % 250 == 0:
                save_state()
        bucket = site_links.setdefault(host_of(url), [])
        for link in links:
            if link not in visited and link not in scheduled:
                scheduled.add(link)
                bucket.append(link)
        time.sleep(args.sleep)

    save_words()
    save_state()
    print("wrote", _path(args.out), "words:", len(counts))
    print("pages=%d errors=%d frontier_left=%d visited=%d" %
          (pages, errors, pending(), len(visited)))


if __name__ == "__main__":
    main()
