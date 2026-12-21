# -*- coding: utf-8 -*-
"""Pre-screen the held-out sheets so the owner only sees suspicious items.

The owner asked (2026-12-05) for the agent to review all held-out items first
and escalate only the suspicious ones. This tool produces that triage:

  * ``OK``          the engine reading is believed correct; the agent adopts it.
  * ``SUSPICIOUS``  the reading needs the owner's ear (or the item is a
                    convention decision such as abbreviation expansion).

It is a *screen*, not native verification. Every escalated row is listed in
``SUSPICIOUS_FOR_OWNER.tsv`` with the reason and a suggested reading.

Usage:
    python tools/prescreen_heldout.py            # write reports only
    python tools/prescreen_heldout.py --apply    # also write the sheets
"""
import argparse
import csv
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

HOLDOUT = os.path.join(ROOT, "audit", "heldout")
WORDS = os.path.join(HOLDOUT, "HELDOUT_WORDS.tsv")
AREAS = os.path.join(HOLDOUT, "HELDOUT_AREAS.tsv")
SILVER = os.path.join(ROOT, "data", "gold", "Google Gold.tsv")

VOWELS = {
    "a", "a:", "i", "i:", "u", "u:", "e", "ai", "o", "au", "ri",
    "a~", "a:~", "i~", "i:~", "u~", "u:~", "e~", "o~", "au~", "ai~",
}

# Items the agent has already adjudicated against Gold. Keyed by the item text.
# ``KEEP`` = engine is right despite the flag. ``SUSPICIOUS`` = the owner must
# decide; ``suggest`` is the reading the agent believes is correct. Unknown
# flagged items stay SUSPICIOUS.
ADJUDICATED = {
    # --- Silver noise: Gold settles each in favour of the engine ---
    "शिक्षा": ("KEEP", "Silver drops the क्षा glide; Gold रक्षा/परीक्षा/कक्षा keep it", ""),
    "सेवाहरू": ("KEEP", "व↔b free variation; Gold सेवा-family uses w", ""),
    "राय": ("KEEP", "Gold -य nouns retain final a (उदय/तय/निर्णय)", ""),
    "निकुञ्जमा": ("KEEP", "Gold compound deletion (मिरगञ्जस्थित)", ""),
    "स्टार्टअप": ("KEEP", "English start+up; Silver's extra a is an artifact", ""),
    "युवा": ("KEEP", "व↔b free variation", ""),
    "दरखास्त": ("KEEP", "Gold दरबार deletes the same join", ""),
    "रसुवा": ("KEEP", "व↔b free variation", ""),
    "काठमाण्डौ": ("KEEP", "Gold काठमाडौं deletes the join", ""),
    "नगरपालिका": ("KEEP", "local lexicon नगरपालिकास्तरीय deletes the join", ""),
    # --- additional Silver disagreements inside the held-out 500 ---
    "अजय": ("KEEP", "Gold -य nouns retain final a (उदय/तय/निर्णय)", ""),
    "नभएको": ("KEEP", "Gold भएर = bh a e r a (no y-glide)", ""),
    "बालबालिका": ("KEEP", "local compound policy deletes the join (नगरपालिका)", ""),
    "काठमाण्डौँ": ("KEEP", "Gold काठमाडौं deletes the join", ""),
    "देखाएर": ("KEEP", "Gold -एर converbs retain final a (गरेर/हेरेर)", ""),
    "आवतजावत": ("KEEP", "व↔b free variation", ""),
    "खतरनाक": ("KEEP", "loan cluster khatarnak; Silver's extra a is an artifact", ""),
    "जीवनरक्षा": ("KEEP", "compound deletion + Gold क्षा glide", ""),
    "पाँचवटा": ("KEEP", "Gold तीनवटा/एकवटा use w a T a:", ""),
    # --- owner ear rulings 2026-12-05: all resolved, engine now matches ---
    "खोज": ("KEEP",
            "OWNER RULING 2026-12-05: isolated noun = kh o j; the bare "
            "imperative default was fixed to C6 (context still retains)",
            ""),
    "युवराज": ("KEEP",
               "OWNER RE-AUDIT 2026-12-05: युव is bound but pronounced yuba, "
               "so युवराज = y u b a r a: j (राज keeps the host vowel)",
               ""),
    "नवराज": ("KEEP",
              "OWNER RULING 2026-12-05: नव is naba, so नवराज = "
              "n a b a r a: j (held-out row 0351)",
              ""),
    "कि.मि.": ("KEEP",
               "OWNER RULING 2026-12-05: read literally, no expansion",
               ""),
    "वि.सं. २०८२": ("KEEP",
                    "OWNER RULING 2026-12-05: read literally, no expansion",
                    ""),
    "रु. ५००": ("KEEP",
                "OWNER RULING 2026-12-05: read literally, no expansion",
                ""),
    "डा. साहेब": ("KEEP",
                  "OWNER RULING 2026-12-05: read literally, no expansion",
                  ""),
    "प्रा. दाहाल": ("KEEP",
                    "OWNER RULING 2026-12-05: read literally, no expansion",
                    ""),
}

# Owner ear-confirmed readings (2026-12-05). These are the ONLY rows that get
# an ``ear_phones``; the agent-adopted 521 stay blank so the score cannot be
# inflated by the engine copying itself. Every value below is the owner's
# ruling and is also what the fixed engine now produces.
OWNER_CONFIRMED = {
    "खोज", "युवराज", "नवराज",
    "कि.मि.", "वि.सं. २०८२", "रु. ५००", "डा. साहेब", "प्रा. दाहाल",
}


