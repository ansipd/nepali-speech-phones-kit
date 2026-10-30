# -*- coding: utf-8 -*-
"""postgen_audit -- the POST-GENERATION linguistic self-audit layer.

Owner directive 2026-09-30 (TARGETED MICRO-CRAWL & AUTONOMOUS SELF-AUDIT).

WHY THIS EXISTS
---------------
The four ingest traps (`tools/ingest_filters.py`) run BEFORE the ECHO-skip and
catch *systemic* consistency problems plus two structural families (impossible
Devanagari sequences, adjacent transpositions, English junction schwa, ण्ट
transliteration).  Passing them -- and even passing the L1/L3 mathematical
gates -- is NOT evidence that a generated phonetic string is phonetically
correct.  The engine happily phonemizes anything, and L1/L3 only measure Gold
and the pinned test set.

This layer audits the GENERATED PHONES of an OOV candidate against three
phonetic realities the engine established on 2026-09-30 (the owner IPA review):

  A. ASPIRATED BOUNDARY -- **PASSIVE METRIC, NOT A VIOLATION** (owner ruling
     2026-09-30).  An earlier revision of this layer treated "aspirated
     host-final + suffix with no intervening schwa" as a defect.  That is
     phonetically WRONG for standard Nepali: लाख / लेख / वैशाख delete the
     terminal schwa in BOTH the standalone and the agglutinated form, and the
     engine's native drop rule was deriving them correctly.  You cannot
     mathematically flag every aspirated boundary -- a blanket "aspirates need a
     release" rule contradicts native pronunciation.  Check A is therefore
     DOWNGRADED: `aspirated_boundary()` still reports the shape for visibility,
     but it is recorded as a PASSIVE metric (`metrics["A"]`) and NEVER
     quarantines.  Schwa retention is dictated solely by the Gold-derived C5b
     class (`u5_reference._C5B_RETAIN`) -- not by a blanket rule.

  B. HYBRID COMPOUND LEAK
     A known English stem appended with a native suffix (e.g. X + सम्बन्धी ->
     `... s a m b a n dh i`) must join with NO junction schwa.  If the reading
     is exactly `phones(host) + ['a'] + phones(suffix)` the compound split
     FAILED and a spurious epenthetic schwa leaked in -- the `सर्भेयरसम्बन्धी`
     defect, in the opposite direction.

  C. ई/इ CONSISTENCY
     The independent-vowel boundary rule restored on 2026-09-30 (भई -> b h a i,
     Gold नभई -> n a bh a i) requires an independent ई/इ after a consonant to
     retain the preceding inherent /a/.  A native derivation that emits the
     consonant directly followed by /i/ has collapsed the rule.

The module is READ-ONLY: it returns verdicts.  The caller decides what to
write and where.  A verdict of None == CLEAN.

The second half of the module is the SECONDARY TYPO SWEEP (directive point 3):
a Damerau-Levenshtein distance-1 check of the batch against Gold, with a
native-inflection carve-out so a legitimately inflected form is not mistaken
for a typo.
"""
import functools
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from nspc.core import rules as R                       # noqa: E402
from nspc.core import normalize as nz                  # noqa: E402
from nspc.core.text import phonemize_text              # noqa: E402

# --- engine vocabularies ---------------------------------------------------
VOWELS = frozenset(("a", "a:", "i", "u", "e", "o"))
# the eight aspirated consonants in the engine's token inventory
ASPIRATES = frozenset(("kh", "gh", "ch", "jh", "th", "dh", "ph", "bh"))

# Devanagari independent vowels इ ई (and उ ऊ -- the sibling the same rule
# restored).  Only इ/ई are audited here per the directive; the set is named so
# the sibling can be switched on deliberately.
INDEP_II = frozenset((u"\u0907", u"\u0908"))           # इ ई
# Devanagari consonants क..ह (the inherent-/a/ carriers)
CONSONANTS = frozenset(chr(c) for c in range(0x0915, 0x093A))
# the aspirated consonant CHARACTERS ख घ छ झ ठ ढ थ ध फ भ (mirrors u5._ASPIRATED)
ASPIRATE_CHARS = frozenset((u"\u0916", u"\u0918", u"\u091b", u"\u091d", u"\u0920",
                            u"\u0922", u"\u0925", u"\u0927", u"\u092b", u"\u092d"))
