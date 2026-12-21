# -*- coding: utf-8 -*-
"""
nspc/core/numbers.py
=========================================================================
Nepali number verbalization (text normalization, R1.1/R1.2 pre-G2P stage).

Converts integer / decimal digit strings (Devanagari ०-९ or ASCII 0-9)
into space-separated Nepali WORD tokens, which are then handed off to the
existing word-level G2P (Ohala + R7 boundary rules). This module only does
digit -> spelled-out Devanagari text; it never emits phones.

Design notes (per NSPC-Kit methodology: rule-based, native-ear authority):

1. Base cardinals 0-99 are an idiosyncratic lookup table (each number 1-99
   has its own word in Nepali, unlike English composition). This table and
   the compositional सय/हजार/लाख/करोड logic are ADAPTED from the Ampixa
   ``nepa-newa-text-frontend`` project (MIT licensed, code in
   ``nepali_frontend/``). See https://github.com/Ampixa/nepa-newa-text-frontend
   and its LICENSE (MIT). The 0-99 forms were cross-referenced against
   Wikipedia "Numbers in Nepali language", imnepal.com, omniglot.com.

2. Year vs count: in modern spoken Nepali the year 2026 and the count 2,026
   are pronounced identically -> "दुई हजार छब्बीस". We therefore use standard
   thousand/lakh/crore math for ALL numbers >= 2000 (never "बिस सय छब्बीस").
   For 1100-1999 we add an OPTIONAL context rule: if the number is immediately
   followed by a date keyword (साल, वर्ष, सम्म, को) it groups by hundreds
   ("उन्नाइस सय नब्बे"); otherwise standard math ("एक हजार नौ सय नब्बे").

3. Decimals (trigger on "."): integer part verbalized normally; fractional
    digits read ONE BY ONE (12.55 -> "बाह्र पोइन्ट पाँच पाँच", NOT grouped).
    Default separator is the English loanword "पोइन्ट" (modern spoken Nepali);
   pass formal=True to use the formal "दशमलव" for news/official text.

  4. Phonology integration: output is Devanagari word tokens only. The caller
     feeds each token through the existing engine (lexicon.process / rules.segment);
  5. Mobile-number fallback: a 10-digit run starting with 9 (ASCII) or ९
     (Devanagari) is read digit-by-digit (e.g. 9849658494 -> नौ आठ चार नौ छ
     पाँच आठ चार नौ चार), bypassing all compositional math.
  6. Fractions ("a/b"): read as "a बाइ b" (modern spoken Nepali), e.g. १/२ ->
     एक बाइ दुई. Both sides use the normal number rules.
  7. Percentages ("N%"): the "%" is consumed and replaced by "प्रतिशत", e.g.
     50% -> पचास प्रतिशत.
  Ordinals are NOT generated from digits: Nepali writes ordinals as full
  Devanagari words (पहिलो, दोस्रो, पाँचौँ...), which the G2P/lexicon already
  handle, so no ordinal table is needed in the number module.
  No changes needed to the pronunciation engine.

Not yet covered: ordinals (Nepali writes them as full words). Currency
SYMBOLS in front of a number are read as the currency name (see
_CURRENCY_WORDS); the rupee forms रु. and ₹ are deliberately left alone
(owner ruling 2026-11-19). Time (१०:३०) is out of scope for this module.
"""

from __future__ import annotations

import re

# Punctuation that does NOT separate words (kept attached). Used by
# normalize_numbers_in_text to decide whether to insert a space after a
# glued number+keyword (e.g. 1990साल -> "उन्नाइस सय नब्बे साल").
PUNCT = set("।,;.!?\"'()[]{}:/-")

