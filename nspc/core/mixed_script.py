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
    "second": "सेकेन्ड",
    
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
    "machine": "मेसिन",
    "learning": "लर्निङ",
    "engineering": "इन्जिनियरिङ",
    "engineer": "इन्जिनियर",
    "change": "चेन्ज",
    "admission": "एडमिसन",
    "commerce": "कमर्स",
    "ecommerce": "ई कमर्स",
    "macos": "म्याक ओ एस",
    "typescript": "टाइपस्क्रिप्ट",
    "javascript": "जाभास्क्रिप्ट",
    "scan": "स्क्यान",
    "startup": "स्टार्टअप",
    "startups": "स्टार्टअप्स",
    "subscribe": "सब्सक्राइब",
    "nasa": "नासा",
    "saas": "स्यास",
    "james": "जेम्स",
    "route": "रुट",
    "galaxy": "ग्यालेक्सी",
    "telescope": "टेलिस्कोप",
    "maps": "म्याप्स",
    "max": "म्याक्स",
    "pro": "प्रो",
    "cloud": "क्लाउड",
    "index": "इन्डेक्स",
    "design": "डिजाइन",
    "system": "सिस्टम",
    "service": "सर्भिस",
    "network": "नेटवर्क",
    "security": "सेक्युरिटी",
    "database": "डाटाबेस",
    "developer": "डेभलपर",
    "neural": "न्युरल",
    "search": "सर्च",
    "browser": "ब्राउजर",
    "feature": "फिचर",
    "release": "रिलिज",
    "version": "भर्सन",
    "issue": "इस्यु",
    "error": "एरर",
    "payment": "पेमेन्ट",
    "account": "अकाउन्ट",
    "balance": "ब्यालेन्स",
    "science": "साइन्स",
    "research": "रिसर्च",
    "medical": "मेडिकल",
    "university": "युनिभर्सिटी",
    "side": "साइड",
    "effect": "इफेक्ट",
    # High-frequency irregular English words & everyday code-switching vocabulary
    "the": "द",
    "please": "प्लिज",
    "me": "मी",
    "via": "भाया",
    "people": "पिपल",
    "backup": "ब्याकअप",
    "crack": "क्र्याक",
    "queue": "क्यु",
    "island": "आइल्यान्ड",
    "receipt": "रिसिट",
    "debt": "डेट",
    "doubt": "डाउट",
    "psychology": "साइकोलोजी",
    "schedule": "सेड्युल",
    "hardware": "हार्डवेयर",
    "algorithm": "अल्गोरिदम",
    "routine": "रुटिन",
    "magazine": "म्यागजिन",
    "engine": "इन्जिन",
    "imagine": "इम्याजिन",
    "medicine": "मेडिसिन",
    "continue": "कन्टिन्यु",
    "value": "भ्यालु",
    "style": "स्टाइल",
    "listen": "लिसन",
    "often": "अफन",
    "library": "लाइब्रेरी",
    "language": "ल्याङ्ग्वेज",
    "knowledge": "नलेज",
    "package": "प्याकेज",
    "manage": "म्यानेज",
    "average": "एभरेज",
    "marriage": "म्यारिज",
    "government": "गभर्नमेन्ट",
    "environment": "इन्भाइरोमेन्ट",
    "development": "डेभलपमेन्ट",
    "management": "म्यानेजमेन्ट",
    "department": "डिपार्टमेन्ट",
    "statement": "स्टेटमेन्ट",
    "agreement": "एग्रिमेन्ट",
    "document": "डकुमेन्ट",
    "available": "अवेलेबल",
    "comfortable": "कम्फर्टेबल",
    "privacy": "प्राइभेसी",
    "future": "फ्युचर",
    "nature": "नेचर",
    "culture": "कल्चर",
    "picture": "पिक्चर",
    "architecture": "आर्किटेक्चर",
    "measure": "मेजर",
    "treasure": "ट्रेजर",
    "pleasure": "प्लेजर",
    "decision": "डिसिजन",
    "vision": "भिजन",
    "television": "टेलिभिजन",
    "special": "स्पेसल",
    "social": "सोसल",
    "official": "अफिसियल",
    "financial": "फाइनान्सियल",
    "commercial": "कमर्सियल",
    "artificial": "आर्टिफिसियल",
    "unique": "युनिक",
    "technique": "टेक्निक",
    "couple": "कपल",
    "double": "डबल",
    "trouble": "ट्रबल",
    "sample": "स्याम्पल",
    "example": "एक्जम्पल",
    "table": "टेबल",
    "cable": "केबल",
    "title": "टाइटल",
    "little": "लिटल",
    "middle": "मिडल",
    "bottle": "बोटल",
    "visible": "भिजिबल",
    "responsible": "रेस्पोन्सिबल",
    "screen": "स्क्रिन",
    "bright": "ब्राइट",
    # Pronounced international acronyms (read as words, not spelled letter-by-letter)
    "saarc": "सार्क",
    "bimstec": "बिम्सटेक",
    "unesco": "युनेस्को",
    "unicef": "युनिसेफ",
    "fifa": "फिफा",
    "pin": "पिन",
    "nato": "नाटो",
    "isro": "इसरो",
    "oled": "ओलेड",
    "laser": "लेजर",
    "radar": "राडार",
    "aids": "एड्स",
    "sars": "सार्स",
    "asean": "आसियान",
    "opec": "ओपेक",
    "brics": "ब्रिक्स",
    # Everyday compound/code-switched English words
    "banking": "बैंकिङ",
    "governance": "गभर्नेन्स",
    "real": "रियल",
    "source": "सोर्स",
    "open": "ओपन",
    "to": "टु",
}

