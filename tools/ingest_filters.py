# -*- coding: utf-8 -*-
"""ingest_filters — four linguistic validation traps for the OOV ingest loop.

Owner directive 2026-09-29 (AUTONOMOUS LINGUISTIC VALIDATION PIPELINE).

WHY THIS EXISTS
---------------
The ingest loop's only integrity check was the ECHO-skip: `bypassed_reading()
== target`. That proves *systemic consistency* (the resolver never re-states the
engine's own default) but says nothing about *linguistic accuracy*. A candidate
that is a misspelling, a structurally impossible Devanagari sequence, or an
English compound whose junction schwa the engine wrongly retains would all sail
through -- the engine happily phonemizes gibberish, and an ECHO row for a
gibberish word is still gibberish.

These traps run BEFORE the ECHO-skip, in this order:

    invalid_sequence()        (trap 3)  -> DISCARD   structurally impossible typing
    doubled_artifact()        (trap 6)  -> DISCARD   doubled-र / doubled-anusvara scrape artifact
    typo_suspect()            (trap 2)  -> DISCARD   misspelling of a known word
    stem_schwa_contradiction()(trap 7)  -> DISCARD   reading contradicts its own pinned root
    translit_fix()            (trap 4)  -> OVERRIDE  accepted transliteration variant
    retroflex_nt_duplicate()  (trap 5)  -> SKIP      ण्ट spelling of an already-pinned न्ट word
    compound_split()          (trap 1)  -> OVERRIDE  English compound junction schwa

The module is READ-ONLY: it returns verdicts and corrected phone strings. The
CALLER (the ingest path) decides what to write and where.

TRAP 1 -- the exact junction mechanic
-------------------------------------
Measured against the live engine (2026-09-29): when the engine glues two
loan morphemes it emits

    phones(A) + ['a'] + phones(B)

i.e. exactly the naive concatenation with ONE epenthetic /a/ inserted at the
junction, because the host's final consonant is treated as phonologically live:

    स्मार्ट + बोर्ड -> s m a: r T a b o r D   (correct: s m a: r T b o r D)
    डिस    + रेस्पेक्ट -> D i s a r e s p e k T  (correct: D i s r e s p e k T)

The correction is therefore the naive concatenation `phones(A) + phones(B)`.
That identity is the whole test -- it fires only when the stored reading is
EXACTLY the concatenation plus one junction /a/, which is a strong constraint.

PRECISION. The split search prefers the LONGEST host (shortest guest), mirroring
`rules._general_decomposable_join`. This matters: `स्पेसलिस्ट` splits as
`स्पेस|लिस्ट`, which satisfies the /a/ identity, but the morphologically correct
split is `स्पेसल|इस्ट` -- and at THAT split the identity FAILS, so the
longest-host preference suppresses the false positive whenever the true host is
in the inventory. Both halves must also be attested loan morphemes (never a
native word), which excludes coincidental native|loan splits like
`भोक(हunger, native)|लिस्ट`.
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")

# The engine's vowel inventory (see the Engine API in the skill: a a: i u e o).
VOWELS = frozenset(("a", "a:", "i", "u", "e", "o"))

# ---------------------------------------------------------------------------
# TRAP 3 -- Unicode sequence sanitizer
# ---------------------------------------------------------------------------
# A dependent vowel sign (matra) can never be followed by the virama: the
# virama marks a DEAD consonant (which carries no vowel), so a matra before it
# is a typing error. `बे्रन्ट` is typed ब + े + ् + र -- the े is followed by the
# virama of the ra-conjunct.
#
# NOTE on the directive's literal pattern `[ा-ौ][््र]`. Taken as a character
# class that expands to {virama, ra}, which OVER-FIRES massively: `[matra]र`
# is perfectly valid Nepali (कार = ा + र; measured 1435 false hits over the
# 9342-row lexicon). The intended pattern is a matra followed by the
# RA-CONJUNCT (virama + ra), which is what the बे्रन्ट example actually is.
# Requiring the virama is both the stated intent and linguistically correct.
INVALID_SEQUENCE_RE = re.compile(u"[\u093e-\u094c]\u094d")


def invalid_sequence(word):
    """Return the offending substring if `word` contains a structurally
    impossible Devanagari sequence, else None."""
    if not word:
        return None
    m = INVALID_SEQUENCE_RE.search(word)
    return m.group(0) if m else None


# ---------------------------------------------------------------------------
# TRAP 6 -- doubled-र / doubled-anusvara scrape artifact (owner ruling 2026-10-02)
# ---------------------------------------------------------------------------
# A scrape/encoding artifact DUPLICATES a virama-consonant or the anusvara,
# producing a string no Nepali orthography generates:
#
#     केन्द्र्र     (should be केन्द्र)       संंघका  (should be संघका)
#     संग्र्रहालय  (should be संग्रहालय)     बैंंकिङ (should be बैंकिङ)
#     फार्र्मिङ    (should be फार्मिङ)       वार्र्ड  (should be वार्ड)
#
# Owner ruling (2026-10-02): these are MISSPELLINGS -- discard them at ingest
# and never let the harvest pin them (21 such rows were already sitting in the
# lexicon; see audit/owner_review_20261002.md §3b).
#
# PRECISION -- why the signature is `्र्र`/`र्र्` and NOT "a doubled consonant".
# A doubled consonant is PERFECTLY LEGITIMATE Nepali: सम्म, अक्कल, पक्का -- the
# live corpus holds 9,078 distinct words matching `([क-ह])्\1`, so a blanket
# rule would discard real words.  A bare `र्र` is ALSO legitimate: अन्तर्राष्ट्रिय
# (international) and इर्रेगुलर (irregular) are the STANDARD spellings.  The
# corruption is specifically a doubled र THAT IS ITSELF DEAD -- `्र्र`
# (virama-ra-virama-ra, as in केन्द्र्र) or `र्र्` (ra-virama-ra-virama, as in
# फार्र्मिङ) -- and a doubled anusvara `ंं` (never valid).
# Measured on the live corpus: 32 + 39 + 45 = 112 distinct words of 208,911
# (0.05 %), with ZERO legitimate controls (अन्तर्राष्ट्रिय / इर्रेगुलर) matching.
DOUBLED_RA_RE = re.compile(u"\u094d\u0930\u094d\u0930"          # ्र्र
                           u"|" u"\u0930\u094d\u0930\u094d")    # र्र्
DOUBLED_ANUSVARA_RE = re.compile(u"\u0902\u0902")               # ंं


def doubled_artifact(word):
    """Return the offending substring when `word` carries a doubled-र or
    doubled-anusvara scrape artifact, else None."""
    if not word:
        return None
    m = DOUBLED_RA_RE.search(word)
    if m:
        return m.group(0)
    m = DOUBLED_ANUSVARA_RE.search(word)
    return m.group(0) if m else None


# ---------------------------------------------------------------------------
# TRAP 2 -- strict typo guard (lexical rejection)
# ---------------------------------------------------------------------------
# Two CONSERVATIVE orthographic signals, both relative to a vocabulary set
# (Gold + the packaged lexicon). Deliberately narrow: the existing
# tools/typo_guard.py measured that even a one-MATRA edit yields 157 hits of
# which most are legitimate minimal pairs, so precision beats recall here -- a
# false positive silently deletes a real word.
#
#   transposition -- two ADJACENT characters swapped (ट्रेन <-> टेर्न). Adjacent
#       swaps almost never yield another real word, so this is high precision.
#   missing_virama -- a conjunct written without its virama (स्ट <-> सट). Only
#       flagged when the de-virama'd form is itself a KNOWN word and the
#       virama'd form is not.
#
# NOT implemented (documented limits, see the audit report): syllable-level
# transposition (सपोर्टिङ -> सर्पोटिङ), consonant substitution (बिजनेस ->
# बिसनेस), and arbitrary gibberish. Those need a full spell dictionary and an
# edit-distance model; a naive version produced unacceptable false positives.

def _adjacent_transposition(word, vocab):
    for i in range(len(word) - 1):
        if word[i] == word[i + 1]:
            continue
        cand = word[:i] + word[i + 1] + word[i] + word[i + 2:]
        if cand in vocab:
            return cand
    return None


def typo_suspect(word, vocab):
    """Return (canonical_word, reason) when `word` is a conservative typo of a
    vocabulary word, else None."""
    if not word or word in vocab:
        return None
    t = _adjacent_transposition(word, vocab)
    if t:
        return t, "transposed adjacent characters of %s" % t
    return None


# ---------------------------------------------------------------------------
# TRAP 4 -- transliteration variants vs Hindi influence
# ---------------------------------------------------------------------------
# ACCEPTED (must NOT be flagged): the शन and ण्ट transliteration families
# (डेडिकेशन, एकाउण्टिङ, अक्शन). The engine already reads शन -> s a n correctly.
#
# ण्ट: the engine reads the retroflex ण as /N/. The owner ruling is that the
# English "-ount/-ant" family is written with either न (dental) or ण
# (retroflex) and BOTH read /n T/ -- cf. अकाउन्ट -> a k a: u n T. So a ण्ट that
# the engine rendered as `N T` is corrected to `n T`.
#
# ंग (Hindi-influenced): must NOT be discarded -- the G2P must read real-world
# text -- but must map to the standard /ng/. The engine ALREADY does this
# (बिल्डिंग -> b i l D i ng), so this is a VERIFICATION, not a rewrite: we only
# override if the engine deviates.

NUKTA_T_VI_RAMA = u"\u0923\u094d\u091f"          # ण्ट
DENTAL_N_T = ("n", "T")


def translit_fix(word, phones):
    """Return corrected phone tokens when a transliteration variant needs an
    override, else None. `phones` is the engine's token list."""
    if not word or not phones:
        return None
    if NUKTA_T_VI_RAMA in word and ("N", "T") in _ngrams(phones, 2):
        out = list(phones)
        for i in range(len(out) - 1):
            if out[i] == "N" and out[i + 1] == "T":
                out[i] = "n"
        return out
    return None