# independent vowels अ..औ -- >=2 of them marks a letter-name/acronym sequence
INDEP_VOWELS = frozenset(chr(c) for c in range(0x0905, 0x0915))

# productive native endings that make a 1-edit difference an INFLECTION rather
# than a typo (the typo sweep's carve-out).  The engine's own suffix registries
# plus the single final matras that build the instrumental (-ा) and the
# feminine/adjectival (-ी, -े, -ो).
_FINAL_MATRAS = (u"\u093e", u"\u093f", u"\u0940", u"\u0941", u"\u0942",
                 u"\u0947", u"\u0948", u"\u094b", u"\u094c")


@functools.lru_cache(maxsize=None)
def suffix_set():
    """The engine's postpositions + compound suffixes (the join registry)."""
    return frozenset(set(R._POSTPOSITIONS) | set(R._COMPOUND_SUFFIXES))


@functools.lru_cache(maxsize=None)
def phones_of(word):
    """Token list for `word` via the single public pipeline.

    NOTE: `phonemize_text(w)[0]["phones"]` is a SPACE-JOINED STRING, not a list
    (the record's `phones` key is the rendered reading).  `.split()` is the
    documented accessor -- see the skill's Layer-1 check.  Iterating the string
    directly yields characters, which silently breaks every token comparison.
    """
    if not word:
        return []
    try:
        recs = phonemize_text(word)
        return [p for r in recs for p in str(r.get("phones", "")).split()]
    except Exception:                                   # noqa: BLE001
        return []


def _longest_suffix(word, suffixes):
    """The longest registered suffix `word` ends with (host non-empty), else None."""
    best = None
    for s in suffixes:
        if len(s) < len(word) and word.endswith(s):
            if best is None or len(s) > len(best):
                best = s
    return best


# ---------------------------------------------------------------------------
# CHECK A -- aspirated boundary violation
# ---------------------------------------------------------------------------

def _final_consonant_char(word):
    """The last consonant CHARACTER of `word` (the host's coda), else None."""
    for ch in reversed(word):
        if ch in CONSONANTS:
            return ch
        if ch in INDEP_VOWELS or ch in _FINAL_MATRAS or ch in (u"\u0902", u"\u0903",
                                                              u"\u094d"):
            continue
        return None
    return None


def _consonant_bases(word):
    """Count of consonant characters (the C5b 'consonant bases' metric)."""
    return sum(1 for ch in word if ch in CONSONANTS)


def aspirated_boundary(word, phones=None, suffixes=None, vocab=None):
    """PASSIVE diagnostic -- return a reason string when an aspirated host-final
    consonant joined a suffix with no intervening schwa, else None.

    **This is NOT a violation check** (owner ruling 2026-09-30).  The directive's
    literal rule fires on ~56 of 23k OOV words, and the owner has REJECTED every
    one of them: standard Nepali deletes the terminal schwa for लाख / लेख /
    वैशाख in both the standalone and the agglutinated form, so the engine's
    native drop rule is CORRECT and `_C5B_RETAIN` must NOT be extended with these
    words.  The blanket assumption "an aspirated consonant needs a schwa release"
    is phonetically wrong for standard Nepali.

    Kept only as a PASSIVE metric: it reports the shape so the count stays
    visible, but the verdict is logged and NEVER enforced.  Schwa-retention
    exceptions come from the Gold-derived C5b class alone.  Do NOT wire this
    back into a quarantine path.
    """
    if suffixes is None:
        suffixes = suffix_set()
    suf = _longest_suffix(word, suffixes)
    if not suf:
        return None
    host = word[:-len(suf)]
    if len(host) < 2 or host.endswith(u"\u094d"):
        return None          # a bare/dead fragment (फ् in फ्लाई) is not a host
    if vocab is not None and host not in vocab:
        return None
    if _consonant_bases(host) > 3:
        return None
    if _is_loan(host):
        return None
    ph, ps = phones_of(host), phones_of(suf)
    if not ph or not ps or ph[-1] not in ASPIRATES:
        return None
    if phones is None:
        phones = phones_of(word)
    # the DROP reading: host phones glued straight onto the suffix phones
    if list(phones) == list(ph) + list(ps):
        return ("aspirated host-final %r + %r realised with no intervening "
                "schwa (short C5b-class host, %d consonant bases) -- "
                "candidate class omission"
                % (ph[-1], suf, _consonant_bases(host)))
    return None


