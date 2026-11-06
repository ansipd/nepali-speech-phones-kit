# -*- coding: utf-8 -*-
"""
tests/test_morph_inheritance_adversarial.py
===========================================
Adversarial tests for morphological pronunciation inheritance (red-team
repair 2026-08-12).

Requirement: verified loan-व stems must keep their FULL /w/ pronunciation in
productive attachment:
  पावरमा, तलवारको, सम्भावनामा, उम्मेदवारले, आवश्यकताअनुसार, भगवान्को ...

The architecture (post-red-team repair) is WORD-LEVEL COMPOSITION: the stem's
authoritative phones (lexicon override if present, else the audited engine
output) are preserved verbatim and the productive attachment is composed on,
so the full stem structure survives (no stem schwa drift):
  सम्भावनामा  -> s a m bh a: w a n a: m a:    (stem schwa retained)
  उम्मेदवारले -> u m m e d w a: r l e        (no epenthetic schwa)
  भगवान्को   -> bh a g w a: n k o            (halant boundary inert)

The inheritance must be SAFE:
  * genuine attached forms -> inherit w (full phones)
  * false stems (स्वजन ends in वजन) -> MUST NOT inherit
  * Sanskrit द्व/र्व -> stay v/b (never w via this mechanism)
  * native व->b stems -> stay b
  * compound second elements (म्यानपावर) -> stay on the rule path
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import text as _text


def _ph(word):
    return _text.phonemize_word(word)["phones"]


# --- Should inherit: stem + productive attachment, FULL phones -------------
INHERIT_W = {
    # case markers / postpositions
    "पावरमा": "p a: w a r m a:",
    "पावरको": "p a: w a r k o",
    "तलवारको": "t a l w a: r k o",
    "तलवारले": "t a l w a: r l e",
    "नेवारको": "n e w a: r k o",
    "भगवानले": "bh a g w a: n l e",
    "समाजसेवाको": "s a m a: j s e w a: k o",
    "आवश्यकताका": "a: w a s y a k t a: k a:",
    "नवलले": "n a w a l l e",
    "जिम्मेवारले": "j i m m e w a: r l e",
    "श्रवणलाई": "s r a w a N l a: i",
    "लोकसेवामा": "l o k s e w a: m a:",
    # attachments the OLD prefix heuristic missed (red-team audit)
    "पावरहरूको": "p a: w a r h a r u k o",
    "पावरसमेत": "p a: w a r s a m e t",
    "पावरभन्दा": "p a: w a r bh a n d a:",
    "पावरनै": "p a: w a r n ai",
    "पावरमात्र": "p a: w a r m a: t r a",
    "तलवारसमेत": "t a l w a: r s a m e t",
    "आवश्यकताअनुसार": "a: w a s y a k t a: a n u s a: r",
    "आवश्यकताभन्दा": "a: w a s y a k t a: bh a n d a:",
    "आवश्यकताबारे": "a: w a s y a k t a: b a: r e",
    "आवश्यकताहरूले": "a: w a s y a k t a: h a r u l e",
    "उम्मेदवारहरूको": "u m m e d w a: r h a r u k o",
    "नेवारहरूको": "n e w a: r h a r u k o",
    "भगवान्हरूको": "bh a g w a: n h a r u k o",
    "जिम्मेवारी": "j i m m e w a: r i",
    "जिम्मेवारीमा": "j i m m e w a: r i m a:",
    "नेवारी": "n e w a: r i",
    "देवानी": "d e w a: n i",
    "पावरवाला": "p a: w a r w a: l a:",
    # NATIVE_W_WHITELIST + attachment (native decision 2026-08-12)
    "रावलले": "r a: w a l l e",
    "निवासमा": "n i w a: s m a:",
    "आवश्यकमा": "a: w a s y a k m a:",
}

# सम्भावना*/उम्मेदवार*: the FULL stem phones (including the stem's internal
# schwa) must be preserved under attachment — word-level composition, not a
# single-व token patch (red-team repair).
COMPOSE_FULL = {
    "सम्भावनामा": "s a m bh a: w a n a: m a:",
    "सम्भावनाको": "s a m bh a: w a n a: k o",
    "उम्मेदवारले": "u m m e d w a: r l e",
    "उम्मेदवारको": "u m m e d w a: r k o",
    "सम्भावनाहरूले": "s a m bh a: w a n a: h a r u l e",
}


def test_morph_postposition_inherits_w():
    fails = []
    for w, want in INHERIT_W.items():
        got = _ph(w)
        if got != want:
            fails.append("%s: got %r, want %r" % (w, got, want))
    assert not fails, "attachment lost stem /w/:\n  " + "\n  ".join(fails)


def test_compose_class_preserves_full_stem():
    """सम्भावना/उम्मेदवार attached forms preserve the FULL verified stem
    phones (stem schwa intact), not just the व token."""
    fails = []
    for w, want in COMPOSE_FULL.items():
        got = _ph(w)
        if got != want:
            fails.append("%s: got %r, want %r" % (w, got, want))
    assert not fails, "full-stem composition failed:\n  " + "\n  ".join(fails)


# --- Halant boundary (native decision 2026-08-12) --------------------------
# An orthographic virama at the stem/attachment boundary must NOT flip the
# stem's earlier व or insert/remove an unrelated stem schwa:
#   भगवानको == भगवान्को == भगवान्+U+200C+को == bhagwanko
HALANT = {
    "भगवान": "bh a g w a: n",
    "भगवान्": "bh a g w a: n",
    "भगवानको": "bh a g w a: n k o",
    "भगवान्को": "bh a g w a: n k o",
    "भगवान्\u200cको": "bh a g w a: n k o",
    "भगवानले": "bh a g w a: n l e",
    "भगवान्ले": "bh a g w a: n l e",
    "भगवान्मा": "bh a g w a: n m a:",
}


def test_halant_boundary_invariant():
    fails = []
    for w, want in HALANT.items():
        got = _ph(w)
        if got != want:
            fails.append("%r: got %r, want %r" % (w, got, want))
    assert not fails, "virama at stem boundary changed stem phones:\n  " + \
        "\n  ".join(fails)


# --- MUST NOT inherit (false stems / other classes) ------------------------
NO_INHERIT = {
    # native व->b stems must stay b
    "विकासमा": "b i k a: s m a:",
    # PIN UPDATED 2026-09-24 (owner ruling, Gemini review): the previous pin
    # "b y a b s a: y a l e" enforced Hindi-style boundary syncope. Nepali
    # RETAINS the host-internal schwa at morpheme boundaries in Tatsama
    # compounds; the host's own standalone lexicon form is "b y a b a s a: y a"
    # (schwa intact), so the attached form must keep it too.
    "व्यवसायले": "b y a b a s a: y a l e",
    "वातावरणमा": "b a: t a: b a r a N m a:",
    "विश्वासमा": "b i s w a: s m a:",
    # Sanskrit द्व/र्व stay v/b
    "द्वन्द्व": "d w a n d w a",
    "द्वारा": "d w a: r a:",
    "पर्वत": "p a r b a t",
    # lexicalized words ending in suffix-like chars are standalone
    "आमा": "a: m a:",
    "माला": "m a: l a:",
    # over-match hazards the exact attachment grammar must reject:
    # मा is a mere PREFIX of माला/मान (not the postposition); देवानन्द is
    # देव+आनन्द (not देवान+attachment).
    "पावरमाला": "p a: b a r m a: l a:",
    "पावरमान": "p a: b a r m a: n",
    # PIN UPDATE 2026-11-06 (owner ruling): the /b/ value was a capture of the
    # engine-of-the-day. This control is about SCHWA / false stem inheritance
    # (देव+आनन्द is not देवान+attachment), not about व — it still passes with /w/.
    "देवानन्द": "d e w a: n a n d a",
}


def test_no_false_stem_inheritance():
    fails = []
    for w, want in NO_INHERIT.items():
        got = _ph(w)
        if got != want:
            fails.append("%s: got %r, want %r" % (w, got, want))
    assert not fails, "FALSE stem inherited a pronunciation (unsafe):\n  " + \
        "\n  ".join(fails)


# --- Compound-first (native review 2026-08-12): the verified /w/ stem keeps
#     its FULL pronunciation as the FIRST member of a genuine compound. -----
COMPOUND_FIRST = {
    "नवलपरासी": "n a w a l p a r a: s i",
    "नवलपरासीको": "n a w a l p a r a: s i k o",
    "नवलपुर": "n a w a l p u r",
    "नवलकिशोर": "n a w a l k i s o r",
    "नवलपरासीविरुद्ध": "n a w a l p a r a: s i b i r u d dh a",
    "पावरफुल": "p a: w a r ph u l",
    "पावरहाउस": "p a: w a r h a: u s",
    "पावरलाइन": "p a: w a r l a: i n",
    "रावलपिण्डी": "r a: w a l p i N D i",
    "रावलपिण्डीस्थित": "r a: w a l p i N D i s th i t",
    "जिम्मेवारीबोध": "j i m m e w a: r i b o dh",
    "जिम्मेवारपूर्ण": "j i m m e w a: r p u r N a",
    "जिम्मेवारीपन": "j i m m e w a: r i p a n",
    "जिम्मेवारीपूर्वक": "j i m m e w a: r i p u r b a k",
    "सम्भावनायुक्त": "s a m bh a: w a n a: y u k t a",
    "सम्भावनामाझ": "s a m bh a: w a n a: m a: jh",
    "श्रवणकुमार": "s r a w a N k u m a: r",
    "श्रवणशक्ति": "s r a w a N s a k t i",
    "भगवानचन्द्र": "bh a g w a: n c a n d r a",
    "नेवारक्षत्रीहरू": "n e w a: r k ch y a t r i h a r u",
    "निवासचाहिँ": "n i w a: s c a: h i~",
    "वेष्टमिडस्थित": "w e s T m i D s th i t",
    "सलवारकुर्ता": "s a l w a: r k u r t a:",
    # Native-verified /w/ lexicon entries (2026-08-18): standalone proper nouns
    "सुनवल": "s u n a w a l",
}


def test_compound_first_preserves_stem():
    fails = []
    for w, want in COMPOUND_FIRST.items():
        got = _ph(w)
        if got != want:
            fails.append("%s: got %r, want %r" % (w, got, want))
    assert not fails, "compound-first stem /w/ lost:\n  " + "\n  ".join(fails)


def test_compound_stems_not_forced_to_w():
    """Compound second elements (X+पावर) must NOT be forced to /w/ by the
    composition layer (the word does not START with the stem). They stay on
    the rule path (currently b) unless a governed LEXICON row says otherwise.

    2026-10-02: म्यानपावर / मेनपावर now DO read /w/ -- but via PER-WORD lexicon
    rows (owner ruling; see tests/test_native_audit.py::test_owner_rulings_20261002),
    NOT via the composition layer (a systemic loan व -> /w/ rule is forbidden --
    rules.py:1874-1897). This test guards the LAYER, so it uses the still-
    unpinned members of the family."""
    for w, want in {
        "हाइड्रोपावर": "h a: i D r o p a: b a r",
        "इम्पावर": "i m p a: b a r",
    }.items():
        got = _ph(w)
        assert got == want, "%s: compound must stay rule-fallback %r, got %r" % (w, want, got)
    # the pinned members carry the lexicon's verified /w/ instead
    assert _ph("म्यानपावर") == "m y a: n p a: w a r"
    assert _ph("मेनपावर") == "m e n p a: w a r"


def test_compound_second_element_not_postposition():
    """X+पावर (compound) must NOT be treated as stem+attachment by the
    composition layer. The word does not START with the stem, so the layer
    must leave it to the rule path. No crash, valid phones, deterministic."""
    from nspc.core import inventory as _inv
    for w in ("म्यानपावर", "हाइड्रोपावर", "इम्पावर", "मेनपावर"):
        ph = _ph(w)
        assert all(t in _inv.VALID for t in ph.split()), \
            "%s produced invalid phones: %r" % (w, ph)