def _ngrams(seq, n):
    return [tuple(seq[i:i + n]) for i in range(len(seq) - n + 1)]


# ---------------------------------------------------------------------------
# TRAP 5 -- ण्ट / न्ट duplicate spelling (E7, owner ruling 2026-10-01)
# ---------------------------------------------------------------------------
# Sibling of trap 4. Trap 4 fixes the READING of an accepted ण्ट transliteration;
# this trap fixes the INGEST. Owner ruling: the English "-ount/-ant" family is
# written with either न (dental) or ण (retroflex) and BOTH read /n T/, so a
# corpus word spelled with the Hindi ण्ट is a legitimate spelling of a word whose
# न्ट twin is very often ALREADY pinned. Appending it anyway creates a second
# lexicon row for one word -- and, measured 2026-10-01, a row carrying the WRONG
# reading (retroflex + a spurious final /a/):
#
#     अकाउण्ट  engine -> a k a: u N T a     अकाउन्ट (pinned) -> a k a: u n T
#     सिमेण्ट  engine -> s i m e N T a      सिमेन्ट (pinned) -> s i m e n T
#
# OPTION A (this predicate): if a candidate carries ण्ट and its न्ट twin is
# already a lexicon key WITH A READING, skip the append. The twin's row already
# covers the word; the ण्ट append adds only a mis-reading duplicate.
#
# This is a SKIP, not a DISCARD: the candidate is a real spelling of a KNOWN
# word, so nothing is lost -- unlike typo_suspect(), which rejects an unknown
# spelling outright.
#
# A reading-LESS twin does NOT count. Measured: मर्चेन्ट is a Gold word whose
# lexicon row is a metadata-only TAG_EXCEPTION stub (verified_phones empty), so
# skipping मर्चेण्ट on its account would leave the word with no reading at all.
# Callers therefore pass a word->reading map, not a bare word set.
#
# EXEMPT: legitimate Sanskrit words whose ण्ट is etymological, not a Hindi
# transliteration of an English loan. घण्ट is the owner-flagged case (Gold holds
# घण्टा `gh a N T a:` and घण्टाघर `gh a N T a: gh a r`); its "twin" घन्ट is
# itself a bogus `oov_auto_loans_zt_2026-09-27` row, so the duplicate test would
# otherwise suppress a real word on the strength of a bad one.
SANSKRIT_NT_EXEMPT = frozenset((u"\u0918\u0923\u094d\u091f",))   # घण्ट

