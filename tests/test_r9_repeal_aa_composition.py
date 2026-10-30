# -*- coding: utf-8 -*-
"""
tests/test_r9_repeal_aa_composition.py
=====================================================================
Regression gate for the R9 REPEAL (owner ruling 2026-09-15, "Option A":
strict composition).

HISTORY. Until 2026-09-15 the engine carried rule R9, which coalesced
    ा + इ  ->  ai      ा + उ  ->  au
in words it judged foreign. R9 was the ONLY non-compositional rule in the
segmenter, and its trigger was unreliable: `auto_tag("राउन्ड")["foreign"]`
was False yet R9 fired; डाइमन्ड/मोबाइल/साइकल/भ्वाइस/ताइवान split while
डाउन/साउथ/माउन्ट coalesced. It also made the Gold contradict itself —
अनलाइन was coalesced standalone but split inside अनलाइनखबर, and साइकल was
split standalone but coalesced inside मोटरसाइकल.

The owner ruled for strict composition: ONE WRITTEN UNIT -> ONE PHONE.
    ा = a:      इ = i      उ = u
so ा+इ is the TWO-vowel sequence [aː i] and ा+उ is [aː u], in every word,
loan or native. R9 was repealed; 24 Gold rows were brought into line and
the tree is now internally consistent (before: ा+इ split 42 / coalesced 18,
ा+उ split 30 / coalesced 6; after: 0 coalesced).

IMPORTANT — this is NOT a claim that the diphthongs [aɪ]/[aʊ] are absent
from the language. They are the values of the WRITTEN units ै (ai) and
ौ (au), which is exactly why the invariant test below is stated as
"every ai/au token is backed by a written ै/ऐ/ौ/औ".

Roman input via LOAN_LATIN (online -> अनलाइन) is also covered.
"""
import sys, os, io, csv
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex
from nspc.core import inventory as _inv
from nspc.core import normalize_text as _nt
from nspc.core import resources as _res

# (word, expected_tokens, note)
# Every one of these previously coalesced under R9. Under Option A they are
# strict compositions: ा -> a:, and इ/उ stay their own vowel.
COMPOSITION_CASES = [
    # --- previously coalesced ा+इ (R9 ai) ---------------------------------
    ("अनलाइन",      ["a", "n", "l", "a:", "i", "n"],        "online: ा+इ = a: i"),
    ("अनलाइनखबर",   ["a", "n", "l", "a:", "i", "n", "kh", "a", "b", "a", "r"],
                                                            "online-khabar: same reading as standalone (Gold consistency)"),
    ("लाइन",        ["l", "a:", "i", "n"],                   "line"),
    ("लाइन्स",      ["l", "a:", "i", "n", "s"],              "lines"),
    ("लाइफ",        ["l", "a:", "i", "ph"],                  "life"),
    ("लाइसेन्स",    ["l", "a:", "i", "s", "e", "n", "s"],    "licence"),
    ("वाइफ",        ["w", "a:", "i", "ph"],                  "wife (व -> w)"),
    ("हाइकर्स",     ["h", "a:", "i", "k", "a", "r", "s"],    "hikers"),
    ("टाइम्स",      ["T", "a:", "i", "m", "s"],              "Times"),
    ("चाइल्ड",      ["c", "a:", "i", "l", "D"],              "child"),
    ("माइन्ड",      ["m", "a:", "i", "n", "D"],              "mind"),
    ("साइकल",       ["s", "a:", "i", "k", "a", "l"],         "cycle"),
    ("मोटरसाइकल",   ["m", "o", "T", "a", "r", "s", "a:", "i", "k", "a", "l"],
                                                            "motorcycle: साइकल keeps a: i inside the compound"),
    ("असाइनमेन्ट",  ["a", "s", "a:", "i", "n", "m", "e", "n", "T"], "assignment"),
    ("टेक्सटाइल",   ["T", "e", "k", "s", "T", "a:", "i", "l"], "textile"),
    ("थाइल्याण्ड",  ["th", "a:", "i", "l", "y", "a:", "N", "D"], "Thailand"),
    # --- previously coalesced ा+उ (R9 au) ---------------------------------
    ("डाउन",        ["D", "a:", "u", "n"],                   "down"),
    ("डाउनलोड",     ["D", "a:", "u", "n", "l", "o", "D"],    "download"),
    ("काउन्सिल",    ["k", "a:", "u", "n", "s", "i", "l"],    "council"),
    ("साउथ",        ["s", "a:", "u", "th"],                  "south"),
    ("माउन्ट",      ["m", "a:", "u", "n", "T"],              "mount"),
    ("ग्राउन्ड",    ["g", "r", "a:", "u", "n", "D"],         "ground"),
    ("राउन्ड",      ["r", "a:", "u", "n", "D"],              "round: the word that started the ruling"),
]

# Native words: unchanged by the repeal (they were never coalesced).
# The two-vowel reading [aː i] / [aː u] must stay byte-identical.
NATIVE_CASES = [
    ("भाइ",    ["bh", "a:", "i"],        "bhaai (brother) keeps [bʱaːi]"),
    ("दाइ",    ["d", "a:", "i"],         "daai keeps [daːi]"),
    ("साइनो",  ["s", "a:", "i", "n", "o"], "saaino (relation) keeps [saːino]"),
    ("पाइयो",  ["p", "a:", "i", "y", "o"], "paaiyo keeps [paːijo]"),
    ("छाइ",    ["ch", "a:", "i"],        "chaai keeps [tʃʰaːi]"),
    ("आइतबार", ["a:", "i", "t", "a", "b", "a:", "r"], "aaitabaar (Sunday) keeps [aːitəbaːr]"),
    ("जाउँ",   ["j", "a:", "u~"],        "jaaũ keeps [dʒaːũ]"),
]

