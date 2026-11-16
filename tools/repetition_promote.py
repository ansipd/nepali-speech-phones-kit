# -*- coding: utf-8 -*-
"""v4 repetition -> PROPOSAL adapter (2026-11-12). READ-ONLY.

Why this exists
---------------
A5 (``full_population_finder.py``) scans the whole corpus and records shape
evidence in ``repetition_ledger.py``, but before this module nothing consumed
either artifact. The owner's v4 requirement is that unseen / unaddressed words
and recurring prefix / suffix / loan / compound shapes get addressed ON
REPETITION. A ledger that only accumulates is not a closed loop.

This module closes the loop as far as it is safe to do so inside the shipped,
PAUSED overnight orchestrator. It emits an explicit, machine-readable list of
per-word pin PROPOSALS. It NEVER writes to Gold, the engine, or the governed
lexicon. Only the v4 guarded cycle (fresh-interpreter A/B + row classification
+ four-layer gate + byte-proven commit) may turn a proposal into a row.

Two admission tiers
-------------------
DIRECT_AUTHORITY
    The finder already returned AUTO_FIX: an INDEPENDENT authority exists
    (live Gold row, or a NATIVE / GOLD_DERIVED governed OVERRIDE that is not an
    ECHO and was not written by an earlier ``auto_*`` cycle), the fold class is
    vetted, frequency >= threshold, and the target is neither Gold, governed,
    nor standalone. This is exactly the proven Cycle 1 mechanism.

REPETITION_FREQ
    The finder returned HOLD / BELOW_FREQ_THRESHOLD, but the row's shape has
    since become a qualified ``batch_candidate`` in the repetition ledger
    (>= K occurrences across >= min_cycles DISTINCT cycle tags). Repetition
    substitutes for single-word frequency, never for authority, never for a
    fold class, and never for a Gold / governed / standalone exclusion.

Every other row WAITs with a machine-checkable reason. A shape that repeats
does NOT authorise a rule: one governed row per attested surface form only.
A systemic loan rule is FORBIDDEN (owner ruling 2026-11-07/08).

2026-11-12 HARDENING -- word-specific phonemic exceptions
--------------------------------------------------------
A governed ``VA_EXCEPTION`` / ``va:b->w`` row is a WORD-SPECIFIC declaration
that ONE word reads /w/ instead of the default /b/ ("every /w/ is
lexicon-declared, one row per word"; owner ruling 2026-11-07/08). The safe
fold classes are ORTHOGRAPHIC (long/short vowels, ष्ट/स्ट). Using a VA row as
a fold authority would import /w/ into a DIFFERENT word through a vowel fold
-- a de facto systemic व -> /w/ rule, which is forbidden. Live case found by
the 11-12 proposal audit: वीक (NATIVE VA_EXCEPTION ``w i k``) proposed as the
authority for विक (``b i k``) under FOLD:LONG_SHORT_I. HOLD, do not pin.

2026-11-12 HARDENING -- conservative reading delta
--------------------------------------------------
A mechanical orthographic fold can also group two DIFFERENT LEXEMES, not just
two spellings. Live counter-examples from the 2-cycle proposal set:
  * तीर ("arrow", ``t i r``) folded with तिर ("towards", ``t i r a``) ->
    proposed ADDING a final schwa;
  * आवासिय / गर्भवति / वेस्टइंडीज / सम्वन्धि -> proposed /b/ <-> /w/
    consonant swaps from a vowel fold, i.e. the forbidden systemic व rule.
The only delta class with a committed, owner-accepted precedent is
SCHWA_DELETE_ONLY (7 of the 8 Cycle 1 repairs). Every other delta is HOLD with
a machine-readable reason. HOLD is not a rejection of the word: a later named
ruling can admit another class. No accuracy claim is implied either way.

2026-11-16 HARDENING -- Gold compound stem evidence
---------------------------------------------------
An orthographic fold can also join two DIFFERENT LEXEMES that happen to share
a spelling shape. Cycle 3 found इष्ट ("desired", native) folded with ईस्ट
(English "East") and proposed deleting its final schwa. Gold independently
attests इष्टमित्र = ``i s T a m i t r a``, so the इष्ट stem's final /a/ is
evidence, not an invariant defect. A candidate whose CURRENT reading is the
reading prefix of a Gold compound beginning with the same word is therefore
HOLD with a named reason. This is DENY ONLY; it never authorises a reading.

Honesty bound: this is a CONSISTENCY oracle, not accuracy. No accuracy
percentage may be derived from any number this module prints.

Usage
-----
    python tools/repetition_promote.py
    python tools/repetition_promote.py --candidates audit/candidates.tsv \
        --ledger audit/repetition_ledger.json --out audit/proposals.tsv
"""
import argparse
import collections
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.repetition_ledger import (           # noqa: E402
    batch_candidates, load as load_ledger,
)
from tools.full_population_finder import load_gold, load_policy  # noqa: E402

