# -*- coding: utf-8 -*-
"""
tests/test_neural_g2p_v1.py
=====================================================================
Unit & integration tests for the NSPC Tiny Neural Character Transformer
(Conformer-Lite G2P, 108K params, 114 KB INT8 quantized, C11 SIMD +
zero-dependency pure-Python fallback).
"""
import os
import time

from nspc.core import inventory as _inv
from nspc.core import lexicon as _lex
from nspc.core import neural_align as _na
from nspc.core import neural_g2p as _ng
from nspc.core import rules as _rules
from nspc.core import text as _text


def test_model_artifact_and_metadata():
    m = _ng.default_model()
    assert m is not None, "default neural_g2p v3 ensemble must load"
    assert m.version == 3
    assert m.is_int8 is True
    assert m.use_rule_priors is True
    assert len(m.models) == 3
    assert m.n_params == 522700
    assert m.total_bytes <= 600_000, "INT8 ensemble must stay lightweight (<600 KB)"


def test_c11_and_python_forward_parity():
    m = _ng.default_model()
    assert m is not None
    if m.backend != "c11":
        return  # platform without compiled .so falls back to python cleanly

    probe_words = [
        "अमरनाथ", "गुणस्तर", "उम्मेदवार", "टेष्ट", "तुलनात्मक",
        "पदावधि", "मौनता", "विरही", "सहअध्यक्ष", "उबडखाबड",
        "ब्रेनवास", "वारेन", "नेपाल", "काठमाडौँ", "व्यवसायिक",
    ]
    max_diff = 0.0
    for w in probe_words:
        rt, _, _ = _rules.g2p(w)
        s, units = _na.extract_char_units(w)
        r_sw, r_va = _na.align_units_to_phones(units, rt)
        cids, feats = _na.build_char_features(s, r_sw, r_va, use_rule_priors=m.use_rule_priors)
        c_sw, c_va = m.forward_logits_c(cids, feats)
        p_sw, p_va = m.forward_logits_py(cids, feats)
        assert len(c_sw) == len(p_sw) == len(s)
        assert len(c_va) == len(p_va) == len(s)
        for a, b in zip(c_sw + c_va, p_sw + p_va):
            d = abs(a - b)
            if d > max_diff:
                max_diff = d
    assert max_diff < 1e-4, f"C11 vs pure-Python logit drift too large: {max_diff}"


def test_real_world_unseen_compound_and_loan_fixes():
    expected = {
        "अमरनाथ": "a m a r n a: th",
        "कबिरनाथ": "k a b i r n a: th",
        "गुणस्तर": "g u N a s t a r",
        "उम्मेदवार": "u m m e d w a: r",
        "टेष्ट": "T e s T",
        "तुलनात्मक": "t u l a n a: t m a k",
        "पदावधि": "p a d a: b a dh i",
        "विरही": "b i r a h i",
        "सहअध्यक्ष": "s a h a a dh y a k ch y a",
        "उबडखाबड": "u b a D kh a: b a D",
        "ट्रेडमार्क": "T r e D m a: r k",
        "ब्रेनवास": "b r e n w a: s",
        "वारेन": "w a: r e n",
        "नगराउनु": "n a g a r a: u n u",
        "नगराउने": "n a g a r a: u n e",
        "अवलोकन": "a w a l o k a n",
        "अंश": "a n s a",
        "वंश": "b a n s a",
        "ऐन": "ai n",
        "चैन": "c ai n",
        "वाङचुक": "w a: ng c u k",
        "निरंकुश": "n i r a ng k u s",
        "निरपेक्ष": "n i r a p e k ch y a",
        "गरेन": "g a r e n a",
    }
    lx = _lex.default()
    for word, want in expected.items():
        toks, _tags, _br, _ret, _src = lx.process(word)
        got = " ".join(toks)
        assert got == want, f"{word}: got {got!r}, want {want!r}"


def test_canonical_inventory_and_edge_safety():
    m = _ng.default_model()
    assert m is not None
    edge_inputs = [
        "", " ", "।", "१२३४५", "Hello", "🚀", "क", "अ",
        "अ" * 80,  # > MAX_WORD_LEN fallback
        "अमरनाथ", "गुणस्तर", "काठमाडौँ", "विश्वविद्यालय", "प्रविधीकरण",
    ]
    valid = set(_inv.ALL_TOKENS)
    for w in edge_inputs:
        toks, meta = m.phonemize_word(w)
        assert isinstance(toks, list)
        for t in toks:
            assert t in valid, f"Non-canonical token {t!r} emitted for {w!r}"


