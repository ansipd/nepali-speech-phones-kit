# -*- coding: utf-8 -*-
"""Autonomous v4 CYCLE 1 (2026-11-12) - 8 attested spelling-variant repairs.

This is the FIRST cycle executed under the owner's "you will lead the engine
to production readiness ... apply fixes autonomously ... you shouldnt involve
me anywhere" directive. No owner question was asked and none is needed: every
decision below is fixed in `20261112_invariant_registry.json` (frozen) and
`20261112_autonomous_plan_v4.md`.

BOUNDED ORACLE. The cycle may not invent a pronunciation. Each target is a
VERBATIM COPY of a live Gold row or an independent governed owner-ear /
GOLD_DERIVED pin inside the SAME attested spelling-variant group. Invariant
I1 = owner ruling 2026-11-07 "all attested spelling variants are correct and
the engine must address all". Only fold classes LONG_SHORT_I, LONG_SHORT_U and
SHT_ST are in the frozen safe set; VISARGA, GEMINATE_RT, CHANDRABINDU,
E_VS_AI and LAI_VS_LAAI are held.

Gold is EVIDENCE and was not touched. No systemic rule was introduced: loan
material gets one governed row per word. Incorrect spellings stay out of scope
(owner 2026-11-12, ec67316). The 8 rows are OVERRIDE, not ECHO:
`verified_phones != engine_phones`, and `source_batch` starts with `auto_`
so a later cycle can never launder them into "evidence" (R3).

Acceptance required: fresh-interpreter full-corpus A/B over 205,504 words with
every changed row classified, AIV strictly down, WAIV not up, frozen
quarantine hash unchanged, four-layer gate PASS, and v4 ledger ACCEPT.
"""
import io
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")

SHORT_DAT = "\u0932\u093e\u0907"   # लाइ
LONG_DAT = "\u0932\u093e\u0908"    # लाई


def _phones(w):
    """Production reading, ALL token occurrences joined."""
    from nspc.core.text import phonemize_text
    return " ".join(
        " ".join(str(r.get("phones", "")).split())
        for r in phonemize_text(w)
    ).strip()


def _lex_rows():
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        return [ln.rstrip("\r\n").split("\t") for ln in fh
                if ln.strip() and not ln.startswith("#")]


def _gold():
    d = {}
    with io.open(GOLD, encoding="utf-8-sig") as fh:
        for line in fh:
            p = line.rstrip("\r\n").split("\t")
            if p and p[0].isdigit():
                d[p[1]] = p[2]
    return d


@pytest.mark.parametrize("word,expected", [
    ("\u0906\u0907\u0938\u0940\u090f\u092b\u0938\u0940", "a: i s i y e ph s i"),
    ("\u0906\u0908\u0938\u0940\u090f\u092b\u0938\u0940", "a: i s i y e ph s i"),
    ("\u0915\u092e\u094d\u092f\u0941\u0928\u093f\u0937\u094d\u091f", "k a m y u n i s T"),
    ("\u0924\u094d\u092f\u0938\u092a\u091b\u0940", "t y a s p a ch i"),
    ("\u092b\u0947\u0938\u092c\u0942\u0915", "ph e s b u k"),
    ("\u092c\u093e\u0917\u092e\u0924\u093f", "b a: g m a t i"),
    ("\u0930\u093e\u091c\u0928\u0940\u0924\u0940", "r a: j n i t i"),
    ("\u0938\u0930\u0938\u092b\u093e\u0908", "s a r s a ph a: i"),
])
def test_cycle1_variant_reads_like_its_attested_authority(word, expected):
    assert _phones(word) == expected, word


@pytest.mark.parametrize("word,authority", [
    ("\u0906\u0907\u0938\u0940\u090f\u092b\u0938\u0940", "\u0906\u0907\u0938\u093f\u090f\u092b\u0938\u0940"),
    ("\u0906\u0908\u0938\u0940\u090f\u092b\u0938\u0940", "\u0906\u0907\u0938\u093f\u090f\u092b\u0938\u0940"),
    ("\u0915\u092e\u094d\u092f\u0941\u0928\u093f\u0937\u094d\u091f", "\u0915\u092e\u094d\u092f\u0941\u0928\u093f\u0938\u094d\u091f"),
    ("\u0924\u094d\u092f\u0938\u092a\u091b\u0940", "\u0924\u094d\u092f\u0938\u092a\u091b\u093f"),
    ("\u092b\u0947\u0938\u092c\u0942\u0915", "\u092b\u0947\u0938\u092c\u0941\u0915"),
    ("\u092c\u093e\u0917\u092e\u0924\u093f", "\u092c\u093e\u0917\u092e\u0924\u0940"),
    ("\u0930\u093e\u091c\u0928\u0940\u0924\u0940", "\u0930\u093e\u091c\u0928\u0940\u0924\u093f"),
    ("\u0938\u0930\u0938\u092b\u093e\u0908", "\u0938\u0930\u0938\u092b\u093e\u0907"),
])
def test_cycle1_spelling_variants_are_schwa_and_phone_identical(word, authority):
    """I1 parity: both attested spellings must now read identically."""
    assert _phones(word) == _phones(authority), (word, authority)


def test_cycle1_rows_are_real_overrides_and_never_become_authorities():
    rows = _lex_rows()
    assert len(rows) == 14557, len(rows)  # 9728 + 6 Cycle 3 pins + 2 daily batch 001 (+14 strict review 20261205_194346)
    cycle = [r for r in rows if r[5].startswith("auto_cycle_20261112_c1")]
    assert len(cycle) == 8, len(cycle)
    gold = _gold()
    for r in cycle:
        assert len(r) == 12
        assert r[0] not in gold, "Gold is evidence, never rewritten"
        assert r[1] != r[2], "ECHO: verified_phones must differ from engine_phones"
        assert r[8] == "TOKEN_OVERRIDE"
        assert r[10] in ("NATIVE", "GOLD_DERIVED"), r[10]
        assert r[4] == "lexical_pronunciation", "is_loanword count must stay 5345"
        assert _phones(r[0]) == r[1], "pin does not hold on the production path"
    # no duplicate governed words
    words = [r[0] for r in rows]
    assert len(set(words)) == len(words)


def test_cycle1_did_not_touch_unsafe_classes_or_incorrect_spellings():
    """The frozen denylist and the 11-12 misspelling ruling still hold."""
    assert _phones("\u090f\u0928\u0932\u093e\u0907") == "e n l a: i"
    assert _phones("\u0910\u0928\u0932\u093e\u0908") == "ai n l a: i"
    assert _phones("\u092a\u0941\u0928") == "p u n"
    assert _phones("\u092a\u0941\u0928\u0903") == "p u n a"
    # कार्तिक / कात्तिक is a REAL cluster difference, never merged.
    assert _phones("\u0915\u093e\u0930\u094d\u0924\u093f\u0915") != \
           _phones("\u0915\u093e\u0924\u094d\u0924\u093f\u0915")
    # 81-word dative invariant: attested short/long pairs stay schwa-neutral.
    assert _phones("\u0935\u093f\u0937\u092f" + SHORT_DAT) == \
           _phones("\u0935\u093f\u0937\u092f" + LONG_DAT)


def test_cycle1_gold_and_loan_census_unchanged():
    # 2026-12-05: sibling merge adopted 5 owner-approved Gold rows
    # (ids 3686..3690): बिजनेस, ब्रेनवास, वारेन, गृहकार्य, व्यवसायिक.
    assert len(_gold()) == 3721
    rows = _lex_rows()
    assert sum(1 for r in rows if r[4] == "is_loanword") == 5345