# ---------------------------------------------------------------------------
# CHECK B -- hybrid compound leak
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _loan_set():
    """The loan-morpheme inventory, computed ONCE.

    `ingest_filters.loan_morphemes()` re-reads the 9,000-row lexicon on every
    call, so caching it here is what makes a corpus-wide sweep tractable
    (uncached: ~6 min and still running on 23k words).
    """
    try:
        from tools.ingest_filters import loan_morphemes
        return frozenset(loan_morphemes())
    except Exception:                                   # noqa: BLE001
        return frozenset()


@functools.lru_cache(maxsize=None)
def _is_loan(word):
    if not word:
        return False
    try:
        if nz.is_loanword_signature(word) or nz.has_english_loan_ending(word):
            return True
    except Exception:                                   # noqa: BLE001
        pass
    return word in _loan_set()


def hybrid_compound_leak(word, phones=None, suffixes=None, loan_fn=None):
    """Return a reason string when a loan host + native suffix kept a junction
    schwa (the compound split failed), else None."""
    if suffixes is None:
        suffixes = suffix_set()
    if loan_fn is None:
        loan_fn = _is_loan
    suf = _longest_suffix(word, suffixes)
    if not suf:
        return None
    host = word[:-len(suf)]
    if not host or not loan_fn(host):
        return None
    ph, ps = phones_of(host), phones_of(suf)
    if not ph or not ps:
        return None
    if phones is None:
        phones = phones_of(word)
    # the KEEP reading: host phones + one epenthetic schwa + suffix phones
    if list(phones) == list(ph) + ["a"] + list(ps):
        return ("loan host %r + %r retained a junction schwa (compound split "
                "failed)" % (host, suf))
    return None


# ---------------------------------------------------------------------------
# CHECK C -- ई/इ consistency
# ---------------------------------------------------------------------------
# English loan PREFIXES that legitimately DROP their final schwa before an
# independent इ/ई (owner ruling 2026-10-02).  सबइन्जिनियर = सब (English "sub")
# + इन्जिनियर: the owner's ruling is that the CORRECT reading is
# `s a b i n j i n i y a r` -- the ब's inherent /a/ is dropped at the loan
# junction.  Check-C's boundary-retention rule is a NATIVE derivation rule
# (भई -> bh a i, Gold नभई -> n a bh a i); a loan junction is not a native
# derivation, so the rule does not apply and firing on it is a FALSE POSITIVE.
#
# CURATED, not inferred: the owner declined a systemic loan-junction rule
# (a rule around the independent-इ boundary risks native-phonology
# regressions), so this is an explicit per-prefix exemption -- extend it ONLY
# with native confirmation, exactly like u5_reference._C5B_RETAIN.
#
# 2026-10-03 (owner ruling): वेस्ट added.  वेस्टइन्डिज = वेस्ट (English "west")
# + इन्डिज -- the ट's inherent /a/ drops at the loan junction exactly as सब's ब
# does, so the four derived forms (वेस्टइन्डिजले / का / माथि / विरुद्धको) were
# FALSE POSITIVES in the 16:20 sweep.  Same shape, same ruling class as सब.
_LOAN_JUNCTION_PREFIXES = frozenset((
    u"\u0938\u092c",      # सब (English "sub")
    u"\u0935\u0947\u0938\u094d\u091f",   # वेस्ट (English "west")
))

