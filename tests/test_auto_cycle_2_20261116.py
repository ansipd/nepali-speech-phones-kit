# -*- coding: utf-8 -*-
"""Autonomous v4 CYCLE 2 (2026-11-16) - 31 attested spelling-variant repairs.

Executed under the owner's 2026-11-12 directive: lead autonomously, no
owner involvement. Discovery is the read-only repetition promotion loop
(20261116_cycle2_proposals.tsv, 2 ledger cycles). Every target is a VERBATIM
copy of a live Gold row or an independent governed NATIVE / GOLD_DERIVED
pin in the same attested spelling-variant group. Only SCHWA_DELETE_ONLY is
admissible: /b/ -> /w/ leaps, schwa additions and VA_EXCEPTION authorities
are hard-denied by the committed 11-12 guard.

Gold is EVIDENCE and was not touched. No systemic rule was introduced.
The 31 rows are OVERRIDE, not ECHO, and source_batch=auto_* so a later
cycle can never launder them into evidence (R3).
"""
import io
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
BATCH = "auto_cycle_20261116_c2"

CASES = [
    ('राजनिति', 'r a: j n i t i', 'राजनीति', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('राजनिती', 'r a: j n i t i', 'राजनीति', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('राजनितिक', 'r a: j n i t i k', 'राजनीतिक', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('राजनीतीक', 'r a: j n i t i k', 'राजनीतिक', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('यूक्रेन', 'y u k r e n', 'युक्रेन', 'LONG_SHORT_U', 'NATIVE'),
    ('राजदुत', 'r a: j d u t', 'राजदूत', 'LONG_SHORT_U', 'GOLD_DERIVED'),
    ('दुरसञ्चार', 'd u r s a n c a: r', 'दूरसञ्चार', 'LONG_SHORT_U', 'GOLD_DERIVED'),
    ('धनकूटा', 'dh a n k u T a:', 'धनकुटा', 'LONG_SHORT_U', 'GOLD_DERIVED'),
    ('लोकप्रीय', 'l o k p r i y a', 'लोकप्रिय', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('छानबीन', 'ch a: n b i n', 'छानबिन', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('लोकतान्त्रीक', 'l o k t a: n t r i k', 'लोकतान्त्रिक', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('उद्यमशिलता', 'u d y a m s i l t a:', 'उद्यमशीलता', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('हेडलाईन', 'h e D l a: i n', 'हेडलाइन', 'LONG_SHORT_I', 'NATIVE'),
    ('कुटपीट', 'k u T p i T', 'कुटपिट', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('ललितपूर', 'l a l i t p u r', 'ललितपुर', 'LONG_SHORT_U', 'GOLD_DERIVED'),
    ('विशेषगरि', 'b i s e s g a r i', 'विशेषगरी', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('आइसिएफसि', 'a: i s i y e ph s i', 'आइसिएफसी', 'LONG_SHORT_I', 'NATIVE'),
    ('आईसिएफसी', 'a: i s i y e ph s i', 'आइसिएफसी', 'LONG_SHORT_I', 'NATIVE'),
    ('ईन्चार्ज', 'i n c a: r j', 'इन्चार्ज', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('ईन्टरनेसनल', 'i n T a r n e s n a l', 'इन्टरनेसनल', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('उत्पादनशिल', 'u t p a: d a n s i l', 'उत्पादनशील', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('मुल्यांकन', 'm u l y a: ng k a n', 'मूल्यांकन', 'LONG_SHORT_U', 'GOLD_DERIVED'),
    ('संवेदनशिल', 's a m b e d a n s i l', 'संवेदनशील', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('मजबूत', 'm a j b u t', 'मजबुत', 'LONG_SHORT_U', 'GOLD_DERIVED'),
    ('संवेदनशिलता', 's a m b e d a n s i l t a:', 'संवेदनशीलता', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('दौडधूप', 'd au D dh u p', 'दौडधुप', 'LONG_SHORT_U', 'GOLD_DERIVED'),
    ('उत्पादनमुलक', 'u t p a: d a n m u l a k', 'उत्पादनमूलक', 'LONG_SHORT_U', 'GOLD_DERIVED'),
    ('यसबिच', 'y a s b i c', 'यसबीच', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('डीपसीक', 'D i p s i k', 'डिपसिक', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('फलस्वरुप', 'ph a l s w a r u p', 'फलस्वरूप', 'LONG_SHORT_U', 'GOLD_DERIVED'),
    ('घटनाबिच', 'gh a T n a: b i c', 'घटनाबीच', 'LONG_SHORT_I', 'GOLD_DERIVED'),
]


def _phones(w):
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


@pytest.mark.parametrize("word,expected,authority,folds,source", CASES)
def test_cycle2_variant_reads_like_its_live_authority(word, expected, authority, folds, source):
    assert _phones(word) == expected, word
    assert _phones(word) == _phones(authority), (word, authority)


@pytest.mark.parametrize("word,expected,authority,folds,source", CASES)
def test_cycle2_rows_are_overrides_with_frozen_safe_folds(word, expected, authority, folds, source):
    rows = {r[0]: r for r in _lex_rows()}
    r = rows[word]
    assert len(r) == 12
    assert r[0] not in _gold(), "Gold is evidence, never rewritten"
    assert r[1] == expected and r[2] != r[1], "must be OVERRIDE, not ECHO"
    assert r[3] == "LEXICAL_PRONUNCIATION"
    assert r[4] == "lexical_pronunciation", "is_loanword stays 5345"
    assert r[5] == BATCH and r[6] == "AUTO"
    assert r[7] == ("TRUE" if expected.endswith(" a") else "FALSE")
    assert r[8] == "TOKEN_OVERRIDE" and r[9] == "FULL_PRONUNCIATION"
    assert r[10] == source and source in ("NATIVE", "GOLD_DERIVED")
    assert all(f in ("LONG_SHORT_I", "LONG_SHORT_U", "SHT_ST")
               for f in folds.split("|"))
    assert _phones(word) == r[1], "pin does not hold on the production path"


def test_cycle2_row_count_and_no_duplicates():
    rows = _lex_rows()
    assert len(rows) == 14557, len(rows)  # 9728 + 6 Cycle 3 pins + 2 daily batch 001 (+14 strict review 20261205_194346)
    cycle = [r for r in rows if r[5] == BATCH]
    assert len(cycle) == 31, len(cycle)
    assert len({r[0] for r in rows}) == len(rows)
    assert sum(1 for r in rows if r[5].startswith("auto_cycle_20261112_c1")) == 8
