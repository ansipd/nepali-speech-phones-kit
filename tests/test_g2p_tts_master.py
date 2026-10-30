# -*- coding: utf-8 -*-
"""
tests/test_g2p_tts_master.py
=========================================================================
TTS G2P Master Regression Suite (2026-08-02 overhaul).

The 20 canonical targets below are the exact token sequences the TTS
pipeline must produce for this word list. They lock in the five modules of
the 2026-08-02 G2P overhaul:

  M1  Anti-over-deletion: conjunct live-second /a/ retention
      (अत्यधिक, बाध्यात्मक, नियमावली) + liquid-coda prev-matra guard
      (नियमावली -> ...m a: w a l i:, not ...m a: w l i:).
  M2  Compound/internal syncope suffixes: नगर/पुर/गन्ज/जोर/मध्ये/भन्दा
      (विराटनगर, भरतपुर, वीरगन्ज, कमजोर, मुलुकमध्ये, युनिटभन्दा, बर्दघाट).
  M3  English loan phonotactics: medial clusters drop the intrusive schwa
      (लोडसेडिङ D-s, ट्रान्सफर्मर s-ph, टेक्सटायल/टेक्सटाइल/सबस्टेसन s-T,
      बिटकोइन T-k) and य-as-/ai/ realizes /i/ (टेक्सटायल -> ...T a: i l).
  M4  Curated व -> /w/ set only: इनरूवा, बुटवल, वे, आवर, नियमावली. Existing
      /v/ loans (पावर, वजन, ...) and native तत्सम /b/ words (वस्तु,
      वातावरण) are untouched.
  M5  Verb-final live /a/: नेछ future-copula detected as a live-final verb
      (पुर्याउनेछ -> ...n e ch a, not ...n e ch).
  M6  Conjunct/cluster-final English-proper-noun loans drop the trailing /a/
      (डोनाल्ड, पोस्ट, इमिरेट्स) via the curated foreign tag (C5 donor-no-schwa).
  M7  Foreign hosts ALWAYS drop their join schwa before the postpositions/
      suffixes ले, सँग, माथि, लगायत (ट्रम्पले -> Trample, ट्रम्पसँग ->
      Trampsãga); माथि/लगायत are new compound-suffix join triggers
      (इरानमाथि, पाकिस्तानलगायत).
  M8  Loan medial s-l keeps its separating /a/ (सोसलमा -> sosalma:, NOT
      soslma:); the curated-native _DELETE_SCHWA (स,ल) coda is suppressed
      inside foreign contexts.

सबस्टेसन is asserted as स-ब-स्-ट... -> sabSTesan (NOT the older "san").
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import lexicon as _lex

# (Devanagari, expected token sequence)
TARGETS = [
    ("अत्यधिक",     ["a", "t", "y", "a", "dh", "i", "k"]),
    ("बाध्यात्मक",  ["b", "a:", "dh", "y", "a:", "t", "m", "a", "k"]),
    ("नियमावली",    ["n", "i", "y", "a", "m", "a:", "w", "a", "l", "i"]),
    ("यद्यपि",      ["y", "a", "d", "y", "a", "p", "i"]),
    ("विराटनगर",    ["b", "i", "r", "a:", "T", "n", "a", "g", "a", "r"]),
    ("भरतपुर",      ["bh", "a", "r", "a", "t", "p", "u", "r"]),
    ("मुलुकमध्ये",  ["m", "u", "l", "u", "k", "m", "a", "dh", "y", "e"]),
    ("वीरगन्ज",     ["b", "i", "r", "g", "a", "n", "j", "a"]),
    ("कमजोर",       ["k", "a", "m", "j", "o", "r"]),
    ("युनिटभन्दा",  ["y", "u", "n", "i", "T", "bh", "a", "n", "d", "a:"]),
    ("बर्दघाट",     ["b", "a", "r", "d", "a", "gh", "a:", "T"]),
    ("लोडसेडिङ",    ["l", "o", "D", "s", "e", "D", "i", "ng"]),
    ("ट्रान्सफर्मर", ["T", "r", "a:", "n", "s", "ph", "a", "r", "m", "a", "r"]),
    ("टेक्सटायल",   ["T", "e", "k", "s", "T", "a:", "i", "l"]),
    ("टेक्सटाइल",   ["T", "e", "k", "s", "T", "a:", "i", "l"]),
    ("बिटकोइन",     ["b", "i", "T", "k", "o", "i", "n"]),
    ("सबस्टेसन",    ["s", "a", "b", "s", "T", "e", "s", "a", "n"]),
    ("इनरूवा",      ["i", "n", "a", "r", "u", "w", "a:"]),
    ("बुटवल",       ["b", "u", "T", "w", "a", "l"]),
    ("वे",          ["w", "e"]),
    ("आवर",         ["a:", "w", "a", "r"]),
    # --- Modules 6-8 (2026-08-02): loanword final schwa, foreign-host syncope,
    # loan medial-cluster protection.
    ("डोनाल्ड",       ["D", "o", "n", "a:", "l", "D"]),
    ("पोस्ट",         ["p", "o", "s", "T"]),
    ("इमिरेट्स",      ["i", "m", "i", "r", "e", "T", "s"]),
    ("ट्रम्पले",      ["T", "r", "a", "m", "p", "l", "e"]),
    ("ट्रम्पसँग",     ["T", "r", "a", "m", "p", "s", "a~", "g", "a"]),
    ("इरानमाथि",      ["i", "r", "a:", "n", "m", "a:", "th", "i"]),
    ("पाकिस्तानलगायत", ["p", "a:", "k", "i", "s", "t", "a:", "n", "l", "a", "g", "a:", "y", "a", "t"]),
    ("सोसलमा",        ["s", "o", "s", "a", "l", "m", "a:"]),
    # --- Modules 9-10 (2026-08-02 Phase 4): glide-internal /a/ retention + new
    # conjunct-final loans.
    ("गुह्यश्वरी",    ["g", "u", "h", "y", "a", "s", "w", "a", "r", "i"]),
    ("स्वरूप",        ["s", "v", "a", "r", "u", "p"]),
    ("श्वरी",         ["s", "w", "a", "r", "i"]),    ("मर्चेन्ट",      ["m", "a", "r", "c", "e", "N", "T"]),
    ("रिपोर्ट",       ["r", "i", "p", "o", "r", "T"]),
    ("प्रोजेक्ट",     ["p", "r", "o", "j", "e", "k", "T"]),
    ("गूजबम्प",       ["g", "u", "j", "a", "b", "a", "m", "p"]),
    ("डायमन्ड",       ["D", "a:", "i", "m", "a", "N", "D"]),
    ("प्रेसिडेन्ट",   ["p", "r", "e", "s", "i", "D", "e", "N", "T"]),
    ("पेमेनट",        ["p", "e", "m", "e", "n", "a", "T"]),
    ("इम्पेक्स",      ["i", "m", "p", "e", "k", "s"]),
    ("ट्रान्सप्लान्ट", ["T", "r", "a:", "n", "s", "a", "p", "l", "a:", "N", "T"]),
    ("इभेन्ट",        ["i", "bh", "e", "N", "T"]),
    ("ग्राण्ड",        ["g", "r", "a:", "N", "D"]),
    ("चार्ल्स",        ["c", "a:", "r", "l", "s"]),
    ("अप्थाल्मोलोजिष्ट", ["a", "p", "th", "a:", "l", "m", "o", "l", "o", "j", "i", "s", "T"]),
    ("इण्डेक्स",       ["i", "N", "D", "e", "k", "s"]),
    ("एक्सचेञ्ज",      ["e", "k", "s", "a", "c", "e", "N", "j"]),
    ("न्यूयोर्क",       ["n", "y", "u", "y", "o", "r", "k"]),
    ("भेरियन्ट",        ["bh", "e", "r", "i", "y", "a", "N", "T"]),
    ("म्युटेन्ट",       ["m", "y", "u", "T", "e", "N", "T"]),
    ("स्ट्रेन",         ["s", "T", "r", "e", "n"]),
    ("ग्राउन्ड",        ["g", "r", "a:", "u", "N", "D"]),
    ("रिचार्ज",         ["r", "i", "c", "a:", "r", "j"]),
    ("फिचर्ड",          ["ph", "i", "c", "a", "r", "D"]),
    ("बैङ्कर्स",         ["b", "ai", "ng", "k", "a", "r", "s"]),
    ("मेरिगोल्ड",        ["m", "e", "r", "i", "g", "o", "l", "D"]),
    ("इंग्ल्याण्ड",       ["i", "ng", "g", "l", "y", "a:", "N", "D"]),
    ("इंग्ल्याण्डका",     ["i", "ng", "g", "l", "y", "a:", "N", "D", "k", "a:"]),
    ("थाइल्याण्ड",        ["th", "a:", "i", "l", "y", "a:", "N", "D"]),
    ("इंग्ल्यान्डका",     ["i", "ng", "g", "l", "y", "a:", "N", "D", "k", "a:"]),
    ("नेदरल्यान्डस्",     ["n", "e", "d", "a", "r", "a", "l", "y", "a:", "N", "D", "s"]),
    ("कल्याण",            ["k", "a", "l", "y", "a:", "N"]),
    ("हङकङ",              ["h", "a", "ng", "k", "a", "ng"]),
    ("रङगशालामा",          ["r", "a", "ng", "g", "a", "s", "a:", "l", "a:", "m", "a:"]),
    ("मङगलबार",            ["m", "a", "ng", "g", "a", "l", "b", "a:", "r"]),
    ("गौरीशङकर",           ["g", "au", "r", "i", "s", "a", "ng", "k", "a", "r"]),
]

# Non-targets that MUST NOT regress to a Module-4 /w/ or a Module-3 loan rule.
CONTROLS = [
    ("वस्तु",    ["b", "a", "s", "t", "u"]),
    ("वातावरण",  ["b", "a:", "t", "a:", "b", "a", "r", "a", "N"]),
    # Module 10 controls: glide-internal /a/ must NOT be deleted in the
    # ल/र-coda sets either (सलवार/तलवार natural drops) while स्वर/स्वर्ग/स्वर्ण
    # keep their /a/ after the liquid-glide fix.
    ("सलवार",    ["s", "a", "l", "w", "a:", "r"]),
    ("तलवार",    ["t", "a", "l", "w", "a:", "r"]),
    ("राम्ररी",  ["r", "a:", "m", "r", "r", "i"]),
    ("स्वर",     ["s", "v", "a", "r"]),
    ("स्वर्ग",   ["s", "v", "a", "r", "g", "a"]),
    ("स्वर्ण",   ["s", "v", "a", "r", "N", "a"]),
    ("स्वदेशी",  ["s", "v", "a", "d", "e", "s", "i"]),
    ("स्पष्ट",   ["s", "p", "a", "s", "T", "a"]),
]


def main():
    lx = _lex.default()
    fails = 0
    total = 0

    def check(name, got, expected):
        nonlocal fails, total
        total += 1
        ok = got == expected
        if not ok:
            fails += 1
        print("  %-14s -> %s   %s" % (
            name, " ".join(got), "OK" if ok else "FAIL (exp %s)" % " ".join(expected)))
        return ok

    print("=== 35 canonical targets (M1-M10) ===")
    for word, expected in TARGETS:
        toks, _tags, _br, _ret, _src = lx.process(word)
        check(word, toks, expected)

    print("\n=== Module 4 / Module 3 regression controls ===")
    for word, expected in CONTROLS:
        toks, _tags, _br, _ret, _src = lx.process(word)
        check(word, toks, expected)

    print()
    if fails:
        print("MASTER G2P FAILED: %d/%d" % (fails, total))
        sys.exit(1)
    print("MASTER G2P PASS: %d/%d" % (total, total))


if __name__ == "__main__":
    main()
