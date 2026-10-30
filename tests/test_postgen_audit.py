# -*- coding: utf-8 -*-
"""Tests for tools/postgen_audit.py -- the post-generation self-audit layer.

Owner directive 2026-09-30 (TARGETED MICRO-CRAWL & AUTONOMOUS SELF-AUDIT).
The layer audits GENERATED phones against three phonetic realities:
  A  aspirated boundary (PASSIVE metric -- logged, NEVER quarantines; owner
     ruling 2026-09-30: लाख/लेख/वैशाख correctly drop the terminal schwa)
  B  hybrid compound leak (loan host + native suffix keeping a junction schwa)
  C  independent ई/इ boundary collapse
plus a secondary Damerau-Levenshtein-1 typo sweep against Gold.
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools import postgen_audit as P                        # noqa: E402


# ---------------------------------------------------------------------------
# registry
# ---------------------------------------------------------------------------

def test_suffix_set_is_the_engine_join_registry():
    from nspc.core import rules as R
    s = P.suffix_set()
    # सम्बन्धी was registered by the owner IPA review 2026-09-30
    assert u"सम्बन्धी" in s
    assert u"देखि" in s
    assert set(R._POSTPOSITIONS) <= set(s)
    assert set(R._COMPOUND_SUFFIXES) <= set(s)


# ---------------------------------------------------------------------------
# CHECK A -- aspirated boundary (PASSIVE metric, NOT a violation)
# ---------------------------------------------------------------------------

def test_check_a_reports_the_aspirated_shape():
    # मुख is short (2 consonant bases) and aspirated-final.  Check A still
    # REPORTS the shape, but it is a passive diagnostic, NOT a violation
    # (owner ruling 2026-09-30: लाख/लेख/वैशाख correctly drop the schwa).
    r = P.aspirated_boundary(u"मुखमा")
    assert r and "kh" in r


def test_check_a_is_passive_and_never_quarantines():
    # the shape is recorded in metrics, but there is NO verdict
    m = {}
    v, why = P.audit(u"मुखमा", metrics=m)
    assert v is None and why is None
    assert m.get("A")
    # with no metrics dict there is simply no record -- still no verdict
    assert P.audit(u"मुखमा") == (None, None)
    # लाखको / वैशाखमा / लेखको are standard Nepali, NOT violations
    for w in (u"लाखको", u"वैशाखमा", u"लेखको"):
        assert P.audit(w)[0] is None


def test_check_a_ignores_a_retaining_host():
    # साँझ / सुख ARE in _C5B_RETAIN -> the join retains the schwa -> clean
    assert P.aspirated_boundary(u"साँझदेखि") is None
    assert P.aspirated_boundary(u"सुखदेखि") is None


def test_check_a_ignores_non_aspirated_and_long_hosts():
    assert P.aspirated_boundary(u"घरदेखि") is None      # र is not aspirated
    assert P.aspirated_boundary(u"प्रमुखको") is None    # 4 consonant bases (long)


def test_check_a_needs_an_attested_host():
    # फ्लाई must NOT split into the bare fragment फ् + लाई; भ्वान is भ + वान
    assert P.aspirated_boundary(u"फ्लाई") is None
    assert P.aspirated_boundary(u"भ्वान") is None


# ---------------------------------------------------------------------------
# CHECK B -- hybrid compound leak
# ---------------------------------------------------------------------------

def test_check_b_fires_on_a_loan_junction_schwa():
    host, suf = u"म्यानपावर", u"को"
    leak = P.phones_of(host) + ["a"] + P.phones_of(suf)
    r = P.hybrid_compound_leak(host + suf, leak)
    assert r and "junction schwa" in r
    # the corrected (schwa-dropped) reading must NOT fire
    assert P.hybrid_compound_leak(
        host + suf, P.phones_of(host) + P.phones_of(suf)) is None


def test_check_b_clean_on_the_fixed_sambandhi_join():
    # the owner IPA review 2026-09-30 fixed X + सम्बन्धी
    for w in (u"सर्भेयरसम्बन्धी", u"उद्योगसम्बन्धी", u"राजनीतिकसम्बन्धी"):
        assert P.hybrid_compound_leak(w) is None


# ---------------------------------------------------------------------------
# CHECK C -- ई/इ consistency
# ---------------------------------------------------------------------------

def test_check_c_clean_on_the_restored_ii_forms():
    for w in (u"भई", u"नभई", u"गई", u"भइरहेको", u"गइरहेको"):
        assert P.ee_consistency(w) is None


def test_check_c_fires_on_a_collapsed_boundary():
    assert P.ee_consistency(u"भई", ["b", "h", "i"]) is not None


def test_check_c_skips_acronym_letter_names():
    # एसएमई (SME) is a letter-name sequence, not a native derivation
    assert P.ee_consistency(u"एसएमई") is None
    assert P.ee_consistency(u"एपीएफ") is None


def test_check_c_accepts_nasalised_or_long_i():
    # भइँदैन -> bh a i~ d ai n a: the retained /a/ IS present, but the following
    # token is the NASALISED i~ (not plain i).  The literal bigram test used to
    # miss it -> false positive (found 2026-09-30, loop cycle-1 sweep).
    assert P.ee_consistency(u"भइँदैन",
                            ["bh", "a", "i~", "d", "ai", "n", "a"]) is None
    # and the length diacritic must not defeat it either
    assert P.ee_consistency(u"भई", ["bh", "a", "i:"]) is None
    # while a genuine collapse still fires
    assert P.ee_consistency(u"भई", ["bh", "i"]) is not None


def test_check_c_skips_a_curated_loan_junction():
    # Owner ruling 2026-10-02 (REVERSING the 08:45 pin): the correct reading of
    # सबइन्जिनियर is `s a b i n j i n i y a r` -- सब (English "sub") drops its
    # final schwa before the independent इ.  Check-C is a NATIVE derivation rule
    # (भई -> bh a i); a loan junction is not a native derivation, so firing on
    # it is a FALSE POSITIVE.  The exemption is CURATED, not inferred -- a
    # systemic loan-junction rule was declined (native-phonology regression
    # risk).  See postgen_audit._LOAN_JUNCTION_PREFIXES.
    assert P.ee_consistency(u"सबइन्जिनियर") is None
    assert P.ee_consistency(
        u"सबइन्जिनियर",
        ["s", "a", "b", "i", "n", "j", "i", "n", "i", "y", "a", "r"]) is None


def test_check_c_exemption_is_scoped_not_a_blanket_silence():
    # GUARD 1: a genuine NATIVE collapse must still fire (the exemption did not
    # silence the check itself).
    assert P.ee_consistency(u"भई", ["bh", "i"]) is not None
    # GUARD 2: the exemption is POSITION-ANCHORED -- an independent vowel that
    # is NOT at the curated prefix's edge is still audited.
    assert P.ee_consistency(
        u"कसबइ", ["k", "a", "s", "a", "b", "i"]) is not None
    # GUARD 3: a different loan-looking prefix is NOT exempt until curated.
    assert P.ee_consistency(
        u"ननइ", ["n", "a", "n", "i"]) is not None


def test_check_c_skips_the_west_loan_junction():
    # OWNER RULING 2026-10-03: वेस्ट (English "west") is a direct loan prefix
    # acting identically to सब.  वेस्टइन्डिज = वेस्ट + इन्डिज -- the ट's
    # inherent /a/ drops at the loan junction, so Check-C must not fire.  These
    # are the exact four forms the 16:20 sweep flagged as false positives.
    for w in (u"वेस्टइन्डिज", u"वेस्टइन्डिजले", u"वेस्टइन्डिजका",
              u"वेस्टइन्डिजमाथि", u"वेस्टइन्डिजविरुद्धको"):
        assert P.ee_consistency(w) is None, w


def test_west_exemption_is_scoped_not_a_blanket_silence():
    # GUARD 1: a genuine NATIVE collapse still fires.
    assert P.ee_consistency(u"भई", ["bh", "i"]) is not None
    # GUARD 2: POSITION-ANCHORED -- वेस्ट that is NOT at the junction (the
    # independent इ sits elsewhere) is still audited.
    assert P.ee_consistency(
        u"कवेस्टइ", ["k", "a", "w", "e", "s", "T", "i"]) is not None
    # GUARD 3: the prefix set is exactly the curated list -- it must not
    # silently widen into "every loan-looking prefix".
    assert P._LOAN_JUNCTION_PREFIXES == frozenset({u"सब", u"वेस्ट"})


def test_check_c_exempts_a_curated_loan_second_element():
    """Owner ruling 2026-10-02 (X-इन्जिनियर family).  इन्जिनियर is a curated
    English-loan compound SECOND ELEMENT, so the host-final /a/ legitimately
    drops at the junction (सिभिलइन्जिनियर = civil engineer).  Check-C is a
    NATIVE derivation rule and must not fire there."""
    for w in (u"सिभिलइन्जिनियर", u"हेडइन्जिनियर", u"सेनियरइन्जिनियर",
              u"सबइन्जिनियरमा"):
        assert P.ee_consistency(w) is None, w


def test_loan_second_element_exemption_is_scoped_not_a_blanket_silence():
    # GUARD 1: a genuine NATIVE collapse still fires.
    assert P.ee_consistency(u"भई", ["bh", "i"]) is not None
    # GUARD 2: a word that merely STARTS with the same letters but is NOT the
    # curated element (सिभिलइन ≠ सिभिल+इन्जिनियर) is still audited.
    assert P.ee_consistency(
        u"सिभिलइन", ["s", "i", "bh", "i", "l", "i", "n"]) is not None
    # GUARD 3: the exemption set is exactly the curated list -- it must not
    # silently become "every compound suffix" (that would silence Check-C on
    # the whole native lexicon).
    assert P._LOAN_JUNCTION_SUFFIXES == frozenset({u"इन्जिनियर"})
    # GUARD 4: and it is the SAME set the engine uses to produce the drop.
    from nspc.core.rules import _LOAN_COMPOUND_ELEMENTS
    assert P._LOAN_JUNCTION_SUFFIXES == _LOAN_COMPOUND_ELEMENTS
    from nspc.core.rules import _COMPOUND_SUFFIXES
    assert _LOAN_COMPOUND_ELEMENTS <= _COMPOUND_SUFFIXES


# ---------------------------------------------------------------------------
# SECONDARY TYPO SWEEP
# ---------------------------------------------------------------------------

def test_typo_sweep_catches_a_real_typo():
    gold = P.load_gold()
    t = P.typo_sweep(u"कर्यकारी", gold)
    assert t and t[0] == u"कार्यकारी"


def test_typo_sweep_rejects_the_false_positives():
    gold = P.load_gold()
    assert P.typo_sweep(u"तबुक", gold) is None       # initial insertion, real stem
    assert P.typo_sweep(u"सरकारी", gold) is None     # final matra = inflection
    assert P.typo_sweep(u"घरदेखि", gold) is None     # Gold word + postposition


def test_lev1_substitution_needs_same_char_class():
    assert P._lev1(u"तबुक", u"ईबुक") is False       # त(C) <-> ई(V)
    assert P._lev1(u"इन्जिरियरिङ", u"इन्जिनियरिङ") is True   # र <-> न


def test_lev1_indel_must_be_medial():
    assert P._lev1(u"तबुक", u"बुक") is False        # initial insertion
    assert P._lev1(u"कर्यकारी", u"कार्यकारी") is True   # medial deletion


# ---------------------------------------------------------------------------
# WIRING -- drive the real CLI end to end
# ---------------------------------------------------------------------------

def test_cli_chain_wires_quarantine_discard_and_clean(tmp_path):
    batch = tmp_path / "batch.tsv"
    batch.write_text(
        "Word\tGenerated_Phones\tFlag_Reason_Category\n"
        + u"मुखमा\tm u kh m a:\tConsonant_Crush\n"
        + u"कर्यकारी\tk a r y a k a: r i\tUNHANDLED_LOAN\n"
        + u"म्यानपावरको\tm y a: n p a: b a r k o\tGold_Pattern_Mismatch\n",
        encoding="utf-8")
    quar = tmp_path / "q.tsv"
    disc = tmp_path / "d.tsv"
    clean = tmp_path / "c.tsv"
    r = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "postgen_audit.py"),
         "--batch", str(batch), "--quarantine", str(quar),
         "--discards", str(disc), "--clean", str(clean)],
        cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    q = io.open(quar, encoding="utf-8").read()
    d = io.open(disc, encoding="utf-8").read()
    c = io.open(clean, encoding="utf-8").read()
    assert u"मुखमा" not in q and u"मुखमा" in c    # CLEAN: check A is passive
    assert u"कर्यकारी" in d and u"कर्यकारी" not in c    # typo discarded
    assert u"म्यानपावरको" in c                          # pristine
