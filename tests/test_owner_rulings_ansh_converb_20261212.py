# -*- coding: utf-8 -*-
"""Owner ruling 2026-12-12: anusvara suffix and converb absolutive /a/.

The owner supplied the exact target phones and confirmed they are correct:

  Anusvara (suffix अंश/वंश -> dental n, final /a/ retained)
    अंश      a n s a
    वंश      b a n s a
    अधिकांश  a dh i k a: n s a
    आयांश    a: y a: n s a
    वेदांश   b e d a: n s a
    गौवंश    g au b a n s a
    राजांश   r a: j a: n s a

  Converb -एर (absolutive keeps the final /a/)
    गएर     g a e r a
    गरेर    g a r e r a
    छुपेर   ch u p e r a
    खिस्केर kh i s k e r a
    उम्केर  u m k e r a
    टुंगेर  T u ng g e r a

Mechanism (deliberately NOT one blanket rule):
  * The ंश class is lexically mixed in Gold and the governed lexicon
    (सारांश = m, विध्वंश = n, गोपालवंश = m but विध्वंश = n, and
    अन्तरध्वंश has no final /a/). A blanket "ंश -> n + retain" rule would
    contradict pinned rows, so the four still-wrong compounds are explicit
    owner-confirmed lexicon rows.
  * The converb class IS productive: छुप/खिस्क/उम्क/टुंग are verb stems, so
    adding them to _PARTICIPLE_CONVERB_STEMS fixes every -एर form by rule
    (verified: zero Gold and zero governed rows use these stems).
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nspc.core.text import phonemize_text  # noqa: E402
from nspc.core.u5_reference import _PARTICIPLE_CONVERB_STEMS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _tokens(word):
    return " ".join(x for o in phonemize_text(word) for x in o["phones"].split())


def _rows():
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        return [ln.rstrip("\n").split("\t") for ln in fh
                if ln.strip() and not ln.startswith("#")]


ANUSVARA = {
    "अंश": "a n s a",
    "वंश": "b a n s a",
    "अधिकांश": "a dh i k a: n s a",
    "आयांश": "a: y a: n s a",
    "वेदांश": "b e d a: n s a",
    "गौवंश": "g au b a n s a",
    "राजांश": "r a: j a: n s a",
}

CONVERB = {
    "गएर": "g a e r a",
    "गरेर": "g a r e r a",
    "छुपेर": "ch u p e r a",
    "खिस्केर": "kh i s k e r a",
    "उम्केर": "u m k e r a",
    "टुंगेर": "T u ng g e r a",
}

NEW_ANUSVARA_ROWS = ("आयांश", "वेदांश", "गौवंश", "राजांश")
NEW_CONVERB_STEMS = ("छुप", "खिस्क", "उम्क", "टुंग")


def test_anusvara_readings_are_exact():
    for w, want in ANUSVARA.items():
        assert _tokens(w) == want, "%s: want %r got %r" % (w, want, _tokens(w))


def test_converb_readings_are_exact():
    for w, want in CONVERB.items():
        assert _tokens(w) == want, "%s: want %r got %r" % (w, want, _tokens(w))


def test_converbs_are_fixed_by_stem_rule_not_per_word():
    for stem in NEW_CONVERB_STEMS:
        assert stem in _PARTICIPLE_CONVERB_STEMS, stem
    # the rule, not a row, is what makes the four converbs retain /a/
    for w in ("छुपेर", "खिस्केर", "उम्केर", "टुंगेर"):
        assert w not in {r[0] for r in _rows()}, "%s should not be a pin" % w


def test_anusvara_compounds_are_owner_confirmed_rows():
    rows = {r[0]: r for r in _rows()}
    for w in NEW_ANUSVARA_ROWS:
        r = rows[w]
        assert r[1] == ANUSVARA[w], (w, r[1])
        assert r[6] == "YES", w            # native_verified
        assert r[8] == "TOKEN_OVERRIDE", w
        assert r[9] == "FULL_PRONUNCIATION", w


def test_mixed_class_is_not_forced_to_one_nasal():
    """Owner confirmed n for these; existing m rows must stay m."""
    assert _tokens("सारांश") == "s a: r a: m s a"
    assert _tokens("गोपालवंश") == "g o p a: l a b a m s a"
    assert _tokens("विध्वंश") == "b i dh w a n s a"


def test_lexicon_census():
    rows = _rows()
    assert len(rows) == 14557, ("governed data row count moved", len(rows))
    words = [r[0] for r in rows]
    assert len(set(words)) == len(words), "duplicate lexicon word rows"
