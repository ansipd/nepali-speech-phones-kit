# -*- coding: utf-8 -*-
"""
NSPC-Kit Text-to-Phones Validation Workflow — Auto Validator
Usage:
  py -3.12 tools/validate_text.py "नेपाली कांग्रेसका ..."
  py -3.12 tools/validate_text.py --file input.txt
  py -3.12 tools/validate_text.py --file input.txt --csv report.csv
  py -3.12 tools/validate_text.py "बसबाट ओर्लेर यहाँ बस।" --probe-context
"""
import sys, os, re, argparse, csv, io
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import lexicon as _lex
from nspc.core import normalize_text as _norm
from nspc.core import inventory as _inv
from nspc.core import text as _text
from nspc.core.normalize import auto_tag
from nspc.core import rules as _rules
from nspc.core import u5_reference as _u5
from nspc.core import clr as _clr
from nspc.core.verb_stems import VERIFIED_VERB_STEMS as _VERIFIED_VERB_STEMS
from nspc.core import context_clr as _ctxcls


# --- helpers ---------------------------------------------------------------
def normalize_text_pipeline(text, formal=False):
    text = _norm._mixed.normalize_mixed_script(text)
    text = _norm.expand_numbers(text, formal=formal)
    terminal_punct = ""
    while text and text[-1] in _norm.PUNCT:
        terminal_punct = text[-1] + terminal_punct
        text = text[:-1]
    for p in _norm.PUNCT:
        text = text.replace(p, " ")
    return text.strip() + terminal_punct


def tokenize_sentence(text):
    text = normalize_text_pipeline(text)
    out = []
    token = ""
    for ch in text:
        o = ord(ch)
        if (0x0900 <= o <= 0x097F and o not in (0x0964, 0x0965)) or ch.isdigit() or ch.isalpha():
            token += ch
        else:
            if token:
                out.append(token)
                token = ""
    if token:
        out.append(token)
    return out


# Romanization map: canonical NSPC phone token -> readable Nepali romanization.
_ROMAN_MAP = {
    # vowels
    "a": "a", "a:": "a", "i": "i", "i:": "i",
    "u": "u", "u:": "u", "e": "e", "o": "o",
    "ai": "ai", "au": "au",
    "ri": "ri", "a~": "a~", "i~": "i~", "u~": "u~",
    # velar
    "k": "k", "kh": "kh", "g": "g", "gh": "gh", "ng": "ng",
    # palatal
    "c": "ch", "ch": "chh", "j": "j", "jh": "jh", "ny": "ny",
    # retroflex
    "t": "t", "th": "th", "d": "d", "dh": "dh", "n": "n",
    # dental
    "T": "T", "Th": "Th", "D": "D", "Dh": "Dh", "N": "n",
    # labial
    "p": "p", "ph": "ph", "b": "b", "bh": "bh", "m": "m",
    # semivowels / liquids / fricatives
    "y": "y", "r": "r", "l": "l", "v": "v", "w": "w",
    "s": "s", "sh": "sh", "S": "S", "h": "h",
    # special clusters
    "ks": "ks", "jn": "jn", "tr": "tr",
}


def phones_to_readable(phones):
    """
    Convert canonical phone tokens to a readable Nepali romanization.
    Accepts either a list of tokens or a space-separated string.
    """
    if isinstance(phones, list):
        parts = phones
    else:
        parts = phones.split()
    mapped = [_ROMAN_MAP.get(p, p) for p in parts]
    text = "".join(mapped)
    text = text.replace("nh", "ngh")
    # Standard Nepali romanization cleanup
    text = text.replace("ngg", "ng")   # avoid double g after nasal
    # Medial व after consonant -> w, and ensure inherent a after w
    # when followed by another consonant (e.g. श्व -> shw, स्व -> sw).
    # The inherent /a/ is restored between w and the next consonant.
    import re
    text = re.sub(r'([a-z])v', r'\1w', text)
    text = re.sub(r'w(?=[kKgdDtTpPbBmNnyrRlLvVshSzSzhHcCjJqQxX])', r'wa', text)
    # Retroflex -> dental in common Sanskrit-derived finals (e.g. विस्फोट, स्थित)
    text = re.sub(r'([aeiou])T$', r'\1t', text)
    text = re.sub(r'([aeiou])D$', r'\1d', text)
    # ph -> f in loanwords/transcriptions (e.g. फायर) — REMOVED: user romanization
    # preserves ph for native words; phone token 'ph' is already phonologically correct.
    # text = text.replace('ph', 'f')
    # Specific readable patterns
    text = text.replace('drab', 'drav')   # उपद्रव
    text = text.replace('habai', 'hawai')  # हवाई
    text = text.replace('anyay', 'nyay')  # गैरन्यायिक
    text = text.replace('tira', 'tir')    # कम्मरतिर
    text = text.replace('anytha', 'anyathaa')  # अन्यथा
    text = text.replace('a~ga', 'anga')   # राज्यसँग etc.
    text = text.replace('sm', 'sam')      # उकुसमुकुस and similar
    # Preserve uppercase S (for retroflex ष /ʂ/ distinction from श /ʃ/)
    text = text.replace('S', '\x00S\x00')
    text = text.lower()
    text = text.replace('\x00s\x00', 'S')
    return text