# Case-sensitive SI units, mixed-case chemical symbols, and ALL-CAPS word acronyms
# that collide with Nepali names in lowercase (e.g. RAM vs Ram).
_CASE_SENSITIVE_UNITS = {
    "RAM": "र्याम",
    "ml": "मिलिलिटर",
    "mL": "मिलिलिटर",
    "mg": "मिलिग्राम",
    "kg": "किलोग्राम",
    "km": "किलोमिटर",
    "cm": "सेन्टिमिटर",
    "mm": "मिलिमिटर",
    "NaCl": "एन ए सी एल",
    "CaCO": "सी ए सी ओ",
    "NaOH": "एन ए ओ एच",
    "HCl": "एच सी एल",
    "MgO": "एम जी ओ",
    "CuSO": "सी यु एस ओ",
    "KOH": "के ओ एच",
    "ZnO": "जेड एन ओ",
    "NaHCO": "एन ए एच सी ओ",
    "KMnO": "के एम एन ओ",
    "AgNO": "ए जी एन ओ",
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
    "f": "फ", "v": "भ", "w": "व", "s": "स", "h": "ह",
    "l": "ल", "r": "र", "m": "म", "y": "य",
}
# Multi-letter consonant graphemes, longest first.
_CONS_DIGRAPHS = [
    ("tch", "च"), ("sch", "स्क"), ("sh", "श"), ("ch", "च"),
    ("ph", "फ"), ("th", "थ"), ("wh", "व"), ("ck", "क"),
    ("gh", "ग"), ("ng", "ङ्ग"), ("nk", "ङ्क"), ("qu", "क्व"),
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
    ("ation", "एसन"), ("ssion", "सन"), ("tion", "सन"),
    ("asion", "ेजन"), ("esion", "िजन"), ("ision", "िजन"), ("osion", "ोजन"), ("usion", "्युजन"),
    ("sion", "सन"),
    ("ssure", "सर"), ("ture", "चर"), ("sure", "जर"),
    ("tual", "चुअल"), ("sual", "जुअल"),
    ("cial", "सल"), ("tial", "सल"),
    ("ious", "ियस"), ("eous", "ियस"),
    ("stle", "सल"), ("sten", "सन"),
    ("ayer", "ेयर"), ("ache", "ेक"),
    ("ment", "मेन्ट"), ("ness", "नेस"), ("less", "लेस"),
    ("tive", "टिभ"), ("sive", "सिभ"),
    ("que", "क"), ("dge", "ज"), ("way", "वे"),
    ("nge", "न्ज"), ("nce", "न्स"), ("rce", "र्स"), ("rge", "र्ज"), ("rse", "र्स"),
    ("lve", "ल्भ"), ("rve", "र्भ"),
    ("ful", "फुल"), ("ing", "िङ"), ("ly", "ली"), ("ous", "स"),
    ("ble", "बल"), ("ple", "पल"), ("tle", "टल"), ("dle", "डल"),
    ("cle", "कल"), ("gle", "गल"), ("kle", "कल"), ("fle", "फल"),
    ("zle", "जल"), ("er", "र"), ("or", "र"), ("ed", "ड"),
]
_SHORT_STEM_TAILS = frozenset({
    "ble", "ple", "tle", "dle", "cle", "gle", "kle", "fle", "zle",
    "que", "dge", "stle", "sten", "tual", "sual", "ayer", "way", "ache",
    "rce", "rge", "rse", "rve", "nce", "nge", "lve",
    "tion", "sion", "tive", "sive", "ing",
})
_CONS_JOIN_TAILS = frozenset({
    "tion", "sion", "ture", "sure", "tual", "sual", "cial", "tial",
    "ment", "ness", "less", "tive", "sive", "ful", "ly",
    "ble", "ple", "tle", "dle", "cle", "gle", "kle", "fle", "zle",
})
_HARD_G_PREFIXES = ("get", "giv", "gif", "gir", "gea", "gig", "gee", "gild", "gill", "gird")
_HARD_G_WORDS = frozenset({
    "begin", "begins", "began", "beginning", "forget", "forgets", "forgetting",
    "forgive", "forgives", "forgiving", "together", "target", "targets", "targeted",
    "tiger", "tigers", "eager", "eagerly", "burger", "burgers", "beget",
})
_VOICED_TH_WORDS = frozenset({
    "this", "that", "these", "those", "they", "them", "their", "there", "then",
    "than", "though", "thus", "thee", "thy", "thine",
})
_MAGIC_E_SHORT_O_WORDS = frozenset({
    "come", "some", "become", "welcome", "income", "outcome", "handsome", "awesome",
    "wholesome", "done", "none", "love", "dove", "glove", "shove", "above", "one", "once",
})
_SHORT_OO_U_STUFF = frozenset({
    "full", "pull", "bull", "push", "bush", "put", "input", "output", "throughput",
    "sugar", "bullet", "butcher", "pudding", "cushion", "pulley", "fulfill",
})
_LONG_O_ST_WORDS = frozenset({"host", "post", "most", "ghost", "almost", "outpost", "repost"})
_EY_LONG_E_WORDS = frozenset({"they", "grey", "hey", "obey", "survey", "convey", "prey", "whey"})
_OUGH_AF_WORDS = frozenset({"rough", "tough", "enough", "cough"})
_INDEP_FROM_MATRA = {"े": "ए", "ि": "इ", "ो": "ओ", "ु": "उ", "ा": "आ"}
_MATRA_FROM_INDEP = {"ए": "े", "इ": "ि", "ओ": "ो", "उ": "ु", "आ": "ा"}


def _match_vowel(s, i):
    for key, parts in _VOWEL_GRAPHEMES:
        if s.startswith(key, i):
            return key, parts
    return None, None


