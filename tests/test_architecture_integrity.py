# -*- coding: utf-8 -*-
"""
tests/test_architecture_integrity.py
=====================================================================
Phase 6 — ARCHITECTURE INTEGRITY TESTS (audit suite).

Tests the CURRENT engine. Two kinds of tests live here:

  PIN tests      : assert today's actual behavior, including documented
                   defects, so any silent change is noticed.
  DESIRED tests  : marked xfail(strict=False); express the architectural
                   invariant we want but production does not yet satisfy.

Requirement map:
  1  GOLD_DERIVED bypass          test_no_gold_derived_mode_bypasses_overrides
  2  SCHWA_ONLY scope             test_schwa_only_scope_counts_pinned /
                                  test_schwa_only_scope_clean (xfail)
  3  Lexicon branch visibility    test_provenance_fields_always_exposed
  4  False morphology boundaries  test_false_boundaries_* (+ xfail tags)
  5  पति taxonomy                 test_pati_phone_outputs_frozen,
                                  test_pati_postposition_tag_pin (+xfail)
  6  प्रति routing                test_prati_routing_inconsistency_pins,
                                  test_prati_single_mechanism (xfail)
  7  Relational composition       test_relational_dead_stays_dead / live
  8  Whole-word override vs rules test_yas_lex_vs_rule_divergence_pin
  9  Registry consistency         test_registry_contradictions_pinned
  10 Evaluation integrity          test_gold_derived_credit_not_rule_evidence
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _here)
sys.path.insert(0, os.path.join(_here, ".."))
sys.path.insert(0, os.path.join(_here, "..", "tools"))

import pytest
from nspc import phonemize_word
from nspc.core import lexicon as _lexmod
from nspc.core import normalize as _nz
from nspc.core import rules as _rules

LEXICON_PATH = os.path.join(_here, "..", "nspc", "data", "verified_lexicon.tsv")


def phones(word):
    return " ".join(phonemize_word(word)["tokens"])


def toks(word):
    return phonemize_word(word)["tokens"]


def meta(word):
    r = phonemize_word(word)
    return r


# ------------------------------------------------------------------
# helpers shared by data-level integrity tests
# ------------------------------------------------------------------

def load_verified_rows():
    rows = []
    with open(LEXICON_PATH, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 11:
                continue
            rows.append({
                "word": parts[0], "verified_phones": parts[1],
                "exception_type": parts[3], "retain": parts[7],
                "entry_kind": parts[8].strip(),
                "scope": parts[9].strip(), "psrc": parts[10].strip(),
            })
    return rows


def rule_tokens(word):
    s = _nz.canonicalize(word)
    tags = _nz.auto_tag(s)
    tokens, _steps = _rules.segment(s, tags)
    return tokens


# ------------------------------------------------------------------
# 1. GOLD_DERIVED bypass
# ------------------------------------------------------------------

def test_no_gold_derived_mode_bypasses_overrides():
    """NO_GOLD_DERIVED mode must route GOLD_DERIVED TOKEN_OVERRIDE words
    through the rule pipeline (source == 'rule'), proving the override no
    longer short-circuits evaluation."""
    from evaluate_gold_leakage import LeakageAwareLexicon

    gold_words = [r["word"] for r in load_verified_rows()
                  if r["entry_kind"] == "TOKEN_OVERRIDE"
                  and r["psrc"] == "GOLD_DERIVED"][:5]
    assert gold_words, "no GOLD_DERIVED TOKEN_OVERRIDE rows found"

    normal = LeakageAwareLexicon(mode="NORMAL")
    clean = LeakageAwareLexicon(mode="NO_GOLD_DERIVED")

    bypassed = 0
    for w in gold_words:
        _, _, _, _, src_n = normal.process(w)
        _, _, _, _, src_c = clean.process(w)
        assert src_n == "lexicon", f"{w}: NORMAL should use LEX"
        if src_c == "rule":
            bypassed += 1
    # Every listed GOLD_DERIVED word must be bypassed in clean mode.
    assert bypassed == len(gold_words), (
        f"NO_GOLD_DERIVED bypass failed for {len(gold_words)-bypassed} words")


# ------------------------------------------------------------------
# 2. SCHWA_ONLY scope integrity (data-level)
# ------------------------------------------------------------------

def test_schwa_only_scope_counts_pinned():
    """PIN (post-promotion, alignment-based detector — supersedes the legacy
    positional '74 violations' figure, which was largely a length-shift
    artifact; see docs/SCHWA_ONLY_RESCOPE_2026-08-25.md record correction).

    Population: TOKEN_OVERRIDE ∧ exception_type=SCHWA_EXCEPTION.
    After the 2026-08-25 promotion metadata cleanup:
      - सक्षमता retired to TAG_EXCEPTION (harmful override),
      - यस / हिँड्न / संभावना retyped LEXICAL_PRONUNCIATION,
      => population 133.
    2026-09-03 visarga-rule closure (native ruling, Tatsama तः/शः/नः/यः
    retain): क्रमशः and पुनः overrides REMOVED — both pass on the rule path
    (C6 retain) — => population 131.
    2026-09-03 जस्तो cluster-rule closure (native ruling): the चीनजस्तो
    override REMOVED — the rule path produces the cluster form — =>
    population 130. Same session, weekday ruling: बुधबार override REMOVED
    (budhabar = rule output, NO_DELTA) — => population 129.
    2026-09-03 loan-suffix gate fix: बसपार्क RETYPED SCHWA_EXCEPTION ->
    LOANWORD_PRONUNCIATION (English bus+park loan compound; the foreign
    tag enables the R7 conjunct-final join drop, बसपार्कमा = baspa:rkma:)
    — => population 128.
    2026-09-04 F1 loan review: 15 English loans (अर्डर, केन, बेष्ट, फष्ट,
    चार्म, छेतेन, अगष्ट, एक्सपर्ट, पडकास्ट, डिपसिक, अनटेस्ट, ग्रिजमन,
    मुभमेन्ट, नर्दन, ओभरहेड) RETYPED LOANWORD_PRONUNCIATION (foreign tag
    + _LOAN_CLUSTERS extensions make the rule path produce the donor
    forms) — => population 113.
    2026-09-07 L1 loan review: एनपीसर्ट RETYPED LOANWORD_PRONUNCIATION
    (foreign tag + (न,प) loan cluster; the rule path gives en-pi:sarT)
    — => population 112.
    Of these, exactly 5 carry true segmental residue and stay on the
    historical full-override path (एनटिए, चेतावनि, वेष्ट, सम्भावना,
    सिलवालजी); the remaining 107 compile into anchored schwa operations.
    2026-09-13 V8 व-cascade (user-approved): वेष्ट (init loan→w), सम्भावना
    (-ावना family→w), and सिलवालजी (medial lexicon→w) now derive on the
    RULE path, so their schwa residue anchors as scoped ops —
    non-representable population => 2 (एनटिए, चेतावनि: the latter's व→w
    is a substitution, not rule-derivable; its row keeps supplying w).
    2026-09-15 owner ruling (Gold correct): the stale SCHWA_EXCEPTION rows
    परिणामतः and राजपक्ष were RETIRED (the rule path already yields the Gold),
    so the population is 107 (was 109). Non-representable set unchanged.
    2026-09-28 artifact purge (owner authorization: upstream normalization &
    lexicon purge): the DEAD row फुङलिङ। was removed. It was a danda-glued
    token, so `lexicon.lookup()` (which canonicalises the query) could never
    match it and clean corpus text can never produce it — pure noise. The
    legitimate फुङलिङ row survives, but it is LEXICAL_PRONUNCIATION and was
    never in this population. => population is 125 (was 126). L1 (Gold
    3566/3566) and L3 (segment snapshot) are unchanged by the removal."""
    from nspc.core import schwa_scope as _ss

    rows = [r for r in load_verified_rows()
            if r["entry_kind"] == "TOKEN_OVERRIDE"
            and r["psrc"] in ("NATIVE", "GOLD_DERIVED")
            and r["exception_type"] == "SCHWA_EXCEPTION"]
    assert len(rows) == 126, (
        "SCHWA_ONLY population changed: %d. 125 -> 126 is the deliberate "
        "2026-10-27 pin सिग्नल्स (host-internal schwa kept in the plural, "
        "derived from Gold 956 सिग्नल = s i g n a l). Any OTHER move is a "
        "regression." % len(rows))
    non_repr = []
    for r in rows:
        stored = r["verified_phones"].split()
        if _ss.build_scoped_ops_for(r["word"], stored) is None:
            non_repr.append(r["word"])
    # 2026-10-05 (owner ruling: ओसीए/आईपीएल/एनटिए read letter-by-letter): the
    # R7.5 glide no longer fires inside a letter acronym, so the एनटिए row's
    # stored phones (e n T i e) are now reproducible by the RULE path and its
    # scoped ops build cleanly — it is no longer UNMAPPABLE. चेतावनि remains
    # (legacy-w vs Gold-b व convention).
    assert sorted(non_repr) == ["चेतावनि"], non_repr


@pytest.mark.xfail(reason="5 segmental-residue entries remain on the "
                          "full-override path pending native review of the "
                          "legacy-w vs Gold-b व-convention",
                   strict=False)
def test_schwa_only_scope_clean():
    """DESIRED: every SCHWA_EXCEPTION entry compiles into pure anchored
    schwa operations (zero segmental residue)."""
    from nspc.core import schwa_scope as _ss

    rows = [r for r in load_verified_rows()
            if r["entry_kind"] == "TOKEN_OVERRIDE"
            and r["psrc"] in ("NATIVE", "GOLD_DERIVED")
            and r["exception_type"] == "SCHWA_EXCEPTION"]
    bad = [r["word"] for r in rows
           if _ss.build_scoped_ops_for(r["word"],
                                       r["verified_phones"].split()) is None]
    assert not bad, f"{len(bad)} entries require segmental behavior: {bad}"


# ------------------------------------------------------------------
# 3. Lexicon branch visibility
# ------------------------------------------------------------------

def test_provenance_fields_always_exposed():
    """Every result must expose whether correctness came from LEX or RULE."""
    for w in ["ग्रसित", "यस", "दलपति", "नेपाल", "संसदप्रति"]:
        r = phonemize_word(w)
        assert "source" in r and "branch" in r, f"{w}: missing provenance"
    assert meta("ग्रसित")["source"] == "lexicon"
    # scoped since the 2026-08-25 SCHWA_ONLY promotion
    assert meta("ग्रसित")["branch"] == "LEX-SCHWA"
    assert meta("दलपति")["source"] == "rule"
    assert meta("यस")["branch"] == "LEX"


# ------------------------------------------------------------------
# 4. False morphology boundaries
# ------------------------------------------------------------------

def test_grasit_not_gra_sit_phones():
    """ग्रसित must not be segmented ग्र + सित at phone level."""
    assert phones("ग्रसित") == "g r a s i t"


def test_nasika_phones_independent_of_ka_ending():
    """नासिका must keep medial schwa policy regardless of का ending."""
    assert phones("नासिका") == "n a: s i k a:"


def test_rashtrapati_not_rashtra_postpositional_phrase_phones():
    """राष्ट्रपति phones must remain the compound reading."""
    assert phones("राष्ट्रपति") == "r a: s T r a p a t i"


def test_false_boundary_tags_absent():
    """PROMOTED ownership layer: ग्रसित←सित and नासिका←का coincidences are
    classified 'none'/'blocked' — they own NO morphology. (The legacy
    `post` flag is intentionally byte-stable because u5 consumes it.)"""
    assert meta("ग्रसित")["tags"]["morph_boundary"] == "none"
    assert meta("नासिका")["tags"]["morph_boundary"] == "blocked"


def test_false_boundary_tags_promoted_absent():
    """PROMOTED pin: audited false coincidences own no morphology."""
    assert meta("ग्रसित")["tags"]["morph_boundary"] == "none"
    assert meta("नासिका")["tags"]["morph_boundary"] == "blocked"


# ------------------------------------------------------------------
# 5. पति taxonomy
# ------------------------------------------------------------------

def test_pati_phone_outputs_frozen():
    """पति compound outputs are CORRECT today (Phase 4: phone impact 0).
    Any future taxonomy fix must NOT alter these."""
    assert phones("दलपति") == "d a l p a t i"
    assert phones("सभापति") == "s a bh a: p a t i"
    assert phones("सम्पति") == "s a m p a t i"
    assert phones("राष्ट्रपति") == "r a: s T r a p a t i"


def test_pati_postposition_tag_pin():
    """PIN (post 2026-08-25 taxonomy cleanup): पति is NO LONGER classified
    as a productive postposition; compound phones are byte-identical."""
    assert meta("पति")["tags"]["post"] is False
    assert meta("दलपति")["tags"]["post"] is False


def test_pati_compound_phones_and_tag_after_cleanup():
    """पति taxonomy fix: postposition tag removed, phones unchanged,
    compound classification retained via _COMPOUND_SUFFIXES."""
    assert "पति" in getattr(_rules, "_COMPOUND_SUFFIXES", set())
    assert "पति" not in {k for k, v in _rules._SUFFIX_BEHAVIORS.items()
                         if v.get("type") == "postposition"}
    assert "पति" not in _rules._MORPH_POSTPOSITIONS
    for w, ph in [("दलपति", "d a l p a t i"),
                  ("सभापति", "s a bh a: p a t i"),
                  ("सम्पति", "s a m p a t i"),
                  ("राष्ट्रपति", "r a: s T r a p a t i"),
                  ("पशुपति", "p a s u p a t i"),
                  ("गणपति", "g a N p a t i")]:
        r = meta(w)
        assert r["phones"] == ph, f"{w}: {r['phones']} != {ph}"
        assert r["tags"]["post"] is False, w


# ------------------------------------------------------------------
# 6. प्रति routing diagnostics
# ------------------------------------------------------------------

def test_prati_routing_inconsistency_pins():
    """PROMOTED (2026-08-25): प्रति has ONE gated relational admission.
    Host-state preservation holds for every owner:
    - संसदप्रति/सरकारप्रति via the gated splitter inside segment();
    - /w/-stem hosts (परिवारप्रति) via the pre-existing MORPH composition,
      which yields the SAME host-preservation invariant.
    The old C6-vs-MORPH output lottery (epenthetic 'a' vs clean join) is gone."""
    for w, h in [("संसदप्रति", "संसद"), ("सरकारप्रति", "सरकार"),
                 ("परिवारप्रति", "परिवार"), ("जनताप्रति", "जनता")]:
        ht = toks(h)
        ct = toks(w)
        assert ct[:len(ht)] == ht, f"{w}: host altered"
        assert ct[len(ht):] == ["p", "r", "a", "t", "i"], f"{w}: tail wrong"
        r = meta(w)
        if w != "परिवारप्रति":   # /w/-stem MORPH path predates and pre-empts
            assert r["tags"].get("relational") is True, w
        if "post" in r["tags"]:  # MORPH path returns a minimal tag dict
            assert r["tags"]["post"] is False, w
    contrast = phones("संसदको")
    assert contrast == "s a m s a d k o"          # legacy को join unchanged (m: 2026-09-11)


def test_prati_preserves_host_state_single_mechanism():
    """PROMOTED: X+प्रति == standalone host phones + [p r a t i] exactly
    (gated relational admission; /w/-stem hosts reach the same result via
    the pre-existing MORPH composition)."""
    PRATI_T = ["p", "r", "a", "t", "i"]
    for w, h in [("संसदप्रति", "संसद"), ("सरकारप्रति", "सरकार"),
                 ("परिवारप्रति", "परिवार"), ("नेपालप्रति", "नेपाल"),
                 ("मप्रति", "म"), ("स्वास्थ्यप्रति", "स्वास्थ्य")]:
        expected = toks(h) + PRATI_T
        got = toks(w)
        assert got == expected, f"{w}: {got} != {expected}"


# ------------------------------------------------------------------
# 7. Relational composition (existing postpositions)
# ------------------------------------------------------------------

def test_relational_dead_host_stays_dead():
    """Dead standalone host remains dead under known-postposition join."""
    assert toks("नेपाल")[-1] == "l"                    # dead final
    assert phones("नेपालको") == "n e p a: l k o"       # no resurrection
    assert phones("संसदको") == "s a m s a d k o"


def test_relational_live_host_stays_live():
    """Live standalone host keeps its peak under join."""
    assert toks("म") == ["m", "a"]
    assert phones("मलाई") == "m a l a: i"
    # liquid peak retention
    assert phones("घरलाई") == "gh a r l a: i"


# ------------------------------------------------------------------
# 8. Whole-word override composition
# ------------------------------------------------------------------

def test_yas_embedded_preserves_override_identity():
    """PIN (native ruling 2026-09-01, यस-family; phones re-ruled 2026-09-14):
    यस is a ruled propagation host — embedded forms preserve the
    overridden host's segmental identity (यसलाई begins y a s ...).
    Standalone/embedded identity mismatch is RESOLVED, not pinned, per
    the user ruling that reversed the old STANDALONE_ONLY negative
    control.

    2026-09-14 (owner ruling, PHASE2C): the host's phones were corrected
    y u s -> y a s ("yas is the correct form"). The y u s value had NO
    Gold support anywhere (0 of 3568 rows) and contradicted all 16
    Gold यस-family rows plus the whole त्यस/जस/कस paradigm, which are
    uniformly -a s-. The propagation contract itself is unchanged."""
    standalone = toks("यस")
    embedded = toks("यसलाई")
    assert standalone == ["y", "a", "s"]
    assert meta("यस")["source"] == "lexicon"
    assert meta("यसलाई")["source"] in ("morph", "rule")
    assert embedded[:len(standalone)] == standalone


def test_yas_postposition_host_schwa_deleted():
    """PIN (native ruling 2026-09-01; phones re-ruled 2026-09-14): यस host
    schwa DELETES before postpositions after RETAIN_FINAL removal —
    यसको = y a s k o with the ruled host identity (never y a s a k o),
    consistent with त्यसको/उसको and Gold's त्यसमाथि pattern."""
    assert toks("यसको") == ["y", "a", "s", "k", "o"]
    assert toks("त्यसको") == ["t", "y", "a", "s", "k", "o"]
    assert toks("उसको") == ["u", "s", "k", "o"]


