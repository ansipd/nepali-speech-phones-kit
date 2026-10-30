# -*- coding: utf-8 -*-
"""AUTONOMOUS LOAN RESOLVER — Phase 4, owner directive 2026-09-25.

Strategic shift: the owner has reviewed enough batches that English-loanword
handling is now a *predictable pattern*. Manual review of every loan is the
bottleneck, so this tool auto-resolves them and reserves human review for the
genuinely ambiguous cases (Tatsama boundaries, unclassified native consonant
crush, tokenizer anomalies).

AUTO-RESOLVE (write a lexicon TOKEN_OVERRIDE, drop the word from the queue):
    a word classified as a loan by EITHER
        nspc.core.normalize.is_loanword_signature(w)   (stem / affix lane)
        nspc.core.normalize.has_english_loan_ending(w) (end-anchored lane)
    -> accept the engine's dynamically generated output (the engine already
       applies the aggressive loan join-schwa-syncope lane).

w GLIDE POST-PROCESSOR (the व->w heuristic)
    English loans written with व surface as /w/ (वेब web, वाटर water,
    विकनेस weakness), but the VA-CASCADE V8 defaults व -> /b/ unless the word
    is in one of its curated /w/ families. For an auto-resolved LOAN, every
    output phone the cascade set to /b/ FROM A व GLYPH is flipped to /w/.

    The व positions are found EXACTLY, not guessed: `rules._classify_va` is the
    single choke point for the व decision (rules.py:~3401). Re-phonemizing with
    it forced to 'w' and diffing against the real output isolates precisely the
    phones that came from a व. (A blind "map every b -> w" would corrupt
    ब-initial loans like ब्रोडब्यान्ड.)

    Guard: if the word's व-tail is itself a known standalone NON-loan word
    (e.g. विरुद्ध in डिजिटलविरुद्ध), the व belongs to a NATIVE morpheme — the
    word is a Tatsama boundary conflict and is HELD for human review instead.

HUMAN REVIEW (held, never written): everything that is not a clean loan —
    non-loan words, Tatsama boundary conflicts, tokenizer artifacts, and any
    word a test pins differently. Held rows are written to
    audit/oov_<batch>_held_for_review.tsv, which is the feed for the next
    human matrix.

Safety
    * NEVER overrides a Gold word (Layer 1 would drop -> Fatal Rollback).
    * NEVER writes a non-canonical key (dead entry + Layer 2 break).
    * Runs the Layer 1-3 gate and RESTORES the backup on any failure.

Usage
    python tools/auto_resolve_loans.py \
        --queue audit/oov_pending_batch.tsv \
        --queue audit/oov_pending_batch.tsv.overflow.tsv \
        --batch oov_auto_loans_2026-09-25 [--dry-run] [--no-gate]
        [--no-w-flip] [--no-purge]
"""
import argparse
import ast
import bisect
import glob
import io
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from nspc.core import lexicon as _lexmod                     # noqa: E402
from nspc.core import normalize as _nz                       # noqa: E402
from nspc.core import rules as _rules                        # noqa: E402
from nspc.core.inventory import VALID as _VALID              # noqa: E402
from nspc.core.text import phonemize_text                    # noqa: E402
from tools import ingest_filters as _filters                 # noqa: E402
from tools.filter_genuine_flags import classify as artifact_class  # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
CORPUS = os.path.join(ROOT, "audit", "corpus_latest.txt")
QUEUES = [
    os.path.join(ROOT, "audit", "oov_pending_batch.tsv"),
    os.path.join(ROOT, "audit", "oov_pending_batch.tsv.overflow.tsv"),
]

# Frozen regression baselines — SINGLE SOURCE OF TRUTH is tools/gate_baseline.py.
# 2026-10-04: these were duplicated in all three resolvers; two went stale against
# the current L3, so their gate failed BY CONSTRUCTION and silently discarded every
# tatsama/OOV ingest for two night cycles. NEVER re-inline the literals — import
# them. `tools/run_gate.py` reads them off THIS module, so the import re-exports.
from tools.gate_baseline import EXPECTED_GOLD, EXPECTED_L3  # noqa: E402

