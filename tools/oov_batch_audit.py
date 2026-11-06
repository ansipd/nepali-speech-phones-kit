# -*- coding: utf-8 -*-
"""
tools/oov_batch_audit.py
========================
Production-readiness OOV batch audit.

Processes raw `D:\\Test` text through the FROZEN G2P engine word-by-word,
silently flags suspicious outputs, and HALTS at the 1,000-word milestone.
Emits ONLY the flagged words to audit/oov_flagged_1000_batch.tsv with columns
Word | Generated_Phones | Flag_Reason | Suggested_Fix.

No resolution is performed here — the human owner supplies verdicts first.

Flag families (aligned with the news-text weakness audit):
  UNHANDLED_LATIN   unknown Roman token -> letter-salad risk (mixed_script T2)
  ACRONYM_OR_SLASH  all-caps run / embedded "/"
  NUMERIC_RANGE     a date/number range or abbreviation
  CONSONANT_CRUSH   >=4 consecutive consonant phonemes
  INTERNAL_SCHWA    host-internal schwa dropped vs the standalone host
  TERMINAL_SCHWA    heavy suffix lost / light suffix kept its terminal schwa
  UNHANDLED_LOAN    loan signature not resolved by the lexicon
  LOAN_PREFIX_CANDIDATE  narrow, evidence-clean अप/लग English-loan shape
"""
import collections
import glob
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from nspc.core import normalize_text as _nt     # noqa: E402
from nspc.core import rules as _rules           # noqa: E402
from nspc.core import lexicon as _lex           # noqa: E402
from nspc.core import inventory as _inv         # noqa: E402
from nspc.core import morphology as _morph      # noqa: E402
from nspc.core import normalize as _nz          # noqa: E402

CORPUS = r"D:\Test"      # overridden from argv in main() (see below)
LIMIT = 5000
OFFSET = 0
OUT = None               # derived in main() from OFFSET + LIMIT
_DANDA = re.compile(r"[।\n\r]+")
_LATIN = re.compile(r"[A-Za-z]")
_DIGIT = re.compile(r"[0-9०-९]")
VOWELS = _inv.VOWELS
CONS = _inv.CONSONANTS

FIX = {
    "UNHANDLED_LATIN": "route unmapped Roman token through the Latin/loan "
                       "channel or whitelist the term",
    "ACRONYM_OR_SLASH": "detect all-caps -> letter-name reading; '/' -> 'or'",
    "NUMERIC_RANGE": "unify range separators / expand abbreviation",
    "CONSONANT_CRUSH": "review coda deletion / epenthesis at the boundary",
    "INTERNAL_SCHWA": "preserve host-internal schwa at the join (F-1)",
    "TERMINAL_SCHWA": "align terminal schwa with the pratyaya class",
    "UNHANDLED_LOAN": "add explicit loan entry / extend loan coda",
    "LOAN_PREFIX_CANDIDATE": "narrow अप/लग English-loan shape: verify by ear, "
                            "then add ONE per-word lexicon row (never a "
                            "systemic loan rule)",
}

# ---------------------------------------------------------------------------
# 2026-11-06 — owner hypothesis: "अप, लग ... might be useful to detect english
# loan". Evaluated over 407,891 tokens of real Nepali text (six D:\Test
# documents + a fresh 600-page news crawl); full census in
# D:\nspc_output\20261106_ap_lag_loan_marker_eval.tsv.
#
#   A BLANKET "अप- / लग- = English loan" rule is UNSAFE:
#     अप- 149 distinct / 1,287 tokens, only 43.4% of tokens are loans;
#         अपराध, अपनाउन, अपमान, अपरिहार्य, अपवाद are Gold-verified NATIVE.
#     लग- 113 distinct / 1,257 tokens, only  7.8% of tokens are loans;
#         लगानी, लगातार, लगाउन, लगभग, लगत, लगाएको are Gold-verified NATIVE.
#   The NARROW cluster version is 100% precise (0 native lookalikes):
#     अप + (ड|ग|ल) : 14 distinct / 416 tokens (update, upgrade, upload, uplift)
#     लग + इ/ई     :  2 distinct /  87 tokens (login, login+virama)
#
# This is a DETECTOR for the (paused) harvest loop, NOT a pronunciation rule.
# By owner doctrine loan material is fixed with a per-word lexicon row; a
# systemic loan rule was implemented, measured and reverted once already.
# ---------------------------------------------------------------------------
_LOAN_PREFIX_AP = "अप"
_LOAN_PREFIX_AP_CLUSTER = frozenset("डगल")
_LOAN_PREFIX_LAG = "लग"
_LOAN_PREFIX_LAG_VOWEL = frozenset("इई")


