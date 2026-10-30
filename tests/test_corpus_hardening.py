# -*- coding: utf-8 -*-
"""
tests/test_corpus_hardening.py
==============================
Corpus-audit hardening (native ruling 2026-09-19):

  Category E — fused-postposition host drops: a production-dead-final host
  (lexicon TOKEN_OVERRIDE) or a rule-detected loan closes before an attached
  postposition (ऐनको -> ai n k o).

  Category A — near-copy/exact reduplication symmetry: only the first copy's
  final coda closes; a spurious second-half suffix decomposition is suppressed
  (कताकता -> k a t a: k a t a:), while the coda join is retained
  (फरकफरक -> ph a r a k ph a r a k, Gold).
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core.rules import g2p  # noqa: E402

POSTPOSITION_DROP = {
    "ऐनको": "ai n k o",
    "अवलोकनबाट": "a w a l o k a n b a: T a",
    "एक्सचेन्जको": "e k s a c e n j k o",
    "ब्रान्डलाई": "b r a: n D l a: i",
    "पुनरावलोकनको": "p u n a r a: b a l o k a n k o",
    "फिजिक्सको": "ph i j i k s k o",
    "नेपालगन्जमा": "n e p a: l g a n j m a:",
}

REDUPLICATION = {
    "कताकता": "k a t a: k a t a:",
    "धमाधम": "dh a m a: dh a m",
    "फरकफरक": "ph a r a k ph a r a k",
    "सरसर": "s a r s a r",
    "घरघर": "gh a r gh a r",
    "ठमठम": "Th a m Th a m",
}

# Native live-final postposition hosts must NOT be force-dropped.
CONTROLS = {
    "सुखको": "s u kh a k o",
    "घरलाई": "gh a r l a: i",
    "नेपालको": "n e p a: l k o",
}


def _ph(w):
    return " ".join(g2p(w)[0])


def test_postposition_host_drop():
    fails = [(w, _ph(w), v) for w, v in POSTPOSITION_DROP.items()
             if _ph(w) != v]
    assert not fails, "postposition host-drop regressed: %s" % fails


def test_reduplication_near_copy_symmetry():
    fails = [(w, _ph(w), v) for w, v in REDUPLICATION.items() if _ph(w) != v]
    assert not fails, "reduplication symmetry regressed: %s" % fails


def test_native_live_hosts_untouched():
    fails = [(w, _ph(w), v) for w, v in CONTROLS.items() if _ph(w) != v]
    assert not fails, "native live-final host regressed: %s" % fails


# ── 2026-09-19 schwa-struggle fixes ─────────────────────────────────────────
# (म,क) agentive -क guard: म keeps its schwa before a word-final / attached -क.
MCK_AGENTIVE = {
    "नियामकको": "n i y a: m a k k o",
    "नियामकले": "n i y a: m a k l e",
    "आक्रामक": "a: k r a: m a k",
    "ग्रामक": "g r a: m a k",
    # true compounds / written conjuncts still drop
    "कामकाज": "k a: m k a: j",
    "भीमकुमारी": "bh i m k u m a: r i",
    "धम्की": "dh a m k i",
    "नियमको": "n i y a m k o",
}

# compound-suffix मार्फत force-drop for production-dead hosts
MARPHRAT = {
    "ऐनमार्फत": "ai n m a: r ph a t",
    "एक्समार्फत": "e k s m a: r ph a t",
}

# F-1 invariant for OBLIQUE POSTPOSITIONS (owner ruling 2026-09-19, Nepali not
# Hindi): a production-LIVE host KEEPS its inherent schwa (अंशको -> a n s a k o);
# a production-DEAD host drops (ऐनको -> ai n k o); a content-word COMPOUND
# keeps the R7 formula (भेटघाट -> bh e T gh a: T).
F1_POSTPOSITION = {
    "अंशको": "a n s a k o",
    "तलको": "t a l a k o",
    "समूहको": "s a m u h a k o",
    "भेटको": "bh e T a k o",
    "सोचका": "s o c a k a:",
    "नियामकको": "n i y a: m a k k o",
    "ऐनको": "ai n k o",
    "भेटघाट": "bh e T gh a: T",
    "लुटपाट": "l u T p a: T",
}


def test_f1_postposition_invariant():
    fails = [(w, _ph(w), v) for w, v in F1_POSTPOSITION.items() if _ph(w) != v]
    assert not fails, "F-1 postposition invariant regressed: %s" % fails


# Open TATSAMA compound heads (owner ruling 2026-09-19): institutional/tatpurusha
# compounds keep the head's schwa (गृहमन्त्री -> grihamantri); dead heads
# (श्रम) and native rhyming pairs (भेटघाट/लुटपाट) still close.
TATSAMA_OPEN = {
    "गृहमन्त्री": "g ri h a m a n t r i",
    "गृहमन्त्रीको": "g ri h a m a n t r i k o",
    "गृहस्थ": "g ri h a s th a",
    "जनमत": "j a n a m a t",
    "श्रममन्त्री": "s r a m m a n t r i",
    "भेटघाट": "bh e T gh a: T",
    "लुटपाट": "l u T p a: T",
}


def test_tatsama_open_heads():
    fails = [(w, _ph(w), v) for w, v in TATSAMA_OPEN.items() if _ph(w) != v]
    assert not fails, "Tatsama open-head compounds regressed: %s" % fails


def test_mck_agentive_guard():
    fails = [(w, _ph(w), v) for w, v in MCK_AGENTIVE.items() if _ph(w) != v]
    assert not fails, "(म,क) agentive guard regressed: %s" % fails


def test_marphrat_compound_suffix_drop():
    fails = [(w, _ph(w), v) for w, v in MARPHRAT.items() if _ph(w) != v]
    assert not fails, "मार्फत compound-suffix drop regressed: %s" % fails
