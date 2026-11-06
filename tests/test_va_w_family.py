# -*- coding: utf-8 -*-
"""
tests/test_va_w_family.py
=====================================================================
Regression gate for the native-ear व -> /w/ family (sessions 1-3).

An intervocalic व following उ is realized as the labial-velar glide /w/
in spoken Nepali (NOT the Hindi /b/), for the curated common words:

    बुवा  (father)    -> buwaa   [buwaː]     (बुबा = bubaa is the ब spelling)
    बुवाआमा (parents) -> buwaa aamaa
    खुवा  (milk-sweet) -> khuwaa  [kʰuwaː]
    जिजुबुवा (grandfather) -> jijubuwaa
    धुवाँ (smoke)     -> dhuwaa~ [d̪ʱuwaː]
    गबुवा (vessel)    -> gabuwaa [ɡəbuwaː]

The /b/ default and the /v/ fricative set are untouched:
    सुविधा -> subidha, अनुवाद -> anuba:d, वन -> ban, विकास -> bika:s

PIN UPDATE 2026-11-06 (owner ruling: "कुवा, खुवा, रुवा, मेवा are all
pronounced as wa"). The old /b/ control नुवाकोट -> nuba:koT asserted the
pre-ruling design (the -ुवा /w/ rule fired only at word end or before a
productive attachment, so a compound continuation reverted it to /b/).
The owner's झरुवारासीमा ruling has exactly that shape, so control and
positive case swap: नुवाकोट is now a /w/ family row, and अनुवाद — an
ATTESTED Gold /b/ row — takes over as the /b/ boundary control.

NATIVE_W_WHITELIST (native decision 2026-08-12, post-red-team repair): the व
in रावल/निवास/आवश्यक is the glide /w/ (Rawal, niwaas, aawashyak), NOT /ʋ/:
    रावल -> ra:wal, निवास -> niwa:s, आवश्यक -> a:washyak
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex

# (word, expected_tokens, note)
W_FAMILY = [
    ("बुवा",      ["b", "u", "w", "a:"],            "buwaa (father; व -> w glide)"),
    ("बुबा",      ["b", "u", "b", "a:"],            "bubaa (ब spelling variant)"),
    ("बुवाआमा",   ["b", "u", "w", "a:", "a:", "m", "a:"], "buwaa aamaa (parents)"),
    ("बुवालाई",   ["b", "u", "w", "a:", "l", "a:", "i"], "buwaa-laa'i (case suffix)"),
    ("खुवा",      ["kh", "u", "w", "a:"],           "khuwaa (milk-sweet)"),
    ("खुवाको",    ["kh", "u", "w", "a:", "k", "o"],  "khuwaa-ko"),
    ("जिजुबुवा",  ["j", "i", "j", "u", "b", "u", "w", "a:"], "jijubuwaa (grandfather)"),
    ("जिजुबुवालाई", ["j", "i", "j", "u", "b", "u", "w", "a:", "l", "a:", "i"],
     "jijubuwaa-laa'i"),
    ("धुवाँ",     ["dh", "u", "w", "a:~"],          "dhuwaa~ (smoke)"),
    ("धुवाँको",   ["dh", "u", "w", "a:~", "k", "o"], "dhuwaa~-ko"),
    ("गबुवा",     ["g", "a", "b", "u", "w", "a:"],   "gabuwaa (vessel)"),
    # NATIVE_W_WHITELIST (native decision 2026-08-12): /w/, not /ʋ/.
    ("रावल",      ["r", "a:", "w", "a", "l"],        "ra:wal (w, NATIVE_W_WHITELIST)"),
    ("रावलले",    ["r", "a:", "w", "a", "l", "l", "e"], "ra:wal-le (whitelist + ले)"),
    ("निवास",     ["n", "i", "w", "a:", "s"],        "niwa:s (w, NATIVE_W_WHITELIST)"),
    ("निवासमा",   ["n", "i", "w", "a:", "s", "m", "a:"], "niwa:s-ma (whitelist + मा)"),
    ("आवश्यक",    ["a:", "w", "a", "s", "y", "a", "k"], "a:washyak (w, NATIVE_W_WHITELIST)"),
    ("आवश्यकता",  ["a:", "w", "a", "s", "y", "a", "k", "t", "a:"], "a:washyakta (w, verified)"),
    # जुवा (native ruling 2026-09-03): "gambling" — u-context व is the glide
    # /w/ (juwaa), parallel to बुवा/खुवा. Covers जस्तो/मा/भन्दा attachments.
    ("जुवा",      ["j", "u", "w", "a:"],              "juwaa (w, NATIVE_W_WHITELIST)"),
    ("जुवाजस्तो", ["j", "u", "w", "a:", "j", "a", "s", "t", "o"], "juwaa-jasto (whitelist + जस्तो)"),
    ("जुवामा",    ["j", "u", "w", "a:", "m", "a:"],   "juwaa-ma (whitelist + मा)"),
    ("जुवाभन्दा", ["j", "u", "w", "a:", "bh", "a", "n", "d", "a:"], "juwaa-bhanda (whitelist + भन्दा)"),
    # Owner ruling 2026-11-06 — vowel+वा is /w/ EVEN before a NON-productive
    # continuation. The second row is the owner's exact sentence word.
    ("मेवा",      ["m", "e", "w", "a:"],            "mewaa (े + वा -> w)"),
    ("नुवाकोट",   ["n", "u", "w", "a:", "k", "o", "T"], "nuwa:koT (medial -ुवा, 2026-11-06)"),
]

# Words that must stay /b/ or /v/ (untouched).
CONTROLS = [
    ("सुविधा",    ["s", "u", "b", "i", "dh", "a:"], "subidha (b)"),
    ("अनुवाद",    ["a", "n", "u", "b", "a:", "d"],  "anuba:d (b, Gold /b/ exception stem)"),
    ("बेवारिस",   ["b", "e", "b", "a:", "r", "i", "s"], "bewa:ris stays /b/ (Gold)"),
    ("देवानगन्ज", ["d", "e", "b", "a:", "n", "g", "a", "n", "j"], "deba:nganj stays /b/ (NATIVE)"),
    ("वन",        ["b", "a", "n"],                   "ban (native व -> b)"),
    ("विकास",     ["b", "i", "k", "a:", "s"],        "bika:s (native व -> b)"),
    ("वस्तु",     ["b", "a", "s", "t", "u"],         "bastu (b)"),
]


def test_va_w_family():
    lx = _lex.default()
    fails = []
    for word, expected, note in W_FAMILY:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)" % (word, toks, expected, note))
    assert not fails, "व->w family failures: %s" % fails


def test_va_b_v_controls_unchanged():
    lx = _lex.default()
    fails = []
    for word, expected, note in CONTROLS:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)" % (word, toks, expected, note))
    assert not fails, "व->b/v controls changed: %s" % fails


if __name__ == "__main__":
    test_va_w_family()
    test_va_b_v_controls_unchanged()
    print("ALL व->w FAMILY + CONTROL CHECKS PASS.")
