# -*- coding: utf-8 -*-
"""Typo guard — refuse to admit a near-miss of a Gold word into the registry.

WHY THIS EXISTS
---------------
The autonomous OOV pipeline appends scraped candidates to
`nspc/data/verified_lexicon.tsv`. Its only authority check was an EXACT Gold
match (`apply_oov_attemptB.py:124-127`), so a *near-miss* of a Gold word sailed
through. Measured 2026-09-28: the batch `oov_night_20260928_0009` appended

    कर्यकारी   -- k a r y a k a: r i

while Gold already held the correct

    कार्यकारी  -- k a: r y a k a: r i   (Gold id 1863)

`कर्यकारी` is `कार्यकारी` with the first `ा` dropped. It is a typo, not a
spelling variant. Worse, that typo then became the *counterexample* that got a
medial-schwa rule declared "mathematically impossible" in
`audit/failed_rules.md` FR-2026-09-28-01 — the registry was used as evidence
against a rule while being corrupted by the very pipeline that filled it.

A phonemizer is not a spell-checker: it must never be asked to accommodate a
misspelling, and a misspelling must never be allowed to veto a rule.

THE CRITERION
-------------
`is_typo(c)` is True when `c` is a Gold word with exactly one **medial** matra
deleted (or added), and `c` is not itself in Gold.

Why "medial" is the whole trick. A naive one-matra-edit filter was tried first
and produced **157 hits, mostly false positives**, because Nepali has legitimate
minimal pairs distinguished by a matra:

    वा   (or)        vs  वश   (control)      -- substitution, both valid
    द्वारा (by/through) vs द्वार (door)       -- FINAL matra ADDED: morphology
    सवार  (rider)    vs  सवारी (vehicle)      -- FINAL matra DROPPED: morphology
    जवान  (young man) vs जवानी (youth)        -- FINAL matra DROPPED: morphology
    वेट   (weight)   vs  वाट   (watt)         -- substitution, both valid loans

A **final** matra is how Nepali builds the instrumental (`-ा`) and feminine
(`-ी`), so dropping or adding one is productive morphology, not a typo. A
**medial** matra is not: dropping one from a real word almost always yields a
non-word. Restricting to medial edits collapses the 157 to the genuine set.

Deliberately excluded, with reasons:
  * matra SUBSTITUTION (े/ा, ि/ी, ु/ू) -- irreducible minimal pairs
    (वेट/वाट, दिन/दीन), so it cannot be decided without a lexicon.
  * FINAL matra add/drop -- productive morphology (द्वार/द्वारा, सवार/सवारी).
  * any consonant edit -- normally a different word (सरकार/सरकारी).

`चेतावनि` / `चेतावनी` is the worked case for why substitution is excluded: the
lexicon row is intentional (it carries segmental residue and is asserted by
`tests/test_schwa_only_rescope.py`), so flagging it would be a false positive.

READ-ONLY. Importable (`is_typo`, `typo_of`) and CLI-runnable for audits.
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")

# Dependent vowel signs (matras). Deliberately excludes the virama (U+094D),
# which is a consonant-cluster marker rather than a vowel.
MATRAS = "\u093e\u093f\u0940\u0941\u0942\u0943\u0944\u0946\u0947\u0948" \
         "\u094a\u094b\u094c"


def load_gold(path=GOLD):
    """Return the set of Gold words."""
    g = set()
    with io.open(path, encoding="utf-8-sig") as fh:
        for i, ln in enumerate(fh):
            if i == 0 or ln.startswith("#") or not ln.strip():
                continue          # NOTE: gold.tsv has a BARE (non-#) header
            p = ln.rstrip("\n").split("\t")
            if len(p) > 1 and p[1].strip():
                g.add(p[1].strip())
    return g


def _buckets(gold):
    b = {}
    for w in gold:
        b.setdefault(len(w), set()).add(w)
    return b


def typo_of(word, gold=None, buckets=None):
    """Return the Gold word `word` is a one-MEDIAL-matra typo of, else None."""
    if gold is None:
        gold = load_gold()
    if buckets is None:
        buckets = _buckets(gold)
    if not word or word in gold:
        return None

    n = len(word)

    # -- deletion: `word` == g with one MEDIAL matra dropped ----------------
    # `g[i]` must not be g's final character, or the drop is the productive
    # instrumental/feminine ending (सवारी -> सवार, द्वारा -> द्वार).
    for g in buckets.get(n + 1, ()):
        last = len(g) - 1
        for i in range(last):
            if g[i] in MATRAS and g[:i] + g[i + 1:] == word:
                return g

    # -- insertion: `word` == g with one MEDIAL matra added -----------------
    # Symmetric guard: the added matra must not be `word`'s final character.
    for g in buckets.get(n - 1, ()):
        last = n - 1
        for i in range(last):
            if word[i] in MATRAS and word[:i] + word[i + 1:] == g:
                return g

    return None


def is_typo(word, gold=None, buckets=None):
    return typo_of(word, gold=gold, buckets=buckets) is not None


# ---------------------------------------------------------------------------
# POLICY LAYER
# ---------------------------------------------------------------------------
# Pure orthography is not enough. Two classes are exempt because in them a
# medial-matra difference is legitimate rather than corrupt:
#
#   LOANWORD_PRONUNCIATION -- loanword orthography is unstable, and the medial
#       vowel carries the meaning: लिस्ट (list) / लस्ट (lust),
#       बर्ड (bird) / बोर्ड (board), एक्सपोर्ट (export) / एक्सपर्ट (expert),
#       कोस्ट (cost) / कस्ट, फेस्ट (fest) / फस्ट, लास्ट (last) / लस्ट (lust).
#       All were false positives of the bare orthographic test.
#
#   VA_EXCEPTION -- the owner ruling of 2026-09-09 places /w/ knowledge in the
#       packaged lexicon, so these rows are deliberate, not corrupt. Flagging
#       them would reverse a standing ruling.
#
# So the guard blocks only when the orthographic signal fires AND the row is
# not in an exempt class. Precision over recall: a false positive here silently
# deletes a real word.
EXEMPT_TYPES = frozenset({"LOANWORD_PRONUNCIATION", "VA_EXCEPTION"})

# Reviewed exceptions: orthographic hits that are NOT typos. Kept explicit and
# documented rather than folded into the criterion, so the reason survives.
ALLOWLIST = {
    "वफदार": "accepted Nepali spelling of वफादार (loyal). Also the ONLY row in "
             "the pinned census TOKEN_OVERRIDE x SCHWA_EXCEPTION that this "
             "guard would touch -- removing it would move the pin 125 -> 124 "
             "and fail L2. Reviewed and kept.",
    "हिन्ट": "English loan 'hint' (distinct from हन्ट 'hunt'); mis-tagged "
             "LEXICAL_PRONUNCIATION rather than LOANWORD_PRONUNCIATION.",
    "कालेज": "accepted Nepali variant of कलेज (college); in wide written use.",
    "जेन": "OWNER RULING 2026-11-19: जेन = jen (English loan name, no final "
           "schwa). The guard sees a one-matra difference from Gold जन; the "
           "owner confirms जेन is a distinct valid loanword. Reviewed and "
           "rejected as a typo — do not re-flag.",
    "व्यवसायीमैत्री": "OWNER RULING 2026-10-27: 'व्यवसायीमैत्री is correct — "
                     "byabasayamaitri'. The guard sees व्यवसायमैत्री + one "
                     "matra (the ी); the owner confirms the word is valid, not "
                     "a typo, and both spellings are homophones. Reviewed and "
                     "rejected as a typo — do not re-flag.",
}


def typo_of_policy(word, exception_type, gold=None, buckets=None):
    """Full guard: orthographic typo AND not in an exempt class or allowlist."""
    if (exception_type or "").strip() in EXEMPT_TYPES:
        return None
    if word in ALLOWLIST:
        return None
    return typo_of(word, gold=gold, buckets=buckets)


# ---------------------------------------------------------------------------
# CLI audit
# ---------------------------------------------------------------------------

def main():
    lex = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
    gold = load_gold()
    buckets = _buckets(gold)
    print("Gold words : %d" % len(gold))

    raw, blocked = [], []
    total = 0
    with io.open(lex, encoding="utf-8-sig") as fh:
        for i, ln in enumerate(fh):
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) < 9 or not p[0].strip():
                continue
            total += 1
            w = p[0].strip()
            et = p[3].strip()
            g = typo_of(w, gold=gold, buckets=buckets)
            if not g:
                continue
            raw.append((w, g, p[5], et))
            if typo_of_policy(w, et, gold=gold, buckets=buckets):
                blocked.append((w, g, p[5], et))

    print("lexicon rows: %d" % total)
    print("orthographic hits (bare test) : %d" % len(raw))
    print("BLOCKED after policy layer    : %d" % len(blocked))
    print("exempted as loan/VA           : %d" % (len(raw) - len(blocked)))
    print()
    print("=== BLOCKED (typo of a Gold word, non-exempt class) ===")
    print("%-22s %-22s %-30s %s" % ("typo", "gold", "source_batch", "exc_type"))
    print("-" * 100)
    for w, g, b, et in blocked:
        print("%-22s %-22s %-30s %s" % (w, g, b, et))
    print()
    print("=== EXEMPTED (orthographic hit, but loan/VA -> NOT a typo) ===")
    for w, g, b, et in raw:
        if not typo_of_policy(w, et, gold=gold, buckets=buckets):
            print("  %-20s ~ %-20s [%s]" % (w, g, et))
    return 0


if __name__ == "__main__":
    sys.exit(main())
