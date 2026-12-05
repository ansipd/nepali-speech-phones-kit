# -*- coding: utf-8 -*-
"""
nspc/core/tables.py
=====================================================================
Shared read-only phonetic, grapheme, and suffix behavior tables.

Extracted from rules.py so u5_reference.py, lexicon.py, and rules.py can all
import from a single leaf module with zero circular imports. rules.py
re-exports every symbol here for full backwards compatibility.
"""

VI_RAMA = "\u094d"  # U+094D halanta

# ---------------------------------------------------------------------------
# Matra (dependent vowel) -> canonical vowel token
# ---------------------------------------------------------------------------
MATRA_TO_VOWEL = {
    "\u093e": "a:",   # ा  -> a: (long vowel)
    "\u093f": "i",    # ि  -> i
    "\u0940": "i",    # ी  -> i (REDESIGN: ई collapsed to i — length not contrastive)
    "\u0941": "u",    # ु  -> u
    "\u0942": "u",    # ू  -> u (REDESIGN: ऊ collapsed to u — length not contrastive)
    "\u0943": "ri",   # ृ  -> ri (modern Nepali, was r~ Sanskrit vocalic r)
    "\u0947": "e",    # े  -> e
    "\u0948": "ai",   # ै  -> ai (the Sanskrit diphthong ऐ is ai in Nepali)
    "\u094b": "o",    # ो  -> o
    "\u094c": "au",   # ौ  -> au (au-kar; e.g. सम्झौता -> samjhauta)
}

# Independent vowels (word-initial)
INDEP_VOWEL = {
    "\u0905": "a",    # अ
    "\u0906": "a:",   # आ
    "\u0907": "i",    # इ
    "\u0908": "i",    # ई (REDESIGN: collapsed to i)
    "\u0909": "u",    # उ
    "\u090a": "u",    # ऊ (REDESIGN: collapsed to u)
    "\u090b": "ri",   # ऋ (modern Nepali)
    "\u090f": "e",    # ए
    "\u0910": "ai",   # ऐ (independent vowel, same as matra ै)
    "\u0913": "o",    # ओ (independent vowel, same as matra ो)
    "\u0914": "au",   # औ (independent vowel, same as matra ौ)
}

# ---------------------------------------------------------------------------
# Single consonant base -> canonical token
# ---------------------------------------------------------------------------
CONSONANT_BASE = {
    "\u0915": "k", "\u0916": "kh", "\u0917": "g", "\u0918": "gh", "\u0919": "ng",
    "\u091a": "c", "\u091b": "ch", "\u091c": "j", "\u091d": "jh", "\u091e": "n",
    "\u091f": "T", "\u0920": "Th", "\u0921": "D", "\u0922": "Dh", "\u0923": "N",
    "\u0924": "t", "\u0925": "th", "\u0926": "d", "\u0927": "dh", "\u0928": "n",
    "\u092a": "p", "\u092b": "ph", "\u092c": "b", "\u092d": "bh", "\u092e": "m",
    "य": "y", "र": "r", "ल": "l", "व": "b", "स": "s",
    "श": "s", "ष": "s", "ह": "h",
}