# ---------------------------------------------------------------------------
# 0-99 cardinals (idiosyncratic per Nepali grammar).
# ---------------------------------------------------------------------------
# Owner ruling 2026-12-05: the digit name equals the cardinal. Earlier the
# digit-by-digit table used "नौं" (with anusvara), but Gold, Silver and the
# cardinal table all give "नौ" (n au), and the owner confirmed it.
#   digit 9 = "नौ", cardinal 9 = "नौ"
DIGIT_NAMES = {
    0: "शून्य",
    1: "एक",
    2: "दुई",
    3: "तीन",
    4: "चार",
    5: "पाँच",
    6: "छ",
    7: "सात",
    8: "आठ",
    9: "नौ",
}
CARDINALS_0_99 = {
    0: "शून्य",
    1: "एक",
    2: "दुई",
    3: "तीन",
    4: "चार",
    5: "पाँच",
    6: "छ",
    7: "सात",
    8: "आठ",
    9: "नौ",
    10: "दश",
    11: "एघार",
    12: "बाह्र",
    13: "तेह्र",
    14: "चौध",
    15: "पन्ध्र",
    16: "सोह्र",
    17: "सत्र",
    18: "अठार",
    19: "उन्नाइस",
    20: "बीस",
    21: "एक्काइस",
    22: "बाइस",
    23: "तेईस",
    24: "चौबिस",
    25: "पच्चिस",
    26: "छब्बिस",
    27: "सत्ताइस",
    28: "अठ्ठाईस",
    29: "उनन्तिस",
    30: "तीस",
    31: "एकत्तिस",
    32: "बत्तिस",
    33: "तेत्तिस",
    34: "चौँतिस",
    35: "पैँतिस",
    36: "छत्तिस",
    37: "सैँतीस",
    38: "अठतीस",
    39: "उनन्चालीस",
    40: "चालीस",
    41: "एकचालीस",
    42: "बयालीस",
    43: "त्रियालीस",
    44: "चवालीस",
    45: "पैँतालीस",
    46: "छयालीस",
    47: "सच्चालीस",
    48: "अठचालीस",
    49: "उनन्चास",
    50: "पचास",
    51: "एकाउन्न",
    52: "बाउन्न",
    53: "त्रिपन्न",
    54: "चउन्न",
    55: "पचपन्न",
    56: "छपन्न",
    57: "सन्ताउन्न",
    58: "अन्ठाउन्न",
    59: "उनन्साठी",
    60: "साठी",
    61: "एकसट्ठी",
    62: "बयसट्ठी",
    63: "त्रिसट्ठी",
    64: "चौंसट्ठी",
    65: "पैंसट्ठी",
    66: "छयसट्ठी",
    67: "सतसट्ठी",
    68: "अठसट्ठी",
    69: "उनन्सत्तरी",
    70: "सत्तरी",
    71: "एकहत्तर",
    72: "बहत्तर",
    73: "त्रिहत्तर",
    74: "चौहत्तर",
    75: "पचहत्तर",
    76: "छयहत्तर",
    77: "सतहत्तर",
    78: "अठहत्तर",
    79: "उनासी",
    80: "असी",
    81: "एकासी",
    82: "बयासी",
    # 83 = त्रियासी is CANONICAL (owner ruling 2026-10-05/06). `तिरासी` is the
    # COLLOQUIAL variant ("तिरासी sounds Hindi") — do not normalise the
    # canonical towards it, and do not treat either as a typo.
    #   त्रियासी -> t r i y a: s i   (the य is WRITTEN)
    #   तिरासी  -> t i r a: s i
    83: "त्रियासी",
    84: "चौरासी",
    85: "पचासी",
    86: "छयासी",
    87: "सतासी",
    88: "अठासी",
    89: "उनान्नब्बे",
    90: "नब्बे",
    91: "एकान्नब्बे",
    92: "बयान्नब्बे",
    93: "त्रियान्नब्बे",
    94: "चौरान्नब्बे",
    95: "पन्चानब्बे",
    96: "छयान्नब्बे",
    97: "सन्तान्नब्बे",
    98: "अन्ठान्नब्बे",
    99: "उनान्सय",
}

HUNDRED = "सय"
THOUSAND = "हजार"
LAKH = "लाख"
CRORE = "करोड"

# Date / year context keywords (used only for the 1100-1999 optional rule).
_DATE_KEYWORDS = {"साल", "वर्ष", "सम्म", "को"}

# Decimal separator word(s).
_POINT_MODERN = "पोइन्ट"
_POINT_FORMAL = "दशमलव"

