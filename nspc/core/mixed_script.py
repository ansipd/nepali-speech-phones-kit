# -*- coding: utf-8 -*-
"""
nspc/core/mixed_script.py
=========================================================================
Mixed-script (Roman -> Devanagari) preprocessing for the Nepali G2P
frontend.

WHY: real Nepali TTS input is rarely 100% Devanagari. Speakers code-switch
("facebook नचलाइ station जाने हो र?"). Roman characters must be turned into
Devanagari BEFORE the number module and the Ohala phonology engine run, so the
downstream pipeline only ever sees Devanagari (and digits). Unhandled Roman
tokens would otherwise break word segmentation / the acoustic model.

DESIGN (two-tier, additive — does NOT touch the pure-Nepali core):
  Tier 1 (whitelist): a hardcoded lookup of common English loanwords whose
          dynamic transliteration is unreliable. Checked first.
  Tier 2 (offline rule mapper): if not whitelisted, convert via a built-in
          lightweight rule-based Roman->Devanagari mapper (Indic-phonetic
          approximation). This is the IMPLEMENTED path and works with NO
          external dependencies — fully offline and testable.

  FUTURE OPTIONAL UPGRADE (NOT implemented in v0): when the optional
          AI4Bharat IndicXlit library (Nepali "ne" code) is installed, it can
          be used as a smarter Tier 2 backend for unknown words. It is NOT a
          dependency and is NOT required; the offline rule mapper is the
          default. See _indicxlit_transliterate() (a no-op hook until enabled
          via `pip install indicxlit`).

Native-speaker ear (TTS listening) is the authority for the whitelist forms,
not the library's guess.

DETECTION: a token is "Roman" if it contains any ASCII A-Z / a-z character.
Pure Devanagari, digit, or punctuation tokens pass through untouched.
"""
import re

# A token is treated as containing Roman script if it has any ASCII letter.
_ROMAN_RE = re.compile(r"[A-Za-z]")
# Maximal runs of Roman letters inside a mixed token (used by the run
# transliterator so each contiguous English word is looked up as a whole).
_ROMAN_RUN_RE = re.compile(r"[A-Za-z]+")

