# -*- coding: utf-8 -*-
"""Owner rulings 2026-12-05 — infinitive ``-नु`` schwa, plus the follow-up
sample rulings (अवश्मेध KEEP, कामरू = place name).

The verb infinitive ``...C+नु`` is a separate morpheme, so the root-final
consonant keeps its inherent /a/:

    चिप्लनु  ciplanu   (owner's explicit ruling; was c i p l n u)
    फिस्लनु  phislanu
    सम्झनु   samjhanu
    निस्कनु  niskanu
    उम्कनु   umkanu
    निक्लनु  niklanu

A DEAD root is unaffected: गर्नु/बोल्नु/चल्नु have an explicit virama before
नु, so no schwa is ever inserted. The four Gold words of this shape
(चाहनु, धनु, रहनु, गरिरहनु) must keep their existing readings too.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from nspc.core.text import phonemize_word  # noqa: E402


def _p(word):
    return " ".join(phonemize_word(word)["tokens"])


# Infinitive roots (root-final inherent /a/ must surface).
_RETAIN = {
    "चिप्लनु": "c i p l a n u",
    "फिस्लनु": "ph i s l a n u",
    "सम्झनु": "s a m jh a n u",
    "निस्कनु": "n i s k a n u",
    "उम्कनु": "u m k a n u",
    "निक्लनु": "n i k l a n u",
}

# Dead roots: virama before नु means no vowel, unchanged by the ruling.
_DEAD = {
    "गर्नु": "g a r n u",
    "बोल्नु": "b o l n u",
    "चल्नु": "c a l n u",
}

# Gold family of the same shape: must stay exactly as Gold (Layer 1).
_GOLD = {
    "चाहनु": "c a: h a n u",
    "धनु": "dh a n u",
    "रहनु": "r a h a n u",
    "गरिरहनु": "g a r i r a h a n u",
}


def test_infinitive_root_keeps_schwa():
    for word, expected in _RETAIN.items():
        assert _p(word) == expected, (word, _p(word), expected)


def test_dead_root_infinitive_unchanged():
    for word, expected in _DEAD.items():
        assert _p(word) == expected, (word, _p(word), expected)


def test_gold_infinitive_family_unchanged():
    for word, expected in _GOLD.items():
        assert _p(word) == expected, (word, _p(word), expected)


def test_avashmedh_kept_as_written():
    # Owner ruling 2026-12-05: अवश्मेध is the attested spelling (a variant of
    # अश्वमेध) and reads a w a s m e dh. Do NOT "correct" it to अश्वमेध.
    assert _p("अवश्मेध") == "a w a s m e dh"


def test_place_name_kamaru_is_corrupt_not_pinned():
    # Owner ruling 2026-12-10, re-confirmed 2026-12-15: कामरू is a corrupt
    # token (not a Nepali word). The stale round_20261129 pin
    # (k a: m r u) was retired on 2026-12-15, so the surface now falls
    # through to the rules and must never be re-pinned. The canonical form
    # कामरूप is governed and stays exact.
    from tools import corrupt_words
    assert "कामरू" in corrupt_words.load()
    assert _p("कामरूप") == "k a: m r u p"
    assert _p("कामरू") == "k a: m a r u"  # rules path, not a lexicon pin