def is_loan_prefix_candidate(word):
    """True for the two narrow, evidence-clean English-loan prefix shapes.

    Deliberately does NOT match bare अप-/लग-: that would mis-tag hundreds of
    native Nepali words. Only the consonant/vowel cluster that no native word
    in the measured corpus uses is a signal.
    """
    if len(word) > 3 and word.startswith(_LOAN_PREFIX_AP) \
            and word[2] in _LOAN_PREFIX_AP_CLUSTER:
        return True
    if len(word) > 2 and word.startswith(_LOAN_PREFIX_LAG) \
            and word[2] in _LOAN_PREFIX_LAG_VOWEL:
        return True
    return False

# Carry-over flags from earlier batches are intentionally NOT re-emitted here:
# the 1,000-word batch items were resolved (lexicon/rule) or deferred by owner
# ruling, so this batch reports only fresh corpus flags.
CARRY_OVER = []


def crunch(toks):
    run = 0
    for t in toks:
        if t in CONS:
            run += 1
            if run >= 4:
                return True
        else:
            run = 0
    return False


def flags_for(w, lx, cache, gold):
    ph = " ".join(cache(w))
    toks = cache(w)
    fl = []
    # Gold-validated words are never flagged.
    if w in gold:
        return ph, ""
    # 1) Latin / acronym / slash
    if _LATIN.search(w):
        if any(ord(c) - ord('A') < 26 and c.isupper() for c in w) or "/" in w:
            fl.append("ACRONYM_OR_SLASH")
        else:
            fl.append("UNHANDLED_LATIN")
    # 2) numeric range / abbreviation
    if "/" in w or ("-" in w and _DIGIT.search(w)):
        fl.append("NUMERIC_RANGE")
    if re.fullmatch(r"[०-९]+/[०-९]+", w):
        fl.append("NUMERIC_RANGE")
    # 3) consonant crush
    if crunch(toks):
        fl.append("CONSONANT_CRUSH")
    # 4) internal schwa drop vs standalone host: the host's realized form lost
    #    a non-final inherent /a/ when the attachment was added (तुलना -> तुलनाको).
    for p in sorted(_rules._POSTPOS_SET | _rules._COMPOUND_SUFFIXES,
                    key=len, reverse=True):
        if len(p) < len(w) and w.endswith(p):
            host = w[:-len(p)]
            if len(host) >= 2:
                hp = cache(host)
                pp = cache(p)
                if hp and pp and len(toks) > len(pp) \
                        and toks[-len(pp):] == list(pp):
                    base = toks[:len(toks) - len(pp)]
                    if [t for t in hp if t != "a"] == \
                            [t for t in base if t != "a"] \
                            and hp.count("a") > base.count("a"):
                        fl.append("INTERNAL_SCHWA")
            break
    # 5) terminal schwa policy
    pol, suf = _morph.suffix_policy(w)
    fin_v = bool(toks) and toks[-1] in VOWELS
    if pol == "retain" and not fin_v:
        fl.append("TERMINAL_SCHWA")
    elif pol == "delete" and toks and toks[-1] == "a":
        fl.append("TERMINAL_SCHWA")
    # 6) unhandled loan
    if not _LATIN.search(w):
        # auto_tag lives in nspc.core.normalize (_nz), NOT normalize_text.
        # The old _nt.auto_tag(...) call raised AttributeError on every word;
        # the bare `except` swallowed it, so tags was always {} and the
        # `tags.get("foreign")` branch was dead code (loan detection fell back
        # to has_english_loan_ending only). Fixed 2026-09-24.
        try:
            tags = _nz.auto_tag(w)
        except Exception:                                # noqa: BLE001
            tags = {}
        if (tags.get("foreign") or _nz.has_english_loan_ending(w)) \
                and w not in gold and lx.lookup(w) is None:
            fl.append("UNHANDLED_LOAN")
    # 7) narrow English-loan prefix candidate (owner hypothesis 2026-11-06,
    #    measured 100% precise on 407,891 corpus tokens). Only UNVERIFIED
    #    words are flagged: once a word has a governed lexicon row the point
    #    of the flag is spent. This never changes a pronunciation.
    if not _LATIN.search(w) and lx.lookup(w) is None \
            and is_loan_prefix_candidate(w):
        fl.append("LOAN_PREFIX_CANDIDATE")
    # de-dup, stable order
    seen, out = set(), []
    for f in fl:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return ph, ";".join(out)


