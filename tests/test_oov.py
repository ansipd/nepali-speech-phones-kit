# -*- coding: utf-8 -*-
"""
Tier 4 — OOV Stress Test (TEST_STRATEGY.md T5; validation workflow Tier 4)

Proves the rule engine never silently drops or invents symbols for unseen words.
For each held-out sentence in data/sample_sentences.txt, every token absent
from the lexicon must resolve via the rule path with non-empty, inventory-valid
output.

Gate: 100% OOV coverage; 0 invented tokens; 0 silent drops.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex
from nspc.core import inventory as _inv
from nspc.core.normalize_text import normalize_text_pipeline


def _sentences():
    path = os.path.join(_here, "..", "data", "sample_sentences.txt")
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def main():
    lx = _lex.default()
    fails = []
    total_tokens = 0
    oov_tokens = 0
    for sentence in _sentences():
        text = normalize_text_pipeline(sentence)
        tokens = text.split()
        for token in tokens:
            total_tokens += 1
            toks, tags, branch, retain, src = lx.process(token)
            if src != "rule":
                continue  # lexicon hit; not OOV
            oov_tokens += 1
            if not toks:
                fails.append((token, "empty token list"))
                continue
            bad = [t for t in toks if t not in _inv.ALL_TOKENS]
            if bad:
                fails.append((token, f"invented tokens: {bad}"))
    if fails:
        print("OOV STRESS TEST FAILURES:")
        for token, reason in fails[:20]:
            print(f"  {token}: {reason}")
        if len(fails) > 20:
            print(f"  ... and {len(fails) - 20} more")
        sys.exit(1)
    print(f"ALL OOV CHECKS PASS ({oov_tokens} OOV tokens / {total_tokens} total).")


if __name__ == "__main__":
    main()
