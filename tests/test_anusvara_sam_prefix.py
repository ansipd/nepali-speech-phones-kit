# -*- coding: utf-8 -*-
"""
tests/test_anusvara_sam_prefix.py
=================================
Regression gate for the सं-prefix anusvara rule (native audit 2026-08-12).

Authoritative native decisions:
  संघ / सङ्घ  -> s a ng gh ...      (velar ng — homorganic rule, correct)
  संयोग      -> s a m y o: g        (m, NOT n)
  संलग्न     -> s a m l a g n a     (m, NOT n)

The narrow productive rule: ं directly preceded by स and followed by य/ल/र
realizes the सम prefix /m/. All other anusvara classes and non-सं ं+य/ल forms
are unchanged.

REVERT NOTE (2026-09-10): user ruling restored canonical m — default for
य र ल व श ष स ह is m; n words (संसार/संस्था/संसद families) are lexical
overrides, each individually ruled.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import text as _text


def _ph(w):
    return _text.phonemize_word(w)["phones"]


# ---- the native-approved सं- cases -----------------------------------------
def test_sam_velar_unchanged():
    # संघ (ं+घ) and सङ्घ (explicit ङ्+घ conjunct) both close the final घ;
    # the explicit halant form matches the anusvar pronunciation (s a ng gh).
    assert _ph("संघ") == "s a ng gh"
    assert _ph("सङ्घ") == "s a ng gh"
    assert _ph("संगीत") == "s a ng g i t"
    assert _ph("संक्रमणकालीन") == "s a ng k r a m a N k a: l i n"


def test_sam_semivowel_m():
    assert _ph("संयोग") == "s a m y o g"
    assert _ph("संलग्न") == "s a m l a g n a"
    assert _ph("संयुक्त") == "s a m y u k t a"
    assert _ph("संयोजक") == "s a m y o j a k"
    assert _ph("संरक्षण") == "s a m r a k ch y a N"
    assert _ph("संरचना") == "s a m r a c a n a:"


def test_sam_prefix_in_compounds():
    # सं inside compounds keeps the /m/
    assert _ph("असंलग्न") == "a s a m l a g n a"
    assert _ph("सहसंयोजक") == "s a h a s a m y o j a k"
    assert _ph("पुनर्संरचना") == "p u n a r s a m r a c a n a:"


def test_sam_labial_unchanged():
    # सं before labials / स / व — unchanged
    assert _ph("संभव") == "s a m bh a b"
    assert _ph("संभावना") == "s a m bh a: w a n a:"
    assert _ph("संविधान") == "s a m b i dh a: n"
    # संसद/सांसद family: m EVERYWHERE (user ruling 2026-09-11, reversed
    # the spoken-n pins) — canonical शिरविन्दु m, NOT the संसार n-family
    assert _ph("संसद") == "s a m s a d"
    assert _ph("संसद्") == "s a m s a d"
    assert _ph("सांसद") == "s a: m s a d"
    assert _ph("संस्थापनइतर") == "s a n s th a: p a n i t a r"


def test_non_sam_anusvara_unchanged():
    # non-सं ं+य/ल after ै = ँ-pronunciation ai~ (2026-09-10 ruling);
    # ै-rule: भैंसी = भैंसी ai~. Long-vowel ें words (पहेंलो) now follow
    # the ँ-rule (see test below), so canonical m no longer applies there
    assert _ph("रुपैंया") == "r u p ai~ y a:"
    # पहेंलो = पहेँलो (2026-09-10 long-vowel ruling): ं after े is a
    # ँ-misspelling -> vowel nasalization, NOT canonical m
    assert _ph("पहेंलो") == "p a h e~ l o"
    # तपाईं = ं-misspelling of तपाईँ (2026-09-10): pure vowel nasalization
    # that survives suffix attach — NEVER a consonant nasal (no *i m l a: i)
    assert _ph("तपाईंलाई") == "t a p a: i~ l a: i"
    assert _ph("तपाईंहरू") == "t a p a: i~ h a r u"
    # other homorganic classes unchanged
    assert _ph("उल्लंघन") == "u l l a ng gh a n"
    assert _ph("दानसिंह") == "d a: n s i ng h"
    assert _ph("काठमाडौँ") == "k a: Th m a: D au~"


# ---- mutation protection ---------------------------------------------------
def test_mutation_sam_rule_enforced():
    """If the शिरविन्दु m map is emptied, canonical m words break."""
    from nspc.core import rules as _R
    src = open(_R.__file__, encoding="utf-8").read()
    assert '"y": "m"' in src, (
        "the canonical शिरविन्दु y->m map must exist")
    assert '"s": "m"' in src
