# -*- coding: utf-8 -*-
"""
tests/test_visarga.py
=====================
Visarga (ः) production regression — NSPC Visarga Policy (2026-08-13).

NSPC Visarga Policy:
  In canonical Standard Nepali TTS pronunciation, orthographic visarga ः
  is NOT assigned a surface phone. It is normalized to ∅.

  A weak breath-like visarga may occur in careful/Sanskritized pronunciation,
  but that register is not the default NSPC pronunciation target.

  Examples:
    मूलतः   -> m u: l a t a     (तः silent)
    अन्ततः  -> a n t a t a      (तः silent)
    क्रमशः  -> k r a m a sh a   (शः silent)
    प्रायः   -> p r a: y a       (यः silent)
    दुःख    -> d u kh a         (ः before consonant, silent)

  ः is silent in ALL positions. The H token remains in inventory as a
  candidate for future cleanup but is no longer emitted by the engine.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import text as _text
from nspc.core import inventory as _inv


def _ph(word):
    return _text.phonemize_word(word)["phones"]


def test_all_visarga_silent():
    """ALL ः words are silent — no H token emitted."""
    cases = {
        # तः-final
        "मूलतः": "m u l a t a",
        "अन्ततः": "a n t a t a",
        "स्वतः": "s w a t a",
        "आधारतः": "a: dh a: r t a",
        "पूर्णतः": "p u r N a t a",
        "सामान्यतः": "s a: m a: n y a t a",
        "परिणामतः": "p a r i N a: m a t a",
        "बस्तुतः": "b a s t u t a",
        "मुख्यतः": "m u kh y a t a",
        "संभवतः": "s a m bh a w a t a",
        "सम्भवतः": "s a m bh a w a t a",
        # non-तः final
        "क्रमशः": "k r a m a s a",
        "पुनः": "p u n a",
        "प्रायः": "p r a: y a",
        # असम्भवप्रायः (compound — also silent)
        "असम्भवप्रायः": "a s a m bh a b p r a: y a",
        # ः before consonant
        "दुःख": "d u kh a",
    }
    for w, want in cases.items():
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)


def test_H_never_emitted():
    """The H token must NEVER appear in engine output."""
    test_words = [
        "मूलतः", "अन्ततः", "स्वतः", "क्रमशः", "पुनः", "प्रायः",
        "दुःख", "असम्भवप्रायः", "पक्षतः", "परिणामतः",
    ]
    for w in test_words:
        ph = _ph(w)
        assert "H" not in ph.split(), \
            "%s must not contain H, got %r" % (w, ph)


def test_ordinary_ha_never_visarga():
    """Ordinary ह -> h (/ɦ/), never H."""
    assert _ph("हामी") == "h a: m i"
    assert _ph("उत्साह") == "u t s a: h a"
    assert "H" not in _ph("हामी").split()


def test_visarga_H_ipa_mapping():
    """REDESIGN (2026-09-08): ः is DROPPED entirely — there is NO H token.
    Unmapped tokens pass through unchanged (never invent a symbol for a
    deleted token); ordinary ह -> h maps to /ɦ/."""
    assert _inv.to_ipa(["H"]) == "H"  # deleted token: no IPA mapping
    assert _inv.to_ipa(["h"]) == "ɦ"


def test_visarga_token_in_inventory():
    """REDESIGN (2026-09-08): H is NOT in the inventory (visarga is silent
    and dropped at normalization; sh/S/ny/v/jn/tr/i:/u:/ deleted too)."""
    assert "H" not in _inv.VALID
    assert "h" in _inv.VALID
    for dead in ("sh", "S", "ny", "v", "jn", "tr", "i:", "u:", "i:~", "u:~"):
        assert dead not in _inv.VALID, dead


def test_authoritative_gold_no_visarga_H():
    """The authoritative Gold must contain NO H tokens (NSPC Visarga Policy).
    REDESIGN (2026-09-08): the authoritative gold lives in the packaged
    resource verified_lexicon.tsv (data/gold/ was dropped)."""
    from nspc.core import resources as _res
    path = _res.resource_path("verified_lexicon.tsv")
    with open(path, encoding="utf-8") as f:
        rows = [{"word": parts[0], "verified_phones": parts[1]}
                for ln in f
                if not ln.startswith("#") and ln.strip()
                for parts in [ln.rstrip("\n").split("\t")]
                if len(parts) >= 2]
    assert rows, "verified_lexicon.tsv must have data rows"
    for r in rows:
        w = r["word"]
        toks = (r["verified_phones"] or "").split()
        assert "H" not in toks, \
            "Gold word %s must not contain H (NSPC Visarga Policy), got %r" \
            % (w, r["verified_phones"])


def test_tatsama_visarga_retains_schwa_rule_path():
    """NATIVE RULING (2026-09-03): a word ending in a Tatsama adverbial
    visarga ending — तः/शः/नः/यः — RETAINS the pre-visarga schwa on the
    RULE path (no lexicon override needed). All 27 ः-final Gold words and
    all 12 corpus ः-words carry these endings."""
    cases = {
        "क्रमशः": "k r a m a s a",   # शः (override removed — rule C6)
        "पुनः": "p u n a",             # नः (override removed — rule C6)
        "प्रायः": "p r a: y a",         # यः (C6-YR)
        "मूलतः": "m u l a t a",       # तः (C6-SR)
        "अन्तः": "a n t a",             # तः
        "जनतः": "j a n a t a",          # तः — productive, no lexicon entry
        "विशेषतः": "b i s e s a t a",
            "अधिकांशतः": "a dh i k a: n s a t a",   # अंश-family n (user ruling 2026-09-06)
        "फलतः": "ph a l a t a",
        "बस्तुतः": "b a s t u t a",
    }
    for w, want in cases.items():
        assert _ph(w) == want, "%s -> %r, want %r" % (w, _ph(w), want)


def test_decorative_visarga_drops():
    """NATIVE RULING (2026-09-03): a decorative ः after ANY other consonant
    (headline colon उछालः, foreign title डकः) keeps the silent-drop
    behavior — the retention rule applies ONLY to Tatsama तः/शः/नः/यः."""
    assert _ph("उछालः") == "u ch a: l"    # headline colon, pinned
    assert _ph("डकः") == "D a k"          # English title "Duck:"


# ---------------------------------------------------------------------------
# OWNER RULING 2026-11-08 — "ः visarga just ignore it ... it should not make
# any differences" / "पुन is puna, retains schwa automatically, not by
# visarga" / "पुन means different things: caste/surname deletes the last
# schwa, the 'repeat' meaning retains it".
#
# These tests lock the ruling. They do NOT relax any older expectation: every
# test above still asserts the same frozen Gold / native readings.
# ---------------------------------------------------------------------------
def _joined(word):
    """Production phones via the public pipeline, joining ALL occurrences."""
    recs = _text.phonemize_text(word)
    return " ".join(
        " ".join(str(r.get("phones", "")).split()) for r in recs
    ).strip()


def test_owner_ruling_20261108_visarga_is_a_silent_variant():
    """A :-spelling of a word reads EXACTLY like the word. Previously a
    trailing ः could add, delete or move an /a/ (three directions)."""
    words = [
        "अर्जुन", "संस्मरण", "हुनुहुन्छ", "तस्बिरहरू", "साँझ",
        "प्रकरण", "सरकार", "हो", "छैन", "एनपीएल", "फुटबल",
        "सम्पादक", "मिति", "भेट्रान्स", "बास्केटबल", "एफसी",
    ]
    for w in words:
        bare = _joined(w)
        with_visarga = _joined(w + "ः")
        assert bare == with_visarga, \
            "%s -> %r but %s: -> %r (visarga must be silent)" % (
                w, bare, w, with_visarga)


def test_owner_ruling_20261108_frozen_homographs_and_tatsama_suffix():
    """The final /a/ belongs to the WORD, not to the character. Gold's two
    पुन homographs and the productive -तः adverbial suffix keep their
    established readings; ः still emits no phone."""
    assert _joined("पुन") == "p u n"            # caste / surname
    assert _joined("पुनः") == "p u n a"          # "again / repeat"
    assert _joined("मूलतः") == "m u l a t a"
    assert _joined("स्वतः") == "s w a t a"
    assert _joined("जनतः") == "j a n a t a"      # productive -तः, OOV
    assert _joined("सिद्धान्ततः") == "s i d dh a: n t a t a"
    assert _joined("क्रमशः") == "k r a m a s a"
    assert "H" not in _joined("पुनः").split()


def test_owner_ruling_20261108_numeric_colon_is_not_a_visarga():
    """News text uses ः as a time/score colon. Stripping १ः१ would produce
    'eleven' (११); the numeric guard must leave such tokens alone."""
    assert _joined("१ः१") == "e k e k"
    assert _joined("११") == "e gh a: r a"
    assert _joined("१ः१") != _joined("११")