def _consonant_at(s, i, word_start, orig=None):
    """Return (dev, consumed) for a consonant grapheme at i, else (None, 0)."""
    ch = s[i]
    ref = orig if orig is not None else s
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
        if s.startswith("gn", i):
            return "न", 2
        if s.startswith("who", i):
            return "ह", 2
        if ch == "x":
            return "ज", 1
    # Silent b/n after m at word end (comb, bomb, lamb, climb, thumb, autumn, column)
    if ch == "m" and i + 2 == len(s) and s[i + 1] in ("b", "n"):
        return "म", 2
    # dg before e/i/y -> ज (edge, bridge, judge, gadget, budget, widget)
    if s.startswith("dg", i) and i + 2 < len(ref) and ref[i + 2] in "eiy":
        return "ज", 2
    # Voiced 'th' -> द in -ther (other, mother, brother, father, weather, together)
    if s.startswith("th", i) and (
        s.startswith("ther", i)
        or (word_start and s in _VOICED_TH_WORDS)
    ):
        return "द", 2
    # English 'ng': word-final or before consonant -> pure velar nasal ङ (/ŋ/: long, king, ring, spring, strong, kingdom)
    # before medial vowel or liquid l/r -> ङ्ग (/ŋg/: finger, single, jungle, longer, angry, english)
    if s.startswith("ng", i):
        after_ng = ref[i + 2] if i + 2 < len(ref) else ""
        if after_ng and (after_ng in _AEIOU or after_ng in ("l", "r")):
            return "ङ्ग", 2
        return "ङ", 2
    # English 'xc' before e/i/y -> single क्स (Excel, except, excite, exceed, excess, excellent)
    if s.startswith("xc", i) and i + 2 < len(ref) and ref[i + 2] in "eiy":
        return "क्स", 2
    # Word-final -nc (not soft c) -> ङ्क (sync, async, zinc, franc)
    if s.startswith("nc", i) and i + 2 == len(s) and (i + 2 >= len(ref) or ref[i + 2] not in "eiy"):
        return "ङ्क", 2
    for key, dev in _CONS_DIGRAPHS:
        if s.startswith(key, i):
            return dev, len(key)
    if ch == "c":
        nxt = ref[i + 1] if i + 1 < len(ref) else ""
        return ("स", 1) if (nxt and nxt in "eiy") else ("क", 1)
    if ch == "g":
        if i + 1 < len(s) and s[i + 1] == "g":
            # Doubled 'gg' is hard /g/ in English (bigger, trigger, blogger, foggy, nugget)
            # except suggest/exaggerate.
            if not s.startswith(("suggest", "exagger")):
                return "ग", 2
        nxt = ref[i + 1] if i + 1 < len(ref) else ""
        if nxt and nxt in "eiy":
            if (word_start and ref.startswith(_HARD_G_PREFIXES)) or ref in _HARD_G_WORDS:
                return "ग", 1
            return "ज", 1
        return "ग", 1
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

    orig = roman.lower()
    s = orig
    # Exact small irregulars driven by English spelling rules (one/once, through, enough, laugh)
    if s == "one":
        return "वन"
    if s == "once":
        return "वन्स"
    if s == "two":
        return "टु"
    if s == "through":
        return "थ्रु"
    if s == "enough":
        return "इनफ"
    if s == "laugh":
        return "लाफ"

    # Find a known tail, but only when a real stem is left in front of it.
    tail = ""
    tail_key = ""
    for ending, dev in _TAILS:
        if ending == "or" and (s.endswith("oor") or len(s) < 5):
            continue
        if ending == "er" and s.endswith(("ther", "ver")):
            continue
        if ending == "ache" and not s.endswith(("headache", "backache", "toothache", "earache", "heartache", "bellyache", "stomachache")):
            continue
        min_stem = 1 if ending in ("ation", "ayer", "sual") else (2 if ending in _SHORT_STEM_TAILS else 3)
        if s.endswith(ending) and len(s) >= len(ending) + min_stem:
            tail = dev
            tail_key = ending
            s = s[:-len(ending)]
            # Avoid doubled consonant right before -ble/-tle/-dle/-ple (e.g. little -> li + tle, bottle -> bo + tle)
            if ending in _SHORT_STEM_TAILS and len(ending) == 3 and ending.endswith("le") and s and s[-1] == ending[0]:
                s = s[:-1]
            break
    # French-origin final -che (cache, niche, quiche, mustache, panache, avalanche) -> श
    if not tail and len(s) >= 5 and s.endswith("che") and not s.endswith("yche"):
        tail = "श"
        tail_key = "che"
        s = s[:-3]

    # Silent final -e (note, cake, time) and consonant+"le" (little, table).
    magic_idx = -1
    if (not tail or tail_key == "way") and len(s) > 2 and s.endswith("e"):
        if s[-2] not in _AEIOU and (s[-3] in _AEIOU or s.endswith("le")):
            s = s[:-1]
            for k in range(len(s) - 1, -1, -1):
                if s[k] in _AEIOU:
                    magic_idx = k
                    break

    has_vowel = any(ch in "aeiouy" for ch in s)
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
        # Special English orthographic clusters with silent consonants (before generic pass)
        # 1) -ought / -aught -> अट (thought, bought, brought, caught, taught, daughter)
        if s.startswith(("ought", "aught"), i):
            if state == "cons":
                out.append("ट")
            else:
                out.append("अट")
            state = "cons"
            i += 5
            continue
        # 2) rough/tough/cough -ough -> अफ
        if s.startswith("ough", i) and orig in _OUGH_AF_WORDS:
            if state == "cons":
                out.append("फ")
            else:
                out.append("अफ")
            state = "cons"
            i += 4
            continue
        # 3) word-final -ign -> आइन (sign, design, assign, resign, align)
        if s.startswith("ign", i) and i + 3 == n:
            if state == "cons":
                out.append("ाइन")
            else:
                out.append("आइन")
            state = "cons"
            i += 3
            continue
        # 4) silent l in -alk/-alm/-alf/-olk (walk, talk, calm, palm, half, folk)
        if ch == "a" and i + 2 < n and s[i + 1] == "l" and s[i + 2] in ("k", "m", "f") and (i + 3 == n or s[i + 3] not in _AEIOU):
            c_dev = _CONS[s[i + 2]]
            if state == "cons":
                out.append("ा" + c_dev)
            else:
                out.append("आ" + c_dev)
            state = "cons"
            i += 3
            continue
        if ch == "o" and i + 2 < n and s[i + 1 : i + 3] == "lk" and (i + 3 == n or s[i + 3] not in _AEIOU):
            if state == "cons":
                out.append("ोक")
            else:
                out.append("ओक")
            state = "cons"
            i += 3
            continue
        # 5) word-final -ey -> ी (money, honey, monkey, valley, journey, hockey, jersey)
        if s.startswith("ey", i) and i + 2 == n and not tail:
            if orig in _EY_LONG_E_WORDS:
                parts = [("े", "ए")]
            else:
                parts = [("ी", "ई")]
            if state == "cons":
                out.append(parts[0][0])
            else:
                out.append(parts[0][1])
            state = "vowel"
            i += 2
            continue

        dev, used = _consonant_at(s, i, i == 0, orig=orig)
        if dev is not None:
            if ch == "v" and used == 1 and not has_vowel:
                dev = "व"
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

        nxt_idx = i + len(key)
        rem_s = s[nxt_idx:]
        next_c1 = rem_s[0] if len(rem_s) >= 1 else ""
        next_c2 = rem_s[1] if len(rem_s) >= 2 else ""
        tail_starts_cons = bool(tail_key) and tail_key[0] not in _AEIOU
        is_doubled_le = (
            len(rem_s) == 0
            and tail_key in _SHORT_STEM_TAILS
            and len(tail_key) == 3
            and tail_key.endswith("le")
            and len(orig) >= nxt_idx + 2
            and orig[nxt_idx] == orig[nxt_idx + 1]
            and orig[nxt_idx] not in _AEIOU
        )
        is_closed = (
            is_doubled_le
            or (len(rem_s) == 1 and next_c1.isalpha() and next_c1 not in _AEIOU and next_c1 != "y" and (not tail_key or tail_starts_cons))
            or (
                len(rem_s) >= 2
                and next_c1.isalpha() and next_c1 not in _AEIOU
                and next_c2.isalpha() and next_c2 not in _AEIOU and next_c2 != "y"
            )
        )
        r_ctrl = (
            i != magic_idx
            and (
                (next_c1 == "r" and (len(rem_s) == 1 or (next_c2.isalpha() and next_c2 not in _AEIOU and next_c2 != "r" and next_c2 != "y")))
                or (len(rem_s) == 0 and tail.startswith("र"))
            )
        )

        # Apply English phonological rules to vowel realization
        if key == "ea" and r_ctrl:
            if (len(rem_s) >= 2 and next_c1 == "r" and next_c2 not in _AEIOU) or (len(rem_s) == 1 and next_c1 == "r" and tail_starts_cons):
                parts = [("", "अ")]
            elif len(rem_s) == 1 and next_c1 == "r" and not tail:
                parts = [("ि", "इ"), (None, "य")]
        elif key == "ou" and (
            (next_c1 == "r" and (len(rem_s) >= 2 and next_c2 not in _AEIOU or orig in ("four", "pour", "fourteen", "fourth")))
            or (len(rem_s) == 0 and tail.startswith("र"))
        ):
            parts = [("ो", "ओ")]
        elif key == "ou" and (
            rem_s.startswith(("bl", "pl", "ch", "ng", "ntr", "sin", "thern"))
            or orig[nxt_idx:].startswith(("bl", "pl", "ch", "ng", "ntr", "sin", "thern"))
        ):
            parts = [("", "अ")]
        elif key == "oo" and (next_c1 == "r" or (len(rem_s) == 0 and tail.startswith("र"))):
            parts = [("ो", "ओ")]
        elif key == "oo" and orig in ("blood", "flood", "bloody", "flooded", "flooding"):
            parts = [("", "अ")]
        elif key in ("i", "u", "e") and r_ctrl:
            parts = [("", "अ")]
        elif key == "o" and r_ctrl and i > 0 and s[i - 1] == "w":
            parts = [("", "अ")]
        elif key == "a" and r_ctrl and not (i > 0 and any(ch2 in _AEIOU for ch2 in s[:i]) and len(rem_s) == 1):
            parts = [("ा", "आ")]
        elif key == "i" and i != magic_idx and rem_s in ("nd", "ld", "mb") and orig not in ("wind", "build", "guild", "gild", "limb"):
            parts = [("ाइ", "आइ")]        # find, kind, mind, child, wild, climb
        elif key == "a" and i == 1 and s[0] == "w" and next_c1 not in ("y", "i"):
            parts = [("ा", "आ")]
        elif key == "a" and i != magic_idx and (
            is_doubled_le
            or (len(rem_s) == 0 and tail_key == "che")
            or rem_s.startswith(("ck", "ct", "nk", "mp", "nd", "sh", "tch"))
            or orig[nxt_idx:].startswith(("ct", "ck", "nk", "mp", "nd", "sh", "tch"))
        ):
            if state == "cons":
                parts = [(_HALANT + "या", "ए")]
            else:
                parts = [("े", "ए")]
        elif key == "a" and i != magic_idx and rem_s == "n" and i >= 2 and s[i - 2 : i] in ("pl", "sc", "sp", "cl"):
            parts = [("ा", "आ")]
        elif key == "a" and i != magic_idx and rem_s.startswith(("st", "sk", "ss", "ft", "sp", "th", "nce", "nch", "nt")) and not (i > 0 and any(ch2 in _AEIOU for ch2 in s[:i])):
            if rem_s.startswith(("st", "sk", "ss", "ft", "sp", "nce", "nch")) or orig in ("plant", "grant", "path", "bath", "after", "master", "basket", "branch", "chance", "dance", "advance", "command", "demand"):
                parts = [("ा", "आ")]
        elif key == "o" and orig in _MAGIC_E_SHORT_O_WORDS:
            parts = [("", "अ")]
        elif key == "o" and i != magic_idx and (
            rem_s.startswith(("ther", "ney", "nion", "zen", "lor", "lour", "mach"))
            or (i > 0 and rem_s.startswith(("ver", "ven", "vern")))
        ):
            parts = [("", "अ")]
        elif key == "o" and i != magic_idx and is_closed and not r_ctrl:
            if not (
                rem_s.startswith(("ld", "lt", "ll"))
                or (rem_s == "l" and i > 0 and s[i - 1] == "r")
                or orig in _LONG_O_ST_WORDS
                or orig == "both"
            ):
                parts = [("", "अ")]
        elif key == "u" and len(rem_s) == 0 and tail_key in ("tual", "sual", "ture") and (i == 0 or s[i - 1] not in "rlj"):
            parts = [(_HALANT + "यु", "यु")]
        elif key == "u" and i != magic_idx and is_closed and not r_ctrl:
            if orig not in _SHORT_OO_U_STUFF and not orig.endswith(("put", "full", "pull", "push", "bush")):
                parts = [("", "अ")]
        elif key == "y" and is_closed:
            parts = [("ि", "इ")]
        elif key == "o" and orig in ("do", "doing", "to", "into", "onto", "who", "whom", "whose", "move", "prove"):
            if orig in ("do", "doing") or (orig == "who" and i == n - 1):
                parts = [("ु", "उ")]

        if i == magic_idx and orig not in _MAGIC_E_SHORT_O_WORDS:
            parts = _MAGIC_E.get(key, parts)
        if state == "cons":
            first = True
            for matra, indep in parts:
                if first and matra is not None:
                    out.append(matra)
                else:
                    out.append(indep)
                first = False
            if key == "a" and i == n - 1 and i != magic_idx and not is_doubled_le and (not out or not out[-1].endswith("ा")):
                out.append("ा")
        else:
            out.append("".join(indep for _m, indep in parts))
        state = "vowel"
        i += len(key)

    result = "".join(out)
    if tail:
        if state == "cons":
            if tail[0] in _MATRA_FROM_INDEP:
                tail = _MATRA_FROM_INDEP[tail[0]] + tail[1:]
            elif tail_key in _CONS_JOIN_TAILS and tail[0] not in _INDEP_FROM_MATRA and not tail.startswith(_HALANT):
                if result and result[-1] == tail[0]:
                    tail = tail[1:]
                elif result and result[-1] != _HALANT:
                    result += _HALANT
        else:
            if tail[0] in _INDEP_FROM_MATRA:
                tail = _INDEP_FROM_MATRA[tail[0]] + tail[1:]
            elif tail.startswith(_HALANT + "यु"):
                tail = "यु" + tail[3:]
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
    "dahal": "दाहाल",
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
    # Common Romanized Nepali words & given names (skipped when ALL-CAPS)
    "ra": "र",
    "sabai": "सबै",
    "thik": "ठिक",
    "theek": "ठिक",
    "sundar": "सुन्दर",
    "desh": "देश",
    "khabar": "खबर",
    "hunuhunchha": "हुनुहुन्छ",
    "baschhu": "बस्छु",
    "timro": "तिम्रो",
    "hamro": "हाम्रो",
    "timi": "तिमी",
    "hami": "हामी",
    "pani": "पनि",
    "tara": "तर",
    "ani": "अनि",
    "kina": "किन",
    "kasari": "कसरी",
    "kahile": "कहिले",
    "kaha": "कहाँ",
    "yaha": "यहाँ",
    "tyaha": "त्यहाँ",
    "chhaina": "छैन",
    "hunchha": "हुन्छ",
    "bhayo": "भयो",
    "gayo": "गयो",
    "aayo": "आयो",
    "gareko": "गरेको",
    "garna": "गर्न",
    "khana": "खान",
    "dherai": "धेरै",
    "thorai": "थोरै",
    "sano": "सानो",
    "thulo": "ठूलो",
    "naya": "नयाँ",
    "purano": "पुरानो",
    "mitho": "मीठो",
    "paisa": "पैसा",
    "manchhe": "मान्छे",
    "manche": "मान्छे",
    "ek": "एक",
    "dui": "दुई",
    "sandip": "सन्दीप",
    "sandeep": "सन्दीप",
    "pradip": "प्रदीप",
    "binod": "विनोद",
    "bikash": "विकास",
    "prakash": "प्रकाश",
    "shyam": "श्याम",
    "sita": "सीता",
    "hari": "हरि",
    "gita": "गीता",
    # High-frequency Romanized Nepali pronouns, verbs, adverbs, places & surnames
    "maile": "मैले",
    "timilai": "तिमीलाई",
    "tapaiko": "तपाईँको",
    "tapailai": "तपाईँलाई",
    "baje": "बजे",
    "rahechha": "रहेछ",
    "sanchai": "सञ्चै",
    "laliguras": "लालीगुराँस",
    "raut": "राउत",
    "tilicho": "तिलिचो",
    "rashtriya": "राष्ट्रिय",
    "bihana": "बिहान",
    "hijo": "हिजो",
    "jaha": "जहाँ",
    "yasto": "यस्तो",
    "tyasto": "त्यस्तो",
    "ali": "अलि",
    "kam": "कम",
    "kineko": "किनेको",
    "paryo": "पर्यो",
    "garchhu": "गर्छु",
    "garnuhola": "गर्नुहोला",
    "basnuhunchha": "बस्नुहुन्छ",
    "garnuhunchha": "गर्नुहुन्छ",
    "januhunchha": "जानुहुन्छ",
    # Core everyday Romanized Nepali vocabulary (skipped when ALL-CAPS)
    "ram": "राम",
    "ma": "म",
    "malai": "मलाई",
    "hamile": "हामीले",
    "hamilai": "हामीलाई",
    "timile": "तिमीले",
    "tapaile": "तपाईँले",
    "usle": "उसले",
    "usko": "उसको",
    "uslai": "उसलाई",
    "unle": "उनले",
    "unko": "उनको",
    "unlai": "उनलाई",
    "yo": "यो",
    "tyo": "त्यो",
    "yi": "यी",
    "ti": "ती",
    "ko": "को",
    "ke": "के",
    "kun": "कुन",
    "kasle": "कसले",
    "kasko": "कसको",
    "kaslai": "कसलाई",
    "kati": "कति",
    "kohi": "कोही",
    "kehi": "केही",
    "sab": "सब",
    "sabaile": "सबैले",
    "sabailai": "सबैलाई",
    "afno": "आफ्नो",
    "aafno": "आफ्नो",
    "afai": "आफैँ",
    "aafai": "आफैँ",
    "ho": "हो",
    "hoina": "होइन",
    "hun": "हुन्",
    "hunu": "हुनु",
    "chhan": "छन्",
    "chhu": "छु",
    "chhau": "छौ",
    "thiyo": "थियो",
    "thiye": "थिए",
    "thiyen": "थिएँ",
    "thiyau": "थियौ",
    "thiyena": "थिएन",
    "hundaina": "हुँदैन",
    "bhayena": "भएन",
    "bhaeko": "भएको",
    "bhayeko": "भएको",
    "bhairaheko": "भइरहेको",
    "gayena": "गएन",
    "gaeko": "गएको",
    "gayeko": "गएको",
    "janu": "जानु",
    "jana": "जान",
    "janchha": "जान्छ",
    "janchhan": "जान्छन्",
    "jandaina": "जाँदैन",
    "jaau": "जाऊ",
    "jau": "जाऊ",
    "aayena": "आएन",
    "aaeko": "आएको",
    "aayeko": "आएको",
    "aaunu": "आउनु",
    "aauchha": "आउँछ",
    "aauchhu": "आउँछु",
    "aaudaina": "आउँदैन",
    "aau": "आऊ",
    "garyo": "गर्यो",
    "garena": "गरेन",
    "garchha": "गर्छ",
    "garchhan": "गर्छन्",
    "gardai": "गर्दै",
    "gardaina": "गर्दैन",
    "garnu": "गर्नु",
    "garnuhos": "गर्नुहोस्",
    "bhanyo": "भन्यो",
    "bhaneko": "भनेको",
    "bhanchha": "भन्छ",
    "bhanchhan": "भन्छन्",
    "bhanna": "भन्न",
    "bhannu": "भन्नु",
    "bhanda": "भन्दा",
    "bhanera": "भनेर",
    "bhane": "भने",
    "sunchha": "सुन्छ",
    "sunyo": "सुन्यो",
    "sunna": "सुन्न",
    "sunnu": "सुन्नु",
    "herchha": "हेर्छ",
    "heryo": "हेर्यो",
    "herna": "हेर्न",
    "hernu": "हेर्नु",
    "hernuhos": "हेर्नुहोस्",
    "padhchha": "पढ्छ",
    "padhyo": "पढ्यो",
    "padhna": "पढ्न",
    "padhnu": "पढ्नु",
    "padheko": "पढेको",
    "lekhchha": "लेख्छ",
    "lekhyo": "लेख्यो",
    "lekhna": "लेख्न",
    "lekhnu": "लेख्नु",
    "lekheko": "लेखेको",
    "baschha": "बस्छ",
    "basyo": "बस्यो",
    "basna": "बस्न",
    "basnu": "बस्नु",
    "basnuhos": "बस्नुहोस्",
    "khanchha": "खान्छ",
    "khanchhu": "खान्छु",
    "khayo": "खायो",
    "khanu": "खानु",
    "khaeko": "खाएको",
    "khayeko": "खाएको",
    "sakchha": "सक्छ",
    "sakchhu": "सक्छु",
    "sakdaina": "सक्दैन",
    "sakyo": "सक्यो",
    "sakina": "सकिन",
    "parchha": "पर्छ",
    "pardaina": "पर्दैन",
    "parne": "पर्ने",
    "lagchha": "लाग्छ",
    "lagdaina": "लाग्दैन",
    "lagyo": "लाग्यो",
    "lageko": "लागेको",
    "milchha": "मिल्छ",
    "mildaina": "मिल्दैन",
    "milyo": "मिल्यो",
    "mileko": "मिलेको",
    "painchha": "पाइन्छ",
    "paidaina": "पाइँदैन",
    "payo": "पायो",
    "paeko": "पाएको",
    "payeko": "पाएको",
    "dekhinchha": "देखिन्छ",
    "dekhyo": "देख्यो",
    "dekheko": "देखेको",
    "bhetinchha": "भेटिन्छ",
    "bhetyo": "भेट्यो",
    "chahinchha": "चाहिन्छ",
    "chahidaina": "चाहिँदैन",
    "chahanchhu": "चाहन्छु",
    "chahanchha": "चाहन्छ",
    "dinchha": "दिन्छ",
    "diyo": "दियो",
    "dinu": "दिनु",
    "dinuhos": "दिनुहोस्",
    "linchha": "लिन्छ",
    "liyo": "लियो",
    "linu": "लिनु",
    "rakhyo": "राख्यो",
    "rakhchha": "राख्छ",
    "rakhnu": "राख्नु",
    "bolchha": "बोल्छ",
    "bolyo": "बोल्यो",
    "bolnu": "बोल्नु",
    "tyasaile": "त्यसैले",
    "kinabhane": "किनभने",
    "athawa": "अथवा",
    "yadi": "यदि",
    "tathapi": "तथापि",
    "dekhi": "देखि",
    "samma": "सम्म",
    "bata": "बाट",
    "baata": "बाट",
    "sanga": "सँग",
    "lagi": "लागि",
    "laagi": "लागि",
    "mathi": "माथि",
    "maathi": "माथि",
    "tala": "तल",
    "tira": "तिर",
    "nira": "निर",
    "dwara": "द्वारा",
    "bhitra": "भित्र",
    "bahira": "बाहिर",
    "baahira": "बाहिर",
    "agadi": "अगाडि",
    "agaadi": "अगाडि",
    "pachhadi": "पछाडि",
    "pachhaadi": "पछाडि",
    "tadha": "टाढा",
    "taadha": "टाढा",
    "najik": "नजिक",
    "najeek": "नजिक",
    "wari": "वारि",
    "pari": "पारि",
    "ahile": "अहिले",
    "aile": "अहिले",
    "pahile": "पहिले",
    "paile": "पहिले",
    "pachhi": "पछि",
    "parsi": "पर्सि",
    "asti": "अस्ति",
    "sadhai": "सधैँ",
    "sadhain": "सधैँ",
    "diuso": "दिउँसो",
    "diunso": "दिउँसो",
    "beluka": "बेलुका",
    "sanjh": "साँझ",
    "din": "दिन",
    "raat": "रात",
    "rati": "राति",
    "raati": "राति",
    "mahina": "महिना",
    "hapta": "हप्ता",
    "barsa": "वर्ष",
    "barsha": "वर्ष",
    "samaya": "समय",
    "gaun": "गाउँ",
    "gau": "गाउँ",
    "sahar": "सहर",
    "shahar": "सहर",
    "bidesh": "विदेश",
    "bato": "बाटो",
    "baato": "बाटो",
    "paani": "पानी",
    "daal": "दाल",
    "dal": "दाल",
    "bhaat": "भात",
    "bhat": "भात",
    "tarkari": "तरकारी",
    "chiya": "चिया",
    "dudh": "दूध",
    "doodh": "दूध",
    "roti": "रोटी",
    "momo": "मोमो",
    "aama": "आमा",
    "ama": "आमा",
    "buba": "बुबा",
    "buwa": "बुवा",
    "dai": "दाइ",
    "didi": "दिदी",
    "bhai": "भाइ",
    "bahini": "बहिनी",
    "baini": "बहिनी",
    "chhora": "छोरा",
    "chhori": "छोरी",
    "maya": "माया",
    "maaya": "माया",
    "khusi": "खुसी",
    "khushi": "खुसी",
    "dukha": "दुःख",
    "dukkha": "दुःख",
    "sukha": "सुख",
    "shanti": "शान्ति",
    "swasthya": "स्वास्थ्य",
    "shiksha": "शिक्षा",
    "sewa": "सेवा",
    "sarkar": "सरकार",
    "samaj": "समाज",
    "janta": "जनता",
    "janata": "जनता",
    "geet": "गीत",
    "kitab": "किताब",
    "kitaab": "किताब",
    "kapi": "कापी",
    "kaapi": "कापी",
    "kalam": "कलम",
    "bazar": "बजार",
    "bazaar": "बजार",
    "dokan": "दोकान",
    "pasal": "पसल",
    "gadi": "गाडी",
    "gaadi": "गाडी",
    "kaam": "काम",
    "kura": "कुरा",
    "kuraa": "कुरा",
    # Standalone Nepali plural postpositions
    "haru": "हरू",
    "harule": "हरूले",
    "harulai": "हरूलाई",
    "haruko": "हरूको",
    "haruma": "हरूमा",
    "harubata": "हरूबाट",
    "harusamma": "हरूसम्म",
    "harusanga": "हरूसँग",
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