POLICY = os.path.join(ROOT, "tools", "v4_invariant_policy.json")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
CANDIDATES = os.path.join(ROOT, "audit", "full_population_candidates.tsv")
LEDGER = os.path.join(ROOT, "audit", "repetition_ledger.json")
OUT = os.path.join(ROOT, "audit", "repetition_proposals.tsv")
SUMMARY = os.path.join(ROOT, "audit", "repetition_promote_summary.json")

PROPOSAL_COLS = ("word", "reading", "target", "authority", "shape",
                 "classes", "freq", "tier", "reason")
HARD_DENY_KNOWN = frozenset(("GOLD", "GOVERNED", "STANDALONE"))
FREQ_ONLY_REASON = "BELOW_FREQ_THRESHOLD"

# Dated 2026-11-12. Deny ONLY, never authorise: these rows are word-specific
# phonemic declarations, not evidence about another surface form.
WORD_SPECIFIC_EXCEPTION_TYPES = frozenset(("VA_EXCEPTION",))
WORD_SPECIFIC_PHENOMENA = frozenset(("va:b->w",))
WORD_SPECIFIC_DENY = "HARD_DENY:WORD_SPECIFIC_PHONEMIC_EXCEPTION"
GOLD_COMPOUND_DENY = "HARD_DENY:GOLD_COMPOUND_STEM_EVIDENCE"


def load_authority_meta(path=LEX):
    """word -> governed-row provenance. READ-ONLY.

    Used exclusively to REJECT an authority that is a word-specific phonemic
    exception. It can never make a proposal admissible. A missing file simply
    yields an empty map, so pure callers remain pure.
    """
    meta = {}
    if not path or not os.path.isfile(path):
        return meta
    with io.open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            r = line.rstrip("\r\n").split("\t")
            if len(r) < 5:
                continue
            meta[r[0]] = dict(
                exception_type=r[3].strip(), phenomenon=r[4].strip(),
                source_batch=r[5].strip() if len(r) > 5 else "",
                phones_source=r[10].strip() if len(r) > 10 else "")
    return meta


def is_word_specific_exception(authority, meta_by_authority):
    """True iff the authority is a per-word /b/ -> /w/ declaration."""
    rec = (meta_by_authority or {}).get(authority)
    if not rec:
        return False
    return (rec.get("exception_type") in WORD_SPECIFIC_EXCEPTION_TYPES
            or rec.get("phenomenon") in WORD_SPECIFIC_PHENOMENA)


ALLOWED_DELTA = "SCHWA_DELETE_ONLY"


def reading_delta_class(reading, target):
    """Classify a proposed reading change by its PHONEMIC delta. Pure.

    Only plain schwa ``a`` tokens are stripped; long ``a:`` is a real vowel and
    is never removed. ``SCHWA_DELETE_ONLY`` is the single admissible class: it
    is the committed Cycle 1 precedent for LONG_SHORT_I / LONG_SHORT_U / SHT_ST
    spelling variants. Adding a schwa, reordering one, or changing any
    consonant (notably /b/ <-> /w/) is a phonemic claim that a mechanical
    orthographic fold cannot justify.
    """
    a, b = (reading or "").split(), (target or "").split()
    if a == b:
        return "IDENTICAL"
    def skeleton(v):
        return [t for t in v if t != "a"]
    if skeleton(a) == skeleton(b):
        if len(b) < len(a):
            return "SCHWA_DELETE_ONLY"
        if len(b) > len(a):
            return "SCHWA_ADD_ONLY"
        return "SCHWA_REORDER"
    return "OTHER_PHONEMIC_CHANGE"