def main():
    # argv parsing lives HERE, not at import time, so other tools can
    # `from tools.oov_batch_audit import flags_for` without side effects
    # (previously an unrelated flag like --dry-run crashed the import).
    global CORPUS, LIMIT, OFFSET, OUT
    if len(sys.argv) > 1:
        CORPUS = sys.argv[1]
    if len(sys.argv) > 2:
        LIMIT = int(sys.argv[2])
    if len(sys.argv) > 3:
        OFFSET = int(sys.argv[3])
    OUT = os.path.join(ROOT, "audit",
                       "oov_flagged_%d_batch.tsv" % (OFFSET + LIMIT))

    gold = set()
    for ln in io.open(os.path.join(ROOT, "data", "gold", "gold.tsv"),
                      encoding="utf-8"):
        if ln.strip() and not ln.startswith("#"):
            gold.add(ln.split("\t")[1])
    lx = _lex.default()
    cache_mem = {}

    def cache(w):
        if w not in cache_mem:
            cache_mem[w] = list(lx.process(w)[0])
        return cache_mem[w]

    processed = 0          # 1-based ordinal of each word token seen
    flagged = []           # (word, phones, reason) deduped by word
    seen_words = set()
    files = sorted((f for f in glob.glob(os.path.join(CORPUS, "**", "*"),
                                         recursive=True)
                    if os.path.isfile(f) and f.lower().endswith(".txt")),
                   key=os.path.getsize, reverse=True)
    stop = OFFSET + LIMIT
    for f in files:
        if processed >= stop:
            break
        for sent in _DANDA.split(io.open(f, encoding="utf-8",
                                         errors="replace").read()):
            if processed >= stop:
                break
            for t in _nt.tokenize_with_numbers(sent):
                if t["kind"] not in ("devanagari", "latin"):
                    continue
                w = t["surface"]
                processed += 1
                if processed <= OFFSET:
                    continue
                ph, reason = flags_for(w, lx, cache, gold)
                if reason and w not in seen_words:
                    seen_words.add(w)
                    flagged.append((w, ph, reason))
                if processed >= stop:
                    break

    in_batch = processed - OFFSET if processed > OFFSET else 0

    # carry-over flags from the news-text audit
    for w, reason in CARRY_OVER:
        if w in seen_words:
            continue
        seen_words.add(w)
        flagged.append((w, " ".join(cache(w)), reason))

    with io.open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tGenerated_Phones\tFlag_Reason\tSuggested_Fix\n")
        for w, ph, reason in flagged:
            fix = "; ".join(FIX.get(r, "") for r in reason.split(";"))
            fh.write("%s\t%s\t%s\t%s\n" % (w, ph, reason, fix))

    fam = collections.Counter()
    for _, _, r in flagged:
        for x in r.split(";"):
            fam[x] += 1
    print("batch window: words %d..%d (%d processed) | flagged %d distinct"
          % (OFFSET + 1, OFFSET + in_batch, in_batch, len(flagged)))
    print("flag families:", dict(fam))
    print("report:", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