# --- L3 baseline history (documentation; the VALUE lives in gate_baseline.py) ---
# L3 RE-BASELINE 2026-10-03 (R3 schwa inheritance + the owner's one-way-guard
# ruling). The snapshot legitimately MOVES with a behaviour change; it is
# re-baselined only after the delta has been enumerated and justified.
#
# The delta against the pre-R3 tree is EXACTLY 3 of 10,698 rows, all
# NO_GOLD_DERIVED, all F-1 consistency (the derived form now agrees with its own
# pinned root IN THE SAME EVAL MODE):
#     जानकारी|NO_GOLD_DERIVED    j a: n k a: r i     ->  j a: n a k a: r i
#     रोजगारी|NO_GOLD_DERIVED    r o j g a: r i     ->  r o j a g a: r i
#     मानसिकता|NO_GOLD_DERIVED   m a: n a s i k t a: ->  m a: n s i k t a:
# In NO_GOLD_DERIVED the GOLD_DERIVED override for the root (जानकार / रोजगार /
# मानसिक) is disabled by the leakage-free contract, so the ROOT itself already
# reads `j a: n a k a: r` / `r o j a g a: r` / `m a: n s i k`; R3 simply makes
# the derived form agree with its own root in the SAME eval mode.
#
# मानसिकता is the third row and it is a LOSS, not a gain: it is exactly the case
# the owner's ruling covers ("a derived form inherits its root whether that
# keeps OR drops the schwa"). It did NOT appear in the first re-baseline because
# the short-lived ONE-WAY MANDATE guard (removed 2026-10-03 by owner ruling)
# declined any composition SHORTER than the engine's own reading. Re-baselined
# again after the guard removal, with the delta re-enumerated.
#
# NORMAL (production) and RULE_GENERALIZATION are BYTE-IDENTICAL, and Gold
# accuracy stays 3566/3566. See audit/probe_l3_delta_20261003.py,
# audit/probe_trap7_live_20261003.py and audit/r3_blast_*_20261003.json.
#
# RE-BASELINED 2026-10-03 for W6 (GDJ / F-1 systemic fix — _compound_joins now
# runs _general_decomposable_join on the RESIDUAL host instead of the whole
# word, so an inflected form agrees with its STANDALONE). Delta = EXACTLY 2
# rows, both NO_GOLD_DERIVED, both the intended host-schwa drop:
#     ज्ञाननिर्माणमुखी|NO_GOLD_DERIVED  g y a: n a n i r m a: N m u kh i
#                                   -> g y a: n n i r m a: N m u kh i
#     स्वरवर्णमध्ये|NO_GOLD_DERIVED    s w a r a b a r N a m a dh y e
#                                   -> s w a r b a r N a m a dh y e
# NORMAL and RULE_GENERALIZATION rows are byte-identical; Gold stays 3566/3566.
# The later 2026-10-03 owner-ruling edits (the ("जन","प्रतिनिधि") join-preserve
# pair, the 5 corrected GDJ pins, the वेस्टइन्डिज /w/ row) do NOT appear in the
# snapshot vocabulary and left this hash unchanged — verified by re-running
# tools/segment_snapshot.py SNAP after them. See audit/w6_session_report_20261003.md §3.
#
# RE-BASELINED 2026-10-05 for the owner-directed Gold EXTENSION (105 coverage
# rows, ids 3568..3672) plus the परराष्ट्रमन्त्री Gold correction (row 2329).
# The snapshot is taken OVER GOLD, so any change to the Gold row set moves this
# hash BY CONSTRUCTION — the count is not an invariant, 100 % agreement is.
# Delta PROVEN by audit/verify_l3_delta_20261005.py (two SEPARATE processes: the
# engine memoises onto function objects, so one process reports a false diff):
#     rows 10698 -> 11013    (+315 = 105 new Gold words x 3 eval modes)
#     added 315  ·  removed 0  ·  CHANGED 3
# The 3 changed rows are ALL परराष्ट्रमन्त्री, in all three eval modes — the one
# word pinned that day:
#     p a r r a: s T r a m a n t r i  ->  p a r a r a: s T r a m a n t r i
# Zero collateral: no other Gold word's output moved in any mode.
#
# RE-BASELINED 2026-10-05 (same day, later) for the LETTER-ACRONYM fix (owner
# ruling: ओसीए / आईपीएल / एनटिए are read letter-by-letter, including behind a
# case suffix). Delta PROVEN with the same two-process harness:
#     rows 11013 -> 11013    (no Gold rows added or removed)
#     added 0  ·  removed 0  ·  CHANGED 2
# Both changed rows are एनटिए (Gold 137) in the two modes where the RULE path
# decides rather than the GOLD_DERIVED lexicon pin:
#     एनटिए|NO_GOLD_DERIVED      e n a T i y e  ->  e n T i e
#     एनटिए|RULE_GENERALIZATION  e n a T i y e  ->  e n T i e
# NORMAL was already e n T i e via the pin, so it does not move. The fix makes
# the rule path agree with the engine's own Gold instead of depending on a
# circular GOLD_DERIVED override. Zero collateral.
#
# RE-BASELINED 2026-10-06 for the owner's नभए ruling (the glide IS correct).
# Delta PROVEN with the same two-process harness:
#     rows 11013 -> 11013    (no Gold rows added or removed)
#     added 0  ·  removed 0  ·  CHANGED 2
# Both changed rows are नभए (Gold 3301), in the two modes where the lexicon pin
# decided:
#     नभए|NORMAL                 n a bh a e  ->  n a bh a y e
#     नभए|RULE_GENERALIZATION    n a bh a e  ->  n a bh a y e
# NO_GOLD_DERIVED was already n a bh a y e (GOLD_DERIVED rows are disabled in
# that mode, so the rule already produced the correct glide). The lexicon row's
# phenomenon was `hiatus_no_glide` and its note claimed "R7.5 over-applies" —
# the owner ruled both wrong. Zero collateral.