def test_guards_cardinals_dative_bina_and_indep_vowel():
    lx = _lex.default()
    # Closed-class Nepali cardinal numbers stay exact
    r2077 = " ".join(r["phones"] for r in _text.phonemize_text("२०७७"))
    assert r2077 == "d u i h a j a: r s a t h a t t a r"

    # Dative spelling neutrality (-लाइ == -लाई)
    assert lx.process("खुलामंचलाइ")[0] == lx.process("खुलामंचलाई")[0]
    assert lx.process("बालकलाइ")[0] == lx.process("बालकलाई")[0]

    # Spelling-variant neutrality (-विना == -बिना)
    assert lx.process("घरविना")[0] == lx.process("घरबिना")[0]

    # Non-अ independent vowel guard (no schwa insertion before इ/ए)
    assert lx.process("सबइन्जिनियरहरू")[0] == [
        "s", "a", "b", "i", "n", "j", "i", "n", "i", "y", "a", "r", "h", "a", "r", "u"
    ]
    assert lx.process("एमएएचसम्मको")[0] == [
        "e", "m", "e", "e", "c", "s", "a", "m", "m", "a", "k", "o"
    ]


def test_disable_toggle_and_latency():
    lx = _lex.default()
    # कुलदेवता is an OOV rule-path compound where neural closes कुल (kul-debataa)
    t_on = lx.process("कुलदेवता", use_neural=True)[0]
    t_off = lx.process("कुलदेवता", use_neural=False)[0]
    assert t_on == ["k", "u", "l", "d", "e", "b", "a", "t", "a:"]
    assert t_off == ["k", "u", "l", "a", "d", "e", "b", "a", "t", "a:"]
    # अमरनाथ stays amar-nath in BOTH neural and rule-only modes (owner ruling)
    assert lx.process("अमरनाथ", use_neural=True)[0] == ["a", "m", "a", "r", "n", "a:", "th"]
    assert lx.process("अमरनाथ", use_neural=False)[0] == ["a", "m", "a", "r", "n", "a:", "th"]

    m = _ng.default_model()
    assert m is not None
    if m.backend == "c11":
        words = ["अमरनाथ", "गुणस्तर", "उम्मेदवार", "तुलनात्मक", "पदावधि"]
        t0 = time.perf_counter()
        for _ in range(20):
            for w in words:
                m.phonemize_word(w)
        ms_per_word = (time.perf_counter() - t0) * 1000.0 / (20 * len(words))
        assert ms_per_word < 5.0, f"C11 ensemble inference too slow: {ms_per_word:.2f} ms/word"


