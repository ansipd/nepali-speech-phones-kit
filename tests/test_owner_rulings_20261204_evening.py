# -*- coding: utf-8 -*-
"""Owner rulings 2026-12-04 evening — संग spelling fold.

1. ॉ / ॅ are HINDI candra matras, NOT Nepali (owner, 2026-12-04 late:
   "बॉबी is hindi.....esp बॉ the above sign is hindi nepali has ँ zero
   occurence as it is hindi"). A candra->o/e mapping that briefly existed
   earlier the same day was removed from MATRA_TO_VOWEL; there is no
   candra test because it is not Nepali. Nepali nasalisation uses ँ.

2. "संग Is incorrect spelling of सँग" (owner, 2026-12-04). The engine folds
   word-final संग -> सँग so the sanctioned सँग join behavior owns it:
   घरसंग = घरसँग = gh a r s a~ g a ("ghar sanga and gharsanga", owner).
   Lexical प्रसंग / सत्संग / असंग are guarded (Sanskrit सङ्ग, not the
   postposition); संगठन/संगीत/संगम are untouched (fold is word-final only).
"""
import pytest


def _phones(w):
    from nspc.core.text import phonemize_text
    return " ".join(
        " ".join(str(r.get("phones", "")).split())
        for r in phonemize_text(w)
    ).strip()


@pytest.mark.parametrize("word,expected", [
    ("संग", "s a~ g a"),
    ("घरसंग", "gh a r s a~ g a"),
    ("सरकारसंग", "s a r k a: r s a~ g a"),
    ("हामीसंग", "h a: m i s a~ g a"),
    ("परिवारसंग", "p a r i b a: r s a~ g a"),
])
def test_sang_folds_to_sanga(word, expected):
    assert _phones(word) == expected


@pytest.mark.parametrize("word,host", [
    ("संग", ""),
    ("घरसंग", "घर"),
    ("सरकारसंग", "सरकार"),
    ("हामीसंग", "हामी"),
])
def test_sang_equals_sanga_reading(word, host):
    """The fold must be exactly the सँग reading, nothing else."""
    assert _phones(word) == _phones(host + "सँग")


@pytest.mark.parametrize("word,expected", [
    ("प्रसंग", "p r a s a ng g"),
    ("सत्संग", "s a t s a ng g"),
    ("असंग", "a s a ng g"),
    ("संगठित", "s a ng g a Th i t"),
    ("संगीत", "s a ng g i t"),
])
def test_lexical_sang_guarded(word, expected):
    assert _phones(word) == expected