_IPA_MAP = {
    "a": "ə", "a:": "aː", "i": "i", "i:": "iː", "u": "u", "u:": "uː",
    "e": "e", "ai": "ai", "o": "o", "au": "au",
    "a~": "ã", "i~": "ĩ", "u~": "ũ",
    "k": "k", "kh": "kʰ", "g": "ɡ", "gh": "ɡʱ", "ng": "ŋ",
    "ch": "tʃʰ", "chh": "tʃʰ", "j": "dʒ", "jh": "dʒʱ", "ny": "ɲ",
    "T": "ʈ", "Th": "ʈʰ", "D": "ɖ", "Dh": "ɖʱ", "N": "ɳ",
    "t": "t", "th": "tʰ", "d": "d", "dh": "dʱ", "n": "n",
    "p": "p", "ph": "pʰ", "b": "b", "bh": "bʱ", "m": "m",
    "y": "j", "r": "r", "l": "l", "v": "ʋ", "w": "w",
    "sh": "ʃ", "S": "ʂ", "s": "s", "h": "ɦ",
    "c": "tʃ", "q": "q", "x": "x", "z": "z", "f": "f",
    "L": "ɽ", "R": "ɽ",
}


def phones_to_ipa(phones):
    return " ".join(_IPA_MAP.get(p, p) for p in phones)


def get_rule_ids(word, phones, branch, retain, src, trace_info=None):
    ids = []
    if branch and branch.startswith("C"):
        ids.append(branch)
    if src == "lexicon":
        ids.append("LEX")
    elif src == "rule":
        ids.append("U5")
    # va/b option 3
    if "\u0935" in word:
        ids.append("VA-B")
    # bh deaspiration
    if "\u0925" in word and "bh" in phones:
        ids.append("BH-DA")
    elif "\u0925" in word and "b" in phones and "bh" not in phones:
        ids.append("BH-DA")
    # compound suffixes
    if any(word.endswith(s) for s in _rules._COMPOUND_SUFFIXES):
        ids.append("COMP-R7")
    # medial schwa
    if any(c in word for c in ["\u0930", "\u0932", "\u0935", "\u092f"]):
        ids.append("OHALA")
    # retroflex nasal special
    if any(c in word for c in ["\u0923", "\u0922", "\u0921"]):
        ids.append("NASAL-R")
    # trailing delete
    if not retain:
        ids.append("TRAIL-DEL")
    return ids


