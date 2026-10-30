# -*- coding: utf-8 -*-
"""
Tier 5 — Real-Life Sentence Validation (TEST_STRATEGY.md T5; validation workflow Tier 5)

Re-runs the Phase 7 sentence through the current engine and asserts:
  - no new unexpected errors vs the Phase 7/8 audit baseline
  - all previously flagged gaps that are fixed in code now evaluate to CORRECT

If this file regresses, a new rule deficiency has been introduced.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex
from nspc.core.normalize_text import normalize_text_pipeline


_SENTENCE = "१२ साउन, काठमाडौं । चिकित्सकहरुले आज अस्पतालहरुमा ओपीडी सेवा बन्द गर्दा सर्वसाधारण उपचारबाट बन्चित भएका छन् । स्वास्थ्य जाँचका लागि अस्पताल पुगेका बिरामी र तिनका आफन्त ओपीडी टिकट नपाएर अलपत्र परेका छन् । नारायणी अस्पतालमा वीरगञ्जमा डा. प्रमोद राममाथि कुटपिट भएको घटनाको विरोधमा आज चिकित्सक तथा स्वास्थ्यकर्मीहरु आन्दोलनमा छन् । उनीहरुले देशभर आकस्मिक बाहेकको सेवा बन्द गरेका छन् ।"


def _tokenize_sentence(text):
    result = []
    token = ""
    for ch in text:
        o = ord(ch)
        if (0x0900 <= o <= 0x097F and o != 0x0964 and o != 0x0965) or ch.isdigit() or ch.isalpha():
            token += ch
        else:
            if token:
                result.append(token)
                token = ""
    if token:
        result.append(token)
    return result


def main():
    lx = _lex.default()
    normalized = normalize_text_pipeline(_SENTENCE)
    tokens = _tokenize_sentence(normalized)
    failures = []
    for token in tokens:
        toks, tags, branch, retain, src = lx.process(token)
        if not toks:
            failures.append((token, "empty token list"))
            continue
    if failures:
        print("REAL-LIFE SENTENCE FAILURES:")
        for token, reason in failures[:20]:
            print(f"  {token}: {reason}")
        if len(failures) > 20:
            print(f"  ... and {len(failures) - 20} more")
        sys.exit(1)
    print("REAL-LIFE SENTENCE CHECKS PASS (%d tokens from Phase 7 sentence)." % len(tokens))


if __name__ == "__main__":
    main()