# Tier 1: common loanwords whose dynamic transliteration is often wrong or
# unstable across engines. Forms verified against native-speaker pronunciation.
# (Add more as the native ear flags them.)
WHITELIST = {
    "facebook": "फेसबुक",
    "station": "स्टेसन",
    "hello": "हेलो",
    "google": "गुगल",
    "kathmandu": "काठमाडौं",
    "nepal": "नेपाल",
    "pokhara": "पोखरा",
    "whatsapp": "वाट्सएप",
    "youtube": "युट्युब",
    "internet": "इन्टरनेट",
    "computer": "कम्प्युटर",
    "mobile": "मोबाइल",
    "phone": "फोन",
    "bus": "बस",
    "school": "स्कुल",
    "college": "कलेज",
    "online": "अनलाइन",
    "email": "इमेल",
    "message": "मेसेज",
    "video": "भिडियो",
    "number": "नम्बर",
    
    # News & portals
    "merolagani": "मेरो लगानी",

    # OOV batch 2026-09-24 (owner-ruled Latin bleed). Roman tokens never reach
    # the Devanagari lexicon, so the loan reading is pinned HERE (Tier 1) as
    # the native-accented spelling the phonology engine then reads correctly:
    #   digital   -> डिजिटल    -> D i j i T a l
    #   newspaper -> न्युजपेपर -> n y u j p e p a r
    # (youtube was already pinned above -> युट्युब -> y u T y u b.)
    "digital": "डिजिटल",
    "newspaper": "न्युजपेपर",
    
    # Time formats
    "am": "ए एम",
    "pm": "पी एम",
    
    # English month abbreviations
    "jan": "जनवरी",
    "feb": "फेब्रुअरी",
    "mar": "मार्च",
    "apr": "अप्रिल",
    "may": "मे",
    "jun": "जुन",
    "jul": "जुलाई",
    "aug": "अगस्ट",
    "sep": "सेप्टेम्बर",
    "oct": "अक्टोबर",
    "nov": "नोभेम्बर",
    "dec": "डिसेम्बर",

    # ------------------------------------------------------------------
    # SINGLE ENGLISH LIST (2026-11-19).
    #
    # Before this, the full-text path used this dictionary while the
    # single-word path used normalize_text.LOAN_LATIN (19 words) and the two
    # had drifted: 8 words existed only in the other list, and "internet" was
    # spelled two ways. These entries are the former LOAN_LATIN values, moved
    # here so both paths can read ONE table. normalize_text.LOAN_LATIN now
    # aliases the merged dictionary (see ENGLISH below).
    # ------------------------------------------------------------------
    "vaccine": "भ्याक्सिन",
    "download": "डाउनलोड",
    "south": "साउथ",
    "wife": "वाइफ",
    "cycle": "साइकल",
    "line": "लाइन",
    "council": "काउन्सिल",
    "down": "डाउन",

    # Everyday code-switch words a news/Nepali sentence actually contains.
    # Native-accented loan spellings, so the phonology engine reads them the
    # same way it reads the Devanagari form directly.
    "software": "सफ्टवेयर",
    "update": "अपडेट",
    "windows": "विन्डोज",
    "linux": "लिनक्स",
    "twitter": "ट्विटर",
    "viber": "भाइबर",
    "tiktok": "टिकटक",
    "iphone": "आइफोन",
    "android": "एन्ड्रोइड",
    "covid": "कोभिड",
    "zoom": "जुम",
    "pizza": "पिज्जा",
    "taxi": "ट्याक्सी",
    "quiz": "क्विज",
    "xylophone": "जाइलोफोन",
    "chocolate": "चकलेट",
    "dance": "डान्स",
    "note": "नोट",
    "world": "वर्ल्ड",
    "modi": "मोदी",
    "omicron": "ओमिक्रोन",
    "usa": "यु एस ए",
    "bbc": "बी बी सी",
    "app": "एप",
    "apps": "एप्स",
    "podcast": "पोडकास्ट",
    "website": "वेबसाइट",
    "server": "सर्भर",
    "data": "डेटा",
    "file": "फाइल",
    "login": "लगइन",
    "password": "पासवर्ड",
    "instagram": "इन्स्टाग्राम",
    "messenger": "मेसेन्जर",
    "telegram": "टेलिग्राम",
    "camera": "क्यामेरा",
    "photo": "फोटो",
    "battery": "ब्याट्री",
    "charger": "चार्जर",
    "laptop": "ल्यापटप",
    "desktop": "डेस्कटप",
    "mouse": "माउस",
    "keyboard": "किबोर्ड",
    "printer": "प्रिन्टर",
    "wifi": "वाइफाइ",
    "router": "राउटर",
    "link": "लिङ्क",
    "click": "क्लिक",
    "share": "सेयर",
    "post": "पोस्ट",
    "story": "स्टोरी",
    "live": "लाइभ",
    "stream": "स्ट्रिम",
    "channel": "च्यानल",
    "news": "न्युज",
    "report": "रिपोर्ट",
    "budget": "बजेट",
    "bank": "बैंक",
    "market": "मार्केट",
    "price": "प्राइस",
    "stock": "स्टक",
    "trading": "ट्रेडिङ",
    "investor": "इन्भेस्टर",
    "company": "कम्पनी",
    "office": "अफिस",
    "manager": "म्यानेजर",
    "doctor": "डाक्टर",
    "hospital": "हस्पिटल",
    "student": "स्टुडेन्ट",
    "teacher": "टिचर",
    "exam": "इग्जाम",
    "result": "रिजल्ट",
    "problem": "प्रोब्लम",
    "project": "प्रोजेक्ट",
    "meeting": "मिटिङ",
    "http": "एच टी टी पी",
    "https": "एच टी टी पी एस",
    "www": "डब्ल्यु डब्ल्यु डब्ल्यु",
    "com": "कम",
    "org": "ओ आर जी",
    "gov": "गभ",
    "edu": "इडियु",
    "net": "नेट",
    "np": "एन पी",
    "info": "इन्फो",
    "usb": "यु एस बी",
    "gpt": "जी पी टी",
    "ai": "ए आइ",
    "ceo": "सी ई ओ",
    "it": "आइ टी",
    "pdf": "पी डी एफ",
    "sms": "एस एम एस",
    "mbbs": "एम बी बी एस",
    "nrb": "एन आर बी",
    "npr": "एन पी आर",
    "usd": "यु एस डी",
    "eur": "युरो",
    "balen": "बालेन",
    "shah": "शाह",
    "gmail": "जीमेल",
    "python": "पाइथन",
    "chatgpt": "च्याट जी पी टी",
    "ios": "आइ ओ एस",
    "macbook": "म्याकबुक",
    "khalti": "खल्ती",
    "esewa": "ई सेवा",
    "ktm": "के टी एम",
    "ekantipur": "ई कान्तिपुर",
    "id": "आइ डी",
    "js": "जे एस",
    "sql": "एस क्यु एल",
    "api": "ए पी आइ",
    "html": "एच टी एम एल",
    "css": "सी एस एस",
    "node": "नोड",
    "mbps": "एम बी पी एस",
    "gbps": "जी बी पी एस",
    "kbps": "के बी पी एस",
    "ghz": "गीगाहर्ज",
    "mhz": "मेगाहर्ज",
    "khz": "किलोहर्ज",
    "hz": "हर्ज",
    "gb": "जी बी",
    "mb": "एम बी",
    "tb": "टी बी",
    "kb": "के बी",
    "mp": "एम पी",
    "vat": "भ्याट",
    "pan": "प्यान",
    "sim": "सिम",
    "lang": "ल्याङ",
    "ne": "एन ई",
}

# Case-sensitive SI units so uppercase acronyms like CM (Chief Minister) and ML (Machine Learning)
# are NEVER misread as centimeter/milliliter.
_CASE_SENSITIVE_UNITS = {
    "ml": "मिलिलिटर",
    "mL": "मिलिलिटर",
    "mg": "मिलिग्राम",
    "kg": "किलोग्राम",
    "km": "किलोमिटर",
    "cm": "सेन्टिमिटर",
    "mm": "मिलिमिटर",
}

# Tier 1b: GENERAL English-loanword dictionary (non-brand, everyday/technical
# English that gets code-switched into Nepali text). Unlike the WHITELIST above
# (fixed brand/frequency words), these are OPEN words whose Indic-phonetic rule
# fallback is unreliable (NEPSE -> *णएप्सए, Demand -> *डएमअण्ड). The canonical
# Devanagari here is the native-accented loanword spelling, which the phonology
# engine then reads correctly. Lowercased lookup.
LOANWORDS = {
    # market / finance / trading terms
    "nepse": "नेप्से",
    "demand": "डिमान्ड",
    "trend": "ट्रेन्ड",
    "float": "फ्लोट",
    "correction": "करेक्सन",
    "momentum": "मोमेन्टम",
    "distribution": "डिस्ट्रिब्युसन",
    "phase": "फेज",
    "dominance": "डोमिनेन्स",
    "reversal": "रिभर्सल",
    "driven": "ड्रिभन",
    "structure": "स्ट्रक्चर",
    "emotion": "इमोसन",
    "order": "अर्डर",
    "orders": "अर्डर्स",
    "sell": "सेल",
    "book": "बुक",
    "wait": "वेट",
    "out": "आउट",
    "for": "फर",
    "not": "नट",
    "low": "लो",
    "day": "डे",
    "colour": "कलर",
    "limited": "लिमिटेड",
    # company/brand names
    "everest": "एभरेस्ट",
    "nabil": "नबिल",
    # acronyms (spelled out)
    "ecl": "ई सी एल",
    "ipo": "आइपीओ",
    "fomo": "फोमो",
    "fearofmissing": "फियर अफ मिसिङ",
    # owner ruling 2026-09-20: all-caps initialisms read letter-by-letter
    "tta": "टी टी ए",
    "spa": "एस पी ए",
    "ssa": "एस एस ए",
}

