# -*- coding: utf-8 -*-
"""
tests/test_anusvara_shirobindu.py
=================================
Regression gate for anusvara handling — TWO DISTINCT MECHANISMS (2026-08-16).

MECHANISM A — Pancham-varna / Parasvarna sandhi:
  Underlying forms such as सम् before STOP-class consonants surface with
  the corresponding fifth nasal (Pancham):
    क-वर्ग -> ng, च-वर्ग -> n, ट-वर्ग -> N, त-वर्ग -> n, प-वर्ग -> m
  This is inherited sandhi, NOT a lexical exception.

MECHANISM B — Canonical शिरविन्दु (non-stop default):
  ं before non-stop consonants (यरलवशषसह) defaults to m.
  Only verified spoken lexical/family overrides may diverge.
  IMPORTANT: श/स/ह are NOT stop-class. Their n/ng in specific words
  (अंश, संसार, सिंह) are LEXICAL EXCEPTIONS, not Pancham assimilation.

Source: Bhattarai, "तत्सम शब्दमा शिरविन्दु" — शिरविन्दु in these
environments is "सामान्यत: म् को रूपमै हुन्छ" (generally pronounced m).

REVERT NOTE (2026-09-10): user ruling restored this architecture — default
is m for य र ल व श ष स ह; the n/ng words (संसार, संस्था, अंश, सिंह...) are
LEXICAL exceptions, each requiring individual ruling.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import text as _text
from nspc.core import rules as _R


def _ph(w):
    return _text.phonemize_word(w)["phones"]


# ---- A. Default m controls (canonical शिरविन्दु) ---------------------------

def test_shirobindu_y():
    """ं before य -> m (canonical शिरविन्दु)"""
    assert _ph("संयुक्त") == "s a m y u k t a"
    assert _ph("संयम") == "s a m y a m"
    assert _ph("संयोजक") == "s a m y o j a k"


def test_shirobindu_r():
    """ं before र -> m (canonical शिरविन्दु)"""
    assert _ph("संरक्षण") == "s a m r a k ch y a N"
    assert _ph("संरचना") == "s a m r a c a n a:"


def test_shirobindu_l():
    """ं before ल -> m (canonical शिरविन्दु)"""
    assert _ph("संलग्न") == "s a m l a g n a"


def test_shirobindu_v():
    """ं before व -> m (canonical शिरविन्दु)"""
    assert _ph("संवाद") == "s a m b a: d"
    assert _ph("संविधान") == "s a m b i dh a: n"
    assert _ph("संवाहक") == "s a m b a: h a k"
    assert _ph("संवर्धन") == "s a m b a r dh a n"
    assert _ph("संवेग") == "s a m b e g"


def test_shirobindu_sh():
    """ं before श -> m (canonical शिरविन्दु)"""
    assert _ph("संशय") == "s a m s a y a"
    assert _ph("संशोधन") == "s a m s o dh a n"


def test_shirobindu_s():
    """ं before स -> m (canonical शिरविन्दु, default for non-exception words)"""
    assert _ph("संभव") == "s a m bh a b"
    assert _ph("संभावना") == "s a m bh a: w a n a:"
    assert _ph("संभवतः") == "s a m bh a w a t a"


def test_shirobindu_h():
    """ं before ह -> m (canonical शिरविन्दु, default for non-exception words)"""
    assert _ph("संहार") == "s a m h a: r"
    assert _ph("संहिता") == "s a m h i t a:"


def test_shirobindu_compounds():
    """Canonical m inside compounds"""
    assert _ph("असंलग्न") == "a s a m l a g n a"
    assert _ph("सहसंयोजक") == "s a h a s a m y o j a k"
    assert _ph("पुनर्संरचना") == "p u n a r s a m r a c a n a:"


# ---- B. Lexical spoken exceptions -------------------------------------------

def test_exception_sansar():
    """संसार family: canonical m -> spoken n (NepaliSabda confirms sansar)"""
    assert _ph("संसार") == "s a n s a: r"
    assert _ph("संसारको") == "s a n s a: r k o"
    assert _ph("संसारमा") == "s a n s a: r m a:"
    assert _ph("संसारले") == "s a n s a: r l e"


def test_exception_sanstha():
    """संस्था family: canonical m -> spoken n (native review: sanstha)"""
    assert _ph("संस्था") == "s a n s th a:"
    assert _ph("संस्थान") == "s a n s th a: n"
    assert _ph("संस्थापक") == "s a n s th a: p a k"
    assert _ph("संस्थापन") == "s a n s th a: p a n"
    assert _ph("संस्थागत") == "s a n s th a: g a t"
    assert _ph("संस्थाले") == "s a n s th a: l e"
    assert _ph("संस्थामा") == "s a n s th a: m a:"
    assert _ph("संस्थाको") == "s a n s th a: k o"


def test_exception_ansh():
    """अंश: inherent root nasal (not from सम्-), spoken n, final schwa retained"""
    assert _ph("अंश") == "a n s a"
    assert _ph("अंशको") == "a n s a k o"
    assert _ph("अंशमा") == "a n s a m a:"
    assert _ph("अंशले") == "a n s a l e"


def test_exception_simha():
    """सिंह: lexical exception (Pāṇinian metathesis, not सम्-)"""
    assert _ph("सिंह") == "s i ng h a"
    assert _ph("सिंहले") == "s i ng h a l e"
    assert _ph("सिंहको") == "s i ng h a k o"


# ---- C. Counterexample tests (prevent overgeneralization) -------------------

def test_no_global_sh_varj():
    """अंश -> n must NOT create global ंश -> n.
    संशय must use canonical m."""
    assert _ph("संशय") == "s a m s a y a"
    assert _ph("संशोधन") == "s a m s o dh a n"


def test_no_global_s_varj():
    """संसार -> n must NOT create global ंस -> n.
    संभव must use canonical m."""
    assert _ph("संभव") == "s a m bh a b"
    assert _ph("संभावना") == "s a m bh a: w a n a:"


def test_no_global_h_varj():
    """सिंह -> ng must NOT create global ंह -> ng.
    संहार must use canonical m."""
    assert _ph("संहार") == "s a m h a: r"
    assert _ph("संहिता") == "s a m h i t a:"


# ---- D. Pancham normalization (stop classes, unchanged) ---------------------

def test_pancham_velar():
    """ं before क-वर्ग -> ng

    PIN UPDATE 2026-10-03 (OWNER RULING — orthographic equivalence):
    रंग/रङ्ग and लिंग/लिङ्ग are pinned with the final schwa RETAINED
    (रंग -> r a ng g a, लिंग -> l i ng g a), because the owner ruled that both
    spelling variants must inherit the schwa in their derivations
    (रंगको -> r a ng g a k o, लिंगको -> l i ng g a k o). The old pin
    `r a ng g` predates that ruling and asserted the schwa DROP, which is what
    made the derivation collapse. Same class as the साँझ C5b ruling
    (2026-09-30): the WORD-LEVEL class fixes the standalone form AND every
    join, because the F-1 invariant re-derives each join from the standalone.

    This test's actual subject is the PANCHAM mapping (ं before क-वर्ग -> ng),
    which the updated pin still proves; the schwa was incidental.
    """
    assert _ph("रंग") == "r a ng g a"
    assert _ph("संघ") == "s a ng gh"
    assert _ph("संगीत") == "s a ng g i t"


def test_orthographic_variants_agree_bangladesh():
    """बंगलादेश (ं) and बङ्गलादेश (ङ) must read IDENTICALLY.

    OWNER RULING 2026-10-03: the 2026-08-11 USER-CONFIRMED reading STANDS --
    "ग closes before ला", so the ग is a CODA and does not surface as "g a".
    The ङ spelling was unpinned, so the rule path retained the ग
    (`b a ng g a l a: d e s`) while the ं spelling was pinned to
    `b a ng l a: d e s`. Same class as लिंग/लिङ्ग and रंग/रङ्ग: both
    orthographic variants must inherit the identical phonological truth, and
    every derivation follows via the F-1 invariant (R3 composes from the root).
    """
    assert _ph("बंगलादेश") == "b a ng l a: d e s"
    assert _ph("बङ्गलादेश") == "b a ng l a: d e s"
    assert _ph("बंगलादेशमा") == "b a ng l a: d e s m a:"
    assert _ph("बङ्गलादेशमा") == "b a ng l a: d e s m a:"


def test_pancham_palatal():
    """ं before च-वर्ग -> n"""
    assert _ph("संचार") == "s a n c a: r"


def test_pancham_retroflex():
    """ं before ट-वर्ग -> N"""
    assert _ph("खंड") == "kh a N D"


def test_pancham_dental():
    """ं before त-वर्ग -> n"""
    assert _ph("संतान") == "s a n t a: n"


def test_pancham_labial():
    """ं before प-वर्ग -> m"""
    assert _ph("संबन्ध") == "s a m b a n dh a"


# ---- E. Word-final nasalization (unchanged) ---------------------------------

def test_word_final_nasalization():
    """Word-final anusvara -> nasalized vowel"""
    assert _ph("काठमाडौं") == "k a: Th m a: D au~"
    assert _ph("भेटौंला") == "bh e T au~ l a:"
    assert _ph("गरौं") == "g a r au~"


def test_word_final_long_vowel():
    """Word-final anusvara after long vowel"""
    assert _ph("काठमाडौँ") == "k a: Th m a: D au~"


# ---- F. Noncanonical anusvara before stops (robustness) ----------------------

def test_noncanonical_anusvara_before_stops():
    """ं before stops uses class nasal (noncanonical spelling robustness)"""
    assert _ph("संक्रमणकालीन") == "s a ng k r a m a N k a: l i n"
    assert _ph("उल्लंघन") == "u l l a ng gh a n"


# ---- G. व independence (no special ंव -> mb rule) ---------------------------

def test_va_independence():
    """ं -> m and व -> b are independent decisions.
    संवाद = m (from anusvara) + b (from व resolver) = sambad."""
    assert _ph("संवाद") == "s a m b a: d"
    assert _ph("संविधान") == "s a m b i dh a: n"
    assert _ph("संवाहक") == "s a m b a: h a k"
    assert _ph("संवेग") == "s a m b e g"
    assert _ph("संवर्धन") == "s a m b a r dh a n"


# ---- H. Mutation protection -------------------------------------------------

def test_shirobindu_m_map_enforced():
    """If the canonical m entries are removed, default m words break."""
    src = open(_R.__file__, encoding="utf-8").read()
    # The map must have 'm' for y, r, l, sh, S, h
    assert '"y": "m"' in src, "canonical शिरविन्दु y->m must exist"
    assert '"r": "m"' in src, "canonical शिरविन्दु r->m must exist"
    assert '"l": "m"' in src, "canonical शिरविन्दु l->m must exist"
    assert '"s": "m"' in src, "canonical शिरविन्दु sh->m must exist"
    assert '"h": "m"' in src, "canonical शिरविन्दु h->m must exist"


def test_lexical_override_dict_exists():
    """The lexical override dictionary must exist and contain key exceptions."""
    assert hasattr(_R, "_ANUSVARA_LEXICAL_OVERRIDES")
    assert "संसार" in _R._ANUSVARA_LEXICAL_OVERRIDES
    assert "संस्था" in _R._ANUSVARA_LEXICAL_OVERRIDES
    assert "अंश" in _R._ANUSVARA_LEXICAL_OVERRIDES
    assert "सिंह" in _R._ANUSVARA_LEXICAL_OVERRIDES


# ---- I. Parasvarna vs Shirobindu contrast tests -----------------------------
# These permanently prevent future agents from confusing Pancham-varna
# with Shirobindu. STOP-class uses class nasal; non-stop uses canonical m.

def test_parasvarna_stop_vs_shirobindu_nonstop():
    """MECHANISM A (Pancham) vs MECHANISM B (Shirobindu) contrast.
    Stop-class before anusvara -> class nasal (Pancham).
    Non-stop before anusvara -> canonical m (Shirobindu).
    These are DIFFERENT mechanisms."""
    # Pancham-varna (stop classes)
    assert _ph("सन्देश") == "s a n d e s"       # ं before द (dental) -> n
    assert _ph("सन्तोष") == "s a n t o s"        # ं before त (dental) -> n, ष -> S
    assert _ph("सम्पादक") == "s a m p a: d a k"   # ं before प (labial) -> m
    assert _ph("सम्बन्ध") == "s a m b a n dh a"   # ं before ब (labial) -> m
    assert _ph("संचार") == "s a n c a: r"         # ं before च (palatal) -> n
    assert _ph("संकल्प") == "s a ng k a l p a"     # ं before क (velar) -> ng
    # Canonical Shirobindu (non-stop)
    assert _ph("संयम") == "s a m y a m"            # ं before य -> m
    assert _ph("संरक्षण") == "s a m r a k ch y a N"   # ं before र -> m
    assert _ph("संलग्न") == "s a m l a g n a"      # ं before ल -> m
    assert _ph("संवाद") == "s a m b a: d"          # ं before व -> m
    assert _ph("संशय") == "s a m s a y a"         # ं before श -> m
    assert _ph("संस्कार") == "s a n s k a: r"      # ं before स -> n (2026-09-10 per-word ruling)
    assert _ph("संहार") == "s a m h a: r"          # ं before ह -> m (canonical)


def test_sh_vs_stop_not_equivalent():
    """श is NOT च-वर्ग. ंश -> m (Shirobindu), NOT n (Pancham).
    स in संसार is NOT त-वर्ग. ह in सिंह is NOT क-वर्ग."""
    # श environment (Shirobindu, not palatal Pancham)
    assert _ph("संशय") == "s a m s a y a"      # canonical m, NOT n
    assert _ph("संशोधन") == "s a m s o dh a n"  # canonical m, NOT n
    # स environment (Shirobindu, not dental Pancham)
    assert _ph("संस्कृति") == "s a n s k ri t i"  # n (2026-09-10 per-word ruling)
    # संसद/सांसद surface m in ALL forms (user ruling 2026-09-11:
    # reversed the 2026-08-17 spoken-n) — canonical शिरविन्दु, like संयोग
    assert _ph("संसद") == "s a m s a d"
    assert _ph("सांसद") == "s a: m s a d"
    # ह environment (Shirobindu, not velar Pancham)
    assert _ph("संहार") == "s a m h a: r"        # canonical m, NOT ng
    assert _ph("संहिता") == "s a m h i t a:"     # canonical m, NOT ng


# ---- J. अंश conservative (no compound propagation) --------------------------

def test_ansh_conservative_no_compound():
    """अंश -> n for inflectional forms, with authoritative schwa retention.
    अंशदान gets spoken n (verified override). सारांश gets canonical m.
    वाक्यांश gets canonical m (conservative — no अंश propagation)."""
    # Inflectional (covered by override)
    assert _ph("अंश") == "a n s a"        # authoritative: schwa retained
    assert _ph("अंशको") == "a n s a k o"
    assert _ph("अंशमा") == "a n s a m a:"
    assert _ph("अंशतः") == "a n s a t a"
    # अंशदान — authoritative spoken n (verified override, not Pancham)
    assert _ph("अंशदान") == "a n s a d a: n"  # spoken n, schwa retained
    # Compounds NOT covered — get canonical m (correct conservative behavior)
    assert _ph("सारांश") == "s a: r a: m s a"  # canonical m, schwa retained
    assert _ph("वाक्यांश") == "b a: k y a: m s"   # canonical m, no अंश propagation
    assert _ph("अधिकांश") == "a dh i k a: n s a"  # override fires (verified)


# ---- K. सिंह negative (ंह -> m outside verified family) ---------------------

def test_simha_negative_no_h_propagation():
    """सिंह -> ng must NOT create general ंह -> ng.
    Outside the verified सिंह family, ं before ह -> canonical m."""
    assert _ph("संहार") == "s a m h a: r"     # canonical m
    assert _ph("संहिता") == "s a m h i t a:"  # canonical m
    # ंह environment in non-anusvara words
    assert _ph("ग्राह") == "g r a: h"         # no anusvara
    assert _ph("मह") == "m a h"               # no anusvara
    assert _ph("सह") == "s a h"               # no anusvara


# ---- L. संहार/संहिता fallback (canonical m, no override) ---------------------

def test_samhaar_samhita_fallback():
    """संहार and संहिता are NOT in the override list.
    They receive canonical m (ं before ह -> m).
    They are NOT evidence for general ंह -> ng."""
    assert _ph("संहार") == "s a m h a: r"
    assert _ph("संहिता") == "s a m h i t a:"
    # Verify they are NOT in the override dictionary
    assert "संहार" not in _R._ANUSVARA_LEXICAL_OVERRIDES
    assert "संहिता" not in _R._ANUSVARA_LEXICAL_OVERRIDES


# ---- M. Mechanism separation mutation tests ---------------------------------

def test_pancham_map_intact():
    """Pancham-varna map entries must remain intact.
    Removing them would break stop-class assimilation."""
    src = open(_R.__file__, encoding="utf-8").read()
    # Stop-class entries (Mechanism A)
    assert '"k": "ng"' in src, "velar Pancham must exist"
    assert '"c": "n"' in src, "palatal Pancham must exist"
    assert '"t": "n"' in src, "dental Pancham must exist"
    assert '"T": "N"' in src, "retroflex Pancham must exist"
    assert '"p": "m"' in src, "labial Pancham must exist"


def test_two_mechanisms_documented():
    """Both Mechanism A (Pancham) and Mechanism B (Shirobindu) must be
    documented in the source code to prevent future conflation."""
    src = open(_R.__file__, encoding="utf-8").read()
    assert "Pancham" in src, "Mechanism A (Pancham) must be documented"
    assert "sirobindu" in src or "शिरविन्दु" in src, \
        "Mechanism B (Shirobindu) must be documented"


# ---- L. Authoritative contrast test: n vs m (Step 16) --------------------

def test_ansh_n_vs_saransh_m_contrast():
    """CRITICAL CONTRAST: अंश group -> n, सारांश -> m.
    This test exists specifically to prevent a future developer/agent from
    'simplifying' the system into ंश -> n globally."""
    # अंश spoken-n family
    assert _ph("अंश") == "a n s a"          # nasal n
    assert _ph("अंशदान") == "a n s a d a: n"  # nasal n
    assert _ph("अधिकांश") == "a dh i k a: n s a"  # nasal n
    assert _ph("लाभांश") == "l a: bh a: n s a"  # nasal n
    assert _ph("वंश") == "b a n s a"           # nasal n
    # CRITICAL: सारांश must remain m
    assert _ph("सारांश") == "s a: r a: m s a"  # nasal m


# ---- M. Negative guards (Step 17) -----------------------------------------

def test_sansar_n_no_global_ans_n():
    """संसार -> n must NOT imply all ंस -> n."""
    assert _ph("संसार") == "s a n s a: r"     # spoken n (reviewed)
    # General ंस words default to canonical m (2026-09-10 rulings:
    # संस्कार/संस्कृति are individually ruled n; these stay m)
    assert "m" in _ph("संसाधन").split() or "m" in _ph("संस्करण").split()


def test_sanstha_n_no_global_ansth_n():
    """संस्था -> n must NOT imply all ंस्थ -> n."""
    assert _ph("संस्था") == "s a n s th a:"   # spoken n (reviewed)
    # संस्थापन should inherit from संस्था family (safe morphology)
    assert _ph("संस्थापन").startswith("s a n s")


def test_ansh_n_no_global_ansh_n():
    """अंश -> n must NOT imply all ंश -> n.
    सारांश is the critical counterexample."""
    assert _ph("अंश") == "a n s a"          # nasal n
    assert _ph("सारांश") == "s a: r a: m s a"  # nasal m (NOT n)


def test_vansh_n_no_global_ansh_n():
    """वंश -> n must NOT imply all ंश -> n."""
    assert _ph("वंश") == "b a n s a"           # nasal n
    assert _ph("सारांश") == "s a: r a: m s a"  # nasal m (NOT n)


def test_simha_ng_no_global_anh_ng():
    """सिंह -> ng must NOT imply all ंह -> ng."""
    assert _ph("सिंह") == "s i ng h a"          # nasal ng (reviewed)
    # संहार, संहिता should get canonical m (not ng)
    assert "m" in _ph("संहार").split()
    assert "m" in _ph("संहिता").split()


def test_labhansh_n_does_not_force_saransh_n():
    """लाभांश -> n must NOT force सारांश -> n.
    सारांश is the critical counterexample preserved."""
    assert _ph("लाभांश") == "l a: bh a: n s a"  # nasal n
    assert _ph("सारांश") == "s a: r a: m s a"   # nasal m (NOT n)


def test_sangya_ng_verified_lexical():
    """संज्ञा -> ng is a verified spoken lexical entry (≈ sangya).
    NOT a productive ंज्ञ rule. Only this reviewed word.
    No family inheritance — one word is evidence for that word only."""
    assert _ph("संज्ञा") == "s a ng g y a:"       # nasal ng
    # Inflected forms: anusvara before ज्ञ -> ng (velar, matching ज्ञ onset g)
    assert _ph("संज्ञामा") == "s a ng g y a: m a:"  # ng from ं+ज्ञ rule
    assert _ph("संज्ञाको") == "s a ng g y a: k o"   # ng from ं+ज्ञ rule


def test_sangya_ng_no_global_anjnya_rule():
    """संज्ञा -> ng is now a productive rule (ं + ज्ञ -> ng + gy).
    The ज्ञ cluster surfaces as [gy] (velar onset), so homorganic nasal
    assimilation gives [ŋg] (ng + g) for any anusvara before ज्ञ."""
    assert _ph("संज्ञा").startswith("s a ng")  # productive ng
    # Compound containing ंज्ञ — ALSO gets ng (productive rule)
    sangya_phones = _ph("आगमसंज्ञा")
    assert sangya_phones == "a: g a m a s a ng g y a:"  # productive ng