# Fraction "by" word and percentage word (modern spoken Nepali).
_FRACTION_BY = "बाइ"      # "a/b" -> "a बाइ b"  (e.g. १/२ -> एक बाइ दुई)
_PERCENT_WORD = "प्रतिशत"  # "50%" -> "पचास प्रतिशत"
# Currency symbols read as their spoken name. Owner ruling 2026-11-19:
# dollar/pound/euro/yen/etc. must be spoken; रु. and ₹ stay as they are.
_CURRENCY_WORDS = {
    "$": "डलर", "£": "पाउन्ड", "€": "युरो", "¥": "येन",
    "₩": "वोन", "₽": "रुबल", "₺": "लिरा", "₱": "पेसो",
}
_CURRENCY_CHARS = "".join(_CURRENCY_WORDS)
_CURRENCY_PREFIX_RE = re.compile(
    r"([" + re.escape(_CURRENCY_CHARS) + r"])\s*(?=[०-९0-9])")
_CURRENCY_SUFFIX_RE = re.compile(
    r"(?<=[०-९0-9])\s*([" + re.escape(_CURRENCY_CHARS) + r"])")
# A currency symbol standing alone (not glued to a number or a Devanagari
# word) is still a word: "$" -> डलर. The Devanagari guard keeps the OCR
# artifact पु¥याउन intact.
_CURRENCY_ALONE_RE = re.compile(
    r"(?<![\w\u0900-\u097f])([" + re.escape(_CURRENCY_CHARS) + r"])"
    r"(?![\w\u0900-\u097f])")
_RANGE_WORD = "देखि"      # UNUSED since the owner ruling 2026-09-20 removed
                          # the range separator (see verbalize_range). Kept
                          # only so the historical form is greppable.

DEVA_DIGIT_TO_INT = {
    "०": 0, "१": 1, "२": 2, "३": 3, "४": 4,
    "५": 5, "६": 6, "७": 7, "८": 8, "९": 9,
}

# Matches a numeric run (Devanagari or ASCII digits) that may contain
# grouping separators (commas, Devanagari commas U+0964/U+0965) and an
# optional single decimal point. A trailing "%" is consumed so the
# percentage word can be appended (see repl()).
# NOTE: a leading minus sign (-) is deliberately NOT consumed here.
# In most Nepali TTS text a "-" before a digit is an address separator
# (Kathmandu-5) or a range dash (handled by _RANGE_DASH_RE), not a negative
# number. The tokenizer strips "-" as punctuation, so "-5" safely becomes
# "5" -> "पाँच". The rare case of actual negative numbers should be written
# explicitly as "माइनस ५" in TTS input.
_DIGIT_RE = re.compile(
    r"[०-९0-9]+(?:[,\u0964\u0965]?[०-९0-9]+)*(?:\.[०-९0-9]+)?%?"
)

# Fraction "a/b": two integer runs joined by a solidus. Consumed as a whole so
# the number module reads both sides (e.g. "१/२" -> "एक बाइ दुई"). A fraction
# run is matched and substituted BEFORE the plain digit run below.
_FRACTION_RE = re.compile(
    r"-?[०-९0-9]+(?:[,\u0964\u0965]?[०-९0-9]+)*/-?[०-९0-9]+(?:[,\u0964\u0965]?[०-९0-9]+)*"
)

# Range "A-B": two digit runs joined by a hyphen/en-dash/em-dash. Read as two
# CONTIGUOUS number words with NO separator (owner ruling 2026-09-20; the
# earlier `देखि` insertion was removed). A hyphen between two words
# (योग-ध्यान) is untouched by this digit-specific rule.
_RANGE_DASH_RE = re.compile(
    r"[०-९0-9]+(?:[,\u0964\u0965]?[०-९0-9]+)*"
    r"[-–—]"
    r"[०-९0-9]+(?:[,\u0964\u0965]?[०-९0-9]+)*"
)

# Opaque multi-part numbers (2026-09-24): phone numbers, registry IDs, fiscal
# codes and full dates. These are NOT quantities — nobody reads "01-5429319"
# as "एक चउन्न लाख ...". Matched here and routed to verbalize_opaque(), which
# reads them digit-by-digit. Deliberately broad at the regex level; the
# quantity-vs-opaque decision is made in is_opaque_number() so that fiscal
# ranges like "२०८३-८४" still expand as quantities (owner ruling 2026-09-20).
_OPAQUE_RE = re.compile(r"[०-९0-9]+(?:[-\u2013\u2014/\.][०-९0-9]+)+")

