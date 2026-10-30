# -*- coding: utf-8 -*-
"""tests/test_ingest_filters.py — the five linguistic validation traps.

Owner directive 2026-09-29 (AUTONOMOUS LINGUISTIC VALIDATION PIPELINE).
Owner ruling 2026-10-01 added trap 5 (E7 option A).

These tests pin the CONTRACT of tools/ingest_filters.py, including the
precision guards that took the most work to get right:

  * trap 3 must flag a matra before a virama (बे्रन्ट) but NOT a matra before
    ra (कार) -- the directive's literal `[ा-ौ][््र]` over-fires on the latter
    (measured: 1435 false hits over the lexicon);
  * trap 1 must fire on a real English compound (स्मार्टबोर्ड) and NOT on a
    coincidental split whose junction vowel is real (स्पेसलिस्ट = special+ist)
    or on a native|loan split (भोकलिस्ट = भोक(hunger)+लिस्ट);
  * trap 4 must map ण्ट -> /n T/ but leave the accepted शन family alone;
  * trap 5 must skip an ण्ट spelling whose न्ट twin is pinned WITH A READING,
    but not when the twin is a reading-less stub (मर्चेन्ट) and not for the
    etymological Sanskrit घण्ट.
"""
import os
import sys

import pytest

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools import ingest_filters as F                          # noqa: E402
from nspc.core.text import phonemize_text                      # noqa: E402


def ph(w):
    return phonemize_text(w)[0]["phones"].split()


@pytest.fixture(scope="module")
def morph():
    return F.loan_morphemes()


# ---------------------------------------------------------------------------
# TRAP 3 -- Unicode sequence sanitizer
# ---------------------------------------------------------------------------

def test_invalid_sequence_flags_matra_then_virama():
    assert F.invalid_sequence(u"बे्रन्ट") == u"े्"


def test_invalid_sequence_allows_matra_then_ra():
    """ा + र is valid Nepali (कार); the directive's literal class would flag it."""
    assert F.invalid_sequence(u"कार") is None
    assert F.invalid_sequence(u"प्रेम") is None
    assert F.invalid_sequence(u"ट्रेन्ड") is None


def test_invalid_sequence_clean_word_is_none():
    assert F.invalid_sequence(u"नेपाल") is None


# ---------------------------------------------------------------------------
# TRAP 6 -- doubled-र / doubled-anusvara scrape artifact (owner ruling 2026-10-02)
# ---------------------------------------------------------------------------

def test_doubled_artifact_flags_the_corruption_family():
    # the 21 rows purged from the lexicon 2026-10-02
    for w in (u"केन्द्र्र", u"संग्र्रहालय", u"अंग्र्रेजीसँग", u"प्र्रयोगका",
              u"दुईपांग्र्रे", u"फार्र्मिङ", u"वार्र्ड", u"फस्र्र्यौट",
              u"संंघका", u"बैंंकिङ", u"स्वयंंसँग"):
        assert F.doubled_artifact(w), w


def test_doubled_artifact_allows_a_legitimate_geminate():
    """A doubled consonant is valid Nepali -- सम्म, अक्कल, पक्का."""
    for w in (u"सम्म", u"अक्कल", u"पक्का", u"बुद्ध", u"केन्द्र", u"संघ", u"बैंक"):
        assert F.doubled_artifact(w) is None, w


def test_doubled_artifact_allows_a_legitimate_doubled_ra():
    """`र्र` alone is NOT the signature: these are the STANDARD spellings."""
    for w in (u"अन्तर्राष्ट्रिय", u"इर्रेगुलर", u"अन्तर्राष्ट्रियस्तरको"):
        assert F.doubled_artifact(w) is None, w


# ---------------------------------------------------------------------------
# TRAP 4 -- transliteration variants
# ---------------------------------------------------------------------------

