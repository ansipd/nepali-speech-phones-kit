# -*- coding: utf-8 -*-
"""Continuous autonomous G2P audit: crawl -> strict cycle -> error hunt -> gate -> repeat.

Each round:
  1. Fresh corpus crawl (3 news sites, depth 2, time-bounded)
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

LOOP = os.path.join(ROOT, "audit", "loop")
LOG = os.path.join(LOOP, "CONTINUOUS_AUDIT_LOG.txt")
DEV = re.compile(r"^[\u0900-\u097f]+$")
HOMES = ["https://www.setopati.com/", "https://www.onlinekhabar.com/",
         "https://ekantipur.com/"]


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


def build_heldout(tag):
    prior = set()
    for f in ("audit/fresh_news_merged_20261124.txt", "audit/fresh_news_merged2_20261125.txt"):
        prior |= col(f)
    crawl = col("audit/fresh_%s.txt" % tag)
    merged = prior | crawl
    gold = set()
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2:
            gold.add(q[1])
    lex = col("nspc/data/verified_lexicon.tsv")
    judged = col("audit/daily_judgements.tsv", 0, 1)
    unseen = col("audit/loop/BASE_unseen.tsv")

    import unicodedata

    def valid(w):
        return (DEV.fullmatch(w) and len(w) >= 3
                and not unicodedata.category(w[0]).startswith("M"))

    holdout = {w for w in merged if valid(w) and w not in gold
               and w not in lex and w not in judged and w not in unseen}
    mf = os.path.join(ROOT, "audit", "fresh_merged_%s.txt" % tag)
    hf = os.path.join(ROOT, "audit", "fresh_holdout_%s.txt" % tag)
    with io.open(mf, "w", encoding="utf-8", newline="\n") as fh:
        for w in sorted(merged):
            fh.write(w + "\n")
    with io.open(hf, "w", encoding="utf-8", newline="\n") as fh:
        for w in sorted(holdout):
            fh.write(w + "\n")
    return len(crawl), len(merged), len(holdout), hf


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
                     "--pages-per-home", "60", "--depth", "2",
                     "--links-per-article", "15", "--sleep", "0.8",
                     "--deadline-minutes", str(args.crawl_minutes)])
            if p.returncode != 0:
                log("crawl failed; stopping"); break
            log("crawl done: " + " | ".join((p.stdout or "").strip().splitlines()[-2:]))

        # 2. held-out
        ncrawl, nmerged, nhold, hf = build_heldout(tag)
        log("corpus crawl=%d merged=%d heldout=%d" % (ncrawl, nmerged, nhold))
        if nhold < 100:
            log("too few held-out words; stopping"); break

        # 3. strict cycle
        log("strict cycle (%d min)..." % args.cycle_minutes)
        p = run([sys.executable, os.path.join(ROOT, "tools", "autonomous_strict_loop.py"),
                 "--words", os.path.relpath(hf, ROOT),
                 "--minutes", str(args.cycle_minutes), "--slice", "200",
                 "--apply-threshold", str(args.apply_threshold),
                 "--escalate", str(args.escalate)])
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

        # 4-auto. autonomously resolve routine findings (Silver fixes for
        #         y-glide/Gold-root/compound-schwa; leave homographs/loan codas)
        p = run([sys.executable, os.path.join(ROOT, "tools", "resolve_findings_auto.py"),
                 "--apply"])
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
        short = "audit/loop/SHORTLIST_%s.tsv" % tag
        p = run([sys.executable, os.path.join(ROOT, "tools", "build_error_shortlist.py")])
        log("error shortlist: " + " ".join((p.stdout or "").splitlines()[:1]))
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
