# -*- coding: utf-8 -*-
"""Autonomous v4 CYCLE 3 (2026-11-16) - 6 attested spelling-variant repairs.

Generated from the hardened repetition promotion over 3 distinct ledger
cycles. Each target is a VERBATIM live Gold / independent governed reading.
Only SCHWA_DELETE_ONLY is admissible; VA /w/, schwa additions and the
cross-lexeme इष्ट<-ईस्ट proposal are hard-denied by committed guards.
Gold is EVIDENCE and was not touched. Every row is OVERRIDE, not ECHO,
with source_batch=auto_* so it can never become a later authority (R3).
"""
import io
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
BATCH = "auto_cycle_20261116_c3"

CASES = [
    ('आर्टिष्ट', 'a: r T i s T', 'आर्टिस्ट', 'SHT_ST', 'NATIVE'),
    ('पेष्ट', 'p e s T', 'पेस्ट', 'SHT_ST', 'GOLD_DERIVED'),
    ('फर्ष्ट', 'ph a r s T', 'फर्स्ट', 'SHT_ST', 'GOLD_DERIVED'),
    ('बिटकोईन', 'b i T k o i n', 'बिटकोइन', 'LONG_SHORT_I', 'GOLD_DERIVED'),
    ('राजपूत', 'r a: j p u t', 'राजपुत', 'LONG_SHORT_U', 'GOLD_DERIVED'),
    ('सिपमुलक', 's i p m u l a k', 'सीपमूलक', 'LONG_SHORT_I|LONG_SHORT_U', 'GOLD_DERIVED'),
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
def test_cycle3_variant_reads_like_its_live_authority(word, expected, authority, folds, source):
    assert _phones(word) == expected, word
    assert _phones(word) == _phones(authority), (word, authority)


@pytest.mark.parametrize("word,expected,authority,folds,source", CASES)
def test_cycle3_rows_are_overrides_with_frozen_safe_folds(word, expected, authority, folds, source):
    rows = {r[0]: r for r in _lex_rows()}
    r = rows[word]
    assert len(r) == 12
    assert r[0] not in _gold(), "Gold is evidence, never rewritten"
    assert r[1] == expected and r[2] != r[1], "must be OVERRIDE, not ECHO"
    assert r[3] == "LEXICAL_PRONUNCIATION"
    assert r[4] == "lexical_pronunciation"
    assert r[5] == BATCH and r[6] == "AUTO"
    assert r[7] == ("TRUE" if expected.endswith(" a") else "FALSE")
    assert r[8] == "TOKEN_OVERRIDE" and r[9] == "FULL_PRONUNCIATION"
    assert r[10] == source and source in ("NATIVE", "GOLD_DERIVED")
    assert all(f in ("LONG_SHORT_I", "LONG_SHORT_U", "SHT_ST")
               for f in folds.split("|"))
    assert _phones(word) == r[1]


def test_cycle3_cross_lexeme_proposal_stayed_held():
    assert _phones("\u0907\u0937\u094d\u091f") == "i s T a"
    assert _phones("\u0908\u0938\u094d\u091f") == "i s T"
    assert _phones("\u0907\u0937\u094d\u091f\u092e\u093f\u0924\u094d\u0930") == (
        "i s T a m i t r a")


def test_cycle3_row_count_and_no_duplicates():
    rows = _lex_rows()
    # (+14 strict review 20261205_194346)
    assert len(rows) == 14557, len(rows)
    assert sum(1 for r in rows if r[5] == BATCH) == 6
    assert sum(1 for r in rows if r[5] == "auto_cycle_20261116_c2") == 31
    assert sum(1 for r in rows if r[5].startswith("auto_cycle_20261112_c1")) == 8
    assert len({r[0] for r in rows}) == len(rows)
