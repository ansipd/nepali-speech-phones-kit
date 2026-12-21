# -*- coding: utf-8 -*-
"""Owner rulings 2026-12-10 (third batch).

1. गरिनः = "garina" — pinned as a word-specific lexicon reading. The
   2026-11-08 ruling that visarga is orthographically silent (WORDः == WORD)
   stays in force for every other word: गरिन is still "garin" and रामः is
   still "r a: m". This is a lexical fact about गरिनः, not a visarga rule
   change.
2. जंग = "j a ng g" (anusvara + ग, dead final); जङ्ग = "j a ng g a"
   (conjunct ङ्ग, inherent final /a/). The owner confirmed the distinction,
   so कमलजंग = "k a m a l j a ng g" is correct as produced.
3. कामरू is a corrupt token — never pin it, never pass it as correct.
"""
import io
import os

from nspc.core.text import phonemize_word
from tools import corrupt_words

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")


def phones(word):
    return " ".join(phonemize_word(word)["phones"].split())


def test_garinah_is_garina():
    assert phones("गरिनः") == "g a r i n a"


def test_visarga_stays_silent_for_other_words():
    # The 2026-11-08 ruling is untouched: only गरिनः is pinned.
    assert phones("गरिन") == "g a r i n"
    assert phones("रामः") == "r a: m"


def test_jang_vs_jangga():
    assert phones("जंग") == "j a ng g"
    assert phones("जङ्ग") == "j a ng g a"
    assert phones("कमलजंग") == "k a m a l j a ng g"


def test_garinah_pinned_in_lexicon_and_not_gold():
    lex = {}
    for ln in io.open(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"),
                      encoding="utf-8"):
        q = ln.rstrip("\n").split("\t")
        if len(q) > 1 and not q[0].startswith("#"):
            lex[q[0]] = q[1]
    assert lex["गरिनः"] == "g a r i n a"
    gold_words = set()
    for ln in io.open(GOLD, encoding="utf-8-sig"):
        q = ln.rstrip("\n").split("\t")
        if len(q) > 1 and q[0].isdigit():
            gold_words.add(q[1])
    assert "गरिनः" not in gold_words


def test_kanmaru_registered_corrupt():
    assert "कामरू" in corrupt_words.load()
