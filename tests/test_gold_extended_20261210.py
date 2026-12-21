# -*- coding: utf-8 -*-
"""Data-quality guard for data/gold/gold_extended.tsv (2026-12-10 rebuild).

The extended file is TRAINING DATA, not authoritative Gold. These guards pin
the properties that make it safe to train on:

* one schema, one row per word;
* every authoritative Gold row is present byte-for-byte;
* every derived phone string is what the current engine produces (no stale
  phoneme conventions left over from an older build);
* every phone token is in the inventory;
* the specific corruption classes found in the 2026-12-09 file are gone
  (numeral rows that lost the number, variant rows that silently add or drop
  an inherent vowel, -ेर absolutes missing their final /a).
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_text, phonemize_word  # noqa: E402
from nspc.core import inventory as INV  # noqa: E402

EXT = os.path.join(ROOT, "data", "gold", "gold_extended.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
HEADER = ["word", "phones", "ipa", "word_type", "provenance", "source", "freq"]


def _phones(w):
    if any(ch.isdigit() for ch in w):
        parts = [t["phones"].strip() for t in phonemize_text(w)]
        return " ".join(" ".join(p for p in parts if p).split())
    return " ".join(phonemize_word(w)["phones"].split())


def _load(path):
    rows = []
    header = None
    for ln in io.open(path, encoding="utf-8", newline=""):
        q = ln.rstrip("\n").split("\t")
        if header is None:
            header = q
            continue
        rows.append(q)
    return header, rows


def _gold():
    out = {}
    for ln in io.open(GOLD, encoding="utf-8-sig"):
        q = ln.rstrip("\n").split("\t")
        if len(q) >= 4 and q[1] and q[1] != "word":
            out[q[1]] = " ".join(q[2].split())
    return out


def test_header_and_shape():
    header, rows = _load(EXT)
    assert header == HEADER
    assert len(rows) > 25000
    assert all(len(r) == 7 for r in rows)


def test_words_are_unique():
    _, rows = _load(EXT)
    words = [r[0] for r in rows]
    assert len(words) == len(set(words))


def test_every_gold_row_is_present_exactly():
    gold = _gold()
    _, rows = _load(EXT)
    verified = {r[0]: " ".join(r[1].split()) for r in rows if r[4] == "verified"}
    assert verified == gold


# Owner-verified rows are training annotations, not engine output: they may
# deliberately differ where the owner corrected the engine.
OWNER_PROV = {"owner_ruling", "owner_correction", "owner_confirmation", "owner_target"}


def test_every_derived_row_matches_the_live_engine():
    _, rows = _load(EXT)
    bad = []
    for r in rows:
        if r[4] in OWNER_PROV:
            continue
        if " ".join(r[1].split()) != _phones(r[0]):
            bad.append((r[0], r[1], _phones(r[0])))
    assert not bad, bad[:10]


def test_phone_tokens_are_in_inventory():
    _, rows = _load(EXT)
    bad = [r[0] for r in rows if any(t not in INV.VALID for t in r[1].split())]
    assert not bad, bad[:10]


def test_provenance_is_known():
    known = {"verified", "inflection", "composition", "gold_variant",
             "silver_match", "converb", "spelling_variant", "lexicon",
             "numeral", "audit_correction", "audit_confirmation",
             "audit_target", "auto_rule_confirmation"} | OWNER_PROV
    _, rows = _load(EXT)
    assert {r[4] for r in rows} <= known


def test_no_numeral_row_lost_its_number():
    _, rows = _load(EXT)
    bad = [r[0] for r in rows
           if any(ch.isdigit() for ch in r[0]) and len(r[1].split()) < 2]
    assert not bad, bad[:10]
    idx = {r[0]: r[1] for r in rows}
    assert idx["१४औँ"] == "c au dh a au~"
    assert idx["१४औं"] == idx["१४औँ"]


def test_stale_variant_corruptions_are_absent():
    _, rows = _load(EXT)
    idx = {r[0]: r[1] for r in rows}
    # variant spellings whose reading silently added/dropped an inherent vowel
    for w in ("बिकसित", "पूनरावलोकन", "सुकुमबासी", "जबाफदेहिता", "वागमती"):
        assert w not in idx
    # the canonical Gold forms are untouched
    assert idx["विकसित"] == "b i k a s i t"
    assert idx["पुनरावलोकन"] == "p u n a r a: b a l o k a n"


def test_converbs_keep_final_a():
    _, rows = _load(EXT)
    idx = {r[0]: r[1] for r in rows}
    for w in ("सिकेर", "मागेर", "उकालेर", "थालेर"):
        assert idx[w].split()[-1] == "a"
    # bare -ेर nouns are NOT converbs and are not harvested as such
    assert "उमेर" not in idx or idx["उमेर"] == "u m e r"


def test_owner_rulings_present():
    _, rows = _load(EXT)
    idx = {r[0]: r[1] for r in rows}
    assert idx["सहअस्तित्व"] == "s a h a a s t i t w a"
    assert idx["सहअस्तित्वको"] == "s a h a a s t i t w a k o"


def test_owner_review_20261213_decisions():
    """The owner's 2026-12-13 review of STRICT_PENDING is recorded faithfully.

    KEEP rows are admitted, CORRECT rows carry the owner reading (which may
    differ from the engine), CORRUPT/HOLD rows stay out, and each misspelling's
    real word is present.
    """
    _, rows = _load(EXT)
    idx = {r[0]: r[1] for r in rows}
    corrected = {
        "उल्ताइयेर": "u l t a: i y e r a",
        "गिरोहसित": "g i r o h a s i t a",
        "घिचारेर": "gh i c a: r e r a",
        "लाईनमैन": "l a: i n m ai n",
        "हंशसमशेर": "h a n s a s a m s e r",
    }
    for w, p in corrected.items():
        assert idx.get(w) == p, (w, idx.get(w))
    for w in ("उबेर", "एक्स्पायेर", "गभर्मेन्टसित", "गुइन्थ", "जसपासित",
              "तालिबानसित", "पशुपतिसमशेर", "वोडायेर", "सैनिकहरुसित"):
        assert w in idx, w
    for w in ("अयेर", "ईईईईइस्स्स्स्स्स्स्स", "उर्फेर", "पेरेर",
              "बिर्सेयेर", "भलुेर", "लागेकोदेखेर", "हाल्लेर",
              "नामिलेर"):
        assert w not in idx, w
    # 2026-12-14 owner superseded two of the 12-13 HOLDs:
    #   गुरुबासित   -> KEEP    g u r u b a: s i t a  ("guru baa sita")
    #   संस्कारग्रन्थ -> CORRECT s a n s k a: r g r a n th a  ("grantha")
    # नामिलेर stays out, but its real word नमिलेर is admitted.
    for w, p in (("गुरुबासित", "g u r u b a: s i t a"),
                 ("संस्कारग्रन्थ", "s a n s k a: r g r a n th a"),
                 ("नमिलेर", "n a m i l e r a")):
        assert idx.get(w) == p, (w, idx.get(w))
    for w in ("आएर", "उफ्रेर", "परेर", "भुलेर", "हालेर", "बिर्सिएर"):
        assert w in idx, w


def test_review_ledger_is_well_formed():
    ledger = os.path.join(ROOT, "data", "verified", "review_ledger.tsv")
    header, rows = _load(ledger)
    assert header[:3] == ["word", "verdict", "reading"]
    assert rows
    for r in rows:
        assert len(r) == len(header), r
        assert r[1] in {"KEEP", "CORRECT", "HOLD", "CORRUPT"}, r
        if r[1] in {"KEEP", "CORRECT"}:
            assert r[2], r
            assert all(t in INV.VALID for t in r[2].split()), r