# Conjunct clusters (dead C + live C) -> canonical token(s)
CLUSTER_MAP = {
    ("\u0915", "\u094d", "\u0937"): ["k", "ch", "y", "a"],
    ("\u091c", "\u094d", "\u091e"): ["g", "y", "a"],
    ("\u0924", "\u094d", "\u0930"): ["t", "r", "a"],
    ("\u0936", "\u094d", "\u0930"): ["s", "r", "a"],
    ("\u0938", "\u094d", "\u0924"): ["s", "t", "a"],
    ("\u0938", "\u094d", "\u0924", "\u094d", "\u0930"): ["s", "t", "r", "a"],
    ("\u0938", "\u094d", "\u092e"): ["s", "m", "a"],
    ("\u0926", "\u094d", "\u0930"): ["d", "r", "a"],
    ("\u0915", "\u094d", "\u0930"): ["k", "r", "a"],
    ("\u0917", "\u094d", "\u0930"): ["g", "r", "a"],
    ("\u092a", "\u094d", "\u0930"): ["p", "r", "a"],
    ("\u0928", "\u094d", "\u0921"): ["n", "D", "a"],
    ("\u0928", "\u094d", "\u0926", "\u094d", "\u0930"): ["n", "d", "r", "a"],
    ("\u091e", "\u094d", "\u091a"): ["n", "c", "a"],
    ("\u091e", "\u094d", "\u091b"): ["n", "ch", "a"],
    ("\u091e", "\u094d", "\u091c"): ["n", "j", "a"],
    ("\u091e", "\u094d", "\u091d"): ["n", "jh", "a"],
    ("\u091e", "\u094d", "\u0936"): ["n", "s", "a"],   # ञ्श -> nsa (rare; श->s)
    ("\u091e", "\u094d", "\u0937"): ["n", "s", "a"],   # ञ्ष -> nsa (rare; ष->s)
    ("\u092a", "\u094d", "\u0930", "\u0947"): ["p", "r", "e"],  # प्रे -> pre (matra replaces र's अ)
}

# Unified suffix behavior table (postpositions, compound suffixes, number compounds)
_SUFFIX_BEHAVIORS = {
    "पछि":     {"type": "postposition", "retain_schwa": True},
    "अघि":     {"type": "postposition", "retain_schwa": True},
    "भरि":     {"type": "postposition", "retain_schwa": True},
    "सम्म":    {"type": "postposition", "retain_schwa": True},
    "पहिले":   {"type": "postposition", "retain_schwa": True},
    "सँग":     {"type": "postposition", "retain_schwa": True},
    "सँगै":    {"type": "postposition", "retain_schwa": True},
    "सम्मै":   {"type": "postposition", "retain_schwa": True},
    "बाट":     {"type": "postposition", "retain_schwa": True},
    "तिर":     {"type": "postposition", "retain_schwa": True},
    "पनि":     {"type": "postposition", "retain_schwa": True},
    "सित":     {"type": "postposition", "retain_schwa": True},
    "बिना":    {"type": "postposition", "retain_schwa": True},
    "विना":    {"type": "postposition", "retain_schwa": True},
    "पछाडि":   {"type": "postposition", "retain_schwa": True},
    "मा":      {"type": "postposition", "retain_schwa": True},
    "मै":      {"type": "postposition", "retain_schwa": True},
    "ले":      {"type": "postposition", "retain_schwa": True},
    "को":      {"type": "postposition", "retain_schwa": True},
    "का":      {"type": "postposition", "retain_schwa": True},
    "की":      {"type": "postposition", "retain_schwa": True},
    "लाई":     {"type": "postposition", "retain_schwa": True},
    "कै":      {"type": "postposition", "retain_schwa": True},
    "भित्र":   {"type": "postposition", "retain_schwa": True},
    "देखि":    {"type": "postposition", "retain_schwa": True},
    "तर्फ":    {"type": "postposition", "retain_schwa": True},
    "विरुद्ध": {"type": "postposition", "retain_schwa": True},
    # compound-final suffix: DELETE on the HOST's final /a/ (R6.4)
    "दार":     {"type": "compound-suffix", "retain_schwa": False},
    # number-compound suffixes (R7 NUM): host ALWAYS drops
    "तीस":     {"type": "number-compound", "retain_schwa": False, "host_drop": True},
    "चालीस":   {"type": "number-compound", "retain_schwa": False, "host_drop": True},
    "पन्न":    {"type": "number-compound", "retain_schwa": False, "host_drop": True},
    "सट्ठी":   {"type": "number-compound", "retain_schwa": False, "host_drop": True},
    "हत्तर":   {"type": "number-compound", "retain_schwa": False, "host_drop": True},
}

_POSTPOSITIONS = [k for k, v in _SUFFIX_BEHAVIORS.items() if v["type"] == "postposition"]
_POSTPOS_SET = set(_POSTPOSITIONS)
_POSTPOSITIONS_TUPLE = tuple(_POSTPOSITIONS)