# THE single English -> Devanagari lookup. Both the full-text path
# (normalize_mixed_script) and the single-word path (text.phonemize_word)
# read this table, so a word can never get two different answers depending
# on whether it arrived alone or inside a sentence.
ENGLISH = dict(WHITELIST)
ENGLISH.update(LOANWORDS)

# ---------------------------------------------------------------------------
# Tier 2a: optional ML transliteration (AI4Bharat IndicXlit), lazy import.
# ---------------------------------------------------------------------------
def _indicxlit_transliterate(roman):
    """Translate a Roman string to Devanagari via IndicXlit (Nepali "ne").

    Returns the Devanagari string, or None if the library is unavailable or
    fails. Never raises — the caller falls back to the rule-based mapper.
    """
    try:
        from indicxlit import XlitEngine  # optional dependency
    except Exception:
        return None
    try:
        eng = XlitEngine("ne", beam_width=1)
        out = eng.translit_word(roman, topk=1)
        # indicxlit returns a list of candidates; take the top one.
        if isinstance(out, list) and out:
            return out[0]
        if isinstance(out, str) and out:
            return out
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# Tier 2b: offline English -> Devanagari letter-to-sound mapper.
#
# English spelling is not phonetic, so this is NOT a letter-by-letter
# transliteration. It reads the common English graphemes the way an English
# speaker says them, then writes the result with Devanagari matras: a vowel
# after a consonant is a mark on that consonant, not a separate standing
# letter. It handles silent final -e, soft c/g, the usual digraphs, and maps
# every English letter (including z/x/q/v) to a Devanagari sound. It never
# leaves raw ASCII letters in the output.
# ---------------------------------------------------------------------------
# Vowel graphemes -> list of (matra, independent) parts. A part with a matra
# is written as that matra after a consonant, or as the independent letter at
# the start of a word / after another vowel. A part with matra=None is always
# independent (second half of sequences like "ai" -> ा + इ).
_VOWEL_GRAPHEMES = [
    ("eigh", [("े", "ए")]),
    ("igh", [("ाइ", "आइ")]),
    ("ough", [("ो", "ओ")]),
    ("ee", [("ी", "ई")]),
    ("ea", [("ी", "ई")]),
    ("ie", [("ाइ", "आइ")]),
    ("oo", [("ु", "उ")]),
    ("ou", [("ा", "आ"), (None, "उ")]),
    ("ow", [("ो", "ओ")]),
    ("oa", [("ो", "ओ")]),
    ("oi", [("ो", "ओ"), (None, "इ")]),
    ("oy", [("ो", "ओ"), (None, "इ")]),
    ("ai", [("ा", "आ"), (None, "इ")]),
    ("ay", [("े", "ए")]),
    ("au", [("ो", "ओ")]),
    ("aw", [("ो", "ओ")]),
    ("ue", [("ु", "उ")]),
    ("ew", [("्यु", "यु")]),
    ("ei", [("े", "ए")]),
    ("aa", [("ा", "आ")]),
    ("a", [("", "अ")]),
    ("e", [("े", "ए")]),
    ("i", [("ि", "इ")]),
    ("o", [("ो", "ओ")]),
    ("u", [("ु", "उ")]),
    # 'y' reaches the vowel table only when the consonant pass declined it
    # (word-final or between consonants): city -> सिटी.
    ("y", [("ी", "ई")]),
]
_AEIOU = set("aeiou")

# Magic-e: the silent final -e lengthens the last vowel.
_MAGIC_E = {"a": [("े", "ए")], "e": [("ी", "ई")],
            "i": [("ाइ", "आइ")], "o": [("ो", "ओ")], "u": [("ु", "उ")]}

# Single-letter consonants (with inherent अ; the engine's own schwa rules
# then keep or delete it exactly as for a Devanagari word).
_CONS = {
    "k": "क", "g": "ग", "j": "ज", "z": "ज",
    "t": "ट", "d": "ड", "n": "न", "p": "प", "b": "ब",
    "f": "फ", "v": "व", "w": "व", "s": "स", "h": "ह",
    "l": "ल", "r": "र", "m": "म", "y": "य",
}
# Multi-letter consonant graphemes, longest first.
_CONS_DIGRAPHS = [
    ("tch", "च"), ("sch", "स्क"), ("sh", "श"), ("ch", "च"),
    ("ph", "फ"), ("th", "थ"), ("wh", "व"), ("ck", "क"),
    ("gh", "ग"), ("ng", "ङ्ग"), ("qu", "क्व"),
]
_HALANT = "्"
# All-caps words are read as letter names.
_LETTER_NAMES = {
    "a": "ए", "b": "बी", "c": "सी", "d": "डी", "e": "ई", "f": "एफ",
    "g": "जी", "h": "एच", "i": "आइ", "j": "जे", "k": "के", "l": "एल",
    "m": "एम", "n": "एन", "o": "ओ", "p": "पी", "q": "क्यु", "r": "आर",
    "s": "एस", "t": "टी", "u": "यु", "v": "भी", "w": "डब्ल्यु",
    "x": "एक्स", "y": "वाइ", "z": "जेड",
}
# Common word endings, appended as a unit (longest first).
_TAILS = [
    ("ation", "एसन"), ("tion", "सन"), ("sion", "सन"),
    ("ment", "मेन्ट"), ("ness", "नेस"), ("less", "लेस"),
    ("ful", "फुल"), ("ing", "िङ"), ("ly", "ली"), ("ous", "स"),
    ("ble", "बल"), ("ple", "पल"), ("tle", "टल"), ("dle", "डल"),
    ("cle", "कल"), ("gle", "गल"), ("kle", "कल"), ("fle", "फल"),
    ("zle", "जल"), ("er", "र"), ("ed", "ड"),
]


