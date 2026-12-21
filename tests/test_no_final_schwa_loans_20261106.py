# -*- coding: utf-8 -*-
"""Owner ruling, 6 November 2026: English loans are TRANSLITERATED.

    "nothing retains last schwa (a) in वर्ल्ड्स = warlD-sa,
     सेन्ट्रलाइज्ड = senTrlaij-Da, माइक्रोभोल्ट = maikro-bhol-Ta"

and, for the compound family,

    "s a ph T b ai ng k is correct — two words, soft and bank, सफ्ट and बैंक"

A full census of the 5,501 `is_loanword` rows found 54 ending in /a/.
43 are legitimate because the /a/ belongs to a Nepali tail (-बाट, -सँग,
-तर्फ, -सम्म, ...) or to a protected native / Gold-derived word. 11 were
bare English stems carrying a stray final schwa, 4 rows belong to the
सफ्ट + बैंक compound family, and 1 (वीकेन्ड) was a mis-tagged loan.

The fix is 14 PER-WORD governed lexicon rows. By owner doctrine there is NO
systemic loan व/schwa rule: loan material lives in the packaged lexicon, one
row per word. Every ECHO pin was repaired by rewriting `verified_phones` and
LEAVING `engine_phones` untouched (blind-spot 11) — reverting the engine
column would destroy the evidence of what the engine used to say.

Blast radius: file swap + FRESH interpreter on both sides, whole corpus
(206,700 words), plus a pure `rules.segment` control. See
D:\\nspc_output\\20261106_final_a_blast_radius.md.
"""
import io
import os

from nspc.core.text import phonemize_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _tokens(word):
    """Join ALL occurrence records — [0] is only the first token."""
    out = []
    for occ in phonemize_text(word):
        out.extend(occ["phones"].split())
    return out


def _check(table):
    bad = []
    for word, expected in table.items():
        got = _tokens(word)
        want = expected.split()
        if got != want:
            bad.append("%s: got %r want %r" % (word, " ".join(got),
                                                " ".join(want)))
    assert not bad, "\n".join(bad)


# ---------------------------------------------------------------------------
# The 14 owner-ruled repairs.
# ---------------------------------------------------------------------------
REPAIRED = {
    # 10 bare English stems — ECHO pins that copied the engine-of-the-day
    "डिसेन्ट्रलाइज्ड":   "D i s e n T r l a: i j D",
    "सेन्ट्रलाइज्ड":     "s e n T r l a: i j D",
    "वर्ल्ड्स":         "w a r l D s",
    "एक्स्क्याभेटिङ्ग":  "e k s k y a: bh e T i ng g",
    "एक्स्ट्र्याक्टिङ्ग": "e k s T r y a: k T i ng g",
    "इन्टरलक्ड":       "i n T a r a l a k D",
    "इन्टर्न":          "i n T a r n",
    "डिजिटलाइज्ड":      "D i j i T a l a: i j D",
    "माइक्रोभोल्ट":     "m a: i k r o bh o l T",
    "युजेन":           "y u j e n",
    # सफ्ट + बैंक / बैङ्क: no junction /a/ AND no final /a/
    "सफ्टबैंक":         "s a ph T b ai ng k",
    "सफ्टबैङ्क":        "s a ph T b ai ng k",
    "सफ्टबैङ्कसहित":    "s a ph T b ai ng k s a h i t",
    # mis-tagged English loan "weekend"; keep /w/, drop stray final /a/
    "वीकेन्ड":          "w i k e n D",
}

# Repaired stems must ALSO be inherited by inflected forms. These have no
# lexicon row of their own, so they prove the corrected stem is what the
# composition machinery sees, not just an isolated whole-word pin.
INHERITED = {
    "वर्ल्ड्समा":    "w a r l D s m a:",
    "वीकेन्डमा":    "w i k e n D m a:",
    "सफ्ट":         "s a ph T",
    "बैंक":         "b ai ng k",
    "बैङ्क":        "b ai ng k",
}

# Words that MUST NOT move. Native /a/, Gold-derived readings, Nepali tails
# and the सोफ्ट- family (held for the owner's ear) all stay as they were.
CONTROLS = {
    "प्रस्ट":            "p r a s T a",        # Gold-derived
    "परराष्ट्र":        "p a r a r a: s T r a",  # native Tatsama, USER-CONFIRMED
    "लिंग":             "l i ng g a",         # owner ruled NOT an English loan
    "गुरुग्रन्थ":       "g u r u g r a n th a",
    "वेबपेजबाट":        "w e b p e j b a: T a",   # /a/ belongs to -बाट
    "डिजिटलाइजेसनतर्फ": "D i j i T a l a: i j e s a n t a r ph a",  # -तर्फ
    "इन्टर्नका":        "i n T a r n a k a:",
    "इन्टर्नशिप":       "i n T a r n a s i p",
    "सहित":            "s a h i t",
    # OWNER RULING 2026-11-07 (supersedes the earlier HOLD): सोफ्टबैंक is a
    # spelling variant of सफ्टबैंक, not a different pronunciation. Full guard
    # lives in tests/test_owner_rulings_20261107.py.
    "सोफ्टबैंक":        "s a ph T b ai ng k",
    "सोफ्टबैंकको":      "s a ph T b ai ng k k o",
    "सोफ्टबैंकलाई":     "s a ph T b ai ng k l a: i",
    "सोफ्टबैंकले":      "s a ph T b ai ng k l e",
}