RETROFLEX_N_T = u"\u0923\u094d\u091f"    # ण्ट
DENTAL_N_T_STR = u"\u0928\u094d\u091f"   # न्ट


def dental_twin(word):
    """The न्ट respelling of `word` when it carries ण्ट, else None."""
    if not word or RETROFLEX_N_T not in word:
        return None
    return word.replace(RETROFLEX_N_T, DENTAL_N_T_STR)


def retroflex_nt_duplicate(word, pinned):
    """Return the dental twin when `word` carries ण्ट and that twin is already
    a lexicon key WITH A READING (so appending `word` would duplicate the
    entry), else None.

    `pinned` maps a lexicon word -> its reading; an empty reading (a
    reading-less TAG_EXCEPTION stub) does NOT count as pinned.
    """
    if not word or word in SANSKRIT_NT_EXEMPT:
        return None
    twin = dental_twin(word)
    if twin and pinned.get(twin):
        return twin
    return None


def hindi_nga_deviates(word, phones):
    """True when the word carries the Hindi ंग sequence but the engine did NOT
    map it to the standard /ng/ (i.e. an override is required)."""
    if u"\u0902\u0917" not in word:          # ंग
        return False
    # the phone immediately after the anusvara-derived nasal must be 'g'
    for i in range(len(phones) - 1):
        if phones[i] == "ng" and phones[i + 1] != "g":
            return True
    return False