def _match_vowel(s, i):
    for key, parts in _VOWEL_GRAPHEMES:
        if s.startswith(key, i):
            return key, parts
    return None, None


def _consonant_at(s, i, word_start):
    """Return (dev, consumed) for a consonant grapheme at i, else (None, 0)."""
    ch = s[i]
    # 'y' is a vowel at the end of a word or between consonants (city, cycle).
    if ch == "y":
        prev_cons = i > 0 and s[i - 1] not in _AEIOU
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if prev_cons and (i == len(s) - 1 or nxt not in _AEIOU):
            return None, 0
    if word_start:
        if s.startswith("kn", i):
            return "न", 2
        if s.startswith("wr", i):
            return "र", 2
        if s.startswith("ps", i):
            return "स", 2
        if ch == "x":
            return "ज", 1
    for key, dev in _CONS_DIGRAPHS:
        if s.startswith(key, i):
            return dev, len(key)
    if ch == "c":
        nxt = s[i + 1] if i + 1 < len(s) else ""
        return ("स", 1) if nxt in "eiy" else ("क", 1)
    if ch == "g":
        nxt = s[i + 1] if i + 1 < len(s) else ""
        return ("ज", 1) if nxt in "eiy" else ("ग", 1)
    if ch == "x":
        return "क्स", 1
    if ch in _CONS:
        if i + 1 < len(s) and s[i + 1] == ch:
            # A doubled consonant is one sound. "zz" keeps the Nepali
            # geminate spelling (pizza -> पिज्जा); the rest collapse.
            if ch == "z":
                return "ज्ज", 2
            return _CONS[ch], 2
        return _CONS[ch], 1
    return None, 0


def _all_caps(s):
    return len(s) >= 2 and s.isalpha() and s.upper() == s


def _rule_transliterate(roman):
    """Read a Roman token as English and return a Devanagari string.

    Acronyms and single technical letters are read as letter names. Ordinary
    words go through the grapheme reader above. Non-letters (digits,
    punctuation) inside the token are preserved verbatim.
    """
    if _all_caps(roman) or (len(roman) == 1 and roman.isalpha()):
        return " ".join(_LETTER_NAMES.get(c.lower(), c) for c in roman
                        if c.isalpha())

    s = roman.lower()
    # Find a known tail, but only when a real stem is left in front of it.
    tail = ""
    for ending, dev in _TAILS:
        if s.endswith(ending) and len(s) > len(ending) + 2:
            tail = dev
            s = s[:-len(ending)]
            break

    # Silent final -e (note, cake, time) and consonant+"le" (little, table).
    magic_idx = -1
    if not tail and len(s) > 2 and s.endswith("e"):
        if s[-2] not in _AEIOU and (s[-3] in _AEIOU or s.endswith("le")):
            s = s[:-1]
            for k in range(len(s) - 1, -1, -1):
                if s[k] in _AEIOU:
                    magic_idx = k
                    break

    out = []
    state = "start"  # "cons" | "vowel" | "other"
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if not ch.isalpha():
            out.append(ch)
            state = "other"
            i += 1
            continue
        dev, used = _consonant_at(s, i, i == 0)
        if dev is not None:
            if state == "cons":
                out.append(_HALANT)
            out.append(dev)
            state = "cons"
            i += used
            continue
        key, parts = _match_vowel(s, i)
        if key is None:
            # Unknown letter: keep it out of the ASCII channel by spelling it.
            out.append(_LETTER_NAMES.get(ch, ""))
            state = "vowel"
            i += 1
            continue
        if key == "a" and i == 1 and s[0] == "w":
            parts = [("ा", "आ")]          # wa- -> वा (water, watch)
        if i == magic_idx:
            parts = _MAGIC_E.get(key, parts)
        if state == "cons":
            first = True
            for matra, indep in parts:
                if first and matra is not None:
                    out.append(matra)
                else:
                    out.append(indep)
                first = False
            if key == "a" and i == n - 1 and i != magic_idx:
                out.append("ा")           # word-final -a (pizza)
        else:
            out.append("".join(indep for _m, indep in parts))
        state = "vowel"
        i += len(key)

    result = "".join(out)
    return result + tail