def analyze_word(word, mode="default"):
    original = word
    normalized = normalize_text_pipeline(word)
    tokens_word = tokenize_sentence(word)
    lx = _lex.default()
    try:
        res = lx.process(word, mode=mode)
    except Exception as e:
        return {
            "original": original,
            "normalized": normalized,
            "tokenization": " ".join(tokens_word),
            "readable": "",
            "ipa": "",
            "phones": "",
            "rule_ids": "ENGINE_ERROR",
            "status": "FAIL",
            "native": "error",
            "branch": "",
            "retain": False,
            "src": "error",
            "error": str(e),
        }
    toks, tags, branch, retain, src = res
    readable = phones_to_readable(toks)
    ipa = phones_to_ipa(toks)
    rule_ids = get_rule_ids(word, toks, branch, retain, src)
    # status: FAIL if engine produced unknown tokens, PROVISIONAL if OOV
    # with all tokens valid, PASS otherwise.
    if not toks:
        status = "FAIL"
    elif src == "rule" and not all(t in _inv.ALL_TOKENS for t in toks):
        status = "FAIL"
    elif src == "rule":
        status = "PROVISIONAL"
    else:
        status = "PASS"
    # Native validation: check against known native pronunciation patterns
    # Initialize as "ok" assuming correct unless we detect known issues
    native = "ok"
    
    # Known issue 1: Words ending in -त्रिय/ट्रिय (like राष्ट्रिय) should retain final schwa
    # but engine often deletes it (similar to how केन्द्रीय correctly retains it)
    if word.endswith('त्रिय') or word.endswith('ट्रिय'):
        # Check if the output is missing the final schwa vowel
        # Expected ending should have a schwa (अ) sound at the end
        phones_str = " ".join(toks)
        if not phones_str.endswith('ə') and not phones_str.endswith('a'):
            # Likely missing final schwa
            native = "check"
    
    # Known issue 2: Words ending in -एR sound (verb forms) should retain final schwa
    # This covers both ए (letter U+090F) and े (vowel sign U+0947) followed by consonant
    if len(word) >= 2:
        last_char = word[-1]
        second_last = word[-2] if len(word) >= 2 else ''
        # Check if ends with consonant + र where the consonant has an e-vowel sound
        # This covers both ए (letter e) and े (vowel sign e) representing the e sound
        if last_char == 'र':  # ends with र
            # Check if second last character represents an e-vowel sound
            if second_last in ['ए', 'े']:  # ए (letter e) or े (vowel sign e)
                # Check if the output is missing the final schwa vowel
                # Expected ending should have a schwa (अ) sound at the end
                # For verbs like भएन, भएर etc. that should retain schwa
                # But be conservative - only flag if we're reasonably sure it's a verb form
                # For now, we'll check the output and let native speaker decide
                phones_str = " ".join(toks)
                if not phones_str.endswith('ə') and not phones_str.endswith('a'):
                    # Likely missing final schwa in verb ending
                    # Note: This may flag some non-verbs, but better to over-flag for review
                    native = "check"
    
    return {
        "original": original,
        "normalized": normalized,
        "tokenization": " ".join(tokens_word),
        "readable": readable,
        "ipa": ipa,
        "phones": " ".join(toks),
        "rule_ids": ", ".join(rule_ids),
        "status": status,
        "native": native,
        "branch": branch,
        "retain": retain,
        "src": src,
    }


def analyze_text(text):
    sentences = [s.strip() for s in re.split(r'(?<=[।])\s*', text) if s.strip()]
    results = []
    for sentence in sentences:
        words = tokenize_sentence(sentence)
        for w in words:
            results.append(analyze_word(w))
    return results


# ---------------------------------------------------------------------------
# Contextual Collision Screening (Step 4A) + --probe-context mode
# ---------------------------------------------------------------------------

# Small, evidence-based contrastive templates (natural Nepali, attested
# readings only). Keyed by the candidate surface; used ONLY to demonstrate
# noun vs verb vs attached vs false-positive contexts. The templates below
# cover the verified CLR homographs; new candidates are probed with the
# generic structure (noun copular, verb imperative, attached suffix,
# false-positive control) when a verb stem is attested.
_CONTRASTIVE_TEMPLATES = {
    "बस": {
        "noun": "बस आइपुग्यो।",
        "verb": "यहाँ बस।",
        "attached": "बसमा",
        "false": "यो बस।",
        "mixed": "बसबाट ओर्लेर यहाँ बस।",
    },
    "तार": {
        "noun": "बिजुलीको तार काटियो।",
        "verb": "नदी तार।",
        "attached": "तारको",
        "false": "यो तार हो।",
        "mixed": "तार काटेर उसलाई नदी तार।",
    },
    "खोल": {
        "noun": "किताबको खोल च्यातियो।",
        "verb": "ढोका खोल।",
        "attached": "खोलको",
        "false": "यो खोल हो।",
        "mixed": "किताबको खोल हटाएर किताब खोल।",
    },
    "भर": {
        "noun": "उसको भर नपर।",
        "verb": "फाराम भर।",
        "attached": "भरमा",
        "false": "यो भर हो।",
        "mixed": "उसको भर नपर, पहिले फाराम भर।",
    },
    "दल": {
        "noun": "राजनीतिक दल विभाजित भयो।",
        "verb": "पाउडर दल।",
        "attached": "दलको",
        "false": "यो दल हो।",
        "mixed": "राजनीतिक दलको पोस्टरमा पाउडर दल।",
    },
    "झर": {
        "noun": "खेतमा झर उम्रियो।",
        "verb": "रुखबाट तल झर।",
        "attached": "झरको",
        "false": "यो झर हो।",
    },
    "छुट": {
        "noun": "यो सामानमा छुट छ।",
        "verb": "बाटोमा छुट।",
        "attached": "छुटको",
        "false": "यो छुट हो।",
    },
    "तिर": {
        "noun": "धनुषको तिर हरायो।",
        "verb": "घरतिर जाऊ।",
        "attached": "तिरको",
        "false": "यो तिर हो।",
    },
    "बालेन": {
        "noun": "बालेन शाह आए।",
        "verb": "उसले बत्ती बालेन।",
        "attached": "बालेनले",
        "false": "मेयरले बत्ती बालेन।",
        "mixed": "बालेन शाहले बत्ती बालेन।",
    },
}

