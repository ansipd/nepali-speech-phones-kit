# -*- coding: utf-8 -*-
"""Autonomously resolve routine error-hunt findings (no owner needed).

Handles ONLY patterns with a clear authoritative basis:
  - SILVER_DIFF where the engine reading matches Gold or a governed/owner
    convention (y-glide before e, w/b preference, compound schwa) -> fix Silver.
  - FAMILY_FINAL on -सित "with" homographs -> engine correct, leave it.
  - FAMILY_FINAL on English -स loan codas -> engine correct (already rule-covered).
Anything NOT confidently resolvable is reported as UNRESOLVED for the owner.

Usage: python tools/resolve_findings_auto.py --findings <glob>

Silver rewrite guard (owner followup 2026-12-17): `Google Gold.tsv` is the
independent cross-check source, so routine findings MUST NOT silently rewrite
it. Report `FIX-SILVER` proposals only; writing Silver requires the explicit
`--apply-silver` opt-in. The legacy `--apply` flag is accepted for caller
compatibility but applies nothing (lexicon fixes are always queued, never
applied here).
"""
import argparse
import glob
import io
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import normalize as NZ          # noqa: E402
from nspc.core import rules as R               # noqa: E402
from nspc.core.text import phonemize_text      # noqa: E402

SILVER = os.path.join(ROOT, "data", "gold", "Google Gold.tsv")


def rd(w):
    try:
        return " ".join(" ".join(o["phones"].split()) for o in phonemize_text(w))
    except Exception:
        return ""


