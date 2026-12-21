# -*- coding: utf-8 -*-
"""Owner ruling, 7 November 2026 (second ruling): four up- loans.

    "सोफ्ट: stays s o ph T / but basically सोफ्ट is incorrect spelling so
     better ignore it ..... Four up- loans - अपकमिंग, अपस्किलिङ,
     अपहोल्स्ट्री, अपट्रेन्ड: apply the no-vowel-after-/p/ yes"

Each English source has /p/ followed by a CONSONANT, not a vowel
(up-coming, up-skilling, up-holstery, up-trend).  The inherent Nepali /a/
of प is therefore a stray schwa, not a real English vowel.  Corroborated by
Gold अपलोड = a p l o D, and by the first 2026-11-07 ruling
अपग्रेड = a p g r e D (upgrade has no vowel after /p/) versus
अपरेशन = a p a r e s a n (operation does).

CRITICAL: this remains a PER-WORD lexicon doctrine, NOT a systemic rule.
Measured 2026-11-07 over 5,501 tagged loans: 120 of 334 Devanagari
(consonant, following-character) contexts have BOTH outcomes, so any
Devanagari-only rule makes at least 415 / 7,410 = 5.6 % wrong decisions.
See D:\\nspc_output\\20261107_loan_schwa_verdict.md.

The four rows were AUTO ECHO pins (verified_phones == engine_phones,
"registered with engine output (output-neutral)").  The repair rewrites
verified_phones, preserves engine_phones as the historical snapshot, and
records the owner's ear in native_verified + notes.  No Gold edit, no rule
edit, no new lexicon row.  Standalone सोफ्ट is deliberately IGNORED.
"""
import io
import os

from nspc.core.text import phonemize_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")

# word -> (corrected verified_phones, historical engine_phones)
REPAIRED = {
    "अपकमिंग":     ("a p k a m i ng",   "a p a k a m i ng"),
    "अपस्किलिङ":   ("a p s k i l i ng", "a p a s k i l i ng"),
    "अपहोल्स्ट्री": ("a p h o l s T r i", "a p a h o l s T r i"),
    "अपट्रेन्ड":   ("a p T r e n D",    "a p a T r e n D"),
}

# Inflected forms: the corrected stem must be INHERITED, not re-derived.
# (The F-1 invariant: a join cannot resurrect the root's stray schwa.)
INFLECTED = {
    "अपकमिंगको":       "a p k a m i ng k o",
    "अपकमिंगमा":       "a p k a m i ng m a:",
    "अपकमिंगले":       "a p k a m i ng l e",
    "अपकमिंगलाई":      "a p k a m i ng l a: i",
    "अपकमिंगसहित":     "a p k a m i ng s a h i t",
    "अपस्किलिङ":       "a p s k i l i ng",
    "अपस्किलिङको":     "a p s k i l i ng k o",
    "अपस्किलिङमा":     "a p s k i l i ng m a:",
    "अपस्किलिङले":     "a p s k i l i ng l e",
    "अपहोल्स्ट्री":     "a p h o l s T r i",
    "अपहोल्स्ट्रीको":   "a p h o l s T r i k o",
    "अपहोल्स्ट्रीमा":   "a p h o l s T r i m a:",
    "अपट्रेन्ड":        "a p T r e n D",
    "अपट्रेन्डको":      "a p T r e n D k o",
    "अपट्रेन्डमा":      "a p T r e n D m a:",
    "अपट्रेन्डसहित":    "a p T r e n D s a h i t",
}

# Native अपमान and the operation family KEEP the /a/ after /p/.
# A blanket "अप + consonant -> drop schwa" rule would move all of these.
CONTROLS = {
    "अपरेशन":     "a p a r e s a n",
    "अपरेसन":     "a p a r e s a n",
    "अपरेटिङ":    "a p a r e T i ng",
    "अपरेसन्स":   "a p a r e s a n s",
    "अपरेटर्स":   "a p a r e T a r s",
    "अपराध":      "a p a r a: dh",
    "अपमान":      "a p a m a: n",
    "अपमानको":    "a p a m a: n k o",
    "अपवाद":      "a p a b a: d",
    "अपलोड":      "a p l o D",
    "अपग्रेड":    "a p g r e D",
}


def _tokens(word):
    out = []
    for occ in phonemize_text(word):
        out.extend(occ["phones"].split())
    return " ".join(out)


def _check(table):
    bad = ["%s: got %r want %r" % (w, _tokens(w), exp)
           for w, exp in table.items() if _tokens(w) != exp]
    assert not bad, "\n".join(bad)


