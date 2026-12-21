# -*- coding: utf-8 -*-
"""Owner ruling 2026-12-14: सिंह (lion and surname) is always ŋ.

The owner explained that सिंह has two meanings — a lion ("singha") and a
surname ("singh") — and that both carry the velar nasal; only the final /a/
differs (lion keeps it, a name-final surname deletes it, and सिंहदरबार keeps
it). Gold agrees 4/4:

    सिंह        s i ng h a
    सिंहदरबार   s i ng h a d a r b a: r
    दानसिंह     d a: n s i ng h
    नैनसिंह     n ai n s i ng h

Mechanism (rule, not pins): _ANUSVARA_LEXICAL_OVERRIDES already mapped सिंह to
ng, but the 2026-09-19 lookup only matched a stem at offset 0, so a MEDIAL सिंह
fell through to the non-stop default m. The lookup now matches a ruled stem
anywhere in the surface, provided the stem's own anusvara is the ं being
resolved. That fixes 290 corpus सिंह names and leaves every other ं+ह word
alone — संहिता and उपसंहार are NOT सिंह and stay m (the owner explicitly
separated them).

The six already-pinned rows that carried m were corrected in the same batch
(owner ruling; batch OWNER_SINGH_20261214).
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from nspc.core.text import phonemize_text  # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _tokens(word):
    return " ".join(x for o in phonemize_text(word) for x in o["phones"].split())


# Gold authority — must never move.
GOLD = {
    "सिंह": "s i ng h a",
    "सिंहदरबार": "s i ng h a d a r b a: r",
    "दानसिंह": "d a: n s i ng h",
    "नैनसिंह": "n ai n s i ng h",
}

# Medial सिंह — broken before 2026-12-14 (m h), fixed by the medial-stem rule.
MEDIAL = {
    "अमरसिंह": "a m a r s i ng h",
    "लक्ष्मणसिंह": "l a ch m a N a s i ng h",
    "जितमानसिंहलाई": "j i t m a: n s i ng h l a: i",
    "प्रकाशमानसिंहले": "p r a k a: s m a: n s i ng h l e",
    "राजसिंहासनसम्म": "r a: j a s i ng h a: s a n s a m m a",
}

# NOT सिंह: the m default stays. Owner: "संहिता is different, not related to
# सिंह", and on 2026-12-14 confirmed the rule-based "samhita" stands ("if it
# gives samhita, keep it ... rule based"). Gold has no संहिता row and is
# internally split on सं- (संसार/संस्कार = n, संसद/संस्करण = m), so no blanket
# ं+ह rule may be inferred from सिंह.
UNCHANGED = {
    "संहिता": "s a m h i t a:",
    "आचारसंहिता": "a: c a: r a s a m h i t a:",
    "उपसंहार": "u p a s a m h a: r",
    "कंहा": "k a m h a:",
    "संस्कार": "s a n s k a: r",
    "संसद": "s a m s a d",
    "संस्करण": "s a m s k a r a N",
}

# Corrected pins (owner ruling; the m h rows were pinned by earlier passes).
CORRECTED_PINS = {
    "लक्ष्मणसिंह": "l a ch m a N a s i ng h",
    "बालनरसिंहद्वारा": "b a: l n a r s i ng h d w a: r a:",
    "जितमानसिंहलाई": "j i t m a: n s i ng h l a: i",
    "प्रकाशमानसिंहले": "p r a k a: s m a: n s i ng h l e",
    "बालनरसिंहलाई": "b a: l n a r s i ng h l a: i",
    "संस्कारग्रन्थ": "s a n s k a: r g r a n th a",
}


def test_gold_singh_rows_are_exact():
    for w, want in GOLD.items():
        got = _tokens(w)
        assert got == want, "%s: want %r got %r" % (w, want, got)


def test_medial_singh_is_velar():
    for w, want in MEDIAL.items():
        got = _tokens(w)
        assert got == want, "%s: want %r got %r" % (w, want, got)


def test_non_singh_anusvara_h_is_unchanged():
    for w, want in UNCHANGED.items():
        got = _tokens(w)
        assert got == want, "%s: want %r got %r" % (w, want, got)


def test_corrected_pins_read_ng():
    for w, want in CORRECTED_PINS.items():
        got = _tokens(w)
        assert got == want, "%s: want %r got %r" % (w, want, got)


def test_no_lexicon_row_reads_m_h_for_singh():
    """Global guard: any pinned सिंह row must be ng, never m."""
    with io.open(LEX, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2 and "सिंह" in p[0]:
                phones = " " + " ".join(p[1].split()) + " "
                assert " m h " not in phones, "%s pinned as %r" % (p[0], p[1])