# ---------------------------------------------------------------------------
# Tier 2b-Indic: Nepali / Indic Romanized proper-noun detector & phonetic
# transliterator.
#
# Prevents Nepali surnames and place names (e.g. Ghimire, Adhikari, Bhattarai,
# Gurung, Tamang, Pokhrel, Koirala, Dhungana, Lalitpur) from being mangled by
# English silent-e / non-aspirated heuristics (e.g. Ghimire -> *गाइमाइर).
# ---------------------------------------------------------------------------
_INDIC_EXACT = {
    "ghimire": "घिमिरे",
    "adhikari": "अधिकारी",
    "bhattarai": "भट्टराई",
    "koirala": "कोइराला",
    "pokhrel": "पोखरेल",
    "pokharel": "पोखरेल",
    "paudel": "पौडेल",
    "poudel": "पौडेल",
    "gurung": "गुरुङ",
    "tamang": "तामाङ",
    "shrestha": "श्रेष्ठ",
    "thapa": "थापा",
    "karki": "कार्की",
    "khadka": "खड्का",
    "basnet": "बस्नेत",
    "bista": "बिष्ट",
    "dahal": "दहाल",
    "deuba": "देउवा",
    "oli": "ओली",
    "prachanda": "प्रचण्ड",
    "neupane": "न्यौपाने",
    "acharya": "आचार्य",
    "subedi": "सुबेदी",
    "regmi": "रेग्मी",
    "parajuli": "पराजुली",
    "rijal": "रिजाल",
    "baral": "बराल",
    "sapkota": "सापकोटा",
    "kafle": "काफ्ले",
    "lamsal": "लम्साल",
    "pandey": "पाण्डे",
    "joshi": "जोशी",
    "bhatta": "भट्ट",
    "bhandari": "भण्डारी",
    "gautam": "गौतम",
    "aryal": "अर्याल",
    "khanal": "खनाल",
    "gyawali": "ज्ञवाली",
    "chalise": "चालिसे",
    "dhakal": "ढकाल",
    "dhungana": "ढुङ्गाना",
    "dhungel": "ढुङ्गेल",
    "devkota": "देवकोटा",
    "maharjan": "महर्जन",
    "tuladhar": "तुलाधर",
    "shakya": "शाक्य",
    "manandhar": "मानन्धर",
    "pradhan": "प्रधान",
    "maskey": "मास्के",
    "sherpa": "शेर्पा",
    "magar": "मगर",
    "limbu": "लिम्बू",
    "tharu": "थारू",
    "yadav": "यादव",
    "chaudhary": "चौधरी",
    "chhetri": "छेत्री",
    "kshetri": "क्षत्री",
    "khatiwada": "खतिवडा",
    "lamichhane": "लामिछाने",
    "timalsina": "तिमल्सिना",
    "timsina": "तिम्सिना",
    "upreti": "उप्रेती",
    "sigdel": "सिग्देल",
    "silwal": "सिलवाल",
    "wagle": "वाग्ले",
    "luitel": "लुइँटेल",
    "kandel": "कँडेल",
    "sharma": "शर्मा",
    "tiwari": "तिवारी",
    "mishra": "मिश्र",
    "gorkha": "गोर्खा",
    "lalitpur": "ललितपुर",
    "bhaktapur": "भक्तपुर",
    "biratnagar": "विराटनगर",
    "birgunj": "वीरगञ्ज",
    "dharan": "धरान",
    "butwal": "बुटवल",
    "hetauda": "हेटौँडा",
    "janakpur": "जनकपुर",
    "nepalgunj": "नेपालगञ्ज",
    "dhangadhi": "धनगढी",
    "chitwan": "चितवन",
    "mustang": "मुस्ताङ",
    "manang": "मनाङ",
    "ilam": "इलाम",
    "jhapa": "झापा",
    "morang": "मोरङ",
    "kaski": "कास्की",
    "palpa": "पाल्पा",
    "surkhet": "सुर्खेत",
    "jumla": "जुम्ला",
    "dolpa": "डोल्पा",
    "okhaldhunga": "ओखलढुङ्गा",
    "sindhupalchok": "सिन्धुपाल्चोक",
    "solukhumbu": "सोलुखुम्बु",
    # Expanded common Nepali surnames & 77-district / major-town proper nouns
    "poudyal": "पौड्याल",
    "paudyal": "पौड्याल",
    "budhathoki": "बुढाथोकी",
    "phuyal": "फुयाल",
    "pudasaini": "पुडासैनी",
    "niraula": "निरौला",
    "chapagain": "चापागाईँ",
    "sedhai": "सेढाईँ",
    "sedhain": "सेढाईँ",
    "humagain": "हुमागाईँ",
    "marahatta": "मरहट्टा",
    "gajurel": "गजुरेल",
    "sitaula": "सिटौला",
    "baskota": "बास्कोटा",
    "ranjitkar": "रञ्जितकार",
    "bajracharya": "बज्राचार्य",
    "karmacharya": "कर्माचार्य",
    "rajbhandari": "राजभण्डारी",
    "bhatta": "भट्ट",
    "rijal": "रिजाल",
    "pokhrel": "पोखरेल",
    "gautam": "गौतम",
    "thakuri": "ठकुरी",
    "kunwar": "कुँवर",
    "bohora": "बोहरा",
    "bohara": "बोहरा",
    "rawat": "रावत",
    "rawal": "रावल",
    "khadgi": "खड्गी",
    "shahi": "शाही",
    "mahato": "महतो",
    "mandal": "मण्डल",
    "jha": "झा",
    "thakur": "ठाकुर",
    "sah": "साह",
    "saha": "साह",
    "karn": "कर्ण",
    "karna": "कर्ण",
    "rai": "राई",
    "sunuwar": "सुनुवार",
    "chepang": "चेपाङ",
    "newar": "नेवार",
    "tansen": "तानसेन",
    "besisahar": "बेसीसहर",
    "jomsom": "जोमसोम",
    "syangja": "स्याङ्जा",
    "tanahun": "तनहुँ",
    "tanahu": "तनहुँ",
    "lamjung": "लमजुङ",
    "dhading": "धादिङ",
    "rasuwa": "रसुवा",
    "ramechhap": "रामेछाप",
    "taplejung": "ताप्लेजुङ",
    "sankhuwasabha": "संखुवासभा",
    "arghakhanchi": "अर्घाखाँची",
    "pyuthan": "प्युठान",
    "jajarkot": "जाजरकोट",
    "doti": "डोटी",
    "baitadi": "बैतडी",
    "darchula": "दार्चुला",
    "bhojpur": "भोजपुर",
    "dhankuta": "धनकुटा",
    "khotang": "खोटाङ",
    "panchthar": "पाँचथर",
    "sunsari": "सुनसरी",
    "terhathum": "तेह्रथुम",
    "udayapur": "उदयपुर",
    "bara": "बारा",
    "dhanusha": "धनुषा",
    "mahottari": "महोत्तरी",
    "parsa": "पर्सा",
    "rautahat": "रौतहट",
    "saptari": "सप्तरी",
    "sarlahi": "सर्लाही",
    "siraha": "सिराहा",
    "dolakha": "दोलखा",
    "kavre": "काभ्रे",
    "kavrepalanchok": "काभ्रेपलाञ्चोक",
    "makwanpur": "मकवानपुर",
    "nuwakot": "नुवाकोट",
    "sindhuli": "सिन्धुली",
    "baglung": "बागलुङ",
    "myagdi": "म्याग्दी",
    "nawalpur": "नवलपुर",
    "nawalparasi": "नवलपरासी",
    "parbat": "पर्वत",
    "banke": "बाँके",
    "bardiya": "बर्दिया",
    "dang": "दाङ",
    "gulmi": "गुल्मी",
    "kapilvastu": "कपिलवस्तु",
    "parasi": "परासी",
    "rolpa": "रोल्पा",
    "rukum": "रुकुम",
    "rupandehi": "रुपन्देही",
    "dailekh": "दैलेख",
    "humla": "हुम्ला",
    "kalikot": "कालिकोट",
    "mugu": "मुगु",
    "salyan": "सल्यान",
    "achham": "अछाम",
    "bajhang": "बझाङ",
    "bajura": "बाजुरा",
    "dadeldhura": "डडेलधुरा",
    "kailali": "कैलाली",
    "kanchanpur": "कञ्चनपुर",
    # Additional Nepali surnames & major municipalities/towns
    "bhattachan": "भट्टाचन",
    "gauchan": "गौचन",
    "sherchan": "शेरचन",
    "thakali": "थकाली",
    "lama": "लामा",
    "prasai": "प्रसाईँ",
    "mainali": "मैनाली",
    "rimal": "रिमाल",
    "khatri": "खत्री",
    "dhamala": "धमला",
    "dhami": "धामी",
    "lohani": "लोहनी",
    "osti": "ओस्ती",
    "gnawali": "ज्ञवाली",
    "pathak": "पाठक",
    "pangeni": "पङ्गेनी",
    "pageni": "पङ्गेनी",
    "banjade": "बन्जाडे",
    "bhusal": "भुसाल",
    "belbase": "बेलबासे",
    "panthi": "पन्थी",
    "awasthi": "अवस्थी",
    "chaulagain": "चौलागाईँ",
    "thapaliya": "थपलिया",
    "baniya": "बनियाँ",
    "prajapati": "प्रजापति",
    "suwal": "सुवाल",
    "shilpakar": "शिल्पकार",
    "chitrakar": "चित्रकार",
    "tamrakar": "ताम्राकार",
    "kansakar": "कंसाकार",
    "itahari": "इटहरी",
    "damak": "दमक",
    "birtamode": "बिर्तामोड",
    "birtamod": "बिर्तामोड",
    "lahan": "लहान",
    "rajbiraj": "राजविराज",
    "tulsipur": "तुलसीपुर",
    "ghorahi": "घोराही",
    "tikapur": "टीकापुर",
    "mahendranagar": "महेन्द्रनगर",
    "dhulikhel": "धुलिखेल",
    "banepa": "बनेपा",
    "panauti": "पनौती",
    "phidim": "फिदिम",
    "sandhikharka": "सन्धिखर्क",
    "tamghas": "तम्घास",
    "waling": "वालिङ",
    "banskota": "बाँस्कोटा",
    "pahari": "पहरी",
    "pahadi": "पहाडी",
    "bhetwal": "भेटवाल",
    # Major Nepali landmarks, peaks, rivers, surnames, & common Romanized Nepali words
    "phewa": "फेवा",
    "annapurna": "अन्नपूर्ण",
    "gandaki": "गण्डकी",
    "sagarmatha": "सगरमाथा",
    "machhapuchhre": "माछापुच्छ्रे",
    "dhaulagiri": "धौलागिरि",
    "langtang": "लाङटाङ",
    "pashupatinath": "पशुपतिनाथ",
    "swayambhunath": "स्वयम्भूनाथ",
    "boudhanath": "बौद्धनाथ",
    "bagmati": "बागमती",
    "karnali": "कर्णाली",
    "narayani": "नारायणी",
    "trishuli": "त्रिशूली",
    "rara": "रारा",
    "malla": "मल्ल",
    "rana": "राणा",
    "amatya": "अमात्य",
    "namaste": "नमस्ते",
    "dhanyabad": "धन्यवाद",
    "tapai": "तपाईँ",
    "aaja": "आज",
    "kasto": "कस्तो",
    "sathi": "साथी",
    "mausam": "मौसम",
    "ramro": "राम्रो",
    "bholi": "भोलि",
    "chha": "छ",
    "janchhu": "जान्छु",
    "mero": "मेरो",
    "ghar": "घर",
    "naam": "नाम",
    "kattel": "कट्टेल",
    "jaisi": "जैसी",
    "wasti": "वस्ती",
    "chautara": "चौतारा",
    "charikot": "चरिकोट",
    "dipayal": "दिपायल",
    "amargadhi": "अमरगढी",
    "putalibazar": "पुतलीबजार",
    "gaighat": "गाईघाट",
    "inaruwa": "इनरुवा",
    "bhadrapur": "भद्रपुर",
    "gaur": "गौर",
    "kalaiya": "कलैया",
}

