# -*- coding: utf-8 -*-
"""Append reviewed words to the training-data review ledger.

`data/verified/review_ledger.tsv` is the permanent, append-only record of every
word a human (owner) or the audit agent has reviewed, with the final decision:

    KEEP     engine reading confirmed correct
    CORRECT  owner/auditor supplied the authoritative reading
    HOLD     plausible but unresolved; kept OUT of the training set
    CORRUPT  misspelling/gibberish/word-split; kept OUT of the training set

A CORRUPT or HOLD row may name the word it should have been (`correction_of`);
`tools/build_gold_extended.py` then makes sure that target is present.

Usage:
    python tools/record_review.py --file new_review.tsv [--dry-run]
    python tools/record_review.py --word गिरोहसित --verdict CORRECT \
        --reading "g i r o h a s i t a" --note "owner inserted /a/" \
        --source STRICT_PENDING_20261213

The input TSV header is: word verdict reading note correction_of [source]
(ruled_date/ruled_by default to today/owner and may be supplied).
"""
import argparse
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, "data", "verified", "review_ledger.tsv")
HEADER = ["word", "verdict", "reading", "note", "correction_of",
          "ruled_date", "ruled_by", "source"]
VERDICTS = {"KEEP", "CORRECT", "HOLD", "CORRUPT"}


def _valid_phones(text):
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from nspc.core import inventory as INV
    toks = text.split()
    return bool(toks) and all(t in INV.VALID for t in toks)


def _existing():
    seen = set()
    if not os.path.exists(LEDGER):
        return seen
    with io.open(LEDGER, encoding="utf-8") as f:
        for ln in f:
            q = ln.rstrip("\n").split("\t")
            if q and q[0] and q[0] != "word":
                seen.add(q[0])
    return seen


def _load_rows(path):
    with io.open(path, encoding="utf-8-sig") as f:
        rs = [ln.rstrip("\n").split("\t") for ln in f]
    header = rs[0]
    out = []
    for q in rs[1:]:
        if not q or not q[0]:
            continue
        rec = dict(zip(header, q))
        for col in HEADER:
            rec.setdefault(col, "")
        out.append(rec)
    return out


def _check(rec):
    w = rec["word"].strip()
    v = rec["verdict"].strip().upper()
    if not w:
        return "empty word"
    if v not in VERDICTS:
        return "bad verdict %r" % rec["verdict"]
    reading = " ".join(rec["reading"].split())
    if v in ("KEEP", "CORRECT") and not reading:
        return "reading required for %s" % v
    if reading and not _valid_phones(reading):
        bad = [t for t in reading.split() if t not in _inv()]
        return "invalid phone token(s) %s" % bad
    if v == "CORRUPT" and not rec["correction_of"].strip() and not rec["note"].strip():
        return "corrupt row needs a note or correction_of"
    rec["word"] = w
    rec["verdict"] = v
    rec["reading"] = reading
    return ""


def _inv():
    from nspc.core import inventory as INV
    return INV.VALID


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--word")
    ap.add_argument("--verdict")
    ap.add_argument("--reading", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--correction-of", dest="correction_of", default="")
    ap.add_argument("--date", dest="ruled_date", default="")
    ap.add_argument("--ruled-by", dest="ruled_by", default="owner")
    ap.add_argument("--source", default="manual")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--supersede", action="store_true",
                    help="append a new verdict for a word that already has a "
                         "row (owner re-ruling). The ledger stays append-only: "
                         "the earlier row is history, the later row wins in "
                         "build_gold_extended because rows are replayed in "
                         "file order.")
    a = ap.parse_args(argv)

    if a.file:
        recs = _load_rows(a.file)
    else:
        if not a.word or not a.verdict:
            ap.error("need --file or --word/--verdict")
        recs = [{"word": a.word, "verdict": a.verdict, "reading": a.reading,
                 "note": a.note, "correction_of": a.correction_of,
                 "ruled_date": a.ruled_date, "ruled_by": a.ruled_by,
                 "source": a.source}]

    import datetime
    today = datetime.date.today().isoformat()
    seen = _existing()
    ok, skipped, rejected = [], [], []
    for rec in recs:
        err = _check(rec)
        if err:
            rejected.append((rec.get("word", "?"), err))
            continue
        if rec["word"] in seen and not a.supersede:
            skipped.append(rec["word"])
            continue
        rec["ruled_date"] = rec["ruled_date"] or today
        rec["ruled_by"] = rec["ruled_by"] or "owner"
        ok.append(rec)
        seen.add(rec["word"])

    print("append %d | duplicate %d | rejected %d" % (len(ok), len(skipped), len(rejected)))
    for w, why in rejected:
        print("  REJECT %-20s %s" % (w, why))
    for w in skipped:
        print("  DUP    %s" % w)
    if a.dry_run or not ok:
        return 0

    new = not os.path.exists(LEDGER)
    with io.open(LEDGER, "a", encoding="utf-8", newline="\n") as f:
        if new:
            f.write("\t".join(HEADER) + "\n")
        for rec in ok:
            f.write("\t".join(rec[c] for c in HEADER) + "\n")
    print("written ->", LEDGER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
