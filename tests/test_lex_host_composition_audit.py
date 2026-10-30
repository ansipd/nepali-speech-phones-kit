# -*- coding: utf-8 -*-
"""
tests/test_lex_host_composition_audit.py
=====================================================================
LEXICAL HOST COMPOSITION AUDIT — SHADOW architecture tests.

These tests prove the PROPOSED lexical-host composition architecture
(tools/lex_host_shadow_lib.shadow_relational_compose) WITHOUT touching
production:

  1. FULL_PRONUNCIATION host keeps a legitimate segmental lexical
     feature under an already-valid relational boundary (ऐन ain-).
  2. LEX-SCHWA host keeps its scoped schwa information under
     composition (समूह final retain).
  3. Boundary phonology / attachment realization still operates after
     lexical host realization (rel element tokens appended unchanged;
     non-lexical hosts byte-identical to production).
  4. GOLD_DERIVED host information stays DISABLED inside composition
     in NO_GOLD_DERIVED / RULE_GENERALIZATION evaluation modes
     (provenance-preserving composition; also fixes the existing
     _compose_verified_stem leak in the PROPOSED path only).
  5. Lexical existence alone never authorizes a false boundary.
  6. Standalone pronunciations are untouched (production pins).
  7. Non-lexical hosts compose exactly as production does today.
  8. Policy-gated default (P2, COMPOSITION_SAFE empty) is INERT:
     identical output to production on a representative प्रति set.
  9. VIBHAKTI productivity is unaffected (production pins).
 10. पति compound behavior is unaffected (production pins).

AUDIT PHASE ONLY — no production promotion.
"""
import os
import sys
import unittest

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.join(_here, "..")
_tools = os.path.join(_root, "tools")
for p in (_root, _tools):
    if p not in sys.path:
        sys.path.insert(0, p)

from lex_host_shadow_lib import (                     # noqa: E402
    norm, load_provenance, host_inventory,
    shadow_relational_compose, should_skip_override,
)
from nspc.core import boundary as _boundary           # noqa: E402
from nspc import phonemize_word                       # noqa: E402

PROV = load_provenance()


def tok(s):
    return s.split()


def proposed(word, mode="NORMAL"):
    out, meta = shadow_relational_compose(word, mode=mode, prov=PROV)
    return out


