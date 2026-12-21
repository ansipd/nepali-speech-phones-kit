# -*- coding: utf-8 -*-
"""Owner-approved acronym batch, 2026-12-09 (gate ACRONYM4_20261209).

Narrow form: the general detector stays greedy with a >= 3-unit threshold so
the validated-text pin आरजेडी = `a: r a j e D i` cannot move. The observed
ISCSI defect and the attested two-letter acronyms are curated instead.
"""
import pytest

from nspc.core.text import phonemize_word


@pytest.mark.parametrize("word,expected", [
    ("आईएससीएससी", "a: i e s s i e s s i"),   # ISCSI (was ...e s a s i)
    ("आरसी", "a: r s i"),                      # RC
    ("एमटी", "e m T i"),                       # MT
    ("एमटीको", "e m T i k o"),                 # MT + को
    ("एमटीबाट", "e m T i b a: T a"),           # MT + बाट
    ("एमटीका", "e m T i k a:"),               # MT + का
    ("एलसीमार्फत", "e l s i m a: r ph a t"),   # LC + मार्फत
    ("एफजेड", "e ph j e D"),                   # FZ
    ("एक्सटी", "e k s T i"),                   # XT
    ("एमबी", "e m b i"),                       # MB
    ("टीबी", "T i b i"),                       # TB
    ("बीएस", "b i e s"),                       # BS
    ("एससी", "e s s i"),                       # SC
    ("एसी", "e s i"),                          # AC
])
def test_curated_acronyms(word, expected):
    assert phonemize_word(word)["phones"] == expected


def test_arjedi_pin_unchanged():
    # Validated-text v22 pin: changing this needs an owner ruling.
    assert phonemize_word("आरजेडी")["phones"] == "a: r a j e D i"


@pytest.mark.parametrize("word,expected", [
    ("जेठ", "j e Th"),
    ("पीडा", "p i D a:"),
    ("केरा", "k e r a:"),
    ("आइतबार", "a: i t a b a: r"),
])
def test_native_words_not_reclassified(word, expected):
    # The >= 3-unit threshold must keep short native words off the acronym path.
    assert phonemize_word(word)["phones"] == expected