# ---------------------------------------------------------------------------
# GENERIC CLR candidate detection (unregistered noun–verb homographs)
# ---------------------------------------------------------------------------
# A token is a GENERIC candidate when it has a plausible bare-stem verb
# reading whose root is ALREADY attested by NSPC verb-stem resources (the
# same resources the matra-े+न and R8 rules trust), AND it is not in the
# verified CLR_REGISTRY. Only VERIFIED verb roots may ever be probed with a
# verb interpretation; invented tokens never are.
#
# _GENERIC_VERB_STEMS is an alias of nspc/core/verb_stems.py::
# VERIFIED_VERB_STEMS — the SINGLE authoritative general verb inventory
# shared with the engine. No verb evidence is invented here; a root must be
# registered in that shared resource first (workflow §9 separates general
# attestation from the specialized normalize._VERB_NEG_STEMS negative-form
# allowlist).
_GENERIC_VERB_STEMS = _VERIFIED_VERB_STEMS

# Natural, ATTESTED contrastive probes for the generic candidates that are
# already proven noun–verb collisions (native-validated via the R8 rules).
# Kept small and evidence-based; a candidate without an attested noun AND verb
# reading is NOT given generated probes (it stays PROVISIONAL instead).
_GENERIC_TEMPLATES = {
    "खेल": {
        "noun": "आज फुटबलको खेल हेर्यौं।",
        "verb": "तिमी खेल।",
        "attached": "खेलको",
        "false": "यो खेल हो।",
        "mixed": "खेल हेरेर तिमी खेल।",
    },
    "मान": {
        "noun": "उसको मान छ।",
        "verb": "तिमी मान।",
        "attached": "मानको",
        "false": "यो मान हो।",
    },
    "दिन": {
        "noun": "आज राम्रो दिन छ।",
        "verb": "म तिमीलाई दिन सक्छु।",
        "verb2": "तिमी दिन सक्छौ।",
        "attached": "दिनको",
        "false": "यो दिन हो।",
    },
    # ---- Expanded generic coverage (native-attested noun-verb collisions) --
    # Each root is in _GENERIC_VERB_STEMS (engine-attested verb stem) AND has a
    # genuine native noun reading. Templates are natural, attested sentences;
    # they do NOT invent readings. The engine currently renders these roots
    # identically in all contexts (they are unregistered) — the probes
    # demonstrate the uniform output so native review can decide on promotion
    # to CLR_REGISTRY.
    "बोल": {
        "noun": "उसको बोल मीठो छ।",
        "verb": "तिमी बोल।",
        "attached": "बोलको",
        "false": "यो बोल हो।",
        "mixed": "उसको बोल सुनेर तिमी बोल।",
    },
    "लेख": {
        "noun": "उसको लेख राम्रो छ।",
        "verb": "तिमी लेख।",
        "attached": "लेखको",
        "false": "यो लेख हो।",
        "mixed": "लेख पढेर तिमी लेख।",
    },
    "सुन": {
        "noun": "आमाको सुन हरायो।",
        "verb": "तिमी सुन।",
        "attached": "सुनको",
        "false": "यो सुन हो।",
    },
    "रोक": {
        "noun": "बाटोमा रोक लगाइयो।",
        "verb": "गाडी रोक।",
        "attached": "रोकको",
        "false": "यो रोक हो।",
    },
    "मिल": {
        "noun": "धान मिल चल्छ।",
        "verb": "तिमी सबैसँग मिल।",
        "attached": "मिलको",
        "false": "यो मिल हो।",
    },
    "भेट": {
        "noun": "उसको भेट भयो।",
        "verb": "तिमी भेट।",
        "attached": "भेटको",
        "false": "यो भेट हो।",
    },
    "राख": {
        "noun": "आगोको राख जम्मा गर।",
        "verb": "यहाँ राख।",
        "attached": "राखको",
        "false": "यो राख हो।",
    },
    # ---- Native Nepali noun-verb homographs (2nd expansion) ----------------
    # All ten roots are core Nepali verbs (नाच्नु, जित्नु, हार्नु, सोच्नु,
    # खोज्नु, दौड्नु, नाप्नु, तौल्नु, लुट्नु, ठग्नु) WITH a genuine native
    # Nepali noun reading — attested in nspc/core/verb_stems.py::
    # VERIFIED_VERB_STEMS so the "engine-attested" invariant holds. NO Hindi
    # nouns were added here.
    "नाच": {
        "noun": "उसको नाच हेर्यौं।",
        "verb": "तिमी नाच।",
        "attached": "नाचको",
        "false": "यो नाच हो।",
        "mixed": "उसको नाच हेरेर तिमी नाच।",
        "modifier": "राम्ररी नाच।",
        "loc": "मञ्चमा नाच।",
        "det": "यो नाच राम्रो छ।",
    },
    "जित": {
        "noun": "हाम्रो जित भयो।",
        "verb": "तिमी जित।",
        "attached": "जितको",
        "false": "यो जित हो।",
        "object": "धन जित।",
        "det": "यो जित हाम्रो हो।",
    },
    "हार": {
        "noun": "उसको हार भयो।",
        "verb": "तिमी हार।",
        "attached": "हारको",
        "false": "यो हार हो।",
        "det": "यो हार ठूलो हो।",
    },
    "सोच": {
        "noun": "उसको सोच राम्रो छ।",
        "verb": "तिमी सोच।",
        "attached": "सोचको",
        "false": "यो सोच हो।",
        "modifier": "राम्ररी सोच।",
        "det": "यो सोच राम्रो छ।",
    },
    "खोज": {
        "noun": "उसको खोज सकियो।",
        "verb": "तिमी खोज।",
        "attached": "खोजको",
        "false": "यो खोज हो।",
        "object": "उसलाई खोज।",
        "loc": "बजारमा खोज।",
        "det": "यो खोज सकियो।",
    },
    "दौड": {
        "noun": "बिहानको दौड भयो।",
        "verb": "तिमी दौड।",
        "attached": "दौडको",
        "false": "यो दौड हो।",
        "modifier": "छिटो दौड।",
        "loc": "यहाँ दौड।",
        "det": "यो दौड लामो छ।",
    },
    "नाप": {
        "noun": "उसको नाप गलत छ।",
        "verb": "तिमी नाप।",
        "attached": "नापको",
        "false": "यो नाप हो।",
        "object": "लम्बाइ नाप।",
        "modifier": "राम्ररी नाप।",
        "det": "यो नाप गलत छ।",
    },
    "तौल": {
        "noun": "उसको तौल बढ्यो।",
        "verb": "तिमी तौल।",
        "attached": "तौलको",
        "false": "यो तौल हो।",
        "object": "सामान तौल।",
        "det": "यो तौल ठिक छ।",
    },
    "लुट": {
        "noun": "बैंकको लुट भयो।",
        "verb": "तिमी लुट।",
        "attached": "लुटको",
        "false": "यो लुट हो।",
        "object": "सम्पत्ति लुट।",
        "det": "यो लुट भयो।",
    },
    "ठग": {
        "noun": "उसको ठग साथी छ।",
        "verb": "तिमी ठग।",
        "attached": "ठगको",
        "false": "यो ठग हो।",
        "object": "ग्राहक ठग।",
        "det": "यो ठग होइन।",
    },
}