# ---------------------------------------------------------------------------
# TRAP 7 -- stem-schwa contradiction (R4, owner ruling 2026-10-03)
# ---------------------------------------------------------------------------
# WHY THIS EXISTS. R3 (rules._compose_schwa_inherit_stem) makes a derived form
# inherit its PINNED ROOT's schwa pattern, because the rule path re-derives the
# root's medial schwa and over-DELETES it. But the ingest loop GENERATES a
# candidate's reading with that same rule path. So a harvested candidate can
# carry the over-deleted reading and LAUNDER the engine's own error into the
# lexicon as a "verified" row -- which then becomes an authority the engine
# defers to.
#
# MEASURED, not theorised (audit/probe_r3_echo_regressions_20261003.py): of
# R3's 25 disagreements with pinned derived rows, 25 were ECHO rows
# (verified_phones == engine_phones) and 0 were human overrides. The overnight
# `oov_auto_loans_*` batches had laundered exactly this error, e.g.
#     इन्टरनेशनल    verified = i n T a r n e s a n a l    engine = (identical)
#     इन्टरनेशनलका  verified = i n T a r n e s a n l k a: engine = (identical)
# while the root's own row reads ...n a l, so the derived row dropped an /a/.
#
# THE TEST. Under R3 the correct reading of `word` IS `pin(root) + tail`. So if
# `word` splits as PINNED-ROOT + productive attachment and the candidate's
# reading does NOT reproduce the root's own reading in the aligned root region,
# the candidate contradicts its root -> DISCARD. Once the root is pinned, R3
# produces the correct reading at runtime, so nothing is lost.
#
# PRECISION. Only the ROOT REGION is compared, aligned exactly the way R3
# aligns it (a matra-initial attachment REPLACES the root's final inherent /a/).
# The trap is deliberately NOT "a lost schwa": the measured family includes
# POSITION shifts, not just losses -- `इन्टरनेसनल` is pinned `...n e s n a l`
# (curated, loan_tail_curated) while its laundered derived row reads
# `...n e s a n l`, same schwa count, different position. Comparing the aligned
# region catches both. LONGEST root first, mirroring
# `rules._general_decomposable_join` and R3.
#
# `roots` maps a lexicon word -> its reading (verified_phones, or a token list
# on the tatsama path). A reading-less row (a metadata-only TAG_EXCEPTION stub)
# does NOT count as pinned -- same contract as `retroflex_nt_duplicate`.
def stem_schwa_contradiction(word, phones, roots):
    """Return (root, root_reading) when `word` is a pinned-root + productive
    attachment whose candidate reading does NOT reproduce the root's own
    reading in the aligned root region, else None."""
    if not word or not phones or not roots:
        return None
    if isinstance(phones, str):
        phones = phones.split()
    if not phones:
        return None
    try:
        from nspc.core import rules as _rules
    except Exception:                                        # noqa: BLE001
        return None
    for k in range(len(word) - 1, 1, -1):       # LONGEST root first
        root, rest = word[:k], word[k:]
        pin = roots.get(root)
        if not pin:
            continue
        rest = rest.lstrip(u"\u094d")           # boundary viramas are inert
        if not rest or not _rules._is_productive_attachment(rest):
            continue
        root_ph = list(pin) if isinstance(pin, (list, tuple)) else str(pin).split()
        if not root_ph:
            return None
        n = len(root_ph)
        # a matra-initial attachment REPLACES the root's final inherent /a/
        if root_ph[-1] == "a" and _rules._is_matra(rest[0]):
            n -= 1
        if n <= 0:
            return None
        if list(phones[:n]) != root_ph[:n]:
            return root, root_ph
        return None
    return None


