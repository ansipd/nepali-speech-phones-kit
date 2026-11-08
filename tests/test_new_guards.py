# -*- coding: utf-8 -*-
"""
tests/test_new_guards.py
=====================================================================
Targeted mutation-killing tests for each new guard/mechanism.

Each test ASSERTS the current correct output for a specific word.
If the corresponding guard is removed (mutated), the test MUST fail.

Guards tested:
  1. _LETTER_ACRONYM_SET
  2. _ENGLISH_LOAN_W_WORDS
  3. _LOAN_COMPOUND_CLUSTERS
  4. _ENGLISH_LOAN_MARKERS
  5. _MCK_KEEP_RETAIN
  6. _COMPOUND_SUFFIXES (जात/जाति)
  7. _NATIVE_CH_END_EXCLUDE
  8. verb_final_live() stem-length guard
  9. English cluster guard in verb_final_live()
 10. verb_final_live() for -नेछ forms
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core.text import phonemize_word


def phones(word):
    """Return the canonical token list for a single word."""
    return phonemize_word(word)["tokens"]


# ---------- 1. Acronym set ----------
def test_acronym_set():
    """If _LETTER_ACRONYM_SET is emptied, these words lose their
    letter-by-letter reading and produce wrong schwas."""
    assert phones("एएफसी")   == ["e", "e", "ph", "s", "i"]
    assert phones("एनडीआईएस") == ["e", "n", "D", "i", "a:", "i", "e", "s"]
    assert phones("एमएएच")    == ["e", "m", "e", "e", "c"]
    assert phones("सीएसआरमा") == ["s", "i", "e", "s", "a:", "r", "m", "a:"]
    assert phones("सीएसआर")   == ["s", "i", "e", "s", "a:", "r"]


# ---------- 2. English loan W ----------
def test_english_loan_w():
    """If _ENGLISH_LOAN_W_WORDS is emptied, अल्ट्रावाइड would produce
    /b/ instead of /w/ for the व."""
    r = phonemize_word("अल्ट्रावाइड")
    assert "w" in r["phones"].split(), (
        "Expected 'w' in phones for अल्ट्रावाइड but got: %s" % r["phones"]
    )
    assert "b" not in r["phones"].split(), (
        "Unexpected 'b' in phones for अल्ट्रावाइड: %s" % r["phones"]
    )


# ---------- 3. Loan compound clusters ----------
def test_loan_compound_clusters():
    """If _LOAN_COMPOUND_CLUSTERS is emptied, these words lose their
    correct medial cluster realisation."""
    # क्रसहोल्डिङ: स before ह should close (no /a/)
    assert phones("क्रसहोल्डिङ") == ["k", "r", "a", "s", "h", "o", "l", "D", "i", "ng"]
    # स्न्यापड्रेगन: प before ड should close
    assert phones("स्न्यापड्रेगन") == ["s", "n", "y", "a:", "p", "D", "r", "e", "g", "a", "n"]
    # स्मार्टफोनमा: ट before फ should close
    assert phones("स्मार्टफोनमा") == ["s", "m", "a:", "r", "T", "ph", "o", "n", "m", "a:"]


# ---------- 4. Loan compound markers ----------
def test_loan_compound_markers():
    """If _ENGLISH_LOAN_MARKERS is emptied, the loan compound cluster
    check would not fire (it depends on detecting र्ट/र्ड/ड्र/ल्ड)."""
    # Same words as test_loan_compound_clusters — the guard requires BOTH
    # the cluster pair AND the English loan marker in the word.
    assert phones("क्रसहोल्डिङ") == ["k", "r", "a", "s", "h", "o", "l", "D", "i", "ng"]
    assert phones("स्न्यापड्रेगन") == ["s", "n", "y", "a:", "p", "D", "r", "e", "g", "a", "n"]
    assert phones("स्मार्टफोनमा") == ["s", "m", "a:", "r", "T", "ph", "o", "n", "m", "a:"]


# ---------- 5. MCK keep retain ----------
def test_mck_keep_retain():
    """If _MCK_KEEP_RETAIN is emptied, संक्रामक would produce
    's a ng k r a: m k' (म loses its /a/) instead of the correct
    's a ng k r a: m a k'."""
    assert phones("संक्रामक") == ["s", "a", "ng", "k", "r", "a:", "m", "a", "k"]


# ---------- 6. Compound inheritance (जात/जाति) ----------
def test_compound_inheritance_jaat():
    """If जात/जाति is removed from _COMPOUND_SUFFIXES, the host जात in
    जातजातिहरू would NOT drop its final /a/ at the compound join."""
    assert phones("जातजातिहरू") == ["j", "a:", "t", "j", "a:", "t", "i", "h", "a", "r", "u"]


# ---------- 7. Native CH end exclude ----------
def test_native_ch_exclude():
    """If _NATIVE_CH_END_EXCLUDE is emptied, खर्चका would be treated as
    a foreign loan host and produce 'kh a r c k a:' instead of the
    correct 'kh a r c a k a:' (schwa retained in च)."""
    assert phones("खर्चका") == ["kh", "a", "r", "c", "a", "k", "a:"]


# ---------- 8. Verb stem length guard ----------
def test_verb_stem_length_guard():
    """If the stem-length guard in verb_final_live() is removed, long-stem
    words ending in े+न would be misclassified as verb-negatives and
    retain a final schwa they should not have."""
    # छोड्नुपर्नेछ: the -नेछ ending is a future copula -> RETAIN
    assert phones("छोड्नुपर्नेछ") == [
        "ch", "o", "D", "n", "u", "p", "a", "r", "n", "e", "ch", "a"
    ]


# ---------- 9. English cluster guard ----------
def test_verb_english_cluster_guard():
    """If the English cluster guard (ब्ल/ग्र/ट्र detection) in
    verb_final_live() is removed, ब्लकचेन would be treated as a
    verb-negative and retain a final /a/ it should not have."""
    # ब्लकचेन is an English loan -> final schwa deleted.
    # PIN UPDATE 2026-11-08 (OWNER RULING loan join): block+chain are TWO
    # English words, so the junction /a/ after /k/ is also gone. The word
    # still ends in a bare /n/, so this guard keeps testing exactly what it
    # was written for (no trailing final /a/). A pin moves WITH the ruling;
    # never revert the engine to satisfy a stale expectation.
    assert phones("ब्लकचेन") == ["b", "l", "a", "k", "c", "e", "n"]


# ---------- 10. -नेछ verb forms ----------
def test_nech_verb_forms():
    """These words all end in -नेछ (future copula). They must produce
    final 'ch a'. If verb_final_live() is broken, the final /a/ would
    be deleted."""
    assert phones("वढ्नेछ")   == ["b", "a", "Dh", "n", "e", "ch", "a"]
    assert phones("पाउनेछ")   == ["p", "a:", "u", "n", "e", "ch", "a"]
    assert phones("हुनेछ")     == ["h", "u", "n", "e", "ch", "a"]


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