# English loan SECOND ELEMENTS that legitimately DROP the host-final schwa
# before the element's own initial independent इ (owner ruling 2026-10-02,
# X-इन्जिनियर family).  सिभिलइन्जिनियर = सिभिल + इन्जिनियर ("civil engineer"):
# the ल's inherent /a/ drops at the loan junction, so Check-C must not fire.
#
# SINGLE SOURCE OF TRUTH: imported from rules._LOAN_COMPOUND_ELEMENTS -- the
# very set the engine unions into _COMPOUND_SUFFIXES to PRODUCE the drop.  The
# audit therefore exempts exactly what the engine deliberately changed, never a
# blanket silence.  If the import is unavailable the exemption degrades to
# empty (Check-C keeps firing -- fail-LOUD, never fail-silent).
try:                                                     # pragma: no cover
    from nspc.core.rules import _LOAN_COMPOUND_ELEMENTS as _LOAN_JUNCTION_SUFFIXES
except Exception:                                        # noqa: BLE001
    _LOAN_JUNCTION_SUFFIXES = frozenset()


def _is_loan_junction(word, i):
    """True when the independent vowel at ``word[i]`` sits at a curated English
    LOAN junction -- either directly after a loan PREFIX (सब|इन्जिनियर) or at
    the start of a curated loan SECOND ELEMENT (सिभिल|इन्जिनियर).  In both
    cases the host-final /a/ legitimately drops, so the NATIVE
    boundary-retention rule does not apply."""
    for p in _LOAN_JUNCTION_PREFIXES:
        if i == len(p) and word.startswith(p):
            return True
    for s in _LOAN_JUNCTION_SUFFIXES:
        if word[i:].startswith(s) and i > 0:
            return True
    return False


def _vowel_base(tok):
    """Strip length (``:``) and nasalisation (``~``) so ``i:``/``i~``/``i`` and
    ``a:~``/``a:``/``a`` all compare equal.

    Without this, ``भइँदैन`` (phones ``bh a i~ …``) was a FALSE POSITIVE: the
    retained /a/ IS present, but the following token is ``i~`` not ``i``, so the
    literal bigram test missed it (found 2026-09-30 in the loop's cycle-1 sweep).
    """
    return tok.rstrip(":~")


def _has_ai(phones):
    for i in range(len(phones) - 1):
        if (_vowel_base(phones[i]) == "a"
                and _vowel_base(phones[i + 1]) == "i"):
            return True
    return False


def ee_consistency(word, phones=None):
    """Return a reason string when an independent ई/इ after a consonant did NOT
    retain the preceding inherent /a/, else None.

    An acronym / letter-name sequence (एसएमई = S-M-E) is skipped: its
    independent vowels are letter names read directly, not native derivations,
    so the boundary-retention rule does not apply.  Two or more independent
    vowels mark that shape.

    A LOAN JUNCTION is skipped too (owner ruling 2026-10-02): an independent
    इ/ई directly after a curated English loan prefix (सब = "sub") legitimately
    drops the preceding inherent /a/ -- सबइन्जिनियर reads `s a b i n j i n i y a r`.
    The rule is a NATIVE derivation rule; see _LOAN_JUNCTION_PREFIXES.
    """
    n_indep = sum(1 for ch in word if ch in INDEP_VOWELS)
    if n_indep >= 2:
        return None
    for i, ch in enumerate(word):
        if ch in INDEP_II and i > 0 and word[i - 1] in CONSONANTS:
            if _is_loan_junction(word, i):
                return None
            if phones is None:
                phones = phones_of(word)
            if not _has_ai(phones):
                return ("independent %s after %r but the reading has no "
                        "retained /a/ before /i/ (boundary collapsed)"
                        % (ch, word[i - 1]))
            return None
    return None


# ---------------------------------------------------------------------------
# the combined verdict
# ---------------------------------------------------------------------------

def audit(word, phones=None, suffixes=None, loan_fn=None, vocab=None,
          metrics=None):
    """(verdict, reason) where verdict is 'B'/'C' or None (CLEAN).

    CHECK A IS PASSIVE (owner ruling 2026-09-30): an aspirated-boundary hit is
    NOT a violation, so it never appears as a verdict.  When `metrics` (a dict)
    is supplied the A diagnostic is recorded under ``metrics["A"]`` for passive
    logging only.  B (hybrid compound leak) and C (ई/इ collapse) still
    quarantine.
    """
    if phones is None:
        phones = phones_of(word)
    if suffixes is None:
        suffixes = suffix_set()
    r = aspirated_boundary(word, phones, suffixes, vocab)
    if r and metrics is not None:
        metrics["A"] = r
    r = hybrid_compound_leak(word, phones, suffixes, loan_fn)
    if r:
        return "B", r
    r = ee_consistency(word, phones)
    if r:
        return "C", r
    return None, None