VA = "\u0935"  # व

# Native / Sanskrit conjuncts. A word carrying one of these AND a व-flip is a
# Tatsama-boundary conflict rather than a clean English loan — the loan
# classifier matched only because a loan STEM prefix happens to sit in front of
# a native compound partner (डिजिटलविरुद्ध, युजवेन्द्र). Hold those for a human.
# Deliberately EXCLUDES the loan-unique conjuncts (स्ट न्ट र्ट र्ड ल्ड क्स न्स
# ट्स प्स ब्स म्स ...) so genuine loan compounds (सफ्टवेर, स्मार्टवाच) still
# auto-resolve.
_NATIVE_CONJUNCT_GUARD = (
    "\u0915\u094d\u0937",              # क्ष
    "\u091c\u094d\u091e",              # ज्ञ
    "\u0924\u094d\u0930",              # त्र
    "\u0936\u094d\u0930",              # श्र
    "\u0926\u094d\u092f",              # द्य
    "\u0926\u094d\u0927",              # द्ध
    "\u0926\u094d\u092d",              # द्भ
    "\u0926\u094d\u0930",              # द्र
    "\u0926\u094d\u0935",              # द्व
    "\u0939\u094d\u092e",              # ह्म
    "\u0928\u094d\u0926\u094d\u0930",  # न्द्र
    "\u0937\u094d\u091f",              # ष्ट
    "\u0937\u094d\u0923",              # ष्ण
    "\u0923\u094d\u0921",              # ण्ड
    "\u0928\u094d\u0924\u094d\u0935",  # न्त्व
    "\u0932\u094d\u0932",              # ल्ल
    "\u0928\u094d\u0928",              # न्न
    "\u092e\u094d\u0928",              # म्न
    "\u0928\u094d\u092e",              # न्म
)


def has_native_conjunct(w):
    return any(c in w for c in _NATIVE_CONJUNCT_GUARD)


# Native inflectional / derivational endings and English plural joins. A corpus
# token formed by gluing one of these onto a loan stem is still the SAME loan,
# so the shorter form is a free-standing word: बिल्स->बिल्सको (case), नेशन->नेशनल
# (derivation), मोर्टगेज->मोर्टगेजका (case), पब्लिकेशन->पब्लिकेशन्स् (Eng plural).
_NATIVE_EXTENSIONS = frozenset((
    "को", "का", "की", "कै", "ले", "लाई", "मा", "मै", "बाट", "बाटै", "द्वारा",
    "सँग", "सँगै", "बिना", "बिनै", "सम्म", "प्रति", "तर्फ", "अघि", "अघिको",
    "पछि", "माथि", "तल", "भित्र", "बीच", "र", "नै", "जस्तो", "जस्तै", "ल",
    "समक्ष",
    "हरू", "हरु", "हरूको", "हरुको", "हरूले", "हरुले", "हरूलाई", "हरुलाई",
    "हरूका", "हरुका", "हरूसँग", "हरुसँग", "हरूबाट", "हरुबाट",
    "हरूप्रतिको", "हरूप्रति",
    "्स्", "र्स", "स्",                      # English plural / explicit-virama
    # Batch-18 Fix C (owner directive 2026-09-26): the LIVE-स plural join (dead
    # consonant + live स, no trailing virama) — ल्युब्रिकेन्ट्स = ल्युब्रिकेन्ट +
    # ्स, ग्रासरुट्स. Only the DEAD forms (्स् / स्) were listed, so the fragment
    # guard held the base as a "fragment" of its own plural. Adding ्स makes the
    # plural join read as an inflection, exactly like ्स्.
    "्स",
))


def sound_output(w):
    """True when every output phone of `w` is in the 48-token inventory.

    A base whose engine output is well-formed (no <unk>/error token) is a
    real, pronounceable word rather than a malformed tokenizer remnant.
    """
    try:
        ph = phones(w)
    except Exception:                                        # noqa: BLE001
        return False
    return bool(ph) and all(p in _VALID for p in ph)


