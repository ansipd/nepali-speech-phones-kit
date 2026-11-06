# -*- coding: utf-8 -*-
"""
tests/test_un_suffix.py
=====================================================================
Regression gate for the native-ear -उन verb suffix rule (session 2026-08-08-08).

The -उन infinitive/causative suffix on VERBS retains its final schwa:
    गराउन  -> garauna  [ɡəraːunə]   (cause to do)
    बनाउन  -> banauna  [bənaːunə]   (make)
    जनाउन  -> janauna  [dʒənaːunə]  (inform)
    आउन    -> auna     [aːunə]      (to come)
    हुन    -> huna     [ɦunə]       (to be)
    पुर्याउन -> puryauna [purjaːunə]
    ल्याउन -> lyauna   [ljaːunə]    (to bring)

The DEAD form (virama on न्) DELETES:
    आउन्, हुन्, गराउन्, बनाउन्, पुर्याउन्, ल्याउन्  -> ...un  [..un]

Non-verb independent-उ+न and matra-ु+न nouns stay DELETE:
    साउन (month), फागुन (month), उन (he), सुन (gold), गुन, धुन, जुन, मन, दिन
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex

# (word, expected_tokens, note)
VERB_RETAIN = [
    ("गराउन",    ["g", "a", "r", "a:", "u", "n", "a"],     "garauna (causative infinitive)"),
    ("बनाउन",    ["b", "a", "n", "a:", "u", "n", "a"],     "banauna (make)"),
    ("जनाउन",    ["j", "a", "n", "a:", "u", "n", "a"],     "janauna (inform)"),
    ("आउन",      ["a:", "u", "n", "a"],                    "auna (to come)"),
    ("हुन",      ["h", "u", "n", "a"],                     "huna (to be)"),
    ("पुर्याउन", ["p", "u", "r", "y", "a:", "u", "n", "a"], "puryauna (make reach)"),
    ("ल्याउन",   ["l", "y", "a:", "u", "n", "a"],          "lyauna (to bring)"),
    ("हटाउन",    ["h", "a", "T", "a:", "u", "n", "a"],     "hatauna (to remove)"),
    ("मिलाउन",   ["m", "i", "l", "a:", "u", "n", "a"],     "milauna (to make match)"),
    ("खुलाउन",   ["kh", "u", "l", "a:", "u", "n", "a"],    "khulauna (to open)"),
    ("बढाउन",    ["b", "a", "Dh", "a:", "u", "n", "a"],    "badhauna (to increase)"),
    ("सिकाउन",   ["s", "i", "k", "a:", "u", "n", "a"],     "sikauna (to teach)"),
    ("उडाउन",    ["u", "D", "a:", "u", "n", "a"],          "udauna (to fly)"),
    ("पढाउन",    ["p", "a", "Dh", "a:", "u", "n", "a"],    "padhauna (to teach/read-caus.)"),
    # PIN UPDATE 2026-11-06 (owner ruling): खुवा is "khuwa", so its -उन
    # causative inherited /w/ when the vowel+वा -> /w/ rule was generalised to
    # medial position. This pin tests the -उन FINAL SCHWA retention, not the व;
    # the /b/ value was a capture of the engine-of-the-day, not an ear ruling.
    ("खुवाउन",   ["kh", "u", "w", "a:", "u", "n", "a"],    "khuwauna (to feed)"),
    ("देखाउन",   ["d", "e", "kh", "a:", "u", "n", "a"],    "dekhauna (to show)"),
    ("नुहाउन",   ["n", "u", "h", "a:", "u", "n", "a"],     "nuhauna (to bathe)"),
]

# Dead virama forms must DELETE.
DEAD_DELETE = [
    ("आउन्",   ["a:", "u", "n"]),
    ("हुन्",   ["h", "u", "n"]),
    ("गराउन्", ["g", "a", "r", "a:", "u", "n"]),
    ("बनाउन्", ["b", "a", "n", "a:", "u", "n"]),
    ("पुर्याउन्", ["p", "u", "r", "y", "a:", "u", "n"]),
    ("ल्याउन्", ["l", "y", "a:", "u", "n"]),
]

# Non-verbs must stay DELETE.
NON_VERB_DELETE = [
    ("साउन",  ["s", "a:", "u", "n"],  "month Shrawan"),
    ("फागुन", ["ph", "a:", "g", "u", "n"], "month Phagun"),
    ("उन",    ["u", "n"],              "pronoun he"),
    ("सुन",   ["s", "u", "n"],          "gold"),
    ("गुन",   ["g", "u", "n"],          "quality"),
    ("धुन",   ["dh", "u", "n"],         "tune"),
    ("जुन",   ["j", "u", "n"],          "which"),
    ("मन",    ["m", "a", "n"],          "heart"),
    ("दिन",   ["d", "i", "n"],          "day"),
]


def test_un_suffix_verbs_retain():
    lx = _lex.default()
    fails = []
    for word, expected, note in VERB_RETAIN:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)" % (word, toks, expected, note))
    assert not fails, "-उन verb retain failures: %s" % fails


def test_un_dead_forms_delete():
    lx = _lex.default()
    fails = []
    for word, expected in DEAD_DELETE:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s" % (word, toks, expected))
    assert not fails, "-उन dead-form failures: %s" % fails


def test_un_non_verbs_delete():
    lx = _lex.default()
    fails = []
    for word, expected, note in NON_VERB_DELETE:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)" % (word, toks, expected, note))
    assert not fails, "-उन non-verb failures: %s" % fails


if __name__ == "__main__":
    test_un_suffix_verbs_retain()
    test_un_dead_forms_delete()
    test_un_non_verbs_delete()
    print("ALL -उन SUFFIX CHECKS PASS.")
