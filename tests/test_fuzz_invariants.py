# -*- coding: utf-8 -*-
"""
tests/test_fuzz_invariants.py
=============================
Phase 4.3 of the 2026-09-14 engine review: a fuzz / invariant test.

`inventory.py` promises that every token emitted by the DEVANAGARI channel is
a canonical token in `inventory.VALID`, and that the IPA adapter maps every
such token (it must never silently fall through to its default
`TO_IPA.get(t, t)`). Nothing exercised that broadly before.

The Latin channel is intentionally different: `text.phonemize_word` documents
an "unknown Latin / foreign: letter fallback, OOV" path that emits ASCII
letter tokens and sets `ipa` to those raw letters. That path is by design and
is asserted separately (ASCII letters, not inventory tokens).

This test throws:
  * a seeded corpus of random Devanagari strings (including malformed:
    orphan matras, doubled viramas, matra-after-matra, mixed Latin/digits,
    ZWJ/ZWNJ), and
  * a hand-picked malformed list,

through the real production path (`phonemize_text`) and through
`Lexicon.process`, and asserts:
  1. no input raises;
  2. every DEVANAGARI-channel token is in `inventory.VALID`;
  3. Latin-channel records only emit ASCII letters or canonical tokens;
  4. `inventory.TO_IPA` covers every valid token (no silent pass-through).
"""
import os
import random
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import inventory as _inv          # noqa: E402
from nspc.core import lexicon as _lex            # noqa: E402
from nspc.core import text as _text              # noqa: E402

_LATIN = re.compile(r"[A-Za-z]")
_ASCII_LETTER = re.compile(r"[a-z]")

CONSONANTS = list("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह")
NUKTA_FORMS = list("क़ख़ग़ज़ड़ढ़फ़य़")
INDEP_VOWELS = list("अआइईउऊऋएऐओऔ")
MATRAS = list("ािीुूृेैोौ")
SIGNS = list("ंँः")
VIRAMA = "्"
NUKTA = "़"
JOINERS = ["\u200d", "\u200c"]
EXTRAS = list("abcdefghijklmnopqrstuvwxyz0123456789 .,!?-–'\"()")

POOL = CONSONANTS + NUKTA_FORMS + INDEP_VOWELS + MATRAS + SIGNS + \
    [VIRAMA, NUKTA] + JOINERS + EXTRAS

# Hand-picked malformed / adversarial shapes the generator is unlikely to hit
# on its own. All must be handled without raising and without a bad token.
HAND_CRAFTED = [
    "", " ", "\u200c", "\u200d", "\u200c\u200d",
    "ा", "ि", "्", "ं", "ः",           # orphan matra/virama/anusvara/visarga
    "क्", "क््", "क््क", "क्ा", "का्", "किी", "कुू",
    "काँ", "कैँ", "कौँ", "कृ", "कॄ",
    "क्ष", "ज्ञ", "त्र", "श्र", "द्ध", "न्द्र",
    "अनलाइन", "राउन्ड", "चट्याङ", "स्तम्भ", "अङ्क",
    "क्की", "ज़", "ड़", "ऌ", "ॠ", "ॐ",
    "क" * 40, "ा" * 40, "्" * 40,
    "नमस्ते दुनिया 123", "अ+b", "क\u200cष", "हाँ!", "…",
]


def _check_tokens(tokens, is_latin, context):
    bad = []
    for t in tokens:
        if t in _inv.VALID:
            continue
        if is_latin and _ASCII_LETTER.fullmatch(t):
            continue  # documented unknown-Latin letter fallback
        bad.append(t)
    assert not bad, "%s emitted non-canonical token(s): %r" % (context, bad)


def _fuzz_strings(n, seed):
    rng = random.Random(seed)
    for _ in range(n):
        length = rng.randint(1, 14)
        yield "".join(rng.choice(POOL) for _ in range(length))


def test_random_devanagari_strings_emit_canonical_tokens():
    lx = _lex.default()
    seen = 0
    for s in _fuzz_strings(4000, seed=20260915):
        if not s.strip():
            continue
        for r in _text.phonemize_text(s):
            _check_tokens(r["tokens"], bool(_LATIN.search(r["text"])),
                          "phonemize_text(%r)[%r]" % (s, r["text"]))
        if not _LATIN.search(s):
            toks, _tags, _branch, _ret, _src = lx.process(s)
            _check_tokens(toks, False, "Lexicon.process(%r)" % s)
        seen += 1
    assert seen > 3000, "fuzz corpus too small (%d)" % seen


def test_hand_crafted_malformed_inputs_are_safe():
    lx = _lex.default()
    for s in HAND_CRAFTED:
        for r in _text.phonemize_text(s):
            _check_tokens(r["tokens"], bool(_LATIN.search(r["text"])),
                          "phonemize_text(%r)[%r]" % (s, r["text"]))
        if not _LATIN.search(s):
            toks, _tags, _branch, _ret, _src = lx.process(s)
            _check_tokens(toks, False, "Lexicon.process(%r)" % s)


def test_ipa_adapter_covers_every_valid_token():
    """`to_ipa` uses `TO_IPA.get(t, t)` — a silent pass-through. That is only
    safe if every valid token has an entry. Assert the adapter cannot fall
    through for any token the inventory can emit."""
    missing = sorted(_inv.VALID - set(_inv.TO_IPA))
    assert not missing, (
        "canonical tokens with no IPA mapping (would pass through silently): "
        "%r" % missing
    )


def test_latin_letter_fallback_is_ascii_only():
    """The documented unknown-Latin path must emit ASCII letters only — never
    a bare canonical token by accident, and never a non-ASCII fragment."""
    for r in _text.phonemize_text("qzxvj"):
        assert r["source"] == "rule", "unexpected source %r" % r["source"]
        for t in r["tokens"]:
            assert _ASCII_LETTER.fullmatch(t), \
                "Latin fallback emitted a non-letter token %r" % t
