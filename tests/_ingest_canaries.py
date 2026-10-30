# -*- coding: utf-8 -*-
"""tests/_ingest_canaries.py — the SINGLE SOURCE for the ingest-test canaries.

Owner ruling 2026-10-01 (FR-2026-10-01-01)
------------------------------------------
The ingest wiring tests used to queue REAL words that the nightly harvest can
and did pin:

  * `स्मार्टबोर्ड` (trap 1)  — pinned by the 2026-09-30 harvest (9,348 -> 9,386),
    which broke FOUR tests and killed the loop on its two-strike valve.
  * `कमेण्ट` (trap 4)       — measured 2026-10-01 to be in the live corpus,
    absent from the lexicon, and `appended (new) == 1` in dry-run, i.e. **just
    as pinnable** — a landmine waiting for the next harvest.

Once a candidate is in the lexicon, every resolver skips it BEFORE the trap
runs (`skipped (in lexicon)` / `skipped (exists)` / `appended (new) == 0`), so
the test fails for a reason that has nothing to do with the trap it guards.
**A guard a nightly job can silently disarm is not a guard.** The owner rejected
both alternatives — accepting the pin (a silenced guard) and suppressing the
word (a naive reading kept forever) — because each re-introduces exactly the
blind spot this repo spent a cycle eradicating.

What makes a canary un-harvestable
----------------------------------
The traps only fire on real morphemes, so a canary cannot be a nonsense string.
Its un-harvestability comes from the **absurdity of the combination**:

    रेस्पेक्ट (respect) + भेज (veg)      -> "respect-veg"   (trap 1)
    रेस्पेक्ट + ण्ट                      -> "respect-ṇṭa"   (trap 4)
    रेस्पेक्टन्ट / रेस्पेक्टण्ट           -> a nonce PAIR     (trap 5)

Both halves of the trap-1 canary are curated constants in
`tools/ingest_filters.py::_EXTRA_LOAN_MORPHEMES` (a HEAD and a TAIL), so no
lexicon change can remove them from the inventory.

Invariant — pinned by `tests/test_ingest_canaries_health.py`
------------------------------------------------------------
    * absent from the lexicon, from Gold, and from the live corpus
    * passes every gate the real resolvers apply before the trap
    * the trap FIRES on the engine's own reading

If a canary is ever harvested, that health test fails LOUDLY and names the fix.
Do NOT rotate a canary by hand without re-running it.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# --- trap 1: compound junction schwa (tools/ingest_filters.compound_split) ---
HOST = u"रेस्पेक्ट"          # curated HEAD morpheme  (respect)
GUEST = u"भेज"                # curated TAIL morpheme  (veg)
NONCE = HOST + GUEST          # रेस्पेक्टभेज — "respect-veg", semantically impossible

# Verified 2026-10-01 to clear every gate; kept so a future rotation is a
# one-line change rather than a fresh investigation.
ALTERNATES = (
    u"शिपभेज",          # ship-veg
    u"ह्यान्डभेज",       # hand-veg
    u"ब्रेकभेज",         # break-veg
    u"सफ्टभेज",          # soft-veg
)

# --- trap 4: ण्ट -> /n T/ transliteration (tools/ingest_filters.translit_fix) -
# Ends in a curated loan TAIL so it also clears `is_loan()` — the original
# fixture (`कमेण्ट`) did not, so it was only ever safe on the targets path.
NONCE_T4 = u"रेस्पेक्टण्टबोर्ड"   # "respect-ṇṭa-board" — verified 2026-10-01
ALTERNATES_T4 = (
    u"रेस्पेक्टण्टसर्ट",
    u"ह्यान्डण्टबोर्ड",
    u"ब्रेकण्टटेन्ट",
)

# --- ECHO canary: a NEW candidate whose reading IS the rule path ------------
# The ECHO-skip (tools/oov_auto_resolve.py) fires only when NO trap rewrote the
# target, i.e. when the final reading is exactly what the rule path already
# produces. That is a DIFFERENT property from "the trap fires", so it needs its
# own nonce: HOST + a tail that is NOT a curated morpheme, so trap 1 cannot
# split it and the reading stays an echo.
ECHO_HOST = u"रेस्पेक्ट"          # curated HEAD morpheme (respect)
ECHO_TAIL = u"कुकु"               # NOT a morpheme -> trap 1 cannot fire
ECHO_NONCE = ECHO_HOST + ECHO_TAIL
ALTERNATES_ECHO = (
    u"शिपकुकु",
    u"ब्रेककुकु",
    u"सफ्टकुकु",
)


# --- trap 5: ण्ट spelling of an already-pinned न्ट word ----------------------
# Trap 5 is the only trap whose precondition is EXTERNAL to the word: the
# dental twin must already be a lexicon key WITH A READING. A lone nonce cannot
# satisfy that, so trap 5 ships a PAIR and the wiring test points the tool at a
# TEMP lexicon holding the twin row. Both spellings are nonces, so no corpus can
# supply either — the harvest cannot disarm this guard.
T5_DENTAL = u"रेस्पेक्टन्ट"      # "respect-nṭa" (dental) — the pinned twin
T5_RETRO = u"रेस्पेक्टण्ट"       # "respect-ṇṭa" (retroflex) — must be SKIPPED
ALTERNATES_T5 = (
    (u"शिपन्ट", u"शिपण्ट"),
    (u"ब्रेकन्ट", u"ब्रेकण्ट"),
    (u"ह्यान्डन्ट", u"ह्यान्डण्ट"),
)


def _ph(w):
    from nspc.core.text import phonemize_text
    return phonemize_text(w)[0]["phones"].split()


# --- trap 7: stem-schwa contradiction (tools/ingest_filters) ----------------
# Like trap 5, trap 7's precondition is EXTERNAL to the word: the ROOT must be
# pinned WITH A READING.  A lone nonce cannot satisfy that, so trap 7 ships a
# PAIR -- a nonce root and a derivation of it -- and the wiring test points the
# tool at a TEMP lexicon holding the root row.
#
# The contradiction is a DELETED MEDIAL SCHWA: the root keeps it, the candidate
# drops it.  That is exactly the rule-path over-deletion R3 repairs and TRAP 7
# must refuse to launder, and it is the shape of the real `व्यवसायसहित` case.
T7_ROOT = u"रेस्पेक्टभेज"          # "respect-veg" -- nonce, morphemically valid
T7_DERIVED = u"रेस्पेक्टभेजसहित"   # root + सहित (a productive attachment)


def t7_root_reading():
    """The reading pinned for the root in the temp lexicon (engine-derived)."""
    return " ".join(_ph(T7_ROOT))


def t7_agreeing_reading():
    """The candidate that INHERITS the root's schwa -> no contradiction.

    Derived from the engine, so it tracks an engine change automatically.
    """
    return " ".join(_ph(T7_DERIVED))


def t7_contradicting_reading():
    """The root's medial schwa DELETED -- what TRAP 7 must refuse.

    Built from the engine's own tokens: take the root's reading, drop its LAST
    schwa, then append the engine's own attachment tail.  Never hardcode this.
    """
    r = _ph(T7_ROOT)
    i = len(r) - 1 - r[::-1].index("a")       # the root's last inherent /a/
    tail = _ph(T7_DERIVED)[len(r):]           # the engine's attachment tail
    return " ".join(r[:i] + r[i + 1:] + tail)


def t7_host_with_retained_schwa():
    """A HOST pinned with a schwa the rule path DROPS -- the real `व्यवसाय` case.

    Needed by the TATSAMA path (`tools/auto_resolve_tatsama.py`), whose trap
    compares the ENGINE's reading of the derivation against the pinned host's
    reading rather than a queue-supplied one.

    Measured 2026-10-03 (`audit/probe_trap7_tatsama_fixture_20261003.py`):
    with R3 live, **no natural nonce fires there** -- R3 composes the
    derivation from the root, so the engine's own reading inherits it by
    construction (0 of 20 root+suffix combinations fired).  That path's wiring
    test must therefore pin the host with this FIXTURE reading, which is what a
    genuine over-deletion-prone pin looks like.

    Built by BREAKING the root's initial consonant cluster the way a loan
    rendering does (`रेस्पेक्ट` -> `r e s a p e k T`), derived from the engine's
    own tokens so an engine change moves the fixture with the engine.  The
    inserted token must land INSIDE the aligned region -- appending it at the
    end does not work, because the engine's derivation already has an /a/ there.
    """
    r = _ph(T7_ROOT)
    return " ".join(r[:3] + ["a"] + r[3:])


def naive_reading():
    """Trap 1's input: the junction schwa RETAINED (what must be rejected).

    Built from the engine's own halves so it tracks the engine automatically —
    never hardcode this string, or an engine change turns a real signal into a
    confusing failure.
    """
    return " ".join(_ph(HOST) + ["a"] + _ph(GUEST))


def corrected_reading():
    """Trap 1's output: the junction schwa deleted."""
    return " ".join(_ph(HOST) + _ph(GUEST))


def naive_t4_reading():
    """Trap 4's input: the engine's own reading, ण्ट rendered as /N T/."""
    return " ".join(_ph(NONCE_T4))


def corrected_t4_reading():
    """Trap 4's output: ण्ट folded to /n T/."""
    return naive_t4_reading().replace("N T", "n T")


def echo_reading():
    """The ECHO-skip's trigger value: the rule-path reading, unchanged.

    Built from the engine so it tracks an engine change automatically. It must
    equal `bypassed_reading(lx, ECHO_NONCE)` for the skip to fire.
    """
    return " ".join(_ph(ECHO_NONCE))


def t5_twin_reading():
    """The reading the twin carries in the temp lexicon (engine-derived).

    Trap 5 only requires the twin's reading to be NON-EMPTY; deriving it from
    the engine keeps this honest if the engine changes.
    """
    return " ".join(_ph(T5_DENTAL))


def t5_retro_reading():
    """The retroflex spelling's rule-path reading (what must NOT be appended)."""
    return " ".join(_ph(T5_RETRO))