_INDIC_MORPH_RE = re.compile(
    r"(?:chha|chhu|chhan|chhau|daina|dainan|nuhunchha|nuhola|nuhos|eko|eka|eki|dai|rahechha|sanga|lai|haru|bata|samma)$"
)

# Compositional Sanskrit/tatsama morpheme table for Romanized Nepali.
# Sorted longest-first so compound stems decompose cleanly without hardcoding inflected forms.
_INDIC_TATSAMA_MORPHEMES = sorted([
    ("sambaidhanik", "संवैधानिक"), ("samvaidhanik", "संवैधानिक"),
    ("prashasanik", "प्रशासनिक"), ("sarvajanik", "सार्वजनिक"), ("sarbajanik", "सार्वजनिक"),
    ("vyavasayik", "व्यावसायिक"), ("byabasayik", "व्यावसायिक"),
    ("vyavaharik", "व्यावहारिक"), ("byabaharik", "व्यावहारिक"),
    ("sanskritik", "सांस्कृतिक"), ("aitihasik", "ऐतिहासिक"),
    ("baigyanik", "वैज्ञानिक"), ("vaigyanik", "वैज्ञानिक"),
    ("samudayik", "सामुदायिक"), ("parivarik", "पारिवारिक"), ("paribarik", "पारिवारिक"),
    ("prakritik", "प्राकृतिक"), ("prathamik", "प्राथमिक"), ("prathmik", "प्राथमिक"),
    ("rajnitik", "राजनीतिक"), ("adhikarik", "आधिकारिक"), ("saptahik", "साप्ताहिक"),
    ("shaikshik", "शैक्षिक"), ("sharirik", "शारीरिक"), ("manasik", "मानसिक"),
    ("samajik", "सामाजिक"), ("dharmik", "धार्मिक"), ("adhunik", "आधुनिक"),
    ("varshik", "वार्षिक"), ("barshik", "वार्षिक"), ("arthik", "आर्थिक"), ("masik", "मासिक"),
    ("prashasan", "प्रशासन"), ("prashasak", "प्रशासक"), ("shasan", "शासन"), ("shasak", "शासक"),
    ("asadharan", "असाधारण"), ("sadharan", "साधारण"), ("udaharan", "उदाहरण"),
    ("sambidhan", "संविधान"), ("sanvidhan", "संविधान"), ("samvidhan", "संविधान"),
    ("anusandhan", "अनुसन्धान"), ("samadhan", "समाधान"),
    ("swatantrata", "स्वतन्त्रता"), ("swatantra", "स्वतन्त्र"),
    ("loktantra", "लोकतन्त्र"), ("ganatantra", "गणतन्त्र"), ("prajatantra", "प्रजातन्त्र"),
    ("rashtriya", "राष्ट्रिय"), ("rashtra", "राष्ट्र"),
    ("swasthya", "स्वास्थ्य"), ("shastra", "शास्त्र"), ("bhashan", "भाषण"), ("bhasha", "भाषा"),
    ("samrajya", "साम्राज्य"), ("rajya", "राज्य"),
    ("karya", "कार्य"), ("nyaya", "न्याय"), ("vidya", "विद्या"), ("bidya", "विद्या"),
    ("palika", "पालिका"), ("mantri", "मन्त्री"), ("pradhan", "प्रधान"),
    ("samachar", "समाचार"), ("adhikar", "अधिकार"), ("sarkar", "सरकार"),
    ("vyapar", "व्यापार"), ("byapar", "व्यापार"), ("vyavahar", "व्यवहार"), ("byabahar", "व्यवहार"),
    ("vyavastha", "व्यवस्था"), ("byabastha", "व्यवस्था"),
    ("vyakaran", "व्याकरण"), ("byakaran", "व्याकरण"),
    ("vikas", "विकास"), ("bikas", "विकास"), ("prakashan", "प्रकाशन"), ("prakash", "प्रकाश"),
    ("prasaran", "प्रसारण"), ("prasar", "प्रसार"),
    ("sanchalan", "सञ्चालन"), ("sanchar", "सञ्चार"), ("sanskar", "संस्कार"), ("sanskriti", "संस्कृति"),
    ("parinam", "परिणाम"), ("praman", "प्रमाण"), ("nirman", "निर्माण"),
    ("bistar", "विस्तार"), ("sudhar", "सुधार"), ("upachar", "उपचार"), ("aadhar", "आधार"), ("adhar", "आधार"),
    ("prabhav", "प्रभाव"), ("prabhab", "प्रभाव"), ("swabhav", "स्वभाव"), ("prastav", "प्रस्ताव"),
    ("sujhav", "सुझाव"), ("chunav", "चुनाव"),
    ("itihas", "इतिहास"), ("vishwas", "विश्वास"), ("bishwas", "विश्वास"),
    ("abhyas", "अभ्यास"), ("prayas", "प्रयास"), ("niwas", "निवास"), ("aawas", "आवास"), ("awas", "आवास"),
    ("parivar", "परिवार"), ("paribar", "परिवार"),
    ("batabaran", "वातावरण"), ("watabaran", "वातावरण"), ("vatavaran", "वातावरण"),
    ("aandolan", "आन्दोलन"), ("andolan", "आन्दोलन"),
    ("aayojana", "आयोजना"), ("ayojana", "आयोजना"), ("yojana", "योजना"),
    ("suraksha", "सुरक्षा"), ("shiksha", "शिक्षा"), ("pariksha", "परीक्षा"),
    ("samiksha", "समीक्षा"), ("pratiksha", "प्रतीक्षा"),
    ("samrakshan", "संरक्षण"), ("prashikshan", "प्रशिक्षण"), ("nirikshan", "निरीक्षण"),
    ("parikshan", "परीक्षण"), ("shikshan", "शिक्षण"), ("rakshan", "रक्षण"),
    ("nirbachan", "निर्वाचन"), ("nirvachan", "निर्वाचन"), ("samrachana", "संरचना"),
    ("pradushan", "प्रदूषण"), ("ghoshana", "घोषणा"), ("sthapana", "स्थापना"),
    ("sansthan", "संस्थान"), ("sanstha", "संस्था"), ("samasya", "समस्या"),
    ("mahila", "महिला"), ("nagarik", "नागरिक"), ("manav", "मानव"), ("manab", "मानव"),
    ("samanya", "सामान्य"), ("vishesh", "विशेष"), ("bishesh", "विशेष"),
    ("pradesh", "प्रदेश"), ("sandesh", "सन्देश"), ("adesh", "आदेश"),
    ("bigyan", "विज्ञान"), ("vigyan", "विज्ञान"), ("sahitya", "साहित्य"),
    ("kanun", "कानुन"), ("kanoon", "कानुन"),
    ("samaj", "समाज"), ("kalyan", "कल्याण"), ("karan", "कारण"), ("dharana", "धारणा"), ("dharan", "धारण"),
    ("paryatan", "पर्यटन"), ("prabidhi", "प्रविधि"), ("pravidhi", "प्रविधि"),
    ("samudaya", "समुदाय"), ("janata", "जनता"), ("sabhyata", "सभ्यता"), ("samanata", "समानता"),
    ("manavata", "मानवता"), ("manabata", "मानवता"), ("shramik", "श्रमिक"), ("krishi", "कृषि"),
    ("udyog", "उद्योग"), ("banijya", "वाणिज्य"), ("vanijya", "वाणिज्य"),
    ("sangathan", "सङ्गठन"), ("abhiyan", "अभियान"), ("samiti", "समिति"),
    ("pustak", "पुस्तक"), ("mantr", "मन्त्र"), ("sangrah", "सङ्ग्रह"), ("chikits", "चिकित्स"),
    ("bhavana", "भावना"), ("bhabana", "भावना"), ("karta", "कर्ता"), ("vidhi", "विधि"), ("bidhi", "विधि"),
    ("kal", "काल"), ("kram", "क्रम"), ("sthan", "स्थान"),
], key=lambda kv: -len(kv[0]))