# Historical engine column for the 11 rows that had a lexicon entry. A repair
# must NEVER rewrite engine_phones. (वीकेन्ड and the two सफ्टबैंक tails have
# an empty / distinct engine column, recorded below.)
ENGINE_HISTORY = {
    "डिसेन्ट्रलाइज्ड":   "D i s e n T r l a: i j D a",
    "सेन्ट्रलाइज्ड":     "s e n T r l a: i j D a",
    "वर्ल्ड्स":         "b a r l D s a",
    "एक्स्क्याभेटिङ्ग":  "e k s k y a: bh e T i ng g a",
    "एक्स्ट्र्याक्टिङ्ग": "e k s T r y a: k T i ng g a",
    "इन्टरलक्ड":       "i n T a r a l a k D a",
    "इन्टर्न":          "i n T a r n a",
    "डिजिटलाइज्ड":      "D i j i T a l a: i j D a",
    "माइक्रोभोल्ट":     "m a: i k r o bh o l T a",
    "युजेन":           "y u j e n a",
    "सफ्टबैंक":         "s a ph T a b ai ng k",
    "सफ्टबैङ्क":        "s a ph T a b ai ng k a",
    "सफ्टबैङ्कसहित":    "s a ph T a b ai ng k a s a h i t",
    "वीकेन्ड":          "",
}


def _rows():
    rows = {}
    with io.open(LEX, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            rows[p[0]] = p
    return rows


def test_owner_ruled_english_loans_have_no_stray_final_schwa():
    _check(REPAIRED)
    _check(INHERITED)


def test_no_collateral_damage_on_native_gold_and_nepali_tails():
    _check(CONTROLS)


def test_every_repaired_row_is_declared_and_not_an_echo_pin():
    """Blind-spot 11: verified_phones != engine_phones, engine left alone.

    An ECHO pin freezes the engine-of-the-day. Rewriting BOTH columns would
    erase the only record of the old (wrong) reading.
    """
    rows = _rows()
    for word, reading in REPAIRED.items():
        assert word in rows, "%s: governed lexicon row disappeared" % word
        p = rows[word]
        assert len(p) == 12, "%s: lexicon schema broken (%d cols)" % (word, len(p))
        assert p[1] == reading, "%s: verified_phones not repaired" % word
        assert p[1] and p[1].split()[-1] != "a", (
            "%s: stray final /a/ is back" % word)
        assert p[2] == ENGINE_HISTORY[word], (
            "%s: engine_phones was rewritten — provenance lost" % word)
        if ENGINE_HISTORY[word]:
            assert p[1] != p[2], "%s is still an ECHO pin" % word
        assert p[10] == "NATIVE", "%s: phones_source moved" % word


def test_lexicon_row_order_and_count_are_preserved():
    """A rewrite must touch only columns, never reorder or drop lines."""
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        lines = fh.read().splitlines()
    data = [ln for ln in lines if ln and not ln.startswith("#")]
    # 9592 at dca7220 + 5 owner-ear rows 2026-11-07 + 11 held-out ear
    # review rows (8-case ruling, 2026-11-07) = 9608, + 62 owner-ruled
    # loan-join rows (2026-11-08) = 9670, + 13 owner-ruled dative-spelling
    # rows (2026-11-09) = 9683, + 6 owner-correction rows (2026-11-10) =
    # 9689. The 63rd queue word फुटबलर्स was an in-place ECHO repair, so
    # it adds no row. + 8 autonomous v4 cycle-1 spelling-variant rows
    # 9697 at cycle 1, + 31 cycle-2 + 6 cycle-3 rows (+owner review 2026-11-19) = 10499. (+152 auto_094238 2026-12-05) (+119 auto_114235 2026-12-05) (+14 strict review 20261205_194346) (-3 va package prunes 2026-12-05) (+8 compound-schwa fixes 2026-12-06) (+4 owner rulings 2026-12-06)
    # (+14 strict review 20261205_194346)
    assert len(data) == 14557, "unexpected lexicon data-row count: %d" % len(data)
    words = [ln.split("\t")[0] for ln in data]
    assert len(set(words)) == len(words), "duplicate lexicon word rows"