def load_reading(p, wi, pi):
    out = {}
    with io.open(p, encoding="utf-8-sig") as fh:
        for ln in fh:
            q = ln.rstrip("\n").split("\t")
            if len(q) > max(wi, pi) and q[wi] and q[wi] != "word":
                out[q[wi]] = " ".join(q[pi].split())
    return out


def load_sheet(path):
    with io.open(path, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def is_vowel(t):
    return t in VOWELS


def longest_cons_run(tokens):
    best = cur = 0
    for t in tokens:
        if is_vowel(t):
            cur = 0
        else:
            cur += 1
            best = max(best, cur)
    return best


def classify_word(item, engine, silver):
    flags = []
    toks = engine.split()
    if "्" in item:
        flags.append("cluster_spelling")
    if not any(is_vowel(t) for t in toks):
        flags.append("no_vowel")
    run = longest_cons_run(toks)
    if run >= 4:
        flags.append("cons_run=%d" % run)
    if len(item) > 18:
        flags.append("long")
    if silver:
        flags.append("silver_ok" if silver == engine else "silver_diff")
    else:
        flags.append("no_silver")
    hard = any(f.startswith(("no_vowel", "cons_run", "long")) for f in flags)
    hard = hard or "silver_diff" in flags
    # A cluster spelling alone is common in loans; only escalate if the engine
    # also produced a long consonant run (handled above).
    return ("SUSPICIOUS" if hard else "OK"), flags


def classify_area(kind, item):
    if kind == "abbrev":
        return "SUSPICIOUS", ["abbrev_expansion_question"]
    return "OK", []


def review(rows, silver):
    out = []
    for r in rows:
        item = r["item"].strip()
        engine = r["engine_phones"].strip()
        kind = r["kind"].strip()
        if kind == "word":
            verdict, flags = classify_word(item, engine, silver.get(item, ""))
        else:
            verdict, flags = classify_area(kind, item)
        note = ""
        suggest = ""
        if item in ADJUDICATED:
            adj, note, suggest = ADJUDICATED[item]
            if adj == "KEEP":
                verdict = "OK"
                flags = flags + ["adjudicated:keep"]
            else:
                verdict = "SUSPICIOUS"
                flags = flags + ["adjudicated:suspicious"]
        out.append({
            "id": r["id"], "kind": kind, "item": item,
            "token_count": r.get("token_count", ""),
            "engine": engine, "silver": silver.get(item, ""),
            "flags": ";".join(flags), "verdict": verdict,
            "note": note, "suggest": suggest,
        })
    return out


def write_report(rows):
    path = os.path.join(HOLDOUT, "PRESCREEN.tsv")
    cols = ["id", "kind", "item", "token_count", "engine", "silver",
            "flags", "verdict", "suggest", "note"]
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join(r[c] for c in cols) + "\n")

    bad = [r for r in rows if r["verdict"] == "SUSPICIOUS"]
    spath = os.path.join(HOLDOUT, "SUSPICIOUS_FOR_OWNER.tsv")
    with io.open(spath, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("id\tkind\titem\tengine\tsilver\tsuggest\twhy\n")
        for r in bad:
            fh.write("%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % (
                r["id"], r["kind"], r["item"], r["engine"], r["silver"],
                r["suggest"], r["note"] or r["flags"]))
    return path, spath, bad


def apply_to_sheets(word_rows, area_rows):
    by_id = {r["id"]: r for r in word_rows + area_rows}

    for path in (WORDS, AREAS):
        rows = load_sheet(path)
        if not rows:
            continue
        cols = list(rows[0].keys())
        for extra in ("prescreen", "suggest"):
            if extra not in cols:
                cols.append(extra)
        with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\t".join(cols) + "\n")
            for r in rows:
                p = by_id.get(r["id"])
                r["prescreen"] = p["verdict"] if p else ""
                # ``ear_phones`` stays blank for every row: the owner is the
                # only source of a verified reading. The agent's pre-screen
                # verdict and proposed reading travel in their own columns so
                # the owner can accept a suggestion with one copy/paste.
                r["ear_verdict"] = ""
                r["ear_phones"] = ""
                if p and p["verdict"] == "OK":
                    r["prescreen"] = "OK"
                    r["suggest"] = p["engine"]
                    r["notes"] = "agent pre-screen passed: %s" % p["flags"]
                elif p:
                    r["prescreen"] = "SUSPICIOUS"
                    r["suggest"] = p["suggest"] or p["engine"]
                    r["notes"] = "owner ear needed: %s" % (p["note"] or p["flags"])
                # The 7 owner-confirmed items are the only verified readings.
                if p and p["item"] in OWNER_CONFIRMED:
                    r["ear_verdict"] = "OWNER_OK"
                    r["ear_phones"] = p["engine"]
                    r["notes"] = "owner ear ruling 2026-12-05: %s" % p["note"]
                fh.write("\t".join(r.get(c, "") for c in cols) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)

    silver = load_reading(SILVER, 0, 1)
    word_rows = load_sheet(WORDS + ".engine.tsv")
    area_rows = load_sheet(AREAS + ".engine.tsv")
    rows = review(word_rows + area_rows, silver)
    path, spath, bad = write_report(rows)
    ok = sum(1 for r in rows if r["verdict"] == "OK")
    print("screen: %d items, %d OK, %d SUSPICIOUS" % (len(rows), ok, len(bad)))
    print("wrote", path)
    print("wrote", spath)
    if bad:
        print("suspicious:")
        for r in bad:
            print("  %-6s %-10s %-22s %s" % (
                r["id"], r["kind"], r["item"], r["flags"]))
    if args.apply:
        apply_to_sheets(rows, rows)
        print("applied prescreen columns to the sheets")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