# ---------------------------------------------------------------------------
# SECONDARY TYPO SWEEP -- Damerau-Levenshtein distance 1 vs Gold
# ---------------------------------------------------------------------------

def load_gold(path=None):
    if path is None:
        path = os.path.join(ROOT, "data", "gold", "gold.tsv")
    g = set()
    with io.open(path, encoding="utf-8-sig") as fh:
        for i, ln in enumerate(fh):
            if i == 0 or ln.startswith("#") or not ln.strip():
                continue          # gold.tsv has a BARE (non-#) header row
            p = ln.rstrip("\n").split("\t")
            if len(p) > 1 and p[1].strip():
                g.add(p[1].strip())
    return g


def _char_class(c):
    o = ord(c)
    if 0x0915 <= o <= 0x0939:
        return "C"                       # consonant क..ह
    if 0x093E <= o <= 0x094C:
        return "M"                       # dependent vowel sign (matra)
    if 0x0905 <= o <= 0x0914:
        return "V"                       # independent vowel
    if c in (u"\u0902", u"\u0903"):
        return "S"                       # anusvara / visarga
    if c == u"\u094d":
        return "C"                       # virama behaves with consonants
    return "O"


def _lev1(a, b):
    """True when the Damerau-Levenshtein distance between a and b is exactly 1
    (one substitution, insertion, deletion, or adjacent transposition).

    A SUBSTITUTION must be same-character-class (consonant<->consonant,
    matra<->matra, independent-vowel<->independent-vowel).  A consonant<->vowel
    swap is not a plausible keystroke slip and is the false-positive class the
    raw distance-1 test admits -- e.g. तबुक vs Gold ईबुक is त(C)<->ई(V), not a
    typo.  Precision over recall: a false positive silently drops a real word.
    """
    if a == b:
        return False
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diff = [i for i in range(la) if a[i] != b[i]]
        if len(diff) == 1:
            return _char_class(a[diff[0]]) == _char_class(b[diff[0]])
        if (len(diff) == 2 and diff[1] == diff[0] + 1
                and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]):
            return True                        # adjacent transposition
        return False
    # length differs by exactly one: the shorter must be the longer minus one
    # char, AND that char must sit at a MEDIAL position.  An initial or final
    # single-character edit is prefix/suffix morphology (तबुक vs Gold बुक is an
    # inserted त, and तबुक/तबुकमा/तबुकबाट in the corpus show it is a real stem,
    # not a typo); a medial edit is the genuine slip (कार्यकारी -> कर्यकारी).
    short, long_ = (a, b) if la < lb else (b, a)
    i = 0
    while i < len(short) and short[i] == long_[i]:
        i += 1
    if short[i:] != long_[i + 1:]:
        return False
    return 0 < i < len(long_) - 1


def _inflected_forms(word, gold, endings):
    """True when `word` is a Gold word plus a productive native ending (so a
    1-edit difference is morphology, not a typo)."""
    for e in endings:
        if len(e) < len(word) and word.endswith(e) and word[:-len(e)] in gold:
            return True
    return False


def typo_sweep(word, gold, suffixes=None, endings=None):
    """Return (gold_word, edit_kind) when `word` is a 1-edit typo of a Gold word
    with no recognized native inflection, else None."""
    if not word or word in gold:
        return None
    if suffixes is None:
        suffixes = suffix_set()
    if endings is None:
        endings = tuple(suffixes) + _FINAL_MATRAS
    if _inflected_forms(word, gold, endings):
        return None
    for g in gold:
        if abs(len(g) - len(word)) > 1:
            continue
        if _lev1(word, g):
            return g, ("substitution" if len(g) == len(word) else "indel")
    return None


