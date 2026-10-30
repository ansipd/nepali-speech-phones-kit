# -*- coding: utf-8 -*-
"""
tests/test_nasal_anusvara_chandrabindu.py
=====================================================================
INVARIANT (locks in the ँ vs ं split — R3.4 of the Standard):

  Chandrabindu (ँ) -> PURE vowel nasalization (no consonant realized).
      e.g. सँग -> saga, सँगै -> sagai (the nasalized vowel only).

  Anusvara (ं) before a consonant -> HOMORGANIC nasal consonant by the
  place of the FOLLOWING consonant (Sanskrit anunasika sandhi, phonetically
  realized in Nepali), NOT vowel nasalization:
      velar    (कखगघङ)        -> ng   (संगीत -> sangit)
      palatal  (चछजझञ)        -> n    (संज्ञ  -> sangy, spoken: ञ -> [n])
      retroflex(टठडढण)         -> N    (कंठ   -> kaNTha)
      dental   (तथदधन)         -> n    (संतति -> santati)
      labial   (पफबभम)         -> m    (संभव -> sambhav)
      semi/sibilant/h (यरलवशषसह) -> m (canonical शिरविन्दु; Bhattarai)

The OLD bug (treating ँ and ं identically by just nasalizing the preceding
vowel) is prevented: an anusvara before a stop must produce a nasal consonant
token, never a '~' on the vowel.

Exits non-zero on ANY violation.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))  # package root

from nspc.core import lexicon as _lex


def plain(tokens):
    """Tokens -> plain letters (strip '~' nasal marker for comparison)."""
    return "".join(t[:-1] if t.endswith("~") else t for t in tokens)


# (word, expected plain, note)
CASES = [
    # --- chandrabindu: vowel nasalization only, no nasal consonant ---
    ("सँग",   "saga",     "ँ -> vowel nasalization (सँ -> sa~)"),
    ("सँगै",  "sagai",    "ँ -> vowel nasalization (सँगै -> sa~gai = sagai)"),
    # --- anusvara before stops: homorganic nasal consonant ---
    ("संगीत", "sanggit", "ं before ग (velar) -> ng"),
    ("संभव",  "sambhab",  "ं before भ (labial) -> m; final व -> b (native review 2026-08-12: सम्भव=sambhab)"),
    ("संस्कृति", "sanskriti", "ं before स (sibilant) -> n (2026-09-10 per-word ruling: sanskriti)"),
    ("संज्ञ",  "sanggya",  "ं before ज्ञ (velar cluster) -> ng + gya (ज्ञ-final retains schwa; Gold: यज्ञ=yagya, 2026-09-07)"),
    ("हंस",   "hams",     "ं before स (sibilant) -> m (canonical default; OPEN candidate — user has not ruled; Hindi /hans/ suggests n)"),
    ("कंठ",   "kaNTha",   "ं before ठ (retroflex) -> N; short aspirate-final C5b keeps schwa"),
    ("पंख",   "pangkh",   "ं before ख (velar) -> ng; पंख 'wing' final ख silent (C6, native authority 2026-08-09)"),
]


def test_nasal_anusvara_chandrabindu():
    failures = []
    for word, expected, note in CASES:
        tokens, _, _, _, src = _lex.process(word)
        got = plain(tokens)
        if got != expected:
            failures.append((word, got, expected, note))
    assert not failures, "Nasal split failures: %s" % failures


if __name__ == "__main__":
    test_nasal_anusvara_chandrabindu()
    print("ALL NASAL SPLIT CHECKS PASS.")