def _rows():
    rows = {}
    with io.open(LEX, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            rows[p[0]] = p
    return rows


def _gold():
    out = {}
    with io.open(GOLD, encoding="utf-8") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if p and p[0].isdigit() and len(p) > 2:
                out[p[1]] = p[2]
    return out


def test_four_up_loans_drop_the_stray_schwa_after_p():
    _check({w: ver for w, (ver, _eng) in REPAIRED.items()})
    _check(INFLECTED)


def test_inflected_forms_inherit_the_corrected_stem():
    """A suffixed up- loan must not resurrect the deleted /a/."""
    for stem, (ver, _eng) in REPAIRED.items():
        for tail, tail_phones in (("को", "k o"), ("मा", "m a:"),
                                  ("ले", "l e"), ("सहित", "s a h i t")):
            got = _tokens(stem + tail)
            assert got.startswith(ver + " "), (stem + tail, got, ver)
            assert not got.startswith("a p a "), (stem + tail, got)
            assert got.endswith(" " + tail_phones), (stem + tail, got)


def test_repaired_rows_keep_engine_history_and_are_not_echo_pins():
    rows = _rows()
    for word, (ver, eng) in REPAIRED.items():
        assert word in rows, "%s: governed row disappeared" % word
        p = rows[word]
        assert len(p) == 12, "%s: schema broken (%d cols)" % (word, len(p))
        assert p[1] == ver, "%s: verified_phones wrong" % word
        assert p[2] == eng, "%s: engine_phones was rewritten" % word
        assert p[1] != p[2], "%s is still an ECHO pin" % word
        assert p[6] == "YES", "%s: owner ear not recorded" % word
        assert p[10] == "NATIVE", "%s: phones_source moved" % word
        assert "2026-11-07" in p[11], "%s: ruling provenance missing" % word
        assert "NOT a systemic rule" in p[11], "%s: doctrine missing" % word


def test_no_systemic_ap_rule_and_siblings_unchanged():
    import nspc.core.rules as rules
    _check(CONTROLS)
    # The systemic loan signal set is unchanged: four marker clusters, no
    # blanket अप/लग/व schwa rule. Every ruling lives in the lexicon.
    assert rules._ENGLISH_LOAN_MARKERS == (
        "\u0930\u094d\u091f", "\u0930\u094d\u0921",
        "\u0921\u094d\u0930", "\u0932\u094d\u0921")
    rows = _rows()
    keep_a = {w for w, p in rows.items()
              if w.startswith("अप") and p[1].startswith("a p a ")}
    # These are GOVERNED rows whose stored reading keeps the real vowel.
    # (अपरेसन / अपमान / अपराध are checked live in CONTROLS instead - they
    # have no governed row of their own.)
    for w in ("अपरेशन", "अपरेटिङ", "अपरेसन्स", "अपरेटर्स",
              "अपरेबल", "अपमानको", "अपमानमा"):
        assert w in keep_a, "%s lost its real vowel after /p/" % w
    for w in REPAIRED:
        assert w not in keep_a, "%s still carries the stray schwa" % w


def test_gold_words_are_untouched_by_this_ruling():
    """The ruling changed zero Gold rows - Gold is evidence, not output."""
    gold = _gold()
    # 2026-12-05: +5 owner-approved rows (3686..3690).
    assert len(gold) == 3721, len(gold)
    for w, phones in gold.items():
        if w.startswith("अप"):
            assert _tokens(w) == phones, (w, _tokens(w), phones)
    for w in REPAIRED:
        assert w not in gold, "%s unexpectedly in Gold" % w


def test_standalone_sofft_is_ignored_and_unchanged():
    """Owner: सोफ्ट is basically an incorrect spelling - ignore it.

    It stays s o ph T as an AUTO ECHO row. The सोफ्टबैंक COMPOUND family is
    separately owner-ruled as a spelling variant of सफ्टबैंक; that ruling
    does NOT extend to the standalone word.
    """
    assert _tokens("सोफ्ट") == "s o ph T"
    row = _rows()["सोफ्ट"]
    assert row[1] == "s o ph T" and row[2] == "s o ph T"
    assert row[6] == "AUTO", "do not silently bless an ignored spelling"
    assert _tokens("सफ्टबैंक") == "s a ph T b ai ng k"
    assert _tokens("सोफ्टबैंक") == "s a ph T b ai ng k"


def test_lexicon_shape_unchanged():
    rows = _rows()
    # 9597 at 6371356 + 11 owner-ear rows from the 8-case ruling = 9608,
    # + 62 owner-ruled loan-join rows (2026-11-08) = 9670,
    # + 13 owner-ruled dative-spelling rows (2026-11-09) = 9683,
    # + 6 owner-correction rows (2026-11-10) = 9689,
    # + 8 autonomous v4 cycle-1 spelling-variant rows (2026-11-12) = 9697,
    # + 31 cycle-2 + 6 cycle-3 spelling-variant rows (+owner review 2026-11-19) = 10499. (+152 auto_094238 2026-12-05) (+119 auto_114235 2026-12-05) (+14 strict review 20261205_194346) (-3 va package prunes 2026-12-05) (+8 compound-schwa fixes 2026-12-06) (+4 owner rulings 2026-12-06)
    # (+14 strict review 20261205_194346)
    assert len(rows) == 14557, ("governed data row count moved", len(rows))
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    assert "\r\n" not in raw, "CRLF would inject \\r into the last column"