def corpus_fragment(w, srt, curated=frozenset()):
    """Return the longer corpus token `w` is a bare fragment of, else None.

    A real loan keeps reappearing glued to native *inflectional* endings
    (बिल्स->बिल्सको, नेशन->नेशनल, मोर्टगेज->मोर्टगेजका) or English plural joins
    (पब्लिकेशन->पब्लिकेशन्स्). A tokenizer FRAGMENT only ever shows up as the
    prefix of a NATIVE word behind a non-inflectional continuation
    (अविभ <- अविभाज्य): the shorter form is not a word at all, so it is an
    anomaly to hold — not a loan to auto-resolve.

    BATCH 18 RELAXATION (owner directive). The guard was over-aggressive: a
    genuine standalone loan was held merely because a suffixed variant existed
    elsewhere in the corpus. The discriminating test is whether the *longer*
    token is simply this word glued to a REAL standalone word — a postposition
    (लगायत, समेत, सहित, मार्फत, भन्दा, मध्ये, स्थित ...) or a native noun. If so,
    `w` is a genuine word inside a compound, NOT a fragment:

        निक्सनलगायत = निक्सन + लगायत   (लगायत IS a Gold word) -> RELEASE निक्सन
        अविभाज्य   = अविभ + ाज्य      ('ाज्य' is not a word)  -> HOLD    अविभ
        बेन्जामिन  = बेन्ज + ामिन      ('ामिन' is not a word)  -> HOLD    बेन्ज
        निक्सन     = निक्स + न          ('न' is not a word)     -> HOLD    निक्स

    Screened over the full 80,580-token corpus (tools/_probe_action2.py): 69
    loan-signature words are currently held; this releases exactly the 16
    loan+postposition compounds and holds every genuine fragment. The rejected
    alternative — "release any word that stands alone with a sound output" —
    would release all 69, including the known Batch-16 artifact अविभ (a loan-
    suffix false positive on the native अविभाज्य), so it is NOT used.

    `curated` must be Gold ∪ lexicon (real-word authority). The sound-output
    check (owner directive) additionally requires the base to phonemize cleanly.
    """
    if _nz.has_foreign_orthography(w):
        return None                       # ॉ/ॅ/क़... is definitive loan evidence
    i = bisect.bisect_left(srt, w)
    exts = []
    for t in srt[i:i + 400]:
        if t == w:
            continue
        if not t.startswith(w):
            break
        exts.append(t[len(w):])
    if not exts:
        return None
    for e in exts:
        if any(e.endswith(x) for x in _NATIVE_EXTENSIONS):
            return None
        if any(e.endswith(x) for x in _nz._ENGLISH_LOAN_ENDINGS):
            return None
        # Batch 18: the continuation is itself a real word -> compound, not
        # fragment. Gate on a clean output so a malformed base still holds.
        if e in curated and sound_output(w):
            return None
    return w + exts[0]


# ---------------------------------------------------------------------------
# classification helpers
# ---------------------------------------------------------------------------
def is_loan(w):
    """The owner's loan definition — a thin delegation to the SINGLE source of
    truth, nspc.core.loan_detector (2026-09-30).

    History. Batch-18 Fix B (owner directive 2026-09-26) had to re-sync this
    predicate by hand against `rules._is_foreign_loan_host` after it silently
    stranded auto-resolvable loans in review (होमल्यान्डस्, which the ENGINE
    already phonemized as a -land loan). Keeping a mirrored copy in sync by
    hand is the latent bug; the list is no longer mirrored here.

    `loan_detector.is_loan_word()` owns the RESOLVER's set — the engine host
    set PLUS the high-specificity English ending lane — and both this resolver
    and `rules._is_foreign_loan_host` import it, so they can no longer drift.
    The 2026-09-30 addition is the ावर (-wer/-ower) marker: पावर, टावर, सावर,
    फ्लावर. Behaviour change vs the old inline list: +ावर only (Gold-neutral;
    measured 0 diffs / 29,910 outputs)."""
    from nspc.core import loan_detector as _ld
    return _ld.is_loan_word(w)


def phones(w):
    return " ".join(phonemize_text(w)[0]["phones"].split()).split()


def w_flip_positions(w, base):
    """Output-phone indices that came from a व the VA cascade set to /b/.

    Returns None when the forced run changes the phone COUNT (cannot align
    safely) — the caller then leaves the word alone.
    """
    orig = _rules._classify_va
    try:
        _rules._classify_va = lambda cps, i, tags=None: "w"
        forced = phones(w)
    finally:
        _rules._classify_va = orig
    if len(forced) != len(base):
        return None
    return [i for i in range(len(base))
            if base[i] == "b" and forced[i] == "w"]


def apply_w_flip(w, base):
    """(target_tokens, flipped_indices)."""
    idx = w_flip_positions(w, base)
    if not idx:
        return base, []
    out = list(base)
    for i in idx:
        out[i] = "w"
    return out, idx


# ---------------------------------------------------------------------------
# guards
# ---------------------------------------------------------------------------
def test_pins():
    """word -> {pinned phone strings} from every test dict literal."""
    pins = {}
    for path in glob.glob(os.path.join(ROOT, "tests", "*.py")):
        try:
            tree = ast.parse(io.open(path, encoding="utf-8").read())
        except Exception:                                    # noqa: BLE001
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            for k, v in zip(node.keys, node.values):
                if not (isinstance(k, ast.Constant)
                        and isinstance(k.value, str)):
                    continue
                if not any("\u0900" <= c <= "\u097f" for c in k.value):
                    continue
                ph = None
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    ph = v.value
                elif (isinstance(v, ast.List) and v.elts
                      and all(isinstance(e, ast.Constant)
                              and isinstance(e.value, str) for e in v.elts)):
                    ph = " ".join(e.value for e in v.elts)
                if ph:
                    pins.setdefault(k.value, set()).add(" ".join(ph.split()))
    return pins


def read_words(path, col=0, gold=False):
    out = set()
    if not os.path.exists(path):
        return out
    with io.open(path, encoding="utf-8-sig", errors="ignore") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) > col:
                out.add(p[col])
    return out


