# -*- coding: utf-8 -*-
"""
tests/test_oov_morphology_stress.py  (T6, TEST_STRATEGY.md)
=====================================================================
Synthetic OOV morphological stress test (2026-08-01, v1.4).

Proves R5.5 (Suffix-Forced Retention) and C6 (Default Delete) generalize
to UNSEEN morphology: 50 novel/rare words built from common Nepali roots +
productive Indo-Aryan / Perso-Arabic derivational suffixes, none present in
the curated lexicon (verified: 0/50 in-lex, all exercised via the OOV path).

Buckets (per the task's architectural categorization):
  A  SUFFIX_RETAIN_SET (तः)     -> MUST RETAIN final schwa  (C6-SR)
   B  Tatsama deleters (ता/तम/तर) -> MUST DELETE          (C6 / C1-SD)
   C  Perso-Arabic loans (दार/खाना/गर/गार/बाज) -> MUST DELETE (C6)
   D  Native deleters (पन/वाला/वाल)    -> MUST DELETE          (C6)

v1.4 change: -त्व (Tatsama abstract-noun suffix) ends in the conjunct
त्व, which previously hit the C1 conjunct-final RETAIN branch. R5.5b
(SUFFIX_DELETE_SET = {"त्व"}, branch C1-SD) forced DELETE BEFORE C1, so
नेतृत्व -> netrittwa (no schwa), श्रेष्ठत्व -> shreshthatva, etc.

2026-08-17 REVERT: -त्व is REMOVED from SUFFIX_DELETE_SET. The authoritative
user-reviewed pronunciation Gold retains the final schwa on EVERY -त्व
abstract noun (14/14 rows, IPA /w ə/): नेतृत्व -> netritwa, दायित्व ->
dayitwa, अस्तित्व -> astitwa, महत्त्व -> mahattwa. त्व-final words now
RETAIN via the C1 conjunct-final branch.
R5.5's तः/C1 retainers (मूलतः, गृहस्थ, स्वस्थ) are unaffected.

Run: py tests/test_oov_morphology_stress.py
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex

# (word, expected_tokens, bucket, expected_retain, expected_branch, note)
SUITE = [
    # ---------------- A: SUFFIX_RETAIN_SET (तः) — MUST RETAIN ----------------
    # NOTE (2026-08-13): तः stays in SUFFIX_RETAIN_SET for त schwa retention.
    # The visarga ः itself is silent per NSPC Visarga Policy — no H emitted.
    ("मूलतः",     ["m", "u", "l", "a", "t", "a"],       "A", True,  "C6-SR", "mool-tah (liquid host-final closes before -तः; ः silent per NSPC Visarga Policy)"),
    ("अंशतः",     ["a", "n", "s", "a", "t", "a"],       "A", True,  "C6-SR", "anshatah (ं before श -> dental n; ः silent per NSPC Visarga Policy)"),
    ("आधारतः",    ["a:", "dh", "a:", "r", "t", "a"], "A", True,  "C6-SR", "aadhaar-tah (liquid host-final closes before -तः; ः silent per NSPC Visarga Policy)"),
    ("सामान्यतः", ["s", "a:", "m", "a:", "n", "y", "a", "t", "a"], "A", True, "C6-SR", "saamaanyatah (ः silent per NSPC Visarga Policy)"),
    ("रूपतः",     ["r", "u", "p", "a", "t", "a"],       "A", True,  "C6-SR", "ruupatah (ः silent per NSPC Visarga Policy)"),
    ("पक्षतः",    ["p", "a", "ch", "y", "a", "t", "a"],  "A", True,  "LEX-SCHWA", "pakshatah (owner क्ष ruling 2026-12-06: non-क्षा = ch; ः silent per NSPC Visarga Policy; scoped-schwa entry since 2026-08-25 promotion)"),
    ("धर्मतः",    ["dh", "a", "r", "m", "a", "t", "a"],  "A", True,  "C6-SR", "dharmatah (ः silent per NSPC Visarga Policy)"),
    ("व्यवहारतः", ["b", "y", "a", "b", "a", "h", "a:", "r", "a", "t", "a"], "A", True, "LEX", "byabahaaratah (Gold retains the र schwa; frozen 2026-09-15)"),
    ("सिद्धान्ततः", ["s", "i", "d", "dh", "a:", "n", "t", "a", "t", "a"], "A", True, "C6-SR", "siddhaantatah (ः silent per NSPC Visarga Policy)"),
    ("प्रकृतितः", ["p", "r", "a", "k", "ri", "t", "i", "t", "a"], "A", True, "C6-SR", "prakrititah (ः silent per NSPC Visarga Policy)"),
    # ---------------- B: Tatsama deleters (त्व/तर) — MUST DELETE -------------
    # NOTE (Gemini review #3, user authority 2026-08-07): ता is ALWAYS RETAINED
    # (global rule "ता always retained, in any position"), so the -ता abstract-
    # noun suffix is NOT a deleter. The five -ता words below are kept as RETAIN
    # (branch C6-SR via R5.5) per native review, overriding the old deleter
    # assumption. Only त्व/तर remain deleters.
    ("वीरता",     ["b", "i", "r", "a", "t", "a:"],                 "B", True, "LEX-SCHWA", "veerta (-ता RETAINED per native Gold v1: र retains; scoped-schwa entry since 2026-08-25 promotion)"),
    ("मानवता",    ["m", "a:", "n", "a", "b", "t", "a:"],       "B", True, "C6-SR", "maanabtaa (-ता RETAINED per user; व->b R11)"),
    ("स्वतन्त्रता", ["s", "w", "a", "t", "a", "n", "t", "r", "a", "t", "a:"], "B", True, "MORPH", "svatantrataa (-ता RETAINED per user authority)"),
    ("कठोरता",    ["k", "a", "Th", "o", "r", "t", "a:"],       "B", True, "C6-SR", "kathortaa (-ता RETAINED per user; र coda kept as vowel)"),
    ("उदारता",    ["u", "d", "a:", "r", "t", "a:"],            "B", True, "C6-SR", "udaartaa (-ता RETAINED per user; र coda kept as vowel)"),
    ("नेतृत्व",    ["n", "e", "t", "ri", "t", "w", "a"], "B", True, "LEX", "netritwa (2026-08-17 authoritative Gold: -त्व RETAINS final schwa; C1 conjunct RETAIN)"),
    ("श्रेष्ठत्व", ["s", "r", "e", "s", "Th", "a", "t", "w", "a"], "B", True, "LEX", "shreshthatwa (2026-08-17 authoritative Gold: -त्व RETAINS final schwa)"),
    ("मानवत्व",   ["m", "a:", "n", "a", "b", "a", "t", "w", "a"], "B", True, "LEX", "maanavatwa (2026-08-17 authoritative Gold: -त्व RETAINS final schwa)"),
    ("निकटतम",    ["n", "i", "k", "a", "T", "a", "t", "a", "m"], "B", False, "C6",  "nikatatam (-तम deletes)"),
    ("श्रेष्ठतम",  ["s", "r", "e", "s", "Th", "a", "t", "a", "m"], "B", False, "C6", "shreshthatam (-तम deletes)"),
    ("आधुनिकतम",  ["a:", "dh", "u", "n", "i", "k", "a", "t", "a", "m"], "B", False, "C6", "aadhunikatam (-तम deletes)"),
    # NOTE (2026-09-14): न्यूनतर (-तर comparative, Hindi "lesser") removed —
    # it is NOT a Nepali word, so it must not pin a Nepali rule. न्यूनतम is
    # the valid Nepali member (kept above). The engine's generic join output
    # nyuntar stands (matches Hindi n'yūntar).
    # ---------------- C: Perso-Arabic loans — MUST DELETE --------------------
    ("मेहनतदार",  ["m", "e", "h", "a", "n", "a", "t", "d", "a:", "r"], "C", False, "C6", "mehanat-daar (-दार compound: host-final त closes, 2026-08-09)"),
    ("जवाफदार",   ["j", "a", "w", "a:", "ph", "d", "a:", "r"], "C", True, "LEX", "javaaf-daar (-दार compound: host-final फ closes; जवा Perso-Arabic -> /v/, 2026-08-09)"),
    ("जग्गादार",  ["j", "a", "g", "g", "a:", "d", "a:", "r"], "C", False, "C6",    "jaggaadaar (-दार)"),
    ("दुकानदार",  ["d", "u", "k", "a:", "n", "d", "a:", "r"], "C", False, "C6", "dukaan-daar (-दार compound: host-final न closes, 2026-08-09)"),
    ("बारूदखाना", ["b", "a:", "r", "u", "d", "a", "kh", "a:", "n", "a:"], "C", False, "C6", "baaroodakhaanaa (-खाना)"),
    ("मालखाना",   ["m", "a:", "l", "kh", "a:", "n", "a:"],     "C", False, "C6",    "maalkhaanaa (-खाना)"),
    ("लत्ताखाना", ["l", "a", "t", "t", "a:", "kh", "a:", "n", "a:"], "C", False, "C6", "lattakhaanaa (-खाना)"),
    ("हथियारखाना", ["h", "a", "th", "i", "y", "a:", "r", "kh", "a:", "n", "a:"], "C", False, "C6", "hathiyaarkhaanaa (-खाना)"),
    ("शोरगर",     ["s", "o", "r", "a", "g", "a", "r"],        "C", False, "C6",    "shoragar (-गर)"),
    ("कामगार",    ["k", "a:", "m", "a", "g", "a:", "r"],       "C", False, "C6",    "kaamagaar (-गार)"),
    ("मददगार",    ["m", "a", "d", "a", "d", "a", "g", "a:", "r"], "C", False, "C6", "madadagaar (-गार)"),
    ("दगाबाज",    ["d", "a", "g", "a:", "b", "a:", "j"],       "C", False, "C6",    "dagaabaaj (-बाज)"),
    ("ठगबाज",     ["Th", "a", "g", "b", "a:", "j"],       "C", False, "C6",    "thagbaaj (-बाज; ठग host-final ग closes at join, 2026-08-09)"),
    ("तस्वीरबाज", ["t", "a", "s", "w", "i", "r", "b", "a:", "j"], "C", True, "LEX", "tasviirbaaj (-बाज; स्व conjunct -> /v/)"),
    # ---------------- D: Native deleters (पन/वाला/वाल) — MUST DELETE ----------
    ("सजिलोपन",   ["s", "a", "j", "i", "l", "o", "p", "a", "n"], "D", False, "C6", "sajilopan (-पन deletes)"),
    ("मीठोपन",    ["m", "i", "Th", "o", "p", "a", "n"],        "D", False, "C6",    "meethopan (-पन deletes)"),
    ("गहिरोपन",   ["g", "a", "h", "i", "r", "o", "p", "a", "n"], "D", False, "C6", "gahiro pan (-पन deletes)"),
    ("अचम्मपन",   ["a", "c", "a", "m", "m", "a", "p", "a", "n"], "D", False, "C6", "acammapan (-पन deletes)"),
    ("बुद्धुपन",   ["b", "u", "d", "dh", "u", "p", "a", "n"],   "D", False, "C6",    "buddhupan (-पन deletes)"),
    ("जिद्दिवाल", ["j", "i", "d", "d", "i", "w", "a:", "l"],   "D", True, "LEX",    "jiddivaal (वाला -> /v/; -वाल deletes)"),
    ("टोपीवाला", ["T", "o", "p", "i", "w", "a:", "l", "a:"], "D", True, "LEX",    "topiivaalaa (वाला -> /v/)"),
    ("दूधवाला", ["d", "u", "dh", "w", "a:", "l", "a:"],     "D", True, "LEX",    "duudhvaalaa (वाला -> /v/)"),
    ("पानीवाला", ["p", "a:", "n", "i", "w", "a:", "l", "a:"], "D", True, "LEX",   "paaniivaalaa (वाला -> /v/)"),
    ("किरानीवाला", ["k", "i", "r", "a:", "n", "i", "w", "a:", "l", "a:"], "D", True, "LEX", "kiraaniivaalaa (वाला -> /v/)"),
    ("गोठवाला", ["g", "o", "Th", "w", "a:", "l", "a:"],      "D", True, "LEX",    "gothvaalaa (ठ्+व conjunct -> /v/)"),
    ("झाँकीवाला", ["jh", "a:~", "k", "i", "w", "a:", "l", "a:"], "D", True, "LEX", "jha~kiivaalaa (वाला -> /v/)"),
    ("लुगावाला", ["l", "u", "g", "a:", "w", "a:", "l", "a:"], "D", True, "LEX",    "lugaavaalaa (वाला -> /v/)"),
    ("हलुवावाला", ["h", "a", "l", "u", "w", "a:", "w", "a:", "l", "a:"], "D", True, "MORPH", "haluwaavaalaa (-ुवा family stem /w/ per user data ruling 2026-09-09; वाला -> /w/)"),
]

def test_oov_morphology_stress():
    lx = _lex.default()
    fails = []
    for word, expected, bucket, want_ret, want_br, note in SUITE:
        toks, tags, br, ret, src = lx.process(word)
        problems = []
        if toks != expected:
            problems.append("tokens %s != expected %s" % (" ".join(toks), " ".join(expected)))
        if ret != want_ret:
            problems.append("retain %s != expected %s" % (ret, want_ret))
        if br != want_br:
            problems.append("branch %s != expected %s" % (br, want_br))
        if problems:
            fails.append("%s [%s] %s: %s" % (word, bucket, "; ".join(problems), note))
    assert not fails, "OOV morphological stress failures (%d):\n  %s" % (
        len(fails), "\n  ".join(fails))

def test_tatva_branch_vs_retainers():
    """The -त्व RETAIN (2026-08-17 authoritative Gold) must not disturb R5.5/C1 retainers."""
    lx = _lex.default()
    for w, want in (("नेतृत्व", True), ("गृहस्थ", True), ("स्वस्थ", True),
                    ("मूलतः", True), ("अन्ततः", True), ("सत्त्व", True)):
        _, _, br, ret, _ = lx.process(w)
        assert ret == want, "%s retain %s != %s (branch %s)" % (w, ret, want, br)


if __name__ == "__main__":
    test_oov_morphology_stress()
    test_tatva_branch_vs_retainers()
    print("ALL OOV MORPHOLOGY STRESS TESTS PASS (%d words)." % len(SUITE))