def gold_compound_conflict(word, reading, gold_map):
    """Gold compound proving the candidate's CURRENT stem reading. Pure.

    Returns the conflicting Gold word, or None. ``ईस्ट`` -> ``इष्ट`` is
    NOT a spelling variant: Gold ``इष्टमित्र = i s T a m i t r a`` attests that
    ``इष्ट`` keeps its final schwa. A per-word pin deleting it would break that
    Gold compound, so the proposal must HOLD. Deny only; never authorises.
    """
    if not word or not reading or not gold_map:
        return None
    prefix = reading + " "
    for gold_word, phones in gold_map.items():
        if gold_word == word or not gold_word.startswith(word):
            continue
        if len(gold_word) <= len(word):
            continue
        if str(phones).startswith(prefix):
            return gold_word
    return None


def read_candidates(path):
    """Read the finder's '#'-prefixed TSV header plus data rows."""
    rows, header = [], None
    with io.open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\r\n")
            if line.startswith("#"):
                header = line.lstrip("#").strip().split("\t")
                continue
            if not line.strip():
                continue
            if header is None:
                raise ValueError("candidate TSV has no '# header' line")
            parts = line.split("\t")
            rows.append(dict(zip(header, parts)))
    return rows


def unsafe_classes(classes, policy):
    """Unsafe fold classes present in a '|'-joined class string."""
    bad = set(policy["unsafe_fold_classes"])
    return sorted(c for c in (classes or "").split("|") if c in bad)


def select(rows, ledger, policy, authority_meta=None, gold_map=None):
    """Pure. Return (proposals, waiting) from finder rows + a ledger.

    No file writes, no engine import, no lexicon / Gold / reading mutation.
    The hard denies are re-checked here rather than trusting the finder's
    verdict, so a forged or stale candidate TSV cannot promote a protected
    word.     ``authority_meta`` and ``gold_map`` are optional pre-loaded maps (see
    ``load_authority_meta`` / ``load_gold``); with None their guards are inert
    and the function stays completely pure for unit tests.
    """
    qualified = batch_candidates(ledger)
    proposals, waiting, seen = [], [], set()
    meta_by_authority = authority_meta or {}

    def wait(row, why):
        waiting.append(dict(word=row.get("word", ""),
                            shape=row.get("shape", ""), reason=why))

    for r in rows:
        word = r.get("word", "")
        reading = (r.get("reading") or "").strip()
        target = (r.get("target") or "").strip()
        authority = (r.get("authority") or "").strip()
        known = (r.get("known") or "").strip()
        classes = (r.get("classes") or "").strip()
        shape = (r.get("shape") or "").strip()
        verdict = (r.get("verdict") or "").strip()
        reason = (r.get("reason") or "").strip()

        if known in HARD_DENY_KNOWN:
            wait(r, "HARD_DENY:" + known)
            continue
        if unsafe_classes(classes, policy):
            wait(r, "HARD_DENY:UNSAFE_FOLD_CLASS")
            continue
        if not target or not authority or target == reading:
            wait(r, "HARD_DENY:NO_INDEPENDENT_TARGET")
            continue
        if is_word_specific_exception(authority, meta_by_authority):
            wait(r, WORD_SPECIFIC_DENY)
            continue
        delta = reading_delta_class(reading, target)
        if delta != ALLOWED_DELTA:
            wait(r, "HARD_DENY:DELTA_" + delta)
            continue
        conflict = gold_compound_conflict(word, reading, gold_map)
        if conflict:
            wait(r, GOLD_COMPOUND_DENY + ":" + conflict)
            continue
        if word in seen:
            wait(r, "HARD_DENY:DUPLICATE_SURFACE_FORM")
            continue

        if verdict == "AUTO_FIX":
            tier = "DIRECT_AUTHORITY"
        elif (verdict == "HOLD" and reason == FREQ_ONLY_REASON
              and shape in qualified
              and not str(qualified[shape].get("reason", "")).startswith(
                  "UNSAFE")):
            tier = "REPETITION_FREQ"
        else:
            wait(r, "WAIT:" + (reason or verdict or "NO_VERDICT"))
            continue

        seen.add(word)
        proposals.append(dict(
            word=word, reading=reading, target=target, authority=authority,
            shape=shape, classes=classes, freq=r.get("freq", "0"),
            tier=tier,
            reason="ONE_GOVERNED_ROW_PER_ATTESTED_SURFACE_FORM"))
    return proposals, waiting