def test_translit_fix_maps_retroflex_nta_to_dental():
    p = ph(u"एकाउण्टिङ")
    assert "N" in p and "T" in p
    fixed = F.translit_fix(u"एकाउण्टिङ", p)
    assert fixed is not None
    assert "N" not in fixed
    assert fixed == ["e", "k", "a:", "u", "n", "T", "i", "ng"]


# ---------------------------------------------------------------------------
# TRAP 5 -- ण्ट / न्ट duplicate spelling (E7, owner ruling 2026-10-01)
# ---------------------------------------------------------------------------
# Both spellings read /n T/, so an ण्ट candidate whose न्ट twin is already
# pinned is a DUPLICATE, not a new word. Appending it would create a second row
# carrying the wrong reading (retroflex + a spurious final /a/). The trap SKIPS.

def test_dental_twin_rewrites_only_retroflex():
    assert F.dental_twin(u"अकाउण्ट") == u"अकाउन्ट"
    assert F.dental_twin(u"सिमेण्ट") == u"सिमेन्ट"
    # no ण्ट -> no twin
    assert F.dental_twin(u"अकाउन्ट") is None
    assert F.dental_twin(u"नेपाल") is None
    assert F.dental_twin(u"") is None


def test_retroflex_nt_duplicate_skips_when_twin_is_pinned():
    pinned = {u"अकाउन्ट": "a k a: u n T", u"सिमेन्ट": "s i m e n T"}
    assert F.retroflex_nt_duplicate(u"अकाउण्ट", pinned) == u"अकाउन्ट"
    assert F.retroflex_nt_duplicate(u"सिमेण्ट", pinned) == u"सिमेन्ट"


def test_retroflex_nt_duplicate_ignores_reading_less_twin():
    """A TAG_EXCEPTION stub (empty reading) must NOT count as pinned.

    Measured case: मर्चेन्ट is a Gold word whose lexicon row carries NO reading
    (entry_kind=TAG_EXCEPTION, phones_source=NONE). Skipping मर्चेण्ट on its
    account would leave the word with no reading at all.
    """
    assert F.retroflex_nt_duplicate(u"मर्चेण्ट", {u"मर्चेन्ट": ""}) is None
    assert F.retroflex_nt_duplicate(u"मर्चेण्ट", {}) is None


def test_retroflex_nt_duplicate_does_not_fire_on_dental_form():
    """The dental spelling is never a duplicate of itself."""
    pinned = {u"अकाउन्ट": "a k a: u n T"}
    assert F.retroflex_nt_duplicate(u"अकाउन्ट", pinned) is None


def test_retroflex_nt_duplicate_exempts_legitimate_sanskrit():
    """घण्ट is etymological Sanskrit (Gold: घण्टा `gh a N T a:`, घण्टाघर).

    Its 'twin' घन्ट is itself a bogus oov_auto_loans_zt_2026-09-27 row, so the
    duplicate test would otherwise suppress a real word on the strength of a
    bad one. The owner ruling names घण्ट as the case to exclude.
    """
    assert u"घण्ट" in F.SANSKRIT_NT_EXEMPT
    assert F.retroflex_nt_duplicate(u"घण्ट", {u"घन्ट": "gh a n T"}) is None
    # the twin helper still works; only the DUPLICATE test is exempted
    assert F.dental_twin(u"घण्ट") == u"घन्ट"


def test_retroflex_nt_duplicate_no_twin_pinned():
    assert F.retroflex_nt_duplicate(u"कमेण्ट", {u"कमेन्ट": ""}) is None
    assert F.retroflex_nt_duplicate(u"कमेण्ट", {}) is None
    assert F.retroflex_nt_duplicate(u"नयाँशब्द", {u"अकाउन्ट": "a k a: u n T"}) is None


def test_translit_fix_leaves_accepted_san_family_alone():
    """डेडिकेशन / अक्शन already read शन -> s a n; no override."""
    assert F.translit_fix(u"डेडिकेशन", ph(u"डेडिकेशन")) is None
    assert F.translit_fix(u"अक्शन", ph(u"अक्शन")) is None


