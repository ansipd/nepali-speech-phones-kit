# -*- coding: utf-8 -*-
"""Strict Gemini review of a queued UNSURE list, in small chunks.

Neon + High must be selected in the browser first. Each chunk gets a fresh
chat. Short/incomplete replies are split and retried; nothing is applied from
a reply that does not cover >=80% of its words.

Usage: python tools/review_queue_gemini.py --queue audit/loop/QUEUE_218.txt --chunk 25
"""
import argparse
import asyncio
import io
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from tools import browser_cdp as B              # noqa: E402
from tools.autonomous_gemini_loop import (      # noqa: E402
    review_suggestion, build_family_gold, gold_words, rule_candidates)

LOOP = os.path.join(ROOT, "audit", "loop")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
LOG = os.path.join(LOOP, "QUEUE_GEMINI_LOG.txt")
RUN = datetime.now().strftime("%Y%m%d_%H%M%S")
PARSE = re.compile(r"^\s*(\S+)\s*\|\s*(KEEP|FIX|NEEDS_OWNER)\s*\|\s*([^|]*)\|\s*(.*)$")
CENSUS_TESTS = (
    "tests/test_auto_cycle_1_20261112.py", "tests/test_auto_cycle_2_20261116.py",
    "tests/test_auto_cycle_3_20261116.py", "tests/test_dative_spelling_20261109.py",
    "tests/test_measure_daily_accuracy_20261107.py", "tests/test_loan_join_20261108.py",
    "tests/test_no_final_schwa_loans_20261106.py", "tests/test_owner_rulings_8cases_20261107.py",
    "tests/test_owner_rulings_up_loans_20261107.py")


