# -*- coding: utf-8 -*-
"""
tests/test_schwa_retention_fix.py
================================================================
Regression guard for native-validated final-schwa RETENTION fixes
(2026-08-07). These were the only 4 genuine errors found when the
current engine was run over all of D:\\Test (39,797 tokens, 0 automated
FAIL). The user (native speaker) overrode the stale golden corpus for
these participle / honorific-negative forms:

  * -एर participles written with the INDEPENDENT vowel ए (e.g. गहिरिएर,
    गाँसिएर) must RETAIN the final schwa (C2). The old code only caught
    the matra form के+र (e.g. गरेर) and deleted these.
  * Honorific negatives (दिनु|हुनु|सक्नु|गर्नु ...) + भएन must RETAIN the
    final schwa (C2b). The old verb_final_live stem-length guard wrongly
    rejected the compound (stem "दिनुभ" >=5 cps, no virama) -> C6 DELETE.

Rule-first: both fixed by widening the existing C2 participle condition
(u5_reference.py) and adding an unambiguous भएन honorific detection in
normalize.verb_final_live (which feeds BOTH u5 and ground_truth, keeping
the U5/GT invariant in agreement). No lexicon entries needed.

These assertions pin the corrected behaviour so it can never silently
regress.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from nspc.core import lexicon as _lex


def _probe(word):
    toks, _tags, branch, retain, _src = _lex.default().process(word)
    return toks, " ".join(toks), branch, retain


# Raw inventory vowel tokens (the retained final schwa is one of these; the
# TO_IPA layer later renders it as ə). A retained word's LAST token is a vowel;
# a deleted word's last token is a consonant (coda).
_VOWEL_TOKENS = set("a i u e o ə i: u: e: o: a: ã: ã ə~ i~ u~".split())


def _ends_in_vowel(toks):
    return bool(toks) and toks[-1] in _VOWEL_TOKENS


def test_er_participle_independent_vowel_retains():
    # independent-vowel ए + र participles must RETAIN (C2)
    for w in ["गहिरिएर", "गाँसिएर"]:
        toks, phones, branch, retain = _probe(w)
        assert retain is True, "%s should retain final schwa (got %r)" % (w, phones)
        assert branch == "C2", "%s should be C2 participle (got %s)" % (w, branch)
        assert _ends_in_vowel(toks), \
            "%s should end in a retained vowel (got %r)" % (w, phones)


def test_honorific_negative_retains():
    # honorific negatives must RETAIN (C2b)
    for w in ["दिनुभएन", "हुनुभएन", "गर्नुभएन", "सक्नुभएन"]:
        toks, phones, branch, retain = _probe(w)
        assert retain is True, "%s should retain final schwa (got %r)" % (w, phones)
        assert branch == "C2b", "%s should be C2b (got %s)" % (w, branch)
        assert _ends_in_vowel(toks), \
            "%s should end in a retained vowel (got %r)" % (w, phones)


def test_plain_native_nouns_still_delete():
    # Regression guard: ordinary native nouns must still DELETE (C6 default).
    # (तर excluded 2026-08-09: it is a conjunction 'but' that RETAINS /tara/ —
    # the frequent reading — so it no longer belongs in the plain-delete list.
    # गर excluded 2026-08-09: it is a VERB ("do!"), not a noun — the bare form
    # defaults to the middle-polite imperative /gara/ per the register
    # principle 2026-08-09.)
    for w in ["बस", "काम", "घर", "दिन", "हात", "मुटु", "कर"]:
        toks, phones, branch, retain = _probe(w)
        assert retain is False, "%s should delete final schwa (got %r)" % (w, phones)


def test_loan_r_final_still_delete():
    # Loan/Sanskrit words ending in र keep the final consonant as a coda
    # (the /ər/ heard is the penultimate consonant's schwa + र, not a
    # separate final vowel) -> still DELETE. No false retention.
    for w in ["कम्प्युटर", "टिचर", "पेपर", "डलर", "सेयर", "प्रकार", "आकार", "विचार"]:
        toks, phones, branch, retain = _probe(w)
        assert retain is False, "%s should delete final schwa (got %r)" % (w, phones)


def test_user_mandated_particles_retain():
    # Per user mandate (native authority): आज / अब / तब / जब retain.
    for w in ["आज", "अब", "तब", "जब"]:
        toks, phones, branch, retain = _probe(w)
        assert retain is True, "%s should retain final schwa (got %r)" % (w, phones)
        assert _ends_in_vowel(toks), \
            "%s should end in a retained vowel (got %r)" % (w, phones)