def test_hindi_nga_already_maps_to_ng():
    """The engine already maps ंग -> /ng/, so no override is required."""
    assert F.hindi_nga_deviates(u"शिपबिल्डिंग", ph(u"शिपबिल्डिंग")) is False
    assert F.hindi_nga_deviates(u"फिस्लिंग", ph(u"फिस्लिंग")) is False


# ---------------------------------------------------------------------------
# TRAP 1 -- compound morphological boundary
# ---------------------------------------------------------------------------

def test_compound_split_drops_junction_schwa(morph):
    """The trap's contract, on a FIXED synthetic reading.

    This used to pass `ph(u"स्मार्टबोर्ड")` -- i.e. it read the live lexicon. The
    nightly harvest then pinned that very word, `ph()` returned the
    already-corrected reading, the naive-identity pattern no longer matched, and
    this guard failed for a reason that had nothing to do with the trap
    (FR-2026-10-01-01). Building the input from the engine's own halves keeps the
    assertion byte-for-byte identical while removing the lexicon dependency --
    the pin-immunity itself is guarded by
    `test_compound_split_never_consults_the_full_word` below.
    """
    naive = ph(u"स्मार्ट") + ["a"] + ph(u"बोर्ड")
    r = F.compound_split(u"स्मार्टबोर्ड", naive, ph, morph)
    assert r is not None
    host, guest, corrected = r
    assert (host, guest) == (u"स्मार्ट", u"बोर्ड")
    assert " ".join(corrected) == "s m a: r T b o r D"


def test_compound_split_never_consults_the_full_word(morph):
    """PIN-IMMUNITY as a guard: the trap must not look up the whole word.

    `compound_split` uses `word` only for slicing and the `morphemes` membership
    test; the lexicon enters solely through `phones_fn`, and only for the two
    halves. That is WHY the synthetic reading above cannot be disarmed by a pin.
    If a future refactor starts looking up `word` itself, the guard silently
    becomes pinnable again -- the exact failure mode of FR-2026-10-01-01. So
    assert the property instead of trusting it.
    """
    calls = []

    def spy(w):
        calls.append(w)
        return ph(w)

    r = F.compound_split(u"स्मार्टबोर्ड", ph(u"स्मार्ट") + ["a"] + ph(u"बोर्ड"),
                         spy, morph)
    assert r is not None
    assert u"स्मार्टबोर्ड" not in calls, (
        "the trap consulted the full word %r -- it is pinnable again" %
        u"स्मार्टबोर्ड")
    assert calls == [u"स्मार्ट", u"बोर्ड"], calls


def test_compound_split_handles_the_dis_prefix_case(morph):
    """The user's worked example: D i s a r e s p e k T is wrong.

    Fixed synthetic reading, exactly as the स्मार्टबोर्ड guard above. This guard
    was MISSED by the FR-2026-10-01-01 decoupling: it still read the live
    lexicon for the WHOLE word. On 2026-10-05 the night harvest pinned
    `डिसरेस्पेक्ट` with the already-corrected reading, so `ph()` returned
    `D i s r e s p e k T`, the naive-identity pattern no longer matched, and the
    guard failed for a reason that had nothing to do with the trap (the second
    instance of FR-2026-10-01-01). Building the input from the engine's own
    halves keeps the assertion byte-for-byte identical while removing the
    full-word lexicon dependency.
    """
    naive = ph(u"डिस") + ["a"] + ph(u"रेस्पेक्ट")
    r = F.compound_split(u"डिसरेस्पेक्ट", naive, ph, morph)
    assert r is not None
    assert " ".join(r[2]) == "D i s r e s p e k T"


