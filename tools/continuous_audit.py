# -*- coding: utf-8 -*-
"""Continuous autonomous G2P audit: crawl -> strict cycle -> error hunt -> gate -> repeat.

Each round:
  1. Fresh corpus crawl (all portals in scrape_corpus.SOURCES, depth 2,
     time-bounded; morning/evening refreshes accumulate separately)
  2. Merge + build held-out pool (exclude Gold/lexicon/judged/unseen)
  3. Strict cycle (per-word judgment, two-source fixes, 50-fix batches, gate)
  4. Error hunter (actively looks for WRONG readings in KEEP words; root
     mismatches, family final-token contradictions, invalid tokens)
  5. Resolve findings by knowledge + Gold family; gate any fixes
  6. Repeat until --rounds or total deadline

Guardrails: Gold authoritative, Silver cross-check only, two sources for fixes,
no blanket suffix rules for homographs, full gate per apply with revert,
escalate only at 100+ pending. Every round is logged.

Usage:
  python tools/continuous_audit.py --rounds 3 --crawl-minutes 60 \
      --cycle-minutes 120
"""
import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import corrupt_words as _corrupt          # noqa: E402
from tools import scrape_corpus as _scrape           # noqa: E402

LOOP = os.path.join(ROOT, "audit", "loop")
LOG = os.path.join(LOOP, "CONTINUOUS_AUDIT_LOG.txt")
DEV = re.compile(r"^[\u0900-\u097f]+$")
# Single source of truth: the crawler consumes every portal listed here.
HOMES = list(_scrape.SOURCES)


