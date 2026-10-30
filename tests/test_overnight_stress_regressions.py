# -*- coding: utf-8 -*-
"""
tests/test_overnight_stress_regressions.py
==========================================
Regressions added from the overnight stress test (2026-08-11).

These lock behavior discovered by adversarial/mutation testing:

  * ट्व conjunct -> w (English "tw-" loanwords) — was emitting v (a real bug
    found by the व adversarial test). M1/M2/M3 mutation probes confirm the
    suite catches rule regressions.
  * foreign/loan व -> w via the rule path (NOT lexical override) — under-
    protected by the existing suite (a foreign->b mutant only broke 2 tests).
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import text as _text
from nspc.core import lexicon as _lex


def _ph(word):
    return _text.phonemize_word(word)["phones"]


def test_tw_conjunct_english_loans_w():
    """ट्व (ट+्+व) in English 'tw-' loanwords -> /w/: ट्विटर=Twitter,
    ट्वान्टी=twenty, ट्वीट=tweet, ट्वाइलाइट=twilight, ट्विन=twin."""
    cases = {
        "ट्विटर": "T w i T a r",
        "ट्वान्टी": "T w a: n T i",
        "ट्वीट": "T w i T",
        "ट्वाइलाइट": "T w a: i l a: i T",
        "ट्विट": "T w i T",
        "ट्विन": "T w i n",
        "ट्वान्टीट्वान्टी": "T w a: n T i T w a: n T i",
    }
    for w, want in cases.items():
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)


def test_dv_sanskrit_stays_w():
    """द्व (Sanskrit cluster) must emit /w/ — Gold-aligned per authoritative
    Gold उम्मेद्वार = d w a: r, consistent with all other consonant+व clusters.
    द्वन्द्व (conflict), द्वारा (via), द्विपक्षीय (bilateral)."""
    cases = {
        "द्वन्द्व": "d w a n d w a",
        "द्वारा": "d w a: r a:",
        "द्विपक्षीय": "d w i p a k ch y i y a",
    }
    for w, want in cases.items():
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)


def test_foreign_va_rule_driven_w():
    """foreign-tagged व -> /w/ (VA-LEXICON ARCHITECTURE 2026-09-09: the
    व-rule hierarchy is retired; every /w/ is declared per-word in the
    packaged lexicon). These four are lexicon-driven — the tokens must
    match the TOKEN_OVERRIDE rows exactly."""
    cases = {
        "वाटर": "w a: T a r",
        "रिवाज": "r i w a: j",
        "जिम्मेवार": "j i m m e w a: r",
        "वाइफ": "w a: i ph",
    }
    lx = _lex.default()
    for w, want in cases.items():
        ent = lx._entries.get(w) or {}
        assert ent.get("tokens"), \
            "%s should be LEXICON-driven (TOKEN_OVERRIDE row) under the va-lexicon architecture" % w
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)


def test_promoted_conjunct_families_w():
    """All promoted conjunct-व families -> w, plus the -वान्/-वाला suffixes."""
    cases = {
        "स्वतन्त्र": "s w a t a n t r a",
        "महत्व": "m a h a t w a",
        "समन्वय": "s a m a n w a y a",
        "क्विन्स": "k w i n s",
        "उज्ज्वल": "u j j w a l",
        "भगवान": "bh a g w a: n",
        "घरवाला": "gh a r w a: l a:",
        "दिवान": "d i w a: n",
    }
    for w, want in cases.items():
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)


def test_rv_stays_b():
    """र्व -> b (the first promoted rule) must not regress."""
    cases = {
        "पूर्व": "p u r b a",
        "निर्वाचन": "n i r b a: c a n",
        "सर्वोच्च": "s a r b o c c a",
    }
    for w, want in cases.items():
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)


def test_perso_arabic_position_aware():
    """The Perso-Arabic सवा/हवा/दिवा/रवा substring check must be POSITION-AWARE:
    a spurious match at a stem+suffix junction (विकास+वाला -> 'सवा') must NOT
    turn a native stem's initial व into /w/. Genuine Perso-Arabic words still
    get /w/."""
    native_stays_b = {
        "विकासवाला": "b i k a: s w a: l a:",
        "विश्वासवाला": "b i s w a: s w a: l a:",
            # परिवार reverted to /b/ (user ruling 2026-09-12); -वाला stays w
            "परिवारवाला": "p a r i b a: r w a: l a:",
    }
    for w, want in native_stays_b.items():
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)
    perso_stays_w = {
        "दिवान": "d i w a: n",
        "वकिल": "w a k i l",
        "वजन": "w a j a n",
        "दिवाकर": "d i w a: k a r",
        "सवाल": "s a w a: l",
    }
    for w, want in perso_stays_w.items():
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)


def test_vaan_suffix_w_and_foreign_w():
    """Direct regression protection for the -वान्->w rule and the foreign->w
    rule (both had WEAK mutation coverage — few tests failed when mutated)."""
    vaan_w = {
        "भगवान": "bh a g w a: n",
        "बलवान्": "b a l w a: n",
        "ऊर्जावान्": "u r j a: w a: n",
    }
    for w, want in vaan_w.items():
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)
    foreign_w = {
        "वाटर": "w a: T a r",
        "रिवाज": "r i w a: j",
        "जिम्मेवार": "j i m m e w a: r",
        "वाइफ": "w a: i ph",
        "पावर": "p a: w a r",
        "तलवार": "t a l w a: r",
    }
    for w, want in foreign_w.items():
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)