# Vehicle Number Plate Regexes
_ZONES = "मेची|कोशी|सगरमाथा|जनकपुर|बागमती|नारायणी|गण्डकी|धवलागिरी|धौलागिरी|लुम्बिनी|राप्ती|भेरी|कर्णाली|सेती|महाकाली|मे|को|स|ज|बा|ना|ग|ध|लु|रा|भे|क|से|म"
_PROVINCES = r"बागमती|गण्डकी|लुम्बिनी|कर्णाली|सुदूरपश्चिम|कोशी|मधेश|प्रदेश\s*[०-९0-9]+"

# Old system: Zone (standalone token) + space + Lot (1-3 digits) + space + Type (1-2 chars) + space + Number (1-4 digits)
_OLD_PLATE_RE = re.compile(rf"(?<!\S)({_ZONES})\s+([०-९0-9]{{1,3}})\s+([^\s०-९0-9]{{1,3}})\s+([०-९0-9]{{1,4}})(?!\S)")

# New system: Province (standalone token) + optional "प्रदेश" + space + Lot (with optional dash) + space + Type + space + Number
_NEW_PLATE_RE = re.compile(rf"(?<!\S)((?:{_PROVINCES})(?:\s+प्रदेश)?)\s+([०-९0-9]{{2,3}}(?:-[०-९0-9]{{2,3}})?)\s+([^\s०-९0-9]{{1,3}})\s+([०-९0-9]{{1,4}})(?!\S)")

# Common Nepali quantity/unit words that can follow a number after a zone/province
# name (e.g. "बागमती २ लाख ५० हजार", "कोशी १० सय ५") and are NEVER vehicle plate types.
_PLATE_NON_TYPE_WORDS = frozenset({
    "सय", "हजार", "लाख", "करोड", "अर्ब", "खर्ब", "वटा", "जना", "वर्ष", "साल",
    "दिन", "गते", "बजे", "वडा", "अंक", "भाग", "किलो", "तला", "र", "वा", "मा",
})

# Thousand-separators / grouping marks to strip before parsing. Nepali uses
# the lakh/crore comma system (1,50,000) which must be removed so the math
# sees the bare integer. Covers ASCII comma, Devanagari comma (०-पूर्णविराम
# U+0964 / U+0965), and NBSP.
_SEP_CHARS = {" ", ",", "\u0964", "\u0965", "\u00a0", "\u2009", "_"}
_SIGN_WORD = "माइनस"  # Nepali for "minus" (negative numbers)
_ASCII_DIGITS = set("0123456789")
_DEVA_DIGITS = set(DEVA_DIGIT_TO_INT.keys())  # ०१२३४५६७८९


def clean_numeric(s):
    """Normalize a raw numeric token for parsing.

    - strips grouping separators (commas, Devanagari commas, spaces, NBSP)
    - extracts a leading '-' (or Unicode minus) sign -> returns (neg, digits)
    - normalizes a bare fraction ".5" -> "0.5" (so the integer part is शून्य)

    Returns (is_negative, cleaned_string) where cleaned_string is a bare
    digit run with optional single dot, or (False, "") if nothing parseable.
    """
    if not s:
        return False, ""
    s = s.strip()
    neg = False
    # Unicode minus signs and ASCII hyphen/minus
    if s[0] in ("-", "\u2212", "\u2013", "\u2014"):
        neg = True
        s = s[1:].strip()
    # strip separators
    s = "".join(ch for ch in s if ch not in _SEP_CHARS)
    if not s:
        return neg, ""
    # bare fraction -> 0.<frac>
    if s.startswith("."):
        s = "0" + s
    return neg, s


