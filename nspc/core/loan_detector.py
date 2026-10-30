# -*- coding: utf-8 -*-
"""loan_detector.py — the SINGLE source of truth for "is this word a foreign
loan?" (NSPC-Kit).

Why this module exists
----------------------
Before this module the loan-detector set was duplicated in two places and the
two copies had already drifted:

  * ``rules._is_foreign_loan_host`` (rules.py) — the ENGINE's consumer;
  * ``tools/auto_resolve_loans.is_loan`` — the OOV resolver's consumer, whose
    own docstring warns "Keep this list in sync".

Batch-18 Fix B (owner directive 2026-09-26) had to re-sync them by hand after
the resolver silently stranded auto-resolvable loans (होमल्यान्डस्). A
hand-maintained copy of a predicate list is a latent bug: the consumers drift
and the drift stays invisible until a word lands in review that should not.

Both consumers now import this module, so adding a marker is a one-line edit
that reaches every consumer. The two sets are DIFFERENT and deliberately kept
so — see below — and this module names each set explicitly so the difference is
a documented fact rather than an accident.

Scope
-----
ORTHOGRAPHIC only — it never touches the lexicon, so it is safe to call on any
string, before or after the lexicon is loaded. The two *lexical* loan signals
stay where the lexicon is available (``rules._is_foreign_loan_host``):

  * a curated foreign loan row (donor_schwa=False)
  * a conjunct-final loan stem (C+virama+च)

Read-only: this module never mutates engine or lexicon state.

The two sets
------------
``ENGINE_HOST_MARKERS``   — the exact set ``rules._is_foreign_loan_host``
                            consults at a join. Adding ``has_english_loan_ending``
                            here would change engine output, so it is NOT in this
                            set (measured: see audit/loan_detector_2026-09-30).
``RESOLVER_MARKERS``      — ``ENGINE_HOST_MARKERS`` + ``english_ending``. The
                            resolver is deliberately BROADER: it also accepts a
                            word on a high-specificity English ending alone.
"""
from . import normalize as _nz

# Re-exported so callers can test the marker this module adds without reaching
# into normalize. The definition lives in normalize.py (single source of truth);
# AVAR_SUFFIX is listed in normalize.LOAN_AFFIX_SIGNATURES so is_loanword_signature
# also carries it.
AVAR_SUFFIX = _nz.AVAR_SUFFIX
has_avar_loan_suffix = _nz.has_avar_loan_suffix

# ---------------------------------------------------------------------------
# marker registry — name -> predicate. Order is documentation, not precedence
# (every set below ORs its members). All predicates are pure and total.
# ---------------------------------------------------------------------------
LOAN_MARKERS = (
    # guaranteed-foreign orthography: Nuqta (फ़ ज़ ़). Candra-O is deliberately
    # NOT a marker (Hindi orthography, not a Nepali loan — owner ruling
    # 2026-09-28; it caused the Hindi bleed). Also folded in via english_ending.
    ("foreign_ortho", _nz.has_foreign_orthography),
    # high-specificity English endings (स्ट/न्ट/र्ट/र्ड/ल्ड/क्स/न्स/ट्स/फ्ट/ल्भ/
    # र्क्स/मेन्ट/ेशन/…), including the start-anchored stem / end-anchored affix
    # lane (स्मार्ट, सफ्ट, इन्टर, डिजिटल, वेब, एप, -मेन्ट, -सिप, -पार्क, -ावर).
    ("english_ending", _nz.has_english_loan_ending),
    ("loanword_signature", _nz.is_loanword_signature),
    # English "-land" calque (ल्याण्ड/ल्यान्ड), incl. the स्/स-tailed plural
    ("land_suffix", _nz.has_land_suffix),
    # word-final dead-C + live dental स loan coda (र्स/न्स/म्स)
    ("rs_coda", _nz.has_rs_loan_suffix),
    # word-final dead-C + live RETROFLEX stop (र्ट/न्ट/ल्ड/स्ट/र्ड)
    ("rt_coda", _nz.has_loan_rt_coda),
    # English "park" compound tail (पार्क, len>3, minus मधुपर्क)
    ("park_tail", _nz.has_park_loan_tail),
    # English -wer/-ower coda (पावर, टावर, सावर, फ्लावर) — added 2026-09-30.
    # NOTE: also reachable through loanword_signature (AVAR_SUFFIX is listed in
    # normalize.LOAN_AFFIX_SIGNATURES); named here so the marker is visible in
    # loan_markers() diagnostics and to the resolver's precision accounting.
    ("avar_suffix", _nz.has_avar_loan_suffix),
)

_FIRE = dict(LOAN_MARKERS)

# The ENGINE's exact orthographic set (rules._is_foreign_loan_host). ावर is
# included via avar_suffix; english_ending is deliberately absent (it would add
# the whole high-specificity ending list to the join lane).
ENGINE_HOST_MARKERS = (
    "loanword_signature", "land_suffix", "rs_coda", "rt_coda", "park_tail",
    "avar_suffix",
)

# The RESOLVER's set (tools.auto_resolve_loans.is_loan) — the engine set plus
# the high-specificity English ending lane.
RESOLVER_MARKERS = ENGINE_HOST_MARKERS + ("english_ending",)


def loan_markers(s):
    """Diagnostic: which loan markers fire for `s` -> {marker_name: bool}.
    Pure; returns all-False for a falsy input."""
    if not s:
        return {name: False for name, _ in LOAN_MARKERS}
    return {name: bool(pred(s)) for name, pred in LOAN_MARKERS}


def _fires(s, names):
    return any(_FIRE[n](s) for n in names)


def is_engine_loan_host(s):
    """The ENGINE's orthographic loan-host signal — the exact set
    ``rules._is_foreign_loan_host`` consults at a join. Delegating keeps the
    engine and the resolver from drifting apart."""
    return bool(s) and _fires(s, ENGINE_HOST_MARKERS)


def is_loan_word(s):
    """The unified orthographic loan verdict (the RESOLVER's set): True when
    any marker in RESOLVER_MARKERS fires. Superset of is_engine_loan_host."""
    return bool(s) and _fires(s, RESOLVER_MARKERS)