def test_standard_nepali_error_regressions():
    """Guard against systemic Standard Nepali errors (compounds, anusvara, w-loans, neural flips)."""
    lx = _lex.default()
    expected = {
        # Native compounds protected from Google-Gold 0->1 schwa insertion
        "हेरफेर": "h e r ph e r",
        "फेरबदल": "ph e r b a d a l",
        "बोलचाल": "b o l c a: l",
        "ओहोरदोहोर": "o h o r d o h o r",
        "खानपान": "kh a: n p a: n",
        "घरपालुवा": "gh a r p a: l u w a:",
        "एकदम": "e k d a m",
        "मालपोत": "m a: l p o t",
        "मनपर्ने": "m a n p a r n e",
        "मालसामान": "m a: l s a: m a: n",
        "नाममात्र": "n a: m m a: t r a",
        "लेनदेन": "l e n d e n",
        # Postposition & plural joins protected from 0->1 insertion
        "मेगावाट": "m e g a: w a: T",
        "मेगावाटसम्मका": "m e g a: w a: T s a m m a k a:",
        "किलोवाट": "k i l o w a: T",
        "गिगावाट": "g i g a: w a: T",
        "होटेलसम्मको": "h o T e l s a m m a k o",
        "आइल्यान्डको": "a: i l y a: n D k o",
        "सामानहरूमा": "s a: m a: n h a r u m a:",
        # Anusvara ng: मंसिर family & *सिंह compounds
        "मंसिर": "m a ng s i r",
        "मंसिरमा": "m a ng s i r m a:",
        "मंसिरको": "m a ng s i r k o",
        "बहादुरसिंह": "b a h a: d u r s i ng h",
        "विक्रमसिंह": "b i k r a m s i ng h",
        # English -वे / -वर्क & w-loans
        "हाइवे": "h a: i w e",
        "रनवे": "r a n w e",
        "सबवे": "s a b w e",
        "गेटवे": "g e T w e",
        "एयरवेज": "e y a r w e j",
        "नर्वे": "n a r w e",
        "नेटवर्क": "n e T w a r k",
        "फ्रेमवर्क": "ph r e m w a r k",
        "होमवर्क": "h o m w a r k",
        # V9 /w/ protected from neural w->b flips
        "सेवाहरू": "s e w a: h a r u",
        "परेवादिन": "p a r e w a: d i n",
        "वनवास": "b a n w a: s",
        # Negative -ाइदि* compound verbs & medial-व schwa retention
        "नलगाइदिने": "n a l a g a: i d i n e",
        "नगराइदिने": "n a g a r a: i d i n e",
        "सद्भावना": "s a d bh a: b a n a:",
        "देवीदेवतालाई": "d e b i d e b a t a: l a: i",
        "व्यावसायीकरण": "b y a: b a s a: y i k a r a N",
        # Echo compounds, letter acronyms, chandrabindu/long-u/reph VA, & verb-final -ैन guard
        "रोकथाम": "r o k th a: m",
        "देखभाल": "d e kh bh a: l",
        "रेखदेख": "r e kh d e kh",
        "उतारचढाव": "u t a: r c a Dh a: b",
        "आवतजावत": "a: b a t j a: b a t",
        "एमओयू": "e m o y u",
        "एनईए": "e n i e",
        "एसईई": "e s i i",
        "डब्ल्यूएचओ": "D a b l y u e c o",
        "ठाउँवाला": "Th a: u~ w a: l a:",
        "गाउँवाला": "g a: u~ w a: l a:",
        "इनरूवा": "i n a r u w a:",
        "सर्वे": "s a r w e",
        "वर्कआउट": "w a r k a: u T",
        "हुनेछैन": "h u n e ch ai n a",
        "सरकारहरूभन्दा": "s a r k a: r h a r u bh a n d a:",
        "टोलटोल": "T o l T o l",
        "एकठाउँ": "e k Th a: u~",
        "एकसाता": "e k s a: t a:",
        "एकनासे": "e k n a: s e",
        "ध्यानकेन्द्र": "dh y a: n k e n d r a",
        "चारपाटा": "c a: r p a: T a:",
        "मूलधारे": "m u l dh a: r e",
        "कपुरकोट": "k a p u r k o T",
        # Round 3: inflected English loans, अप- prefix vs English up-, -मार्क loans
        "फेसबुकमा": "ph e s b u k m a:",
        "फेसबुकको": "ph e s b u k k o",
        "रेस्टुरेन्टहरू": "r e s T u r e n T h a r u",
        "अपग्रेड": "a p g r e D",
        "अपग्रेडमा": "a p g r e D m a:",
        "अपमान": "a p a m a: n",
        "डेनमार्क": "D e n m a: r k",
        "बुकमार्क": "b u k m a: r k",
        "वाटरमार्क": "w a: T a r m a: r k",
        # Round 3: non-verb -ेन words vs genuine Nepali past-negative -ेन verbs
        "स्पेन": "s p e n",
        "स्ट्रेन": "s T r e n",
        "युक्रेन": "y u k r e n",
        "ब्रिटेन": "b r i T e n",
        "स्विडेन": "s w i D e n",
        "गार्डेन": "g a: r D e n",
        "गोल्डेन": "g o l D e n",
        "मेन्टेन": "m e n T e n",
        "सस्टेन": "s a s T e n",
        "क्याप्टेन": "k y a: p T e n",
        "सेभेन": "s e bh e n",
        "हेभेन": "h e bh e n",
        "स्टिफेन": "s T i ph e n",
        "जेनतेन": "j e n t e n",
        "टपटेन": "T a p T e n",
        "फरेन": "ph a r e n",
        "ह्यापेन": "h y a: p e n",
        "ह्युमेन": "h y u m e n",
        "हुसेन": "h u s e n",
        "गरेन": "g a r e n a",
        "लेखेन": "l e kh e n a",
        "सकेन": "s a k e n a",
        "फर्केन": "ph a r k e n a",
        "निस्केन": "n i s k e n a",
        "हुन्थेन": "h u n th e n a",
        # Round 3: standalone सं (वि.सं.) & एन letter-name vs real सं*/-एन forms
        "सं": "s a m",
        "संकलन": "s a ng k a l a n",
        "संघर्ष": "s a ng gh a r s a",
        "संसार": "s a n s a: r",
        "एन": "e n",
        "एनसेल": "e n s e l",
        "एनसेलले": "e n s e l l e",
        "भएन": "bh a e n a",
        # Round 3: new compound suffixes + 1-base host protection
        "भीडभाड": "bh i D bh a: D",
        "ब्याजदर": "b y a: j d a r",
        "बदर": "b a d a r",
        "दिनप्रतिदिन": "d i n p r a t i d i n",
        "फाइभजी": "ph a: i bh j i",
        "बजी": "b a j i",
        "च्याटजीपीटी": "c y a: T j i p i T i",
    }
    for word, want in expected.items():
        got = " ".join(lx.process(word, use_neural=True)[0])
        assert got == want, f"{word}: got {got!r}, want {want!r}"
    # Verify rules+neural path directly blocks w->b flip on अज्ञातवास and keeps व schwa on संभावना
    m = _ng.default_model()
    assert m is not None
    assert " ".join(m.phonemize_word("अज्ञातवास")[0]) == "a g y a: t w a: s"
    assert " ".join(m.phonemize_word("संभावना")[0]) == "s a m bh a: b a n a:"