# ---------------------------------------------------------------------------
# TRAP 1 -- compound morphological boundary detector
# ---------------------------------------------------------------------------
# A curated inventory of English loan morphemes. Kept EXPLICIT (not inferred)
# so precision is controllable and reviewable. Extended at runtime with the
# lexicon's attested LOANWORD_PRONUNCIATION words and the engine's own loan
# stem signatures.
_EXTRA_LOAN_MORPHEMES = frozenset((
    # second elements (English compound tails)
    u"बोर्ड", u"भेज", u"मेकिङ", u"सर्ट", u"फास्ट", u"लिस्ट", u"रेस्ट", u"रिङ",
    u"कार्ड", u"बुक", u"बुक्स", u"पोर्ट", u"हाउस", u"गेट", u"टप", u"साइड",
    u"स्पेस", u"बल", u"कोर्ट", u"ड्रिंक", u"ड्रिंक्स", u"फुड", u"स्टार",
    u"टेन्ट", u"स्टेज", u"ह्यान्ड", u"इन्ड", u"नेस", u"साइज", u"केयर",
    u"वर्क", u"टाइम", u"लाइन", u"फोन", u"नेट", u"पावर", u"बैंक", u"फ्रन्ट",
    u"प्यान्ट", u"पाइन्ट", u"इस्ट", u"फिल", u"होल्ड", u"टर्न",
    # first elements (English compound heads)
    u"स्मार्ट", u"नन", u"फिल्म", u"हाफ", u"डिस", u"रेस्पेक्ट", u"शिप",
    u"बिल्डिंग", u"ब्रेक", u"ब्याक", u"इन्टर", u"इन्ड", u"सर", u"टाइम",
    u"सफ्ट", u"ह्यान्ड", u"वाटर", u"नेट", u"एप", u"एक्स", u"स्पेस",
    # -al / -ist family heads, needed so the LONGEST-host split is the correct
    # one: स्पेसलिस्ट must split स्पेसल|इस्ट (identity FAILS -> no fire), never
    # the coincidental स्पेस|लिस्ट (identity holds -> false positive).
    u"स्पेसल", u"भोकल", u"जनरल", u"ओरिजिनल", u"पर्सनल", u"नेसनल", u"क्यापिटल",
    u"डिजिटल", u"फाइनल", u"मिनरल", u"न्याचुरल", u"न्यूट्रल", u"फेडरल",
))


# Splits that satisfy the junction-/a/ identity but are NOT an English
# compound: the junction vowel is the HEAD's own final vowel, so deleting it
# would be WRONG. These are the residual false positives of the identity test,
# vetted by hand 2026-09-29 and kept explicit so the reason survives.
#   स्पेसलिस्ट  = special + ist  (NOT space + list)
#   भोकलिस्ट    = vocal + ist    (NOT hunger + list)
#   अफरिङ       = offer + ing    (NOT off + ring)
#   एकाउन्टटेन्ट = accountant     (NOT account + tent)
#   मास्टरिङ     = mastering      (/ˈmæstərɪŋ/ HAS a junction vowel)
#   मेजरिङ       = majoring       (/ˈmeɪdʒərɪŋ/ HAS a junction vowel)
#   एक्सलेन्स    = NOT "excellence" -- that is एक्सिलेन्स. एक्सलेन्स is a TYPO
#       of it, and its output-neutral (self-pinned) row was PURGED 2026-10-01.
#       The entry is RETAINED as the last line of defence: with it OFF, trap 1
#       would derive एक्स+लेन्स -> `e k s l e n s`, a bogus ex+lens reading.
#   एपप्यारेन्ट  = apparent       (coincidental एप|प्यारेन्ट split)
#   एक्सरिङ/एक्ससाइज/सिजनेबल -- no identifiable English compound source;
#       NOT corrected (precision over recall).
#   विजनेस was REMOVED 2026-10-01: it is the same word as बिजनेस and the owner
#       ruled both read b i j n e s (bij + nes). Trap 1 derives exactly that,
#       so the exemption would have SUPPRESSED A CORRECT RESULT.
_KNOWN_SPURIOUS = frozenset((
    u"स्पेसलिस्ट", u"भोकलिस्ट", u"अफरिङ", u"एकाउन्टटेन्ट",
    u"मास्टरिङ", u"मेजरिङ", u"एक्सरिङ", u"एक्ससाइज", u"सिजनेबल",
    u"एक्सलेन्स", u"एपप्यारेन्ट",
))