# English words containing bh/dh/gh/kh/jh that must NOT trigger Indic fallback.
_NON_INDIC_WORDS = frozenset({
    "ghost", "ghosts", "ghetto", "ghoul", "spaghetti", "yogurt", "yoghurt",
    "khaki", "kiosk", "adhere", "adhesion", "adhesive", "abhor", "abhorrent",
    "subhead", "clubhouse", "redhead", "godhead", "boldhead", "hardhead",
    "ahead", "behind", "behold", "childhood", "neighborhood", "neighbourhood",
    "likelihood", "falsehood", "adulthood", "brotherhood", "motherhood",
    "fatherhood", "boyhood", "girlhood", "widowhood", "knighthood", "priesthood",
    "livelihood", "shorthand", "backhand", "forehand", "beforehand", "underhand",
    "secondhand", "firsthand", "righthand", "lefthand", "farmhouse", "warehouse",
    "courthouse", "lighthouse", "greenhouse", "penthouse", "boathouse", "townhouse",
    "workhouse", "schoolhouse", "guardhouse", "madhouse", "bathhouse", "powerhouse",
    "birdhouse", "treehouse", "doghouse", "playhouse", "outhouse", "roughhouse",
    "slaughterhouse", "greenhouse", "blockhouse", "gatehouse", "steakhouse",
    "coffeehouse", "teahouse", "clubhouse", "roadhouse", "watchhouse",
    "rough", "tough", "enough", "cough", "laugh", "dough", "though", "through",
    "thought", "bought", "brought", "fought", "sought", "ought", "nought",
    "caught", "taught", "daughter", "slaughter", "naughty", "haughty",
    "high", "sigh", "thigh", "nigh", "light", "night", "right", "sight",
    "might", "fight", "tight", "bright", "flight", "fright", "plight", "slight",
    "height", "weight", "eight", "freight", "neighbor", "neighbour", "weigh",
    "sleigh", "straight", "delight", "midnight", "tonight", "sunlight", "daylight",
    "highlight", "spotlight", "insight", "oversight", "copyright", "outright",
    "upright", "alright", "fortnight", "playwright", "birthright",
    "afghan", "yoghurt", "buddha", "gandhi",
})