_INDIC_TATSAMA_DETECT_RE = re.compile(
    r"(?:alaya|karya|shasan|samaj|sadharan|bhasha|shastra|rajya|swasthya|vidya|bidya|palika|"
    r"sambidhan|sanvidhan|samvidhan|samachar|adhikar|sarkar|vyapar|byapar|vyavahar|byabahar|"
    r"vyavastha|byabastha|vikas|bikas|prakash|sanchar|sanskar|sanskriti|samadhan|anusandhan|"
    r"parinam|praman|nirman|bistar|sudhar|upachar|parivar|paribar|batabaran|watabaran|vatavaran|"
    r"andolan|yojana|suraksha|shiksha|pariksha|samiksha|pratiksha|sanstha|samasya|mahila|"
    r"nagarik|samanya|vishesh|bishesh|pradesh|bigyan|vigyan|sahitya|kanun|kanoon|"
    r"dharmik|arthik|rajnitik|shaikshik|prakritik|adhunik|sarvajanik|sarbajanik|prathmik|prathamik|"
    r"baigyanik|vaigyanik|sharirik|manasik|varshik|barshik|saptahik|loktantra|ganatantra|"
    r"prajatantra|swatantra|rashtra|paryatan|prabidhi|pravidhi|samudaya|sangathan|abhiyan|"
    r"samiti|mantri|pradhan|krishi|udyog|banijya|vanijya|pustak|nyaya|pradushan|nirbachan|nirvachan)"
)