def log(msg):
    print(msg, flush=True)
    with io.open(LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(msg + "\n")


def run(cmd, timeout=None):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def col(p, i=0, skip=0):
    out = set()
    path = p if os.path.isabs(p) else os.path.join(ROOT, p)
    if not os.path.exists(path):
        return out
    with io.open(path, encoding="utf-8") as fh:
        for k, ln in enumerate(fh):
            if k < skip or ln.startswith("#"):
                continue
            q = ln.rstrip("\n").split("\t")
            if len(q) > i and q[i]:
                out.add(q[i])
    return out


def census_count():
    LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
    return len([l for l in io.open(LEX, encoding="utf-8")
                if l.strip() and not l.startswith("#")])


def build_heldout(tag, crawl_path=None):
    prior = set()
    # Accumulated morning/evening crawls (tools/scheduled_crawl.py) plus the two
    # original merged samples. Without this the round only saw its own 60-minute
    # crawl and the pool could not grow between runs.
    for f in ("audit/crawl_accumulated.txt",
              "audit/fresh_news_merged_20261124.txt",
              "audit/fresh_news_merged2_20261125.txt"):
        prior |= col(f)
    # --resume-crawl passes an existing file whose name carries an EARLIER
    # tag; read that path directly instead of the fresh-tag name (the old
    # code silently dropped the resumed corpus from the held-out pool).
    crawl = col(crawl_path or ("audit/fresh_%s.txt" % tag))
    merged = prior | crawl
    gold = set()
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2:
            gold.add(q[1])
    # The pool must exclude the FULL runtime lexicon, not just the governed
    # file: curated tadbhava entries are already pinned by the engine, so
    # offering them as "unseen" words starved the judge (pool = 0 every round).
    from nspc.core import lexicon as _lexmod
    lex = set(_lexmod.default()._entries)
    judged = col("audit/daily_judgements.tsv", 0, 1)
    unseen = col("audit/loop/BASE_unseen.tsv")
    # Owner-ruled corrupt words (OCR/typo noise) never enter the review pool:
    # they are not lexical items and must not be "passed as correct".
    corrupt = _corrupt.load()

    import unicodedata

    def valid(w):
        return (DEV.fullmatch(w) and len(w) >= 3
                and not unicodedata.category(w[0]).startswith("M"))

    holdout = {w for w in merged if valid(w) and w not in gold
               and w not in lex and w not in judged and w not in unseen
               and w not in corrupt}
    mf = os.path.join(ROOT, "audit", "fresh_merged_%s.txt" % tag)
    hf = os.path.join(ROOT, "audit", "fresh_holdout_%s.txt" % tag)
    with io.open(mf, "w", encoding="utf-8", newline="\n") as fh:
        for w in sorted(merged):
            fh.write(w + "\n")
    with io.open(hf, "w", encoding="utf-8", newline="\n") as fh:
        for w in sorted(holdout):
            fh.write(w + "\n")
    # Freshness audit: how many pool words were never offered in an earlier
    # round. If this stays 0, the crawl is re-reading old content.
    seen_path = os.path.join(ROOT, "audit", "heldout_seen.txt")
    seen = col("audit/heldout_seen.txt")
    new_words = holdout - seen
    if new_words:
        with io.open(seen_path, "a", encoding="utf-8", newline="\n") as fh:
            for w in sorted(new_words):
                fh.write(w + "\n")
    return len(crawl), len(merged), len(holdout), hf, len(new_words)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--crawl-minutes", type=float, default=60)
    ap.add_argument("--cycle-minutes", type=float, default=120)
    ap.add_argument("--apply-threshold", type=int, default=50)
    ap.add_argument("--escalate", type=int, default=100)
    ap.add_argument("--resume-crawl", default="",
                    help="use an existing crawl file (skip crawling) for round 1")
    args = ap.parse_args()

    log("=== CONTINUOUS AUDIT started %s rounds=%d ===" %
        (datetime.now().strftime("%Y%m%d_%H%M%S"), args.rounds))
    for rnd in range(1, args.rounds + 1):
        tag = datetime.now().strftime("%Y%m%d_%H%M%S")
        log("--- ROUND %d/%d tag=%s ---" % (rnd, args.rounds, tag))

        # 1. crawl (or reuse an existing crawl for round 1)
        crawl_out = "audit/fresh_%s.txt" % tag
        if rnd == 1 and args.resume_crawl:
            crawl_out = args.resume_crawl
            log("reusing crawl: %s (%d words)" %
                (crawl_out, len(col(crawl_out))))
        else:
            log("crawling (%d min)..." % args.crawl_minutes)
            p = run([sys.executable, os.path.join(ROOT, "tools", "crawl_fresh_corpus.py"),
                     "--out", crawl_out, "--counts-out",
                     "audit/fresh_%s_freq.tsv" % tag, "--max-pages", "5000",
                     "--pages-per-home", "60", "--hub-links", "400",
                     "--depth", "2", "--links-per-article", "15", "--sleep", "0.6",
                     "--frontier", "audit/crawl_frontier.txt",
                     "--visited", "audit/crawl_visited.txt",
                     "--deadline-minutes", str(args.crawl_minutes)])
            if p.returncode != 0:
                err = ((p.stderr or "") + (p.stdout or "")).strip().splitlines()
                log("crawl rc=%d: %s" % (p.returncode,
                                         err[-1] if err else "(no output)"))
                # A killed/failed crawler leaves an incremental word file
                # behind. Keep the round alive on it instead of throwing the
                # work away; the held-out gate below still enforces freshness.
                partial = len(col(crawl_out)) if os.path.exists(
                    os.path.join(ROOT, crawl_out)) else 0
                if partial >= 100:
                    log("crawl failed; resuming from partial %s (%d words)"
                        % (crawl_out, partial))
                else:
                    log("crawl failed; stopping"); break
            log("crawl done: " + " | ".join((p.stdout or "").strip().splitlines()[-2:]))

        # 2. held-out
        ncrawl, nmerged, nhold, hf, nfresh = build_heldout(tag, crawl_out)
        log("corpus crawl=%d merged=%d heldout=%d fresh_new=%d" %
            (ncrawl, nmerged, nhold, nfresh))
        if nfresh == 0:
            log("WARNING: no words new to the audit this round (stale crawl)")
        if nhold < 100:
            log("too few held-out words; stopping"); break

        # 3. strict cycle
        log("strict cycle (%g min)..." % args.cycle_minutes)
        p = run([sys.executable, os.path.join(ROOT, "tools", "autonomous_strict_loop.py"),
                 "--words", os.path.relpath(hf, ROOT),
                 "--minutes", str(args.cycle_minutes), "--slice", "200",
                 "--apply-threshold", str(args.apply_threshold),
                 "--escalate", str(args.escalate)])
        if p.returncode != 0:
            err = ((p.stderr or "") + (p.stdout or "")).strip().splitlines()
            log("WARNING: strict cycle rc=%d: %s" %
                (p.returncode, err[-1] if err else "(no output)"))
        log((p.stdout or "").strip()[-2000:])

        # 4. error hunter on the held-out pool — actively looks for WRONG
        #    readings rather than defaulting to KEEP. Findings are NOT
        #    auto-applied: they go to a review queue and stop the round if
        #    numerous, so no single heuristic can silently change the engine.
        findings = "audit/loop/ERROR_HUNT_%s.tsv" % tag
        p = run([sys.executable, os.path.join(ROOT, "tools", "error_hunter.py"),
                 "--words", os.path.relpath(hf, ROOT), "--out", findings])
        summary = (p.stdout or "").strip().splitlines()[-1:] or [""]
        log("error hunter: " + summary[0])
        fpath = os.path.join(ROOT, findings)
        nfind = 0
        kinds = {}
        if os.path.exists(fpath):
            for ln in io.open(fpath, encoding="utf-8"):
                q = ln.rstrip("\n").split("\t")
                if len(q) > 1 and q[0] != "word":
                    nfind += 1
                    kinds[q[1]] = kinds.get(q[1], 0) + 1
        log("error-hunt findings: %d %s" % (nfind, kinds))
        if nfind >= args.escalate:
            log("STOP: %d error-hunt findings >= %d; needs review before next round"
                % (nfind, args.escalate))
            break

        # 4-auto. report routine findings (Silver proposals only; Silver is the
        #         independent cross-check and is NEVER rewritten by the loop)
        p = run([sys.executable, os.path.join(ROOT, "tools", "resolve_findings_auto.py")])
        log("auto-resolve findings:\n" + (p.stdout or "").strip()[-1200:])

        # 4a. discover evolving loan codas from error-hunt findings and
        #     lexicon patterns, screened against Gold (native words protected).
        #     Apply only on/after round 2 so a coda must recur across rounds
        #     before it becomes a rule (no single-round heuristic changes engine).
        apply_flag = ["--apply"] if rnd >= 2 else []
        p = run([sys.executable, os.path.join(ROOT, "tools", "discover_loan_codas.py")]
                + apply_flag)
        log("loan-coda discovery (apply=%s):\n%s" %
            (bool(apply_flag), (p.stdout or "").strip()[-1500:]))
        if apply_flag and "APPLIED" in (p.stdout or ""):
            log("new loan coda applied — full gate + engine re-verify required")
            gp = run([sys.executable, "-m", "pytest", "-q"])
            log("pytest after coda: " + (gp.stdout or "").strip().splitlines()[-1])

        # 4-sample. build a PER-CYCLE owner sample of passed words:
        #   20 random + 20 CALIBRATED Gold-host error candidates. This
        #   surfaces false negatives (the blind spot found 2026-11-29).
        prod = "audit/loop/PRODUCTIVE_%s.tsv" % tag
        run([sys.executable, os.path.join(ROOT, "tools", "productive_cycle.py"),
             "--words", os.path.relpath(hf, ROOT), "--out", prod, "--min-signals", "1"])
        # compound-schwa detector (the class missed in earlier rounds):
        # host reading + extra 'a' + member whose own reading matches the tail.
        comp = "audit/loop/COMPOUND_%s.tsv" % tag
        p = run([sys.executable, os.path.join(ROOT, "tools", "detect_compound_schwa.py"),
                 "--words", os.path.relpath(hf, ROOT), "--out", comp])
        log("compound-schwa detection: " + " ".join((p.stdout or "").splitlines()[:1]))
        # name-suffix detector (SAFE bounded class: कर्णी/मणि/कुमार/कुमारी)
        ns = "audit/loop/NAMESUF_%s.tsv" % tag
        p = run([sys.executable, os.path.join(ROOT, "tools", "detect_name_suffix_schwa.py"),
                 "--words", os.path.relpath(hf, ROOT), "--out", ns])
        log("name-suffix detection: " + " ".join((p.stdout or "").splitlines()[:1]))
        # whole-corpus two-source scan: provable joins the shortlists never
        # see (ट्रान्सफर/ह्यान्डबल class). HOLD classes (-सित/-तः/-सहित)
        # are never auto-FIX; candidates go to the strict review.
        c2s = "audit/loop/CORPUS2SRC_%s.tsv" % tag
        p = run([sys.executable, os.path.join(ROOT, "tools", "scan_two_source_corpus.py"),
                 "--fresh", crawl_out, "--out", c2s])
        log("corpus two-source: " + " ".join((p.stdout or "").splitlines()[:1]))
        short = "audit/loop/SHORTLIST_%s.tsv" % tag
        p = run([sys.executable, os.path.join(ROOT, "tools", "build_error_shortlist.py"),
                 "--productive", prod, "--out", short])
        log("error shortlist: " + " ".join((p.stdout or "").splitlines()[-2:]))
        if p.returncode != 0:
            log("WARNING: shortlist builder rc=%d" % p.returncode)
        sample_out = "audit/loop/OWNER_SAMPLE_%s.tsv" % tag
        run([sys.executable, os.path.join(ROOT, "tools", "make_owner_sample.py"),
             "--pool", os.path.relpath(hf, ROOT), "--medial", "audit/loop/ERROR_SHORTLIST.tsv",
             "--out", sample_out, "--random", "20", "--medial-n", "20",
             "--seed", str(rnd)])
        log("owner sample: " + sample_out)

        # 4b. align Silver to Gold + governed lexicon so the cross-check
        #     dataset stays mapped to the engine as the cycle moves forward.
        p = run([sys.executable, os.path.join(ROOT, "tools", "align_silver.py")])
        log("Silver align: " + (p.stdout or "").strip().splitlines()[0])

        # 5. stop if owner escalation pending
        pending = col("audit/loop/STRICT_PENDING.txt")
        log("round %d done; census=%d pending=%d" %
            (rnd, census_count(), len(pending)))
        if len(pending) >= args.escalate:
            log("ESCALATE: pending >= %d; stopping for owner" % args.escalate)
            break
    log("=== CONTINUOUS AUDIT ended %s ===" %
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
