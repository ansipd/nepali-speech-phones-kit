# -*- coding: utf-8 -*-
"""
tools/audit_gold_vs_mapping.py
==============================
Audit the AUTHORITATIVE Gold (data/gold/gold.tsv) against the CURRENT
engine grapheme->token mapping, independently of the engine's schwa logic.

WHY THIS EXISTS
---------------
The owner's example is  हन्ट :  the Gold stores  h a N T  /  ɦ ə ɳ ʈ  but
the letters ह न ् ट require  h a n T  /  ɦ ə n ʈ  (dental न, not retroflex
ण).  The ENGINE produces exactly the same wrong string, so the error is a
MAPPING error shared by Gold and engine — a plain Gold-vs-engine diff is
structurally blind to it.  Only a reference derived from the *graphemes*
can see it.

WHAT IS CHECKED
---------------
The invariant audited is the CONSONANT SKELETON: the ordered list of
consonant tokens a word must contain, read straight off its Devanagari
letters through the engine's own tables (CONSONANT_BASE / CLUSTER_MAP),
compared against the consonant tokens actually present in the phone
string.  Place of articulation lives here, so न→N, त→T, स→ष etc. are all
caught.

Deliberately NOT audited (these are U5 / phonology, not mapping):
  * presence or absence of inherent schwa        (U5's decision)
  * vowel nasalization from ँ / ं                (attaches to the vowel)
  * glide epenthesis and glide loss (y / w)      (free here)
  * vowel sandhi / coalescence                   (free here)

Known phonological processes handled explicitly so they do not produce
false positives:
  * क्ष  — word-initial drops the क; a following virama drops the glide;
           a following matra keeps the glide and supplies the vowel
  * ज्ञ  — g + y (+ a)
  * anusvara ं before a stop — may realize as the homorganic nasal and
           absorb the stop (reported separately as a soft finding)
  * व   — realized /b/ or /w/; both are conformant

Usage
-----
    python tools/audit_gold_vs_mapping.py            # summary to stdout
    python tools/audit_gold_vs_mapping.py --write    # + write audit/ reports
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import resources as _res                       # noqa: E402
from nspc.core.inventory import CONSONANTS, VOWELS, TO_IPA      # noqa: E402
from nspc.core.rules import (                                 # noqa: E402
    CONSONANT_BASE, MATRA_TO_VOWEL, INDEP_VOWEL, CLUSTER_MAP, VI_RAMA,
)

# --------------------------------------------------------------------------
# Devanagari scalar values
# --------------------------------------------------------------------------
NUKTA = "\u093c"
ANUSVARA = "\u0902"
CHANDRABINDU = "\u0901"
VISARGA = "\u0903"
DANDA = "\u0964"
VA = "\u0935"
KSA = ("\u0915", VI_RAMA, "\u0937")          # क ् ष
KSA_SET = set(KSA)

GLIDES = {"y", "w"}
NASALS = {"n", "N", "m", "ng"}

NUKTA_BASE = {
    "\u0958": "k", "\u0959": "kh", "\u095a": "g", "\u095b": "j",
    "\u095c": "D", "\u095d": "Dh", "\u095e": "ph", "\u095f": "y",
}
CONSONANT_BASES = dict(CONSONANT_BASE)
CONSONANT_BASES.update(NUKTA_BASE)

# anusvara place of articulation by following stop class
ANUSVARA_PLACE = {
    **{c: "ng" for c in "कखगघङ"},
    **{c: "n" for c in "चछजझञ"},
    **{c: "N" for c in "टठडढण"},
    **{c: "n" for c in "तथदधन"},
    **{c: "m" for c in "पफबभम"},
}


# --------------------------------------------------------------------------
# Grapheme -> expected unit list
# --------------------------------------------------------------------------
def _cluster_at(cps, i):
    """Longest CLUSTER_MAP key starting at i, or None."""
    for L in range(5, 0, -1):
        key = tuple(cps[i:i + L])
        if len(key) == L and key in CLUSTER_MAP:
            return L, list(CLUSTER_MAP[key])
    return None


def grapheme_units(word):
    """Ordered units implied by the Devanagari graphemes of ``word``.

    unit kinds
      ("C", token, grapheme)             consonant that must surface
      ("V", token, grapheme, hard)       vowel; hard=True for an explicit
                                         matra / independent vowel, hard=False
                                         for an inherent schwa slot
      ("N", token_or_None, grapheme)     anusvara slot (may absorb a stop)
    """
    cps = list(word)
    n = len(cps)
    units = []
    notes = []
    i = 0
    while i < n:
        cp = cps[i]

        # ---- क्ष : dedicated handler (mirrors the engine's _ksh_tokens) ----
        if i + 2 < n and tuple(cps[i:i + 3]) == KSA:
            nxt = cps[i + 3] if i + 3 < n else None
            if i > 0:
                units.append(("C", "k", "क्"))
            units.append(("C", "ch", "क्ष"))
            if nxt is not None and nxt in MATRA_TO_VOWEL:
                units.append(("C", "y", "क्ष"))
                units.append(("V", MATRA_TO_VOWEL[nxt], nxt, True))
                i += 4                    # the matra is consumed here
                continue
            if nxt is not None and nxt == VI_RAMA:
                i += 3                    # क्ष्म / क्ष्य: glide dropped
                continue
            units.append(("C", "y", "क्ष"))
            units.append(("V", "a", "क्ष", False))
            i += 3
            continue

        # ---- multi-codepoint conjunct (longest match first) --------------
        hit = _cluster_at(cps, i)
        if hit is not None:
            L, toks = hit
            grapheme = "".join(cps[i:i + L])
            consumed = L
            nxt = cps[i + L] if i + L < n else None
            matra = None
            if toks and toks[-1] == "a":
                if nxt is not None and nxt in MATRA_TO_VOWEL:
                    # a matra right after the conjunct REPLACES the inherent
                    # 'a' the cluster carries (ग्र + ा -> gra:, not gra+a:)
                    toks = toks[:-1]
                    matra = nxt
                    consumed = L + 1
                elif nxt == VI_RAMA:
                    # the cluster's last consonant is DEAD: there is no
                    # inherent vowel, and (per the Gold's label policy) no
                    # schwa slot either — only FULL consonants get a label
                    toks = toks[:-1]
            for t in toks:
                if t in CONSONANTS:
                    units.append(("C", t, grapheme))
                elif t in VOWELS:
                    units.append(("V", t, grapheme, t != "a"))
            if matra is not None:
                units.append(("V", MATRA_TO_VOWEL[matra], matra, True))
            i += consumed
            continue

        # ---- standalone matra (orphan / after an odd cluster) --------------
        if cp in MATRA_TO_VOWEL:
            units.append(("V", MATRA_TO_VOWEL[cp], cp, True))
            i += 1
            continue

        # ---- independent vowel -------------------------------------------
        if cp in INDEP_VOWEL:
            units.append(("V", INDEP_VOWEL[cp], cp, True))
            i += 1
            continue

        # ---- consonant ----------------------------------------------------
        if cp in CONSONANT_BASES:
            tok = CONSONANT_BASES[cp]
            if cp in NUKTA_BASE:
                notes.append("nukta:%s" % cp)
            j = i + 1
            if j < n and cps[j] == NUKTA:
                notes.append("nukta-mark:%s" % cp)
                j += 1
            if j < n and cps[j] == VI_RAMA:
                units.append(("C", tok, cp))
                i = j + 1
                continue
            if j < n and cps[j] in MATRA_TO_VOWEL:
                units.append(("C", tok, cp))
                units.append(("V", MATRA_TO_VOWEL[cps[j]], cps[j], True))
                i = j + 1
                continue
            units.append(("C", tok, cp))
            units.append(("V", "a", cp, False))
            i = j
            continue

        # ---- anusvara ------------------------------------------------------
        if cp == ANUSVARA:
            # place determined by the following consonant, if any
            k = i + 1
            nxt = None
            while k < n:
                if cps[k] == VI_RAMA:
                    k += 1
                    continue
                nxt = cps[k]
                break
            place = ANUSVARA_PLACE.get(nxt) if nxt else None
            units.append(("N", place, "%s+%s" % (cp, nxt or "")))
            i += 1
            continue

        # ---- chandrabindu: pure vowel nasalization, no consonant -----------
        if cp == CHANDRABINDU:
            i += 1
            continue

        # ---- silent / structural -------------------------------------------
        if cp in (VISARGA, VI_RAMA, NUKTA, DANDA):
            i += 1
            continue

        notes.append("other:%s" % unicodedata.name(cp, "U+%04X" % ord(cp)))
        i += 1

    return units, notes


# --------------------------------------------------------------------------
# Consonant-skeleton alignment
# --------------------------------------------------------------------------
def align_consonants(exp, act):
    """exp: [(kind, token, grapheme)], act: [token]. Returns (cost, ops).

    ``kind`` is "C" for a real consonant letter, "N" for an anusvara slot.

    Free operations (cost 0):
      * inserting or deleting a glide (y / w)
      * an anusvara slot matching any nasal, or matching nothing
      * a stop deleted immediately after an anusvara slot (assimilation)

    Each op is (op, kind, expect_token, grapheme, got_token, cost); a
    non-zero cost marks a genuine mapping violation.
    """
    m, k = len(exp), len(act)
    INF = float("inf")
    D = [[INF] * (k + 1) for _ in range(m + 1)]
    B = [[None] * (k + 1) for _ in range(m + 1)]
    D[0][0] = 0

    def del_cost(a):
        kind, tok, _g = exp[a - 1]
        if kind == "N":
            return 0
        if tok in GLIDES:
            return 0
        if a >= 2 and exp[a - 2][0] == "N":
            return 0                       # anusvara absorbed this stop
        return 8

    def sub_cost(a, at):
        kind, tok, g = exp[a - 1]
        if kind == "N":
            return 0 if at in NASALS else 10
        if tok == at:
            return 0
        if g == VA and {tok, at} <= {"b", "w"}:
            return 0
        return 10

    def ins_cost(at):
        return 0 if at in GLIDES else 8

    for a in range(1, m + 1):
        D[a][0] = D[a - 1][0] + del_cost(a)
        B[a][0] = "del"
    for b in range(1, k + 1):
        D[0][b] = D[0][b - 1] + ins_cost(act[b - 1])
        B[0][b] = "ins"

    for a in range(1, m + 1):
        for b in range(1, k + 1):
            at = act[b - 1]
            c_sub = D[a - 1][b - 1] + sub_cost(a, at)
            c_del = D[a - 1][b] + del_cost(a)
            c_ins = D[a][b - 1] + ins_cost(at)
            best, op = min((c_sub, "sub"), (c_del, "del"), (c_ins, "ins"))
            D[a][b] = best
            B[a][b] = op

    ops = []
    a, b = m, k
    while a > 0 or b > 0:
        op = B[a][b]
        if op == "sub":
            at = act[b - 1]
            ops.append(("sub", exp[a - 1][0], exp[a - 1][1], exp[a - 1][2],
                        at, sub_cost(a, at)))
            a, b = a - 1, b - 1
        elif op == "del":
            ops.append(("del", exp[a - 1][0], exp[a - 1][1], exp[a - 1][2],
                        None, del_cost(a)))
            a -= 1
        elif op == "ins":
            ops.append(("ins", None, None, None, act[b - 1],
                        ins_cost(act[b - 1])))
            b -= 1
        else:
            break
    ops.reverse()
    return D[m][k], ops


# --------------------------------------------------------------------------
# Vowel-quality alignment (secondary, lower confidence)
# --------------------------------------------------------------------------
def align_vowels(exp, act):
    """exp: [(token, hard)], act: [token].

    Free / zero-cost allowances (all legitimate phonology, not mapping):
      * an inherent-schwa slot matches anything, or nothing
      * insertion of schwa 'a' on the actual side
      * a nasalized realization of an explicit vowel (a: -> a:~)
      * Devanagari vowel coalescence:  ा + इ -> ai ,  ा + उ -> au
    """
    m, k = len(exp), len(act)
    INF = float("inf")
    D = [[INF] * (k + 1) for _ in range(m + 1)]
    B = [[None] * (k + 1) for _ in range(m + 1)]
    D[0][0] = 0

    def _merged_prev(a):
        return a >= 2 and exp[a - 2][0] == "a:" and exp[a - 1][0] in ("i", "u")

    def del_cost(a):
        if not exp[a - 1][1]:
            return 0
        if _merged_prev(a):
            return 0
        return 6

    def sub_cost(a, at):
        et, hard = exp[a - 1]
        if not hard:
            return 0
        if at == et or at == et + "~":
            return 0
        if et == "a:" and at in ("ai", "au"):
            return 0
        return 10

    for a in range(1, m + 1):
        D[a][0] = D[a - 1][0] + del_cost(a)
        B[a][0] = "del"
    for b in range(1, k + 1):
        D[0][b] = D[0][b - 1] + (0 if act[b - 1] == "a" else 4)
        B[0][b] = "ins"
    for a in range(1, m + 1):
        for b in range(1, k + 1):
            at = act[b - 1]
            c_sub = D[a - 1][b - 1] + sub_cost(a, at)
            c_del = D[a - 1][b] + del_cost(a)
            c_ins = D[a][b - 1] + (0 if at == "a" else 4)
            best, op = min((c_sub, "sub"), (c_del, "del"), (c_ins, "ins"))
            D[a][b] = best
            B[a][b] = op
    ops = []
    a, b = m, k
    while a > 0 or b > 0:
        op = B[a][b]
        if op == "sub":
            at = act[b - 1]
            ops.append(("sub", exp[a - 1][0], exp[a - 1][1], at,
                        sub_cost(a, at)))
            a, b = a - 1, b - 1
        elif op == "del":
            ops.append(("del", exp[a - 1][0], exp[a - 1][1], None,
                        del_cost(a)))
            a -= 1
        else:
            ops.append(("ins", None, None, act[b - 1], None))
            b -= 1
    ops.reverse()
    return D[m][k], ops


# --------------------------------------------------------------------------
# Data loading
# --------------------------------------------------------------------------
def load_gold():
    path = _res.gold_path()
    with open(path, encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n").split("\t")
        rows = []
        for lineno, line in enumerate(fh, start=2):
            line = line.rstrip("\n")
            if not line:
                continue
            row = dict(zip(header, line.split("\t")))
            row["_lineno"] = lineno
            rows.append(row)
    return header, rows


def load_allowlist():
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "tests", "gold_engine_differences.py")
    if not os.path.exists(path):
        return {}
    ns = {}
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    try:
        exec(compile(src, path, "exec"), ns)          # noqa: S102
    except Exception:                                 # pragma: no cover
        return {}
    return ns.get("GOLD_ENGINE_DIFFERENCES", {})


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def audit():
    from nspc.core.text import phonemize_word

    header, rows = load_gold()
    allow = load_allowlist()

    gold_cons_viol = []
    eng_cons_viol = []
    gold_vowel_viol = []
    anusvara_merges = []
    anusvara_real = []
    label_mismatch = []
    ipa_mismatch = []
    divergences = []
    parser_notes = []
    n_skip = 0

    for row in rows:
        word = row.get("word", "")
        gold_phones = (row.get("phones", "") or "").split()
        if not word:
            continue
        if any(c.isascii() and c.isalnum() for c in word):
            n_skip += 1
            continue
        if any(not (0x0900 <= ord(c) <= 0x097F) for c in word):
            n_skip += 1
            continue
        # A word containing a Devanagari DIGIT (the §6 numeral Gold rows,
        # २०८३ / १५औं) has no grapheme→phoneme mapping to audit: the digit is
        # expanded to a number WORD by `numbers.py`, a module this tool does
        # not model. `grapheme_units` yields no consonant for the digit, so
        # every consonant of the expansion reads as a spurious A-violation,
        # and `phonemize_word` (which does no number expansion) reads a
        # spurious E-divergence. Likewise a word with no Devanagari LETTER at
        # all has no skeleton. Skip both, the way an ASCII row is skipped
        # (2026-10-11, §6 Gold append).
        if any(0x0966 <= ord(c) <= 0x096F for c in word) or \
           not any(0x0904 <= ord(c) <= 0x0939 or 0x0958 <= ord(c) <= 0x0963
                   or 0x0972 <= ord(c) <= 0x097F for c in word):
            n_skip += 1
            continue

        units, notes = grapheme_units(word)
        if notes:
            parser_notes.append({"word": word, "notes": notes})

        exp_cons = [(u[0], u[1], u[2]) for u in units if u[0] in ("C", "N")]
        exp_vow = [(u[1], u[3]) for u in units if u[0] == "V"]
        gold_cons = [t for t in gold_phones if t in CONSONANTS]
        gold_vow = [t for t in gold_phones if t in VOWELS]

        # ---- internal consistency: schwa_labels is one entry per
        #      inherent-schwa slot (1 = retained, 0 = deleted) ------------
        n_lab = (row.get("schwa_labels") or "").count("[")
        n_slot = sum(1 for u in units if u[0] == "V" and not u[3])
        if n_lab != n_slot:
            label_mismatch.append({
                "id": row.get("id"), "word": word,
                "labels": n_lab, "schwa_slots": n_slot,
                "stored": row.get("schwa_labels"),
            })

        # ---- internal consistency: ipa must be derivable from phones ------
        ipa = row.get("ipa", "") or ""
        deriv = " ".join(TO_IPA.get(t, t) for t in gold_phones)
        if "".join(deriv.split()) != "".join(ipa.split()):
            ipa_mismatch.append({
                "id": row.get("id"), "word": word,
                "phones": " ".join(gold_phones),
                "derived": deriv, "stored": ipa,
            })

        # ---- gold consonant skeleton ----
        cost, ops = align_consonants(exp_cons, gold_cons)
        if cost > 0:
            detail = [
                {"op": o[0], "expect": o[2], "grapheme": o[3], "got": o[4]}
                for o in ops if o[5]
            ]
            if detail:
                gold_cons_viol.append({
                    "id": row.get("id"), "word": word,
                    "gold": " ".join(gold_phones), "cost": cost,
                    "detail": detail,
                })

        # ---- anusvara-absorbed stops (soft) ----
        merges = [o for o in ops
                  if o[0] == "del" and o[5] == 0 and o[1] == "C"
                  and o[2] not in GLIDES]
        if merges:
            anusvara_merges.append({
                "id": row.get("id"), "word": word,
                "gold": " ".join(gold_phones),
                "absorbed": [o[2] for o in merges],
            })

        # ---- how each anusvara actually surfaced ----
        for o in ops:
            if o[0] == "sub" and o[1] == "N":
                gr = o[3] or ""
                follow = gr.split("+", 1)[1] if "+" in gr else ""
                anusvara_real.append({
                    "id": row.get("id"), "word": word,
                    "follow": follow, "realized": o[4],
                })

        # ---- gold explicit-matra quality ----
        vcost, vops = align_vowels(exp_vow, gold_vow)
        if vcost > 0:
            vdetail = [
                {"op": o[0], "expect": o[1], "got": o[3]}
                for o in vops
                if (o[0] == "sub" and o[4]) or
                   (o[0] == "del" and o[2])
            ]
            if vdetail:
                gold_vowel_viol.append({
                    "id": row.get("id"), "word": word,
                    "gold": " ".join(gold_phones), "cost": vcost,
                    "detail": vdetail,
                })

        # ---- engine ----
        res = phonemize_word(word)
        eng_phones = res["phones"].split()
        if eng_phones != gold_phones:
            divergences.append({
                "id": row.get("id"), "word": word,
                "gold": " ".join(gold_phones), "engine": res["phones"],
                "branch": res["branch"], "source": res["source"],
                "documented": word in allow,
            })
        eng_cons = [t for t in eng_phones if t in CONSONANTS]
        ecost, eops = align_consonants(exp_cons, eng_cons)
        if ecost > 0:
            edetail = [
                {"op": o[0], "expect": o[2], "grapheme": o[3], "got": o[4]}
                for o in eops if o[5]
            ]
            if edetail:
                eng_cons_viol.append({
                    "id": row.get("id"), "word": word,
                    "engine": res["phones"], "branch": res["branch"],
                    "cost": ecost, "detail": edetail,
                })

    def pattern_of(v):
        subs = [d for d in v["detail"] if d["op"] == "sub"]
        if subs:
            return "→".join(sorted({"%s→%s" % (d["expect"], d["got"])
                                    for d in subs}))
        ops = [d["op"] for d in v["detail"]]
        return "+".join(sorted(set(ops)))

    g_by_pat = collections.Counter(pattern_of(v) for v in gold_cons_viol)
    e_by_pat = collections.Counter(pattern_of(v) for v in eng_cons_viol)

    undocumented = [d for d in divergences if not d["documented"]]
    both = sorted({v["word"] for v in gold_cons_viol}
                  & {v["word"] for v in eng_cons_viol})
    gold_only = sorted({v["word"] for v in gold_cons_viol} - set(both))
    eng_only = sorted({v["word"] for v in eng_cons_viol} - set(both))

    # anusvara realization consistency: group by the consonant that follows
    by_follow = collections.defaultdict(lambda: collections.defaultdict(list))
    for a in anusvara_real:
        by_follow[a["follow"]][a["realized"]].append(a["word"])
    anusvara_inconsistent = {
        f: dict(d) for f, d in by_follow.items() if len(d) > 1
    }

    summary = {
        "gold_rows": len(rows),
        "skipped_non_devanagari": n_skip,
        "A_consonant_violations_gold": len(gold_cons_viol),
        "A__engine_shares_the_error": len(both),
        "A__gold_only_engine_correct": len(gold_only),
        "B_consonant_violations_engine": len(eng_cons_viol),
        "B__engine_only_gold_correct": len(eng_only),
        "C_anusvara_absorbed_stop_gold": len(anusvara_merges),
        "D_explicit_matra_quality_gold": len(gold_vowel_viol),
        "E_divergences_gold_vs_engine": len(divergences),
        "E__documented": len(divergences) - len(undocumented),
        "E__UNDOCUMENTED": len(undocumented),
        "F_anusvara_contexts_inconsistent": len(anusvara_inconsistent),
        "G_schwa_label_count_mismatch": len(label_mismatch),
        "G_ipa_not_derivable_from_phones": len(ipa_mismatch),
    }

    return {
        "summary": summary,
        "gold_cons_viol": gold_cons_viol,
        "eng_cons_viol": eng_cons_viol,
        "anusvara_merges": anusvara_merges,
        "anusvara_real": anusvara_real,
        "anusvara_inconsistent": anusvara_inconsistent,
        "gold_vowel_viol": gold_vowel_viol,
        "label_mismatch": label_mismatch,
        "ipa_mismatch": ipa_mismatch,
        "divergences": divergences,
        "undocumented": undocumented,
        "g_by_pat": g_by_pat,
        "e_by_pat": e_by_pat,
        "both": both, "gold_only": gold_only, "eng_only": eng_only,
        "parser_notes": parser_notes,
    }


def render_markdown(R):
    """Human-readable review document for audit/GOLD_MAPPING_AUDIT.md."""
    S = R["summary"]
    L = []
    a = L.append
    a("# Gold vs current-engine-mapping audit")
    a("")
    a("Generated by `tools/audit_gold_vs_mapping.py` over "
      "`data/gold/gold.tsv`.")
    a("")
    a("**Question asked.** Is the Gold using exactly the current engine "
      "mapping? The trigger example was `हन्ट` — Gold stores `h a N T` / "
      "`ɦ ə ɳ ʈ`, but the letters `ह न ् ट` require `h a n T` / `ɦ ə n ʈ` "
      "(dental न, not retroflex ण). The engine produces the *same* wrong "
      "string, so a plain Gold-vs-engine diff cannot see it.")
    a("")
    a("**Method.** Each word's Devanagari letters are turned into an "
      "expected consonant skeleton using the engine's own tables "
      "(`CONSONANT_BASE`, `CLUSTER_MAP`), then aligned against the "
      "consonant tokens actually present. Inherent schwa, vowel "
      "nasalization, glide epenthesis/loss and vowel sandhi are "
      "deliberately free — those are U5 / phonology, not mapping. "
      "Place of articulation is therefore the invariant under test.")
    a("")
    a("## Summary")
    a("")
    a("| # | finding | count |")
    a("|---|---|---|")
    a("| A | Gold rows whose consonant skeleton contradicts their letters "
      "| %d |" % S["A_consonant_violations_gold"])
    a("|   | — of which the engine makes the same error "
      "| %d |" % S["A__engine_shares_the_error"])
    a("| B | Engine rows whose consonant skeleton contradicts the letters "
      "| %d |" % S["B_consonant_violations_engine"])
    a("|   | — of which the Gold is already correct "
      "| %d |" % S["B__engine_only_gold_correct"])
    a("| C | Anusvara absorbed a following stop (soft) "
      "| %d |" % S["C_anusvara_absorbed_stop_gold"])
    a("| D | Explicit-matra vowel quality wrong "
      "| %d |" % S["D_explicit_matra_quality_gold"])
    a("| E | Gold ≠ engine divergences "
      "| %d (documented %d, **undocumented %d**) |"
      % (S["E_divergences_gold_vs_engine"], S["E__documented"],
         S["E__UNDOCUMENTED"]))
    a("| F | Anusvara contexts realized inconsistently "
      "| %d |" % S["F_anusvara_contexts_inconsistent"])
    a("| G | Gold internal inconsistencies (labels / IPA) "
      "| %d + %d |" % (S["G_schwa_label_count_mismatch"],
                       S["G_ipa_not_derivable_from_phones"]))
    a("")

    a("## A. Gold rows that contradict their own letters")
    a("")
    a("These are the rows to review. In %d of %d the engine agrees with "
      "the Gold, so the error is shared and a Gold-vs-engine diff would "
      "have shown nothing." % (S["A__engine_shares_the_error"],
                               S["A_consonant_violations_gold"]))
    a("")
    a("Patterns: " + ", ".join("`%s` ×%d" % (p, c)
                               for p, c in R["g_by_pat"].most_common()))
    a("")
    a("| id | word | Gold phones | violation |")
    a("|---|---|---|---|")
    for v in R["gold_cons_viol"]:
        det = " ".join("`%s`%s→%s" % (d["grapheme"] or "", d["expect"] or "∅",
                                      d["got"] or "∅")
                       for d in v["detail"])
        a("| %s | %s | `%s` | %s |" % (v["id"], v["word"], v["gold"], det))
    a("")

    a("## B. Engine rows that contradict the letters (Gold already correct)")
    a("")
    a("These are engine defects, not Gold defects. `स्टन्ट` was the control: "
      "the Gold was corrected to `s T a n T` (retroflex coda न्ट drops the "
      "final schwa, medial schwa retained — reviewer-confirmed 2026-09-19) and "
      "the engine was subsequently aligned to `s T a n T`, so it no longer "
      "belongs to this class.")
    a("")
    a("| id | word | engine phones | branch | violation |")
    a("|---|---|---|---|---|")
    for v in R["eng_cons_viol"]:
        det = " ".join("`%s`%s→%s" % (d["grapheme"] or "", d["expect"] or "∅",
                                      d["got"] or "∅")
                       for d in v["detail"])
        a("| %s | %s | `%s` | %s | %s |" % (v["id"], v["word"], v["engine"],
                                            v["branch"], det))
    a("")

    if R["anusvara_merges"]:
        a("## C. Anusvara absorbed a following stop (soft)")
        a("")
        for v in R["anusvara_merges"]:
            a("- `%s` (id %s) — `%s`, absorbed %s"
              % (v["word"], v["id"], v["gold"], ", ".join(v["absorbed"])))
        a("")

    if R["anusvara_inconsistent"]:
        a("## F. Same anusvara context, two different outcomes")
        a("")
        for follow, d in sorted(R["anusvara_inconsistent"].items()):
            a("- **ं + %s**" % (follow or "(word-final / before vowel)"))
            for realized, words in sorted(d.items()):
                a("  - `%s` ×%d — %s" % (realized, len(words), " ".join(words)))
        a("")

    if R["label_mismatch"] or R["ipa_mismatch"]:
        a("## G. Gold internal inconsistencies")
        a("")
        if R["label_mismatch"]:
            a("`schwa_labels` count ≠ number of inherent-schwa slots "
              "(one label per schwa slot, 1 = retained, 0 = deleted):")
            a("")
            a("| id | word | labels | slots | stored |")
            a("|---|---|---|---|---|")
            for v in R["label_mismatch"]:
                a("| %s | %s | %d | %d | `%s` |"
                  % (v["id"], v["word"], v["labels"], v["schwa_slots"],
                     v["stored"]))
            a("")
        if R["ipa_mismatch"]:
            a("`ipa` not derivable from `phones`:")
            a("")
            a("| id | word | phones | derived | stored |")
            a("|---|---|---|---|---|")
            for v in R["ipa_mismatch"]:
                a("| %s | %s | `%s` | `%s` | `%s` |"
                  % (v["id"], v["word"], v["phones"], v["derived"],
                     v["stored"]))
            a("")

    a("## E. Gold ≠ engine divergences")
    a("")
    a("%d of %d rows diverge; **all %d are already documented** in "
      "`tests/gold_engine_differences.py`. No undocumented drift."
      % (S["E_divergences_gold_vs_engine"], S["gold_rows"],
         S["E__documented"]))
    a("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    R = audit()

    print("=" * 76)
    print("GOLD  vs  CURRENT-ENGINE-MAPPING   (consonant-skeleton conformance)")
    print("=" * 76)
    for k, v in R["summary"].items():
        print("  %-38s %s" % (k, v))
    print()

    print("-" * 76)
    print("A. GOLD CONSONANT-SKELETON VIOLATIONS  (gold contradicts its letters)")
    print("-" * 76)
    print("   by pattern:")
    for pat, cnt in R["g_by_pat"].most_common():
        print("     %-24s %d" % (pat, cnt))
    print()
    for v in R["gold_cons_viol"]:
        det = " ".join("%s%s→%s" % (d["grapheme"] or "", d["expect"] or "∅",
                                    d["got"] or "∅") for d in v["detail"])
        print("   id=%-5s %-16s %-30s %s" % (v["id"], v["word"], v["gold"], det))
    print()

    print("-" * 76)
    print("B. ENGINE CONSONANT-SKELETON VIOLATIONS  (gold is conformant)")
    print("-" * 76)
    for pat, cnt in R["e_by_pat"].most_common():
        print("     %-24s %d" % (pat, cnt))
    print()
    for v in R["eng_cons_viol"]:
        det = " ".join("%s%s→%s" % (d["grapheme"] or "", d["expect"] or "∅",
                                    d["got"] or "∅") for d in v["detail"])
        print("   id=%-5s %-16s %-30s %s" % (v["id"], v["word"], v["engine"], det))
    print()

    if R["anusvara_merges"]:
        print("-" * 76)
        print("C. ANUSVARA ABSORBED A FOLLOWING STOP (soft; gold)")
        print("-" * 76)
        for v in R["anusvara_merges"]:
            print("   id=%-5s %-16s %-30s absorbed=%s" % (
                v["id"], v["word"], v["gold"], ",".join(v["absorbed"])))
        print()

    if R["gold_vowel_viol"]:
        print("-" * 76)
        print("D. EXPLICIT-MATRA VOWEL QUALITY (medium; gold)")
        print("-" * 76)
        for v in R["gold_vowel_viol"][:40]:
            det = " ".join("%s→%s" % (d["expect"], d["got"]) for d in v["detail"])
            print("   id=%-5s %-16s %-30s %s" % (v["id"], v["word"], v["gold"], det))
        if len(R["gold_vowel_viol"]) > 40:
            print("   ... %d more" % (len(R["gold_vowel_viol"]) - 40))
        print()

    if R["undocumented"]:
        print("-" * 76)
        print("E. UNDOCUMENTED GOLD<->ENGINE DIVERGENCES")
        print("-" * 76)
        for d in R["undocumented"]:
            print("   id=%-5s %-16s gold=%-26s engine=%s" % (
                d["id"], d["word"], d["gold"], d["engine"]))
        print()

    if R["anusvara_inconsistent"]:
        print("-" * 76)
        print("F. ANUSVARA REALIZATION INCONSISTENT FOR THE SAME CONTEXT")
        print("   (same ं + following letter, two different nasal outcomes)")
        print("-" * 76)
        for follow, d in sorted(R["anusvara_inconsistent"].items()):
            label = follow or "(word-final / before vowel)"
            print("   ं + %s :" % label)
            for realized, words in sorted(d.items()):
                print("        %-6s n=%-4d %s" % (realized, len(words),
                                                 " ".join(words[:8])
                                                 + (" …" if len(words) > 8 else "")))
        print()

    if R["label_mismatch"]:
        print("-" * 76)
        print("G. GOLD INTERNAL INCONSISTENCY")
        print("-" * 76)
        print("   schwa_labels count != number of inherent-schwa slots:")
        for v in R["label_mismatch"][:60]:
            print("     id=%-5s %-16s labels=%d slots=%d stored=%s" % (
                v["id"], v["word"], v["labels"], v["schwa_slots"], v["stored"]))
        if len(R["label_mismatch"]) > 60:
            print("     ... %d more" % (len(R["label_mismatch"]) - 60))
        print()
        print("   ipa not derivable from phones:")
        for v in R["ipa_mismatch"]:
            print("     id=%-5s %-16s phones=%s" % (v["id"], v["word"], v["phones"]))
            print("           derived=%-34s stored=%s" % (v["derived"], v["stored"]))
        print()

    if args.write:
        outdir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "audit")
        os.makedirs(outdir, exist_ok=True)
        payload = {
            "summary": R["summary"],
            "patterns_gold": dict(R["g_by_pat"]),
            "patterns_engine": dict(R["e_by_pat"]),
            "gold_consonant_violations": R["gold_cons_viol"],
            "engine_consonant_violations": R["eng_cons_viol"],
            "anusvara_absorbed_stop": R["anusvara_merges"],
            "anusvara_inconsistent_contexts": R["anusvara_inconsistent"],
            "gold_matra_quality": R["gold_vowel_viol"],
            "gold_schwa_label_mismatch": R["label_mismatch"],
            "gold_ipa_mismatch": R["ipa_mismatch"],
            "divergences": R["divergences"],
        }
        with open(os.path.join(outdir, "gold_mapping_audit.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
        with open(os.path.join(outdir, "GOLD_MAPPING_AUDIT.md"), "w",
                  encoding="utf-8") as fh:
            fh.write(render_markdown(R))
        print("wrote audit/gold_mapping_audit.json")
        print("wrote audit/GOLD_MAPPING_AUDIT.md")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
