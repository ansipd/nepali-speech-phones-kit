# -*- coding: utf-8 -*-
"""Overnight autonomous orchestrator.

Owner: "its night and my sleeping time.... continue the loop throughout night."

Runs the FULL resolution hierarchy unattended until a morning deadline, then
writes a morning summary. It never edits the lexicon itself -- every stage it
invokes is one of the established, self-gating tools, so a stage can only ever
leave the repo GREEN (each resolver restores its own timestamped backup and
rolls back on any L1/L3/L2/schema failure).

Stages
------
0. WAIT     block until the in-flight domain sweep flushes its log (it writes
            its output only at phase end, so log size > 0 == finished).
1. RESOLVE  the fresh corpus through the full hierarchy:
              loans -> tatsama -> reflag(queue)
              -> full-population invariant finder (READ-ONLY, A5)
              -> repetition promotion PROPOSALS (READ-ONLY, v4)
              -> generate -> suppress -> ingest -> gate -> reflag(verify)
2. LOOP     scrape -> resolve, repeating until the deadline. Each cycle is
            independent; a failure is logged and the next cycle retries.

Safety valves
-------------
* --until HH:MM hard deadline (default 07:30; rolls to tomorrow if past).
* two consecutive cycle failures stop the loop (avoid a pathological spin).
* an empty target set skips ingestion (apply_oov_attemptB needs >= 1 row).
* every stage's output tail is logged to audit/night_shift.log.

Usage:
    python tools/night_shift.py --until 07:30
"""
import argparse
import datetime
import io
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

PY = sys.executable
AUDIT = os.path.join(ROOT, "audit")
LOG = os.path.join(AUDIT, "night_shift.log")
SWEEP_LOG = os.path.join(AUDIT, "sweep_domain_loop.log")
QUEUE = os.path.join(AUDIT, "oov_pending_batch.tsv")
TARGETS = os.path.join(AUDIT, "zt_targets.tsv")
DISCARDS = os.path.join(AUDIT, "zt_discards.tsv")
CORPUS = os.path.join(AUDIT, "corpus_latest.txt")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
FINDER_OUT = os.path.join(AUDIT, "full_population_candidates.tsv")
FINDER_SUMMARY = os.path.join(AUDIT, "full_population_summary.json")
LEDGER = os.path.join(AUDIT, "repetition_ledger.json")
PROMOTE_OUT = os.path.join(AUDIT, "repetition_proposals.tsv")
PROMOTE_SUMMARY = os.path.join(AUDIT, "repetition_promote_summary.json")


