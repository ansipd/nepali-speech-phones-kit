# -*- coding: utf-8 -*-
"""Phase 2/3 runner: flag the live-scraped corpus through the FROZEN engine.

Consumes the flat word list produced by tools/scrape_corpus.py
(audit/corpus_latest.txt), excludes anything already resolved in the Gold or
the lexicon, runs the five directive flag families, and emits the audit report
in the mandated column layout:

    Word | Generated_Phones | Flag_Reason_Category | Suggested_Fix_or_Target_Phones

No engine modification, no phone guessing: every Generated_Phones value is the
engine's own output. The report is an input to a human verdict, not a fix.

HALT SEMANTICS (owner clarification 2026-09-24): the loop stops after
collecting --target **flagged suspicious words** (default 500) — NOT after
processing a fixed number of corpus words. The whole corpus is always
phonemized; the target only caps how many flags are handed to human review.

Usage:
    python tools/oov_flag_corpus.py [--corpus audit/corpus_latest.txt]
                                    [--target 500]
                                    [--out audit/oov_flagged_500_batch.tsv]
                                    [--raw-latin]   # also flag Latin/numeric bleed
"""
import argparse
import collections
import io
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from tools.oov_batch_audit import flags_for, FIX          # noqa: E402
from nspc.core import lexicon as _lex                     # noqa: E402
from nspc.core import normalize_text as _nt               # noqa: E402

SOURCES = [
    "https://www.setopati.com/",
    "https://www.onlinekhabar.com/",
    "https://ekantipur.com/",
]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
SCRIPT = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.I | re.S)
TAG = re.compile(r"<[^>]+>")
# a Latin/acronym/numeric run, e.g. WHO, SPA, 2026, 3-4, 12/05
RAW_TOKEN = re.compile(r"[A-Za-z]{2,}|\d[\d./-]*\d|\d")
# a numeric *range / separator* form, e.g. 3-4, 12/05, २०८३/०५ — the engine's
# numbers module already handles a bare numeral, so bare digits are not a flag.
NUMERIC_RANGE = re.compile(r"\d[\d./:-]*[/.:-][\d./:-]*\d|\d-\d")

CATEGORY = {
    "UNHANDLED_LATIN": "Latin/Acronym/Numeric_Bleed",
    "ACRONYM_OR_SLASH": "Latin/Acronym/Numeric_Bleed",
    "NUMERIC_RANGE": "Latin/Acronym/Numeric_Bleed",
    "CONSONANT_CRUSH": "Consonant_Crush",
    "INTERNAL_SCHWA": "Gold_Pattern_Mismatch",
    "TERMINAL_SCHWA": "Illegal_Terminal_Schwa",
    "UNHANDLED_LOAN": "Foreign_Loanword_Mishandling",
    # 2026-11-06 owner hypothesis, narrow evidence-clean अप/लग shape.
    # Detector only — it never changes a pronunciation (see oov_batch_audit.py).
    "LOAN_PREFIX_CANDIDATE": "Foreign_Loanword_Mishandling",
}


def load_gold():
    gold = {}
    path = os.path.join(ROOT, "data", "gold", "gold.tsv")
    with io.open(path, encoding="utf-8-sig") as fh:
        next(fh, None)
        for ln in fh:
            parts = ln.rstrip("\n").split("\t")
            if len(parts) >= 3 and parts[1].strip():
                gold[parts[1].strip()] = " ".join(parts[2].split())
    return gold


def load_corpus(path):
    with io.open(path, encoding="utf-8-sig", errors="ignore") as fh:
        return [l.strip() for l in fh if l.strip()]


SUPPRESSED = os.path.join(ROOT, "audit", "oov_suppressed_artifacts.txt")