def _is_verified_verb_stem(surface):
    """True only if the bare surface is a root in VERIFIED_VERB_STEMS
    (nspc/core/verb_stems.py) — the single authoritative general verb
    inventory shared with the engine. Never guesses from spelling, and
    never consults the specialized negative allowlist
    (normalize._VERB_NEG_STEMS), so a negative-form-only stem cannot
    enable generic CLR (§9)."""
    if surface in _VERIFIED_VERB_STEMS:
        return True
    return False


def _classify_unregistered(surface, prev, nxt):
    """Step 4A classification for a token NOT in CLR_REGISTRY.

    Returns one of: GENERIC_CLR_HIGH / GENERIC_CLR_MEDIUM / POSSIBLE_COLLISION /
    UNRESOLVED_COLLISION / NOT_A_COLLISION.

    Delegates to the SHARED production classifier (nspc/core/context_clr.py),
    the single source of truth also used by rules.bigram_context_override — so
    what is reported here is exactly what the engine produces (§13/§14).
    """
    return _ctxcls.classify_context(surface, prev=prev, nxt=nxt)["category"]


def _process_token_with_context(token, prev, nxt):
    """Run the full engine on one token with its real prev/nxt context."""
    lx = _lex.default()
    toks, tags, branch, retain, src = lx.process(token, prev=prev, nxt=nxt)
    return {
        "surface": token,
        "phones": " ".join(toks),
        "ipa": phones_to_ipa(toks),
        "branch": branch,
        "retain": retain,
        "src": src,
        "clr": _clr.explain(token, prev=prev, nxt=nxt)
        if token in _clr.CLR_SURFACES else None,
    }