# ---------------------------------------------------------------------------
# Low-level parsing
# ---------------------------------------------------------------------------
def parse_int(s):
    """Parse a pure integer digit string (Devanagari or ASCII) into an int.
    Returns None if `s` contains any non-digit character."""
    if not s:
        return None
    out = 0
    for ch in s:
        if ch in DEVA_DIGIT_TO_INT:
            out = out * 10 + DEVA_DIGIT_TO_INT[ch]
        elif ch.isdigit():
            out = out * 10 + int(ch)
        else:
            return None
    return out


def parse_digit_char(ch):
    """Map a single Devanagari or ASCII digit char to its int value."""
    if ch in DEVA_DIGIT_TO_INT:
        return DEVA_DIGIT_TO_INT[ch]
    return int(ch)


# ---------------------------------------------------------------------------
# Cardinal verbalization (compositional, standard Nepali math)
# ---------------------------------------------------------------------------
def cardinal(n, _context=None):
    """Return the Nepali word tokens (list of Devanagari strings) for a
    non-negative integer `n`, using standard सय/हजार/लाख/करोड math.

    `_context` (internal) carries the date-keyword flag for the 1100-1999
    optional grouping rule; callers should not pass it.
    """
    if n < 0:
        raise ValueError("negative numbers not supported in v0")
    if n < 100:
        return [CARDINALS_0_99[n]]
    if n < 1000:
        h, rem = divmod(n, 100)
        out = cardinal(h) + [HUNDRED]
        if rem:
            out += cardinal(rem)
        return out
    if n < 100_000:
        t, rem = divmod(n, 1000)
        out = cardinal(t) + [THOUSAND]
        if rem:
            out += cardinal(rem)
        return out
    if n < 10_000_000:
        l, rem = divmod(n, 100_000)
        out = cardinal(l) + [LAKH]
        if rem:
            out += cardinal(rem)
        return out
    c, rem = divmod(n, 10_000_000)
    out = cardinal(c) + [CRORE]
    if rem:
        out += cardinal(rem)
    return out


def _cardinal_with_year_rule(n, is_date):
    """Cardinal for 1100-1999 with the optional date-context grouping.

    - is_date True  -> group by hundreds: 1990 -> उन्नाइस सय नब्बे
    - is_date False -> standard math:     1990 -> एक हजार नौ सय नब्बे
    Numbers outside 1100-1999 ignore `is_date` (standard math).
    """
    if 1100 <= n <= 1999 and is_date:
        h, rem = divmod(n, 100)
        out = cardinal(h) + [HUNDRED]
        if rem:
            out += cardinal(rem)
        return out
    return cardinal(n)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def verbalize_int(s, is_date=False):
    """Verbalize a single integer digit string (Devanagari or ASCII).

    Handles separators (commas), a leading minus (-> माइनस), and Devanagari
    digits. `is_date`: when True and the value is in 1100-1999, groups by
    hundreds (year-style). Returns a list of Devanagari word tokens, or []
    if `s` is not a parseable integer.
    """
    neg, cleaned = clean_numeric(s)
    n = parse_int(cleaned)
    if n is None:
        return []
    out = _cardinal_with_year_rule(n, is_date)
    if neg:
        out = [_SIGN_WORD] + out
    return out


def verbalize_decimal(s, formal=False):
    """Verbalize a decimal digit string "INT.FRAC" (Devanagari or ASCII).

    Handles separators, leading minus, and a bare fraction (".5" -> शून्य).
    Integer part: normal cardinal. Fractional digits: read ONE BY ONE.
    Separator: "पोइन्ट" (modern, default) or "दशमलव" (formal=True).
    Returns list of Devanagari word tokens, or [] on parse failure.
    """
    neg, cleaned = clean_numeric(s)
    if "." not in cleaned:
        return verbalize_int(cleaned, is_date=False) if not neg else \
            [_SIGN_WORD] + verbalize_int(cleaned, is_date=False)
    int_part, frac_part = cleaned.split(".", 1)
    n_int = parse_int(int_part)
    if n_int is None:
        return []
    point = _POINT_FORMAL if formal else _POINT_MODERN
    out = cardinal(n_int)
    out.append(point)
    for ch in frac_part:
        d = parse_digit_char(ch)
        out.append(CARDINALS_0_99[d])
    if neg:
        out = [_SIGN_WORD] + out
    return out


