# -*- coding: utf-8 -*-
"""
tests/test_lexical_composition_infrastructure.py
=====================================================================
P2 INERT lexical-composition infrastructure + N1 evaluation-mode
integrity fix — production tests (promotion 2026-08-25).

Proves, against PRODUCTION code (nspc/core/composition.py wired into
rules.segment and lexicon.process):

  A. DEFAULT-INERT composition layer produces zero phone changes.
  B. यस stays standalone `y a s` while its Gold-covered productive forms
     keep their Gold-matching yas-/yasa- behavior.
  C. No universal FULL_LEX propagation occurs.
  D. A COMPOSITION_SAFE policy can be represented (registered + realized
     through the production layer) without activating it globally.
  E. LEX-SCHWA composition semantics can be represented without direct
     segmental substitution.
  F. Boundary validation occurs BEFORE lexical-host composition.
  G. Lexical existence alone cannot authorize morphology.
  H/I. GOLD_DERIVED information is disabled inside composition in
     NO_GOLD_DERIVED / RULE_GENERALIZATION modes.
  J. NORMAL retains current permitted production behavior.
  K. पति behavior unchanged.
  L. प्रति routing unchanged except the N1 evaluation-mode correction.
"""
import os
import sys
import unittest

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.join(_here, "..")
for p in (_root, os.path.join(_root, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

from nspc.core import composition as comp          # noqa: E402
from nspc.core import boundary as _boundary        # noqa: E402
from nspc.core import lexicon as _lexicon          # noqa: E402
from nspc import phonemize_word                    # noqa: E402


def phones(w):
    return phonemize_word(w)["phones"]


class InertLayerPins(unittest.TestCase):
    """A / J / K / L: production byte-stability under the inert layer."""

    def test_a_default_inert_relational_pins(self):
        """POST-ACTIVATION pins (2026-08-25): the 57 activated
        COMPOSITION_SAFE hosts preserve master-backed identity; everything
        else composes exactly as before."""
        cases = {
            # ---- activated hosts: identity survives ----
            # POST MORPH_STEM: approved productive stems under
            # relational attachment:
            "घटनाप्रति": "gh a T a n a: p r a t i",
            "दुर्घटनाप्रति": "d u r gh a T a n a: p r a t i",
            "योगदानप्रति": "y o g d a: n p r a t i",
            "ऐनप्रति": "ai n p r a t i",
            "ऐनअनुसार": "ai n a n u s a: r",
            # ---- non-activated hosts: byte-stable legacy behavior ----
            "सरकारप्रति": "s a r k a: r p r a t i",
            "पुस्तकप्रति": "p u s t a k p r a t i",
            "संसदप्रति": "s a m s a d p r a t i",
            "जनताप्रति": "j a n a t a: p r a t i",
            # F-1 (2026-09-15): an exact lexicon override now propagates into
            # the relational join (standalone == embedded).
            "समूहअन्तर्गत": "s a m u h a a n t a r g a t",
            "सम्भावनाप्रति": "s a m bh a: w a n a: p r a t i",
            "परिवारप्रति": "p a r i b a: r p r a t i",
            "देशभर": "d e s bh a r",
        }
        for w, ph in cases.items():
            self.assertEqual(phones(w), ph, w)

    def test_j_normal_mode_retains_production(self):
        self.assertEqual(phones("यस"), "y a s")
        self.assertEqual(phones("ऐन"), "ai n")
        self.assertEqual(phones("सक्षमता"), "s a k ch y a m t a:")
        self.assertEqual(phones("खित्कामा"), "kh i t k a: m a:")
        self.assertEqual(phones("व्यवसायी"), "b y a b a s a: y i")

    def test_k_pati_compound_unchanged(self):
        self.assertEqual(phones("राष्ट्रपति"), "r a: s T r a p a t i")
        self.assertEqual(phones("सभापति"), "s a bh a: p a t i")
        self.assertEqual(phones("दलपति"), "d a l p a t i")
        self.assertNotEqual(_boundary.classify("राष्ट्रपति"), "relational")

    def test_l_prati_routing_unchanged(self):
        # gate decisions and routing identical to the audit baseline;
        # the ONLY permitted difference is N1 eval-mode behavior (tested
        # separately), never NORMAL routing.
        self.assertEqual(_boundary.classify("ग्रसितप्रति"), "relational")
        self.assertEqual(_boundary.classify("झगडमप्रति"), "none")
        self.assertEqual(phones("सरकारप्रति"), "s a r k a: r p r a t i")


class YasGoldParadigm(unittest.TestCase):
    """B: standalone vs productive-stem split is preserved."""

    def test_b_yas_standalone_vs_productive_stem(self):
        self.assertEqual(phones("यस"), "y a s")               # LEX standalone
        # Gold-arbitrated productive forms keep yas-/yasa- stems:
        self.assertEqual(phones("यसबाहेक"), "y a s b a: h e k")
        self.assertEqual(phones("यसबीच"), "y a s b i c")
        self.assertEqual(phones("यस्ता"), "y a s t a:")
        self.assertEqual(phones("त्यसमाथि"), "t y a s m a: th i")

    def test_c_no_universal_full_lex_propagation(self):
        """F-1 (2026-09-15): an EXACT lexicon override propagates into the
        relational join (standalone == embedded). Hosts WITHOUT an exact
        override still compose from the rule realization."""
        # exact-override hosts: identity now propagates (F-1 fix):
        self.assertEqual(phones("समूहप्रति"),
                         "s a m u h a p r a t i")   # samūha- identity
        self.assertEqual(phones("तहप्रति"),
                         "t a h a p r a t i")        # exact override
        self.assertEqual(phones("तहअन्तर्गत"),
                         "t a h a a n t a r g a t")  # taha- identity
        # 2026-09-01 (native ruling, यस-family): यस IS an approved
        # ruled-propagation host — its lexicon override DOES propagate
        # now (test_yas_embedded_preserves_override_identity):
        self.assertEqual(phones("यसअन्तर्गत"), "y a s a n t a r g a t")
        # ...but propagation is still not universal: sibling त्यस is NOT an
        # approved host, so it has no ruled identity to propagate and its
        # form stays the plain rule realization.
        # NOTE 2026-09-14: this used to be asserted as
        # assertNotIn("y u s", ...). After the owner corrected यस's override
        # y u s -> y a s, that substring test became vacuous — both hosts
        # now legitimately contain "y a s". The real invariant is the
        # POLICY, not the substring, so it is asserted as such here.
        self.assertNotEqual(comp.resolve_policy("त्यस"), comp.COMPOSITION_SAFE)
        self.assertEqual(phones("त्यसअन्तर्गत"), "t y a s a n t a r g a t")


class PolicyRepresentation(unittest.TestCase):
    """D / E: policy classes representable without global activation."""

    def setUp(self):
        self._saved = comp.registered_policies()

    def tearDown(self):
        comp._POLICY_REGISTRY.clear()
        comp._POLICY_REGISTRY.update(self._saved)

    def test_d_composition_safe_representable_locally(self):
        """POST-ACTIVATION: the registry is live for approved hosts; local
        registration can still extend it in tests without touching
        non-registered words."""
        # activated by policy:
        self.assertEqual(comp.resolve_policy("ऐन"), comp.COMPOSITION_SAFE)
        self.assertEqual(comp.resolve_policy("घटना"), comp.COMPOSITION_SAFE)
        self.assertEqual(phones("ऐनप्रति"), "ai n p r a t i")
        # a PENDING word stays UNKNOWN in production:
        self.assertEqual(comp.resolve_policy("सङ्घ"), comp.UNKNOWN)
        # local registration still works for review simulations:
        comp.register_policy("सङ्घ", comp.COMPOSITION_SAFE)
        meta = comp.relational_host_realization("सङ्घ")
        self.assertEqual(meta[0], ["s", "a", "ng", "gh"])
        self.assertEqual(meta[2]["realization"], "pipeline")
        comp._POLICY_REGISTRY.clear()
        comp._ensure_registry()   # restore production state
        self.assertEqual(comp.resolve_policy("सङ्घ"), comp.UNKNOWN)
        self.assertEqual(phones("ऐनप्रति"), "ai n p r a t i")

    def test_e_scoped_schwa_semantics_no_substitution(self):
        # SCOPED_SCHWA_COMPOSITION routes through the public pipeline where
        # the scoped anchored ops live - there is NO direct segmental
        # substitution path in the schema.
        comp.register_policy("समूह", comp.SCOPED_SCHWA_COMPOSITION)
        tokens, steps, meta = comp.relational_host_realization(
            "समूह", eval_mode="NORMAL")
        self.assertEqual(tokens, ["s", "a", "m", "u", "h", "a"])
        self.assertEqual(meta["realization"], "pipeline")
        # the realization came from the pipeline branch (LEX-SCHWA inside
        # lexicon.process), not from any substitution mechanism
        lx = _lexicon.default()
        st = lx.process("समूह")
        self.assertEqual(st[2], "LEX-SCHWA")  # branch position
        self.assertEqual(list(st[0]), tokens)
        comp._POLICY_REGISTRY.clear()

    def test_standalone_only_policy_is_inert_by_design(self):
        # 2026-09-01: यस is now a ruled propagation host, so it can no
        # longer serve as the STANDALONE_ONLY exemplar. समूह (lexicon
        # stem s a m u: h a, rule stem s a m u: h) takes its place: the
        # STANDALONE_ONLY class remains representable and inert.
        comp.register_policy("समूह", comp.STANDALONE_ONLY)
        tokens, steps, meta = comp.relational_host_realization("समूह")
        self.assertEqual(tokens, ["s", "a", "m", "u", "h"])  # rule stem
        self.assertEqual(meta["realization"], "rule")
        comp._POLICY_REGISTRY.clear()


class BoundaryFirst(unittest.TestCase):
    """F / G: boundary validation precedes and gates host composition."""

    def test_f_gate_rejection_prevents_composition_layer(self):
        fake = "झगडमप्रति"      # zero-evidence host: not lexical anywhere
        self.assertNotEqual(_boundary.classify(fake), "relational")
        toks, steps, meta = comp.relational_host_realization(
            fake[:-len("प्रति")])
        # even if called directly, an UNKNOWN-policy host realizes by rule;
        # the gate itself refuses the SPLIT at segment() level:
        r = phonemize_word(fake)
        self.assertEqual(r["source"], "rule")

    def test_g_lexical_existence_does_not_authorize_boundary(self):
        # ऐन is a strong lexical entry; a NONWORD combining a lexical host
        # with zero-evidence remainder must NOT become relational.
        self.assertNotEqual(_boundary.classify("ऐनझगडम"), "relational")
        # and the promoted vibhakti blocker is untouched
        self.assertEqual(_boundary.classify("नासिका"), "blocked")


class EvaluationModeIntegrity(unittest.TestCase):
    """H / I: GOLD_DERIVED disabled inside composition in eval modes."""

    def _lk(self, mode):
        import sys
        sys.path.insert(0, os.path.join(_root, "tools"))
        from evaluate_gold_leakage import LeakageAwareLexicon
        return LeakageAwareLexicon(mode=mode)

    def test_h_no_gold_derived_disabled_inside_composition(self):
        lk = self._lk("NO_GOLD_DERIVED")
        self.assertEqual(" ".join(lk.process("परिवार")[0]),
                         "p a r i b a: r")                     # standalone
        self.assertEqual(" ".join(lk.process("परिवारप्रति")[0]),
                         "p a r i b a: r p r a t i")           # embedded
        self.assertEqual(" ".join(lk.process("परिवारको")[0]),
                         "p a r i b a: r k o")
        # सम्भावना (GOLD_DERIVED SCHWA_EXCEPTION): override disabled in this
        # mode, but the V8 व-cascade (-ावना family) derives /w/ on the RULE
        # path (2026-09-13) — standalone and embedded now agree on w
        self.assertEqual(" ".join(lk.process("सम्भावनाप्रति")[0]),
                         "s a m bh a: w n a: p r a t i")

    def test_i_rule_generalization_permissions_match_standalone(self):
        lk = self._lk("RULE_GENERALIZATION")
        # परिवार override REMOVED 2026-09-13 (gold b, user ruling
        # 2026-09-12) — rule path /b/ in both standalone and embedded
        self.assertEqual(" ".join(lk.process("परिवार")[0]),
                         "p a r i b a: r")
        self.assertEqual(" ".join(lk.process("परिवारप्रति")[0]),
                         "p a r i b a: r p r a t i")
        # सम्भावना override type SCHWA_EXCEPTION = not genuine -> DISABLED
        # identically standalone and embedded; V8 rules give /w/ (ावना)
        self.assertEqual(" ".join(lk.process("सम्भावना")[0]),
                         "s a m bh a: w n a:")
        self.assertEqual(" ".join(lk.process("सम्भावनाप्रति")[0]),
                         "s a m bh a: w n a: p r a t i")

    def test_predicate_matches_harness_for_all_overrides(self):
        import csv
        prov_rows = []
        with open(os.path.join(_root, "nspc", "data",
                               "verified_lexicon.tsv"),
                  encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("#") or not line.strip():
                    continue
                p = line.rstrip("\n").split("\t")
                if len(p) < 11 or p[8].strip() != "TOKEN_OVERRIDE":
                    continue
                if p[10].strip() not in ("NATIVE", "GOLD_DERIVED"):
                    continue
                prov_rows.append((p[0], p[10].strip(), p[3].strip()))
        lx = _lexicon.default()
        checked = 0
        for w, psrc, etype in prov_rows:
            e = lx._entries.get(w)
            fake_entry = {"tokens": ["x"], "phones_source": psrc,
                          "exception_type": etype}
            for mode in ("NORMAL", "NO_GOLD_DERIVED",
                         "RULE_GENERALIZATION"):
                prod = comp.override_disabled_in_mode(e, mode)
                harness_fake = comp.override_disabled_in_mode(fake_entry,
                                                              mode)
                self.assertEqual(prod, harness_fake, (w, mode))
                checked += 1
        self.assertGreater(checked, 700)


if __name__ == "__main__":
    unittest.main()