def test_spelling_variant_bina_unified():
    """PIN (native ruling 2026-09-03, routing-gap fix): विना is a free
    spelling variant of बिना ("without") — same word, same join behavior.
    Host-state preservation in both spellings: रामविना == रामबिना ==
    ra:m-bina: (dead host drops schwa). Corpus names सविना/रविना/रुविना
    are stable single-consonant hosts and keep their inherent vowel."""
    assert toks("रामविना") == toks("रामबिना") == [
        "r", "a:", "m", "b", "i", "n", "a:"]
    assert toks("घरविना") == toks("घरबिना") == [
        "gh", "a", "r", "b", "i", "n", "a:"]
    assert toks("सविना") == ["s", "a", "b", "i", "n", "a:"]
    assert toks("रुविना") == ["r", "u", "b", "i", "n", "a:"]


def test_spelling_variant_anurup_unified():
    """PIN (native ruling 2026-09-03, routing-gap fix): अनुरुप (short u) is
    a free spelling variant of अनुरूप ("in accordance with") — same
    relational element. Both split the host off for independent processing,
    so plural chains behave identically: नियमहरूअनुरुप ==
    नियमहरूअनुरूप structure (niyam-haru + anurup), with only the inherent
    u/u: vowel difference of the spelling itself."""
    assert toks("नियमहरूअनुरुप")[:7] == toks("नियमहरूअनुरूप")[:7] == [
        "n", "i", "y", "a", "m", "h", "a", "r", "u"][:7]
    # host-final म closes in BOTH spellings (no spurious resurrection:
    # never n i y a m a h r u:)
    assert toks("नियमहरूअनुरुप")[:5] == ["n", "i", "y", "a", "m"]
    assert toks("नियमहरूअनुरुप")[5] == "h"
    assert toks("रामहरूअनुरुप")[:4] == ["r", "a:", "m", "h"]