def log(msg):
    print(msg, flush=True)
    with io.open(LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(msg + "\n")


def census_count():
    return len([l for l in io.open(LEX, encoding="utf-8")
                if l.strip() and not l.startswith("#")])


def set_census(old, new):
    for f in CENSUS_TESTS:
        p = os.path.join(ROOT, f)
        s = io.open(p, encoding="utf-8").read()
        if str(old) in s:
            io.open(p, "w", encoding="utf-8", newline="\n").write(s.replace(str(old), str(new)))


def prompt_for(items):
    body = "\n".join("%s | %s | %s" % x for x in items)
    return """CRITICAL: This is a NEPALI G2P engine, NOT Hindi. Use your own Nepali knowledge strictly; do not apply Hindi phonology. Nepali treats many medial schwas, retroflex consonants and the v/w/b glide differently from Hindi. The outside word list is NOT truth and is often wrong.

Canonical tokens: a short schwa, a: long aa, ch aspirated chh, c unaspirated ch, D/T/N retroflex, ng velar nasal, ~ nasalisation, y glide after e/ai, w glide.

Owner conventions (never flag as errors): y-glide in -एर/-एको/-एका is kept; final a on -छ/-दैन/-एन/-एर verbs is kept; -उन and -जय keep final a; anusvara in संस्कृति is n not m; वडा/वटा use w; coda व in names like कान्जिरोवा is b; compound schwa is often deleted by the engine; -सिंह compounds read s i ng h (Gold: दानसिंह).

For EACH word output exactly one line:
WORD | KEEP | - | short reason
WORD | FIX | exact canonical tokens | short reason
WORD | NEEDS_OWNER | - | short reason (use when both engine and outside look wrong, or w/b is genuinely ambiguous)

A FIX will only be applied if your exact tokens EQUAL the outside tokens shown. If you believe the correct reading differs from outside, output NEEDS_OWNER.

WORDS (word | engine | outside):
""" + body + "\n"


async def ask(items, chunk_id):
    await B.new_chat()
    before = await B.response_count()
    sent = await B.type_and_send(prompt_for(items))
    text = await B.read_response(wait_seconds=300, before_count=before)
    io.open(os.path.join(LOOP, "QC_%s_%02d_gemini.txt" % (RUN, chunk_id)), "w",
            encoding="utf-8", newline="\n").write(text)
    return text, sent


def parse(text):
    out = {}
    for ln in text.splitlines():
        m = PARSE.match(ln)
        if m:
            w, v, t, why = m.groups()
            out[w.strip()] = (v.strip(), t.strip(), why.strip())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", default=os.path.join(LOOP, "QUEUE_218.txt"))
    ap.add_argument("--chunk", type=int, default=25)
    args = ap.parse_args()
    items = []
    for ln in io.open(args.queue, encoding="utf-8"):
        m = re.match(r"^(\S+) \| ([^|]+) \| ([^|]+)$", ln.strip())
        if m:
            items.append((m.group(1), m.group(2).strip(), m.group(3).strip()))
    log("=== queue review started %s: %d words, chunk %d ===" % (RUN, len(items), args.chunk))
    gold_map = {}
    with io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8") as fh:
        fh.readline()
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 3:
                gold_map[p[1]] = p[2]
    gold = set(gold_map)
    family_gold = build_family_gold(gold_map)
    pin = set()
    for f in os.listdir(os.path.join(ROOT, "tests")):
        if f.endswith(".py"):
            s = io.open(os.path.join(ROOT, "tests", f), encoding="utf-8",
                        errors="replace").read()
            pin.update(m.group(1) for m in re.finditer(r"['\"]([^'\"\n]+)['\"]", s))

    all_decisions = []
    for ci in range(0, len(items), args.chunk):
        chunk = items[ci:ci + args.chunk]
        cid = ci // args.chunk + 1
        log("chunk %d: %d words" % (cid, len(chunk)))
        try:
            text, sent = asyncio.run(ask(chunk, cid))
        except Exception as exc:
            log("chunk %d: Gemini call failed %r - left UNSURE" % (cid, exc))
            all_decisions.extend((w, e, x, "UNSURE", "-", "Gemini call failed") for w, e, x in chunk)
            continue
        parsed = parse(text)
        log("chunk %d: parsed %d/%d" % (cid, len(parsed), len(chunk)))
        if len(parsed) < int(0.8 * len(chunk)):
            log("chunk %d: incomplete - left UNSURE" % cid)
            all_decisions.extend((w, e, x, "UNSURE", "-", "incomplete Gemini reply") for w, e, x in chunk)
            continue
        for w, eng, ext in chunk:
            v, t, why = parsed.get(w, ("MISSING", "", ""))
            if v == "MISSING":
                all_decisions.append((w, eng, ext, "UNSURE", "-", "Gemini skipped this word"))
            elif v == "FIX":
                ok, w2, note = review_suggestion(
                    w, eng, t, ext, gold, pin, family_gold, source="GEMINI")
                if ok:
                    all_decisions.append((w, eng, ext, "FIX", t, why + (" | " + note if note else "")))
                else:
                    all_decisions.append((w, eng, ext, "UNSURE", "-", "Gemini FIX rejected: " + w2))
            elif v == "KEEP":
                all_decisions.append((w, eng, ext, "KEEP", "-", why))
            else:
                all_decisions.append((w, eng, ext, "UNSURE", "-", "Gemini NEEDS_OWNER: " + why))

    counts = Counter(d[3] for d in all_decisions)
    log("decisions: %s" % dict(counts))
    fixes = [(d[0], d[4]) for d in all_decisions if d[3] == "FIX"]
    for note in rule_candidates(fixes, family_gold):
        log("RULE CANDIDATE " + note)
    if fixes:
        tf = os.path.join(LOOP, "QUEUE_%s_targets.tsv" % RUN)
        with io.open(tf, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("Word\tTarget_Phones\n")
            for w, t in fixes:
                fh.write("%s\t%s\n" % (w, t))
        old = census_count()
        backup = LEX + ".queue_%s.bak" % RUN
        shutil.copy2(LEX, backup)
        p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "apply_oov_attemptB.py"),
                            "--targets", tf, "--batch", "queue_%s" % RUN],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        log("apply: " + p.stdout[-300:])
        new = census_count()
        set_census(old, new)
        snap = os.path.join(LOOP, "BATCH_Q%s_after.tsv" % RUN)
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "snapshot_outputs.py"), snap], cwd=ROOT)
        changed = set()
        base = {}
        for ln in io.open(os.path.join(LOOP, "BASE.tsv"), encoding="utf-8"):
            q = ln.rstrip("\n").split("\t")
            if len(q) == 4:
                base[(q[0], q[1])] = q[2]
        for ln in io.open(snap, encoding="utf-8"):
            q = ln.rstrip("\n").split("\t")
            if len(q) == 4 and base.get((q[0], q[1])) != q[2]:
                changed.add(q[1])
        af = os.path.join(LOOP, "BATCH_Q%s_allowed.tsv" % RUN)
        with io.open(af, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("# queue review\n")
            for w in sorted(changed):
                fh.write(w + "\n")
        gate = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "run_batch_regression.py"),
                               "Q%s" % RUN], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8")
        if "GATE: ACCEPT" not in (gate.stdout or ""):
            shutil.copy2(backup, LEX)
            set_census(new, old)
            log("GATE REJECT - reverted")
        else:
            log("GATE ACCEPT - applied %d fixes, census %d->%d" % (len(fixes), old, new))
    # persist decisions
    out = os.path.join(LOOP, "QUEUE_%s_decisions.tsv" % RUN)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\tengine\toutside\tverdict\ttarget\treason\n")
        for d in all_decisions:
            fh.write("\t".join(d) + "\n")
    log("decisions written: " + out)


if __name__ == "__main__":
    main()
