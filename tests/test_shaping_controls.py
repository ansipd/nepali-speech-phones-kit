# -*- coding: utf-8 -*-
"""
tests/test_shaping_controls.py
==============================
Unicode shaping controls (ZWJ U+200D, ZWNJ U+200C) are PRODUCTION-REQUIRED
inputs (post-red-team repair 2026-08-12). Nepali users frequently omit them
even when careful typography would use them; their presence or absence must
NEVER change lexical phones.

Normalization contract:
  * ZWJ  (U+200D) — inert, stripped at normalization (canonicalize).
  * ZWNJ (U+200C) — inert shaping control, stripped at normalization.
  * A virama (U+094D) at a stem/attachment boundary is also inert for the
    stem's phones (भगवान्को == भगवानको == bhagwanko).

Metamorphic pairs below must be byte-identical in output.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import text as _text

ZWJ = "\u200d"
ZWNJ = "\u200c"
VIRAMA = "\u094d"

# (name, variants) — every variant must produce the SAME phones.
GROUPS = [
    # halant boundary + ZWNJ omission (native decision: bhagwan + ko)
    ("भगवान्को", [
        "भगवान्को",
        "भगवान" + VIRAMA + "को",
        "भगवान" + VIRAMA + ZWNJ + "को",
        "भगवान" + ZWNJ + "्को",
        "भगवानको",
    ]),
    # भगवान्ले
    ("भगवान्ले", [
        "भगवान्ले",
        "भगवान" + VIRAMA + "ले",
        "भगवान" + VIRAMA + ZWNJ + "ले",
        "भगवानले",
    ]),
    # bare halant stem
    ("भगवान्", [
        "भगवान्",
        "भगवान" + VIRAMA,
        "भगवान" + VIRAMA + ZWNJ,
        "भगवान",
    ]),
    # ZWJ in a conjunct (चिन्‍न vs चिन्न — both = c i n n a)
    ("चिन्न", [
        "चिन्न",
        "चि" + "न" + VIRAMA + ZWJ + "न",
        "चि" + "न" + VIRAMA + ZWNJ + "न",
        "चि" + "न" + VIRAMA + "न",
    ]),
    # ZWJ/ZWNJ in common words
    ("गर्‍यौं", [
        "गर्यौं",
        "गर" + VIRAMA + ZWJ + "यौं",
        "गर" + VIRAMA + ZWNJ + "यौं",
    ]),
    ("व्यवसाय", [
        "व्यवसाय",
        "व" + VIRAMA + ZWJ + "यवसाय",
        "व" + VIRAMA + ZWNJ + "यवसाय",
    ]),
    # stem + attachment with stray ZWNJ (no phonological role)
    ("पावरमा", [
        "पावरमा",
        "पावर" + ZWNJ + "मा",
        "पावर" + ZWJ + "मा",
    ]),
    ("सम्भावनामा", [
        "सम्भावनामा",
        "सम्भावना" + ZWNJ + "मा",
    ]),
]


def _phones(variant):
    return _text.phonemize_word(variant)["phones"]


def test_shaping_control_invariance():
    fails = []
    for name, variants in GROUPS:
        base = _phones(variants[0])
        for v in variants[1:]:
            got = _phones(v)
            if got != base:
                fails.append("%s: %r -> %r, base %r -> %r" %
                             (name, v, got, variants[0], base))
    assert not fails, "shaping-control variants diverged:\n  " + "\n  ".join(fails)


def test_shaping_control_full_text_path():
    """The tokenization path (text-level) also strips shaping controls before
    segmentation: भगवान्+ZWNJ+को in a sentence == भगवान्को."""
    from nspc.core import text as _text2
    s1 = "राम भगवान्को दास"
    s2 = "राम भगवान" + VIRAMA + ZWNJ + "को दास"
    r1 = {r["text"]: r["phones"] for r in _text2.phonemize_text(s1)}
    r2 = {r["text"]: r["phones"] for r in _text2.phonemize_text(s2)}
    assert r1 == r2, "full-text path diverged on shaping controls: %r vs %r" % (r1, r2)


def test_no_crash_on_shaping_controls_only():
    """Stray shaping controls alone (no word) must not crash and must not
    create empty-word records."""
    from nspc.core import text as _text3
    out = _text3.phonemize_text(ZWNJ + ZWJ + " ")
    assert out == [], "stray shaping controls produced records: %r" % out


def test_zwnj_boundary_alignment():
    """phonemize_text strips ZWNJ at its entry (via _prep -> tokenize_
    occurrences) BEFORE scanning, so token/sentence indices and word
    boundaries must be byte-identical to the clean input — no misalignment,
    no phantom/empty tokens, no crash."""
    from nspc.core import text as _text4

    def sig(t):
        return [(r["sentence_id"], r["token_index"], r["text"], r["phones"])
                for r in _text4.phonemize_text(t)]

    def idx_phones(t):
        return [(r["sentence_id"], r["token_index"], r["phones"])
                for r in _text4.phonemize_text(t)]

    # Pure ZWNJ insertion (no virama): the surface, index and phones must all
    # be unchanged.
    clean = "नेपाल सरकारले भगवानको निर्णय गर्यो । मैले भनेको छु"
    zwnj = ("नेपाल" + ZWNJ + " सरकारले" + ZWNJ + " भगवान" + ZWNJ
            + "को निर्णय" + ZWNJ + " गर्यो । " + ZWNJ + "मैले भने" + ZWNJ
            + "को छु" + ZWNJ)
    assert sig(clean) == sig(zwnj), (
        "ZWNJ altered boundaries/indices:\n clean=%r\n zwnj =%r"
        % (sig(clean), sig(zwnj)))

    # Virama + ZWNJ variant: the surface may differ (virama is NOT a ZWNJ and
    # legitimately survives into the record), but indices and phones must be
    # identical — proving the ZWNJ itself caused no drift.
    clean2 = "राम भगवानको दास"
    vira = "राम भगवान" + VIRAMA + ZWNJ + "को दास"
    assert idx_phones(clean2) == idx_phones(vira), (
        "virama+ZWNJ altered indices/phones")

    # a ZWNJ-only blob is inert (no records), and a leading ZWNJ does not
    # shift the first token's index.
    assert _text4.phonemize_text(ZWNJ * 100) == []
    assert sig(ZWNJ + "नेपाल सरकार")[0][1] == 0