def _looks_indic_roman(roman):
    """Heuristic check: does an unknown Roman token look like a Romanized Nepali/Indic word or name?"""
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
    if _INDIC_ASP_RE.search(s) or _INDIC_MORPH_RE.search(s) or _INDIC_TATSAMA_DETECT_RE.search(s):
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
        # Sanskrit savarna-dirgha sandhi: ... + alaya -> ...ालय (pustakalaya, mantralaya, himalaya)
        # and ...a + laya -> ...ालय (karyalaya, vidyalaya, nyayalaya)
        if s.startswith("alaya", i):
            if state == "cons":
                out.append("ालय")
            elif out and out[-1].endswith("ा"):
                out.append("लय")
            elif out:
                out.append("ालय")
            else:
                out.append("आलय")
            state = "vowel"
            i += 5
            continue
        if s.startswith("laya", i) and i >= 3 and out and s[i - 1] == "a":
            if out[-1].endswith("ा"):
                out.append("लय")
            else:
                out.append("ालय")
            state = "vowel"
            i += 4
            continue
        # Compositional Sanskrit/tatsama morpheme matching (preserves long आ and retroflex ण)
        matched_m = None
        mlen = 0
        for mkey, mdev in _INDIC_TATSAMA_MORPHEMES:
            if len(mkey) <= 4 and not (i + len(mkey) == n or (i > 0 and state != "start")):
                continue
            if s.startswith(mkey, i):
                nxt_pos = i + len(mkey)
                if nxt_pos < n and mkey[-1] in "kgcjtdpb" and s[nxt_pos] == "h":
                    continue
                matched_m = mdev
                mlen = len(mkey)
                break
        if matched_m is not None:
            out.append(matched_m)
            state = "vowel" if (matched_m[-1] in ("ा", "ि", "ी", "ु", "ू", "े", "ै", "ो", "ौ") or mkey.endswith(("a", "i", "u", "e", "o"))) else "cons"
            i += mlen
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
                    if (
                        len(out) >= 2
                        and out[-2] != _HALANT
                        and out[-1] not in ("त्र", "क्ष", "ज्ञ")
                        and not s.endswith(("chha", "daina", "sanga", "samma", "bhanda", "laya", "tira", "bhitra", "bahira", "tala", "bata", "nira"))
                    ):
                        out.append("ा")
                elif vkey == "a" and i + 2 < n and s[i + 1 : i + 3] in ("ry", "ch", "sh", "la", "ga", "pa", "ka", "da", "ta", "na", "ra", "wa"):
                    out.append(matra)
                else:
                    out.append(matra)
            else:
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
    "pvt": "प्राइभेट",
    "ltd": "लिमिटेड",
    "st": "सेन्ट",
    "vs": "भर्सेस",
    "etc": "इत्यादि",
    "vol": "भोल्युम",
    "approx": "लगभग",
    "dept": "डिपार्टमेन्ट",
    "govt": "गभर्नमेन्ट",
}