# ---------------------------------------------------------------------------
# full-chain evaluation: 4 ingest traps -> A/B/C audit -> secondary typo sweep
# ---------------------------------------------------------------------------

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def load_lexicon_words():
    """The stored lexicon word -> phones map (raw keys, verbatim)."""
    stored = {}
    with io.open(LEX, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0].strip():
                stored[p[0].strip()] = p[1].split()
    return stored


def evaluate(word, gold, stored, vocab, morphemes, native, suffixes,
             passive=None):
    """Run the full chain on one candidate.

    Returns (status, detail, target_phones) with status one of
    CLEAN / DISCARD_SEQ / DISCARD_TYPO / QUARANTINE / DISCARD_LEV.

    `passive`, when a list, collects (word, reason) for the PASSIVE check-A
    diagnostic -- logged for visibility, never a quarantine (owner ruling
    2026-09-30).
    """
    from tools import ingest_filters as F

    def ph_fn(w):
        return stored.get(w) or phones_of(w)

    ph = ph_fn(word)
    if not ph:
        return "DISCARD_SEQ", "engine produced no reading", None

    # trap 3 -- structurally impossible Devanagari sequence
    seq = F.invalid_sequence(word)
    if seq:
        return "DISCARD_SEQ", "structurally impossible sequence %r" % seq, None

    # trap 6 -- doubled-र / doubled-anusvara scrape artifact (owner ruling
    # 2026-10-02): केन्द्र्र / संग्र्रहालय / बैंंकिङ are misspellings.
    dbl = F.doubled_artifact(word)
    if dbl:
        return "DISCARD_SEQ", "doubled-consonant artifact %r" % dbl, None

    # trap 2 -- conservative transposition typo of a vocabulary word
    t = F.typo_suspect(word, vocab)
    if t:
        return "DISCARD_TYPO", "transposed adjacent chars of %s" % t[0], None

    # traps 1 & 4 -- REWRITE the target reading
    cur, notes = list(ph), []
    cs = F.compound_split(word, cur, ph_fn, morphemes, native=native)
    if cs:
        cur = list(cs[2])
        notes.append("compound_split(%s+%s)" % (cs[0], cs[1]))
    tf = F.translit_fix(word, cur)
    if tf:
        cur = list(tf)
        notes.append("translit_fix(ण्ट->nT)")

    # --- the POST-GENERATION self-audit runs on the FINAL target -----------
    # Check A is PASSIVE (owner ruling 2026-09-30): an aspirated-boundary hit is
    # logged for visibility but NEVER quarantines.  Only B and C enforce.
    metrics = {}
    v, why = audit(word, cur, suffixes, vocab=vocab, metrics=metrics)
    if v:
        return "QUARANTINE", "check %s: %s" % (v, why), None
    if metrics.get("A") and passive is not None:
        passive.append((word, metrics["A"]))

    # --- secondary typo sweep (Damerau-Levenshtein 1 vs Gold) -------------
    ts = typo_sweep(word, gold, suffixes)
    if ts:
        return "DISCARD_LEV", "1-edit (%s) from Gold %s" % (ts[1], ts[0]), None

    return "CLEAN", "; ".join(notes), cur


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _read_batch(path):
    rows = []
    with io.open(path, encoding="utf-8") as fh:
        for i, ln in enumerate(fh):
            if i == 0 and ln.startswith("Word\t"):
                continue
            if not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if p and p[0].strip():
                rows.append((p[0].strip(), p[1].strip() if len(p) > 1 else "",
                             p[2].strip() if len(p) > 2 else ""))
    return rows