def verbalize_mobile(s):
    """Verbalize a 10-digit mobile phone number string (Devanagari or ASCII).

    Bypasses ALL compositional math (thousand/lakh/crore) and 0-99 pairing.
    Each digit is mapped to its standalone name from the 0-9 base table and
    the words are joined by single spaces.

    Detection (caller responsibility): the input must be exactly 10 digit
    characters starting with '9' (ASCII) or '९' (Devanagari). Returns [] if
    `s` is not a clean 10-digit run.
    """
    digits = [ch for ch in s if ch in _ASCII_DIGITS or ch in _DEVA_DIGITS]
    if len(digits) != 10 or digits[0] not in ("9", "९"):
        return []
    out = []
    for ch in digits:
        d = parse_digit_char(ch)
        out.append(DIGIT_NAMES[d])
    return out


def verbalize_digit_by_digit(s):
    """Read a string of digits one by one (e.g. for number plates).
    Hyphens and other non-digit characters are ignored and skipped."""
    digits = [ch for ch in s if ch in _ASCII_DIGITS or ch in _DEVA_DIGITS]
    out = []
    for ch in digits:
        d = parse_digit_char(ch)
        out.append(DIGIT_NAMES[d])
    return out


def verbalize_digit_run(s, is_date=False, formal=False):
    """Dispatch on whether `s` contains a decimal point.

    A 10-digit run beginning with '9' (ASCII) or '९' (Devanagari) is treated
    as a mobile phone number and read digit-by-digit (see verbalize_mobile).

    Returns list of Devanagari word tokens (may be empty if unparseable).
    """
    # Mobile-number fallback: exactly 10 digits, leading 9 / ९.
    digit_chars = [ch for ch in s if ch in _ASCII_DIGITS or ch in _DEVA_DIGITS]
    if len(digit_chars) == 10 and digit_chars[0] in ("9", "९"):
        return verbalize_mobile(s)
    neg, cleaned = clean_numeric(s)
    if "." in cleaned:
        return verbalize_decimal(s, formal=formal)
    return verbalize_int(s, is_date=is_date)


def verbalize_fraction(s, formal=False):
    """Verbalize a fraction "A/B" (Devanagari or ASCII digits) as
    "A बाइ B" (modern spoken Nepali, e.g. १/२ -> एक बाइ दुई).
    If A and B represent consecutive years (e.g. २०८०/८१ or 81/82), they are
    read as a continuous year span (e.g. दुई हजार असी एकासी).
    """
    if "/" not in s:
        return []
    left, right = s.split("/", 1)
    
    # Check for fiscal year span
    neg_l, cl_left = clean_numeric(left)
    neg_r, cl_right = clean_numeric(right)
    
    is_fiscal = False
    if not neg_l and not neg_r and cl_left and cl_right and "." not in cl_left and "." not in cl_right:
        a_ascii = "".join(str(parse_digit_char(c)) for c in cl_left if c in _ASCII_DIGITS or c in _DEVA_DIGITS)
        b_ascii = "".join(str(parse_digit_char(c)) for c in cl_right if c in _ASCII_DIGITS or c in _DEVA_DIGITS)
        if len(a_ascii) in (2, 4) and len(b_ascii) in (2, 3, 4):
            a, b = int(a_ascii), int(b_ascii)
            if len(b_ascii) in (2, 3):
                is_fiscal = (a % 100 + 1) % 100 == b % 100
            elif len(a_ascii) == 4 and len(b_ascii) == 4:
                is_fiscal = (a + 1 == b)

    lw = verbalize_digit_run(left, is_date=True, formal=formal)
    rw = verbalize_digit_run(right, is_date=True, formal=formal)
    
    if not lw or not rw:
        return []
        
    if is_fiscal:
        return lw + rw
        
    return lw + [_FRACTION_BY] + rw