def test_compound_split_dis_case_is_pin_immune(morph):
    """PIN-IMMUNITY for the dis guard -- the sibling of
    `test_compound_split_never_consults_the_full_word`, added after the
    2026-10-05 recurrence so a future edit cannot silently re-arm the guard by
    passing the live full-word reading again.
    """
    calls = []

    def spy(w):
        calls.append(w)
        return ph(w)

    r = F.compound_split(u"डिसरेस्पेक्ट",
                         ph(u"डिस") + ["a"] + ph(u"रेस्पेक्ट"), spy, morph)
    assert r is not None
    assert u"डिसरेस्पेक्ट" not in calls, (
        "the trap consulted the full word %r -- it is pinnable again" %
        u"डिसरेस्पेक्ट")
    assert calls == [u"डिस", u"रेस्पेक्ट"], calls


def test_compound_split_rejects_coincidental_split(morph):
    """स्पेसलिस्ट = special+ist, NOT space+list -- the junction vowel is real."""
    assert F.compound_split(u"स्पेसलिस्ट", ph(u"स्पेसलिस्ट"), ph, morph) is None
    assert F.compound_split(u"भोकलिस्ट", ph(u"भोकलिस्ट"), ph, morph) is None
    assert F.compound_split(u"अफरिङ", ph(u"अफरिङ"), ph, morph) is None


def test_compound_split_does_not_fire_on_a_plain_loan(morph):
    assert F.compound_split(u"सपोर्टिङ", ph(u"सपोर्टिङ"), ph, morph) is None
    assert F.compound_split(u"डेडिकेशन", ph(u"डेडिकेशन"), ph, morph) is None


def test_compound_split_excludes_native_host(morph):
    """A native word can never be the loan host of a compound."""
    r = F.compound_split(u"भोकलिस्ट", ph(u"भोकलिस्ट"), ph, morph,
                         native={u"भोक"})
    assert r is None


# ---------------------------------------------------------------------------
# TRAP 2 -- strict typo guard
# ---------------------------------------------------------------------------

def test_typo_suspect_flags_adjacent_transposition():
    w = u"पानी"
    typo = w[0] + w[2] + w[1] + w[3:]        # swap two adjacent characters
    assert typo != w
    got = F.typo_suspect(typo, {w})
    assert got is not None
    assert got[0] == w


def test_typo_suspect_ignores_known_word():
    vocab = {u"नेपाल"}
    assert F.typo_suspect(u"नेपाल", vocab) is None


# ---------------------------------------------------------------------------
# inventory hygiene
# ---------------------------------------------------------------------------

def test_morphemes_exclude_vowelless_fragments():
    """`र्ड` (r+virama+D, read `r D`) is a fragment, not a morpheme."""
    m = F.loan_morphemes()
    assert u"र्ड" not in m
    assert u"लिस्ट" in m
    assert u"बोर्ड" in m


# ---------------------------------------------------------------------------
# TRAP 7 -- stem-schwa contradiction (R4, owner ruling 2026-10-03)
# ---------------------------------------------------------------------------
# The trap exists because the ingest loop generates a candidate's reading with
# the RULE PATH, which over-deletes a root's medial schwa, so a harvested row
# can LAUNDER the engine's own error into the lexicon as "verified". Measured:
# 25 of R3's 25 disagreements with pinned derived rows were ECHO rows
# (verified_phones == engine_phones) and 0 were human overrides.
#
# These tests must prove the trap FIRES (a guard test that never fires proves
# nothing) AND that it does not over-fire.

_ROOTS = None


def _roots():
    """word -> verified_phones for every lexicon row that HAS a reading."""
    global _ROOTS
    if _ROOTS is None:
        import io
        out = {}
        p = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
        with io.open(p, encoding="utf-8-sig", errors="ignore") as fh:
            for ln in fh:
                if ln.startswith("#") or not ln.strip():
                    continue
                f = ln.rstrip("\n").split("\t")
                if len(f) >= 2 and f[1].strip():
                    out[f[0].strip()] = f[1].strip()
        _ROOTS = out
    return _ROOTS


