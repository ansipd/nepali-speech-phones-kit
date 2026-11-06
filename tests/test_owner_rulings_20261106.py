# -*- coding: utf-8 -*-
"""Owner rulings 2026-11-06 — regression gate.

Four rulings on the 2026-10-31 news paragraph:
  1. रहन = "rahana" (verb, retain final schwa) — APPLIED 2026-11-06 by explicit
     OWNER GOLD AMENDMENT (option A in D:\nspc_output\20261106_owner_rulings.md).
     Gold 2743 was `r a h a n` and the engine agreed with it; the owner chose to
     correct Gold itself by ear to `r a h a n a` / `r ə ɦ ə n ə` / `[1][1][1]`,
     and `रहन` was added to normalize._VERB_FINAL_LIVE_WORDS alongside हुन/लिन.
     This is an EVIDENCE change, never Gold rewritten to match the engine.
     See D:\nspc_output\20261106_gold_amendment.md for the two-process proof.
  2. ललितपुरस्थित = l a l i t p u r s th i t — "ललित पुर स्थित, three words
     are joined together" → attested-host-guarded स्थित compound join.
  3. vowel+वा → /w/: कुवा / खुवा / रुवा / मेवा, and the sentence word
     झरुवारासीमा = jh a r u w a: r a: s i m a:.
  4. (the analysis request) the ruling IS possible — see the audit note.

Owner clarification (same day): रहन is a VERB like गर्न ("rahana"), while
गहन is NOT a verb ("gahan"). They are orthographically identical, so the
boundary is word-level, not a shape rule — see VERB_NONVERB_BOUNDARY.

All readings go through phonemize_text, the real production path.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core.text import phonemize_text


def _tokens(word):
    """Join ALL occurrence records — [0] is only the first token."""
    out = []
    for occ in phonemize_text(word):
        out.extend(occ["phones"].split())
    return out


# --- Ruling 2: -स्थित is productive only after an ATTESTED STANDALONE host ---
STHIT_JOINS = {
    "ललितपुरस्थित": ["l", "a", "l", "i", "t", "p", "u", "r", "s", "th", "i", "t"],
    "जनकपुरस्थित":  ["j", "a", "n", "a", "k", "p", "u", "r", "s", "th", "i", "t"],
    "भरतपुरस्थित":  ["bh", "a", "r", "a", "t", "p", "u", "r", "s", "th", "i", "t"],
    "विराटनगरस्थित": ["b", "i", "r", "a:", "T", "n", "a", "g", "a", "r", "s", "th", "i", "t"],
}
# Host is a bound Sanskrit PREFIX, not a word — Gold rows must be untouched.
STHIT_BOUND_PREFIX_CONTROLS = {
    "उपस्थित":    ["u", "p", "a", "s", "th", "i", "t"],
    "अनुपस्थित":  ["a", "n", "u", "p", "a", "s", "th", "i", "t"],
    "व्यवस्थित":  ["b", "y", "a", "b", "a", "s", "th", "i", "t"],
    "अव्यवस्थित": ["a", "b", "y", "a", "b", "a", "s", "th", "i", "t"],
    # matra-final host: already correct, must not gain a schwa either way
    "काभ्रेस्थित": ["k", "a:", "bh", "r", "e", "s", "th", "i", "t"],
}

# --- Ruling 3: <ु/े> + वा -> /w/, medially too ---
VA_W_RULING = {
    "कुवा":       ["k", "u", "w", "a:"],
    "खुवा":       ["kh", "u", "w", "a:"],
    "रुवा":       ["r", "u", "w", "a:"],
    "मेवा":       ["m", "e", "w", "a:"],
    "झरुवारासीमा": ["jh", "a", "r", "u", "w", "a:", "r", "a:", "s", "i", "m", "a:"],
    "जिम्मेवार":   ["j", "i", "m", "m", "e", "w", "a:", "r"],
    "नेवार":      ["n", "e", "w", "a:", "r"],
    "सुनुवाइ":    ["s", "u", "n", "u", "w", "a:", "i"],
}
# The three ATTESTED /b/ rows that constrain the rule, plus derived forms.
VA_B_EXCEPTIONS = {
    "अनुवाद":     ["a", "n", "u", "b", "a:", "d"],
    "अनुवादक":    ["a", "n", "u", "b", "a:", "d", "a", "k"],
    "अनुवादित":   ["a", "n", "u", "b", "a:", "d", "i", "t"],
    "बेवारिस":    ["b", "e", "b", "a:", "r", "i", "s"],
    "बेवास्ता":   ["b", "e", "b", "a:", "s", "t", "a:"],
    "देवानगन्ज":  ["d", "e", "b", "a:", "n", "g", "a", "n", "j"],
    "देवान्स":    ["d", "e", "w", "a:", "n", "s"],   # NOT a /b/ exception family
    "देवता":       ["d", "e", "b", "a", "t", "a:"],  # no वा shape at all
}


# --- Ruling 1: owner Gold amendment, रहन joins the CURATED verb-final-live class ---
# The standalone reading plus the FOUR corpus rows that legitimately move with it
# (case suffixes re-derive host liveness from the standalone — F-1 / R7).
RAHAN_AMENDED = {
    "रहन":    ["r", "a", "h", "a", "n", "a"],
    "रहनमा":  ["r", "a", "h", "a", "n", "a", "m", "a:"],
    "रहनका":  ["r", "a", "h", "a", "n", "a", "k", "a:"],
    "रहनबाट": ["r", "a", "h", "a", "n", "a", "b", "a:", "T", "a"],
    "रहनमै":  ["r", "a", "h", "a", "n", "a", "m", "ai"],
}
# Must NOT move: related verb forms, the noun compound, and the Gold-verified
# DELETE neighbours that forbid a productive matra+न rule.
RAHAN_CONTROLS = {
    "रहनु":      ["r", "a", "h", "a", "n", "u"],
    "रहने":      ["r", "a", "h", "a", "n", "e"],
    "रहन्छ":     ["r", "a", "h", "a", "n", "ch", "a"],
    "गरिरहनु":   ["g", "a", "r", "i", "r", "a", "h", "a", "n", "u"],
    "रहनसहन":    ["r", "a", "h", "a", "n", "s", "a", "h", "a", "n"],
    "रहनसक्ने":  ["r", "a", "h", "a", "n", "s", "a", "k", "n", "e"],
    "सुन":       ["s", "u", "n"],
    "दिन":       ["d", "i", "n"],
    "पान":       ["p", "a:", "n"],
    "धुन":       ["dh", "u", "n"],
    "जुन":       ["j", "u", "n"],
    "गुन":       ["g", "u", "n"],
    # established curated-class members, unchanged
    "हुन":       ["h", "u", "n", "a"],
    "लिन":       ["l", "i", "n", "a"],
    "हुनमा":     ["h", "u", "n", "a", "m", "a:"],
    "लिनमा":     ["l", "i", "n", "a", "m", "a:"],
}

# --- Owner clarification 2026-11-06 (same session) --------------------------
# "रहन is a verb just like गर्न so rahana, but गहन is not a verb so it become
#  gahan". रहन and गहन are ORTHOGRAPHICALLY IDENTICAL (C + ह + न): there is NO
# spelling signal, so the distinction MUST be word-level, never a shape rule.
# Census over Gold + lexicon + corpus: 95 words end in हन; EXACTLY ONE (रहन)
# retains the final /a/, the other 94 delete it. A productive "-हन -> -hana"
# rule would break all 94.
# Verb stems with a VIRAMA (र्न / ल्न / ख्न / त्न) are a DIFFERENT shape: the
# dead consonant is a real orthographic signal and U5 C1 conjunct-final retains
# there, so those need no curated word.
VERB_NONVERB_BOUNDARY = {
    # verbs -> final /a/ RETAINED
    "रहन":       ["r", "a", "h", "a", "n", "a"],       # curated C2b
    "हुन":       ["h", "u", "n", "a"],                  # curated C2b
    "गर्न":      ["g", "a", "r", "n", "a"],             # C1 conjunct-final
    "भर्न":      ["bh", "a", "r", "n", "a"],
    "चल्न":      ["c", "a", "l", "n", "a"],
    "लेख्न":     ["l", "e", "kh", "n", "a"],
    # non-verbs of the SAME SHAPE as रहन -> DELETE (C6)
    "गहन":       ["g", "a", "h", "a", "n"],             # Gold
    "दहन":       ["d", "a", "h", "a", "n"],             # Gold
    "वहन":       ["b", "a", "h", "a", "n"],             # Gold
    "प्रोत्साहन": ["p", "r", "o", "t", "s", "a:", "h", "a", "n"],  # Gold
    "सहन":       ["s", "a", "h", "a", "n"],
    "मोहन":      ["m", "o", "h", "a", "n"],
    "सोहन":      ["s", "o", "h", "a", "n"],
    "रोहन":      ["r", "o", "h", "a", "n"],
}


def _gold_2743():
    import csv
    import io
    path = os.path.join(_here, "..", "data", "gold", "gold.tsv")
    with io.open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if row["id"] == "2743":
                return row
    raise AssertionError("Gold row 2743 missing")


def _check(table):
    fails = []
    for word, expected in table.items():
        got = _tokens(word)
        if got != expected:
            fails.append("%s: got %s, expected %s" % (word, got, expected))
    assert not fails, "\n  ".join(fails)


def test_sthit_attested_host_join():
    _check(STHIT_JOINS)


def test_sthit_bound_prefix_controls_unchanged():
    _check(STHIT_BOUND_PREFIX_CONTROLS)


def test_vowel_va_w_ruling():
    _check(VA_W_RULING)


def test_vowel_va_b_exceptions_unchanged():
    _check(VA_B_EXCEPTIONS)


def test_rahan_gold_amendment_applied():
    """The engine now reads the owner's "rahana", including the four case-suffix
    joins that re-derive host liveness from the standalone (F-1 / R7)."""
    _check(RAHAN_AMENDED)


def test_rahan_controls_unchanged():
    """No productive matra+न rule, no change to related verb forms or the noun
    compound रहनसहन, and the two existing curated members still behave the same."""
    _check(RAHAN_CONTROLS)


def test_verb_final_schwa_is_word_level_not_shape_level():
    """Owner clarification: रहन (verb) = rahana, गहन (non-verb) = gahan, and
    the two are orthographically identical. Verb stems with a virama (गर्न) take
    a different, orthographic route. Guards against a future productive -हन
    rule, which would break the 94 non-verbs in that shape class."""
    _check(VERB_NONVERB_BOUNDARY)


def test_gold_2743_carries_owner_amendment():
    """Pin the EVIDENCE itself, not just the engine: the owner corrected Gold
    2743 by ear. If this row ever reverts, the amendment has been undone."""
    row = _gold_2743()
    assert row["word"] == "रहन"
    assert row["phones"] == "r a h a n a"
    assert row["ipa"] == "r ə ɦ ə n ə"
    assert row["schwa_labels"] == "[1][1][1]"


if __name__ == "__main__":
    test_sthit_attested_host_join()
    test_sthit_bound_prefix_controls_unchanged()
    test_vowel_va_w_ruling()
    test_vowel_va_b_exceptions_unchanged()
    test_rahan_gold_amendment_applied()
    test_rahan_controls_unchanged()
    test_verb_final_schwa_is_word_level_not_shape_level()
    test_gold_2743_carries_owner_amendment()
    print("ALL 2026-11-06 OWNER-RULING CHECKS PASS.")
