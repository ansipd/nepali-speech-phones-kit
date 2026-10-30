# -*- coding: utf-8 -*-
"""
tests/test_prosody.py
=========================================================================
R10 — Syllabification & Prosodic Medial Schwa Deletion.

An R10 proposal (Gemini) claimed the engine "fails to drop schwas in
सुनसरी/मतलब". Investigation showed this premise is largely FALSE: the coda
attachment (सुनसरी/मन्दिर), postposition boundary (रामले/उसको/घरमा) and
protected-whitelist (सुख/दुख/अब) behaviours were already implemented and
green via rules.py (`_DELETE_SCHWA`, Ohala liquid-coda, R7 join logic, and the
C5b/C3 whitelist) — see rules.py and the R7/R8 audit notes.

The ONLY genuinely failing case was मतलब (CVC.CVC rhythm), fixed as a native-
audited lexical item (lexicon.py curated entry). A blanket "4 bare consonants
-> CVC.CVC" template was REJECTED because समरस (sa-ma-ras) keeps its schwas
and the corpus's only other 4-bare word (घरघर) is a reduplication already
handled by `_is_joined_reduplication`.

The two "regression" expectations from the proposal are intentionally NOT
asserted here because they are linguistically WRONG:
  - "तिमी खेल -> kʰel" would REGRESS R8 (native-audited: तिमी खेल -> khela,
    RETAIN, mid-register imperative).
  - "१२ -> b aː r ə" drops the ɦ: १२ = बाह्र = b aː ɦ r ə (bāhra);
    b aː r ə is बार "year".

All assertions below are native-validated canonical outputs.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nspc.core import lexicon as _lex
from nspc.core.adapters import ipa as _ipa


def check(name, got, expected):
    ok = got == expected
    print("  %-22s -> %s   %s" % (name, got,
                                  "OK" if ok else "FAIL (exp %s)" % expected))
    return ok


def _process(word, prev=None, nxt=None):
    toks, tags, br, ret, src = _lex.default().process(word, prev=prev, nxt=nxt)
    return _ipa.convert(toks)


def main():
    lx = _lex.default()
    fails = 0

    print("=== Group A: Coda Attachment (already green pre-R10) ===")
    fails += 0 if check("सुनसरी", _process("सुनसरी"), "s u n s ə r iː") else 1
    fails += 0 if check("मन्दिर", _process("मन्दिर"), "m ə n d̪ i r") else 1

    print("\n=== Group B: CVC.CVC Rhythm ===")
    fails += 0 if check("मतलब", _process("मतलब"), "m ə t̪ l ə b") else 1
    fails += 0 if check("सरकार", _process("सरकार"), "s ə r k aː r") else 1

    print("\n=== Group C: Postposition Boundaries (R7, already green) ===")
    fails += 0 if check("रामले", _process("रामले"), "r aː m l e") else 1
    fails += 0 if check("उसको", _process("उसको"), "u s k o") else 1
    fails += 0 if check("घरमा", _process("घरमा"), "ɡʱ ə r m aː") else 1

    print("\n=== Group D: Protected Whitelist (already green) ===")
    fails += 0 if check("सुख", _process("सुख"), "s u kʰ ə") else 1
    fails += 0 if check("दुख", _process("दुख"), "d̪ u kʰ ə") else 1
    fails += 0 if check("अब", _process("अब"), "ə b ə") else 1

    print("\n=== Group E: Regression (R1-R9 intact) ===")
    # R8 heteronym context must RETAIN (khela), NOT regress to kʰel
    fails += 0 if check("तिमी खेल", _process("खेल", prev="तिमी"),
                        "kʰ e l ə") else 1
    # सुनसरीमा join schwa dropped correctly
    fails += 0 if check("सुनसरीमा", _process("सुनसरीमा"),
                        "s u n s ə r iː m aː") else 1
    # १२ = बाह्र (bāhra, WITH ɦ); b aː r ə would be बार
    fails += 0 if check("बाह्र (१२)", _process("बाह्र"),
                        "b aː ɦ r ə") else 1

    print("\n" + "=" * 60)
    if fails:
        print("FAILED (%d)" % fails)
        sys.exit(1)
    print("ALL R10 PROSODY CHECKS PASS.")
    sys.exit(0)


if __name__ == "__main__":
    main()