def main():
    import argparse
    ap = argparse.ArgumentParser(description="post-generation OOV self-audit")
    ap.add_argument("--batch", help="flagged batch TSV (Word/Phones/Category)")
    ap.add_argument("--quarantine", help="output: B/C quarantine TSV "
                                         "(check A is passive, logged only)")
    ap.add_argument("--discards", help="output: typo/sequence discard TSV")
    ap.add_argument("--clean", help="output: pristine Word<TAB>Target_Phones")
    ap.add_argument("--sweep-corpus", help="instead: audit every OOV word of "
                                           "this corpus file (read-only sweep)")
    ap.add_argument("--sweep-out", help="output: corpus sweep TSV")
    args = ap.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    gold = load_gold()
    stored = load_lexicon_words()
    vocab = gold | set(stored)
    suffixes = suffix_set()

    if args.sweep_corpus:
        from tools.ingest_filters import loan_morphemes, core_morphemes
        morphemes, native = loan_morphemes(), gold - core_morphemes()
        words = []
        with io.open(args.sweep_corpus, encoding="utf-8") as fh:
            for ln in fh:
                w = ln.strip()
                if w and w not in vocab:
                    words.append(w)
        print("corpus OOV words : %d" % len(words))
        vocab = vocab | set(words)
        hits, passive = [], []
        for w in words:
            metrics = {}
            v, why = audit(w, phones_of(w), suffixes, vocab=vocab,
                           metrics=metrics)
            if metrics.get("A"):
                passive.append((w, " ".join(phones_of(w)),
                                "A(passive)", metrics["A"]))
            if v:
                hits.append((w, " ".join(phones_of(w)), v, why))
        with io.open(args.sweep_out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("Word\tGenerated_Phones\tCheck\tReason\n")
            for row in passive + hits:
                fh.write("%s\t%s\t%s\t%s\n" % row)
        print("audit violations : %d  (enforced: B/C only)" % len(hits))
        for v in ("B", "C"):
            n = sum(1 for x in hits if x[2] == v)
            print("   check %s         : %d" % (v, n))
        print("passive check A  : %d  (logged only, NOT a violation; C5b "
              "retention comes from Gold)" % len(passive))
        print("wrote: %s" % args.sweep_out)
        return 0

    from tools.ingest_filters import loan_morphemes, core_morphemes
    morphemes, native = loan_morphemes(), gold - core_morphemes()
    rows = _read_batch(args.batch)
    print("batch rows : %d" % len(rows))
    print("Gold words : %d" % len(gold))

    quar, disc, clean, notes = [], [], [], []
    passive = []
    for w, ph, cat in rows:
        status, detail, target = evaluate(w, gold, stored, vocab,
                                          morphemes, native, suffixes,
                                          passive)
        if status == "QUARANTINE":
            quar.append((w, " ".join(phones_of(w)), detail.split(":", 1)[0]
                         .replace("check ", ""), detail))
        elif status.startswith("DISCARD"):
            disc.append((w, status, detail))
        else:
            clean.append((w, " ".join(target), cat))
            if detail:
                notes.append((w, detail))

    with io.open(args.quarantine, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tGenerated_Phones\tCheck\tReason\n")
        for w, ph, v, why in quar:
            fh.write("%s\t%s\t%s\t%s\n" % (w, ph, v, why))
    with io.open(args.discards, "w", encoding="utf-8", newline="\n") as fh:
        for w, st, detail in disc:
            fh.write("%s\t%s\n" % (w, detail))
    with io.open(args.clean, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tTarget_Phones\n")
        for w, ph, _c in clean:
            fh.write("%s\t%s\n" % (w, ph))

    print()
    print("quarantined (B/C)   : %d" % len(quar))
    for v in ("B", "C"):
        n = sum(1 for x in quar if x[2] == v)
        if n:
            print("   check %s            : %d" % (v, n))
    print("passive check A     : %d  (logged only, NOT a violation)"
          % len(passive))
    print("discarded (trap/typo): %d" % len(disc))
    for st in ("DISCARD_SEQ", "DISCARD_TYPO", "DISCARD_LEV"):
        n = sum(1 for x in disc if x[1] == st)
        if n:
            print("   %-18s: %d" % (st, n))
    print("clean (pristine)    : %d" % len(clean))
    if notes:
        print("trap rewrites       : %d" % len(notes))
        for w, d in notes:
            print("   %-20s %s" % (w, d))
    print()
    print("wrote: %s" % args.quarantine)
    print("wrote: %s" % args.discards)
    print("wrote: %s" % args.clean)
    return 0


if __name__ == "__main__":
    sys.exit(main())