def verbalize_range(s, formal=False):
    """Verbalize a range "A-B" (Devanagari or ASCII) as two CONTIGUOUS number
    words — no separator word. Owner ruling 2026-09-20: a hyphen range in a
    fiscal/number context must expand identically to a slash range
    ("२०८३-८४" == "२०८३/८४" -> "दुई हजार त्रियासी चौरासी"); the earlier
    `देखि` insertion is removed. Returns [] if no range pattern found."""
    # find the first dash separator (hyphen, en-dash, or em-dash)
    sep = None
    for i, ch in enumerate(s):
        if ch in ("-", "\u2013", "\u2014"):
            sep = i
            break
    if sep is None or sep == 0 or sep == len(s) - 1:
        return []
    left = s[:sep]
    right = s[sep + 1:]
    lw = verbalize_digit_run(left, formal=formal)
    rw = verbalize_digit_run(right, formal=formal)
    if not lw or not rw:
        return []
    return lw + rw


def _opaque_parts(s):
    """Split an opaque number on its -/–/—//. separators, dropping empties."""
    return [p for p in re.split(r"[-\u2013\u2014/\.]", s) if p]


def is_opaque_number(s):
    """True when `s` is a phone / registry-ID / fiscal-code string that must be
    read digit-by-digit rather than as a quantity.

    Owner ruling 2026-09-24. Trigger is deliberately narrow so the 2026-09-20
    fiscal-range ruling ("२०८३-८४" == "२०८३/८४", read as quantities) survives:

      * 3+ parts  -> opaque   (977-1-4790176, १४१७/०७६-२०७७, 2026-09-24)
      * 2 parts   -> opaque ONLY when the leading part has a leading zero
                     (01-5429319 = landline). "२०८३-८४" and "1-5" stay ranges.
    """
    parts = _opaque_parts(s)
    if len(parts) >= 3:
        return True
    if len(parts) == 2:
        # A two-part number joined by a dot is a DECIMAL (0.5, 12.5), never an
        # opaque ID. Three-part dotted numbers are dates (२०८१.०५.१२).
        if "." in s:
            return False
        left = parts[0]
        return left.startswith("0") or left.startswith("\u0966")   # 0 / ०
    return False


def _is_ymd_date(parts):
    """YYYY-MM-DD shape: 4-digit year, <=2-digit month, 2-digit day."""
    if len(parts) != 3:
        return False
    digs = [sum(1 for c in p if c in _ASCII_DIGITS or c in _DEVA_DIGITS)
            for p in parts]
    return digs[0] == 4 and digs[1] <= 2 and digs[2] == 2


def verbalize_opaque(s, formal=False):
    """Read an opaque multi-part number digit-by-digit (owner ruling 2026-09-24).

    Exception: a YYYY-MM-DD date reads its final (day) chunk as a single paired
    quantity — "2026-09-24" -> दुई शून्य दुई छ शून्य नौ चौबिस.
    Returns [] when `s` is not an opaque number.
    """
    parts = _opaque_parts(s)
    if not is_opaque_number(s):
        return []
    if _is_ymd_date(parts):
        out = []
        for p in parts[:-1]:
            out.extend(verbalize_digit_by_digit(p))
        out.extend(verbalize_int(parts[-1], is_date=False))
        return out
    out = []
    for p in parts:
        out.extend(verbalize_digit_by_digit(p))
    return out