# Words whose ai/au token IS legitimate: it comes from the written unit
# ै (ai) or ौ (au), not from a ा+इ / ा+उ coalescence.
LEGITIMATE_DIPHTHONG_CASES = [
    ("बैंक",   ["b", "ai", "ng", "k"],       "bank: ै = ai"),
    ("फैसला",  ["ph", "ai", "s", "a", "l", "a:"], "faisala: ै = ai"),
    ("मौसम",   ["m", "au", "s", "a", "m"],   "mausam: ौ = au"),
    ("औषध",    ["au", "s", "a", "dh"],       "aushadha: independent औ = au"),
]

# Letters that legitimately produce the ai / au tokens.
_AI_LETTERS = "\u0948\u0910"   # ै  ऐ
_AU_LETTERS = "\u094c\u0914"   # ौ  औ


def test_aa_i_and_aa_u_are_strict_composition():
    """R9's coalescence must stay repealed: ा+इ -> a: i, ा+उ -> a: u."""
    lx = _lex.default()
    fails = []
    for word, expected, note in COMPOSITION_CASES:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)"
                         % (word, toks, expected, note))
    assert not fails, "Option A composition failures: %s" % fails


def test_native_two_vowel_unchanged():
    lx = _lex.default()
    fails = []
    for word, expected, note in NATIVE_CASES:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)"
                         % (word, toks, expected, note))
    assert not fails, "Native two-vowel words changed: %s" % fails


def test_written_ai_au_units_still_produce_the_diphthong():
    """The repeal removed the ा+इ/ा+उ shortcut ONLY. The written units
    ै/ऐ (-> ai) and ौ/औ (-> au) are the real source of the diphthongs and
    must be untouched."""
    lx = _lex.default()
    fails = []
    for word, expected, note in LEGITIMATE_DIPHTHONG_CASES:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)"
                         % (word, toks, expected, note))
    assert not fails, "Written ai/au units regressed: %s" % fails


def test_gold_ai_au_tokens_are_letter_backed():
    """WHOLE-GOLD INVARIANT — the real guard against a silent R9 revival.

    For every authoritative Gold row, the number of ai / ai~ tokens must
    equal the number of written ै/ऐ letters, and the number of au / au~
    tokens must equal the number of written ौ/औ letters. A reintroduced
    ा+इ or ा+उ coalescence would produce an ai/au token with no letter
    behind it, and this test would fail immediately.
    """
    rows = []
    with io.open(_res.gold_path(), encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            rows.append(r)
    assert rows, "authoritative Gold is empty"

    violations = []
    n_ai = n_au = 0
    for r in rows:
        word = r["word"]
        # A numeral row (१९७४, १५औं) is realised by the NUMBER module, so its
        # au tokens (नौ -> n au, चौहत्तर -> c au) have no written ौ/औ behind
        # them by construction — this whole-word invariant does not apply.
        # The guard still covers every non-digit Gold row (2026-10-11).
        if any("\u0966" <= c <= "\u096f" for c in word):
            continue
        toks = (r.get("phones") or "").split()
        c_ai = sum(1 for t in toks if t in ("ai", "ai~"))
        c_au = sum(1 for t in toks if t in ("au", "au~"))
        l_ai = sum(1 for ch in word if ch in _AI_LETTERS)
        l_au = sum(1 for ch in word if ch in _AU_LETTERS)
        n_ai += c_ai
        n_au += c_au
        if c_ai != l_ai or c_au != l_au:
            violations.append(
                "%s: ai token=%d letter=%d | au token=%d letter=%d"
                % (word, c_ai, l_ai, c_au, l_au))

    assert n_ai and n_au, "invariant is vacuous — no ai/au tokens found"
    assert not violations, (
        "Gold has ai/au tokens with no written ै/ऐ/ौ/औ behind them "
        "(%d rows) — R9 coalescence has crept back in: %s"
        % (len(violations), violations[:8]))


def test_roman_loan_latin_path():
    # online (Roman) must route through LOAN_LATIN -> अनलाइन.
    assert _nt.is_loan_latin("online")
    for rom, dev in [("online", "अनलाइन"), ("mobile", "मोबाइल"),
                     ("cycle", "साइकल"), ("download", "डाउनलोड"),
                     ("wife", "वाइफ"), ("south", "साउथ")]:
        got = _nt.LOAN_LATIN[rom]
        assert got == dev, "LOAN_LATIN %s -> %s, expected %s" % (rom, got, dev)
    # full pipeline: Roman -> Devanagari -> phones (Option A forms)
    from nspc.core import normalize_text as _nt2
    text = _nt2.normalize_text_pipeline("online mobile")
    lx = _lex.default()
    got = []
    for t in _nt2.tokenize_with_numbers(text):
        if t["kind"] == "devanagari":
            got.append(" ".join(lx.process(t["surface"])[0]))
    assert "a n l a: i n" in got, "online pipeline: %s" % got
    assert "m o b a: i l" in got, "mobile pipeline: %s" % got


if __name__ == "__main__":
    test_aa_i_and_aa_u_are_strict_composition()
    test_native_two_vowel_unchanged()
    test_written_ai_au_units_still_produce_the_diphthong()
    test_gold_ai_au_tokens_are_letter_backed()
    test_roman_loan_latin_path()
    print("ALL OPTION A (R9-REPEAL) CHECKS PASS.")