# ---------------------------------------------------------------- helpers ---
def log(s):
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), s)
    print(line, flush=True)
    try:
        with io.open(LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:                                        # noqa: BLE001
        pass


def run(cmd, timeout=7200):
    try:
        p = subprocess.run([PY] + cmd, cwd=ROOT, capture_output=True,
                           text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT after %ds" % timeout
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def field(text, prefix):
    for ln in text.splitlines():
        if ln.startswith(prefix):
            return ln.split(":", 1)[1].strip()
    return ""


def count(text, prefix):
    """Leading integer of the first line starting with `prefix`; "" if absent.

    Why this exists (audit finding E5, 2026-10-01): the ingest tools DO print
    their guard counters (`discarded (typo/seq)`, `echo-skipped`, `trap
    discards`) but the resolve log lines only ever extracted `resolved`. The
    guard counters were therefore captured in NO log file at all, so the
    morning brief's item-2 grep could never confirm the guards had run — a
    structural blind spot, not a dead guard. Surface them explicitly.
    """
    m = re.match(r"(\d+)", field(text, prefix))
    return m.group(1) if m else ""


def tail(text, n=400):
    t = text.strip()
    return t[-n:] if len(t) > n else t


def lex_rows():
    n = 0
    with io.open(LEX, encoding="utf-8") as fh:
        for ln in fh:
            if not ln.startswith("#") and ln.strip():
                n += 1
    return n


def data_rows(path):
    if not os.path.exists(path):
        return 0
    n = 0
    with io.open(path, encoding="utf-8-sig") as fh:
        for i, ln in enumerate(fh):
            if i == 0 or ln.startswith("#") or not ln.strip():
                continue
            n += 1
    return n


def parse_deadline(hhmm):
    now = datetime.datetime.now()
    h, m = (int(x) for x in hhmm.split(":"))
    d = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if d <= now:
        d += datetime.timedelta(days=1)
    return d.timestamp()


# ----------------------------------------------------------------- stage 0 ---
def wait_for_sweep(deadline, cap_h=6.0):
    """Block until the in-flight sweep flushes its log (== finished)."""
    log("stage 0: waiting for the in-flight domain sweep to finish ...")
    t0 = time.time()
    last = t0
    cap = min(deadline, t0 + cap_h * 3600)
    while True:
        if os.path.exists(SWEEP_LOG) and os.path.getsize(SWEEP_LOG) > 0:
            log("stage 0: sweep log flushed -> finished after %.1f min"
                % ((time.time() - t0) / 60.0))
            return True
        if time.time() > cap:
            log("stage 0: wait cap reached (%.1f h); proceeding anyway"
                % cap_h)
            return False
        if time.time() - last > 900:
            last = time.time()
            log("  ... still waiting (sweep log buffered at 0 bytes)")
        time.sleep(30)


# ----------------------------------------------------------------- stage 1 ---
def resolve(tag, phase):
    """Run the full hierarchy once. Returns (ok, new_rows)."""
    log("--- resolve [%s] ---" % tag)
    before = lex_rows()

    rc, out = run(["tools/auto_resolve_loans.py", "--batch",
                   "oov_night_loans_%s" % tag])
    g = field(out, "GATE")
    log("  loans   : rc=%d gate=%s | %s | guards: typo/seq=%s echo-skipped=%s "
        "schwa=%s"
        % (rc, g or "?", field(out, "resolved") or "",
           count(out, "discarded (typo/seq)") or "n/a",
           count(out, "echo-skipped") or "n/a",
           count(out, "schwa-contradicted") or "n/a"))
    if g.startswith("FAIL"):
        log("  loans GATE FAIL -> rolled back; stopping this resolve")
        return False, 0

    rc, out = run(["tools/auto_resolve_tatsama.py", "--batch",
                   "oov_night_tatsama_%s" % tag])
    g = field(out, "GATE")
    log("  tatsama : rc=%d gate=%s | %s | guards: typo/seq=%s trap=%s schwa=%s"
        % (rc, g or "?", field(out, "resolved") or "",
           count(out, "discarded (typo/seq)") or "n/a",
           count(out, "trap discards") or "n/a",
           count(out, "schwa-contradicted") or "n/a"))
    if g.startswith("FAIL"):
        log("  tatsama GATE FAIL -> rolled back; stopping this resolve")
        return False, 0

    # refresh the queue to the TRUE residual (overwrite, no --merge)
    rc, out = run(["tools/oov_flag_corpus.py", "--target", "5000",
                   "--out", os.path.relpath(QUEUE, ROOT)])
    flags = field(out, "TOTAL distinct flags")
    log("  reflag  : rc=%d residual=%s (rc=2 means depleted, OK)"
        % (rc, flags or "?"))

    # A5: scan the WHOLE population, including Gold / governed / standalone
    # words. READ-ONLY: candidates and repetition shapes only; the v4 cycle
    # valve, not this stage, decides whether anything may ever be written.
    try:
        rc_f, out_f = run(finder_argv(
            os.path.relpath(CORPUS, ROOT),
            os.path.relpath(FINDER_OUT, ROOT),
            os.path.relpath(FINDER_SUMMARY, ROOT),
            os.path.relpath(LEDGER, ROOT), tag), timeout=1800)
        log("  full-pop: rc=%d candidates=%s auto_fix=%s hold=%s known=%s "
            "shapes=%s batch_candidates=%s"
            % (rc_f, field(out_f, "candidates") or "?",
               field(out_f, "auto_fix") or "?", field(out_f, "hold") or "?",
               field(out_f, "known rows") or "?",
               field(out_f, "shapes") or "?",
               field(out_f, "batch_candidates") or "?"))
    except Exception as exc:                              # noqa: BLE001
        log("  full-pop: skipped (%s)" % exc)

    # v4: turn finder candidates + qualified repetition shapes into explicit
    # per-word pin PROPOSALS. READ-ONLY. The v4 cycle valve, not this stage,
    # decides whether anything is ever written to the governed lexicon.
    try:
        rc_p, out_p = run(promote_argv(
            os.path.relpath(FINDER_OUT, ROOT),
            os.path.relpath(LEDGER, ROOT),
            os.path.relpath(PROMOTE_OUT, ROOT),
            os.path.relpath(PROMOTE_SUMMARY, ROOT)), timeout=600)
        log("  promote : rc=%d proposals=%s direct=%s repetition=%s "
            "waiting=%s batch_candidates=%s"
            % (rc_p, field(out_p, "proposals") or "?",
               field(out_p, "direct") or "?",
               field(out_p, "repetition") or "?",
               field(out_p, "waiting") or "?",
               field(out_p, "batch_candidates") or "?"))
    except Exception as exc:                              # noqa: BLE001
        log("  promote : skipped (%s)" % exc)

    rc, out = run(["tools/_zt_generate.py"])
    log("  generate: rc=%d %s" % (rc, " | ".join(out.strip().splitlines())))

    rc, out = run(["tools/autosuppress.py", "--file",
                   os.path.relpath(DISCARDS, ROOT), "--section",
                   "Night shift %s" % time.strftime("%Y-%m-%d")])
    log("  suppress: rc=%d appended=%s" % (rc, field(out, "to append") or "0"))

    nt = data_rows(TARGETS)
    if nt > 0:
        rc, out = run(["tools/apply_oov_attemptB.py", "--targets",
                       os.path.relpath(TARGETS, ROOT), "--batch",
                       "oov_night_%s" % tag])
        log("  ingest  : rc=%d rows=%d | guards: rewritten=%s appended=%s "
            "echo-skipped=%s typo/seq=%s schwa=%s | %s"
            % (rc, nt, count(out, "targets rewritten") or "n/a",
               count(out, "appended (new)") or "n/a",
               count(out, "echo-skipped") or "n/a",
               count(out, "discarded (typo/seq)") or "n/a",
               count(out, "schwa-contradicted") or "n/a", tail(out, 200)))
        if rc != 0:
            log("  ingest rc!=0 -> will re-verify with the gate")
    else:
        log("  ingest  : skipped (0 targets)")

    # --- post-generation linguistic self-audit (READ-ONLY diagnostic) -------
    # Owner directive 2026-09-30.  Runs AFTER the ingest traps and BEFORE the
    # gate; it only reports, it never edits.  Non-fatal: a failure here must
    # not stop the loop (the gate below is the real authority).
    try:
        sweep_out = os.path.join(AUDIT, "postgen_sweep_%s.tsv" % tag)
        rc, out = run(["tools/postgen_audit.py", "--sweep-corpus",
                       os.path.relpath(CORPUS, ROOT),
                       "--sweep-out", os.path.relpath(sweep_out, ROOT)],
                      timeout=1800)
        log("  postgen : rc=%d | %s" % (rc, " / ".join(
            l.strip() for l in out.strip().splitlines()[-6:])))
    except Exception as e:                                   # noqa: BLE001
        log("  postgen : skipped (%s)" % e)

    rc, out = run(["tools/run_gate.py"])
    ok = (rc == 0)
    log("  gate    : rc=%d\n%s" % (rc, "\n".join(
        "            " + l for l in out.strip().splitlines())))
    if not ok:
        log("  GATE FAIL after [%s] -- resolver already rolled back" % tag)
        return False, 0

    after = lex_rows()
    new = after - before
    log("  [%s] done: lexicon %d -> %d (+%d)" % (tag, before, after, new))
    return True, new


# ----------------------------------------------------------------- stage 2 ---
def scrape_argv(pages, depth, max_pages, deadline, counts_out):
    """Build the scrape command. Pure and unit-testable (A4, 2026-11-12).

    A4 FREQUENCY GUARD: `--counts-out` has a default, but that default is the
    SHARED working file audit/corpus_freq.tsv. An unattended crawl therefore
    silently overwrote the accumulated frequency dimension with just that
    run's counts. We now ALWAYS pass an explicit, per-run dated path so each
    crawl's frequency is preserved and the frozen 2026-11-06 baseline is
    never touched.
    """
    if not counts_out:
        raise ValueError("A4: a per-run --counts-out path is mandatory")
    return ["tools/scrape_corpus.py", "--pages", str(pages),
            "--depth", str(depth),
            "--max-pages", str(max_pages),
            "--counts-out", counts_out,
            "--deadline", deadline]


def finder_argv(corpus, out, summary, ledger, cycle_tag, batch_size=10000):
    """Build the A5 full-population invariant finder command.

    Pure and unit-testable. Unlike the legacy OOV flagger, this scan includes
    Gold / governed / standalone words; it is READ-ONLY and emits candidates
    plus a repetition-ledger update. A cycle tag is mandatory so the same run
    can never be double-counted.
    """
    if not cycle_tag:
        raise ValueError("A5: a cycle tag is mandatory")
    return ["tools/full_population_finder.py",
            "--corpus", corpus, "--out", out,
            "--summary", summary, "--ledger", ledger,
            "--cycle-tag", cycle_tag,
            "--batch-size", str(batch_size)]


def promote_argv(candidates, ledger, out, summary, policy="tools/v4_invariant_policy.json"):
    """Build the v4 repetition-promotion command. Pure and unit-testable.

    This stage is READ-ONLY with respect to Gold, the engine and the governed
    lexicon. It only writes the two proposal artifacts under audit/. A missing
    path is a hard error: silently reusing a default candidate file would let
    a stale cycle propose rows that no longer have an independent authority.
    """
    for label, value in (("candidates", candidates), ("ledger", ledger),
                         ("out", out), ("summary", summary)):
        if not value:
            raise ValueError("v4 promotion: %s path is mandatory" % label)
    return ["tools/repetition_promote.py",
            "--candidates", candidates, "--ledger", ledger,
            "--policy", policy, "--out", out, "--summary", summary]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", default="07:30",
                    help="morning deadline HH:MM (default 07:30)")
    ap.add_argument("--pages", type=int, default=60)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--max-pages", type=int, default=8000)
    ap.add_argument("--skip-wait", action="store_true")
    ap.add_argument("--sec-per-page", type=float, default=3.0,
                    help="planning estimate for crawl cost, seconds per page. "
                         "The default 3.0 is ~2x conservative against the "
                         "measured shallow rate (~1.1-1.25 s/page) but is "
                         "roughly right for DEEP crawls (~1.4-1.8), so lower it "
                         "only for a run you also cap with --deadline.")
    args = ap.parse_args()

    deadline = parse_deadline(args.until)
    log("=" * 68)
    log("NIGHT SHIFT START  deadline=%s  lex=%d rows  gold=%d"
        % (time.strftime("%Y-%m-%d %H:%M", time.localtime(deadline)),
           lex_rows(), data_rows(GOLD)))
    log("=" * 68)

    if not args.skip_wait:
        wait_for_sweep(deadline)

    # ---- stage 1: resolve the freshly swept corpus ----
    tag = time.strftime("%Y%m%d_%H%M")
    resolve(tag, 1)

    # ---- stage 2: scrape -> resolve until the deadline ----
    cyc = 0
    fails = 0
    while time.time() < deadline:
        cyc += 1
        if fails >= 2:
            log("two consecutive failures -> stopping the loop")
            break
        # Never start a crawl that cannot finish before the deadline: the loop
        # only re-checks the clock between cycles, so an over-budget crawl would
        # run past the morning. ~3 s/page is the observed rate.
        #
        # E-2026-10-04-01: the guard MUST reserve the same 2700 s that `:304`
        # subtracts from the deadline for the scrape's own stop. Otherwise a
        # small est_h (few pages) lets the guard pass while `scrape_dl` is
        # ALREADY in the past; `scrape_corpus.py` then bumps an expired deadline
        # +86400 s and the crawl rolls to *tomorrow*. Reserving it here keeps
        # `scrape_dl` strictly in the future.
        est_h = args.max_pages * args.sec_per_page / 3600.0
        if time.time() + est_h * 3600.0 > deadline - 2700:
            log("stopping: a %d-page crawl needs ~%.1f h but only %.1f h remain"
                % (args.max_pages, est_h, (deadline - time.time()) / 3600.0))
            break
        tag = time.strftime("%Y%m%d_%H%M")
        log("=== night cycle %d (tag %s) ===" % (cyc, tag))
        # A crawl is the ONE long stage: budget ~3 s/page (sleep 0.2 s + latency,
        # plus failed fetches which don't count toward --max-pages). A fixed 2 h
        # timeout killed two 8000-page scrapes at 04:16 on 2026-09-28 and the
        # loop self-terminated -- never hardcode a timeout below the crawl budget.
        scrape_to = max(3600, args.max_pages * args.sec_per_page)
        # Hard wall-clock stop for the crawl itself, so an optimistic
        # --sec-per-page can never let the scrape overrun the loop deadline.
        # 45 min is reserved for the resolve + gate that must follow it.
        scrape_dl = time.strftime("%H:%M", time.localtime(deadline - 2700))
        counts_out = os.path.join(AUDIT, "corpus_freq_%s.tsv" % tag)
        rc, out = run(scrape_argv(args.pages, args.depth, args.max_pages,
                                  scrape_dl, counts_out), timeout=scrape_to)
        log("  scrape  : rc=%d words=%s pages=%s ok/fail=%s"
            % (rc, field(out, "distinct words") or "?",
               field(out, "article pages") or "?",
               field(out, "sources ok/fail") or "?"))
        # A4: a "successful" crawl that produced no frequency data is a
        # failure. Never let the loop continue as if nothing was lost.
        if rc == 0 and (not os.path.isfile(counts_out) or
                        os.path.getsize(counts_out) == 0):
            log("  scrape  : A4 counts file missing/empty -> treating as failure")
            rc = 1
        elif rc == 0:
            log("  scrape  : frequency preserved -> %s" % counts_out)
        if rc != 0:
            fails += 1
            log("  scrape failed (rc=%d); retry next cycle" % rc)
            time.sleep(120)
            continue
        ok, new = resolve(tag, cyc)
        if ok:
            fails = 0
        else:
            fails += 1
        if time.time() >= deadline:
            log("deadline reached after cycle %d" % cyc)
            break
        time.sleep(30)

    # ---- morning summary ----
    log("=" * 68)
    log("NIGHT SHIFT END  cycles=%d  lex=%d rows" % (cyc, lex_rows()))
    log("=" * 68)
    rc, out = run(["tools/run_gate.py"])
    log("FINAL GATE:\n%s" % "\n".join("  " + l for l in out.strip().splitlines()))

    summary = os.path.join(AUDIT, "night_shift_summary_%s.md"
                           % time.strftime("%Y-%m-%d"))
    with io.open(summary, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# Night Shift Summary -- %s\n\n" % time.strftime("%Y-%m-%d"))
        fh.write("- cycles run   : %d\n" % cyc)
        fh.write("- lexicon rows : %d\n" % lex_rows())
        fh.write("- gold rows    : %d\n" % data_rows(GOLD))
        fh.write("- queue rows   : %d\n" % data_rows(QUEUE))
        fh.write("- suppressed   : %d\n"
                 % data_rows(os.path.join(AUDIT, "oov_suppressed_artifacts.txt")))
        fh.write("\n## Final gate\n\n```\n%s\n```\n" % out.strip())
        fh.write("\nFull log: `audit/night_shift.log`\n")
    log("summary -> %s" % os.path.relpath(summary, ROOT))


if __name__ == "__main__":
    main()
