# -*- coding: utf-8 -*-
"""
nspc/core/tatsama.py
====================
WS-B of audit/ENGINE_GAP_PLAN_2026-09-15.md — the Tatsama (Sanskrit)
derivational-suffix layer.

Owner ruling 2026-09-15: the STEM vowels of a Sanskrit derivational suffix
SURVIVE. The native liquid/glide CODA deletion (`_medial_coda_schwa` rules 2
and 3) must therefore NOT fire inside a tatsama derivative:

    भारतीय   bhaaratīya   (र keeps its /a/)      not *bhaartīya
    देवता    debata:      (व keeps its /a/)      not *debta:
    तुलना    tulana:      (ल keeps its /a/)      not *tulna:
    नियामक   niya:mak     (म keeps its /a/)      not *niya:mk

The suppression is deliberately narrow: it is consulted ONLY for the medial
coda deletion, so native compound/boundary behaviour (`_DELETE_SCHWA` at real
joins, join drops, postposition drops) is untouched. It fires only when the
WHOLE word ends in one of these suffixes.

Borderline / hybrid (tatsama stem + tadbhava suffix) / contested words are
escalated to the owner (WS-B decision 1).
"""

# Sanskrit derivational suffixes whose stem vowels survive. Kept minimal and
# evidence-driven (the 2026-09-15 Gold over-deletion set); extend only with
# measurement via tools/propose_rule.py.
#
# EXCLUDED after measurement (they over-fire on non-tatsama words):
#   -तः   र-host closes (आधारतः -> a:dh a:r t a) — mixed family
#   -ना   matches loan/compound -खाना (मालखाना -> ma:lkha:na:)
#   -मान  matches compounds (पावरमान -> pa:barma:n)
TATSAMA_SUFFIXES = (
    "\u0924\u093e",          # -ता   (देवता, जनता, मौनता)
    "\u0924\u094d\u0935",    # -त्व  (tatsama abstract noun)
    "\u0923\u093e",          # -णा   (प्रेरणा, अवधारणा)
    "\u0940\u092f",          # -ीय   (भारतीय, विचारणीय, नियामकीय)
    "\u0907\u0915",          # -इक   (independent vowel form)
    "\u093f\u0915",          # -िक   (matra form: व्यवसायिक, व्यवहारिक, मानसिक, अद्यावधिक)
    "\u0935\u093e\u0928\u094d",  # -वान् (ज्ञानवान्)
)


def is_tatsama_suffixed(word):
    """True when `word` ends in a tatsama derivational suffix (whole word).

    `TATSAMA_EXCLUDE` holds compound words that merely END in a listed suffix
    but whose host-final consonant must still close (the -ता is a DIFFERENT
    member, e.g. कर+दाता, प्रभाव+कारिता). These are borderline/hybrid cases
    that, per owner ruling decision 1, are escalated rather than guessed.
    """
    if word in TATSAMA_EXCLUDE:
        return False
    return word.endswith(TATSAMA_SUFFIXES)


# Compound words ending in a listed suffix whose host still closes
# (borderline — flagged to the owner per decision 1).
TATSAMA_EXCLUDE = {
    "\u0915\u0930\u0926\u093e\u0924\u093e",              # करदाता  kar-daata:
    "\u092a\u094d\u0930\u092d\u093e\u0935\u0915\u093e\u0930\u093f\u0924\u093e",  # प्रभावकारिता
}