_INDIC_ASP_RE = re.compile(r"(?:^|[^a-z])(?:bh|dh|gh|jh|kh|chh)|(?:bh|dh|jh|kh|chh)[aeiouyrw]")
_INDIC_SUFFIX_RE = re.compile(
    r"(?:ire|ari|ani|ala|ali|ung|ang|pur|kot|nagar|gadhi|gunj|gaun|khola|bazar|chowk|tola|tarai|himal|"
    r"yal|wal|rel|del|gel|sel|hel|nel|ain|aini|aula|kota|kar|charya|bhandari|sahar|sabha|jung|"
    r"chhap|khanchi|than|tadi|chula|gadi|hatta|wada|sina|chhane|thoki|saini|gain|harka|danda|"
    r"bhanjyang|besi|pokhari|daha|pani|dhura|lali|chham|bura|hang|chan|khel|pati|swar|dham|ghas|mode|uti)$"
)
_INDIC_CONS_DIGRAPHS = [
    ("chh", "छ"), ("ksh", "क्ष"), ("gya", "ज्ञ"), ("gy", "ज्ञ"),
    ("kh", "ख"), ("gh", "घ"), ("ch", "च"), ("jh", "झ"),
    ("th", "थ"), ("dh", "ध"), ("ph", "फ"), ("bh", "भ"),
    ("sh", "श"), ("ng", "ङ"), ("tr", "त्र"),
]
_INDIC_CONS_SINGLE = {
    "k": "क", "g": "ग", "c": "च", "j": "ज", "z": "ज",
    "t": "त", "d": "द", "n": "न", "p": "प", "b": "ब",
    "f": "फ", "m": "म", "y": "य", "r": "र", "l": "ल",
    "v": "व", "w": "व", "s": "स", "h": "ह", "q": "क",
}
_INDIC_VOWELS = [
    ("aa", ("ा", "आ")),
    ("ai", ("ै", "ऐ")),
    ("au", ("ौ", "औ")),
    ("ou", ("ौ", "औ")),
    ("ee", ("ी", "ई")),
    ("ii", ("ी", "ई")),
    ("oo", ("ू", "ऊ")),
    ("uu", ("ू", "ऊ")),
    ("a", ("", "अ")),
    ("i", ("ि", "इ")),
    ("u", ("ु", "उ")),
    ("e", ("े", "ए")),
    ("o", ("ो", "ओ")),
]


def _looks_indic_roman(roman):
    """Heuristic check: does an unknown Roman token look like a Romanized Nepali/Indic name?"""
    if _all_caps(roman) or not roman.isalpha() or len(roman) < 4:
        return False
    s = roman.lower()
    if s in _NON_INDIC_WORDS:
        return False
    # Exclude English -gh/-ght/-ough words and English -ing/-tion/-ment/-ness/-less/-ous words
    if "ght" in s or "ough" in s or "eigh" in s or "igh" in s:
        return False
    if s.endswith(("ing", "tion", "sion", "ment", "ness", "less", "ous", "ful", "able", "ible", "ship")):
        return False
    if _INDIC_ASP_RE.search(s):
        return True
    # Only trigger suffix heuristic on capitalized proper nouns (e.g. Adhikari, Lalitpur, Mustang)
    if roman[0].isupper() and _INDIC_SUFFIX_RE.search(s):
        return True
    return False


def _indic_transliterate(roman):
    """Phonetic Indic Roman -> Devanagari transliterator (no English silent-e stripping)."""
    s = roman.lower()
    out = []
    state = "start"  # "cons" | "vowel" | "other"
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if not ch.isalpha():
            out.append(ch)
            state = "other"
            i += 1
            continue
        # Special nasal before velar/palatal consonant: ngk/ngg/ngj/ngc -> ङ्क/ङ्ग/ङ्ज/ङ्च
        if s.startswith("ng", i) and i + 2 < n and s[i + 2] in "kgjc":
            if state == "cons":
                out.append(_HALANT)
            out.append("ङ")
            state = "cons"
            i += 2
            continue
        # Avoid splitting s+h inside Nepali "...sahar" (Besisahar -> बेसीसहर, not *बेसीशर)
        if s.startswith("sahar", i):
            if state == "cons":
                out.append(_HALANT)
            out.append("सहर")
            state = "cons"
            i += 5
            continue
        # Consonant digraphs
        matched_c = None
        used = 0
        for key, dev in _INDIC_CONS_DIGRAPHS:
            if s.startswith(key, i):
                matched_c = dev
                used = len(key)
                break
        if matched_c is None and ch in _INDIC_CONS_SINGLE:
            if i + 1 < n and s[i + 1] == ch and ch not in "h":
                matched_c = _INDIC_CONS_SINGLE[ch] + _HALANT + _INDIC_CONS_SINGLE[ch]
                used = 2
            else:
                matched_c = _INDIC_CONS_SINGLE[ch]
                used = 1
        if matched_c is not None:
            if state == "cons":
                out.append(_HALANT)
            out.append(matched_c)
            state = "cons"
            i += used
            continue
        # Vowels
        matched_v = None
        vlen = 0
        for key, pair in _INDIC_VOWELS:
            if s.startswith(key, i):
                matched_v = (key, pair)
                vlen = len(key)
                break
        if matched_v is not None:
            vkey, (matra, indep) = matched_v
            if state == "cons":
                if vkey == "a" and i == n - 1:
                    # Word-final -a in Nepali Romanized names after single consonant is long ा
                    # (e.g., Thapa -> थापा, Koirala -> कोइराला, Gorkha -> गोर्खा)
                    if len(out) >= 2 and out[-2] != _HALANT:
                        out.append("ा")
                elif vkey == "a" and i + 2 < n and s[i + 1 : i + 3] in ("ry", "ch", "sh", "la", "ga", "pa", "ka", "da", "ta", "na", "ra", "wa"):
                    # Keep inherent schwa unless preceded by double-a; avoid duplicate 'a a'
                    out.append(matra)
                else:
                    out.append(matra)
            else:
                # Prevent duplicate 'अ' immediately after inherent vowel
                if not (vkey == "a" and out and out[-1] == "अ"):
                    out.append(indep)
            state = "vowel"
            i += vlen
            continue
        # Fallback for x or unknown
        if ch == "x":
            if state == "cons":
                out.append(_HALANT)
            out.append("क्स")
            state = "cons"
        else:
            out.append(_LETTER_NAMES.get(ch, ""))
            state = "vowel"
        i += 1
    return "".join(out)


