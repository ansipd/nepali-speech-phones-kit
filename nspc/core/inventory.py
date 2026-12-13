# -*- coding: utf-8 -*-
"""
nspc/core/inventory.py — REDESIGNED SPOKEN-REGISTER INVENTORY
=====================================================================
SPOKEN NEPALI COLLAPSE CHARTER (2026-09-08). This is the redesigned engine's
single source of truth for phone tokens. Every emitted token MUST be a member
of this set; adapters translate canonical tokens -> engine-specific symbols,
they never invent new tokens.

WHAT COLLAPSED (and why — spoken Standard Nepali):
  श ष स -> s   Spoken Nepali has ONE sibilant /s/. The palatal /ʃ/ and
               retroflex /ʂ/ of Sanskrit are written differently but
               pronounced identically (देश = दोष = दोस्-). We keep ONE token.
  ञ -> n       The palatal nasal [ɲ] surfaces as dental [n] (सञ्चालन =
               sanchalan). No /ɲ/ phoneme in spoken Nepali.
  ः -> (nothing) Visarga is SILENT. Speakers ignore it entirely
               (मूलतः = moolata, दुःख = dukha). It is dropped at
               normalization; no token exists for it.
  इ ई -> i     Vowel length is not contrastive for i (दिन = दीन).
  उ ऊ -> u     Same for u (फुल = फूल).
  (आ a: STAYS — length IS contrastive for a: आमा ≠ अम्मा.)

WHAT STAYS DISTINCT (owner-confirmed):
  ण N vs न n   Retroflex [ɳ] vs dental [n] are audibly distinct
               (गुण gun vs गुन् gun-). Both tokens remain.
  क्ष -> क्+छ्+य  The Tatsama conjunct realizes as chhy: पक्ष pakchhya,
               कक्षा kakchhya, क्षमा chhyama (word-initial क drops),
               लक्ष्मी lakchhmi (no glide after dead ष before म्).
               Implemented in rules.py CLUSTER_MAP, not here.
  ज्ञ -> g y a Stays छ्ग्य (gya): विज्ञान bigyan.

DELETED TOKENS (existed in the pre-redesign inventory, never needed now):
  'sh' 'S' (sibilant merge), 'ny' (ञ merge), 'H' (visarga silent),
  'v' (व is /b/ or /w/ — never /ʋ/), 'jn' 'tr' (conjuncts are emitted as
  their parts), 'i:' 'u:' 'i:~' 'u:~' (length merge).

Policy notes (inherited, still valid):
  - च/छ = palatal /tʃ/ /tʃʰ/ (D1). Canonical tokens: 'c' and 'ch'.
  - Gemination is rendered as a DOUBLE token (e.g. 'g gʱ'), NOT a length mark.
  - These are abstract canonical tokens, not IPA. The ipa adapter maps them.
"""
from typing import Set, Dict

# ---------------------------------------------------------------------------
# Vowels (canonical tokens)
# ---------------------------------------------------------------------------
VOWELS = {
    "a",    # inherent /a/  (realized [ə]~[ʌ])
    "a:",   # दीर्घ /aː/   (का, आ) — STAYS: length is contrastive for a
    "i",    # इ AND ई (collapsed: length not contrastive for i)
    "u",    # उ AND ऊ (collapsed: length not contrastive for u)
    "e",    # ए
    "o",    # ओ
    "a~",   # अनुनासिक a (चिनियाँ ाँ)
    "i~",   # इँ / ईँ (nasalized i)
    "u~",   # उँ / ऊँ (nasalized u)
    "e~",   # एँ
    "o~",   # ओँ
    "ri",   # ऋ (modern Nepali: consonant + vowel रि)
    "ai",   # ऐ (diphthong; from ै matra and independent ऐ)
    "au",   # औ (au-kar, dirgha diphthong; from ौ matra)
    "a:~",  # आँ (nasalized long a; from ाँ, e.g. माँ, हाँ)
    "ai~",  # ऐँ (nasalized ai; from ैँ, e.g. कहैँ)
    "au~",  # औँ (nasalized au; from ौँ, e.g. गौं)
    "ri~",  # ऋँ/ृँ (nasalized ऋ; rare/impossible in real Nepali, but must
            #        never emit a non-canonical token — fuzz-proof invariant)
}

# ---------------------------------------------------------------------------
# Consonants (canonical tokens). 'c'/'ch' = PALATAL tʃ/tʃʰ per D1.
# ---------------------------------------------------------------------------
CONSONANTS = {
    "k", "kh", "g", "gh", "ng",   # क ख ग घ ङ
    "c", "ch", "j", "jh",         # च(=tʃ) छ(=tʃʰ) ज झ (ञ -> n, see charter)
    "t", "th", "d", "dh", "n",    # त थ द ध न
    "T", "Th", "D", "Dh", "N",    # ट ठ ड ढ ण (STAYS distinct from न)
    "p", "ph", "b", "bh", "m",    # प फ ब भ म
    "y", "r", "l", "w",           # य र ल व->b/w (v deleted: व is never /ʋ/)
    "s",                          # स AND श AND ष (collapsed: one sibilant)
    "h",                          # ह (glottal /ɦ/). ः visarga: SILENT, no token
}

# ---------------------------------------------------------------------------
# Aggregate
# ---------------------------------------------------------------------------
ALL_TOKENS: Set[str] = set(VOWELS) | set(CONSONANTS)
VALID = ALL_TOKENS

# ---------------------------------------------------------------------------
# Canonical -> IPA (for humans / publication). D1 confirmed.
# ---------------------------------------------------------------------------
TO_IPA: Dict[str, str] = {
    "a": "ə", "a:": "aː", "i": "i", "u": "u",
    "e": "e", "o": "o", "a~": "ə̃", "i~": "ĩ",
    "u~": "ũ", "e~": "ẽ",
    "o~": "õ", "ri": "r i", "ai": "aɪ", "au": "aʊ", "a:~": "ãː",
    "ai~": "aɪ̃", "au~": "aʊ̃",
    "ri~": "r ĩ",
    "k": "k", "kh": "kʰ", "g": "ɡ", "gh": "ɡʱ", "ng": "ŋ",
    "c": "tʃ", "ch": "tʃʰ", "j": "dʒ", "jh": "dʒʱ",
    "t": "t̪", "th": "t̪ʰ", "d": "d̪", "dh": "d̪ʱ", "n": "n",
    "T": "ʈ", "Th": "ʈʰ", "D": "ɖ", "Dh": "ɖʱ", "N": "ɳ",
    "p": "p", "ph": "pʰ", "b": "b", "bh": "bʱ", "m": "m",
    "y": "j", "r": "r", "l": "l", "w": "w",
    "s": "s", "h": "ɦ",
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def is_valid_token(tok: str) -> bool:
    return tok in VALID


def validate_sequence(seq) -> bool:
    """Every token in seq must be a canonical token."""
    return all(is_valid_token(t) for t in seq)


def to_ipa(tokens) -> str:
    out = []
    for t in tokens:
        out.append(TO_IPA.get(t, t))
    return " ".join(out)