def test_trap7_fires_on_a_real_laundered_derivation():
    """व्यवसायसहित was pinned by the overnight batches with the rule path's
    over-deleted reading while व्यवसाय's own row keeps the /a/."""
    roots = _roots()
    assert roots[u"व्यवसाय"] == "b y a b a s a: y a"
    hit = F.stem_schwa_contradiction(
        u"व्यवसायसहित", "b y a b s a: y a s a h i t", roots)
    assert hit is not None
    assert hit[0] == u"व्यवसाय"


def test_trap7_fires_on_the_inter_nesanal_family():
    hit = F.stem_schwa_contradiction(
        u"इन्टरनेसनलका", "i n T a r n e s a n l k a:", _roots())
    assert hit is not None
    assert hit[0] == u"इन्टरनेसनल"


def test_trap7_accepts_the_correct_inherited_reading():
    """The post-R3 reading already agrees with the root -> no contradiction."""
    assert F.stem_schwa_contradiction(
        u"व्यवसायसहित", "b y a b a s a: y a s a h i t", _roots()) is None


def test_trap7_accepts_a_retained_schwa_that_agrees_with_the_root():
    """The R3 win set: the derived form carries the root's schwa AND agrees with
    it.  अलमल is pinned `a l m a l`, so अलमलमा -> `a l m a l m a:` (root + मा)
    reproduces the aligned root region -> no contradiction, no discard."""
    assert F.stem_schwa_contradiction(
        u"अलमलमा", "a l m a l m a:", {u"अलमल": "a l m a l"}) is None


def test_trap7_fires_on_the_STALE_pre_r3_pin():
    """The counterpart, and the reason TRAP 7 exists.  The PRE-R3 reading of
    अलमलमा was `a l a m a l m a:` -- it retains the schwa of अल INSIDE the root,
    which the root's own Gold-verified reading (`a l m a l`) deletes.  That is
    exactly the laundering TRAP 7 must refuse: a derived row contradicting its
    pinned root.  (This was a live `test_validated_texts` pin until the owner
    ruling of 2026-10-03 corrected it -- see PIN UPDATE in that file.)"""
    hit = F.stem_schwa_contradiction(
        u"अलमलमा", "a l a m a l m a:", {u"अलमल": "a l m a l"})
    assert hit is not None
    assert hit[0] == u"अलमल"


def test_trap7_ignores_an_unpinned_root():
    assert F.stem_schwa_contradiction(
        u"अलमलमा", "a l m a l m a:", {}) is None


def test_trap7_ignores_a_reading_less_root():
    """A metadata-only TAG_EXCEPTION stub is not an authority."""
    assert F.stem_schwa_contradiction(
        u"अलमलमा", "a l m a l m a:", {u"अलमल": ""}) is None


def test_trap7_ignores_a_non_productive_attachment():
    assert F.stem_schwa_contradiction(
        u"व्यवसायकखग", "b y a b s a: y a k a kh a g a",
        {u"व्यवसाय": "b y a b a s a: y a"}) is None


def test_trap7_accepts_a_list_valued_root_map():
    """The tatsama path stores approved-host readings as token LISTS."""
    roots = {u"व्यवसाय": ["b", "y", "a", "b", "a", "s", "a:", "y", "a"]}
    hit = F.stem_schwa_contradiction(
        u"व्यवसायसहित", "b y a b s a: y a s a h i t", roots)
    assert hit is not None and hit[0] == u"व्यवसाय"


def test_trap7_matra_alignment_does_not_read_a_replacement_as_a_loss():
    """A matra-initial attachment REPLACES the root's final inherent /a/, so the
    aligned region is one token shorter -- that must NOT count as a lost schwa."""
    roots = {u"क्षेत्र": "ch y e t r a"}
    assert F.stem_schwa_contradiction(
        u"क्षेत्रीय", "ch y e t r i y a", roots) is None
