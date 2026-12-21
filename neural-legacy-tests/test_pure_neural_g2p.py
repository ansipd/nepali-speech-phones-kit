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

        # Sentence-level lookahead: no duplicate बजे, standalone रु./Rs./NRs. -> रुपैयाँ, and valid IPA output
        s_baje = dict(self.model.phonemize_sentence("बैठक १०:३० बजे सुरु हुन्छ।"))
        self.assertEqual(" ".join(s_baje["१०:३०"]), "d a s t i s")
        self.assertEqual(" ".join(s_baje["बजे"]), "b a j e")
        s_ru = dict(self.model.phonemize_sentence("मूल्य रु. ५०० हो।"))
        self.assertEqual(" ".join(s_ru["रु."]), "r u p ai y a:~")
        s_rs = dict(self.model.phonemize_sentence("मूल्य Rs. 500 र NRs. 1,000 हो।"))
        self.assertEqual(" ".join(s_rs["Rs."]), "r u p ai y a:~")
        self.assertEqual(" ".join(s_rs["NRs."]), "r u p ai y a:~")
        ipa_pair = dict(self.model.phonemize_sentence_ipa("अलि वर आऊ।"))
        self.assertEqual(ipa_pair["वर"], "w ə r ə")

        # V7 front-end upgrades: temperatures, ranges, math, tech alphanumerics, URLs/emails, ZWSP, emoji filtering
        fe_cases = {
            "-5°C": "m a: i n a s p a:~ c D i g r i s e l s i y a s",
            "३७.५°C": "s ai~ t i s d a s a m a l a b p a:~ c D i g r i s e l s i y a s",
            "10-20%": "d a s d e kh i b i s p r a t i s a t",
            "५+३=८": "p a:~ c p l a s t i n b a r a: b a r a: Th",
            "किमी/घण्टा": "k i m i p r a t i gh a N T a:",
            "Wi-Fiमा": "w a: i ph a: i m a:",
            "5G": "p a:~ c j i",
            "4K": "c a: r k e",
            "USB-C": "y u e s b i s i",
            "1st": "p a h i l o",
            "10th": "d a s au~",
            "९८४१-२३४५६७": "n au a: Th c a: r e k d u i t i n c a: r p a:~ c ch a s a: t",
            "+९७७-९८४१२३४५६७": "p l a s n au s a: t s a: t n au a: Th c a: r e k d u i t i n c a: r p a:~ c ch a s a: t",
            "नेपाल\u200bको": "n e p a: l k o",
            "Poudyal": "p au D y a: l",
            "Niraula": "n i r au l a:",
            "Dhading": "dh a: d i ng",
            "Syangja": "s y a: ng j a:",
            "NRBको": "e n a: r b i k o",
        }
        for raw, exp in fe_cases.items():
            out = self.model.phonemize_sentence(raw)
            self.assertEqual(len(out), 1, f"Unexpected token split for {raw}: {out}")
            self.assertEqual(" ".join(out[0][1]), exp, f"Front-end mismatch for {raw}")
        self.assertEqual([w for w, _ in self.model.phonemize_sentence("नेपाल 🇳🇵")], ["नेपाल"])

        # V7 Word Core & Context V3 regression pins (no noun false-positives + dual लेख + unseen imperatives)
        v7_words = {
            "एक्सरे": "e k s r e",
            "लाइभस्ट्रिम": "l a: i bh s T r i m",
            "मल्टिनेसनल": "m a l T i n e s a n a l",
            "अक्षमता": "a ch y a m a t a:",
            "अक्षरशः": "a ch y a r a s a",
            "इन्फ्लुएन्सर": "i n ph l u e n s a r",
            "वाग्ले": "w a: g l e",
            "फर्क": "ph a r k a",
        }
        for w, exp in v7_words.items():
            self.assertEqual(" ".join(self.model.phonemize_word(w)), exp, f"V7 word mismatch for {w}")

        for sent, tgt, exp in [
            ("यहाँ मेरो घर छ।", "घर", "gh a r"),
            ("तिमी मेरो घर जाऊ।", "घर", "gh a r"),
            ("लामो दौड सकियो।", "दौड", "d au D"),
            ("मेरो सोच फरक छ।", "सोच", "s o c"),
            ("तिमी राम्ररी सोच।", "सोच", "s o c a"),
            ("हाम्रो भेट भयो।", "भेट", "bh e T"),
            ("तिमी उसलाई भेट।", "भेट", "bh e T a"),
            ("तिमी गाडी रोक।", "रोक", "r o k a"),
            ("तिमी घर फर्क।", "फर्क", "ph a r k a"),
            ("तिमी ढोका थुन।", "थुन", "th u n a"),
        ]:
            out = dict(self.model.phonemize_sentence(sent))
            self.assertEqual(" ".join(out[tgt]), exp, f"V3 context mismatch for {tgt!r} in {sent!r}")

        dual = self.model.phonemize_sentence("तिमी आजै एउटा छोटो लेख लेख अनि घर फर्क।")
        lekh_outs = [" ".join(p) for w, p in dual if w == "लेख"]
        self.assertEqual(lekh_outs, ["l e kh", "l e kh a"])

        long_word = "नेपालराष्ट्रियविश्वविद्यालयअनुसन्धानकेन्द्रप्रमुखहरू"
        self.assertGreater(len(long_word), pna.MAX_WORD_LEN)
        long_phones = self.model.phonemize_word(long_word)
        self.assertGreater(len(long_phones), 20, "Expected non-empty phones for >48-char input")

    def test_v8_word_core_context_v4_and_frontend_pins(self) -> None:
        """V8 Word Core, Context V4, and Front-End/Unicode/Romanized regression pins."""
        # 1) Word Core V8: anusvara homorganic n/ng, English un- closure, loan seams, native compounds/क्ष/व/ड़
        v8_words = {
            "संचालन": "s a n c a: l a n",
            "संजाल": "s a n j a: l",
            "संतुलन": "s a n t u l a n",
            "संदेश": "s a n d e s",
            "प्रशंसनीय": "p r a s a n s a n i y a",
            "संहार": "s a ng h a: r",
            "संज्ञा": "s a ng g y a:",
            "संरक्षण": "s a m r a ch y a N",
            "संशोधन": "s a m s o dh a n",
            "अनकन्डिसनल": "a n k a n D i s a n a l",
            "अनसब्सक्राइब": "a n s a b s k r a: i b",
            "अनइन्स्टल": "a n i n s T a l",
            "अनफ्लुएन्ट": "a n ph l u e n T",
            "अनब्लक": "a n b l a k",
            "थम्बनेल": "th a m b n e l",
            "किकस्टार्ट": "k i k s T a: r T",
            "हाइपरइन्फ्लेसन": "h a: i p a r i n ph l e s a n",
            "वर्कआउट": "w a r k a: u T",
            "टिकटकको": "T i k T a k k o",
            "पावरब्याङ्क": "p a: w a r b y a: ng k",
            "ब्यान्डविथ": "b y a: n D w i th",
            "गुडविल": "g u D w i l",
            "काभ्रेपलाञ्चोक": "k a: bh r e p a l a: n c o k",
            "अतिशयोक्ति": "a t i s a y o k t i",
            "मृगतृष्णा": "m ri g a t ri s N a:",
            "उपकुलपति": "u p a k u l a p a t i",
            "पारदर्शिता": "p a: r d a r s i t a:",
            "सृजनशीलता": "s ri j a n s i l t a:",
            "अनपेक्षित": "a n a p e ch y i t",
            "अपेक्षित": "a p e ch y i t",
            "उपेक्षित": "u p e ch y i t",
            "वाग्लेजी": "w a: g l e j i",
            "वाल्मिकी": "b a: l m i k i",
            "व्यारेजका": "b y a: r e j k a:",
            "ड़": "D a",
        }
        for w, exp in v8_words.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"V8 word mismatch for {w}: got {got!r}, expected {exp!r}")

        # 2) Context V4: comma/excl imperatives vs vocatives, verbless clauses, negated imperatives, तर/किन preservation
        v4_ctx = [
            ("बस, म अहिले आउँछु।", 0, "b a s a"),
            ("सुन, मेरो कुरा सुन।", 0, "s u n a"),
            ("हेर, आकाशमा इन्द्रेणी छ।", 0, "h e r a"),
            ("उठ!", 0, "u Th a"),
            ("राम, यता आऊ।", 0, "r a: m"),
            ("सर, यता आऊ।", 0, "s a r"),
            ("यो मेरो घर।", 2, "gh a r"),
            ("मेरो नाम राम।", 2, "r a: m"),
            ("यो मेरो बस।", 2, "b a s"),
            ("तिमी यहाँ नबस।", 2, "n a b a s a"),
            ("तिमी झूट नबोल।", 2, "n a b o l a"),
            ("बाहिर एक्लै नहिँड।", 2, "n a h i~ D a"),
            ("तिमी अब नफर्क।", 2, "n a ph a r k a"),
            ("तिमी यस्तो नगर।", 2, "n a g a r a"),
            ("यो नगर सुन्दर छ।", 1, "n a g a r"),
            ("म गएँ तर ऊ आएन।", 2, "t a r a"),
            ("तिमी किन आयौ?", 1, "k i n a"),
            ("बारीमा बिरुवा रोप।", 2, "r o p a"),
            ("तिमी लुगा धुव।", 2, "dh u w a"),
            ("छिटो घर हिँड।", 2, "h i~ D a"),
        ]
        for sent, idx, exp in v4_ctx:
            out = self.model.phonemize_sentence(sent)
            got = " ".join(out[idx][1])
            self.assertEqual(got, exp, f"V4 context mismatch in {sent!r}[{idx}]: got {got!r}, expected {exp!r}")

        # 3) Front-End, Unicode bidi/fullwidth, SI units, phones, currency, math, Romanized Nepali names
        v8_fe = {
            "-₹250": "m a: i n a s r u p ai y a:~ d u i s a y a p a c a: s",
            "500₹": "p a:~ c s a y a r u p ai y a:~",
            "$1.5M": "D a l a r e k d a s a m a l a b p a:~ c m i l i y a n",
            "$2B": "D a l a r d u i b i l i y a n",
            "+977-1-4221234": "p l a s n au s a: t s a: t e k c a: r d u i d u i e k d u i t i n c a: r",
            "01-422-1234": "s u n y a e k c a: r d u i d u i e k d u i t i n c a: r",
            "25 km/h": "p a c c i s | k i l o m i T a r p r a t i gh a N T a:",
            "100 Mbps": "e k s a y a | e m b i p i e s",
            "2.4 GHz": "d u i d a s a m a l a b c a: r | g i g a: h a r j",
            "500 mL": "p a:~ c s a y a | m i l i l i T a r",
            "ChatGPTले": "c y a: T j i p i T i l e",
            "e-Sewaमा": "i s e w a: m a:",
            "Node.js": "n o D j e e s",
            "C++": "s i p l a s p l a s",
            "C#": "s i s a: r p",
            "1,000-2,000": "e k h a j a: r d e kh i d u i h a j a: r",
            "100-50=50": "e k s a y a m a: i n a s p a c a: s b a r a: b a r p a c a: s",
            "2x+3=7": "d u i e k s p l a s t i n b a r a: b a r s a: t",
            "नेपाल\u200fको": "n e p a: l k o",
            "ＮＥＰＡＬ": "n e p a: l",
            "Sherchan": "s e r c a n",
            "Thakali": "th a k a: l i",
            "Thapaliya": "th a p l i y a:",
            "Pangeni": "p a ng g e n i",
            "Tamghas": "t a m gh a: s",
            "Lama": "l a: m a:",
        }
        for raw, exp in v8_fe.items():
            out = self.model.phonemize_sentence(raw)
            got = " | ".join(" ".join(p) for _, p in out)
            self.assertEqual(got, exp, f"V8 front-end mismatch for {raw!r}: got {got!r}, expected {exp!r}")

        # Phone lookahead "+977 9841234567" vs standalone "+९७७"
        p_cc = self.model.phonemize_sentence("+977 9841234567")
        self.assertEqual(" ".join(p_cc[0][1]), "p l a s n au s a: t s a: t")
        self.assertEqual(" ".join(p_cc[1][1]), "n au a: Th c a: r e k d u i t i n c a: r p a:~ c ch a s a: t")
        p_std = self.model.phonemize_sentence("+९७७")
        self.assertEqual(" ".join(p_std[0][1]), "p l a s n au s a y a s a t h a t t a r")

    def test_v9_and_context_v5_adversarial_pins(self) -> None:
        """V9 Word Core, Context V5 (noun lists, quotes, indirect speech, genitive Qs), and case-sensitive units/slashes."""
        v9_words = {
            "पारस्परिक": "p a: r a s p a r i k",
            "फुलस्ट्याक": "ph u l s T y a: k",
            "डेभअप्स": "D e bh a p s",
            "डिप्लोयमेन्ट": "D i p l o y m e n T",
            "विकिपिडिया": "w i k i p i D i y a:",
            "विजेट": "w i j e T",
            "वाह": "w a: h a",
            "ऋग्वेद": "ri g b e d",
            "नेदरल्याण्डको": "n e d a r l y a: N D k o",
        }
        for w, exp in v9_words.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"V9 word mismatch for {w}: got {got!r}, expected {exp!r}")

        v5_ctx = [
            ("बस, ट्रक, कार र मोटरसाइकल चले।", 0, "b a s"),
            ("सुन, चाँदी र हीरा महँगो छन्।", 0, "s u n"),
            ("खेल, संगीत र कला आवश्यक छन्।", 0, "kh e l"),
            ("कर, भ्याट र शुल्क तिर्नुपर्छ।", 0, "k a r"),
            ("बस, म चिया ल्याउँछु।", 0, "b a s a"),
            ("सुन, एउटा कुरा भन्छु।", 0, "s u n a"),
            ('"यहाँ बस" उसले भन्यो।', 1, "b a s a"),
            ('"चुपचाप सुन!" आमाले भनिन्।', 1, "s u n a"),
            ("उसले मलाई यहाँ बस भन्यो।", 3, "b a s a"),
            ("आमाले बाहिर नहिँड भन्नुभयो।", 2, "n a h i~ D a"),
            ("गुरुले सत्य बोल भन्नुभयो।", 2, "b o l a"),
            ("त्यो के को सुन?", 3, "s u n"),
            ("यो कुन बस?", 2, "b a s"),
            ("तिमी बल फ्याँक।", 2, "ph y a:~ k a"),
            ("तिमी माटो खन।", 2, "kh a n a"),
            ("तिमी कुरा बुझ।", 2, "b u jh a"),
            ("तिमी मलाई चिन।", 2, "c i n a"),
            ("तिमी बाटो सोध।", 2, "s o dh a"),
        ]
        for sent, idx, exp in v5_ctx:
            out = self.model.phonemize_sentence(sent)
            got = " ".join(out[idx][1])
            self.assertEqual(got, exp, f"V5 context mismatch in {sent!r}[{idx}]: got {got!r}, expected {exp!r}")

        v9_fe = {
            "AI/ML": "e a: i e m e l",
            "CMको": "s i e m k o",
            "500 mL": "p a:~ c s a y a | m i l i l i T a r",
            "500 m": "p a:~ c s a y a | m i T a r",
            "VATसहित": "bh y a: T s a h i t",
            "PANनम्बर": "p y a: n n a m b a r",
            "SIMकार्ड": "s i m k a: r D",
            "आमा/बुबा": "a: m a: b u b a:",
            "दिन/रात": "d i n r a: t",
            "किमी/घण्टा": "k i m i p r a t i gh a N T a:",
            "5*6=30": "p a:~ c g u N a: ch a b a r a: b a r t i s",
            "a+b=c": "e p l a s b i b a r a: b a r s i",
            "10^6": "d a s p a: w a r ch a",
            "2:3": "d u i a n u p a: t t i n",
            "~500": "l a g bh a g p a:~ c s a y a",
            "Phewa": "ph e w a:",
            "Annapurna": "a n n a p u r N a",
            "Gandaki": "g a N D a k i",
            "Malla": "m a l l a",
            "Rana": "r a: N a:",
        }
        for raw, exp in v9_fe.items():
            out = self.model.phonemize_sentence(raw)
            got = " | ".join(" ".join(p) for _, p in out)
            self.assertEqual(got, exp, f"V9 front-end mismatch for {raw!r}: got {got!r}, expected {exp!r}")

    def test_v10_and_context_v6_stress_fixes(self) -> None:
        """V10 Word Core, Context V6 (VSO imperatives, infinitives, particles, hard negatives), Front-End & IPA fixes."""
        v10_words = {
            "स्पेशलिष्ट": "s p e s a l i s T",
            "जर्नलिष्ट": "j a r n a l i s T",
            "आर्टिष्ट": "a: r T i s T",
            "साइन्टिष्ट": "s a: i n T i s T",
            "टुरिष्ट": "T u r i s T",
            "डेन्टिष्ट": "D e n T i s T",
            "लिष्ट": "l i s T",
            "अप्थाल्मोलोजिष्ट": "a p th a: l m o l o j i s T",
            "फ्रस्ट": "ph r a s T",
            "क्रस्ट": "k r a s T",
            "पर्माफ्रस्ट": "p a r m a: ph r a s T",
            "फर्म": "ph a r m",
            "किंग": "k i ng",
            "धर्म": "dh a r m a",
            "कष्ट": "k a s T a",
            "ब्रह्माण्ड": "b r a h m a: N D a",
            "ग्रन्थ": "g r a n th a",
            "गुरुग्रन्थ": "g u r u g r a n th a",
            "दौडन": "d au D a n a",
            "बेखबर": "b e kh a b a r",
            "बेकसुर": "b e k a s u r",
            "बदनाम": "b a d n a: m",
            "नेटवर्किङ": "n e T w a r k i ng",
            "मिडफिल्डर": "m i D ph i l D a r",
            "कर्नरकिक": "k a r n a r k i k",
            "एक्सचेञ्ज": "e k s c e n j",
            "वर्ल्डलिंकद्वारा": "w a r l D l i ng k d w a: r a:",
            "झिमझिम": "jh i m jh i m",
            "खचमच": "kh a c m a c",
            "इटहरी": "i T a h a r i",
            "वाग्ले": "w a: g l e",
            "विस्की": "w i s k i",
            "वल्लो": "w a l l o",
            "वल्तिर": "w a l t i r a",
            "श्रृङ्खला": "s ri ng kh a l a:",
            "तीक्ष्ण": "t i ch N a",
        }
        for w, exp in v10_words.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"V10 word mismatch for {w}: got {got!r}, expected {exp!r}")

        v6_ctx = [
            ("बस तिमी यहाँ।", 0, "b a s a"),
            ("सुन मेरो कुरा।", 0, "s u n a"),
            ("हेर त्यो दृश्य।", 0, "h e r a"),
            ("रोक त्यो गाडी।", 0, "r o k a"),
            ("खोल यो ढोका।", 0, "kh o l a"),
            ("राख त्यो झोला।", 0, "r a: kh a"),
            ("भन साँचो कुरा।", 0, "bh a n a"),
            ("पढ राम्ररी।", 0, "p a Dh a"),
            ("तिम्रो कुरा खास।", 2, "kh a: s"),
            ("दुवै रङ समान।", 2, "s a m a: n"),
            ("सबै कुरा ठिक।", 2, "Th i k"),
            ("१/२ भाग, ३/४ कप।", 1, "bh a: g"),
            ("C# कोड।", 1, "k o D"),
            ("भात खान आऊ।", 1, "kh a: n a"),
            ("पानी खान मन लाग्यो।", 1, "kh a: n a"),
            ("कोइला खान बन्द भयो।", 1, "kh a: n"),
            ("घर जान सकिनँ।", 1, "j a: n a"),
            ("तिमी घर जान तयार छौ?", 2, "j a: n a"),
            ("मेरो जान बच्यो।", 1, "j a: n"),
            ("ऊ दौडन थाल्यो।", 1, "d au D a n a"),
            ("ढोका खोल है।", 1, "kh o l a"),
            ("किताब पढ त।", 1, "p a Dh a"),
            ("मेरो मान राख।", 1, "m a: n"),
            ("मेरो मान राख।", 2, "r a: kh a"),
        ]
        for sent, idx, exp in v6_ctx:
            out = self.model.phonemize_sentence(sent)
            got = " ".join(out[idx][1])
            self.assertEqual(got, exp, f"V6 context mismatch in {sent!r}[{idx}]: got {got!r}, expected {exp!r}")

        v10_fe = {
            "CO₂": "s i o d u i",
            "H₂O": "e c d u i o",
            "1.5e-3": "e k d a s a m a l a b p a:~ c i m a: i n a s t i n",
            "±5%": "p l a s m a: i n a s p a:~ c p r a t i s a t",
            "10 m/s": "d a s | m i T a r p r a t i s e k e n D",
            "m²": "m i T a r s k w a: y a r",
            "A+": "e p l a s",
            "B-": "b i m a: i n a s",
            "Dr. Sharma": "D a: k T a r | s a r m a:",
            "Mr. Thapa": "m i s T a r | th a: p a:",
            "Mrs. Gurung": "m i s e s | g u r u ng",
            "Prof. Rai": "p r o ph e s a r | r a: i",
            "वडा नं. ३२": "w a D a: | n a m b a r | b a t t i s",
            "१०—२०": "d a s d e kh i b i s",
            "भाग IV": "bh a: g | c a: r",
            "कक्षा X": "k a k ch y a: | d a s",
            "अध्याय IX": "a dh y a: y a | n au",
            "नेपाल(काठमाडौँ)": "n e p a: l | k a: Th m a: D au~",
            "काठमाडौँ:नेपाल": "k a: Th m a: D au~ | n e p a: l",
            "के?किन?कहाँ?": "k e | k i n a | k a h a:~",
        }
        for raw, exp in v10_fe.items():
            out = self.model.phonemize_sentence(raw)
            got = " | ".join(" ".join(p) for _, p in out)
            self.assertEqual(got, exp, f"V10 front-end mismatch for {raw!r}: got {got!r}, expected {exp!r}")

        # IPA mapping consistency: a~ -> ə̃ and ri -> r i
        ipa = dict(self.model.phonemize_sentence_ipa("अँध्यारो ऋषि सकिनँ।"))
        self.assertEqual(ipa["अँध्यारो"], "ə̃ d̪ʱ j aː r o")
        self.assertEqual(ipa["ऋषि"], "r i s i")
        self.assertEqual(ipa["सकिनँ"], "s ə k i n ə̃")

    def test_v11_and_context_v7_stress_fixes(self) -> None:
        """V11 Word Core, Context V7 (neg imperatives, cognates, infinitives, zero w->b leakage), Front-End & Mixed-Script."""
        v11_words = {
            "ॐ": "o m",
            "नमः": "n a m a",
            "आर्म": "a: r m",
            "वर्क": "w a r k",
            "वर्कसप": "w a r k s a p",
            "कस्टमर": "k a s T a m a r",
            "कर्जदार": "k a r j a d a: r",
            "स्वावलम्बी": "s w a: w a l a m b i",
            "अनभिज्ञ": "a n a bh i g y a",
            "भारद्वाज": "bh a: r a d w a: j",
            "ढेर": "Dh e r",
            "प्राइभेट": "p r a: i bh e T",
            "फेवाताल": "ph e w a: t a: l",
            "वाशिंगटन": "w a: s i ng T a n",
            "मृग": "m ri g",
        }
        for w, exp in v11_words.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"V11 word mismatch for {w}: got {got!r}, expected {exp!r}")

        v7_ctx = [
            # Negative imperatives
            ("त्यो नलेख।", 1, "n a l e kh a"),
            ("ठूलो स्वरमा नबोल।", 2, "n a b o l a"),
            ("आशा नछोड।", 1, "n a ch o D a"),
            ("सडकमा नखेल।", 1, "n a kh e l a"),
            ("गलत कुरा नसुन।", 2, "n a s u n a"),
            # Broad imperatives
            ("तिमी अब सुत।", 2, "s u t a"),
            ("तल झर।", 1, "jh a r a"),
            ("प्रश्न सोध।", 1, "s o dh a"),
            ("यो हात समात।", 2, "s a m a: t a"),
            ("किताब खोज।", 1, "kh o j a"),
            ("बत्ती बाल।", 1, "b a: l a"),
            ("उसको बाल कालो छ।", 1, "b a: l"),
            # Cognate objects / double homographs
            ("राम्रो खेल खेल।", 1, "kh e l"),
            ("राम्रो खेल खेल।", 2, "kh e l a"),
            ("नयाँ खोज खोज।", 1, "kh o j"),
            ("नयाँ खोज खोज।", 2, "kh o j a"),
            ("यो खोल खोल।", 1, "kh o l"),
            ("यो खोल खोल।", 2, "kh o l a"),
            ("बस भित्र बस।", 0, "b a s"),
            ("बस भित्र बस।", 2, "b a s a"),
            ("सुनको कुरा सुन।", 2, "s u n a"),
            ("धेरै दिन दिन सकिँदैन।", 1, "d i n"),
            ("धेरै दिन दिन सकिँदैन।", 2, "d i n a"),
            # Infinitives vs nouns & homographs
            ("लुगा धुन पर्छ।", 1, "dh u n a"),
            ("अन्तिम दिन आयो।", 1, "d i n"),
            ("शाहरुख खान आए।", 1, "kh a: n"),
            ("दूधको तर मीठो छ।", 1, "t a r"),
            ("वर पर बस।", 0, "w a r a"),
            ("वर पर बस।", 1, "p a r a"),
            ("वर पर बस।", 2, "b a s a"),
            ("जोड र घटाउ सिकें।", 0, "j o D"),
            # Zero w->b leakage on multi-char व words
            ("हाम्रो जीवन सुन्दर छ।", 1, "j i w a n"),
            ("वार्ड नम्बर पाँच।", 0, "w a: r D"),
            ("वारेन बफेट धनी छन्।", 0, "w a: r e n"),
        ]
        for sent, idx, exp in v7_ctx:
            out = self.model.phonemize_sentence(sent)
            got = " ".join(out[idx][1])
            self.assertEqual(got, exp, f"V7 context mismatch in {sent!r}[{idx}]: got {got!r}, expected {exp!r}")

        v11_fe = {
            ".5": "d a s a m a l a b p a:~ c",
            "-.5": "m a: i n a s d a s a m a l a b p a:~ c",
            "x²+y²=z²": "e k s s k w a: y a r p l a s w a: i s k w a: y a r b a r a: b a r j e D s k w a: y a r",
            "2³=8": "d u i k y u b b a r a: b a r a: Th",
            "3.14×10⁸": "t i n d a s a m a l a b e k c a: r g u N a: d a s p a: w a r a: Th",
            "10⁻³": "d a s p a: w a r m a: i n a s t i n",
            "≥18": "b a Dh i w a: b a r a: b a r a Th a: r a",
            "≤50": "k a m w a: b a r a: b a r p a c a: s",
            "≠0": "b a r a: b a r n a bh a e k o s u n y a",
            "R&D": "a: r e n D D i",
            "F#": "e ph s a: r p",
            "180 µg/m³": "e k s a y a a s i | m a: i k r o g r a: m p r a t i m i T a r k y u b",
            "100kWh": "e k s a y a k i l o w a: T a: w a r",
            "500MW": "p a:~ c s a y a m e g a: w a: T",
            "220V": "d u i s a y a b i s bh o l T",
            "५कि.मि.": "p a:~ c k i l o m i T a r",
            "मो.नं.": "m o b a: i l n a m b a r",
            "PM₁₀": "p i e m d a s",
            "NaCl": "e n e s i e l",
            "CaCO₃": "s i e s i o t i n",
            "१औं": "p a h i l o",
            "२औं": "d o s r o",
            "३औं": "t e s r o",
            "४औं": "c au th o",
            "विश्वयुद्ध II": "b i s w a y u d dh a | d u i",
            "राजा वीरेन्द्र II": "r a: j a: | b i r e n d r a | d u i",
            "नेपाल,भारत,चीन": "n e p a: l | bh a: r a t | c i n",
            "नेपाल—भारत": "n e p a: l | bh a: r a t",
            "Pvt. Ltd.": "p r a: i bh e T | l i m i T e D",
            "No. 5": "n a m b a r | p a:~ c",
            "Machine Learning": "m e s i n | l a r n i ng",
            "engineering": "i n j i n i y a r i ng",
            "change": "c e n j",
            "admission": "e D m i s a n",
            "e-commerce": "i k a m a r s",
            "macOS": "m y a: k o e s",
            "NASAको": "n a: s a: k o",
            "SaaS": "s y a: s",
            "ra": "r a",
            "Sabai": "s a b ai",
            "thik": "Th i k",
            "sundar": "s u n d a r",
            "desh": "d e s",
        }
        for raw, exp in v11_fe.items():
            out = self.model.phonemize_sentence(raw)
            got = " | ".join(" ".join(p) for _, p in out)
            self.assertEqual(got, exp, f"V11 front-end mismatch for {raw!r}: got {got!r}, expected {exp!r}")

    def test_v12_and_context_v8_stress_fixes(self) -> None:
        """V12 Word Core (anusvara homorganic assimilation, व्ह-, -प्रुफ, infinitives, compounds), Context V8, Front-End & Mixed-Script."""
        v12_words = {
            # Anusvara homorganic assimilation across retroflex, palatal, dental, labial (including unseen derivatives)
            "मंच": "m a n c a",
            "घंटा": "gh a N T a:",
            "झंडा": "jh a N D a:",
            "पंडित": "p a N D i t",
            "खंड": "kh a N D a",
            "दंड": "d a N D a",
            "अंडा": "a N D a:",
            "ठंडा": "Th a N D a:",
            "संजोग": "s a n j o g",
            "संत": "s a n t a",
            "सुंदर": "s u n d a r",
            "आनंद": "a: n a n d a",
            "कंप": "k a m p a",
            "प्रारंभ": "p r a: r a m bh a",
            "स्तंभ": "s t a m bh a",
            "प्रचंडता": "p r a c a N D a t a:",
            "मंजूरी": "m a n j u r i",
            "सुंदरता": "s u n d a r t a:",
            # व्ह- loans, -प्रुफ, -एन्ड, -वेयर
            "व्हाट्सएप": "w h a: T s e p",
            "व्हाइट": "w h a: i T",
            "व्हेल": "w h e l",
            "व्हिस्की": "w h i s k i",
            "फायरप्रुफ": "ph a: y a r p r u ph",
            "बुलेटप्रुफ": "b u l e T p r u ph",
            "विकएन्ड": "w i k e n D",
            "फ्रन्टएन्ड": "ph r a n T e n D",
            "ग्रेडिएन्ट": "g r e D i e n T",
            "र्यान्समवेयर": "r y a: n s a m w e r",
            # Conjunct-stem & passive -न infinitives, imperatives, echo compounds & visarga
            "सम्झन": "s a m jh a n a",
            "बिर्सन": "b i r s a n a",
            "उत्रन": "u t r a n a",
            "सुध्रन": "s u dh r a n a",
            "बिग्रन": "b i g r a n a",
            "जोगिन": "j o g i n a",
            "भेटिन": "bh e T i n a",
            "बदलिन": "b a d a l i n a",
            "बिर्स": "b i r s a",
            "झस्कन": "jh a s k a n a",
            "भागदौड": "bh a: g d au D",
            "सोधपुछ": "s o dh p u ch",
            "रहनसहन": "r a h a n s a h a n",
            "बोलचाल": "b o l c a: l",
            "देखरेख": "d e kh r e kh",
            "हेरचाह": "h e r c a: h a",
            "खोजतलास": "kh o j t a l a: s",
            "निःसन्देह": "n i s a n d e h a",
        }
        for w, exp in v12_words.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"V12 word mismatch for {w}: got {got!r}, expected {exp!r}")

        v8_ctx = [
            ("दिन भर काम गरें।", 1, "bh a r"),
            ("खान बस्न राम्रो व्यवस्था छ।", 0, "kh a: n a"),
            ("उसको जालमा नपर।", 2, "n a p a r a"),
            ("अब बस, धेरै भयो।", 1, "b a s"),
            ("यो खेल जित।", 2, "j i t a"),
            ("नेपालको जित भयो।", 1, "j i t"),
            ("यो कुरा नबिर्स।", 2, "n a b i r s a"),
            ("नयाँ खोज।", 1, "kh o j"),
            ("लामो दौड।", 1, "d au D"),
            ("हार नमान।", 0, "h a: r"),
            ("हार नमान।", 1, "n a m a: n a"),
        ]
        for sent, idx, exp in v8_ctx:
            out = self.model.phonemize_sentence(sent)
            got = " ".join(out[idx][1])
            self.assertEqual(got, exp, f"V8 context mismatch in {sent!r}[{idx}]: got {got!r}, expected {exp!r}")

        v12_fe = {
            "120fps": "e k s a y a b i s e ph p i e s",
            "18+": "a Th a: r a p l a s",
            "100+": "e k s a y a p l a s",
            "IPv4": "a: i p i bh i c a: r",
            "IPv6": "a: i p i bh i ch a",
            "२०८१.०५.१२": "d u i h a j a: r e k a: s i p a:~ c b a: h r a",
            "2026.12.13": "d u i h a j a: r ch a b b i s b a: h r a t e h r a",
            "v2.5.1": "bh i d u i D a T p a:~ c D a T e k",
            "Maile": "m ai l e",
            "Timilai": "t i m i l a: i",
            "Tapaiko": "t a p a: i~ k o",
            "baje": "b a j e",
            "rahechha": "r a h e ch a",
            "sanchai": "s a n c ai",
            "laliguras": "l a: l i g u r a:~ s",
            "Raut": "r a: u t",
            "Tilicho": "t i l i c o",
            "Dahal": "d a: h a: l",
            "future": "ph y u c a r",
            "measure": "m e j a r",
            "pressure": "p r e s a r",
            "division": "D i bh i j a n",
            "explosion": "e k s p l o j a n",
            "essential": "e s e n s a l",
            "critique": "k r i T i k",
            "bridge": "b r i j",
            "knowledge": "n a l e j",
            "table": "T e b a l",
            "little": "l i T a l",
            "please": "p l i j",
            "backup": "b y a: k a p",
            "hardware": "h a: r D w e r",
            "psychology": "s a: i k o l o j i",
        }
        for raw, exp in v12_fe.items():
            out = self.model.phonemize_sentence(raw)
            got = " | ".join(" ".join(p) for _, p in out)
            self.assertEqual(got, exp, f"V12 front-end/mixed-script mismatch for {raw!r}: got {got!r}, expected {exp!r}")

    def test_v13_and_context_v9_stress_fixes(self) -> None:
        """V13 Word Core (पुनर्+vowel, -दार/-दाता/-शाली, गैर+, डाय-, -जम्पिङ/-डम), Context V9, Front-End & Romanized Nepali."""
        v13_words = {
            "पुनरागमन": "p u n a r a: g a m a n",
            "पुनरावेदन": "p u n a r a: b e d a n",
            "पुनरावलोकन": "p u n a r a: b a l o k a n",
            "पुनर्मूल्याङ्कन": "p u n a r m u l y a: ng k a n a",
            "मतदार": "m a t d a: r",
            "मतदाता": "m a t d a: t a:",
            "गौरवशाली": "g au r a b s a: l i",
            "प्रभावशाली": "p r a bh a: b s a: l i",
            "गैरआवासीय": "g ai r a: w a: s i y a",
            "डायग्नोस्टिक": "D a: y a g n o s T i k",
            "डायग्नोसिस": "D a: y a g n o s i s",
            "डायबिटिज": "D a: y a b i T i j",
            "डायलाइसिस": "D a: y a l a: i s i s",
            "बन्जीजम्पिङ": "b a n j i j a m p i ng",
            "एम्सटर्डम": "e m s T a r D a m",
            "रोटर्डम": "r o T a r D a m",
            "फ्रिडम": "ph r i D a m",
            "किङडम": "k i ng D a m",
            "विजडम": "b i j D a m",
            "पुनरागमनले": "p u n a r a: g a m a n l e",
            "किङडममा": "k i ng D a m m a:",
        }
        for w, exp in v13_words.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"V13 word mismatch for {w}: got {got!r}, expected {exp!r}")

        v9_ctx = [
            ("चियामा चिनी हाल।", 2, "h a: l a"),
            ("खेतमा मल हाल।", 2, "h a: l a"),
            ("तरकारीमा नुन हाल।", 2, "h a: l a"),
            ("अचारमा तेल हाल।", 2, "h a: l a"),
            ("मेरो हाल ठिक छ।", 1, "h a: l"),
            ("देशको हाल के छ?", 1, "h a: l"),
            ("नियम पाल।", 1, "p a: l a"),
            ("पाल टाँगेर बस्यौँ।", 0, "p a: l"),
            ("कापी निकाल र नाम लेख।", 1, "n i k a: l a"),
            ("चुप लाग र पाठ पढ।", 1, "l a: g a"),
            ("आफ्नो काममा लाग।", 2, "l a: g a"),
        ]
        for sent, idx, exp in v9_ctx:
            out = self.model.phonemize_sentence(sent)
            got = " ".join(out[idx][1])
            self.assertEqual(got, exp, f"V9 context mismatch in {sent!r}[{idx}]: got {got!r}, expected {exp!r}")

        v13_fe = {
            "10:00-12:00": "d a s b a j e d e kh i b a: h r a b a j e",
            "९:३०–११:३०": "n au b a j e r a t i s d e kh i e gh a: r a b a j e r a t i s",
            "10:00-12:00 बजे": "d a s b a j e d e kh i b a: h r a | b a j e",
            "300,000 km/s": "t i n l a: kh | k i l o m i T a r p r a t i s e k e n D",
            "₹500/kg": "r u p ai y a:~ p a:~ c s a y a p r a t i k i l o g r a: m",
            "Rs. 100/km": "r u p ai y a:~ | e k s a y a p r a t i k i l o m i T a r",
            "रु. ५००/महिना": "r u p ai y a:~ | p a:~ c s a y a p r a t i m a h i n a:",
            "E=mc²": "i b a r a: b a r e m s i s k w a: y a r",
            "Fe₂O₃": "e ph i d u i o t i n",
            "CaCO₃": "s i e s i o t i n",
            "SAARC UNESCO UNICEF FIFA": "s a: r k | y u n e s k o | y u n i s e ph | ph i ph a:",
            "8GB RAM र PIN": "a: Th j i b i | r y a: m | r a | p i n",
            "Ram le kitab padhyo": "r a: m | l e | k i t a: b | p a Dh y o",
            "e-banking real-time open-source end-to-end": "i b ai ng k i ng | r i y a l T a: i m | o p a n s o r s | e n D T u e n D",
            "usle tyasaile ahile hundaina": "u s l e | t y a s ai l e | a h i l e | h u~ d ai n a",
            "kheldaina gharsamma": "kh e l d ai n a | gh a r s a m m a",
        }
        for raw, exp in v13_fe.items():
            out = self.model.phonemize_sentence(raw)
            got = " | ".join(" ".join(p) for _, p in out)
            self.assertEqual(got, exp, f"V13 front-end/mixed-script mismatch for {raw!r}: got {got!r}, expected {exp!r}")

    def test_v16_and_context_v11_stress_fixes(self) -> None:
        """V16 Word Core (clean retroflex ण्ट/ण्ड loans, CVCVC+ता, -पन, -हीनता, -रूपमा, -स्तर, -ञ्ज), Context V11, and Front-End/Romanized morphology."""
        v16_words = {
            "पेमेण्ट": "p e m e N T",
            "एलीमेण्ट": "e l i m e N T",
            "ट्यालेण्ट": "T y a: l e N T",
            "म्यानेजमेण्ट": "m y a: n e j m e N T",
            "आइल्याण्ड": "a: i l y a: N D",
            "कपटता": "k a p a T t a:",
            "निकटता": "n i k a T t a:",
            "तटस्थता": "t a T a s th a t a:",
            "दयाहीनता": "d a y a: h i n t a:",
            "आर्थिकरूपमा": "a: r th i k r u p m a:",
            "सांस्कृतिकस्तर": "s a: n s k ri t i k s t a r",
            "दिगोपन": "d i g o p a n",
            "सतहत्तर": "s a t h a t t a r",
            "दशमलव": "d a s a m a l a b",
        }
        for w, exp in v16_words.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"V16 word mismatch for {w}: got {got!r}, expected {exp!r}")

        v11_ctx = [
            ("ओपन डोर", 1, "D o r"),
            ("आउटडोर गेम", 1, "g e m"),
            ("फुटबल गेम", 1, "g e m"),
            ("स्कुल बस", 1, "b a s"),
            ("घर बस", 1, "b a s a"),
            ("यहाँ बस", 1, "b a s a"),
            ("बस, धेरै बेर भयो।", 0, "b a s"),
            ("सरकारी निर्णयमा रोक लाग्यो।", 2, "r o k"),
            ("वैज्ञानिक खोज सफल भयो।", 1, "kh o j"),
            ("सबै पाहुनाहरू खान थाले।", 2, "kh a: n a"),
        ]
        for sent, idx, exp in v11_ctx:
            out = self.model.phonemize_sentence(sent)
            got = " ".join(out[idx][1])
            self.assertEqual(got, exp, f"V11 context mismatch in {sent!r}[{idx}]: got {got!r}, expected {exp!r}")

        v16_fe = {
            "open door": "o p a n | D o r",
            "outdoor game": "a: u T D o r | g e m",
            "pokharabata kathmandusamma": "p o kh a r a: b a: T a | k a: Th m a: D au~ s a m m a",
            "usle kitab lekhera pathayo": "u s l e | k i t a: b | l e kh e r a | p a Th a: y o",
            "F=ma": "e ph b a r a: b a r e m e",
            "p=mv": "p i b a r a: b a r e m bh i",
            "E=hf": "i b a r a: b a r e c e ph",
        }
        for raw, exp in v16_fe.items():
            out = self.model.phonemize_sentence(raw)
            got = " | ".join(" ".join(p) for _, p in out)
            self.assertEqual(got, exp, f"V16 front-end/mixed-script mismatch for {raw!r}: got {got!r}, expected {exp!r}")

    def test_v25_and_context_v16_phase2_fixes(self) -> None:
        """Phase-2 hardening: Word Core V25 (loan prefixes+postpositions, CVC-CVC reduplication, -नामा/-मय/-पति/-पसल, -ग्रन्थमा, क्षा+CVCV), Context V16 (VSO/adverb-SOV imperatives, comma noun lists, 2-word loan EOS stability), and Mixed-Script (r-controlled, o-as-ʌ, hard-g, silent-e soft c/g, -ng/-nk, doubled -le, Romanized tatsama+case)."""
        v25_words = {
            "इनबिल्ट": "i n b i l T",
            "इनबक्सतिर": "i n b a k s t i r a",
            "रिटर्नबाट": "r i T a r n b a: T a",
            "अन्डरवर्ल्ड": "a n D a r w a r l D",
            "अन्डरस्ट्यान्ड": "a n D a r s T y a: n D",
            "अन्डरस्कोर": "a n D a r s k o r",
            "टपटक": "T a p T a k",
            "तम्तरजम्तर": "t a m t a r j a m t a r",
            "हस्याङफस्याङ": "h a s y a: ng ph a s y a: ng",
            "मञ्जुरनामा": "m a n j u r n a: m a:",
            "कण्टकमय": "k a N T a k m a y a",
            "कैलाशपति": "k ai l a: s p a t i",
            "वेदग्रन्थमा": "b e d g r a n th a m a:",
            "महापन्थमा": "m a h a: p a n th a m a:",
            "चश्मापसलमा": "c a s m a: p a s a l m a:",
            "आँपबगैँचामा": "a:~ p b a g ai~ c a: m a:",
            "रक्षाकवचले": "r a k ch y a: k a b a c l e",
        }
        for w, exp in v25_words.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"V25 word mismatch for {w}: got {got!r}, expected {exp!r}")

        v16_ctx = [
            ("खोल त्यो बाकस छिटो।", 0, "kh o l a"),
            ("खोल त्यो बाकस छिटो।", 2, "b a: k a s"),
            ("गर त्यो काम अहिल्यै।", 0, "g a r a"),
            ("मेरो खातामा पैसा छिटो भर।", 4, "bh a r a"),
            ("सुन, चाँदी र हीरा महँगो हुन्छ।", 0, "s u n"),
            ("सुन, म तिमीलाई नयाँ खबर भन्छु।", 0, "s u n a"),
            ("छिटो घर हिँड।", 2, "h i~ D a"),
        ]
        for sent, idx, exp in v16_ctx:
            out = self.model.phonemize_sentence(sent)
            got = " ".join(out[idx][1])
            self.assertEqual(got, exp, f"V16 context mismatch in {sent!r}[{idx}]: got {got!r}, expected {exp!r}")

        v25_fe = {
            "third floor": "th a r D | ph l o r",
            "front door": "ph r a n T | D o r",
            "curly girl": "k a r l i | g a r l",
            "purple curve": "p a r p a l | k a r bh",
            "verbal nerve": "bh a r b a l | n a r bh",
            "action plan": "e k s a n | p l a: n",
            "summer lunch": "s a m a r | l a n c",
            "rough tough": "r a ph | T a ph",
            "cool place": "k u l | p l e s",
            "front page": "ph r a n T | p e j",
            "strong king": "s T r a ng | k i ng",
            "pink drink": "p i ng k | D r i ng k",
            "hard battle": "h a: r D | b y a: T a l",
            "karyalayabata": "k a: r y a: l a y a b a: T a",
            "prashasanle": "p r a s a: s a n l e",
            "swasthyama": "s w a: s th y a m a:",
        }
        for raw, exp in v25_fe.items():
            out = self.model.phonemize_sentence(raw)
            got = " | ".join(" ".join(p) for _, p in out)
            self.assertEqual(got, exp, f"V25 front-end/mixed-script mismatch for {raw!r}: got {got!r}, expected {exp!r}")

    def test_v26_context_v18_and_wild_text_fixes(self) -> None:
        """Final polish: Word Core V26 (-जनक/-दायक/-मूलक/-पूर्वक/-वाचक/-हीन + postpositions), Context V18 (adverb-initial imperatives, conjunct-final stability, mid-clause noun-list comma, SOV adverb imperatives), and Mixed-Script/Front-End wild-text fixes."""
        v26_words = {
            "चिन्ताजनकले": "c i n t a: j a n a k l e",
            "आश्चर्यजनकले": "a: s c a r y a j a n a k l e",
            "लाभदायकले": "l a: bh d a: y a k l e",
            "सचेतनामूलकले": "s a c e t a n a: m u l a k l e",
            "ध्यानपूर्वकले": "dh y a: n p u r b a k l e",
            "भाववाचकले": "bh a: b b a: c a k l e",
            "आधारहीनले": "a: dh a: r h i n l e",
            "मेगावाट": "m e g a: w a: T",
        }
        for w, exp in v26_words.items():
            got = " ".join(self.model.phonemize_word(w))
            self.assertEqual(got, exp, f"V26 word mismatch for {w}: got {got!r}, expected {exp!r}")

        v18_ctx = [
            ("खेल आज क्रिकेट चौरमा।", 0, "kh e l a"),
            ("खेल अहिले चेस कोठामा।", 0, "kh e l a"),
            ("खेल आज सुरु भयो।", 0, "kh e l"),
            ("प्रतिबद्धता व्यक्त गर्नुभयो।", 1, "b y a k t a"),
            ("Wi-Fi network सुस्त भएकोले काम रोकियो।", 2, "s u s t a"),
            ("बाटोमा बस, ट्रक र मोटरसाइकल गुड्छन्।", 1, "b a s"),
            ("अलि वर आऊ त।", 1, "w a r a"),
            ("नागरिकताको प्रतिलिपि पनि सँगै राख।", 4, "r a: kh a"),
            ("सबै साथीहरू मिलेर बिस्तारै सार।", 4, "s a: r a"),
            ("QR code र mobile wallet लोकप्रिय छन्।", 1, "k o D"),
            ("गर्मी भयो, तर बाहिरको हावा चिसो छ।", 2, "t a r a"),
        ]
        for sent, idx, exp in v18_ctx:
            out = self.model.phonemize_sentence(sent)
            got = " ".join(out[idx][1])
            self.assertEqual(got, exp, f"V18 context mismatch in {sent!r}[{idx}]: got {got!r}, expected {exp!r}")

        v26_fe = {
            "karyalayatira": "k a: r y a: l a y a t i r a",
            "gharsamma": "gh a r s a m m a",
            "deshbhitra": "d e s bh i t r a",
            "ghartala": "gh a r t a l a",
            "prashasandwara": "p r a s a: s a n d w a: r a:",
            "karyalayama": "k a: r y a: l a y a m a:",
            "Excel": "e k s e l",
            "mutual": "m y u c u a l",
            "virtual": "bh a r c u a l",
            "gateway": "g e T w e",
            "cache": "k y a: s",
            "layer": "l e y a r",
            "two-factor": "T u ph y a: k T a r",
            "bhetiyo": "bh e T i y o",
            "sewa": "s e w a:",
            "४५६ MW बिजुली": "c a: r s a y a ch a p a n n a | m e g a: w a: T | b i j u l i",
        }
        for raw, exp in v26_fe.items():
            out = self.model.phonemize_sentence(raw)
            got = " | ".join(" ".join(p) for _, p in out)
            self.assertEqual(got, exp, f"V26 front-end/mixed-script mismatch for {raw!r}: got {got!r}, expected {exp!r}")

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