def normalize_numbers_in_text(text, formal=False):
    """Replace every digit run (integer or decimal) in `text` with its
    Nepali word form, joined by single spaces. Non-digit content (including
    any Devanagari/ASCII letters and punctuation) is preserved verbatim.

    Date-context grouping (1100-1999) is applied when a digit run is
    immediately followed by a date keyword. Mixes ASCII and Devanagari
    digits transparently.

    NOTE: this is a simple regex substitution. It does not track sentence
    context beyond the immediate next token, so the 1100-1999 date grouping
    only triggers when the keyword is glued/adjacent after the number. For
    full sentence-level context, call `verbalize_*` per token from the
    tokenizer instead.
    """

    def repl(match):
        run = match.group(0)
        # Trailing "%" was consumed by the regex; strip it and append the
        # percentage word.
        is_percent = run.endswith("%")
        if is_percent:
            run = run[:-1]
        # look at the text right after the run for a date keyword
        # (keywords are multi-char: साल, वर्ष, सम्म, को)
        end = match.end()
        after = text[end:] if end < len(text) else ""
        is_date = any(after.startswith(kw) for kw in _DATE_KEYWORDS)
        words = verbalize_digit_run(run, is_date=is_date, formal=formal)
        if not words:
            return match.group(0)
        if is_percent:
            words = words + [_PERCENT_WORD]
        out = " ".join(words)
        # If the next char is a letter (not space/punct), the original text
        # had the keyword glued to the number (e.g. "1990साल"). Insert a
        # space so the downstream whitespace tokenizer keeps the keyword as
        # its own word ("उन्नाइस सय नब्बे साल").
        if end < len(text) and not text[end].isspace() and text[end] not in PUNCT:
            out = out + " "   # separate last number word from glued keyword
        return out

    # Currency symbols FIRST (owner ruling 2026-11-19): replace the symbol
    # with its spoken name and leave the digits for the normal passes below.
    # "$5" -> "डलर 5" -> "डलर पाँच"; "5$" -> "5 डलर" -> "पाँच डलर".
    # रु. / ₹ are intentionally untouched.
    def _currency_prefix(m):
        return _CURRENCY_WORDS[m.group(1)] + " "
    def _currency_suffix(m):
        return " " + _CURRENCY_WORDS[m.group(1)]
    text = _CURRENCY_PREFIX_RE.sub(_currency_prefix, text)
    text = _CURRENCY_SUFFIX_RE.sub(_currency_suffix, text)
    text = _CURRENCY_ALONE_RE.sub(
        lambda m: _CURRENCY_WORDS[m.group(1)], text)

    # Vehicle number plates FIRST, so they are not consumed by the normal digit matcher.
    def _new_plate_replacer(m):
        if m.group(3) in _PLATE_NON_TYPE_WORDS:
            return m.group(0)
        lot = " ".join(verbalize_digit_by_digit(m.group(2)))
        num = " ".join(verbalize_digit_by_digit(m.group(4)))
        return f"{m.group(1)} {lot} {m.group(3)} {num}"

    def _old_plate_replacer(m):
        if m.group(3) in _PLATE_NON_TYPE_WORDS:
            return m.group(0)
        lot = " ".join(verbalize_digit_by_digit(m.group(2)))
        num = " ".join(verbalize_digit_by_digit(m.group(4)))
        return f"{m.group(1)} {lot} {m.group(3)} {num}"

    text = _NEW_PLATE_RE.sub(_new_plate_replacer, text)
    text = _OLD_PLATE_RE.sub(_old_plate_replacer, text)

    # Opaque multi-part numbers (2026-09-24) THIRD: phone numbers, registry IDs,
    # fiscal codes and full dates must be read digit-by-digit, not as
    # quantities. Runs before the fraction/range passes so that "01-5429319"
    # is not consumed as a lakh/crore quantity and "१४१७/०७६-२०७७" is not
    # split across the "/" and "-" rules. Strings that are NOT opaque
    # (e.g. the fiscal range "२०८३-८४") are returned unchanged and fall
    # through to the range rule below, preserving the 2026-09-20 ruling.
    def _opaque_replacer(m):
        words = verbalize_opaque(m.group(0), formal=formal)
        return " ".join(words) if words else m.group(0)
    text = _OPAQUE_RE.sub(_opaque_replacer, text)

    # Fractions ("a/b") first, so the "/" is consumed before the plain digit
    # pass would otherwise split it into two separate numbers.
    text = _FRACTION_RE.sub(
        lambda m: " ".join(verbalize_fraction(m.group(0), formal=formal)), text
    )
    # Range dashes ("A-B") second: must run before the plain digit pass so
    # that "१-५" is not split into two separate digit runs with a stray माइनस.
    def _range_replacer(m):
        words = verbalize_range(m.group(0), formal=formal)
        return " ".join(words) if words else m.group(0)
    text = _RANGE_DASH_RE.sub(_range_replacer, text)
    # Separator dashes between a letter and a digit (e.g. काठमाडौ-५,
    # पोखरा-५, Kathmandu-5) are address/compound connectors that are silent
    # in speech. Replace with a space so the place name and number remain
    # separate tokens for the G2P to process independently.
    text = re.sub(r"(?<=[^\s])[-–—](?=[०-९0-9])", " ", text)
    return _DIGIT_RE.sub(repl, text).strip()
