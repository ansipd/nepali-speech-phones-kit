# -*- coding: utf-8 -*-
"""Align Silver (Google Gold.tsv) with authoritative sources.

Priority: Gold > owner-governed lexicon > Gold-host + case marker > existing
Silver. Only updates rows where a higher-authority source disagrees. Logs
every change. Never touches Gold or the lexicon — Silver is the only file
edited.

The Gold-host pass is deliberately asymmetric: it corrects a Silver row that
adds a final `a` the Gold host deleted, or that drifts medially/segmentally
from the Gold host, but it does NOT undo a legitimate R7 host-final schwa
deletion. It never fires on a contextual tail (तिर/तर्फ/प्रति) or on a
non-Gold host, so it cannot launder an unverified engine guess into Silver.

Owner ruling 2026-11-26: as the cycle moves forward, keep Silver mapped to the
engine/Gold so the cross-check dataset stays consistent.

Usage:
  python tools/align_silver.py [--dry-run]
"""
import argparse
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text          # noqa: E402

SILVER = os.path.join(ROOT, "data", "gold", "Google Gold.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
LOG = os.path.join(ROOT, "audit", "loop", "SILVER_ALIGN_LOG.txt")


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def log(msg):
    print(msg, flush=True)
    with io.open(LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(msg + "\n")


# Core case markers whose attached reading is stable in context. Context-
# dependent markers (तिर/तर्फ/प्रति) are deliberately excluded: their tail
# changes when attached, and a host+tail splice would be a guess.
CORE_MARKERS = ["सँगै", "सँग", "लाई", "बाटै", "बाट", "देखि", "सम्म",
                "द्वारा", "को", "का", "की", "ले", "मा"]


def _gold_host_fix(w, phones, gold, tail):
    """Gold-host-anchored correction for a non-Gold Silver row.

    Only fires when the word is HOST + CASE_MARKER, the HOST itself is a
    Gold word, and the Silver tail already matches the marker's canonical
    tail. The Gold host reading is then authoritative for the host region.

    Asymmetric R7 guard: when Silver DROPS a final `a` that the Gold host
    keeps (gh == sh + ["a"]), leave it alone — a postposition legitimately
    deletes the host-final schwa (अब + देखि -> a b d e kh i). When Silver
    ADDS a final `a` the Gold host deleted, or differs medially/segmentally,
    the Silver row is wrong and is corrected.
    """
    for m in CORE_MARKERS:
        if not (w.endswith(m) and len(w) > len(m)):
            continue
        H = w[:-len(m)]
        if H not in gold:
            continue
        t = tail.get(m)
        if not t:
            continue
        sp, tp, gh = phones.split(), t.split(), gold[H].split()
        if len(sp) < len(tp) or sp[-len(tp):] != tp:
            continue                      # tail differs in context: not safe
        sh = sp[:-len(tp)]
        if sh == gh:
            continue                      # host already Gold-exact
        if gh == sh + ["a"]:
            # Silver dropped the Gold host's final a. A GLIDE-final host
            # keeps it before a case marker — Gold evidence: स्वास्थ्यमा
            # s w a: s th y a m a:, विश्वविद्यालयको ...y a k o, समयसम्म
            # ...y a s a m m a — so those are real errors. A consonant-
            # final host legitimately drops it under R7 (अब+देखि ->
            # a b d e kh i) and is left alone.
            if len(gh) >= 2 and gh[-2] == "y":
                return " ".join(gh + tp)
            continue
        return " ".join(gh + tp)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    # authoritative sources
    gold = {}
    for ln in io.open(GOLD, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            gold[q[1]] = q[2]
    lex = {}
    for ln in io.open(LEX, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2 and not q[0].startswith("#"):
            lex.setdefault(q[0], q[1])

    # canonical attached tail for each core marker (engine reading of the
    # bare marker; stable because these markers keep their own final /a/).
    tail = {}
    for m in CORE_MARKERS:
        t = rd(m)
        if t:
            tail[m] = t

    lines = io.open(SILVER, encoding="utf-8").read().splitlines()
    out, changed = [], []
    for ln in lines:
        q = ln.split("\t")
        if len(q) >= 2:
            w = q[0]
            touched = False
            # 1. Gold is final authority
            if w in gold and q[1] != gold[w]:
                changed.append((w, q[1], gold[w], "Gold"))
                q[1] = gold[w]
                touched = True
            # 2. governed lexicon (owner/Gold-backed) overrides Silver,
            #    but never with an empty reading (some rows are malformed).
            elif w in lex and lex[w].strip() and q[1] != lex[w]:
                changed.append((w, q[1], lex[w], "lexicon"))
                q[1] = lex[w]
                touched = True
            # 3. Gold-HOST anchored: non-Gold HOST+case-marker rows follow
            #    the Gold host reading (fixes medial schwa + /w/ + anusvara
            #    drift Silver accumulated against attested Gold hosts).
            #    A governed lexicon row ALWAYS outranks this pass — some
            #    owner-approved targets (सङ्घका, सरकारद्वारा) intentionally
            #    differ from host+tail, and this pass must stay idempotent.
            if not touched and w not in gold and w not in lex:
                fix = _gold_host_fix(w, q[1], gold, tail)
                if fix is not None:
                    changed.append((w, q[1], fix, "gold_host"))
                    q[1] = fix
        out.append("\t".join(q))

    log("=== SILVER ALIGN %s: %d changes ===" %
        (sys.argv[0], len(changed)))
    src_counts = {}
    for w, old, new, src in changed:
        src_counts[src] = src_counts.get(src, 0) + 1
        log("  %-18s [%s] %s -> %s" % (w, src, old, new))
    log("sources: %s" % src_counts)

    if not args.dry_run and changed:
        shutil.copy2(SILVER, SILVER + ".align.bak")
        io.open(SILVER, "w", encoding="utf-8", newline="\n").write(
            "\n".join(out) + "\n")
        log("Silver written.")
    elif args.dry_run:
        log("dry-run: no write")
    return 0


if __name__ == "__main__":
    sys.exit(main())