class LexHostCompositionAudit(unittest.TestCase):

    # --- 1. FULL_PRONUNCIATION segmental identity survives --------------
    def test_full_pronunciation_host_segmental_survival(self):
        # ऐन standalone public phones are the diphthong+closed nasal.
        st = phonemize_word("ऐन")
        self.assertEqual(st["tokens"], tok("ai n"))
        self.assertEqual(st["branch"], "LEX")
        # valid gated relational boundary
        self.assertEqual(_boundary.classify("ऐनप्रति"), "relational")
        # proposed composition preserves the lexical host realization
        # instead of re-ruling it to ai-n-a.
        self.assertEqual(proposed("ऐनप्रति"), tok("ai n p r a t i"))
        self.assertEqual(proposed("ऐनअनुसार"), tok("ai n a n u s a: r"))

    # --- 2. LEX-SCHWA scoped schwa survives ------------------------------
    def test_lex_schwa_host_schwa_survival(self):
        st = phonemize_word("समूह")
        self.assertEqual(st["branch"], "LEX-SCHWA")
        self.assertEqual(st["tokens"], tok("s a m u h a"))
        # embedded: the scoped final-retain survives composition
        self.assertEqual(proposed("समूहप्रति"),
                         tok("s a m u h a p r a t i"))

    # --- 3. attachment realization still explicit ------------------------
    def test_boundary_phonology_after_host_realization(self):
        # the relational element's own phones are appended unchanged
        self.assertEqual(proposed("ऐनप्रति")[-5:], tok("p r a t i"))
        self.assertEqual(proposed("समूहअन्तर्गत")[-8:],
                         tok("a n t a r g a t"))
        # non-lexical host: identical to production split semantics
        cur = phonemize_word("सरकारप्रति")
        self.assertEqual(proposed("सरकारप्रति"), list(cur["tokens"]))

    # --- 4. evaluation-mode leakage safety inside composition ------------
    def test_gold_derived_disabled_inside_composition(self):
        # ऐन is GOLD_DERIVED: bypassed standalone AND as host in eval modes
        self.assertTrue(should_skip_override(
            "ऐन", {"tokens": ["x"]}, "NO_GOLD_DERIVED", PROV))
        self.assertEqual(proposed("ऐनप्रति", mode="NO_GOLD_DERIVED"),
                         tok("ai n a p r a t i"))
        # NATIVE genuine lexical hosts propagate identically in all modes.
        for m in ("NORMAL", "NO_GOLD_DERIVED", "RULE_GENERALIZATION"):
            self.assertEqual(proposed("यसप्रति", mode=m),
                             tok("y a s p r a t i"))

    def test_morph_stem_leak_closed_by_n1_fix(self):
        """N1 evaluation-integrity fix (promotion 2026-08-25): the MORPH
        layer no longer leaks GOLD_DERIVED stem info into composed forms in
        NO_GOLD_DERIVED. Standalone and embedded permissions are identical.
        (This test previously pinned the leak as a known open issue; the
        promotion approved here closes it, so the pin is flipped.)"""
        from evaluate_gold_leakage import LeakageAwareLexicon
        lk = LeakageAwareLexicon(mode="NO_GOLD_DERIVED")
        st = lk.process("परिवार")
        att = lk.process("परिवारप्रति")
        # standalone bypassed to rule /b/ ...
        self.assertEqual(" ".join(st[0]), "p a r i b a: r")
        # ... and the attached form can no longer resurrect the leaked /w/.
        self.assertEqual(" ".join(att[0]), "p a r i b a: r p r a t i")
        # 2026-09-13 V8: परिवार override deleted (gold b); the stem row is
        # gone, so the shadow compose for परिवारप्रति now SUCCEEDS via the
        # ordinary non-lexical relational path? No — परिवार remains a
        # PRESERVE_VA morph-stem host whose row no longer exists; the
        # compose is unreachable for the same reason as before.
        out, meta = shadow_relational_compose("परिवारप्रति",
                                              mode="NO_GOLD_DERIVED",
                                              prov=PROV)
        self.assertIsNotNone(out)
        self.assertEqual(" ".join(out), "p a r i b a: r p r a t i")

    def test_mode_predicate_equivalence_with_evaluation_tool(self):
        """The shadow mode predicate must be behaviorally identical to
        tools/evaluate_gold_leakage.LeakageAwareLexicon._should_skip_override
        for every compiled override word x every mode."""
        from evaluate_gold_leakage import LeakageAwareLexicon
        words = [w for w, m in PROV.items()
                 if m["entry_kind"] == "TOKEN_OVERRIDE"]
        base = LeakageAwareLexicon(mode="NORMAL")._base_lexicon
        entry_map = base._entries
        checked = 0
        for mode in ("NORMAL", "NO_GOLD_DERIVED", "RULE_GENERALIZATION"):
            theirs_lx = LeakageAwareLexicon(mode=mode)
            for w in words:
                e = entry_map.get(norm(w))
                mine = should_skip_override(w, e, mode, PROV)
                theirs = theirs_lx._should_skip_override(norm(w), e)
                self.assertEqual(mine, theirs, (w, mode))
                checked += 1
        self.assertGreater(checked, 200)

    # --- 5. lexical existence never authorizes a boundary ----------------
    def test_no_false_boundary_from_lexical_existence(self):
        # A host with NO boundary evidence (not in relational_hosts.tsv,
        # not a lexicon member, corpus hf < 20) stays rejected even though
        # the surface string shape is identical.
        from lex_host_shadow_lib import load_corpus
        fake = "झगडमप्रति"          # nonword host झगडम: no evidence anywhere
        self.assertNotEqual(_boundary.classify(fake), "relational")
        out, meta = shadow_relational_compose(fake, prov=PROV)
        self.assertIsNone(out)
        self.assertEqual(meta, "gate-rejected")
        # integral-matra vibhakti blocker untouched
        self.assertEqual(_boundary.classify("नासिका"), "blocked")
        # NOTE (documented): ग्रसित IS a relational_hosts member via seed-
        # lexicon evidence, so Xग्रसित+प्रति strings are gate-ACCEPTED by the
        # promoted HOST_EVIDENCE policy — an ownership decision outside this
        # audit's scope, recorded as an observation for the morphology lane.

    # --- 6. standalone pronunciations untouched --------------------------
    def test_standalone_untouched(self):
        pins = {
            "यस": "y a s",
            "ऐन": "ai n",
            "समूह": "s a m u h a",
            "घटना": "gh a T a n a:",
            "परिवार": "p a r i b a: r",   # 2026-09-13: gold b (user ruling)
            "सक्षमता": "s a k ch y a m t a:",
        }
        for w, ph in pins.items():
            self.assertEqual(phonemize_word(w)["phones"], ph, w)

    # --- 7. non-lexical hosts unchanged -----------------------------------
    def test_nonlexical_hosts_unchanged(self):
        cases = {
            "सरकारप्रति": "s a r k a: r p r a t i",
            "देशप्रति": "d e s p r a t i",
            "जनताप्रति": "j a n a t a: p r a t i",
            "पुस्तकप्रति": "p u s t a k p r a t i",
        }
        for w, ph in cases.items():
            self.assertEqual(phonemize_word(w)["phones"], ph, w)
            self.assertEqual(proposed(w), tok(ph), w)

    # --- 8. layer-level policy gate ---------------------------------------
    def test_policy_gated_default_inert(self):
        """POST-ACTIVATION: passing an EMPTY composition_safe set forces
        rule realization at the splitter layer for EVERY host (the layer
        gate itself remains inert-capable), independent of the production
        registry."""
        representative = [
            "सरकारप्रति", "देशप्रति", "जनताप्रति", "घटनाप्रति",
            "ऐनप्रति", "यसअन्तर्गत", "ऐनअनुसार", "समूहअन्तर्गत",
            "पुस्तकप्रति", "संसदप्रति", "यसअनुसार", "भवनअगाडि",
        ]
        from nspc.core import normalize as _nz2
        from nspc.core import rules as _rules
        from lex_host_shadow_lib import production_morphology
        for w in representative:
            out, meta = shadow_relational_compose(
                w, mode="NORMAL", prov=PROV, composition_safe=set())
            self.assertIsNotNone(out, w)
            s = _nz2.canonicalize(w)
            recs = production_morphology(s)
            host = recs[0]["host"]
            rel = recs[0]["element"]
            ht, _ = _rules.segment(_nz2.canonicalize(host))
            rt, _ = _rules.segment(_nz2.canonicalize(rel))
            self.assertEqual(out, list(ht) + list(rt), w)

    # --- 9. vibhakti productivity pins ------------------------------------
    def test_vibhakti_productivity_pins(self):
        self.assertEqual(phonemize_word("खित्कामा")["phones"],
                         "kh i t k a: m a:")
        # 2026-09-01 (native ruling, यस-family): ruled host identity
        # propagates with deleted join schwa — यसको = yas-ko.
        self.assertEqual(phonemize_word("यसको")["phones"], "y a s k o")
        self.assertEqual(_boundary.classify("खित्कामा"), "vibhakti")

    # --- 10. पति compound pins --------------------------------------------
    def test_pati_compound_pins(self):
        self.assertEqual(phonemize_word("राष्ट्रपति")["phones"],
                         "r a: s T r a p a t i")
        self.assertEqual(phonemize_word("सभापति")["phones"],
                         "s a bh a: p a t i")
        self.assertEqual(phonemize_word("दलपति")["phones"],
                         "d a l p a t i")
        self.assertNotEqual(_boundary.classify("राष्ट्रपति"), "relational")


if __name__ == "__main__":
    unittest.main()
