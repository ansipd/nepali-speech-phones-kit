# -*- coding: utf-8 -*-
"""Owner ruling 2026-12-06: word-final र्ज / ल्ज / ट्ज are loan codas.

Rulings
-------
  * लाठीचार्ज = l a: Th i c a: r j  (लाठी + चार्ज, NO final schwa)
  * तर्ज        = t a r j
  * वाल्ट्ज     = w a: l T j        (English loan, no final schwa)
  * भोल्ज       = bh o l j          (English loan name)
  * बाइकर्ज     = b a: i k a r j    (loan)
  * मेघाहर्ज    = m e gh a: h a r j (megahz, loan)
  * सिर्ज is CORRUPT (of सृजान) and is registered in CORRUPT_WORDS.tsv.

Mechanism: the END-anchored loan-ending lane in ``nspc/core/normalize.py``
(``_ENGLISH_LOAN_ENDINGS``) — a general orthographic rule, not per-word pins.
Gold screen before adoption: exactly one Gold word changes (लाठीचार्ज, the row
the owner amended) and ten corpus words change, all loans.
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nspc.core.text import phonemize_word  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")


def _tokens(word):
    return " ".join(phonemize_word(word)["tokens"])


# The owner's six words (सिर्ज excluded: corrupt, never read).
EXPECTED = {
    "लाठीचार्ज": "l a: Th i c a: r j",
    "तर्ज": "t a r j",
    "वाल्ट्ज": "w a: l T j",
    "भोल्ज": "bh o l j",
    "बाइकर्ज": "b a: i k a r j",
    "मेघाहर्ज": "m e gh a: h a r j",
}

# Same rule, other attested loans: final schwa must be gone.
OTHER_LOANS = {
    "कर्ज": "k a r j",
    "दर्ज": "d a r j",
    "मर्ज": "m a r j",
    "लार्ज": "l a: r j",
    "डिस्चार्ज": "D i s c a: r j",
    "हर्ज": "h a r j",
}

# Already-pinned Gold loans: the rule must agree with them.
PINNED_GOLD = {
    "चार्ज": "c a: r j",
    "इन्चार्ज": "i n c a: r j",
    "रिचार्ज": "r i c a: r j",
}

# Native controls: the rule must not touch them.
NATIVE = {
    "राज": "r a: j",
    "समाज": "s a m a: j",
    "आवाज": "a: w a: j",
}


def _gold():
    out = {}
    with io.open(GOLD, encoding="utf-8") as fh:
        for ln in fh:
            q = ln.rstrip("\n").split("\t")
            if len(q) > 2 and q[0] != "id":
                out.setdefault(q[1], q[2])
    return out


def test_owner_rulings_loan_rzj():
    for w, want in EXPECTED.items():
        assert _tokens(w) == want, (w, _tokens(w), want)


def test_other_rzj_loans_drop_final_schwa():
    for w, want in OTHER_LOANS.items():
        assert _tokens(w) == want, (w, _tokens(w), want)


def test_pinned_gold_rzj_loans_unchanged():
    for w, want in PINNED_GOLD.items():
        assert _tokens(w) == want, (w, _tokens(w), want)


def test_native_j_finals_unchanged():
    for w, want in NATIVE.items():
        assert _tokens(w) == want, (w, _tokens(w), want)


def test_engine_matches_amended_gold_row():
    """The owner-amended Gold row and the engine must agree exactly."""
    gold = _gold()
    assert gold["लाठीचार्ज"] == EXPECTED["लाठीचार्ज"]
    assert _tokens("लाठीचार्ज") == gold["लाठीचार्ज"]


def test_no_final_a_after_rzj():
    for w in list(EXPECTED) + list(OTHER_LOANS):
        toks = _tokens(w).split()
        assert toks[-1] != "a", (w, toks)