def rule_reading(w):
    s = NZ.canonicalize(w)
    tags = NZ.auto_tag(s)
    tokens, _ = R.segment(s, tags, eval_mode="RULE_GENERALIZATION")
    return " ".join(tokens)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--findings", default="audit/loop/ERROR_HUNT_*.tsv")
    ap.add_argument("--apply", action="store_true",
                    help="deprecated no-op; kept for old loop callers")
    ap.add_argument("--apply-silver", dest="apply_silver", action="store_true",
                    help="explicit opt-in to rewrite data/gold/Google Gold.tsv")
    args = ap.parse_args()

    # most recent findings file only
    files = sorted(glob.glob(os.path.join(ROOT, args.findings)),
                   key=os.path.getmtime)
    if not files:
        print("no findings files")
        return 0
    fp = files[-1]
    print("using findings file:", os.path.basename(fp))
    rows = []
    for ln in io.open(fp, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 4 and q[0] != "word":
            rows.append((q[0], q[1], q[2], q[3]))

    silver = {}
    for ln in io.open(SILVER, encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 2:
            silver.setdefault(q[0], q[1])
    gold = {}
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"), encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 3:
            gold[q[1]] = q[2]

    fixes, leave, unresolved, lex_fixes = [], [], [], []
    for w, kind, eng, ev in rows:
        # Gold-family evidence: >90% of Gold words ending in the same 2 chars
        # end in 'a' -> the suffix convention keeps final a.
        def family_keeps_a(word):
            suf = word[-2:]
            fam = [p.split() for x, p in gold.items()
                   if x.endswith(suf) and len(x) > len(suf)]
            if len(fam) < 5:
                return None
            n_a = sum(1 for p in fam if p and p[-1] == "a")
            return n_a / float(len(fam)) >= 0.9

        if kind == "FAMILY_FINAL":
            e = rd(w)
            if w in gold and e == gold[w]:
                leave.append((w, "engine matches Gold exactly"))
            elif w.endswith("सित"):
                leave.append((w, "-सित 'with' homograph: engine keeps a (correct)"))
            elif w.endswith("स") and NZ.has_rs_loan_suffix(w):
                leave.append((w, "English -स loan coda: engine correct"))
            elif family_keeps_a(w) is True:
                # owner/Gold convention: -दैन/-एन/-उन/-छैन verbs keep final a
                if e.split() and e.split()[-1] != "a":
                    lex_fixes.append((w, " ".join(e.split()) + " a",
                                      "Gold -%s family keeps final a" % w[-2:]))
                else:
                    leave.append((w, "verb convention: engine keeps a (correct)"))
            else:
                unresolved.append((w, kind, ev))
        elif kind == "SILVER_DIFF":
            e = rd(w)
            s = silver.get(w, "")
            # engine matches Gold exactly -> Silver wrong
            if w in gold and e == gold[w]:
                fixes.append((w, s, e, "engine matches Gold"))
            # y-glide before e: Gold convention keeps it
            elif " y e" in " " + e and " y e" not in " " + s:
                fixes.append((w, s, e, "y-glide before e kept"))
            # w/b: check Gold's root family. If Gold's own root uses the engine's
            # sound, engine is right -> fix Silver; else owner territory.
            elif (" w " in " " + e and " b " in " " + s) or \
                 (" b " in " " + e and " w " in " " + s):
                eng_sound = "w" if " w " in " " + e else "b"
                root_ok = None
                for n in range(len(w), 2, -1):
                    root = w[:n]
                    if root in gold:
                        gp = gold[root]
                        gold_sound = "w" if " w " in " " + gp else \
                                     ("b" if " b " in " " + gp else None)
                        if gold_sound:
                            root_ok = (gold_sound == eng_sound)
                            break
                if root_ok:
                    fixes.append((w, s, e, "engine matches Gold root family"))
                else:
                    unresolved.append((w, kind, "w/b preference - owner territory"))
            # compound schwa: engine drops, Silver keeps -> engine right
            # BUT never when the word ends in a verb suffix that must KEEP the
            # final a (-दैन/-उन/-छ). Owner ruling: सिकाइँदैन = ...d ai n a.
            elif len(e.split()) < len(s.split()):
                if w.endswith(("दैन", "एन", "उन", "छ")) and e.split() and e.split()[-1] != "a":
                    unresolved.append((w, kind, "verb convention: final a must be kept"))
                else:
                    fixes.append((w, s, e, "compound schwa deleted"))
            # engine keeps a final 'a' that Silver dropped (-एन/-उन verbs):
            # only accept when Gold's same-ending family confirms the convention.
            elif len(e.split()) == len(s.split()) + 1 and e.split()[-1] == "a" \
                    and e.split()[:-1] == s.split():
                if family_keeps_a(w) is True:
                    fixes.append((w, s, e, "Gold -%s family keeps final a" % w[-2:]))
                else:
                    unresolved.append((w, kind, "no Gold-family support for final a"))
            # Silver already matches engine (already fixed) -> no action
            elif s == e:
                pass
            else:
                unresolved.append((w, kind, ev))
        else:
            unresolved.append((w, kind, ev))

    print("findings:", len(rows),
          "silver_fixes:", len(fixes), "lex_fixes:", len(lex_fixes),
          "leave:", len(leave), "unresolved:", len(unresolved))
    for w, t, why in lex_fixes:
        print("  LEX-FIX", w, "->", t, "-", why)
    for w, why in leave:
        print("  LEAVE", w, "-", why)
    for w, old, new, why in fixes:
        print("  FIX-SILVER", w, old, "->", new, "-", why)
    for w, kind, why in unresolved:
        print("  UNRESOLVED", w, kind, "-", why)

    if fixes and not args.apply_silver:
        print("Silver write SKIPPED (cross-check preserved; pass --apply-silver "
              "to opt in): %d proposed fixes" % len(fixes))
    if fixes and args.apply_silver:
        lines = io.open(SILVER, encoding="utf-8").read().splitlines()
        fmap = {w: n for w, _, n, _ in fixes}
        out = []
        for ln in lines:
            q = ln.split("\t")
            if len(q) >= 2 and q[0] in fmap:
                q[1] = fmap[q[0]]
            out.append("\t".join(q))
        import shutil
        shutil.copy2(SILVER, SILVER + ".autofix.bak")
        io.open(SILVER, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
        print("Silver corrected:", len(fixes))
    # HARD RULE (2026-11-29): NEVER apply lexicon fixes here. continuous_audit
    # calls this script with --apply, which previously wrote engine changes with
    # NO gate. Gold-family evidence is strong but only one source; standing order
    # requires two sources + a full gated batch. Write a REVIEW QUEUE instead —
    # the assistant applies validated fixes via apply_oov_attemptB + full gate.
    if lex_fixes:
        q = os.path.join(ROOT, "audit", "loop", "AUTO_LEX_review_queue.tsv")
        with io.open(q, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("Word\tTarget_Phones\tReason\tSTATUS\n")
            for w, t, why in lex_fixes:
                fh.write("%s\t%s\t%s\tNEEDS_REVIEW\n" % (w, t, why))
        print("lexicon fixes QUEUED for gated review (NOT applied):", len(lex_fixes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
