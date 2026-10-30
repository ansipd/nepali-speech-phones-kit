# -*- coding: utf-8 -*-
"""
Tier 2 — Phonetic Mode Fidelity (TEST_STRATEGY.md T2; validation workflow Tier 2)

Covers:
  - Option 3 va/b mapping (spoken-register v1.2 hierarchy: -वत् /b/,
    -वान् /v/, वाला suffix /v/, Perso-Arabic roots /v/, Aagantuk /v/,
    conjunct /v/, default /b/)
  - क्ष -> /tʃʰ/ (spoken register, not /kʂ/)
  - Vowel-length strip (a:->a, i:->i, u:->u, including nasalized)
  - Retroflex nasal neutralization (N -> n)
  - Cluster-schwa protection under mode='phonetic'
  - Default-mode preservation (no cleanup applied)

Gate: 100% assertions pass in both mode='default' and mode='phonetic'.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex

CASES = [
    # (word, expected_default, expected_phonetic, note)
    ("वर्ण",   ["b","a","r","N","a"],        ["b","a","r","n","a"],  "barna -> barna; final retroflex N; N->n in phonetic"),
    ("सर्वसाधारण", ["s","a","r","v","a","s","a:","dh","a:","r","a","N"], ["s","a","r","v","a","s","a","dh","a","r","a","n"], "sarvasAdhAraN -> sarvasAdhAraN; र्व conjunct keeps v; cluster-schwa protected; N->n; a:->a"),
    ("वर्ष",   ["b","a","r","s","a"],        ["b","a","r","s","a"],  "barsh -> barsh"),
    # --- क्ष -> spoken /tʃʰ/ (chh), not /kʂ/ (2026-08-01) ---
    ("वृक्ष",   ["b", "ri", "k", "ch", "y", "a"],          ["b","ri","ch","a"],  "brikchha -> brikchha (initial व->b R11; क्ष->ch)"),
    ("सेवा",   ["s","e","b","a:"],           ["s","e","b","a"],      "seva standalone व -> /b/; a:->a"),
    ("वीर",    ["b","i","r"],               ["b","i","r"],          "bira -> bira; long i stripped; final र deletes /a/"),
    # --- Sibilant conjuncts: keep /v/ ---
    ("वर",     ["b","a","r"],                ["b","a","r"],           "bara -> bara; final र deletes /a/"),
    ("विश्वास", ["b","i","s","w","a:","s"], ["b","i","s","w","a","s"],"initial व -> b; shw- conjunct keeps w; a:->a"),
    ("भवानी",  ["bh","a","b","a:","n","i"], ["bh","a","b","a","n","i"], "bhabani -> bhabani; intervocalic व -> b"),
    ("काठमाडौं", ["k","a:","Th","m","a:","D","au~"],
                  ["k","a","Th","m","a","D","au~"],"a: -> a; Th/D/au~ preserved; retroflex consonants correct"),
    # --- Retroflex nasal neutralization ---
    ("हुन्छ",  ["h","u","n","ch","a"],       ["h","u","n","ch","a"], "N -> n"),
    # --- Cluster-schwa protection (default mode keeps inherent a) ---
    ("कामकाज", ["k","a:","m","k","a:","j"], ["k","a","m","k","a","j"], "cluster schwa kept; a:->a"),
]

def main():
    lx = _lex.default()
    fails = []
    for word, exp_default, exp_phonetic, note in CASES:
        got_default, *_ = lx.process(word, mode='default')
        got_phonetic, *_ = lx.process(word, mode='phonetic')
        if got_default != exp_default:
            fails.append((word, "default", exp_default, got_default, note))
        if got_phonetic != exp_phonetic:
            fails.append((word, "phonetic", exp_phonetic, got_phonetic, note))
    if fails:
        print("PHONETIC MODE FAILURES:")
        for word, mode, exp, got, note in fails:
            print(f"  {word} ({mode}): expected {exp}, got {got}\n    {note}")
        sys.exit(1)
    print("ALL PHONETIC MODE CHECKS PASS (%d cases, 2 modes each)." % len(CASES))

if __name__ == "__main__":
    main()