def shape_progress(ledger, policy):
    """How far each observed shape is from repetition qualification. Pure."""
    k = int(policy["repetition_threshold_K"])
    min_cycles = int(policy["min_cycles"])
    out = {}
    for shape, rec in ledger.get("shapes", {}).items():
        out[shape] = dict(
            occurrences=rec.get("occurrences", 0),
            cycles=len(rec.get("cycles", {})),
            need_occurrences=max(0, k - rec.get("occurrences", 0)),
            need_cycles=max(0, min_cycles - len(rec.get("cycles", {}))),
            batch_candidate=bool(rec.get("batch_candidate")),
            reason=rec.get("reason", ""))
    return out


def write_proposals(path, proposals):
    out_dir = os.path.dirname(path) or "."
    os.makedirs(out_dir, exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# " + "\t".join(PROPOSAL_COLS) + "\n")
        for p in proposals:
            fh.write("\t".join(str(p[c]) for c in PROPOSAL_COLS) + "\n")
    return path


def build_summary(rows, proposals, waiting, ledger, policy):
    tiers = collections.Counter(p["tier"] for p in proposals)
    reasons = collections.Counter(w["reason"] for w in waiting)
    return dict(
        policy_id=policy["policy_id"],
        scope=policy["scope"],
        promotion=policy["promotion"],
        ledger_version=ledger.get("version", ""),
        ledger_cycles=len(ledger.get("cycles", [])),
        batch_candidates=len(batch_candidates(ledger)),
        candidate_rows=len(rows),
        proposals=len(proposals),
        direct_authority=tiers["DIRECT_AUTHORITY"],
        repetition_freq=tiers["REPETITION_FREQ"],
        waiting=len(waiting),
        waiting_reasons=dict(reasons),
        hard_denies=sum(1 for w in waiting
                        if w["reason"].startswith("HARD_DENY:")),
        word_specific_exception_denies=sum(
            1 for w in waiting if w["reason"] == WORD_SPECIFIC_DENY),
        gold_compound_denies=sum(
            1 for w in waiting
            if w["reason"].startswith(GOLD_COMPOUND_DENY)),
        authority_exception_denylist=sorted(WORD_SPECIFIC_EXCEPTION_TYPES),
        authority_phenomenon_denylist=sorted(WORD_SPECIFIC_PHENOMENA),
        systemic_rule_emitted=False,
        writes_to_gold_or_lexicon=False,
        shape_progress=shape_progress(ledger, policy),
        note=("PROPOSALS ONLY. No Gold / engine / governed-lexicon row was "
              "written. Application requires the guarded v4 cycle valve "
              "(fresh-interpreter A/B, row classification, four-layer gate, "
              "byte-proven commit). Repetition never authorises a rule."))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", default=CANDIDATES)
    ap.add_argument("--ledger", default=LEDGER)
    ap.add_argument("--policy", default=POLICY)
    ap.add_argument("--lexicon", default=LEX,
                    help="governed lexicon, read only to REJECT word-specific "
                         "phonemic exceptions used as fold authorities")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--summary", default=SUMMARY)
    a = ap.parse_args()

    policy = load_policy(a.policy)
    rows = read_candidates(a.candidates)
    ledger = load_ledger(a.ledger)
    proposals, waiting = select(rows, ledger, policy,
                                load_authority_meta(a.lexicon),
                                load_gold())
    write_proposals(a.out, proposals)
    summary = build_summary(rows, proposals, waiting, ledger, policy)

    out_dir = os.path.dirname(a.summary) or "."
    os.makedirs(out_dir, exist_ok=True)
    with io.open(a.summary, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")

    print("candidate rows    : %d" % summary["candidate_rows"])
    print("proposals         : %d" % summary["proposals"])
    print("direct            : %d" % summary["direct_authority"])
    print("repetition        : %d" % summary["repetition_freq"])
    print("waiting           : %d" % summary["waiting"])
    print("batch_candidates  : %d" % summary["batch_candidates"])
    print("ledger cycles     : %d" % summary["ledger_cycles"])
    print("systemic rule     : %s" % ("FORBIDDEN"
                                      if not summary["systemic_rule_emitted"]
                                      else "VIOLATION"))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:                                      # noqa: BLE001
        pass
    raise SystemExit(main())