_NEPALI_NOMINAL_SUFFIXES = [
    ("harusanga", "हरूसँग"), ("harusamma", "हरूसम्म"), ("harubata", "हरूबाट"),
    ("harubhitra", "हरूभित्र"), ("harudwara", "हरूद्वारा"), ("harutira", "हरूतिर"),
    ("harulai", "हरूलाई"), ("haruko", "हरूको"), ("harule", "हरूले"), ("haruma", "हरूमा"),
    ("haru", "हरू"), ("bhitra", "भित्र"), ("bahira", "बाहिर"), ("dwara", "द्वारा"),
    ("sanga", "सँग"), ("samma", "सम्म"), ("dekhi", "देखि"), ("mathi", "माथि"),
    ("bata", "बाट"), ("tira", "तिर"), ("tala", "तल"), ("nira", "निर"), ("lai", "लाई"),
]
_NEPALI_SHORT_CASE_SUFFIXES = [
    ("ma", "मा"), ("le", "ले"), ("ko", "को"), ("ka", "का"), ("ki", "की"),
]
_NEPALI_VERB_ROOTS = {
    "ja": ("जा", True), "kha": ("खा", True), "aa": ("आ", True), "pa": ("पा", True),
    "di": ("दि", True), "li": ("लि", True), "hu": ("हु", True),
    "sika": ("सिका", True), "bana": ("बना", True), "patha": ("पठा", True),
    "chala": ("चला", True), "utha": ("उठा", True), "sama": ("समा", True),
    "gar": ("गर", False), "bhan": ("भन", False), "padh": ("पढ", False),
    "lekh": ("लेख", False), "bas": ("बस", False), "her": ("हेर", False),
    "sun": ("सुन", False), "bol": ("बोल", False), "khol": ("खोल", False),
    "khel": ("खेल", False), "kin": ("किन", False), "rakh": ("राख", False),
    "dekh": ("देख", False), "bhet": ("भेट", False), "chah": ("चाह", False),
    "sak": ("सक", False), "par": ("पर", False), "lag": ("लाग", False),
    "mil": ("मिल", False), "soch": ("सोच", False), "sodh": ("सोध", False),
    "khoj": ("खोज", False), "chhod": ("छोड", False), "kat": ("काट", False),
    "uth": ("उठ", False), "hind": ("हिँड", False), "bujh": ("बुझ", False),
    "fark": ("फर्क", False), "daud": ("दौड", False), "has": ("हाँस", False),
    "nach": ("नाच", False),
}
_NEPALI_WHITELIST_STEMS = frozenset({
    "nepal", "kathmandu", "pokhara", "balen", "khalti",
})
_NEPALI_VERB_CONS_INFL = [
    ("unuhunchha", "उनुहुन्छ"), ("unubhayo", "उनुभयो"), ("unubhaeko", "उनुभएको"),
    ("unuhos", "उनुहोस्"), ("unuhola", "उनुहोला"),
    ("nuhunchha", "नुहुन्छ"), ("nubhayo", "नुभयो"), ("nubhaeko", "नुभएको"),
    ("nuhos", "नुहोस्"), ("nuhola", "नुहोला"), ("nuhunthyo", "नुहुन्थ्यो"),
    ("nchhau", "न्छौ"), ("nchhan", "न्छन्"), ("nchha", "न्छ"), ("nchhu", "न्छु"),
    ("chhau", "छौ"), ("chhan", "छन्"), ("chhas", "छस्"), ("chha", "छ"), ("chhu", "छु"),
    ("dainan", "दैनन्"), ("dainau", "दैनौ"), ("daina", "दैन"), ("dai", "दै"),
    ("yau", "यौ"), ("yo", "यो"),
]
_NEPALI_VERB_VOWEL_INFL = [
    ("iraheko", ("िरहेको", "इरहेको")),
    ("iyenan", ("िएनन्", "इएनन्")),
    ("inchhan", ("िन्छन्", "इन्छन्")),
    ("inchha", ("िन्छ", "इन्छ")),
    ("idaina", ("िँदैन", "इँदैन")),
    ("iyeko", ("िएको", "इएको")),
    ("iyo", ("ियो", "इयो")),
    ("enan", ("ेनन्", "एनन्")),
    ("enau", ("ेनौ", "एनौ")),
    ("ena", ("ेन", "एन")),
    ("eko", ("ेको", "एको")),
    ("eka", ("ेका", "एका")),
    ("eki", ("ेकी", "एकी")),
    ("era", ("ेर", "एर")),
]


