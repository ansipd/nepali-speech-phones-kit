"""Structured-text recognition before generic Roman transliteration.

This is a deliberately small backport of recognition ideas from
``arjanchaudharyy/swar/frontend/normalize.py`` at commit
``6385d4cc7993e8d65e99e97d0269d473c8d9067f`` (MIT, copyright 2026
Naamche Labs). It turns structured notations into words, not into the donor's
phone inventory. The ordinary NSPC number, CLR, lexicon and phonology paths
continue downstream, unchanged.

Scope: URLs/emails, clock times, Latin SI units, and ``+ & =`` expressions.
Deliberate non-goals preserve existing NSPC rulings: literal Devanagari
abbreviations (e.g. कि.मि.), range dash conventions, fractions, and signs.
See nspc/data/licenses/SWAR-MIT.txt for the full license and attribution.
"""
from __future__ import annotations

import re

from . import numbers as _numbers

STRUCTURED_VERSION = "swar_text_v1"
_DIGITS = "०-९0-9"
_NUMBER = rf"[{_DIGITS}]+(?:\.[{_DIGITS}]+)?"

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
_URL_RE = re.compile(r"(?:https?://)?(?:www\.)?[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}(?:/[^\s]*)?")
_URL_SPOKEN = {".": "डट", "@": "एट", "/": "स्ल्यास", "-": "ड्यास", "_": "अन्डरस्कोर", ":": ""}


def _speak_url(match: re.Match[str]) -> str:
    # The source deliberately does not speak a URL protocol; all remaining
    # labels continue through NSPC's familiar English-loan mappings.
    source = re.sub(r"^https?://", "", match.group(0), flags=re.I)
    parts = []
    for part in re.split(r"([./@:_\-])", source):
        if part in _URL_SPOKEN:
            parts.append(_URL_SPOKEN[part])
        elif part.lower() == "www":
            parts.append("डब्लु डब्लु डब्लु")
        elif part:
            parts.append(part)
    return " " + " ".join(part for part in parts if part) + " "


_TIME_RE = re.compile(
    rf"(?<![{_DIGITS}])([{_DIGITS}]{{1,2}}):([{_DIGITS}]{{2}})(?![{_DIGITS}])(?:\s*बजे)?")


def _replace_time(match: re.Match[str]) -> str:
    hour_text, minute_text = match.group(1), match.group(2)
    hour = _numbers.parse_int(hour_text)
    minute = _numbers.parse_int(minute_text)
    if hour is None or minute is None or hour > 24 or minute > 59:
        return match.group(0)
    if minute == 0:
        # Keep digits intact; the existing number normalizer owns their
        # spelling, formal mode and phonological realization.
        return " " + hour_text + " बजे "
    return " " + hour_text + " बजेर " + minute_text + " मिनेट "


_UNITS = {
    "km/h": "किलोमिटर प्रति घण्टा", "kmph": "किलोमिटर प्रति घण्टा",
    "km": "किलोमिटर", "kg": "किलोग्राम", "cm": "सेन्टिमिटर",
    "mm": "मिलिमिटर", "ml": "मिलिलिटर", "mL": "मिलिलिटर",
    "m": "मिटर", "g": "ग्राम", "l": "लिटर", "L": "लिटर",
    "°C": "डिग्री सेल्सियस", "°F": "डिग्री फरेनहाइट",
    "°": "डिग्री", "GB": "जीबी", "MB": "एमबी",
    "kW": "किलोवाट", "MW": "मेगावाट",
}
_UNITS_RE = re.compile(
    rf"({_NUMBER})\s*(" + "|".join(re.escape(unit) for unit in sorted(_UNITS, key=len, reverse=True))
    + r")(?![A-Za-z])"
)


def _replace_unit(match: re.Match[str]) -> str:
    return f" {match.group(1)} {_UNITS[match.group(2)]} "


# Deliberately numeric-only: unrestricted '+' rewriting turns technical
# tokens (e.g. C++) into 'C जोड जोड'. The current NSPC negative/dash and
# range policies are otherwise left untouched. '&' is a conjunction, not a
# math operation requiring numeric operands.
_MATH_RE = re.compile(rf"(?<=[{_DIGITS}])\s*([+＝=])\s*(?=[{_DIGITS}])")
_MATH_WORDS = {"+": "जोड", "=": "बराबर", "＝": "बराबर"}
_AMPERSAND_RE = re.compile(r"\s*&\s*")


def normalize_structured_text(text: str) -> str:
    """Expand supported structures while preserving all other text exactly.

    Ordering prevents @/+ inside emails from being treated as mathematics and
    prevents the slash in km/h from splitting into meaningless letters. No
    opaque placeholders or external/model calls are used.
    """
    if not text:
        return text
    text = _EMAIL_RE.sub(_speak_url, text)
    text = _URL_RE.sub(_speak_url, text)
    text = _TIME_RE.sub(_replace_time, text)
    text = _UNITS_RE.sub(_replace_unit, text)
    text = _MATH_RE.sub(lambda m: " " + _MATH_WORDS[m.group(1)] + " ", text)
    text = _AMPERSAND_RE.sub(" र ", text)
    return re.sub(r"\s+", " ", text).strip()