def _rel(p):
    """ROOT-relative path for display, falling back to the absolute path.

    `os.path.relpath` raises ValueError when `p` and ROOT are on different
    Windows drives (e.g. a queue in %TEMP% on C: while the workspace is on D:).
    A display string must never crash the run, so fall back to the raw path.
    """
    try:
        return os.path.relpath(p, ROOT)
    except ValueError:
        return p


def load_queue(paths):
    """Rows (word, generated_phones, category, fix) in FIFO order, deduped."""
    rows, seen = [], set()
    for q in paths:
        p = q if os.path.isabs(q) else os.path.join(ROOT, q)
        if not os.path.exists(p):
            print("skip (missing queue): %s" % _rel(p))
            continue
        n = 0
        with io.open(p, encoding="utf-8") as fh:
            fh.readline()                       # header
            for ln in fh:
                parts = ln.rstrip("\n").split("\t")
                if len(parts) >= 3 and parts[0] and parts[0] not in seen:
                    seen.add(parts[0])
                    rows.append(tuple(parts[:4]) + ("",) * (4 - len(parts[:4])))
                    n += 1
        print("queue %-48s %4d rows" % (_rel(p), n))
    return rows


def va_tail_is_native(w, curated):
    """True when the word's व-tail is a CURATED standalone NON-loan word.

    डिजिटलविरुद्ध -> tail विरुद्ध (Gold, native) -> the व is a native morpheme,
    so the /w/ flip would be wrong; the word is a Tatsama boundary conflict.
    स्मार्टवाच -> tail वाच (not a word) -> a genuine English morpheme.

    `curated` must be Gold ∪ lexicon ONLY. Using the raw corpus over-fires:
    स्मार्टवाचमा's tail "वाचमा" is merely a corpus coincidence (it is
    स्मार्टवाच + मा), which wrongly held a genuine loan.
    """
    i = w.find(VA)
    if i < 0:
        return False
    tail = w[i:]
    if len(tail) < 4:            # too short to be a reliable standalone word
        return False
    if tail not in curated:
        return False
    return not is_loan(tail)


# ---------------------------------------------------------------------------
# gate
# ---------------------------------------------------------------------------
def gold_accuracy():
    import csv as _csv
    rows = list(_csv.DictReader(io.open(GOLD, encoding="utf-8-sig"),
                                delimiter="\t"))
    # Join ALL occurrences, not just the first: a numeral Gold row (२०८३)
    # expands to several words (दुई हजार त्रियासी), and `[0]` would read only
    # the first token. Proven a no-op on every single-word Gold row
    # (2026-10-11, §6 append).
    ok = sum(1 for r in rows
             if " ".join(" ".join(o["phones"].split())
                         for o in phonemize_text(r["word"]))
             == " ".join(r["phones"].split()))
    return ok, len(rows)


def l3_sha():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools",
                                                       "segment_snapshot.py")],
                         capture_output=True, text=True, cwd=ROOT)
    for tok in out.stdout.split():
        if tok.startswith("sha256="):
            return tok.split("=", 1)[1]
    return ""


def bypassed_reading(lx, word):
    """The rule-path (lexicon-bypassed) reading of `word`, or None.

    THE CANONICAL ECHO DEFINITION, kept behaviourally identical to
    tools/cluster_recent_lexicon.py:bypass and
    tools/apply_oov_attemptB.py:bypassed_reading: pop the word's own entry from
    the loaded lexicon, run the rule path, restore the entry in a `finally`.
    Read-only. Returns None on any failure so callers fail OPEN -- a real
    override must never be suppressed just because the bypass could not be
    computed (the two errors are not symmetric).
    """
    s = _nz.canonicalize(word)
    saved = lx._entries.pop(s, None)                       # noqa: SLF001
    try:
        toks, *_ = lx.process(word)
        return " ".join(toks)
    except Exception:                                      # noqa: BLE001
        return None
    finally:
        if saved is not None:
            lx._entries[s] = saved                         # noqa: SLF001


