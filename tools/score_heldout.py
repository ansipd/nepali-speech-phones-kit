# -*- coding: utf-8 -*-
"""Score a frozen held-out ear sheet against the live engine.

The owner fills ``ear_phones`` in ``HELDOUT_WORDS.tsv`` / ``HELDOUT_AREAS.tsv``
*without* looking at the engine sidecar. This tool then compares the live
engine against those hand-verified readings and reports an honest
out-of-sample number.

Blindness guard
---------------
Every ``kind=word`` item MUST be absent from Gold and from the governed
lexicon. If a future audit round pins a held-out word, the set is no longer
blind; this tool fails loudly instead of reporting a flattering in-sample
number. Remove the word from the sheet (and re-freeze) or revert the pin.

Usage
-----
    python tools/score_heldout.py
    python tools/score_heldout.py --sheet audit/heldout/HELDOUT_AREAS.tsv
    python tools/score_heldout.py --json --floor 85
"""
import argparse
import csv
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
DEFAULT_WORDS = os.path.join(ROOT, "audit", "heldout", "HELDOUT_WORDS.tsv")
DEFAULT_AREAS = os.path.join(ROOT, "audit", "heldout", "HELDOUT_AREAS.tsv")


def load_gold_words(path=GOLD):
    out = set()
    with io.open(path, encoding="utf-8-sig") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) > 1 and p[0].isdigit():
                out.add(p[1])
    return out


def load_lexicon_words(path=LEX):
    out = set()
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            out.add(ln.split("\t")[0])
    return out


def load_sheet(path):
    rows = []
    with io.open(path, encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            rows.append(r)
    return rows


def engine_reading(item):
    from nspc.core.text import phonemize_text
    return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(item))


def _norm(phones):
    return " ".join((phones or "").split())


def score_rows(rows, gold, lex, allow_contaminated=False):
    """Return a result dict; pure function so it is easy to unit-test."""
    contaminated = []
    verified = []
    for r in rows:
        item = (r.get("item") or "").strip()
        kind = (r.get("kind") or "").strip()
        if kind == "word" and (item in gold or item in lex):
            where = []
            if item in gold:
                where.append("Gold")
            if item in lex:
                where.append("lexicon")
            contaminated.append({"id": r.get("id"), "item": item,
                                 "where": "+".join(where)})
        ear = _norm(r.get("ear_phones"))
        if ear:
            verified.append((r, ear))

    misses = []
    word_tot = word_ok = area_tot = area_ok = 0
    tok_ok = tok_tot = 0.0
    for r, ear in verified:
        item = (r.get("item") or "").strip()
        got = engine_reading(item)
        ok = got == ear
        kind = (r.get("kind") or "").strip()
        try:
            count = float(r.get("token_count") or 1)
        except ValueError:
            count = 1.0
        if kind == "word":
            word_tot += 1
            word_ok += ok
            tok_tot += count
            tok_ok += count if ok else 0.0
        else:
            area_tot += 1
            area_ok += ok
        if not ok:
            misses.append({"id": r.get("id"), "kind": kind, "item": item,
                           "ear": ear, "engine": got})

    def pct(a, b):
        return round(100.0 * a / b, 2) if b else None

    result = {
        "rows": len(rows),
        "verified": len(verified),
        "pending": len(rows) - len(verified),
        "contaminated": contaminated,
        "word_total": word_tot,
        "word_ok": word_ok,
        "word_accuracy_pct": pct(word_ok, word_tot),
        "word_token_accuracy_pct": pct(tok_ok, tok_tot),
        "area_total": area_tot,
        "area_ok": area_ok,
        "area_accuracy_pct": pct(area_ok, area_tot),
        "overall_accuracy_pct": pct(word_ok + area_ok, word_tot + area_tot),
        "misses": misses,
    }
    result["blind"] = not contaminated or allow_contaminated
    return result


def _print(res, sheet, floor):
    print("HELD-OUT SCORE  sheet=%s" % sheet)
    print("verified %d / %d   (pending %d)"
          % (res["verified"], res["rows"], res["pending"]))
    if res["contaminated"]:
        print("!! BLINDNESS BROKEN: %d word(s) now in Gold/lexicon:"
              % len(res["contaminated"]))
        for c in res["contaminated"][:20]:
            print("   %s  %s  (%s)" % (c["id"], c["item"], c["where"]))
    if res["verified"] == 0:
        print("No ear-verified rows yet. Fill ear_phones, then re-run.")
        return
    if res["word_total"]:
        print("word accuracy      %6.2f%%  (%d/%d)"
              % (res["word_accuracy_pct"], res["word_ok"], res["word_total"]))
        print("word token accuracy%6.2f%%  (frequency-weighted)"
              % res["word_token_accuracy_pct"])
    if res["area_total"]:
        print("area accuracy      %6.2f%%  (%d/%d)"
              % (res["area_accuracy_pct"], res["area_ok"], res["area_total"]))
    print("overall            %6.2f%%" % res["overall_accuracy_pct"])
    if res["misses"]:
        print("misses (%d):" % len(res["misses"]))
        for m in res["misses"][:40]:
            print("   %-6s %-28s ear=%-24s engine=%s"
                  % (m["id"], m["item"], m["ear"], m["engine"]))
    if floor is not None and res["overall_accuracy_pct"] is not None:
        if res["overall_accuracy_pct"] < floor:
            print("BELOW FLOOR: %.2f < %.2f" % (res["overall_accuracy_pct"],
                                                 floor))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sheet")
    ap.add_argument("--gold", default=GOLD)
    ap.add_argument("--lexicon", default=LEX)
    ap.add_argument("--floor", type=float, default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--allow-contaminated", action="store_true")
    args = ap.parse_args(argv)

    sheets = [args.sheet] if args.sheet else [DEFAULT_WORDS, DEFAULT_AREAS]
    gold = load_gold_words(args.gold)
    lex = load_lexicon_words(args.lexicon)
    rc = 0

    combined = None
    for sheet in sheets:
        if not os.path.isfile(sheet):
            print("missing sheet: %s" % sheet, file=sys.stderr)
            rc = 2
            continue
        rows = load_sheet(sheet)
        res = score_rows(rows, gold, lex, args.allow_contaminated)
        res["sheet"] = sheet
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            _print(res, sheet, args.floor)
        if res["contaminated"] and not args.allow_contaminated:
            rc = max(rc, 1)
        if (args.floor is not None and res["overall_accuracy_pct"] is not None
                and res["overall_accuracy_pct"] < args.floor):
            rc = max(rc, 1)
        if combined is None:
            combined = res
        else:
            for k in ("rows", "verified", "pending", "word_total", "word_ok",
                      "area_total", "area_ok"):
                combined[k] = combined.get(k, 0) + res[k]
            combined["misses"] = combined.get("misses", []) + res["misses"]
            combined["contaminated"] = (combined.get("contaminated", [])
                                        + res["contaminated"])

    return rc


if __name__ == "__main__":
    raise SystemExit(main())
