# -*- coding: utf-8 -*-
"""
tests/test_vowel_initial_relational.py
======================================
Phase 3.9 of the 2026-09-14 engine review.

Six relational elements begin with a VOWEL:
    अगाडि  अघि  अनुरुप  अनुरूप  अनुसार  अन्तर्गत

They have no consonant to close the host's final schwa, so the host-final
vowel and the element-initial vowel can collide (unlike, say, सम्म or भन्दा,
where the element's initial consonant closes the host). The review asked for
these to be tested *separately* because a blanket rule for the consonant-
initial elements would not necessarily apply here.

This file pins the CURRENT contract and records the known Gold gaps so a
future change is visible. It does NOT assert the gaps are correct — they are
listed explicitly, mirroring the allowlist discipline.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import lexicon as _lex      # noqa: E402
from nspc.core import rules as _rules      # noqa: E402

ELEMENTS = ["अगाडि", "अघि", "अनुरुप", "अनुरूप", "अनुसार", "अन्तर्गत"]

# Representative compounds: vowel-final host, pronoun host, and a host that
# ends in a live consonant (where the collision happens).
PINNED = {
    "गर्नुअघि":    "g a r n u a gh i",     # vowel-final host: both vowels survive
    "त्यसअघि":     "t y a s a gh i",       # pronoun host
    "यसअघि":       "y a s a gh i",
    "अनुरूप":      "a n u r u p",
    "अनुरुप":      "a n u r u p",
    "अनुसार":      "a n u s a: r",
    "अन्तर्गत":    "a n t a r g a t",
    "मेरोअगाडि":   "m e r o a g a: D i",   # vowel-final host + अगाडि
    # Fixed 2026-09-15 (WS-C, gold overrides): the two former gaps below now
    # reproduce the Gold exactly.
    "वर्षअघि":     "b a r s a a gh i",
    "मध्यान्तरअघि": "m a dh y a: n t a r a gh i",
}

# Known engine-vs-Gold disagreements on this family. Currently EMPTY — the two
# entries (वर्षअघि, मध्यान्तरअघि) were fixed in the 2026-09-15 WS-C batch and
# moved to PINNED above. Kept as a mechanism: if a fix regresses, its row must
# reappear here, not be silently pinned.
KNOWN_GAPS = {}


def test_elements_are_registered():
    for el in ELEMENTS:
        assert el in _rules._RELATIONAL_ELEMENTS, \
            "vowel-initial relational element not registered: %s" % el


def test_pinned_contract():
    lx = _lex.default()
    bad = []
    for w, want in PINNED.items():
        got = " ".join(lx.process(w)[0])
        if got != want:
            bad.append((w, got, want))
    assert not bad, "vowel-initial relational contract changed: %s" % bad


def test_known_gaps_still_reproduce():
    """If a gap stops reproducing, the engine was (accidentally or
    deliberately) fixed — remove it from KNOWN_GAPS and assert the Gold value
    in PINNED instead."""
    lx = _lex.default()
    still = {}
    for w, (gold, engine) in KNOWN_GAPS.items():
        got = " ".join(lx.process(w)[0])
        if got == engine:
            still[w] = got
    fixed = sorted(set(KNOWN_GAPS) - set(still))
    assert not fixed, (
        "KNOWN_GAPS word(s) now match the engine no longer reproducing them; "
        "move to PINNED with the Gold value: %s" % fixed
    )


def test_gap_rows_match_the_authoritative_gold():
    """The Gold side of each KNOWN_GAPS entry must still equal the live Gold,
    so the recorded expectation cannot rot silently."""
    import csv
    from nspc.core import resources as _res
    with open(_res.gold_path(), encoding="utf-8") as f:
        rows = {r["word"]: " ".join((r.get("phones") or "").split())
                for r in csv.DictReader(f, delimiter="\t")}
    for w, (gold, _engine) in KNOWN_GAPS.items():
        assert w in rows, "KNOWN_GAPS word missing from Gold: %s" % w
        assert rows[w] == gold, \
            "Gold changed for %s: expected %r, gold has %r" % (w, gold, rows[w])


# Audit item 3.9 (CLOSED 2026-09-15): vowel-initial relational elements do NOT
# create an unnatural hard boundary — tokens are lists of strings and the
# host's realization is concatenated with the element's, so the host-final
# consonant and the element-initial vowel syllabify naturally. The Gold
# liaison cases are pinned above (वर्षअघि = barsa-aghi with BOTH vowels kept).
# A host whose standalone form RETAINS a final vowel and whose element is
# vowel-initial simply concatenates (गृह+griha + अगाडि+a-gaaDi =
# griha-aga:Di); where the element's vowel elides (अघि after a live-final
# host) there is no Gold authority contradicting it, so no vowel-onset guard
# is required.
LIAISON_CASES = {
    # host+element -> expected concatenated realization (Gold or rule)
    "घरअघि":       "gh a r a gh i",
    "घरअगाडि":     "gh a r a g a: D i",
    "रामअनुसार":   "r a: m a n u s a: r",
    "देशअन्तर्गत": "d e s a n t a r g a t",
}


def test_vowel_initial_liaison_is_smooth():
    lx = _lex.default()
    bad = []
    for w, want in LIAISON_CASES.items():
        got = " ".join(lx.process(w)[0])
        if got != want:
            bad.append((w, got, want))
    assert not bad, "vowel-initial liaison regression (3.9): %s" % bad


def test_vowel_initial_does_not_crash_or_loop():
    """Every vowel-initial relational element attaches to a dead-final and a
    live-final host without raising (3.9 safety)."""
    lx = _lex.default()
    for host in ("घर", "राम", "वर्ष", "गृह", "कमल"):
        for el in ELEMENTS:
            toks = lx.process(host + el)[0]
            assert toks, (host, el)