def _indic_morph_transliterate(roman):
    """Generative Romanized Nepali nominal/verbal morphological decomposer."""
    if _all_caps(roman) or not roman.isalpha() or len(roman) < 4:
        return None
    s = roman.lower()
    if s in _NON_INDIC_WORDS or s in ENGLISH:
        return None
    # 1) Productive nominal plural/case suffixes on known & unseen Nepali stems
    for suf, dev_suf in _NEPALI_NOMINAL_SUFFIXES:
        if s.endswith(suf) and len(s) > len(suf) + 1:
            stem = s[:-len(suf)]
            if stem in _INDIC_EXACT:
                return _INDIC_EXACT[stem] + dev_suf
            if stem in _NEPALI_WHITELIST_STEMS:
                return ENGLISH[stem] + dev_suf
            if (
                len(stem) >= 3
                and stem not in _NON_INDIC_WORDS
                and stem not in ENGLISH
                and (len(suf) >= 4 or _looks_indic_roman(stem))
            ):
                return _indic_transliterate(stem) + dev_suf
    for suf, dev_suf in _NEPALI_SHORT_CASE_SUFFIXES:
        if s.endswith(suf) and len(s) >= len(suf) + 4:
            stem = s[:-len(suf)]
            if stem in _INDIC_EXACT:
                return _INDIC_EXACT[stem] + dev_suf
            if stem in _NEPALI_WHITELIST_STEMS:
                return ENGLISH[stem] + dev_suf
            if (
                stem not in _NON_INDIC_WORDS
                and stem not in ENGLISH
                and (_INDIC_TATSAMA_DETECT_RE.search(stem) or _INDIC_ASP_RE.search(stem))
            ):
                return _indic_transliterate(stem) + dev_suf
    # 2) Productive Nepali verb root + inflection decomposition
    for suf, dev_suf in _NEPALI_VERB_CONS_INFL:
        if s.endswith(suf) and len(s) > len(suf) + 1:
            stem = s[:-len(suf)]
            if stem in _NEPALI_VERB_ROOTS:
                root_dev, is_vowel_root = _NEPALI_VERB_ROOTS[stem]
                if suf.startswith("u") and not is_vowel_root:
                    continue
                if suf in ("yo", "yau") and len(stem) < 2:
                    continue
                if is_vowel_root:
                    return root_dev + dev_suf
                return root_dev + _HALANT + dev_suf
    for suf, (matra_form, indep_form) in _NEPALI_VERB_VOWEL_INFL:
        if s.endswith(suf) and len(s) > len(suf) + 1:
            stem = s[:-len(suf)]
            if stem in _NEPALI_VERB_ROOTS:
                root_dev, is_vowel_root = _NEPALI_VERB_ROOTS[stem]
                return root_dev + (indep_form if is_vowel_root else matra_form)
    # Vowel-root plural past -ye (e.g., pathaye -> पठाए, banaye -> बनाए, khaye -> खाए)
    if s.endswith("ye") and len(s) >= 4:
        stem = s[:-2]
        if stem in _NEPALI_VERB_ROOTS and _NEPALI_VERB_ROOTS[stem][1]:
            return _NEPALI_VERB_ROOTS[stem][0] + "ए"
    return None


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
    morph = _indic_morph_transliterate(roman)
    if morph:
        return morph
    ml = _indicxlit_transliterate(roman)
    if ml:
        return ml
    if _looks_indic_roman(roman):
        return _indic_transliterate(roman)
    return _rule_transliterate(roman)


_HYPHEN_COMPOUND_RE = re.compile(
    r"(?i)(?<![A-Za-z])(?:wi-fi|e-mail|hi-fi|e-sewa|e-commerce|e-banking|e-governance|e-learning|e-wallet|e-ticket|km/sec|km/hr|km/h|km/s|km/l|m/sec|m/s|ft/s|mb/s|gb/s|kb/s|c\+\+|c#|f#|node\.js)(?![A-Za-z])"
)
_HYPHEN_COMPOUNDS = {
    "wi-fi": "वाइफाइ",
    "e-mail": "इमेल",
    "hi-fi": "हाइफाइ",
    "e-sewa": "ई सेवा",
    "e-commerce": "ई कमर्स",
    "e-banking": "ई बैंकिङ",
    "e-governance": "ई गभर्नेन्स",
    "e-learning": "ई लर्निङ",
    "e-wallet": "ई वालेट",
    "e-ticket": "ई टिकट",
    "km/h": "किलोमिटर प्रति घण्टा",
    "km/hr": "किलोमिटर प्रति घण्टा",
    "km/s": "किलोमिटर प्रति सेकेन्ड",
    "km/sec": "किलोमिटर प्रति सेकेन्ड",
    "km/l": "किलोमिटर प्रति लिटर",
    "m/s": "मिटर प्रति सेकेन्ड",
    "m/sec": "मिटर प्रति सेकेन्ड",
    "ft/s": "फिट प्रति सेकेन्ड",
    "mb/s": "मेगाबाइट प्रति सेकेन्ड",
    "gb/s": "गीगाबाइट प्रति सेकेन्ड",
    "kb/s": "किलोबाइट प्रति सेकेन्ड",
    "c++": "सी प्लस प्लस",
    "c#": "सी सार्प",
    "f#": "एफ सार्प",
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
