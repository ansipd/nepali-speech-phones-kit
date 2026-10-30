# -*- coding: utf-8 -*-
"""
tests/test_composition_policy_activation.py
=====================================================================
POST-ACTIVATION tests (2026-08-25): the 57 approved COMPOSITION_SAFE
hosts are live in nspc/core/composition.py::_POLICY_REGISTRY.

Proves:
  1. Registry contents match the audited artifacts exactly
     (52 RULE-C GOLD_SUPPORTED + 5 Gold-supported RULE-B-NOUN;
      exclusions: acronyms, pending-B, REFERENCE_ONLY, RULE-D,
      वा, अर्डर).
   2. Core composition invariant on an ACTIVATED host, ordered:
      valid boundary -> exact host -> permitted lexical state ->
      explicit boundary transformation -> attachment.
   3. Boundary phonology remains independent: a NON-activated live-final
      host is still closed by boundary policy inside composition.
   4. Evaluation-mode integrity THROUGH composition with an activated
      GOLD_DERIVED host (N1 invariant survives activation):
        NO_GOLD_DERIVED disables it standalone AND embedded;
        RULE_GENERALIZATION permissions mirror standalone.
   5. यस is a ruled propagation host (native ruling 2026-09-01; see
      YasRuledPropagation below).
"""
import csv
import os
import sys
import unittest

