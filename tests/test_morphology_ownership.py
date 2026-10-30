# -*- coding: utf-8 -*-
"""
tests/test_morphology_ownership.py
=====================================================================
Phase 7 — morphology-ownership / boundary-hygiene tests.

Pins the promoted पति taxonomy cleanup and the CURRENT (shadow-stage)
boundary behavior, keeping desired-but-unpromoted invariants as xfail.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _here)
sys.path.insert(0, os.path.join(_here, ".."))

import pytest
from nspc import phonemize_word
from nspc.core import rules as R

POST_SET = {k for k, v in R._SUFFIX_BEHAVIORS.items()
            if v.get("type") == "postposition"}


def meta(w):
    return phonemize_word(w)


# 1. ग्रसित must not be parsed as ग्र + सित (phones pinned; tag still
#    contaminated until boundary validation is promoted).
def test_grasit_whole_word_phones():
    assert meta("ग्रसित")["phones"] == "g r a s i t"
    assert meta("ग्रसित")["branch"] in ("LEX", "LEX-SCHWA")


def test_grasit_no_false_post_tag():
    """PROMOTED: ownership layer rejects the ग्र+सित coincidence."""
    assert meta("ग्रसित")["tags"]["morph_boundary"] == "none"


# 2. नासिका: no false का boundary.
def test_nasika_whole_word_phones():
    assert meta("नासिका")["phones"] == "n a: s i k a:"


def test_nasika_no_false_post_tag():
    """PROMOTED: नासिका is on the tiny audited VIBHAKTI lexical-blocker list."""
    assert meta("नासिका")["tags"]["morph_boundary"] == "blocked"


# 3. राष्ट्रपति: NOT host+productive-postposition (fixed by पति cleanup).
def test_rashtrapati_not_postposition_phrase():
    r = meta("राष्ट्रपति")
    assert r["tags"]["post"] is False
    assert "पति" not in POST_SET


# 4. पति family phones unchanged after taxonomy fix + tags clean.
@pytest.mark.parametrize("word,phones", [
    ("दलपति", "d a l p a t i"),
    ("सभापति", "s a bh a: p a t i"),
    ("सम्पति", "s a m p a t i"),
    ("राष्ट्रपति", "r a: s T r a p a t i"),
    ("पशुपति", "p a s u p a t i"),
    ("गणपति", "g a N p a t i"),
])
def test_pati_family_promotion(word, phones):
    r = meta(word)
    assert r["phones"] == phones, f"{word}: {r['phones']}"
    assert r["tags"]["post"] is False


# 5. standalone प्रति remains lexical-capable (no forced X+प्रति behavior).
def test_standalone_prati_lexical_capable():
    r = meta("प्रति")
    assert r["phones"] == "p r a t i"
    # no join/composition machinery fires on the bare word
    assert r["source"] == "rule"


# 6. genuine relational प्रति: the परिवार morph-stem row was REMOVED
#    (2026-09-13, gold b per user ruling 2026-09-12), so the former
#    C6-vs-MORPH routing lottery is gone — both route C6 uniformly.
def test_prati_branch_lottery_pin():
    b1 = meta("संसदप्रति")["branch"]
    b2 = meta("परिवारप्रति")["branch"]
    assert b1 == b2  # uniform C6 (2026-09-13: lottery closed)


# 7. host-preservation for existing postpositions (dead & live).
def test_relational_host_preservation():
    assert meta("नेपालको")["phones"] == "n e p a: l k o"   # dead stays dead
    assert meta("मलाई")["phones"] == "m a l a: i"          # live stays live


# 8. branch determinism within one morphology class: all pure-पति compounds
#    share ONE branch class now (no postpos/compound split luck).
@pytest.mark.parametrize("w", ["दलपति", "सभापति", "सम्पति",
                               "राष्ट्रपति", "पशुपति", "गणपति"])
def test_pati_family_single_branch(w):
    assert meta(w)["branch"] == "C6"


# ------------------------------------------------------------------
# Promotion additions (2026-08-25): boundary gate + relational प्रति
# ------------------------------------------------------------------

def test_low_frequency_vibhakti_host_still_productive():
    """खित्का has corpus frequency 1 — VIBHAKTI must stay raw so even
    unseen/low-frequency hosts take productive case suffixes."""
    r = meta("खित्कामा")
    assert r["phones"] == "kh i t k a: m a:"
    assert r["tags"]["post"] is True


def test_unseen_vibhakti_host_gate_unit():
    """Direct ownership-layer proof: a completely unattested well-formed
    host still classifies as productive VIBHAKTI (no over-gating)."""
    from nspc.core import boundary as B
    assert B.classify("करनालीको") == "vibhakti"


def test_relational_prati_classification_and_preservation():
    """Gated प्रति: tag + host-state preservation for dead AND live hosts."""
    for w, h in [("संसदप्रति", "संसद"),        # dead-final host
                 ("जनताप्रति", "जनता")]:       # live-final host
        ht = meta(h)["tokens"]
        ct = meta(w)["tokens"]
        assert ct[:len(ht)] == ht and ct[len(ht):] == ["p", "r", "a", "t", "i"]
        assert meta(w)["tags"]["relational"] is True
        assert meta(w)["tags"]["post"] is False


def test_standalone_prati_lexical_not_relational():
    r = meta("प्रति")
    assert r["phones"] == "p r a t i"
    assert r["tags"]["relational"] is False


def test_false_relational_coincidence_rejected():
    """ग्रसित: host fragment ग्र can never own the सित boundary; the word
    keeps whole-word scoped-schwa processing with 'none' ownership."""
    r = meta("ग्रसित")
    assert r["tags"]["morph_boundary"] == "none"
    assert r["tags"]["relational"] is False
    assert r["phones"] == "g r a s i t"


def test_prati_determinism():
    a = meta("सरकारप्रति")
    b = meta("सरकारप्रति")
    assert a["tokens"] == b["tokens"]
    assert a["branch"] == b["branch"]
    assert a["tags"] == b["tags"]
