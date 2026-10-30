# -*- coding: utf-8 -*-
"""
tests/test_place_name_suffixes.py
=================================
Place-name suffix families (owner audit 2026-09-20).

The -गन्ज place suffix (Birgunj, Nepalgunj) closes the host's final schwa and
drops the suffix's own final /a/.  Its spelling variants -गञ्ज (palatal) and
-गंज (anusvara) must behave identically, and the -गढी variant -गढ likewise.

Covered by the curated _COMPOUND_SUFFIXES join and the C5 -न्ज/-ञ्ज loan-coda
branch in u5_reference.

Suffixes already covered elsewhere are asserted too:
  पुर (भरतपुर), नगर (विराटनगर), गढी (पर्सागढी), बजार (हाटबजार).
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core.rules import g2p  # noqa: E402

# Host-final schwa closes; suffix closes too.
CLOSE = {
    "नेपालगन्ज": "n e p a: l g a n j",
    "वीरगन्ज": "b i r g a n j",
    "नेपालगञ्ज": "n e p a: l g a n j",
    "कप्तानगञ्ज": "k a p t a: n g a n j",
    "नेपालगंज": "n e p a: l g a n j",
    "कप्तानगंज": "k a p t a: n g a n j",
    "चितवनगढ": "c i t a b a n g a Dh",
    "भरतपुर": "bh a r a t p u r",
    "ललितपुर": "l a l i t p u r",
    "विराटनगर": "b i r a: T n a g a r",
    "कृष्णनगर": "k ri s N a n a g a r",
    "पर्सागढी": "p a r s a: g a Dh i",
    "हाटबजार": "h a: T b a j a: r",
}

# Non-final occurrences / native words containing the -ञ्ज sequence must be
# untouched (only word-final ञ्ज closes).
CONTROLS = {
    "गञ्ज": "g a n j",
    "सञ्जाल": "s a n j a: l",
    "व्यञ्जन": "b y a n j a n",
    "मञ्च": "m a n c",
}


def _ph(w):
    return " ".join(g2p(w)[0])


def test_place_name_suffixes_close_host():
    fails = [(w, _ph(w), v) for w, v in CLOSE.items() if _ph(w) != v]
    assert not fails, "place-name suffix host-drop regressed: %s" % fails


def test_place_name_suffix_controls_untouched():
    fails = [(w, _ph(w), v) for w, v in CONTROLS.items() if _ph(w) != v]
    assert not fails, "place-name control regressed: %s" % fails
