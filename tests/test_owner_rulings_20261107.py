# -*- coding: utf-8 -*-
"""Owner rulings, 7 November 2026.

1. "softbank = सफ्ट बैंक not सोफ्ट बैंक ... s a ph T b ai ng k is only correct"
   -> the सोफ्टबैंक family is a SPELLING VARIANT of सफ्टबैंक, not a different
   pronunciation. Two English loans, no junction /a/ and no final /a/.

2. "upgrade and operation difference is there is no vowel after p in upgrade
    and there is a vowel after p in operation ... no schwa after p in अपग्रेड
    and schwa after p in अपरेशन"
   -> the inherent /a/ of प in an English loan is a REAL English vowel when
   the English source has one, and a stray Nepali schwa when it does not.
   Corroborated by Gold अपलोड = a p l o D and owner अपडेट = a p D e T.

CRITICAL: this is evidence for PER-WORD lexicon rows, NOT for a systemic rule.
Measured 2026-11-07 over 5,501 tagged loans: 120 of 334 Devanagari
(consonant, following-character) contexts have BOTH outcomes, so any
Devanagari-only rule makes at least 415 wrong decisions (5.6 %). See
D:\\nspc_output\\20261107_loan_schwa_verdict.md. No systemic loan rule was added.
"""
import io
import os

from nspc.core.text import phonemize_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _tokens(word):
    out = []
    for occ in phonemize_text(word):
        out.extend(occ["phones"].split())
    return out


def _check(table):
    bad = []
    for word, expected in table.items():
        got = _tokens(word)
        want = expected.split()
        if got != want:
            bad.append("%s: got %r want %r" % (word, " ".join(got),
                                                " ".join(want)))
    assert not bad, "\n".join(bad)


# soft + bank, including the inherited (unpinned) forms proving host
# re-derivation sees the corrected stem rather than a whole-word pin.
SOFTBANK = {
    "सफ्टबैंक":        "s a ph T b ai ng k",
    "सफ्टबैङ्क":       "s a ph T b ai ng k",
    "सोफ्टबैंक":       "s a ph T b ai ng k",
    "सोफ्टबैंकको":     "s a ph T b ai ng k k o",
    "सोफ्टबैंकलाई":    "s a ph T b ai ng k l a: i",
    "सोफ्टबैंकले":     "s a ph T b ai ng k l e",
    "सोफ्टबैंकमा":     "s a ph T b ai ng k m a:",
    "सोफ्टबैंकसहित":   "s a ph T b ai ng k s a h i t",
}

# English has NO vowel after /p/ -> delete the stray Nepali schwa.
NO_VOWEL_AFTER_P = {
    "अपग्रेड":     "a p g r e D",
    "अपग्रेडिङ":   "a p g r e D i ng",
    "अपग्रेडको":   "a p g r e D k o",
    "अपलिफ्ट":     "a p l i ph T",
    "अपलोड":      "a p l o D",     # Gold control
    "अपडेट":      "a p D e T",     # owner control, 2026-11-06
}

# English HAS a vowel after /p/ -> the /a/ is real, keep it.
VOWEL_AFTER_P = {
    "अपरेशन":     "a p a r e s a n",
    "अपरेसन":     "a p a r e s a n",
    "अपरेटिङ":    "a p a r e T i ng",
    "अपरेसन्स":   "a p a r e s a n s",
    "अपरेसनलाइज": "a p a r e s a n l a: i j",
}

# Native words and conjunct-spelled loans must not be swept up.
# अपस्किलिङ was a control here until the owner's SECOND 2026-11-07 ruling
# ("Four up- loans ... apply the no-vowel-after-/p/ yes"), which repaired it
# per word. It now lives in test_owner_rulings_up_loans_20261107.py.
CONTROLS = {
    "अपराध":   "a p a r a: dh",
    "अप्रेशन": "a p r e s a n",
    "अप्टिकल": "a p T i k a l",
}

# engine_phones is the HISTORICAL engine output. A repair must never rewrite
# it, and a repaired row must never be an ECHO pin.
ENGINE_HISTORY = {
    "अपग्रेड":      "a p a g r e D",
    "अपग्रेडिङ":    "a p a g r e D i ng",
    "अपलिफ्ट":      "a p a l i ph T",
    "सोफ्टबैंक":    "s o ph T a b ai ng k",
    "सोफ्टबैंकको":  "s o ph T a b ai ng k k o",
    "सोफ्टबैंकलाई": "s o ph T a b ai ng k l a: i",
    "सोफ्टबैंकले":  "s o ph T a b ai ng k l e",
}


def _rows():
    rows = {}
    with io.open(LEX, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            rows[p[0]] = p
    return rows


def test_softbank_spelling_variant_reads_like_soft_plus_bank():
    _check(SOFTBANK)


def test_english_vowel_after_p_decides_the_schwa_per_word():
    _check(NO_VOWEL_AFTER_P)
    _check(VOWEL_AFTER_P)
    _check(CONTROLS)


def test_no_systemic_loan_rule_was_added():
    """The ruling is evidence for per-word rows, not a blanket rule.

    If a blanket 'अप + consonant' rule had been added, the operation family
    and native अपराध would have moved. The VOWEL_AFTER_P/CONTROLS tables
    above are the guard; this assertion pins the intent explicitly.
    """
    import nspc.core.rules as rules
    # The systemic loan signal set is UNCHANGED: four marker clusters, no
    # blanket अप/लग/व schwa rule. Every ruling above lives in the lexicon.
    assert rules._ENGLISH_LOAN_MARKERS == (
        "\u0930\u094d\u091f", "\u0930\u094d\u0921",
        "\u0921\u094d\u0930", "\u0932\u094d\u0921")


def test_repaired_rows_keep_engine_history_and_are_not_echo_pins():
    rows = _rows()
    for word, engine in ENGINE_HISTORY.items():
        assert word in rows, "%s: governed lexicon row disappeared" % word
        p = rows[word]
        assert len(p) == 12, "%s: schema broken (%d cols)" % (word, len(p))
        assert p[2] == engine, "%s: engine_phones was rewritten" % word
        assert p[1] != p[2], "%s is still an ECHO pin" % word
        assert p[10] == "NATIVE", "%s: phones_source moved" % word
        assert "2026-11-07" in p[11], "%s: owner ruling provenance missing" % word


def test_operation_family_is_owner_attested_not_auto_copied():
    rows = _rows()
    for word in ("अपरेशन", "अपरेटिङ", "अपरेसन्स"):
        p = rows[word]
        assert p[6] == "YES", "%s: provenance still AUTO" % word
        assert "2026-11-07" in p[11], "%s: owner ear not recorded" % word
        assert p[1] == VOWEL_AFTER_P[word], "%s: reading moved" % word
