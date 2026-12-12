"""Regression & purity tests for the 100% Pure Neural End-to-End Devanagari G2P model.

Verifies:
1. Strict zero-rule / zero-lexicon architectural purity (no imports from rules/lexicon).
2. Bundle loading (`nspc/data/pure_neural_g2p_v1.b64`).
3. C11 SIMD kernel vs pure-Python fallback bit-exact parity.
4. Authoritative `क्ष` convention (`क्षेत्र`, `अध्यक्ष`, `कार्यक्षेत्र`, `कक्षा`).
5. Owner-verified corrections & Standard Nepali `-ेर/-एर` converbs vs bare nouns/loans.
6. High exact-match accuracy on authoritative Gold (`gold_4741f1a2.tsv` if present, else repo `gold.tsv`).
"""

from __future__ import annotations

import ast
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core import pure_neural_align as pna
from nspc.core.pure_neural_g2p import (
    PureNeuralG2PEnsemble,
    default_pure_neural_model,
    unpack_ensemble_bundle,
)

BUNDLE_PATH = os.path.join(ROOT, "nspc", "data", "pure_neural_g2p_v1.b64")


class TestPureNeuralG2P(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.model = default_pure_neural_model()
        assert cls.model is not None, f"Missing pure neural bundle at {BUNDLE_PATH}"

    def test_zero_rule_zero_lexicon_purity(self) -> None:
        """Pure neural runtime & aligner must never import rules, lexicon, or word lists."""
        forbidden = {"rules", "lexicon", "neural_g2p", "phonemizer", "converter"}
        for rel in ("nspc/core/pure_neural_align.py", "nspc/core/pure_neural_g2p.py"):
            path = os.path.join(ROOT, rel)
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), filename=rel)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        parts = set(alias.name.split("."))
                        self.assertFalse(parts & forbidden, f"Forbidden import {alias.name} in {rel}")
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    parts = set(mod.split("."))
                    self.assertFalse(parts & forbidden, f"Forbidden from-import {mod} in {rel}")
                    for alias in node.names:
                        self.assertNotIn(alias.name, forbidden, f"Forbidden import {alias.name} in {rel}")

    def test_c11_vs_python_parity(self) -> None:
        """C11 SIMD kernel and pure-Python fallback must produce identical phone sequences."""
        shards = unpack_ensemble_bundle(BUNDLE_PATH)
        m_c = PureNeuralG2PEnsemble(shards, use_c_kernel=True)
        m_p = PureNeuralG2PEnsemble(shards, use_c_kernel=False)
        probe_words = [
            "क्षेत्र",
            "अध्यक्ष",
            "कार्यक्षेत्र",
            "कक्षा",
            "मेगासफ्ट",
            "राष्ट्रविरुद्ध",
            "सोमवार",
            "लर्खराउँदै",
            "सिकेर",
            "सफ्टवेर",
            "सहअस्तित्व",
            "सारांश",
            "बदलिनसक्छ",
        ]
        for w in probe_words:
            self.assertEqual(
                m_c.phonemize_word(w),
                m_p.phonemize_word(w),
                f"C11 vs Python mismatch on {w}",
            )

    def test_ksa_convention_preserved(self) -> None:
        """Authoritative Gold `क्ष` convention: ch y by default, k ch y: only on क्षा."""
        expected = {
            "क्षेत्र": "ch e t r a",
            "अध्यक्ष": "a dh y a ch y a",
            "कार्यक्षेत्र": "k a: r y a ch e t r a",
            "कक्षा": "k a k ch y a:",
        }
        for w, exp in expected.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"क्ष convention mismatch for {w}: got {got!r}, expected {exp!r}")

    def test_owner_fixes_and_converbs(self) -> None:
        """Owner corrections, Standard Nepali `-ेर` converbs, and bare-noun/loan final schwa deletion."""
        expected = {
            "मेगासफ्ट": "m e g a: s a ph T",
            "राष्ट्रविरुद्ध": "r a: s T r a b i r u d dh a",
            "सोमवार": "s o m b a: r",
            "लर्खराउँदै": "l a r kh a r a: u~ d ai",
            "सिकेर": "s i k e r a",
            "गरेर": "g a r e r a",
            "फेर": "ph e r",
            "उमेर": "u m e r",
            "सफ्टवेर": "s a ph T w e r",
            "सहअस्तित्व": "s a h a a s t i t w a",
            "सारांश": "s a: r a: m s a",
            "आधारतः": "a: dh a: r t a",
            "वाट्सएप": "w a: T s e p",
            "मानवत्तेर": "m a: n w a t t e r",
            "विंगमा": "w i ng m a:",
            "वियरेबलबाट": "w i y a r e b a l b a: T a",
            "विलियम्सले": "w i l i y a m s l e",
            "नववर्ष": "n a b a b a r s a",
        }
        for w, exp in expected.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"Mismatch for {w}: got {got!r}, expected {exp!r}")

    def test_numerals_hyphens_and_long_words(self) -> None:
        """Numerals/ordinals, hyphenated tokens, and >48-char inputs must decode cleanly."""
        expected = {
            "१४औँ": "c au dh a au~",
            "३१औँ": "e k t t i s au~",
            "१५औँ": "p a n dh r a au~",
            "२०८१": "d u i h a j a: r e k a: s i",
            "१००को": "e k s a y a k o",
            "खेल-कुद": "kh e l k u d",
            "काठमाडौँ-पोखरा": "k a: Th m a: D au~ p o kh a r a:",
        }
        for w, exp in expected.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"Mismatch for {w}: got {got!r}, expected {exp!r}")

        long_word = "नेपालराष्ट्रियविश्वविद्यालयअनुसन्धानकेन्द्रप्रमुखहरू"
        self.assertGreater(len(long_word), pna.MAX_WORD_LEN)
        long_phones = self.model.phonemize_word(long_word)
        self.assertGreater(len(long_phones), 20, "Expected non-empty phones for >48-char input")

    def test_authoritative_gold_accuracy(self) -> None:
        """Production pure neural ensemble should exceed 99.5% on authoritative Gold words."""
        gold_path = os.path.join(ROOT, "public", "assets", "aistudio", "gold_4741f1a2.tsv")
        if not os.path.exists(gold_path):
            gold_path = os.path.join(ROOT, "data", "gold", "gold.tsv")
        if not os.path.exists(gold_path):
            self.skipTest("No Gold TSV found")

        ok = 0
        tot = 0
        with open(gold_path, encoding="utf-8") as fh:
            cols = [c.strip().lower() for c in fh.readline().rstrip("\n").split("\t")]
            w_idx = cols.index("word") if "word" in cols else 0
            p_idx = cols.index("phones") if "phones" in cols else 1
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if len(parts) <= max(w_idx, p_idx):
                    continue
                w, ref = parts[w_idx], parts[p_idx]
                if not w.strip():
                    continue
                tot += 1
                if " ".join(self.model.phonemize_word(w)) == ref:
                    ok += 1
        self.assertGreater(tot, 1000, f"Unexpectedly small Gold sample count: {tot}")
        acc = 100.0 * ok / max(1, tot)
        self.assertGreaterEqual(acc, 99.5, f"Gold accuracy {acc:.2f}% ({ok}/{tot}) below 99.5% floor")


if __name__ == "__main__":
    unittest.main(verbosity=2)