def l2_ok():
    # pytest's scratch MUST live inside the repo. By default it roots its
    # tmp_path factory at %LOCALAPPDATA%\Temp\pytest-of-<user>\, whose bulk
    # delete the sandbox's bulk-delete guard (>50 entries PER TURN) refuses;
    # pytest then exits non-zero and a 100%-green suite is read as L2 FAIL --
    # which needlessly rolls the resolver back and stops the loop.
    # (2026-09-29: this fired on the overnight run at 01:44 on a green suite.)
    #
    # Use a FRESH per-process TMPDIR root -- not a shared one, and not
    # --basetemp:
    #   * --basetemp: pytest rm_rf()s a pre-existing --basetemp at STARTUP, so a
    #     stale dir blocks the gate before a single test runs; it never cleans
    #     up afterwards either.
    #   * a SHARED TMPDIR root: pytest PRUNES old numbered session dirs at
    #     startup, and that prune can exceed 50 entries (seen: 51).
    #   * a FRESH root has nothing to prune, so the guard cannot fire.
    # TMPDIR must be ABSOLUTE and already exist, else tempfile ignores it. Our
    # root is small (~28 entries), so the best-effort rmtree afterwards stays
    # under the guard; it can never fail the gate.
    _root = os.path.join(ROOT, ".pytest_tmp", str(os.getpid()))
    os.makedirs(_root, exist_ok=True)
    _env = dict(os.environ)
    _env["TMPDIR"] = _root
    try:
        out = subprocess.run([sys.executable, "-m", "pytest", "-q"],
                             capture_output=True, text=True, cwd=ROOT, env=_env)
    finally:
        try:
            shutil.rmtree(_root)
        except BaseException:                                # noqa: BLE001
            pass
    # pytest's EXIT CODE is authoritative (xfailed/skipped do not fail).
    return out.returncode == 0, (out.stdout or "")[-400:]


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", action="append", default=None,
                    help="queue file(s) to process; repeatable. "
                         "Default: both live queues.")
    ap.add_argument("--batch", default="oov_auto_loans_%s"
                    % time.strftime("%Y-%m-%d"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-gate", action="store_true")
    ap.add_argument("--no-w-flip", action="store_true",
                    help="disable the loan व->w glide post-processor")
    ap.add_argument("--no-purge", action="store_true",
                    help="do not remove resolved words from the queues")
    args = ap.parse_args()

    queues = args.queue or QUEUES
    rows = load_queue(queues)

    gold = read_words(GOLD, 1)
    lex = read_words(LEX, 0)
    curated = gold | lex
    pins = test_pins()

    corpus = set()
    if os.path.exists(CORPUS):
        with io.open(CORPUS, encoding="utf-8") as fh:
            for ln in fh:
                t = ln.strip()
                if t:
                    corpus.add(t)
    srt = sorted(corpus)

    new, held, flips = [], [], []
    echo_skipped = []
    discards = []
    n_exists = n_gold = n_artifact = 0
    # Loaded lexicon object, needed for the ECHO bypass (pop / process / restore).
    _lx = _lexmod.default()
    # Linguistic-validation traps (owner directive 2026-09-29). The typo-guard
    # and sequence-sanitizer run BEFORE the ECHO-skip; the compound and
    # transliteration traps rewrite the resolved target so the row lands as a
    # genuine OVERRIDE rather than an ECHO.
    _vocab = gold | lex
    _morphemes = _filters.loan_morphemes()
    # `native` = Gold words that are NOT unambiguous loan morphemes. Gold
    # contains loans (बोर्ड, फिल्म, सर्ट), so `gold` wholesale would wrongly
    # block स्मार्ट+बोर्ड; subtracting the curated+stem core keeps the guard
    # pointed at genuine native homographs only.
    _native = gold - _filters.core_morphemes()
    # word -> pinned reading, for trap 5 (E7 option A). A reading-less row
    # (TAG_EXCEPTION stub) must NOT count as pinned, so the trap gets this map
    # rather than the bare `lex` key set.
    _lex_reading = {}
    with io.open(LEX, encoding="utf-8-sig", errors="ignore") as _fh:
        for _ln in _fh:
            if _ln.startswith("#") or not _ln.strip():
                continue
            _p = _ln.rstrip("\n").split("\t")
            if len(_p) >= 2:
                _lex_reading[_p[0]] = _p[1].strip()
    nt_skipped = []

    for w, gen, cat, _fix in rows:
        # --- guard 1: a Gold row can never be overridden from the lexicon ---
        if w in gold:
            n_gold += 1
            continue
        # --- guard 2: keys must be canonical (dead entry + L2 break) ---
        if _nz.canonicalize(w) != w:
            held.append((w, cat, "non-canonical spelling"))
            continue
        if w in lex:
            n_exists += 1
            continue

        # --- trap 5: ण्ट spelling of an already-pinned न्ट word (SKIP) ------
        # Owner ruling 2026-10-01 (E7 option A). Both spellings read /n T/, so
        # an ण्ट candidate is a legitimate spelling of a word whose न्ट twin is
        # already pinned; appending it adds only a duplicate row carrying the
        # WRONG reading (retroflex + a spurious final /a/). A reading-less twin
        # does NOT count -- see the ingest_filters docstring.
        if _filters.retroflex_nt_duplicate(w, _lex_reading):
            nt_skipped.append(w)
            continue

        # --- trap 3: Unicode sequence sanitizer (DISCARD) -------------------
        # Runs before anything else: a structurally impossible sequence has no
        # correct reading to resolve, and must never reach the ECHO-skip.
        _bad = _filters.invalid_sequence(w)
        if _bad:
            discards.append((w, "invalid Devanagari sequence %r" % _bad))
            continue

        # --- trap 6: doubled-र / doubled-anusvara scrape artifact (DISCARD) --
        # Owner ruling 2026-10-02: केन्द्र्र / संग्र्रहालय / बैंंकिङ are
        # misspellings -- discard at source, never pin.
        _dbl = _filters.doubled_artifact(w)
        if _dbl:
            discards.append((w, "doubled-consonant artifact %r" % _dbl))
            continue

        # --- trap 2: strict typo guard (DISCARD) ----------------------------
        _ty = _filters.typo_suspect(w, _vocab)
        if _ty:
            discards.append((w, "typo of %s (%s)" % (_ty[0], _ty[1])))
            continue

        # --- trap 7: stem-schwa contradiction (DISCARD) ---------------------
        # R4, owner ruling 2026-10-03. R3 makes a derived form inherit its
        # PINNED ROOT's schwa, but the ingest loop generates candidates with
        # the rule path -- the same rule that over-deletes. A candidate that
        # drops a schwa its own root keeps is the engine's own error and must
        # not be laundered into the lexicon as "verified". Measured: 25 of 25
        # such disagreements were ECHO rows, 0 human overrides.
        _ss = _filters.stem_schwa_contradiction(w, gen, _lex_reading)
        if _ss:
            discards.append((w, "schwa contradicts pinned root %s (%s)"
                             % (_ss[0], " ".join(_ss[1]))))
            continue

        # --- tokenizer artifacts are anomalies, not loans ---
        cls, why = artifact_class(w)
        if cls == "HARD":
            held.append((w, cat, "tokenizer artifact: %s" % why))
            n_artifact += 1
            continue
        # --- the loan test ---
        if not is_loan(w):
            held.append((w, cat, "not a loan signature (native/anomaly)"))
            continue

        # --- tokenizer fragment: bare prefix of a native word (anomaly) ---
        frag = corpus_fragment(w, srt, curated)
        if frag:
            held.append((w, cat, "tokenizer fragment of %s" % frag))
            n_artifact += 1
            continue

        base = phones(w)
        tgt, idx = (base, [])
        if not args.no_w_flip and VA in w:
            tgt, idx = apply_w_flip(w, base)
            if idx:
                if has_native_conjunct(w):
                    held.append((w, cat, "Tatsama boundary: native conjunct + व"))
                    continue
                if va_tail_is_native(w, curated):
                    held.append((w, cat,
                                 "Tatsama boundary: व-tail is a native word"))
                    continue
                flips.append((w, " ".join(base), " ".join(tgt),
                              ",".join(str(i) for i in idx)))
        # --- guard 3: never write a reading a test pins differently ---
        if w in pins and " ".join(tgt) not in pins[w]:
            held.append((w, cat, "test-pinned %s" % sorted(pins[w])))
            continue

        # --- trap 1 + 4: compound junction schwa / transliteration ----------
        # Both REWRITE the resolved target. The result then differs from the
        # rule path, so the ECHO-skip below does NOT fire and the row lands as
        # a genuine OVERRIDE -- which is the point: it records knowledge the
        # engine's native derivation gets wrong.
        _fixnote = ""
        _cs = _filters.compound_split(w, tgt, phones, _morphemes,
                                      native=_native)
        if _cs:
            tgt = list(_cs[2])
            _fixnote = "compound junction schwa deleted (%s+%s)" % (_cs[0],
                                                                    _cs[1])
        _tf = _filters.translit_fix(w, tgt)
        if _tf:
            tgt = list(_tf)
            _fixnote = (_fixnote + "; " if _fixnote else "") + "ण्ट->nT"

        # --- forward-only ECHO-SKIP ---------------------------------------
        # A genuinely NEW candidate whose resolved reading is EXACTLY what the
        # rule path already produces re-states the engine's own default: it
        # contributes nothing and permanently enlarges the maintenance surface
        # (measured: 81-84 % of recent ingestion; 200 of the 213 loans rows
        # appended on the night of 2026-09-29 were exactly this). Mirrors the
        # skip in tools/apply_oov_attemptB.py.
        # FORWARD-ONLY: `w in lex` was skipped above, so this can never touch an
        # existing row, move a pinned census, or delete load-bearing metadata.
        # Fail-open: bypassed_reading() returns None if it cannot compute.
        if bypassed_reading(_lx, w) == " ".join(tgt):
            echo_skipped.append(w)
            continue

        retain = "TRUE" if tgt and tgt[-1] == "a" else "FALSE"
        note = ("auto-resolve %s: English loan, engine output accepted"
                % args.batch)
        if idx:
            note += (" + loan व->w glide (VA-cascade /b/ -> /w/ at %s)"
                     % ",".join(str(i) for i in idx))
        if _fixnote:
            note += " + " + _fixnote
        new.append("\t".join([w, " ".join(tgt), " ".join(base),
                              "LOANWORD_PRONUNCIATION", "is_loanword",
                              args.batch, "YES", retain, "TOKEN_OVERRIDE",
                              "FULL_PRONUNCIATION", "NATIVE", note]))

    print()
    print("queue rows        : %d" % len(rows))
    print("auto-resolved     : %d   (new lexicon rows)" % len(new))
    print("  ...of which व->w : %d" % len(flips))
    print("held for review   : %d" % len(held))
    print("  ...artifacts    : %d" % n_artifact)
    print("skipped (in lexicon): %d" % n_exists)
    print("skipped (Gold)      : %d" % n_gold)
    print("echo-skipped        : %d   (forward-only: resolved == rule path; "
          "never appended)" % len(echo_skipped))
    for _w in echo_skipped[:20]:
        print("    - %s" % _w)
    print("nt-skipped          : %d   (ण्ट spelling of an already-pinned न्ट "
          "word; never appended)" % len(nt_skipped))
    for _w in nt_skipped[:20]:
        print("    - %s" % _w)
    print("discarded (typo/seq): %d   (routed to audit/zt_discards.tsv)"
          % len(discards))
    # R4 (2026-10-03): the aggregate above lumps every discard together, which
    # is how the E5 blind spot hid a dead guard (a counter that reached no log
    # file read like a passing check). Surface trap 7 on its own line, DERIVED
    # from the discard list so it can never drift out of sync.
    print("schwa-contradicted  : %d   (trap 7: candidate contradicts its pinned "
          "root; never appended)"
          % sum(1 for _w, _why in discards if _why.startswith("schwa contradicts")))
    for _w, _why in discards[:20]:
        print("    - %-18s [%s]" % (_w, _why))

    if flips:
        print("\n--- व->w glide applications (%d) ---" % len(flips))
        for w, b, t, idx in flips:
            print("   %-22s %-30s -> %s" % (w, b, t))

    if args.dry_run:
        print("\n[dry-run] held sample:")
        for w, cat, why in held[:25]:
            print("   %-24s %-28s %s" % (w, cat, why))
        return

    # ---- write -------------------------------------------------------------
    if new:
        bak = LEX + ".pre_%s_%s.bak" % (args.batch, time.strftime("%Y%m%d_%H%M%S"))
        shutil.copy2(LEX, bak)
        with io.open(LEX, "a", encoding="utf-8", newline="\n") as fh:
            for r in new:
                fh.write(r + "\n")
        print("\nbackup            : %s" % os.path.basename(bak))
        print("appended          : %d rows" % len(new))
    else:
        bak = None
        print("\nnothing to write.")

    # audit: the व->w applications
    flip_path = os.path.join(ROOT, "audit", "%s_w_flip.tsv" % args.batch)
    with io.open(flip_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tEngine_Phones\tResolved_Phones\tFlipped_Indices\n")
        for w, b, t, idx in flips:
            fh.write("%s\t%s\t%s\t%s\n" % (w, b, t, idx))
    print("w-flip audit      : %s" % _rel(flip_path))

    # audit: the held rows (feed for the next human matrix)
    held_path = os.path.join(ROOT, "audit", "%s_held_for_review.tsv"
                             % args.batch)
    with io.open(held_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tFlag_Category\tReason\n")
        for w, cat, why in held:
            fh.write("%s\t%s\t%s\n" % (w, cat, why))
    print("held for review   : %s (%d rows)"
          % (_rel(held_path), len(held)))

    # audit: the discards (trap 2 typo guard + trap 3 sequence sanitizer),
    # appended to the pipeline-wide discard log.
    if discards:
        with io.open(os.path.join(ROOT, "audit", "zt_discards.tsv"), "a",
                     encoding="utf-8", newline="\n") as fh:
            for w, why in discards:
                fh.write("%s\t%s\n" % (w, why))
        print("discards logged   : audit/zt_discards.tsv (+%d)" % len(discards))

    def purge_queues():
        if args.no_purge:
            return
        out = subprocess.run([sys.executable, os.path.join(
            ROOT, "tools", "prune_resolved_from_queue.py")],
            capture_output=True, text=True, cwd=ROOT)
        print("\n--- queue purge ---")
        print(out.stdout.strip() or out.stderr.strip())

    # The queue purge runs ONLY after the gate PASSES. Purging first is a bug:
    # on a gate FAIL the lexicon is rolled back but the queue is not, so the
    # just-pruned words (pruned only because the lexicon said "resolved") would
    # be silently lost from the queue.
    if args.no_gate or bak is None:
        if args.no_gate:
            print("\ngate              : SKIPPED (--no-gate)")
        purge_queues()
        return

    # ---- Layer 1-3 gate with automatic Fatal Rollback ----------------------
    ok, total = gold_accuracy()
    l1 = (ok == EXPECTED_GOLD)
    print("\nL1 gold           : %d/%d %s" % (ok, total, "OK" if l1 else "FAIL"))
    sha = l3_sha()
    l3 = (sha == EXPECTED_L3)
    print("L3 snapshot       : %s %s" % (sha[:16], "OK" if l3 else "FAIL"))
    l2, tail = l2_ok()
    print("L2 suite          : %s" % ("OK" if l2 else "FAIL"))
    if not l2 and tail.strip():
        print("   ...%s" % tail.strip().splitlines()[-1])

    if l1 and l2 and l3:
        print("GATE              : PASS — kept.")
        purge_queues()
    else:
        shutil.copy2(bak, LEX)
        print("GATE              : FAIL — Fatal Rollback restored %s"
              % os.path.basename(bak))


if __name__ == "__main__":
    main()
