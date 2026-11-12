# -*- coding: utf-8 -*-
"""
tests/test_f1_loan_family.py
=====================================================================
2026-09-04 — F1 English loan review (user-approved).

The donor pronunciation of these English loans deletes inherent schwas
the Devanagari spelling suggests (spelling adds extra 'a' sounds). Fix:
(1) _LOAN_CLUSTERS extensions in rules.py fire the medial coda
    deletion for foreign-tagged words (9 new pairs);
(2) u5 foreign-before-C2b so bare-final-न names (केन, छेतेन) take the
    donor coda, not the native verb-RETAIN;
(3) R7.6 र-epenthesis suppressed for foreign words (ओभरहेड overhead is
    NOT the -रहेको participle);
(4) (म,न)/(ड,क)/(ड,र) pair guards: the cluster fires only in the
    intended shape (live-न vs न्ड conjunct; live ड vs गोल्डकोस्ट
    compound ड; live-र vs बिल्डर्स र्स);
(5) अनटेस्ट dental-n retention (RETROFLEX skip list);
(6) 15 lexicon TSV rows retyped SCHWA_EXCEPTION -> LOANWORD_PRONUNCIATION
    (both copies byte-identical) so the rule path carries foreign tags.

EXCLUDED from this family (idiosyncratic, stays lexicon-pinned):
डिनेचर्ड (denatured keeps its medial a: D i n e c a r D).
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))
sys.path.insert(0, os.path.join(_here, "..", "tools"))

import unittest
from nspc import phonemize_word


def phones(w):
    return phonemize_word(w)["phones"]


class F1LoanGoldTargets(unittest.TestCase):
    """Rule-path targets (verified in NO_GOLD_DERIVED mode too)."""

    def test_final_schwa_loans(self):
        self.assertEqual(phones("बेष्ट"), "b e s T")       # best
        self.assertEqual(phones("फष्ट"), "ph a s T")      # fist
        self.assertEqual(phones("अगष्ट"), "a g a s T")    # August
        self.assertEqual(phones("चार्म"), "c a: r m")     # charm
        self.assertEqual(phones("केन"), "k e n")          # Ken
        self.assertEqual(phones("छेतेन"), "ch e t e n")  # Cheten

    def test_medial_cluster_loans(self):
        self.assertEqual(phones("अर्डर"), "a r D r")              # order
        self.assertEqual(phones("एक्सपर्ट"), "e k s p a r T")   # expert
        self.assertEqual(phones("पडकास्ट"), "p a D k a: s T")   # podcast
        self.assertEqual(phones("डिपसिक"), "D i p s i k")      # dipstick
        self.assertEqual(phones("अनटेस्ट"), "a n T e s T")      # untested
        self.assertEqual(phones("ग्रिजमन"), "g r i j m a n")    # Guzman
        self.assertEqual(phones("मुभमेन्ट"), "m u bh m e n T")  # movement
        self.assertEqual(phones("नर्दन"), "n a r d a n")          # Nardan (Gold 2026-09-15)
        self.assertEqual(phones("ओभरहेड"), "o bh a r h e D")   # overhead

    def test_no_gold_derived_mode(self):
        """The rule path (no Gold overrides) produces the donor forms."""
        from evaluate_gold_leakage import LeakageAwareLexicon
        lk = LeakageAwareLexicon(mode="NO_GOLD_DERIVED")
        gold = {
            "अर्डर": "a r D r", "केन": "k e n", "बेष्ट": "b e s T",
            "फष्ट": "ph a s T", "चार्म": "c a: r m",
            "छेतेन": "ch e t e n", "अगष्ट": "a g a s T",
            "एक्सपर्ट": "e k s p a r T",
            "पडकास्ट": "p a D k a: s T", "डिपसिक": "D i p s i k",
            "अनटेस्ट": "a n T e s T", "ग्रिजमन": "g r i j m a n",
            "मुभमेन्ट": "m u bh m e n T", "नर्दन": "n a r d a n",
            "ओभरहेड": "o bh a r h e D",
        }
        for w, g in gold.items():
            self.assertEqual(" ".join(lk.process(w)[0]), g, w)


class F1LoanGuards(unittest.TestCase):
    """Words that must NOT be touched by the F1 extensions."""

    def test_native_sht_words_retain(self):
        # ष्ट Tatsama/native words keep their schwas
        self.assertEqual(phones("पुष्टि"), "p u s T i")
        self.assertEqual(phones("स्पष्ट"), "s p a s T a")
        self.assertEqual(phones("राष्ट्र"), "r a: s T r a")
        self.assertEqual(phones("विष्ट"), "b i s T a")
        self.assertEqual(phones("प्रष्ट"), "p r a s T a")
        self.assertEqual(phones("उत्कृष्ट"), "u t k ri s T a")
        # कम्युनिष्ट was REMOVED from this native/Tatsama guard on 2026-11-12:
        # it is the English loan "communist", not a native ष्ट word. See the
        # dedicated test below, which now asserts the rule path explicitly.
        self.assertEqual(phones("विशिष्ट"), "b i s i s T a")

    def test_communist_loan_rule_path_untouched_gold_parity_pinned(self):
        """2026-11-12 cycle 1: an old guard mis-classified an English loan.

        This guard (written 2026-09-04) asserted कम्युनिष्ट ->
        `k a m y u n i s T a`, treating it as a native ष्ट word. But its
        attested spelling variant कम्युनिस्ट is Gold row 1837 =
        `k a m y u n i s T` with schwa_labels [1][0], and Gold row 3588
        (कम्युनिस्टहरू) likewise has no final schwa. The independent
        2026-08-07 review test also records `kamyunisT (communist, स्ट coda)`.
        The owner's 2026-11-07 ruling requires ALL attested spelling variants
        to be read correctly and identically.

        Cycle 1 therefore adds ONE governed GOLD_DERIVED pin copying that Gold
        reading onto the ष्ट spelling. This is a LEXICON pin, NOT a rule
        change: in NO_GOLD_DERIVED mode the F1 rule path STILL produces
        `k a m y u n i s T a`. The original guard's intent (F1 extensions
        must not touch the native ष्ट rule) is preserved and is now asserted
        explicitly instead of being implied by a production-path reading.
        Gold was NOT edited; no systemic loan rule was introduced.
        """
        from evaluate_gold_leakage import LeakageAwareLexicon
        lk = LeakageAwareLexicon(mode="NO_GOLD_DERIVED")
        self.assertEqual(" ".join(lk.process("कम्युनिष्ट")[0]),
                         "k a m y u n i s T a")            # rule path UNTOUCHED
        self.assertEqual(phones("कम्युनिस्ट"), "k a m y u n i s T")  # Gold 1837
        self.assertEqual(phones("कम्युनिष्ट"), "k a m y u n i s T")  # I1 parity

    def test_english_compound_boundaries_keep_a(self):
        # (ड,क)/(ड,र) guards: conjunct-second ड is a compound boundary
        self.assertEqual(phones("गोल्डकोस्ट"), "g o l D a k o s T")
        self.assertEqual(phones("गोल्डकोस्टमा"), "g o l D a k o s T m a:")
        self.assertEqual(phones("बिल्डर्स"), "b i l D a r s")

    def test_diamond_keeps_medial_schwa_per_gold(self):
        """Phase 2 Track A (2026-09-14) — CORRECTED, was inverted.

        This test previously asserted `डायमन्ड -> D a: i m n D`, pinning the
        (म,न) loan-cluster rule. The authoritative Gold says the OPPOSITE, in
        BOTH spellings:
            डायमन्ड  D a: i m a n D  schwa_labels [0][1][0]  -> म RETAINS
            डाइमन्ड  D a: i m a n D  schwa_labels [1][0]     -> म RETAINS
        The (म,न) pair was therefore removed from _LOAN_CLUSTERS (and its
        dead-न EXCEPT branch deleted). The live-न case (ग्रिजमन) was already
        on the default RETAIN path, so removing the pair changed only the
        dead-न case — exactly the one the Gold wants retained.
        """
        self.assertEqual(phones("डायमन्ड"), "D a: i m a n D")
        self.assertEqual(phones("डाइमन्ड"), "D a: i m a n D")
        # the live-न lookalike is unchanged by the removal
        self.assertEqual(phones("ग्रिजमन"), "g r i j m a n")

    def test_native_participle_epenthesis_kept(self):
        # R7.6 still fires for native -रहेको (foreign guard scoped)
        self.assertEqual(phones("गरिरहेको"), "g a r i r a h e k o")
        self.assertEqual(phones("गरिरहेछ"), "g a r i r a h e ch a")
        self.assertEqual(phones("भनिरहँदा"), "bh a n i r a h a~ d a:")

    def test_native_verb_final_live_kept(self):
        # C2b RETAIN for genuine native verbs (foreign check ordered after)
        self.assertEqual(phones("भएन"), "bh a y e n a")
        self.assertEqual(phones("भन्छ"), "bh a n ch a")

    def test_precedent_loans_unchanged(self):
        # earlier curated loans keep their forms
        self.assertEqual(phones("फिल्म"), "ph i l m")
        self.assertEqual(phones("पार्क"), "p a: r k")
        self.assertEqual(phones("बैङ्क"), "b ai ng k")
        self.assertEqual(phones("स्ट्रेन"), "s T r e n")
        self.assertEqual(phones("फिचर्ड"), "ph i c r D")
        self.assertEqual(phones("एभरेष्ट"), "e bh r e s T")


if __name__ == "__main__":
    unittest.main()