def _classify_token(entry, ctx):
    """Step 4A classification: REGISTERED_CLR / NOT_A_COLLISION / etc."""
    if entry is None:
        return "NOT_A_COLLISION"
    # A registered surface that CLR resolved is REGISTERED_CLR.
    return "REGISTERED_CLR"


def _run_context_probe(surface, probes):
    """Run every generated contrastive sentence through the real engine and
    return per-probe results (actual phones + selected analysis). Uses the
    SINGLE public pipeline (nspc.core.text.phonemize_text) so context is
    resolved exactly as production does."""
    out = {}
    for label, sentence in probes.items():
        if sentence is None:
            continue
        res = {"sentence": sentence, "results": []}
        for r in _text.phonemize_text(sentence):
            # Match the surface, or the attached nominal form (surface + suffix).
            if r["text"] == surface or r["text"].startswith(surface):
                res["results"].append({
                    "surface": r["text"],
                    "phones": r["phones"],
                    "ipa": r["ipa"],
                    "branch": r["branch"],
                    "retain": r["retain"],
                    "src": r["source"],
                    "clr": _clr.explain(r["text"], prev=r["prev"], nxt=r["nxt"])
                    if r["text"] in _clr.CLR_SURFACES else None,
                })
        out[label] = res
    return out


def probe_context(text):
    """Run ordinary validation plus contextual collision screening.

    All token context comes from the SINGLE public pipeline
    (nspc.core.text.phonemize_text): sentence-aware tokenization, per-occurrence
    prev/nxt, and exactly the production lexicon/CLR path."""
    rows = []
    registered_seen = set()
    generic_high_seen = set()
    possible_seen = set()
    unresolved_seen = set()
    for r in _text.phonemize_text(text):
        w = r["text"]
        prev = r["prev"]
        nxt = r["nxt"]
        toks = r["tokens"]
        branch = r["branch"]
        retain = r["retain"]
        src = r["source"]
        base = {
            "original": w,
            "normalized": normalize_text_pipeline(w),
            "tokenization": " ".join(tokenize_sentence(w)),
            "readable": phones_to_readable(toks),
            "ipa": r["ipa"],
            "phones": r["phones"],
            "rule_ids": ", ".join(get_rule_ids(w, toks, branch, retain, src)),
            "status": "FAIL"
            if not toks
            else ("FAIL" if src == "rule" and not all(t in _inv.ALL_TOKENS for t in toks)
                  else ("PROVISIONAL" if src == "rule" else "PASS")),
            "native": "ok",
            "branch": branch,
            "retain": retain,
            "src": src,
            "prev": prev,
            "nxt": nxt,
            "clr": None,
            "clr_category": "NOT_A_COLLISION",
        }
        # Step 4A screening: REGISTERED_CLR first, then generic candidates.
        if w in _clr.CLR_SURFACES:
            ex = _clr.explain(w, prev=prev, nxt=nxt)
            base["clr"] = ex
            base["clr_category"] = "REGISTERED_CLR"
            registered_seen.add(w)
            possible_seen.add(w)
        else:
            cat = _classify_unregistered(w, prev, nxt)
            base["clr_category"] = cat
            if cat == "GENERIC_CLR_HIGH":
                generic_high_seen.add(w)
                possible_seen.add(w)
            elif cat in ("GENERIC_CLR_MEDIUM", "POSSIBLE_COLLISION",
                         "UNRESOLVED_COLLISION"):
                possible_seen.add(w)
                if cat == "UNRESOLVED_COLLISION":
                    unresolved_seen.add(w)
        rows.append(base)
    return {
        "rows": rows,
        "registered": sorted(registered_seen),
        "generic_high": sorted(generic_high_seen),
        "possible": sorted(possible_seen),
        "unresolved": sorted(unresolved_seen),
    }