# ------------------------------------------------------------------
# 9. Registry consistency
# ------------------------------------------------------------------

def test_registry_contradictions_pinned():
    """PIN (post-पति-cleanup): the POSTPOS_SHADOWS_COMPOUND conflict is gone;
    पति now lives ONLY in _COMPOUND_SUFFIXES. प्रति keeps its routing gap
    (morph-postposition with no join behavior). The systemic gap set remains
    non-empty and is tracked in docs/MORPHOLOGY_OWNERSHIP_AUDIT_2026-08-25.md."""
    sb_post = {k for k, v in _rules._SUFFIX_BEHAVIORS.items()
               if v.get("type") == "postposition"}
    comp = getattr(_rules, "_COMPOUND_SUFFIXES", set())
    morph_post = getattr(_rules, "_MORPH_POSTPOSITIONS", frozenset())
    noun_mark = getattr(_rules, "_NOUN_MARKING_SUFFIXES", tuple())

    assert "पति" not in sb_post and "पति" not in morph_post
    assert "पति" in comp
    assert "प्रति" in morph_post
    assert "प्रति" in noun_mark
    assert "प्रति" not in _rules._SUFFIX_BEHAVIORS

    # systemic gap: several _MORPH_POSTPOSITIONS lack join behavior entries
    gap = {p for p in morph_post if p not in _rules._SUFFIX_BEHAVIORS}
    assert gap, "expected routing-gap set to be non-empty"


