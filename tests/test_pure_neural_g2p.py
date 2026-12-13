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