def _print_probe_report(pc, logged=0):
    rows = pc["rows"]
    print("=" * 90)
    print("NSPC-KIT CONTEXTUAL COLLISION SCREENING REPORT (--probe-context)")
    print("=" * 90)
    print(f"{'Token':<20} {'IPA':<22} {'Status':<10} {'Native':<6} {'CLR':<14} {'Retain'}")
    print("-" * 90)
    for row in rows:
        clr_label = row["clr_category"] if row["clr"] else "NOT_A_COLLISION"
        clr_sel = ""
        if row["clr"]:
            clr_sel = row["clr"]["selected"]
        retain = "RETAIN" if row["retain"] else "DELETE"
        print(f"{row['original']:<20} {row['ipa']:<22} {row['status']:<10} "
              f"{row['native']:<6} {clr_sel:<14} {retain}")
    print("=" * 90)
    print(f"Total tokens: {len(rows)}")
    print(f"PASS: {sum(1 for r in rows if r['status']=='PASS')}")
    print(f"FAIL: {sum(1 for r in rows if r['status']=='FAIL')}")
    print(f"PROVISIONAL: {sum(1 for r in rows if r['status']=='PROVISIONAL')}")
    print()
    print("--- Contextual summary ---")
    print(f"Context-sensitive tokens detected: {len(pc['possible'])}")
    print(f"Registered CLR resolutions: {len(pc['registered'])}")
    print(f"Generic HIGH resolutions: {len(pc['generic_high'])}")
    print(f"Unresolved candidates: {len(pc['unresolved'])}")
    print(f"New candidates logged: {logged}")
    # Contrastive probes for every registered surface AND every generic-HIGH
    # candidate that appeared (both are reprocessed by the real engine).
    _labels = ("noun", "verb", "attached", "false", "mixed",
               "modifier", "object", "loc", "det")
    print()
    print("--- Contrastive context probes (reprocessed by the real engine) ---")
    for surface in pc["registered"]:
        probes = _CONTRASTIVE_TEMPLATES.get(surface)
        if not probes:
            continue
        print(f"\nWORD: {surface}  [REGISTERED_CLR]")
        for label in _labels:
            probe = probes.get(label)
            if not probe:
                continue
            results = _run_context_probe(surface, {label: probe})[label]
            if not results["results"]:
                print(f"  {label.upper():8} {probe:<32} -> (target not found)")
                continue
            for r in results["results"]:
                sel = "RETAIN" if r["retain"] else "DELETE"
                an = r["clr"]["selected"] if r["clr"] else "none"
                print(f"  {label.upper():8} {probe:<32} -> {r['ipa']:22} "
                      f"[{an} {sel}]")
    for surface in pc["generic_high"]:
        probes = _GENERIC_TEMPLATES.get(surface)
        if not probes:
            continue
        print(f"\nWORD: {surface}  [GENERIC_CLR_HIGH - unregistered candidate]")
        for label in _labels:
            probe = probes.get(label)
            if not probe:
                continue
            results = _run_context_probe(surface, {label: probe})[label]
            if not results["results"]:
                print(f"  {label.upper():8} {probe:<32} -> (target not found)")
                continue
            for r in results["results"]:
                sel = "RETAIN" if r["retain"] else "DELETE"
                an = r["clr"]["selected"] if r["clr"] else "none"
                print(f"  {label.upper():8} {probe:<32} -> {r['ipa']:22} "
                      f"[{an} {sel}]")
    print()
    print("NOTE: Only REGISTERED_CLR / GENERIC_CLR_HIGH change production output.")
    print("All other categories preserve the ordinary NSPC fallback.")


