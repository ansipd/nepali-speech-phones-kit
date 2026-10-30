# -*- coding: utf-8 -*-
"""
tests/test_clr.py — Contextual Lexical Resolution (CLR) regression suite.

Covers the pronunciation-sensitive homographs resolved by nspc.core.clr:
    बालेन, तिर, तार, बस, खोल, भर, झर, छुट, दल   (बल documented as no change;
    तर corrected 2026-08-07: conjunction 'but' -> tar, noun 'cream' -> tara)

Each assertion runs the FULL engine pipeline (lexicon.process with prev/nxt)
exactly as cli._process_text does, so the tests prove token-local resolution:
repeated identical spellings in one sentence resolve independently.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex
from nspc.core import clr as _clr


def _tok(word, prev=None, nxt=None):
    """Full-pipeline single-token call (mirrors cli per-token processing)."""
    toks, tags, br, ret, src = _lex.default().process(word, prev=prev, nxt=nxt)
    return toks, br, ret, src


def _sent(text):
    """Token-by-token full-sentence processing (mixed-occurrence proof)."""
    toks = []
    buf = ""
    for ch in text + " ":
        if ch in " \u0964\u0965,;.!?\"'()[]{}:/":
            if buf:
                toks.append(buf)
                buf = ""
        else:
            buf += ch
    toks = [t for t in toks if t]
    out = []
    for i, t in enumerate(toks):
        prev = toks[i - 1] if i > 0 else None
        nxt = toks[i + 1] if i + 1 < len(toks) else None
        r, br, ret, src = _tok(t, prev=prev, nxt=nxt)
        out.append((t, "".join(r), br))
    return out


def _expect_tok(word, prev, nxt, want, note):
    toks, br, ret, src = _tok(word, prev=prev, nxt=nxt)
    got = "".join(toks)
    assert got == want, f"{note}: {word} (prev={prev}, nxt={nxt}) expected {want}, got {got}"


def _expect_sent(text, expectations):
    """expectations: list of (surface, expected_phones) in sentence order."""
    got = _sent(text)
    assert len(got) == len(expectations), \
        f"{text}: token count {len(got)} != expected {len(expectations)} (full: {got})"
    for (surf, phones, _b), (exp_surf, exp_phones) in zip(got, expectations):
        assert surf == exp_surf, f"{text}: expected surface {exp_surf}, got {surf} (full: {got})"
        assert phones == exp_phones, \
            f"{text}: {surf} expected {exp_phones}, got {phones} (full: {got})"


# --- A. Isolated forms (documented fallback) --------------------------------
def test_isolated_defaults():
    _expect_tok("बालेन", None, None, "ba:len", "isolated बालेन -> balen (name default, frequent; 2026-08-09)")
    _expect_tok("तिर", None, None, "tira", "isolated तिर -> postposition tira")
    _expect_tok("तार", None, None, "ta:r", "isolated तार -> noun tar")
    _expect_tok("बस", None, None, "bas", "isolated बस -> noun bas")
    _expect_tok("खोल", None, None, "khol", "isolated खोल -> noun khol")
    _expect_tok("भर", None, None, "bhar", "isolated भर -> noun bhar")
    _expect_tok("झर", None, None, "jhar", "isolated झर -> noun jhar")
    _expect_tok("छुट", None, None, "chuT", "isolated छुट -> noun chuT")
    _expect_tok("दल", None, None, "dal", "isolated दल -> noun dal")
    _expect_tok("बल", None, None, "bal", "isolated बल -> noun bal (no G2P change)")


# --- B. Clear verb context (imperative) ------------------------------------
def test_imperative_contexts():
    _expect_tok("बस", "यहाँ", None, "basa", "यहाँ बस -> basa (imperative)")
    _expect_tok("खोल", "ढोका", None, "khola", "ढोका खोल -> khola (imperative)")
    _expect_tok("खोल", "किताब", None, "khola", "किताब खोल -> khola")
    _expect_tok("भर", "फाराम", None, "bhara", "फाराम भर -> bhara (imperative)")
    _expect_tok("दल", "पाउडर", None, "dala", "पाउडर दल -> dala (imperative)")
    _expect_tok("तार", "नदी", None, "ta:ra", "नदी तार -> ta:ra (imperative; तार=ता+र retains long ā)")
    _expect_tok("झर", "तल", None, "jhara", "तल झर -> jhara (imperative)")
    _expect_tok("झर", "गाडीबाट", None, "jhara", "गाडीबाट झर -> jhara")


# --- C. Clear noun context -------------------------------------------------
def test_noun_contexts():
    _expect_tok("बस", None, "आइपुग्यो", "bas", "बस आइपुग्यो -> bas (noun)")
    _expect_tok("खोल", "किताबको", None, "khol", "किताबको खोल -> khol (noun head)")
    _expect_tok("भर", "उसको", "नपर", "bhar", "उसको भर नपर -> bhar (noun)")
    _expect_tok("भर", "उसको", None, "bhar", "उसको भर। -> bhar (noun, genitive prev)")
    _expect_tok("दल", None, "हो", "dal", "दल हो -> dal (noun)")
    _expect_tok("दल", "राजनीतिक", "हो", "dal", "राजनीतिक दल हो -> dal")
    _expect_tok("तार", "बिजुलीको", None, "ta:r", "बिजुलीको तार -> tar (noun)")
    _expect_tok("तार", "बिजुलीको", "काटियो", "ta:r", "बिजुलीको तार काटियो -> tar (noun)")
    _expect_tok("छुट", "सामानमा", "छ", "chuT", "सामानमा छुट छ -> chuT (noun)")
    _expect_tok("बल", "शरीरमा", "छ", "bal", "शरीरमा बल छ -> bal (noun)")


# --- D. Proper-noun context ------------------------------------------------
def test_proper_noun_contexts():
    _expect_tok("बालेन", None, "शाह", "ba:len", "बालेन शाह -> balen (proper noun)")
    _expect_tok("बालेन", None, "शाहले", "ba:len", "बालेन शाहले -> balen (proper noun)")
    _expect_tok("बालेन", "मेयर", None, "ba:len", "मेयर बालेन -> balen (proper noun)")
    _expect_tok("बालेन", "मेयर", "बोले", "ba:len", "मेयर बालेन बोले -> balen")


# --- E. Postpositional / directional तिर ----------------------------------
def test_tir_directional():
    _expect_tok("घरतिर", None, None, "ghartira", "घरतिर -> ghartira (attached, directional)")
    _expect_tok("तिर", None, "जाऊ", "tira", "तिर जाऊ -> tira (directional postposition)")


# --- F. Lexical noun तिर (arrow) ------------------------------------------
def test_tir_arrow_noun():
    _expect_tok("तिर", "धनुषको", None, "tir", "धनुषको तिर -> tir (arrow noun, genitive prev)")
    _expect_tok("तिर", "धनुषको", "हरायो", "tir", "धनुषको तिर हरायो -> tir")


# --- G. Attached suffixes (noun stems stay DELETE via R7) ------------------
def test_attached_suffixes():
    _expect_tok("बसमा", None, None, "basma:", "बसमा -> basma: (noun + locative)")
    _expect_tok("बसबाट", None, None, "basba:Ta", "बसबाट -> basba:Ta")
    _expect_tok("तारको", None, None, "ta:rko", "तारको -> ta:rko")
    _expect_tok("तारले", None, None, "ta:rle", "तारले -> ta:rle")
    _expect_tok("दलको", None, None, "dalko", "दलको -> dalko")
    _expect_tok("दलले", None, None, "dalle", "दलले -> dalle")
    _expect_tok("खोलको", None, None, "kholko", "खोलको -> kholko")
    _expect_tok("भरमा", None, None, "bharma:", "भरमा -> bharma:")
    _expect_tok("झरको", None, None, "jharko", "झरको -> jharko")
    _expect_tok("छुटको", None, None, "chuTko", "छुटको -> chuTko")
    # बालेनले: bare बालेन defaults to the verb-negative (C2b RETAIN), so its
    # host-final न keeps the schwa at the join -> ba:lenale. The proper-noun
    # reading (ba:lenle) needs title/surname context on the BARE token.
    _expect_tok("बालेनले", None, None, "ba:lenle", "बालेनले -> ba:lenle (name-default stem + case; 2026-08-09)")
    _expect_tok("बालेनको", None, None, "ba:lenko", "बालेनको -> ba:lenko (name-default stem + genitive; 2026-08-09)")
    _expect_tok("बालेनलाई", None, None, "ba:lenla:i", "बालेनलाई -> ba:lenla:i: (name-default stem + dative; 2026-08-09)")
    # Strong proper-noun case at the TOKEN level: बालेन resolves as the name
    # when followed by a surname (the suffix is a separate token).
    _expect_sent("बालेन शाहले", [
        ("बालेन", "ba:len"), ("शाहले", "sa:hle"),
    ])
    # A SUFFIXED बालेनको is a single token not in the CLR registry, so it uses
    # the verb-default stem at the R7 join (ba:lenako). Proper-noun stem +
    # attached case requires title context on the BARE token; documented
    # limitation (CLR-10).


# --- H. Punctuation / sentence boundary ------------------------------------
def test_punctuation_boundaries():
    _expect_tok("बस", "यहाँ", None, "basa", "यहाँ बस। (danda stripped -> imperative)")
    _expect_tok("बस", "यहाँ", ",", "basa", "यहाँ बस, ... (comma -> still imperative)")


# --- I. Mixed repeated forms (token-local, mandatory) ----------------------
def test_mixed_balen():
    _expect_sent("बालेन शाहले बत्ती बालेन।", [
        ("बालेन", "ba:len"), ("शाहले", "sa:hle"), ("बत्ती", "batti"), ("बालेन", "ba:lena"),
    ])


def test_mixed_bus():
    _expect_sent("बसबाट ओर्लेर यहाँ बस।", [
        ("बसबाट", "basba:Ta"), ("ओर्लेर", "orlera"), ("यहाँ", "yaha:~"), ("बस", "basa"),
    ])


def test_mixed_tar():
    _expect_sent("तार काटेर उसलाई नदी तार।", [
        ("तार", "ta:r"), ("काटेर", "ka:Tera"), ("उसलाई", "usla:i"), ("नदी", "nadi"), ("तार", "ta:ra"),
    ])


def test_mixed_khol():
    _expect_sent("किताबको खोल हटाएर किताब खोल।", [
        ("किताबको", "kita:bko"), ("खोल", "khol"), ("हटाएर", "haTa:yera"),
        ("किताब", "kita:b"), ("खोल", "khola"),
    ])


def test_mixed_dal():
    _expect_sent("राजनीतिक दलको पोस्टरमा पाउडर दल।", [
        ("राजनीतिक", "ra:jnitik"), ("दलको", "dalko"), ("पोस्टरमा", "posTarma:"),
        ("पाउडर", "pa:uDar"), ("दल", "dala"),
    ])


def test_mixed_bhar():
    _expect_sent("उसको भर नपर, पहिले फाराम भर।", [
        ("उसको", "usko"), ("भर", "bhar"), ("नपर", "napar"), ("पहिले", "pahile"),
        ("फाराम", "pha:ra:m"), ("भर", "bhara"),
    ])


# --- J. False-positive protection -----------------------------------------
def test_false_positive_protection():
    # मेयर appears elsewhere; बालेन here is the verb
    _expect_sent("मेयरले बत्ती बालेन।", [
        ("मेयरले", "meyarle"), ("बत्ती", "batti"), ("बालेन", "ba:lena"),
    ])
    # शाह is the SUBJECT, not a surname attached to बालेन
    _expect_sent("शाहले दियो बालेन।", [
        ("शाहले", "sa:hle"), ("दियो", "diyo"), ("बालेन", "ba:lena"),
    ])
    # two तार tokens resolve independently
    _expect_sent("तारको कुरा गर्दै नदी तार।", [
        ("तारको", "ta:rko"), ("कुरा", "kura:"), ("गर्दै", "gardai"),
        ("नदी", "nadi"), ("तार", "ta:ra"),
    ])
    # यो बस। -> noun (demonstrative prev blocks imperative)
    _expect_sent("यो बस।", [("यो", "yo"), ("बस", "bas")])
    # बत्ती बालेन (बत्ती object, not मेयर title) -> verb
    _expect_tok("बालेन", "बत्ती", None, "ba:lena", "बत्ती बालेन -> bālena (verb)")


# --- K. Existing behaviour must not regress --------------------------------
def test_existing_behavior():
    _expect_tok("तर", None, None, "tara", "तर conjunction 'but' -> tara (RETAIN, the frequent reading; 2026-08-09)")
    _expect_tok("तर", None, "को", "tar", "तरको noun 'cream' -> tar (DELETE, R8 Rule 3b reversed 2026-08-09)")
    _expect_tok("तारा", None, None, "ta:ra:", "तारा star -> ta:ra: (unchanged)")
    _expect_tok("नरेन", None, None, "naren", "नरेन name -> naren (unchanged)")
    _expect_tok("कालेन", None, None, "ka:len", "कालेन name -> ka:len (unchanged)")
    _expect_tok("तिमी", None, None, "timi", "function word unchanged")
    _expect_tok("खेल", "तिमी", None, "khela", "तिमी खेल -> khela (existing R8 imperative)")
    # Counter words are nouns, not postpositions: पटक deletes like फरक
    _expect_tok("पटक", None, None, "paTak", "पटक -> patak (counter noun, DELETE, like फरक->pharak)")
    _expect_tok("पटकमा", None, None, "paTakma:", "पटकमा -> patakma: (join with locative)")
    _expect_tok("दुई पटक", None, None, "duipaTak", "दुई पटक -> dui:patak (two times)")


# --- L. CLR debug trace availability ---------------------------------------
def test_clr_trace_available():
    tr = _clr.explain("बस", prev="यहाँ", nxt=None)
    assert "candidate analyses" in tr
    assert tr["surface"] == "बस"
    assert tr["selected"] == "BAS_IMPERATIVE"


# --- M. Generic CLR discovery (unregistered candidates) --------------------
# Validates tools/validate_text.py Step 4A classification for tokens NOT in
# CLR_REGISTRY. खेल is a verified noun/verb collision (game/play!) handled by
# legacy R8 but intentionally NOT in the CLR registry; झम्प/घर are non-verbs.
def _cls(surface, prev=None, nxt=None):
    import importlib.util, os as _os
    _here = _os.path.dirname(_os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "vt", _os.path.join(_here, "..", "tools", "validate_text.py"))
    vt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vt)
    return vt._classify_unregistered(surface, prev=prev, nxt=nxt)


def test_generic_discovery_verified_collision():
    # खेल: verified unregistered noun-verb collision
    assert _cls("खेल", "फुटबलको", "हेर्यौं") == "GENERIC_CLR_HIGH"  # noun
    assert _cls("खेल", "तिमी", None) == "GENERIC_CLR_HIGH"          # verb
    assert _cls("खेल", None, None) == "POSSIBLE_COLLISION"          # isolated
    assert _cls("खेलको", None, None) == "NOT_A_COLLISION"           # attached
    assert _cls("खेल", "फुटबलको", "छ") == "UNRESOLVED_COLLISION"    # contradictory


def test_generic_discovery_rejects_invented():
    # झम्प (invented) and घर (non-verb) must NOT become verb imperatives
    assert _cls("झम्प", "किताब", None) == "NOT_A_COLLISION"
    assert _cls("झम्प", None, None) == "NOT_A_COLLISION"
    assert _cls("घर", None, None) == "NOT_A_COLLISION"


def test_probe_context_finds_unregistered():
    import importlib.util, os as _os
    _here = _os.path.dirname(_os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "vt", _os.path.join(_here, "..", "tools", "validate_text.py"))
    vt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vt)
    pc = vt.probe_context("तिमी खेल।")
    assert pc["generic_high"] == ["खेल"]
    assert pc["registered"] == []
    # The main per-word table uses real context -> खेल retains (verb)
    khel_row = [r for r in pc["rows"] if r["original"] == "खेल"][0]
    assert khel_row["clr_category"] == "GENERIC_CLR_HIGH"
    assert khel_row["retain"] is True


def test_generic_templates_expanded_coverage():
    # Every expanded template root must (a) be a verified verb stem, (b) carry
    # noun/verb/attached/false templates that actually fire via the real engine.
    import importlib.util, os as _os
    _here = _os.path.dirname(_os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "vt", _os.path.join(_here, "..", "tools", "validate_text.py"))
    vt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vt)
    expected_roots = {"खेल", "मान", "दिन", "बोल", "लेख", "सुन", "रोक",
                      "मिल", "भेट", "राख",
                      "नाच", "जित", "हार", "सोच", "खोज", "दौड",
                      "नाप", "तौल", "लुट", "ठग"}
    assert set(vt._GENERIC_TEMPLATES) == expected_roots
    for surface in expected_roots:
        assert vt._is_verified_verb_stem(surface), surface
        probes = vt._GENERIC_TEMPLATES[surface]
        for label in ("noun", "verb", "attached", "false"):
            assert label in probes, (surface, label)
            res = vt._run_context_probe(surface, {label: probes[label]})[label]
            assert res["results"], (surface, label)
            assert all(r["surface"] == surface
                       or r["surface"].startswith(surface)
                       for r in res["results"]), (surface, label)


def test_generic_templates_noun_verb_context_diverges():
    # The shared generic classifier drives BOTH the validator report and the
    # production engine (§13 one source of truth). Imperative-context probes
    # render the bare imperative -> RETAIN; noun-context probes (genitive prev
    # / attached nominal) render the noun -> DELETE. The noun and verb readings
    # now honestly diverge for these native noun-verb collisions.
    import importlib.util, os as _os
    _here = _os.path.dirname(_os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "vt", _os.path.join(_here, "..", "tools", "validate_text.py"))
    vt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vt)
    for surface in ("बोल", "लेख", "सुन", "रोक", "मिल", "भेट", "राख",
                    "नाच", "जित", "हार", "सोच", "खोज", "दौड",
                    "नाप", "तौल", "लुट", "ठग"):
        probes = vt._GENERIC_TEMPLATES[surface]
        verb = vt._run_context_probe(surface, {"v": probes["verb"]})["v"]
        noun = vt._run_context_probe(surface, {"n": probes["noun"]})["n"]
        v = verb["results"][0]
        n = noun["results"][0]
        assert v["retain"] is True, (surface, v["ipa"], v["branch"])
        assert n["retain"] is False, (surface, n["ipa"], n["branch"])
        assert v["ipa"] != n["ipa"], (surface, v["ipa"], n["ipa"])


def test_generic_template_families():
    # §6 reusable imperative-context families: modifier+verb, object+transitive
    # verb, and locative/directional imperatives render the bare stem RETAIN;
    # determiner-noun contexts (यो X ...) render the noun DELETE. The probes
    # are pattern-driven through the shared classifier, not phrase mapping.
    import importlib.util, os as _os
    _here = _os.path.dirname(_os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "vt", _os.path.join(_here, "..", "tools", "validate_text.py"))
    vt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vt)
    imperative = {"modifier", "object", "loc"}
    for surface, probes in vt._GENERIC_TEMPLATES.items():
        if surface not in ("नाच", "जित", "हार", "सोच", "खोज", "दौड",
                           "नाप", "तौल", "लुट", "ठग"):
            continue
        for label, sentence in probes.items():
            if label not in imperative and label != "det":
                continue
            res = vt._run_context_probe(surface, {label: sentence})[label]
            assert res["results"], (surface, label)
            r = res["results"][0]
            if label in imperative:
                assert r["retain"] is True, (surface, label, r["ipa"])
            else:
                assert r["retain"] is False, (surface, label, r["ipa"])


def test_generic_templates_negative_controls():
    # Negative controls (blockers, §15): contradictory copular context stays
    # UNRESOLVED (fallback preserved, never a HIGH flip); a demonstrative prev
    # is weak context -> POSSIBLE (fallback preserved); a non-verified stem is
    # never a generic candidate (NOT_A_COLLISION). न+root polarity forms and
    # ...इन negative forms are NOT natively verified (§9), so they never become
    # verb candidates either.
    import importlib.util, os as _os
    _here = _os.path.dirname(_os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "vt", _os.path.join(_here, "..", "tools", "validate_text.py"))
    vt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vt)
    for surface in ("बोल", "लेख", "सुन", "रोक", "मिल", "भेट", "राख",
                    "नाच", "जित", "हार", "सोच", "खोज", "दौड",
                    "नाप", "तौल", "लुट", "ठग"):
        assert vt._classify_unregistered(surface, None, "हो") \
            == "UNRESOLVED_COLLISION", surface
        assert vt._classify_unregistered(surface, "यो", None) \
            == "POSSIBLE_COLLISION", surface
        assert vt._classify_unregistered(surface, "यो", None) \
            != "GENERIC_CLR_HIGH", surface
    for non_verb in ("अनलाइन", "साइन", "फोन"):
        assert vt._classify_unregistered(non_verb, None, None) \
            == "NOT_A_COLLISION", non_verb
    for surface in ("नाच", "जित", "हार", "सोच", "खोज", "दौड",
                    "नाप", "तौल", "लुट", "ठग"):
        # न+root polarity form is not a verified stem -> never a candidate.
        assert vt._classify_unregistered("न" + surface, None, None) \
            == "NOT_A_COLLISION", surface
        # ...इन negative form (नाचिन/जितिन/...) not in _VERB_NEG_STEMS.
        assert not vt._is_verified_verb_stem(surface + "िन"), surface


def test_generic_templates_exclude_hindi_nouns():
    # Hindi-leaning homograph nouns must NOT receive noun templates: their
    # noun reading is Hindi (बन=forest, सुत=thread, चल=gait, मार=strike,
    # काट=cut, बात=talk, जल=water, रंग=color). Adding them would silently
    # import Hindi noun readings into the Nepali collision pool.
    import importlib.util, os as _os
    _here = _os.path.dirname(_os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "vt", _os.path.join(_here, "..", "tools", "validate_text.py"))
    vt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vt)
    for hindi_root in ("बन", "सुत", "चल", "मार", "काट", "बात", "जल", "रंग"):
        assert hindi_root not in vt._GENERIC_TEMPLATES, hindi_root


def test_adjective_noun_blocker_second_expansion():
    # Native review (2026-08-02, Part B): attributive adjective + bare stem is
    # a natural NOUN phrase -> engine must DELETE (लामो दौड -> dauD, राम्रो
    # सोच -> soc, राम्रो नाच -> na:c, ठूलो हार -> ha:r). The imperative
    # reading of adjective+stem is UNNATURAL in Nepali (राम्रो सोच = "good
    # thought", NOT "think well!" which is राम्ररी सोच). Adverbial modifiers
    # (छिटो, राम्ररी) still license the imperative RETAIN.
    _expect_tok("दौड", "लामो", None, "dauD", "लामो दौड -> dauD (adjective-noun DELETE)")
    _expect_tok("सोच", "राम्रो", None, "soc", "राम्रो सोच -> soc (adjective-noun DELETE)")
    _expect_tok("नाच", "राम्रो", None, "na:c", "राम्रो नाच -> na:c (adjective-noun DELETE)")
    _expect_tok("हार", "ठूलो", None, "ha:r", "ठूलो हार -> ha:r (adjective-noun DELETE)")
    # Adverbial modifiers still license the imperative RETAIN.
    _expect_tok("दौड", "छिटो", None, "dauDa", "छिटो दौड -> dauDa (adverb imperative RETAIN)")
    _expect_tok("सोच", "राम्ररी", None, "soca", "राम्ररी सोच -> soca (adverb imperative RETAIN)")
    _expect_tok("नाच", "राम्ररी", None, "na:ca", "राम्ररी नाच -> na:ca (adverb imperative RETAIN)")
    _expect_sent("लामो दौड।", [("लामो", "la:mo"), ("दौड", "dauD")])
    _expect_sent("राम्रो सोच।", [("राम्रो", "ra:mro"), ("सोच", "soc")])
    _expect_sent("राम्रो नाच।", [("राम्रो", "ra:mro"), ("नाच", "na:c")])
    _expect_sent("ठूलो हार।", [("ठूलो", "Thulo"), ("हार", "ha:r")])


def test_r8_rule2_noun_context_guard():
    # Native review (2026-08-02, Part D): R8 Rule 2 (verb stem before an
    # auxiliary) needs a noun-context guard. With a genitive postposition or an
    # attributive adjective on the PREVIOUS word the surface is a noun head
    # even before a copula/auxiliary -> DELETE (आज राम्रो दिन छ -> din, उसको
    # मान छ -> maan). Genuine verb cases keep RETAIN (म तिमीलाई दिन सक्छु ->
    # dina, तिमी दिन सक्छौ -> dina).
    _expect_tok("दिन", "राम्रो", "छ", "din", "आज राम्रो दिन छ -> din (adjective-noun, R8 guard)")
    _expect_tok("मान", "उसको", "छ", "ma:n", "उसको मान छ -> maan (genitive-noun, R8 guard)")
    _expect_tok("खेल", "उसको", "छ", "khel", "उसको खेल छ -> khel (genitive-noun, R8 guard)")
    _expect_tok("दिन", "तिमीलाई", "सक्छु", "dina", "म तिमीलाई दिन सक्छु -> dina (verb, RETAIN)")
    _expect_tok("दिन", "तिमी", "सक्छौ", "dina", "तिमी दिन सक्छौ -> dina (verb, RETAIN)")
    _expect_sent("आज राम्रो दिन छ।", [
        # Native correction (2026-08-07): आज ("today") RETAINs its final schwa
        # -> a:ja (aaja), like the temporal adverbs अब/तब/जब. The previous
        # a:j (delete) expectation was a stale native-validation error.
        ("आज", "a:ja"), ("राम्रो", "ra:mro"), ("दिन", "din"), ("छ", "cha"),
    ])
    _expect_sent("उसको मान छ।", [
        ("उसको", "usko"), ("मान", "ma:n"), ("छ", "cha"),
    ])
    _expect_sent("म तिमीलाई दिन सक्छु।", [
        ("म", "ma"), ("तिमीलाई", "timila:i"), ("दिन", "dina"), ("सक्छु", "sakchu"),
    ])
    _expect_sent("तिमी दिन सक्छौ।", [
        ("तिमी", "timi"), ("दिन", "dina"), ("सक्छौ", "sakchau"),
    ])


def test_r8_rule2_demonstrative_prev_copula_guard():
    # Adversarial finding (2026-08-02): R8 Rule 2 treats the copula छ/छु/छन्
    # as a verb auxiliary -> RETAIN, but a demonstrative prev (यो/त्यो) makes
    # the surface a noun head before the copula (यो खेल छ -> khel, "this is a
    # game"), matching generic roots (यो सोच छ -> soc). The Part D guard must
    # cover demonstratives for the COPULA only; a modal auxiliary with a
    # demonstrative object stays a genuine verb (यो खेल सक्छु -> khela).
    _expect_tok("खेल", "यो", "छ", "khel", "यो खेल छ -> khel (demonstrative-noun, R8 guard)")
    _expect_tok("खेल", "त्यो", "छ", "khel", "त्यो खेल छ -> khel (demonstrative-noun, R8 guard)")
    _expect_tok("मान", "यो", "छ", "ma:n", "यो मान छ -> maan (demonstrative-noun, R8 guard)")
    _expect_tok("दिन", "यो", "छ", "din", "यो दिन छ -> din (demonstrative-noun, R8 guard)")
    _expect_tok("खेल", "यो", "सक्छु", "khela", "यो खेल सक्छु -> khela (verb, demonstrative object)")
    _expect_tok("दिन", "यो", "सक्छु", "dina", "यो दिन सक्छु -> dina (verb, demonstrative object)")
    _expect_sent("यो खेल छ।", [
        ("यो", "yo"), ("खेल", "khel"), ("छ", "cha"),
    ])
    _expect_sent("यो मान छ।", [
        ("यो", "yo"), ("मान", "ma:n"), ("छ", "cha"),
    ])


def test_clr_adjective_noun_blocker():
    # Adversarial finding (2026-08-02): the shared ADJECTIVE_NOUN_PRE blocker
    # (राम्रो सोच = "good thought" noun, NOT imperative) applies to generic
    # roots but was NOT applied in the CLR registry's sentence-final
    # imperative rule — राम्रो बस। was read as "sit well!" (basa) instead of
    # "good bus" (bas). The CLR sentence-final imperative now excludes
    # attributive-adjective prev, matching generic roots (राम्रो सोच -> soc).
    _expect_tok("बस", "राम्रो", None, "bas", "राम्रो बस -> bas (adjective-noun, CLR blocker)")
    _expect_tok("तार", "राम्रो", None, "ta:r", "राम्रो तार -> ta:r (adjective-noun, CLR blocker)")
    _expect_tok("खोल", "राम्रो", None, "khol", "राम्रो खोल -> khol (adjective-noun, CLR blocker)")
    _expect_tok("दल", "राम्रो", None, "dal", "राम्रो दल -> dal (adjective-noun, CLR blocker)")
    _expect_tok("झर", "लामो", None, "jhar", "लामो झर -> jhar (adjective-noun, CLR blocker)")
    # Genuine imperative contexts stay RETAIN (location/object prev).
    _expect_tok("बस", "यहाँ", None, "basa", "यहाँ बस -> basa (imperative, unchanged)")
    _expect_tok("खोल", "ढोका", None, "khola", "ढोका खोल -> khola (imperative, unchanged)")
    _expect_tok("दल", "पाउडर", None, "dala", "पाउडर दल -> dala (imperative, unchanged)")
    _expect_sent("राम्रो बस।", [
        ("राम्रो", "ra:mro"), ("बस", "bas"),
    ])
    _expect_sent("यहाँ बस।", [
        ("यहाँ", "yaha:~"), ("बस", "basa"),
    ])


def test_second_expansion_roots_verified_verb_stems():
    # The 10 second-expansion noun-verb homographs are attested as verb
    # stems in nspc/core/verb_stems.py::VERIFIED_VERB_STEMS (one source of
    # truth). They are deliberately NOT in normalize._VERB_NEG_STEMS: their
    # ...इन negative forms (नाचिन, जितिन, ...) are not standard Nepali.
    import importlib.util, os as _os
    _here = _os.path.dirname(_os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "vt", _os.path.join(_here, "..", "tools", "validate_text.py"))
    vt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vt)
    for surface in ("नाच", "जित", "हार", "सोच", "खोज", "दौड",
                    "नाप", "तौल", "लुट", "ठग"):
        assert vt._is_verified_verb_stem(surface), surface


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("PASS:", name)
    print("ALL CLR CHECKS PASS.")
