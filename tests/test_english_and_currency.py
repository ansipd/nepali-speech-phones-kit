# -*- coding: utf-8 -*-
"""
tests/test_english_and_currency.py
=========================================================================
Pins the 2026-11-19 fixes:

  1. ONE English list, ONE path. The sentence path and the single-word path
     must agree, and every English word must produce real Devanagari sounds
     (never raw ASCII, never an empty answer).
  2. The English letter-to-sound reader attaches vowels to consonants,
     handles silent -e, and maps z/x/q/v.
  3. Currency symbols before/after a number are spoken.
  4. Dot-separated dates are read like dash-separated dates, while ordinary
     decimals are unchanged.
  5. The OCR repair (¥ -> र्) keeps a word together and does not eat currency.

Deliberately NOT tested here (owner rulings, unchanged): anusvara, क्ष,
the …ाए glide, number ranges, text-mode minus, mobile ९ -> नौं, clock times,
Dr./Mr. honorifics, ₹ / रु. currency forms, and the schwa system.
"""
import sys, os

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import mixed_script as M
from nspc.core import normalize_text as T
from nspc.core import numbers as N
from nspc.core import text as TX
from nspc.core import inventory as INV


def phones(word):
    return " ".join(r["phones"] for r in TX.phonemize_text(word))


def test_single_english_dictionary():
    # normalize_text.LOAN_LATIN is the SAME object, not a copy.
    assert T.LOAN_LATIN is M.ENGLISH
    for word, dev in M.ENGLISH.items():
        assert M.transliterate_roman(word) == dev
    # Words that used to exist only in the old second list now work everywhere.
    for word in ("vaccine", "download", "south", "wife", "cycle",
                 "line", "council", "down"):
        assert word in M.ENGLISH
        assert T.is_loan_latin(word)


def test_word_and_sentence_paths_agree():
    for word in ("vaccine", "download", "software", "online", "cycle",
                 "google", "covid", "windows", "NEPSE", "hello"):
        alone = TX.phonemize_word(word)["phones"]
        sentence = phones(word)
        assert alone == sentence, "%s: word=%r sentence=%r" % (
            word, alone, sentence)


def test_converter_attaches_vowels_and_handles_silent_e():
    cases = {
        "note": "नोट",
        "world": "वर्ल्ड",
        "windows": "विन्डोज",
        "pizza": "पिज्जा",
        "taxi": "ट्याक्सी",
        "quiz": "क्विज",
        "xylophone": "जाइलोफोन",
        "chocolate": "चकलेट",
    }
    for word, expected in cases.items():
        assert M.normalize_mixed_script(word) == expected


def test_no_ascii_or_empty_output():
    for word in ("qwerty", "zzz", "xylophone", "quiz", "van",
                 "T20", "COVID-19", "iPhone15", "USA", "BBC"):
        recs = TX.phonemize_text(word)
        assert recs, "%s returned no records" % word
        for rec in recs:
            assert rec["phones"].strip(), "%s returned an empty reading" % word
            for tok in rec["tokens"]:
                assert tok in INV.VALID, "%s leaked token %r" % (word, tok)


def test_currency_symbols_are_spoken():
    cases = {
        "$5": "डलर पाँच",
        "$ 5": "डलर पाँच",
        "$1,500": "डलर एक हजार पाँच सय",
        "£10": "पाउन्ड दश",
        "€25": "युरो पच्चिस",
        "¥500": "येन पाँच सय",
        "₩100": "वोन एक सय",
        "5$": "पाँच डलर",
    }
    for src, expected in cases.items():
        assert N.normalize_numbers_in_text(src) == expected
    # Owner ruling: rupee forms stay exactly as they are.
    assert "₹" in N.normalize_numbers_in_text("₹५००")
    assert N.normalize_numbers_in_text("रु. ५००").startswith("रु.")


def test_dot_dates_are_dates_but_decimals_survive():
    dot = N.normalize_numbers_in_text("२०८१.०५.१२")
    dash = N.normalize_numbers_in_text("२०८१-०५-१२")
    assert dot == dash
    assert N.normalize_numbers_in_text("12.5") == "बाह्र पोइन्ट पाँच"
    assert N.normalize_numbers_in_text("0.5") == "शून्य पोइन्ट पाँच"


def test_ocr_yen_artifact_does_not_break_words_or_currency():
    assert phones("पु¥याउन") == phones("पुर्याउन")
    assert phones("¥500") == phones("येन पाँच सय")
