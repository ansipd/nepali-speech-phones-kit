# -*- coding: utf-8 -*-
"""
tests/test_rule_e_mechanism_audit.py
=====================================================================
RULE-E MECHANISM AUDIT — shadow-phase integrity tests (2026-08-25).

Covers the eleven mandated proofs. Shadow mechanisms live only in
tools/rule_e_audit.py; production behavior is pinned byte-stable.
"""
import csv
import json
import os
import sys
import unittest

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.join(_here, "..")
for p in (_root, os.path.join(_root, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

from nspc.core import composition as comp          # noqa: E402
from nspc.core import schwa_scope as _ss           # noqa: E402
from nspc.core import normalize as _nz             # noqa: E402
from nspc.core import rules as _rules              # noqa: E402
from nspc.core import resources as _res            # noqa: E402
from nspc import phonemize_word                    # noqa: E402


def phones(w):
    return phonemize_word(w)["phones"]


class ProductionStability(unittest.TestCase):

    def test_1_57host_activation_byte_stable(self):
        self.assertEqual(len(comp.activated_hosts()), 57)
        pins = {
            "घटनाप्रति": "gh a T a n a: p r a t i",
            "दुर्घटनाप्रति": "d u r gh a T a n a: p r a t i",
            "ऐनप्रति": "ai n p r a t i",
            "योगदानप्रति": "y o g d a: n p r a t i",
            # 2026-09-04 F2: फल closes the host — छलफल = chal-phal
            # (was ch a l a ph a l under the old open rule path).
            "छलफलप्रति": "ch a l ph a l p r a t i",
            # 2026-09-13 V8: भवन stem row deleted (gold b, user ruling
            # 2026-09-12); भवनअगाडि composes from the rule-path b-host
            "भवनअगाडि": "bh a b a n a g a: D i",
            "सरकारप्रति": "s a r k a: r p r a t i",   # untouched host
        }
        for w, ph in pins.items():
            self.assertEqual(phones(w), ph, w)

    def test_9_normal_corpus_pins_shadow_phase(self):
        # representative corpus forms must be unchanged by this phase
        # (2026-09-01: यसअन्तर्गत re-pinned under the यस-family native
        # ruling — ruled host identity y a s propagates)
        for w, ph in {
            "खित्कामा": "kh i t k a: m a:",
            "समूहप्रति": "s a m u h a p r a t i",
            "वार्ता": "b a: r t a:",
            "यसअन्तर्गत": "y a s a n t a r g a t",
        }.items():
            self.assertEqual(phones(w), ph, w)

    def test_10_gold_and_resources_untouched(self):
        # authoritative Gold sentinel rows + entry count
        # (Authoritative Gold: data/gold/gold.tsv, relocated in-repo
        #  2026-09-14; rebuilt 2026-09-11 strictly from the fully-reviewed
        #  Downloads/schwa_master.tsv — 3,567 reviewed rows.
        #  Sentinel phones updated to the reviewed values: घटना retains
        #  its medial schwa; अवसर follows the 2026-09-12 ण→N + अव-→w
        #  rulings (अव- prefix is deterministically w).)
        path = _res.gold_path()
        lines = [l for l in open(path, encoding="utf-8").read().splitlines()
                 if l.strip()]
        self.assertGreaterEqual(len(lines), 1200)   # header + >=1200 rows
        gold = {l.split("\t")[1]: l.split("\t")[2]
                for l in lines[1:] if l.strip()}
        self.assertEqual(gold["घटना"], "gh a T a n a:")
        self.assertEqual(gold["अवसर"], "a w a s a r")
        self.assertEqual(gold["ऐन"], "ai n")

    def test_11_baseline_metrics_frozen(self):
        # FULL_GOLD_1677 NORMAL baseline spot checks via engine path
        from evaluate_gold_leakage import LeakageAwareLexicon
        lk = LeakageAwareLexicon(mode="NORMAL")
        for w, ph in {"घटना": "gh a T a n a:", "योगदान": "y o g d a: n",
                      "ऐन": "ai n"}.items():
            self.assertEqual(" ".join(lk.process(w)[0]), ph)


class E1MechanismProperties(unittest.TestCase):

    def test_2_medial_ops_cannot_alter_segments(self):
        """Schema-level: anchored ops insert/delete ONLY literal 'a';
        any segment change is structurally impossible."""
        ops = [("insert_after", 0, "a", "k", "o", 1),
               ("drop", 3, "a", "T", "n", 1)]
        toks, fails = _ss.apply_ops(["k", "o", "T", "a", "n"], ops)
        self.assertEqual(fails, [])
        # every token is either original or the inherent 'a'
        for t in toks:
            self.assertIn(t, ("k", "o", "T", "a", "n"))

    def test_2b_align_delta_refuses_segmental_residue(self):
        d = _ss.align_delta(["a", "b", "a"], ["a", "w", "a"])
        self.assertTrue(d["seg"])          # b->w is residue, not representable

    def test_3_final_scoped_does_not_bypass_boundary(self):
        """E1-medial mechanism EXCLUDES FINAL anchors: a live-final host
        (समूह) gets NO op applied under the E1 rule and stays closed by
        boundary policy inside composition."""
        lx = __import__("nspc.core.lexicon", fromlist=["default"]).default()
        mech, ops, _d, rule_toks, _p = None, None, None, None, None
        from rule_e_audit import get_ops
        mech, ops, _d, rule_toks, _p = get_ops(lx, "समूह")
        self.assertTrue(ops)
        med = [o for o in ops if (len(rule_toks) - o[1]) > 2]
        self.assertEqual(med, [])          # समूह's only op is FINAL
        # ... so E1-medial leaves the host at its RULE realization:
        toks, fails = _ss.apply_ops(list(rule_toks), med)
        self.assertEqual(toks, ["s", "a", "m", "u", "h"])
        self.assertEqual(phones("समूहप्रति"), "s a m u h a p r a t i")


class ModeIntegrity(unittest.TestCase):

    def _lk(self, mode):
        from evaluate_gold_leakage import LeakageAwareLexicon
        return LeakageAwareLexicon(mode=mode)

    def test_4_permissions_identical_standalone_embedded(self):
        # POST MORPH_STEM: REDUCED_CITATION stems are rule-based, so
        # the embedded realization is mode-INDEPENDENT; override
        # permissions remain identical across modes.
        # 2026-09-04 F2 compound join rule (फल closes the host): the rule
        # path now produces chal-phal, so ALL modes agree with Gold.
        for mode, exp_standalone, exp_embedded in (
            ("NORMAL", "ch a l ph a l", "ch a l ph a l p r a t i"),
            ("NO_GOLD_DERIVED", "ch a l ph a l", "ch a l ph a l p r a t i"),
            ("RULE_GENERALIZATION", "ch a l ph a l", "ch a l ph a l p r a t i"),
        ):
            lk = self._lk(mode)
            self.assertEqual(" ".join(lk.process("छलफल")[0]),
                             exp_standalone, mode)
            self.assertEqual(" ".join(lk.process("छलफलप्रति")[0]),
                             exp_embedded, mode)

    def test_5_no_gold_derived_leak_through_composition(self):
        lk = self._lk("NO_GOLD_DERIVED")
        # GOLD_DERIVED activated host घटना: disabled standalone AND embedded
        self.assertEqual(" ".join(lk.process("घटना")[0]), "gh a T a n a:")
        self.assertEqual(" ".join(lk.process("घटनाप्रति")[0]),
                         "gh a T a n a: p r a t i")


class ArchitecturePins(unittest.TestCase):

    def test_6_vibhakti_productivity(self):
        self.assertEqual(phones("खित्कामा"), "kh i t k a: m a:")

    def test_7_boundary_before_host_realization(self):
        from nspc.core import boundary as _boundary
        self.assertNotEqual(_boundary.classify("झगडमप्रति"), "relational")
        self.assertEqual(_boundary.classify("नासिका"), "blocked")

    def test_8_yas_ruled_propagation(self):
        """2026-09-01 (native ruling, यस-family): यस is an approved
        ruled-propagation host — resolve_policy COMPOSITION_SAFE, and the
        lexicon override identity y a s propagates into attachments.
        Replaces the old STANDALONE_ONLY negative control."""
        self.assertEqual(comp.resolve_policy("यस"), comp.COMPOSITION_SAFE)
        self.assertEqual(phones("यस"), "y a s")
        self.assertEqual(phones("यसअन्तर्गत"), "y a s a n t a r g a t")
        self.assertEqual(phones("यसको"), "y a s k o")
        # sibling demonstratives stay rule-realized (no lexicon override
        # to propagate — propagation is a host property, not universal):
        self.assertEqual(comp.resolve_policy("त्यस"), comp.UNKNOWN)
        self.assertEqual(phones("त्यसअन्तर्गत"), "t y a s a n t a r g a t")

    def test_livefinal_positive_control(self):
        """Activated medial host keeps identity while a live-final
        NON-activated host undergoes legitimate boundary closing —
        identity preservation != blind concatenation."""
        self.assertEqual(phones("घटनाप्रति"), "gh a T a n a: p r a t i")
        self.assertEqual(phones("समूहप्रति"), "s a m u h a p r a t i")
        self.assertEqual(phones("समूह"), "s a m u h a")


if __name__ == "__main__":
    unittest.main()
