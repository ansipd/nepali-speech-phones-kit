# -*- coding: utf-8 -*-
"""
tests/test_r76_epenthesis_guard.py
=====================================================================
Regression gate for the R7.6 र-onset schwa epenthesis guard (BUG C,
native-audit plan Phase 2).

R7.6 may only insert an epenthetic /a/ after a LIVE onset र that starts
the progressive-participle suffix -रहेको/-रहेछ (गरिरहेको -> gariraheko).
It must NEVER insert after a CODA र:

  * dead र् (halanta): पर्खेर -> parkhera (NOT parakhera)
  * live-coda र before ख+े: अत्तरखेलमा -> attarkhelma (NOT attarakhelma)

The genuine -राखेको suffix is spelled with रा (matra), so it emits
"r a: kh e ..." and never a bare "r kh e" — no epenthesis needed there.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex

# (word, expected_tokens, note)
CASES = [
    # --- dead र् coda: MUST NOT gain an epenthetic schwa ---
    ("पर्खेर",      ["p", "a", "r", "kh", "e", "r", "a"],
     "parkhera (र् is a dead coda; R7.6 must not epenthesize)"),
    ("पर्खे",       ["p", "a", "r", "kh", "e"],
     "parkhe (dead र् coda, no epenthesis)"),
    ("पर्खेको",     ["p", "a", "r", "kh", "e", "k", "o"],
     "parkheko (dead र् coda, no epenthesis)"),
    ("अत्तरखेल",    ["a", "t", "t", "a", "r", "kh", "e", "l"],
     "attarkhel (live-coda र before खे, no epenthesis)"),
    ("अत्तरखेलमा",  ["a", "t", "t", "a", "r", "kh", "e", "l", "m", "a:"],
     "attarkhelma (live-coda र before खे, no epenthesis)"),
    # --- -राखेको suffix: रा matra already carries the vowel ---
    ("राखेको",      ["r", "a:", "kh", "e", "k", "o"],
     "ra:kheko (रा matra; never a bare r kh e)"),
    ("गरिराखेको",   ["g", "a", "r", "i", "r", "a:", "kh", "e", "k", "o"],
     "garira:kheko (रा matra; never a bare r kh e)"),
    ("रखे",         ["r", "a", "kh", "e"],
     "rakhe (live onset र keeps its own schwa; untouched by R7.6)"),
    # --- live onset र in -रहेको suffix: MUST keep the epenthetic schwa ---
    ("गरिरहेको",    ["g", "a", "r", "i", "r", "a", "h", "e", "k", "o"],
     "gariraheko (live onset र in -रहेको; epenthesis fires)"),
    ("भनिरहेको",    ["bh", "a", "n", "i", "r", "a", "h", "e", "k", "o"],
     "bhaniraheko (live onset र; epenthesis fires)"),
    ("खाइरहेको",    ["kh", "a:", "i", "r", "a", "h", "e", "k", "o"],
     "kha:iraheko (live onset र; epenthesis fires)"),
    ("रहेको",       ["r", "a", "h", "e", "k", "o"],
     "raheko (word-initial र; epenthesis fires)"),
    ("रहेछ",        ["r", "a", "h", "e", "ch", "a"],
     "rahecha (word-initial र; epenthesis fires; live छ retains, Gold V3 2026-09-07)"),
    ("रहेछन्",      ["r", "a", "h", "e", "ch", "a", "n"],
     "rahechan (word-initial र; epenthesis fires)"),
]


def test_r76_epenthesis_guard():
    lx = _lex.default()
    fails = []
    for word, expected, note in CASES:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)"
                         % (word, toks, expected, note))
    assert not fails, "R7.6 epenthesis guard failures: %s" % fails


if __name__ == "__main__":
    test_r76_epenthesis_guard()
    print("ALL R7.6 EPENTHESIS GUARD CHECKS PASS.")
