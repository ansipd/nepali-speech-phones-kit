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
            "नवजीवन": "n a b a j i b a n",
            "नवलपरासी": "n a w a l p a r a: s i",
            "पिउन": "p i u n a",
            "जिउन": "j i u n a",
            "सिउन": "s i u n a",
            "छुन": "ch u n a",
            "मालवेर": "m a: l w e r",
            "स्पाइवेर": "s p a: i w e r",
            "फर्मवेर": "ph a r m w e r",
            "चेकपोस्ट": "c e k p o s T",
            "ब्याङ्क": "b y a: ng k",
            "रिजर्भ": "r i j a r bh",
            "अङ्क": "a ng k a",
            "सन्दर्भ": "s a n d a r bh a",
            "हंस": "h a n s a",
            "दंश": "d a n s a",
        }
        for w, exp in expected.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"Mismatch for {w}: got {got!r}, expected {exp!r}")

    def test_sentence_context_homographs(self) -> None:
        """Pure neural 3-word context Conformer must disambiguate 2-character homographs in sentences."""
        cases = [
            ("मीठो धुन बज्यो।", "धुन", "dh u n"),
            ("हात धुन गएँ।", "धुन", "dh u n a"),
            ("बाँसुरीको धुन सुन्दा राम्रो लाग्छ।", "धुन", "dh u n"),
            ("भाँडा धुन सकियो।", "धुन", "dh u n a"),
            ("आय कर तिर्नुपर्छ।", "कर", "k a r"),
            ("यो काम कर।", "कर", "k a r a"),
            ("शुद्ध सुन महँगो छ।", "सुन", "s u n"),
            ("मेरो कुरा सुन।", "सुन", "s u n a"),
            ("रात्रि बस आयो।", "बस", "b a s"),
            ("यहाँ चुपचाप बस।", "बस", "b a s a"),
            ("प्रहरी बल प्रयोग भयो।", "बल", "b a l"),
            ("आगो बल।", "बल", "b a l a"),
            ("अर्काको भर पर्छ।", "भर", "bh a r"),
            ("पानी भर।", "भर", "bh a r a"),
            ("आजको दिन रमाइलो छ।", "दिन", "d i n"),
            ("पैसा दिन गएँ।", "दिन", "d i n a"),
            ("चराको पर खस्यो।", "पर", "p a r"),
            ("उहाँ पर बस्नुहुन्छ।", "पर", "p a r a"),
            ("उनी रुन थालिन्।", "रुन", "r u n a"),
            ("आगो छुन पाइँदैन।", "छुन", "ch u n a"),
            # V2 5-word + dual-head (schwa + va) upgrades:
            ("तिमी अब चुपचाप बस र मेरो कुरा सुन।", "बस", "b a s a"),
            ("तिमी अब चुपचाप बस र मेरो कुरा सुन।", "सुन", "s u n a"),
            ("छिटो पानी भर र भित्र आऊ।", "भर", "bh a r a"),
            ("उनको लेख पत्रिकामा छापियो।", "लेख", "l e kh"),
            ("यहाँ नाम लेख।", "लेख", "l e kh a"),
            ("कापीमा उत्तर लेख र देखाऊ।", "लेख", "l e kh a"),
            ("अलि वर आऊ।", "वर", "w a r a"),
            ("अलि वर सर्नुहोस्।", "वर", "w a r a"),
            ("दुलहा वर आयो।", "वर", "b a r"),
            ("बिहेमा वर र बधू आए।", "वर", "b a r"),
            ("ऊ नडराई अघि सर।", "सर", "s a r a"),
            ("हाम्रो सर विद्यालय आउनुभयो।", "सर", "s a r"),
        ]
        for sent, target, exp in cases:
            out = dict(self.model.phonemize_sentence(sent))
            self.assertIn(target, out, f"Target {target!r} missing in sentence {sent!r}")
            got = " ".join(out[target])
            self.assertEqual(
                got, exp, f"Homograph mismatch for {target!r} in {sent!r}: got {got!r}, expected {exp!r}"
            )

    def test_v6_unseen_compounds_and_loans(self) -> None:
        """Word Core V6 generalization on English loan compounds, conjunct clusters, -वासी, and जन+vowel."""
        expected = {
            "स्मार्टवाच": "s m a: r T w a: c",
            "भ्वाइसमेल": "bh w a: i s m e l",
            "भ्वाइसकल": "bh w a: i s k a l",
            "अन्डरग्राउन्ड": "a n D a r g r a: u n D",
            "मास्टरप्लान": "m a: s T a r p l a: n",
            "हेलिकप्टर": "h e l i k a p T a r",
            "देशवासी": "d e s b a: s i",
            "नगरवासी": "n a g a r b a: s i",
            "नेपालवासी": "n e p a: l b a: s i",
            "वनवासी": "b a n b a: s i",
            "स्वर्गवासी": "s w a r g a b a: s i",
            "जनआन्दोलन": "j a n a a: n d o l a n",
            "जनअधिकार": "j a n a a dh i k a: r",
            "जनअपेक्षा": "j a n a a p e k ch y a:",
            "जनउभार": "j a n a u bh a: r",
            "जनएकता": "j a n a e k t a:",
            "उपआयुक्त": "u p a a: y u k t a",
            "नवआगन्तुक": "n a b a a: g a n t u k",
            "स्वअध्ययन": "s w a a dh y a y a n",
        }
        for w, exp in expected.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"V6 unseen mismatch for {w}: got {got!r}, expected {exp!r}")

    def test_numerals_hyphens_and_long_words(self) -> None:
        """Numerals/ordinals, decimals, times, symbols, phones, fractions, Indic names, and >48-char inputs."""
        from nspc.core import inventory

        expected = {
            "१४औँ": "c au dh a au~",
            "३१औँ": "e k t t i s au~",
            "१५औँ": "p a n dh r a au~",
            "२०८१": "d u i h a j a: r e k a: s i",
            "१००को": "e k s a y a k o",
            "१,००,०००": "e k l a: kh",
            "२.५": "d u i d a s a m a l a b p a:~ c",
            "१०:३०": "d a s b a j e r a t i s",
            "१०:००": "d a s b a j e",
            "७५%": "p a c a h a t t a r p r a t i s a t",
            "१२.५%": "b a: h r a d a s a m a l a b p a:~ c p r a t i s a t",
            "-५": "m a: i n a s p a:~ c",
            "-१२.५": "m a: i n a s b a: h r a d a s a m a l a b p a:~ c",
            "+९७७": "p l a s n au s a y a s a t h a t t a r",
            "रु.५००": "r u p ai y a:~ p a:~ c s a y a",
            "रु.१,००,०००": "r u p ai y a:~ e k l a: kh",
            "रू.२५०": "r u p ai y a:~ d u i s a y a p a c a: s",
            "$100": "D a l a r e k s a y a",
            "९८४१२३४५६७": "n au a: Th c a: r e k d u i t i n c a: r p a:~ c ch a s a: t",
            "०१-४२२१२३४": "s u n y a e k c a: r d u i d u i e k d u i t i n c a: r",
            "२/३": "d u i b a T T a: t i n",
            "२०८१/८२": "d u i h a j a: r e k a: s i b a y a: s i",
            "२०८१-०५-१२": "d u i h a j a: r e k a: s i p a:~ c b a: h r a",
            "एन.आर.एन.": "e n a: r e n",
            "डा.": "D a:",
            "अाइल्यान्ड": "a: i l y a: n D",
            "अोर्लिन्स": "o r l i n s",
            "Laxmi": "l a k s m i",
            "bank": "b ai ng k",
            "Ghimire": "gh i m i r e",
            "Adhikari": "a dh i k a: r i",
            "Dhungana": "Dh u ng g a: n a:",
            "Koirala": "k o i r a: l a:",
            "COVID-19": "k o bh i D u n n a: i s",
            "खेल-कुद": "kh e l k u d",
            "काठमाडौँ-पोखरा": "k a: Th m a: D au~ p o kh a r a:",
        }
        for w, exp in expected.items():
            toks = self.model.phonemize_word(w)
            self.assertTrue(inventory.validate_sequence(toks), f"Invalid phone token in {w}: {toks}")
            got = " ".join(toks)
            self.assertEqual(got, exp, f"Mismatch for {w}: got {got!r}, expected {exp!r}")

        # Sentence-level lookahead: no duplicate बजे, standalone रु. -> रुपैयाँ, and valid IPA output
        s_baje = dict(self.model.phonemize_sentence("बैठक १०:३० बजे सुरु हुन्छ।"))
        self.assertEqual(" ".join(s_baje["१०:३०"]), "d a s t i s")
        self.assertEqual(" ".join(s_baje["बजे"]), "b a j e")
        s_ru = dict(self.model.phonemize_sentence("मूल्य रु. ५०० हो।"))
        self.assertEqual(" ".join(s_ru["रु."]), "r u p ai y a:~")
        ipa_pair = dict(self.model.phonemize_sentence_ipa("अलि वर आऊ।"))
        self.assertEqual(ipa_pair["वर"], "w ə r ə")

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