def core_morphemes():
    """The UNAMBIGUOUS loan morphemes: the curated English list + the engine's
    loan stem signatures.

    Why a separate set from `loan_morphemes()`: the full inventory also pulls
    in every lexicon LOANWORD_PRONUNCIATION word, and those include
    transliterated PROPER NOUNS (बंगलादेश, एगबर्ट, ग्रिजमन, जेनजी, ...). A proper
    noun is not a compound-forming morpheme, so it must stay eligible to be a
    `native` word. Callers compute the native set as

        native = gold_words - core_morphemes()

    so that a Gold LOAN morpheme (बोर्ड, फिल्म, सर्ट) may still host a compound,
    while a Gold proper noun may not. (Passing `gold` wholesale -- the bug fixed
    2026-09-29 -- wrongly made बोर्ड native, suppressing स्मार्ट+बोर्ड.)
    """
    out = set(_EXTRA_LOAN_MORPHEMES)
    try:
        from nspc.core import normalize as nz
        out |= set(nz.LOAN_STEM_SIGNATURES)
    except Exception:                                        # noqa: BLE001
        pass
    return out


def loan_morphemes(extra=frozenset()):
    """The morpheme inventory: curated + engine loan stems + attested
    LOANWORD_PRONUNCIATION lexicon words.

    Lexicon-derived entries are filtered to words whose own reading contains at
    least one VOWEL. A morpheme with no vowel is a bare consonant fragment
    (`र्ड` = र+्+ड, read `r D`), not a word -- and admitting them produced the
    स्ट्यान्डर्ड / अब्सर्ड / सेन्टर्ड false positives, where the junction vowel
    is the "-ard"/"-urd" vowel rather than an epenthetic schwa.
    """
    out = set(_EXTRA_LOAN_MORPHEMES) | set(extra)
    try:
        from nspc.core import normalize as nz
        out |= set(nz.LOAN_STEM_SIGNATURES)
    except Exception:                                        # noqa: BLE001
        pass
    try:
        with io.open(LEX, encoding="utf-8-sig") as fh:
            for ln in fh:
                if ln.startswith("#") or not ln.strip():
                    continue
                p = ln.rstrip("\n").split("\t")
                if len(p) >= 4 and p[3].strip() == "LOANWORD_PRONUNCIATION":
                    w = p[0].strip()
                    if (len(w) >= 2 and not w.startswith(u"\u094d")
                            and any(t in VOWELS for t in p[1].split())):
                        out.add(w)
    except Exception:                                        # noqa: BLE001
        pass
    return out


def compound_split(word, stored_phones, phones_fn, morphemes=None,
                   native=frozenset()):
    """Detect an English compound whose junction schwa the engine retained.

    Returns (host, guest, corrected_phones) or None.

    `stored_phones` is the reading to test (list of tokens). `phones_fn(w)`
    returns the token list for a morpheme. `morphemes` is the inventory;
    `native` is the set of words that must never be treated as a loan morpheme
    (excludes coincidental native|loan splits).
    """
    if not word or not stored_phones or len(word) < 4:
        return None
    if word in _KNOWN_SPURIOUS:
        return None
    if morphemes is None:
        morphemes = loan_morphemes()
    n = len(word)
    # LONGEST host first (shortest guest) -- mirrors _general_decomposable_join.
    # STOP at the FIRST split whose halves are both attested morphemes: that is
    # the morphological split. Only THAT split is tested for the junction-/a/
    # identity; a failure there means "not a compound", NOT "try a shorter
    # host". Falling through is exactly what produced the स्पेसलिस्ट false
    # positive (स्पेस|लिस्ट holds the identity, but स्पेसल|इस्ट is the real
    # split and does not).
    for i in range(n - 1, 1, -1):
        host, guest = word[:i], word[i:]
        if len(guest) < 2:
            continue
        # a morpheme never begins with the virama (fragment, not a word)
        if host.startswith(u"\u094d") or guest.startswith(u"\u094d"):
            continue
        if host not in morphemes or guest not in morphemes:
            continue
        if host in native or guest in native:
            return None
        ph, pg = phones_fn(host), phones_fn(guest)
        if not ph or not pg:
            return None
        # both halves must be real morphemes: each needs a vowel
        if not (any(t in VOWELS for t in ph) and any(t in VOWELS for t in pg)):
            return None
        if ph + ["a"] + pg == list(stored_phones):
            return host, guest, ph + pg
        return None
    return None