_here = os.path.dirname(os.path.abspath(__file__))
_root = os.path.join(_here, "..")
for p in (_root, os.path.join(_root, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

from nspc.core import composition as comp          # noqa: E402
from nspc.core import normalize as _nz             # noqa: E402
from nspc.core import rules as _rules              # noqa: E402
from nspc import phonemize_word                    # noqa: E402


def phones(w):
    return phonemize_word(w)["phones"]


class RegistryContents(unittest.TestCase):

    def test_registry_matches_audited_artifacts(self):
        j = json.load(open(os.path.join(_root, "audit",
                                        "activation_hosts.json"),
                           encoding="utf-8"))
        self.assertEqual(sorted(comp.activated_hosts()),
                         sorted(j["union"]))
        self.assertEqual(len(comp.activated_hosts()), 57)
        for h in j["rule_c"] + j["rule_b_noun"]:
            self.assertEqual(comp.resolve_policy(h),
                             comp.COMPOSITION_SAFE, h)

    def test_exclusions(self):
        for h in ("एनआरएन",          # B-ACRONYM -> POLICY_VARIANT
                   "सङ्घ",             # B-NOUN without direct Gold row
                   "वा",               # FALSE_HOST / INVALID_BOUNDARY
                   "अर्डर",            # data queue
                   "जावलाखेल",         # RULE-D (inactive)
                   "सुनवल",
                   "संभावना",
                   "हिँड्न",
                   "बसपार्क",          # REFERENCE_ONLY / PENDING_BOUNDARY
                   "भीमसेन",
                   "शमशेर",
                   "एभरेष्ट",
                   "नेटवर्क",
                   "डाइमन्ड",
                   ):
            self.assertNotEqual(comp.resolve_policy(h),
                                comp.COMPOSITION_SAFE, h)


json = __import__("json")


class CompositionInvariant(unittest.TestCase):
    """Ordered sequence proof on an activated host."""

    def test_ordered_chain_medial_identity_host(self):
        w = "घटनाप्रति"
        s = _nz.canonicalize(w)
        # 1. valid boundary (gate accepted BEFORE any lexical lookup)
        from nspc.core import boundary as _boundary
        self.assertEqual(_boundary.classify(s), "relational")
        recs = _rules._find_relational_boundary(list(s))
        self.assertIsNotNone(recs)
        host, rel = s[:recs[0]], s[recs[0]:]
        # 2./3./4. permitted lexical state selected through the pipeline;
        # boundary transformation appends the rel realization unchanged.
        meta = comp.relational_host_realization(host)
        self.assertEqual(meta[2]["policy"], comp.COMPOSITION_SAFE)
        # POST MORPH_STEM: REDUCED_CITATION hosts realize via the
        # productive (fuller) rule stem.
        self.assertEqual(meta[2]["realization"], "morph-stem")
        self.assertEqual(meta[2]["stem_class"],
                         "REDUCED_CITATION_STEM")
        self.assertEqual(meta[2]["boundary_transform"],
                         "append-relational-element")
        rtoks, _ = _rules.segment(_nz.canonicalize(rel))
        self.assertEqual(meta[0] + list(rtoks),
                         phonemize_word(w)["tokens"])
        self.assertEqual(phones(w), "gh a T a n a: p r a t i")

    def test_boundary_phonology_independent_of_lexical_policy(self):
        """F-1 (2026-09-15): an exact lexicon override now propagates into
        the relational join — the host is realized exactly as standalone
        (standalone == embedded)."""
        self.assertEqual(comp.resolve_policy("समूह"), comp.UNKNOWN)
        self.assertEqual(phones("समूहप्रति"), "s a m u h a p r a t i")
        # ... matching its standalone public form.
        self.assertEqual(phones("समूह"), "s a m u h a")


class EvaluationModeIntegrity(unittest.TestCase):
    """Decision-9: N1 invariant survives policy activation."""

    def _lk(self, mode):
        from evaluate_gold_leakage import LeakageAwareLexicon
        return LeakageAwareLexicon(mode=mode)

    def test_no_gold_derived_disables_activated_host_embedded(self):
        # घटना is GOLD_DERIVED: disabled standalone AND embedded.
        lk = self._lk("NO_GOLD_DERIVED")
        self.assertEqual(" ".join(lk.process("घटना")[0]),
                         "gh a T a n a:")
        self.assertEqual(" ".join(lk.process("घटनाप्रति")[0]),
                         "gh a T a n a: p r a t i")

    def test_rule_gen_mirrors_standalone_permissions(self):
        lk = self._lk("RULE_GENERALIZATION")
        # LEXICAL_PRONUNCIATION type = genuine -> override allowed
        # standalone; EMBEDDED realizes the approved productive stem
        # (REDUCED_CITATION -> rule stem) per MORPH_STEM policy.
        self.assertEqual(" ".join(lk.process("घटना")[0]),
                         "gh a T a n a:")
        self.assertEqual(" ".join(lk.process("घटनाप्रति")[0]),
                         "gh a T a n a: p r a t i")
        # SCHWA_EXCEPTION-typed hosts are NOT genuine -> disabled both ways
        # (छलफल is an activated C-auth host of that type). 2026-09-04 F2:
        # the फल join rule closes छलफल on the RULE path, so the disabled
        # override now falls back to the SAME closed form as Gold.
        self.assertEqual(" ".join(lk.process("छलफल")[0]),
                         "ch a l ph a l")
        self.assertEqual(" ".join(lk.process("छलफलप्रति")[0]),
                         "ch a l ph a l p r a t i")

    def test_normal_keeps_identity(self):
        """POST MORPH_STEM: NORMAL realizes the approved productive
        stem (ghaTana-) for this REDUCED_CITATION host."""
        lk = self._lk("NORMAL")
        self.assertEqual(" ".join(lk.process("घटनाप्रति")[0]),
                         "gh a T a n a: p r a t i")


class YasRuledPropagation(unittest.TestCase):
    """Native ruling 2026-09-01 (यस-family): यस is a ruled propagation
    host. The old negative control (यस never propagates) was
    auto-derived, not native-ruled; the user ruling reversed it."""

    def test_yas_propagates_ruled_host_identity(self):
        self.assertEqual(comp.resolve_policy("यस"), comp.COMPOSITION_SAFE)
        self.assertEqual(phones("यस"), "y a s")
        # postposition attachments: ruled host + deleted join schwa
        self.assertEqual(phones("यसको"), "y a s k o")
        self.assertEqual(phones("यसलाई"), "y a s l a: i")
        self.assertEqual(phones("यसमा"), "y a s m a:")
        # relational attachments (postposition-class AND pure relational)
        self.assertEqual(phones("यसअघि"), "y a s a gh i")
        self.assertEqual(phones("यसपछि"), "y a s p a ch i")
        self.assertEqual(phones("यसनेर"), "y a s n e r a")
        # exact Gold-ruled whole-word overrides still win (not hosts)
        self.assertEqual(phones("यसबीच"), "y a s b i c")
        self.assertEqual(phones("यसबाहेक"), "y a s b a: h e k")

    def test_yas_relational_postposition_stack(self):
        """2026-09-02 (C6-P stacked-attachment fix): host + RELATIONAL +
        postposition stacks now reach their approved host through the
        peel chain — यसअन्तर्गतका = y a s + antargat + ka. The fix extends
        attachment_peel_chain's vocabulary with _RELATIONAL_ELEMENTS;
        every composition guard (approval, stem-table freeze, prefix
        invariant, eval-mode) still applies."""
        self.assertEqual(phones("यसअन्तर्गतका"),
                         "y a s a n t a r g a t k a:")
        self.assertEqual(phones("यसअन्तर्गतको"),
                         "y a s a n t a r g a t k o")
        self.assertEqual(phones("यसअन्तर्गतमा"),
                         "y a s a n t a r g a t m a:")
        # 2026-10-04 — RECORD CORRECTION. The previous pin here
        # (y a s b a: h i r k o) asserted a DROPPED final /a/ and attributed
        # it to an "Owner ruling 2026-10-03". The owner has since stated that
        # reading was NOT theirs (it was Gemini-sourced) and that "बाहिर is
        # always bahira". Gold agrees: row 674 reads b a: h i r a, and the
        # lexicon carries a matching TOKEN_OVERRIDE. The relational splitter
        # realized the GUEST with a raw rules.segment() call, silently
        # bypassing that override — an F-1 break (standalone retained,
        # embedded dropped). Fixed by composition.relational_guest_realization
        # (the guest-side mirror of the host's 2026-09-15 exact-override fix).
        self.assertEqual(phones("यसबाहिर"), "y a s b a: h i r a")
        self.assertEqual(phones("यसबाहिरको"), "y a s b a: h i r a k o")
        # यसमाझ is a genuine DROP and stays one: माझ standalone is Gold
        # m a: jh (dead-final), so the inflected form drops too — F-1 holds.
        # (Not a बाहिर case: माझ carries no lexicon override.)
        self.assertEqual(phones("यसमाझका"), "y a s m a: jh k a:")
        # Owner ruling 2026-10-04 (the यसवरिपरि residual): the standalone
        # यसवरिपरि DROPS its join schwa, so the inflected form must align —
        # the same F-1 principle as यसबाहिरको / यसमाझका above. The engine
        # change is the वरिपरि attestation in nspc/data/standalone_words.tsv,
        # which lets the general decomposable-join rule fire on the residual
        # host (यसवरिपरि) once को is peeled.
        #
        # /w/ CLOSED 2026-10-04 (owner ruling: वरिपरि is waripari, not
        # baripari). Two engine changes were needed, because the shapes are
        # realized by different machinery:
        #   * `वरिपरि` (and `वरिपरिको/का/...`) — the VA_EXCEPTION lexicon row.
        #   * `यसवरिपरि`  — composition.relational_guest_realization (guest hook).
        #   * `यसवरिपरिको` — rules._restore_embedded_relational_overrides
        #     (the C6-P expansion hook; the whole-word orthographic path
        #     performs no sub-word lexicon lookup).
        # All three now read /w/, so standalone and inflected AGREE.
        # See audit/varipari_w_fix_20261004.md.
        self.assertEqual(phones("वरिपरि"), "w a r i p a r i")
        self.assertEqual(phones("यसवरिपरि"), "y a s w a r i p a r i")
        self.assertEqual(phones("यसवरिपरिको"), "y a s w a r i p a r i k o")
        # ruled hosts propagate through stacks too:
        self.assertEqual(phones("झरनाअन्तर्गतको"),
                         "jh a r a n a: a n t a r g a t k o")
        self.assertEqual(phones("तापक्रमअन्तर्गतको"),
                         "t a: p k r a m a n t a r g a t k o")
        # NON-hosts stay rule-realized (approval gate — not universal):
        self.assertEqual(phones("त्यसअन्तर्गतको"),
                         "t y a s a n t a r g a t k o")
        self.assertEqual(phones("यीअन्तर्गतका"),
                         "y i a n t a r g a t k a:")
        self.assertEqual(phones("जिल्लाअन्तर्गतको"),
                         "j i l l a: a n t a r g a t k o")
        self.assertEqual(phones("नियमअन्तर्गतको"),
                         "n i y a m a n t a r g a t k o")
        # frozen 57-registry hosts keep their reduced-citation stems OUT
        # of attachments (stem-table freeze contract):
        self.assertEqual(phones("घटनाअन्तर्गतको"),
                         "gh a T a n a: a n t a r g a t k o")

    def test_sibling_demonstratives_unchanged(self):
        # त्यस/उस are NOT propagation hosts: rule realization stands
        self.assertNotEqual(comp.resolve_policy("त्यस"),
                             comp.COMPOSITION_SAFE)
        self.assertEqual(phones("यस्ता"), "y a s t a:")
        self.assertEqual(phones("त्यसमाथि"), "t y a s m a: th i")
        self.assertEqual(phones("त्यसको"), "t y a s k o")
        self.assertEqual(phones("उसको"), "u s k o")


if __name__ == "__main__":
    unittest.main()
