# -*- coding: utf-8 -*-
"""Focused acceptance cases for the scoped Swar text backport.

The donor file and review trail supply recognition ideas, not a replacement
G2P or phone inventory. Cases borrowed from measured Swar behaviour are called
out in comments; structural states are exercised directly, not inferred from a
README's accuracy claim.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import mixed_script as M
from nspc.core import structured_text as S
from nspc.core import text as T
from nspc.core import inventory as I


def records(text):
    out = T.phonemize_text(text)
    assert out, f"No public-pipeline output for {text!r}"
    for r in out:
        assert r["tokens"], (text, r)
        assert I.validate_sequence(r["tokens"]), (text, r["tokens"])
    return out


def test_time_expansion_from_swar_cases():
    # Source: swar tests/test_frontend.py, times_and_dates.
    assert S.normalize_structured_text("५:३०") == "५ बजेर ३० मिनेट"
    assert S.normalize_structured_text("9:00 बजे") == "9 बजे"
    assert S.normalize_structured_text("१०:३०") == "१० बजेर ३० मिनेट"
    assert S.normalize_structured_text("१०:३० बजे") == "१० बजेर ३० मिनेट"
    assert S.normalize_structured_text("९:७५") == "९:७५"  # invalid minute stays opaque
    assert [r["text"] for r in records("१०:३० बजे")] == ["दश", "बजेर", "तीस", "मिनेट"]


def test_units_temperature_and_literals():
    # Source: swar frontend/normalize.py SI table and abbreviations_units_currencies.
    assert S.normalize_structured_text("२५ km/h") == "२५ किलोमिटर प्रति घण्टा"
    assert S.normalize_structured_text("10 kg") == "10 किलोग्राम"
    assert S.normalize_structured_text("३५°C") == "३५ डिग्री सेल्सियस"
    assert S.normalize_structured_text("500 mL") == "500 मिलिलिटर"
    words = [r["text"] for r in records("२५ km/h")]
    assert words == ["पच्चिस", "किलोमिटर", "प्रति", "घण्टा"]
    # Existing owner contract: Devanagari abbreviations stay LITERAL, not expanded.
    assert S.normalize_structured_text("५ कि.मि.") == "५ कि.मि."
    assert [r["text"] for r in records("५ कि.मि.")] == ["पाँच", "कि", "मि"]


def test_url_and_email_spoken_delimiters():
    # Source: swar test_urls_and_emails_spoken; the delimiter is not silently dropped.
    assert S.normalize_structured_text("test@example.com") == "test एट example डट com"
    assert S.normalize_structured_text("https://example.com") == "example डट com"
    assert S.normalize_structured_text("www.example.com") == "डब्लु डब्लु डब्लु डट example डट com"
    for text, separator in (("test@example.com", "एट"), ("https://example.com", "डट"),):
        out = records(text)
        assert separator in [r["text"] for r in out]
        assert "@" not in "".join(r["text"] for r in out)


def test_math_symbols_are_expanded():
    # Source: swar _SYMBOLS handling. No dash/sign or fraction policy is changed.
    assert S.normalize_structured_text("५+३=८") == "५ जोड ३ बराबर ८"
    assert S.normalize_structured_text("A&B") == "A र B"
    assert [r["text"] for r in records("५+३=८")] == ["पाँच", "जोड", "तीन", "बराबर", "आठ"]


def test_bounded_loan_spellings_from_swar_measurements():
    # A small explicitly attributed set from the reviewed Swar CMU/onset work,
    # NOT a general CMU/frequency-model replacement or an accuracy claim.
    expected = {
        "feedback": "फिडब्याक",
        "deadline": "डेडलाइन",
        "section": "सेक्शन",
        "expected": "इक्स्पेक्टेड",
        "active": "एक्टिभ",
        "example": "इग्जाम्पल",
        "tough": "टफ",
    }
    for roman, devanagari in expected.items():
        assert M.transliterate_roman(roman) == devanagari
        records(roman)
    # Existing dictionary mappings remain in force (no broad donor replacement).
    assert M.transliterate_roman("station") == "स्टेसन"
    assert M.transliterate_roman("google") == "गुगल"
    # Foreign classification is scoped to these two exact spellings and uses
    # the pre-existing loan cluster machinery (no new phonology heuristic).
    feedback = T.phonemize_word("feedback")
    deadline = T.phonemize_word("deadline")
    assert feedback["tags"]["foreign"] is True
    assert deadline["tags"]["foreign"] is True
    assert feedback["phones"] == "ph i D b y a: k"
    assert deadline["phones"] == "D e D l a: i n"
    assert T.phonemize_word("फिडब्याक")["phones"] == feedback["phones"]
    assert T.phonemize_word("डेडलाइन")["phones"] == deadline["phones"]


def test_explicit_non_goals_are_unchanged():
    # These are the current NSPC rulings, not Swar defaults to override.
    assert S.normalize_structured_text("१०-२०") == "१०-२०"
    assert S.normalize_structured_text("-५") == "-५"
    assert S.normalize_structured_text("१/२") == "१/२"
    # A programming token is not a numeric expression; don't turn it into
    # a different string just because it happens to contain '+' signs.
    assert S.normalize_structured_text("C++") == "C++"
    assert [r["phones"] for r in records("१/२")] == ["e k", "b a: i", "d u i"]
    assert [r["phones"] for r in records("-५")] == ["p a:~ c"]


def test_idempotence_and_shared_entry_wiring():
    for text in ("१०:३० बजे", "२५ km/h", "test@example.com", "५+३=८"):
        once = S.normalize_structured_text(text)
        assert S.normalize_structured_text(once) == once
    # Public paths must use the helper, not a test-only parallel normalizer.
    assert [r["text"] for r in records("१०:३० १० kg")] == [
        "दश", "बजेर", "तीस", "मिनेट", "दश", "किलोग्राम"]
