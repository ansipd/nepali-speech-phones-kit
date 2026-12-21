# -*- coding: utf-8 -*-
"""OWNER RULING 2026-10-11 (owner review queue, item 7) — LETTER ACRONYMS.

    "for acronym it is better if we use exact engine mapping... each individual
     letter must be represented by engine mapping"

An acronym written in Devanagari is spelled with the LETTER NAMES of the Latin
alphabet (एफ = F, डी = D, आइ/आई = I), so it must be read letter-by-letter, each
letter contributing the engine's own reading of that letter name — NOT run
through the ordinary word rules, which mangle it (the pre-fix engine read
एफडीआइ as `e ph a D i a: i`, with a spurious /a/ that no letter accounts for).

Two things are guarded here:
  * the MECHANISM  — the unit table and the segmentation that decides
                     "this word is entirely a concatenation of letter names".
  * the RULING     — the readings the owner's ruling fixes, plus the
                     counter-cases: native words that merely CONTAIN a letter
                     name must never be reclassified (आइतबार = "Sunday", not
                     I-T-B-R).

A NOTE ON THE RESIDUAL CASES (updated 2026-10-18).  The letter boundary does
NOT need a glide rule: `rules._r75_glide_epenthesis` already suppresses the
glide when `is_acronym` is true, and `rules.segment()` returns the clean
`e p i e ph`.  What used to look like 14 "glide" failures were SEVEN STALE
ECHO PINS — lexicon rows written by an auto-resolver as a copy of the engine's
own output at a time when the acronym rule was still defective, so each row
froze the defect and the derived forms inherited it.  Six were deleted and
वीएफएक्स was repaired on 2026-10-18 (see PIN_REPAIRED below).

The last residual case was a RULE defect and is now FIXED (owner ruling
2026-10-27: "the /a/ in डब्ल्यु is always pronounced").  डब्ल्यु ("double-u")
is a TWO-syllable letter name, so forcing every consonant of the acronym
word-final deleted the /a/ that belongs to the NAME ITSELF rather than to a
letter boundary (जीडब्ल्युएम -> `j i D b l y u e m`).  `rules._acronym_unit_final_idxs`
now scopes the closing to each letter name's FINAL consonant; measured over
196,842 corpus words the diff is 5 words, all gaining the /a/, zero Gold.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from nspc.core import lexicon as _lex          # noqa: E402
from nspc.core import rules as _rules          # noqa: E402

_LX = _lex.Lexicon()

LEXICON_PATH = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _read(word):
    return " ".join(_LX.process(word)[0])


# --------------------------------------------------------------------------- #
# The mechanism.                                                              #
# --------------------------------------------------------------------------- #

def test_unit_table_has_both_spellings_of_the_letter_I():
    """The letter I is written आई (long ī) and आइ (short i) — both occur."""
    units = _rules._LETTER_NAME_UNITS
    assert "आई" in units, "long-ī spelling of the letter I went missing"
    assert "आइ" in units, (
        "short-i spelling of the letter I went missing — FDI/ISP/IMF/INGO then "
        "silently miss the acronym path (owner ruling 2026-10-11, item 7).")


def test_segmentation_is_total_greedy_and_rejects_partial_words():
    seg = _rules._letter_name_segmentation
    assert seg("एफडीआइ") == ["एफ", "डी", "आइ"]
    assert seg("आइएसपी") == ["आइ", "एस", "पी"]
    assert seg("क्युएफएक्स") == ["क्यु", "एफ", "एक्स"]
    # a single stray character that starts no letter name kills the whole word
    assert seg("आइतबार") is None
    assert seg("एक") is None


# --------------------------------------------------------------------------- #
# The ruling — acronyms read letter-by-letter.                                #
# --------------------------------------------------------------------------- #

ACRONYMS = {
    # the cases named in the owner queue
    "एफटीए": "e ph T i e",                      # F T A
    "एफडीआइ": "e ph D i a: i",                  # F D I  (short-i spelling)
    "एफडीए": "e ph D i e",                      # F D A
    "आइएसपी": "a: i e s p i",                   # I S P  (short-i spelling)
    "एनआइएमबी": "e n a: i e m b i",             # N I M B
    "ओसीएचए": "o s i e c e",                    # O C H A
    "आईपीएलसी": "a: i p i e l s i",             # I P L C  (long-ī spelling)
    "क्युएफएक्स": "k y u e ph e k s",           # Q F X
    "भीएफएक्स": "bh i e ph e k s",              # B/V F X
    "एनआरएन": "e n a: r e n",                   # N R N
    "एसएसपी": "e s e s p i",                    # S S P
    "एमएएचसम्मको": "e m e e c s a m m a k o",   # M A H + सम्मको
}


def test_acronyms_read_letter_by_letter():
    wrong = {w: (_read(w), want) for w, want in ACRONYMS.items()
             if _read(w) != want}
    assert not wrong, (
        "Owner ruling 2026-10-11 item 7: these must read letter-by-letter — "
        "got %s" % wrong)


def test_no_spurious_schwa_inside_an_acronym():
    """The pre-fix defect inserted an /a/ that no letter accounts for."""
    assert _read("एफडीआइ") != "e ph a D i a: i"
    assert _read("एफटीए") != "e ph a T i y e"


# --------------------------------------------------------------------------- #
# Stale ECHO pins (2026-10-18).                                                #
#                                                                              #
# An auto-resolver wrote these rows as a COPY of the engine's own output while  #
# the acronym rule was still defective, so each froze the defect — and every    #
# derived form (एपीएफले, एनपीआईएक्समा, …) inherited it.  Six were deleted so   #
# the rule supplies the reading; वीएफएक्स was REPAIRED instead, because it is    #
# the only carrier of the loan व -> /w/.  These guards make a re-added pin, or  #
# a regression in the rule, fail loudly.                                        #
# --------------------------------------------------------------------------- #

# Words whose pin was DELETED — the rule must now speak for itself.
UNPINNED = {
    "एपीएफ": "e p i e ph",                      # A P F
    "एपीएफका": "e p i e ph k a:",
    "एपीएओ": "e p i e o",                       # A P O
    "आरटीएक्स": "a: r T i e k s",               # R T X
    "एनपीआईएक्स": "e n p i a: i e k s",         # N P I X
    "जीटीएक्स": "j i T i e k s",                # G T X
}

# Derived forms that inherited the stale stem reading.
DERIVED = {
    "एपीएफले": "e p i e ph l e",
    "एपीएफलाई": "e p i e ph l a: i",
    "एपीएफकी": "e p i e ph k i",
    "एनपीआईएक्सले": "e n p i a: i e k s l e",
    "एनपीआईएक्समा": "e n p i a: i e k s m a:",
    "जीटीएक्समा": "j i T i e k s m a:",
}

# The one row that had to be REPAIRED rather than deleted: V is a loan letter
# read /w/ (native व = /b/), so the row is load-bearing.
REPAIRED = {
    "वीएफएक्स": "w i e ph e k s",               # V F X  (loan /w/, exact letters)
    "वीएफएक्सले": "w i e ph e k s l e",
}


def test_deleted_pins_no_longer_override_the_rule():
    wrong = {w: (_read(w), want) for w, want in
             dict(UNPINNED, **DERIVED).items() if _read(w) != want}
    assert not wrong, (
        "A stale echo pin was re-added, or the acronym rule regressed — got %s"
        % wrong)


def test_repaired_pin_keeps_the_loan_w_and_the_exact_letters():
    wrong = {w: (_read(w), want) for w, want in REPAIRED.items()
             if _read(w) != want}
    assert not wrong, (
        "वीएफएक्स must read w-i-e-ph-e-k-s: exact letter mapping PLUS the loan "
        "व->/w/. Losing the /w/ means the row was deleted (native /b/ comes "
        "back); a 'y' means the old glide came back — got %s" % wrong)


def test_deleted_pin_words_have_no_lexicon_row():
    """The rule, not a row, must be the source of these readings."""
    rows = set()
    with open(LEXICON_PATH, encoding="utf-8") as fh:
        for ln in fh:
            if ln.strip() and not ln.startswith("#"):
                rows.add(ln.split("\t")[0])
    still_pinned = sorted(set(UNPINNED) & rows)
    assert not still_pinned, (
        "These words still have a lexicon row, so a future engine improvement "
        "would be masked by the pin: %s" % still_pinned)


def test_repaired_pin_is_not_an_echo():
    """An ECHO row (verified == engine) freezes the engine-of-the-day."""
    with open(LEXICON_PATH, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            f = ln.rstrip("\n").split("\t")
            if f[0] == "वीएफएक्स":
                assert f[1] != f[2], (
                    "वीएफएक्स became an ECHO row — it must carry an explicit "
                    "override (loan /w/), not a copy of the engine output")
                assert f[1] == "w i e ph e k s", (
                    "वीएफएक्स verified_phones drifted: %r" % f[1])
                return
    raise AssertionError("वीएफएक्स lost its lexicon row — the loan /w/ is gone")


# --------------------------------------------------------------------------- #
# The two-syllable letter name डब्ल्यु (W) — owner ruling 2026-10-27.          #
#                                                                              #
# "dablu/dablyu is correct … /a/ is always pronounced."  Inside an acronym only #
# a letter name's FINAL consonant may close; डब्ल्यु keeps the /a/ of its own  #
# name even when the next letter starts with a vowel.  Guarding both shapes    #
# matters: the /a/ used to survive before a CONSONANT letter (डब्ल्युएच) and   #
# vanish before a VOWEL letter (डब्ल्युएचओ), which is what made it look like a #
# glide problem rather than a schwa-closing problem.                           #
# --------------------------------------------------------------------------- #

DABLYU = {
    # the word alone, and before a consonant letter — already correct
    "डब्ल्यु": "D a b l y u",
    "डब्ल्युएच": "D a b l y u e c",            # W H
    # before a vowel letter — the /a/ used to be deleted
    "डब्ल्युएचओ": "D a b l y u e c o",           # W H O
    "डब्ल्युएचओको": "D a b l y u e c o k o",
    "जीडब्ल्युएम": "j i D a b l y u e m",        # G W M
    "जीडब्ल्युएमको": "j i D a b l y u e m k o",
    "जीडब्ल्युएमले": "j i D a b l y u e m l e",
    "डब्ल्युओबीको": "D a b l y u o b i k o",
    "डब्ल्युडब्ल्युएफ": "D a b l y u D a b l y u e ph",   # W W F
}


def test_letter_name_W_keeps_its_own_schwa():
    wrong = {w: (_read(w), want) for w, want in DABLYU.items() if _read(w) != want}
    assert not wrong, (
        "Owner ruling 2026-10-27: the /a/ of डब्ल्यु is always pronounced, even "
        "when the next letter starts with a vowel — got %s" % wrong)


def test_other_letter_names_still_close_cleanly():
    """The fix must not leak a schwa into ordinary one-consonant letter names."""
    assert _read("एमएएचसम्मको") == "e m e e c s a m m a k o"
    assert _read("एएफसीको") == "e e ph s i k o"
    assert _read("ओसीए") == "o s i e"


# --------------------------------------------------------------------------- #
# The counter-cases — native words are NEVER reclassified.                    #
# --------------------------------------------------------------------------- #

NATIVE = {
    "एक": "e k",
    "भावना": "bh a: w a n a:",
    "जेठ": "j e Th",
    "आइतबार": "a: i t a b a: r",     # "Sunday" — contains आइ, is NOT an acronym
    "पीडा": "p i D a:",
    "केरा": "k e r a:",
}


def test_native_words_are_not_reclassified_as_acronyms():
    wrong = {w: (_read(w), want) for w, want in NATIVE.items() if _read(w) != want}
    assert not wrong, (
        "The >= 3-letter guard must keep native words on the ordinary path — "
        "got %s" % wrong)


# --------------------------------------------------------------------------- #
# 2026-12-08 — postposition attachment must not cancel the acronym.           #
#                                                                             #
# `_letter_acronym_len` already stripped case markers/postpositions, but      #
# seven Nepali postpositions were absent from its list, so the whole surface  #
# re-parsed as ordinary syllables and inserted an /a/ no letter owns:         #
#   एमबीपीएसलगायत -> e m a b i p i e s l a g a: y a t   (want e m b i p i...) #
# The suffix list is now `_ACRONYM_ATTACH_SUFFIXES` (general noun list + the  #
# seven). The non-acronym controls below must stay on the ordinary path.      #
# --------------------------------------------------------------------------- #

ACRONYM_POSTPOSITIONS = {
    "एमबीपीएसलगायत": "e m b i p i e s l a g a: y a t",
    "एमबीपीएससमेत": "e m b i p i e s s a m e t",
    "एमबीपीएसरहित": "e m b i p i e s r a h i t",
    "एमबीपीएसबिना": "e m b i p i e s b i n a:",
    "एमबीपीएसमाथि": "e m b i p i e s m a: th i",
    "एमबीपीएससाथ": "e m b i p i e s s a: th",
    "एमबीपीएसजन्य": "e m b i p i e s j a n y a",
}

NON_ACRONYM_CONTROLS = {
    "रामलगायत": "r a: m l a g a: y a t",
    "जलवायुजन्य": "j a l b a: y u j a n y a",
}


def test_acronym_stem_stays_atomic_under_postposition_attachment():
    wrong = {w: (_read(w), want)
             for w, want in ACRONYM_POSTPOSITIONS.items() if _read(w) != want}
    assert not wrong, (
        "An acronym must stay letter-by-letter when a postposition attaches; "
        "the seven missing suffixes were the defect — got %s" % wrong)


def test_postposition_suffix_does_not_promote_native_words():
    wrong = {w: (_read(w), want)
             for w, want in NON_ACRONYM_CONTROLS.items() if _read(w) != want}
    assert not wrong, (
        "Native hosts ending in the same postpositions keep their own rule "
        "reading — got %s" % wrong)