_HONORIFICS = {
    "dr": "डाक्टर",
    "mr": "मिस्टर",
    "mrs": "मिसेस",
    "ms": "मिस",
    "prof": "प्रोफेसर",
}


def transliterate_roman(roman):
    """THE single Roman -> Devanagari entry point.

    One lookup table (ENGLISH) and one fallback converter are used by BOTH
    the sentence path and the single-word path, so the answer never depends
    on how the word arrived. Case-insensitive; returns Devanagari."""
    if roman in _CASE_SENSITIVE_UNITS:
        return _CASE_SENSITIVE_UNITS[roman]
    key = roman.lower()
    if not _all_caps(roman) and key in _HONORIFICS:
        return _HONORIFICS[key]
    if key in ENGLISH:
        return ENGLISH[key]
    if not _all_caps(roman) and key in _INDIC_EXACT:
        return _INDIC_EXACT[key]
    ml = _indicxlit_transliterate(roman)
    if ml:
        return ml
    if _looks_indic_roman(roman):
        return _indic_transliterate(roman)
    return _rule_transliterate(roman)


_HYPHEN_COMPOUND_RE = re.compile(
    r"(?i)(?<![A-Za-z])(?:wi-fi|e-mail|hi-fi|e-sewa|km/hr|km/h|km/l|m/sec|m/s|c\+\+|c#|node\.js)(?![A-Za-z])"
)
_HYPHEN_COMPOUNDS = {
    "wi-fi": "वाइफाइ",
    "e-mail": "इमेल",
    "hi-fi": "हाइफाइ",
    "e-sewa": "ई सेवा",
    "km/h": "किलोमिटर प्रति घण्टा",
    "km/hr": "किलोमिटर प्रति घण्टा",
    "km/l": "किलोमिटर प्रति लिटर",
    "m/s": "मिटर प्रति सेकेन्ड",
    "m/sec": "मिटर प्रति सेकेन्ड",
    "c++": "सी प्लस प्लस",
    "c#": "सी सार्प",
    "node.js": "नोड जे एस",
}
_CAMEL_SPLIT_RE = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def _transliterate_mixed_runs(token):
    """Transliterate ONLY the Roman runs inside a mixed token; Devanagari,
    digits, and punctuation pass through untouched. Without this, a token like
    बजार(NEPSE) or ECLको would be treated as a single Roman word and the whole
    thing rule-transliterated (बजार(णएप्सए, एच्लको) — mangling the Devanagari
    and missing the WHITELIST/LOANWORDS lookup for the Roman part."""
    token = _HYPHEN_COMPOUND_RE.sub(lambda m: _HYPHEN_COMPOUNDS[m.group(0).lower()], token)
    out = []
    pos = 0
    for m in _ROMAN_RUN_RE.finditer(token):
        if m.start() > pos:
            out.append(token[pos:m.start()])
        run = m.group(0)
        low = run.lower()
        if run in _CASE_SENSITIVE_UNITS or low in ENGLISH or (not _all_caps(run) and low in _INDIC_EXACT):
            out.append(transliterate_roman(run))
        elif _CAMEL_SPLIT_RE.search(run):
            parts = _CAMEL_SPLIT_RE.split(run)
            out.append(" ".join(transliterate_roman(p) for p in parts if p))
        else:
            out.append(transliterate_roman(run))
        pos = m.end()
    if pos < len(token):
        out.append(token[pos:])
    return "".join(out)


def normalize_mixed_script(text):
    """Preprocess `text`: convert any Roman-containing token to Devanagari
    (two-tier), leaving pure Devanagari / digit / punctuation tokens untouched.

    This is intended to run as the FIRST step of the normalization pipeline,
    before number expansion and phonology. Returns the reconstructed string
    (still whitespace-separated).
    """
    out_tokens = []
    for chunk in text.split():
        # Preserve surrounding punctuation attached to the chunk; only the
        # inner word content is transliterated if it contains Roman letters.
        lead = ""
        trail = ""
        inner = chunk
        # strip leading/trailing punctuation (same set as normalize_text.PUNCT)
        _punct = "।,;.!?\"'()[]{}:/-"
        while inner and inner[0] in _punct:
            lead += inner[0]
            inner = inner[1:]
        while inner and inner[-1] in _punct:
            trail = inner[-1] + trail
            inner = inner[:-1]
        if _ROMAN_RE.search(inner):
            out_tokens.append(lead + _transliterate_mixed_runs(inner) + trail)
        else:
            out_tokens.append(chunk)
    return " ".join(out_tokens)