def _log_candidates(pc, original_text):
    """Append GENERIC/POSSIBLE/UNRESOLVED candidates to the optional log.
    Pure side-effect (file append); never changes phone output."""
    log_dir = os.path.join(os.path.dirname(__file__), "..", "docs", "validation")
    log_path = os.path.join(log_dir, "contextual_collision_candidates.md")
    candidates = [r for r in pc["rows"]
                  if r["clr_category"] in ("GENERIC_CLR_HIGH",
                                           "GENERIC_CLR_MEDIUM",
                                           "POSSIBLE_COLLISION",
                                           "UNRESOLVED_COLLISION")]
    if not candidates:
        return 0
    os.makedirs(log_dir, exist_ok=True)
    import datetime
    stamp = datetime.date.today().isoformat()
    if not os.path.exists(log_path):
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("# Contextual Collision Candidates (CLR discovery)\n\n")
            f.write("Appended automatically by `tools/validate_text.py "
                    "--probe-context --log-candidates`. Does not change phone "
                    "output. Production status values: OBSERVED / NEEDS_CONTEXT "
                    "/ NEEDS_NATIVE_REVIEW / PRONUNCIATION_NOT_DIFFERENT / "
                    "GENERIC_CLR_SUPPORTED / READY_FOR_REGISTRY / REGISTERED / "
                    "REJECTED.\n\n")
    with open(log_path, "a", encoding="utf-8") as f:
        for r in candidates:
            f.write("## %s (%s)\n" % (r["original"], stamp))
            f.write("- original sentence: %s\n" % original_text.strip())
            f.write("- prev: %s | nxt: %s\n" % (r["prev"], r["nxt"]))
            f.write("- current output: %s\n" % r["phones"])
            f.write("- possible alternative: noun/verb (RETAIN vs DELETE)\n")
            f.write("- verb stem verified: %s\n"
                    % ("yes" if _is_verified_verb_stem(r["original"]) else "uncertain"))
            f.write("- classification: %s\n" % r["clr_category"])
            f.write("- production status: OBSERVED\n\n")
    return len(candidates)


def main():
    parser = argparse.ArgumentParser(description="NSPC-Kit text-to-phones validation auto-runner")
    parser.add_argument("text", nargs="?", help="Input text/sentence")
    parser.add_argument("--file", help="Input file path")
    parser.add_argument("--csv", help="Output CSV path")
    parser.add_argument("--mode", default="default", choices=["default", "phonetic"])
    parser.add_argument("--probe-context", action="store_true",
                        help="run contextual collision screening (Step 4A): "
                             "classify each token, show CLR traces, and "
                             "reprocess natural contrastive contexts through "
                             "the engine")
    parser.add_argument("--log-candidates", action="store_true",
                        help="append unregistered collision candidates to "
                             "docs/validation/contextual_collision_candidates.md "
                             "(optional; never changes phone output)")
    args = parser.parse_args()

    if args.file:
        with open(args.file, encoding="utf-8") as f:
            text = f.read()
    elif args.text:
        text = args.text
    else:
        print("Provide text or --file")
        sys.exit(1)

    rows = analyze_text(text)
    if args.mode == "phonetic":
        rows = []
        sentences = [s.strip() for s in re.split(r'(?<=[।])\s*', text) if s.strip()]
        for sentence in sentences:
            words = tokenize_sentence(sentence)
            for w in words:
                rows.append(analyze_word(w, mode="phonetic"))

    if args.probe_context:
        pc = probe_context(text)
        logged = 0
        if args.log_candidates:
            logged = _log_candidates(pc, text)
        _print_probe_report(pc, logged=logged)
        if args.log_candidates and logged:
            print(f"\n[log] {logged} candidate(s) appended to "
                  f"docs/validation/contextual_collision_candidates.md")
        return 0

    # console report
    print("=" * 90)
    print("NSPC-KIT TEXT-TO-PHONES VALIDATION REPORT")
    print("=" * 90)
    # Header matching the required format: Token    IPA    Phones    Status    Native
    print(f"{'Token':<20} {'IPA':<20} {'Phones':<30} {'Status':<10} {'Native'}")
    print("-" * 90)
    for row in rows:
        print(f"{row['original']:<20} {row['ipa']:<20} {row['phones']:<30} {row['status']:<10} {row['native']}")
    print("=" * 90)
    print(f"Total tokens: {len(rows)}")
    print(f"PASS: {sum(1 for r in rows if r['status']=='PASS')}")
    print(f"FAIL: {sum(1 for r in rows if r['status']=='FAIL')}")
    print(f"PROVISIONAL: {sum(1 for r in rows if r['status']=='PROVISIONAL')}")

    if args.csv:
        fieldnames = ["original", "normalized", "tokenization", "readable",
                      "ipa", "phones", "rule_ids", "status", "native",
                      "branch", "retain", "src"]
        with open(args.csv, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames,
                                    extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        print(f"CSV written to {args.csv}")


if __name__ == "__main__":
    main()