def load_suppressed(path=None):
    """Words that are corpus artifacts — never flagged, never human-reviewed.

    The flagger re-derives flags from the corpus snapshot on EVERY run, so a
    resolved artifact (a gibberish fragment, a doubled-suffix typo) reappears
    every sweep unless it is suppressed here. This is what stops a known
    artifact from re-entering human review forever.

    Format: one word per line; '#' starts a full-line or inline comment.
    See audit/oov_suppressed_artifacts.txt.
    """
    out = set()
    p = path or SUPPRESSED
    if not os.path.exists(p):
        return out
    with io.open(p, encoding="utf-8-sig") as fh:
        for ln in fh:
            ln = ln.split("#", 1)[0].strip()
            if ln:
                out.add(ln.split()[0])
    return out


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def raw_latin_flags(lx, cache):
    """Heuristic 5 on the *raw* page text (the Devanagari corpus drops Latin).

    Bare numerals are excluded: the engine's numbers module already realises
    them, so a lone digit is not a bleed failure. Only acronyms, Roman words
    and true numeric ranges are reported.

    Uses the public pipeline (not the lexicon path) so the reported phones are
    the engine's real output for the token.
    """
    from nspc.core.text import phonemize_text
    from nspc.core.mixed_script import WHITELIST, LOANWORDS

    _HANDLED = set(WHITELIST) | set(LOANWORDS)

    def phones(tok):
        try:
            recs = phonemize_text(tok)
            return " ".join(p for r in recs for p in r.get("phones", []))
        except Exception:                              # noqa: BLE001
            return ""

    out, seen = [], set()
    for url in SOURCES:
        try:
            page = SCRIPT.sub(" ", fetch(url))
            page = TAG.sub(" ", page)
        except Exception as exc:                       # noqa: BLE001
            print("  raw-latin fetch FAIL %s -> %s" % (url, exc))
            continue
        for tok in RAW_TOKEN.findall(page):
            if tok in seen:
                continue
            if tok.isdigit():                 # bare numeral -> engine handles it
                continue
            if tok.lower() in _HANDLED:       # resolved via the mixed-script
                continue                      # whitelist/loanword dictionary
            seen.add(tok)
            if NUMERIC_RANGE.fullmatch(tok) or tok[0].isdigit():
                reason = "NUMERIC_RANGE"
            elif tok.isupper():
                reason = "ACRONYM_OR_SLASH"
            else:
                reason = "UNHANDLED_LATIN"
            out.append((tok, phones(tok), reason))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=os.path.join(ROOT, "audit",
                                                     "corpus_latest.txt"))
    ap.add_argument("--target", "--cap", dest="target", type=int, default=100,
                    help="HALT after collecting this many FLAGGED words "
                         "(default 100). This is a flag count, NOT a "
                         "processed-word count.")
    ap.add_argument("--out", default=os.path.join(ROOT, "audit",
                                                  "oov_flagged_500_batch.tsv"))
    ap.add_argument("--raw-latin", action="store_true")
    ap.add_argument("--merge", action="store_true",
                    help="UNION this run's flags into the existing --out file "
                         "(dedupe by word, existing rows first) instead of "
                         "overwriting. Used to ACCUMULATE a pending batch "
                         "across crawls up to --target. Exit code reflects the "
                         "ACCUMULATED total, not this run's count.")
    args = ap.parse_args()

    gold = load_gold()
    lx = _lex.default()
    cache_mem = {}

    def cache(w):
        if w not in cache_mem:
            try:
                cache_mem[w] = list(lx.process(w)[0])
            except Exception:                          # noqa: BLE001
                cache_mem[w] = []
        return cache_mem[w]

    words = load_corpus(args.corpus)
    seen, uniq = set(), []
    for w in words:
        if w not in seen:
            seen.add(w)
            uniq.append(w)

    resolved = 0
    n_suppressed = 0
    suppressed = load_suppressed()
    flagged = []
    for w in uniq:
        # known corpus artifacts never re-enter review (see the suppression list)
        if w in suppressed:
            n_suppressed += 1
            continue
        # already-resolved words are never flagged
        if w in gold or lx.lookup(w) is not None:
            resolved += 1
            continue
        ph, reason = flags_for(w, lx, cache, gold)
        if reason:
            flagged.append((w, ph, reason))

    raw = raw_latin_flags(lx, cache) if args.raw_latin else []

    fam = collections.Counter()
    for _, _, r in flagged:
        for x in r.split(";"):
            fam[x] += 1
    raw_fam = collections.Counter(r for _, _, r in raw)

    # Merge into one mandated report, ordered by severity so the genuine
    # phonetic anomalies are read before the Latin/numeric bleed rows.
    ORDER = ["Gold_Pattern_Mismatch", "Consonant_Crush", "Illegal_Terminal_Schwa",
             "Foreign_Loanword_Mishandling", "Latin/Acronym/Numeric_Bleed"]

    def rank(reason):
        cats = [CATEGORY.get(x, x) for x in reason.split(";")]
        return min(ORDER.index(c) if c in ORDER else len(ORDER) for c in cats)

    merged = []
    for w, ph, reason in flagged:
        merged.append((rank(reason), w, ph, reason))
    for w, ph, reason in raw:
        merged.append((rank(reason), w, ph, reason))
    merged.sort(key=lambda r: r[0])

    HEADER = ("Word\tGenerated_Phones\tFlag_Reason_Category\t"
              "Suggested_Fix_or_Target_Phones")

    def fmt(w, ph, reason):
        cats = ";".join(CATEGORY.get(x, x) for x in reason.split(";"))
        fixes = "; ".join(FIX.get(x, "") for x in reason.split(";"))
        return "%s\t%s\t%s\t%s" % (w, ph, cats, fixes)

    if args.merge:
        existing, ex_seen = [], set()
        if os.path.exists(args.out):
            with io.open(args.out, encoding="utf-8") as fh:
                for i, ln in enumerate(fh):
                    ln = ln.rstrip("\n")
                    if i == 0 or not ln:
                        continue
                    w = ln.split("\t", 1)[0]
                    if w in ex_seen:
                        continue
                    ex_seen.add(w)
                    existing.append(ln)
        # Union the PREVIOUS overflow too. This run's flags only cover the words
        # present in the current corpus snapshot, and the overflow file is
        # REWRITTEN below — so an overflow row that the fresh corpus does not
        # re-flag would otherwise be silently dropped. Observed 2026-09-25:
        # डिमाइज and न्यूरोलोजिस्ट were lost this way.
        ovf = args.out + ".overflow.tsv"
        if os.path.exists(ovf):
            with io.open(ovf, encoding="utf-8") as fh:
                for i, ln in enumerate(fh):
                    ln = ln.rstrip("\n")
                    if i == 0 or not ln:
                        continue
                    w = ln.split("\t", 1)[0]
                    if w in ex_seen:
                        continue
                    ex_seen.add(w)
                    existing.append(ln)
        added = 0
        for _, w, ph, reason in merged:      # already severity-sorted
            if w in ex_seen:
                continue
            ex_seen.add(w)
            existing.append(fmt(w, ph, reason))
            added += 1
        # Cap the review batch at --target (owner: halt at exactly N). Existing
        # rows (e.g. an earlier seeded batch) are kept first; the remainder is
        # spilled to <out>.overflow.tsv so nothing is lost.
        keep, over = existing[:args.target], existing[args.target:]
        with io.open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(HEADER + "\n")
            for ln in keep:
                fh.write(ln + "\n")
        if over:
            with io.open(args.out + ".overflow.tsv", "w", encoding="utf-8",
                         newline="\n") as fh:
                fh.write(HEADER + "\n")
                for ln in over:
                    fh.write(ln + "\n")
        n = len(keep)
        acc = len(existing)
    else:
        with io.open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(HEADER + "\n")
            n = 0
            for _, w, ph, reason in merged:
                if n >= args.target:
                    break
                fh.write(fmt(w, ph, reason) + "\n")
                n += 1
        acc = len(merged)

    reached = acc >= args.target
    print("corpus words        : %d" % len(uniq))
    print("already resolved    : %d  (gold + lexicon)" % resolved)
    print("suppressed artifacts: %d  (audit/oov_suppressed_artifacts.txt)"
          % n_suppressed)
    print("gold rows           : %d" % len(gold))
    print("flagged (devanagari): %d distinct" % len(flagged))
    print("flagged (raw latin) : %d distinct" % len(raw))
    print("TOTAL distinct flags: %d" % len(merged))
    if args.merge:
        print("accumulated total   : %d  (pending batch)" % acc)
    print("halt target         : %d flagged words" % args.target)
    print("target reached      : %s" % ("YES" if reached else
                                        "NO (corpus exhausted)"))
    print("written             : %d rows -> %s"
          % (n, os.path.relpath(args.out, ROOT)))
    print("flag families       : %s" % dict(fam))
    if raw_fam:
        print("raw latin families  : %s" % dict(raw_fam))
    if not reached:
        print("NOTE: %d flag(s) short of the %d target — the corpus is too "
              "small. Grow it with: python tools/scrape_corpus.py --pages N"
              % (args.target - len(merged), args.target))
    # Machine-readable halt signal for tools/oov_loop.py:
    #   0 = flag target reached (halt for review with a full batch)
    #   2 = corpus exhausted before the target (halt, but report shortfall)
    # Both are a HALT; neither proceeds to resolution without human verdicts.
    sys.exit(0 if reached else 2)


if __name__ == "__main__":
    main()