# ------------------------------------------------------------------
# 10. Evaluation integrity
# ------------------------------------------------------------------

def test_gold_derived_credit_not_rule_evidence():
    """A word whose Gold match comes from a GOLD_DERIVED override must FAIL
    without it. NORMAL-mode success on such words is not evidence that the
    corresponding rule works.

    2026-09-04 F1 loan review: rule fixes now make several formerly
    Gold-dependent words rule-correct (अर्डर family), so the fixture
    must be selected by the REAL NO_GOLD_DERIVED engine output, not the
    tag-less rule_tokens() approximation."""
    from evaluate_gold_leakage import LeakageAwareLexicon

    clean_pre = LeakageAwareLexicon(mode="NO_GOLD_DERIVED")
    candidate = None
    for r in load_verified_rows():
        if (r["entry_kind"] == "TOKEN_OVERRIDE" and r["psrc"] == "GOLD_DERIVED"):
            tc = " ".join(clean_pre.process(r["word"])[0])
            if tc != r["verified_phones"]:
                candidate = r
                break
    assert candidate is not None, "no differing GOLD_DERIVED fixture found"

    w = candidate["word"]
    normal = LeakageAwareLexicon(mode="NORMAL")
    clean = LeakageAwareLexicon(mode="NO_GOLD_DERIVED")

    tn, _, _, _, _ = normal.process(w)
    tc, _, _, _, src_c = clean.process(w)

    assert list(tn) == candidate["verified_phones"].split()
    assert src_c == "rule"
    assert list(tc) != candidate["verified_phones"].split(), (
        f"{w}: rule already matches Gold; pick another leakage fixture")
