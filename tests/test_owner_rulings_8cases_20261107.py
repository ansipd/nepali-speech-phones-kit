# -*- coding: utf-8 -*-
"""Owner ruling 2026-11-07 (3): the 8 held-out doubtful groups.

Rulings
-------
  * एफसी is an acronym (like Gold एएफसी) -> read letter-by-letter.
  * ट्रष्ट (trust) retains NO final schwa: English /t/ has no vowel after it.
  * "we can assume all spelling variants correct ... our engine should
    address all" -> every attested variant gets a governed reading.
  * The English-source "consonant followed by a vowel" principle is applied
    PER WORD through the governed lexicon, never as a systemic Devanagari
    rule (measured 2026-11-07: 120 ambiguous contexts, >= 5.6 % unavoidable
    error for any spelling-only rule).

Mechanism per group
-------------------
  एफसी / एफसीः / एफसीमाथि   curated `_LETTER_ACRONYM_SET` (two-letter acronym)
  ट्रष्ट                     1 per-word loan row (inherited by suffixed forms)
  वाइफाइ / वाइफाई           2 per-word loan rows (English /w/, NOT a rule)
  बास्केटबल / बास्केटबलः    2 per-word loan rows (no junction schwa)
  किंग्स / किंग्सले          1 stem row (final /z/ has no vowel after it)
  भिडिओ (+2 compounds)      3 per-word rows (spelling parity + compounds)
  इष्टर्न / इस्टर्न         2 per-word loan rows (final /n/, real medial /a/)
  कार्तिक / कात्तिक         UNCHANGED on purpose: र्त vs त्त is a real
                             cluster difference, not a spelling variant.
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nspc.core.text import phonemize_text  # noqa: E402
from nspc.core import rules as R  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _tokens(word):
    """Join ALL occurrence records - [0] is only the first token."""
    return " ".join(x for o in phonemize_text(word) for x in o["phones"].split())


def _rows():
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        return [ln.rstrip("\n").split("\t") for ln in fh
                if ln.strip() and not ln.startswith("#")]


EXPECTED = {
    # FC acronym, letter by letter; case-marked forms keep the same core.
    "एफसी": "e ph s i",
    "एफसीः": "e ph s i",
    "एफसीमाथि": "e ph s i m a: th i",
    "एफसीबाट": "e ph s i b a: T a",
    "एफसीले": "e ph s i l e",
    # trust: final /t/ has no vowel after it.
    "ट्रष्ट": "T r a s T",
    "ट्रष्टको": "T r a s T k o",
    "ट्रष्टमा": "T r a s T m a:",
    "ट्रष्टले": "T r a s T l e",
    # Wi-Fi: initial व is English /w/; long/short ई non-contrastive.
    "वाइफाइ": "w a: i ph a: i",
    "वाइफाई": "w a: i ph a: i",
    "वाइफाइको": "w a: i ph a: i k o",
    # basket + ball: /t/ followed by /b/, not a vowel -> no junction schwa.
    "बास्केटबल": "b a: s k e T b a l",
    "बास्केटबलः": "b a: s k e T b a l",
    "बास्केटबलको": "b a: s k e T b a l k o",
    # Kings: final /z/ has no vowel after it; the stem pin propagates.
    "किंग्स": "k i ng g s",
    "किंग्सले": "k i ng g s l e",
    # video: parity with भिडियो, including true lexical compounds.
    "भिडिओ": "bh i D i y o",
    "भिडिओको": "bh i D i y o k o",
    "भिडिओग्राफरदेखि": "bh i D i y o g r a: ph a r d e kh i",
    "भिडिओटेप": "bh i D i y o T e p",
    # Eastern: final /n/ has no vowel; the /a/ after ट is a REAL vowel.
    "इष्टर्न": "i s T a r n",
    "इस्टर्न": "i s T a r n",
    # NOT forced to parity: a genuine cluster difference.
    "कार्तिक": "k a: r t i k",
    "कात्तिक": "k a: t t i k",
}

GOLD_CONTROLS = {
    "एएफसी": "e e ph s i",
    "भीआईपी": "bh i a: i p i",
    "वाइफ": "w a: i ph",
    "वाइन": "w a: i n",
    "वाइपर": "w a: i p a r",
    "बल": "b a l",
    "पोर्टफोलियो": "p o r T ph o l i y o",
    "ईस्ट": "i s T",
}

NEW_ROWS = (
    "ट्रष्ट", "वाइफाइ", "वाइफाई", "बास्केटबल", "बास्केटबलः",
    "किंग्स", "भिडिओ", "इष्टर्न", "इस्टर्न",
    "भिडिओग्राफरदेखि", "भिडिओटेप",
)


def test_every_owner_rulings_reading_and_inherited_form():
    for w, want in EXPECTED.items():
        assert _tokens(w) == want, "%s: want %r got %r" % (w, want, _tokens(w))


def test_spelling_variants_are_addressed_and_read_identically():
    assert _tokens("वाइफाइ") == _tokens("वाइफाई")
    assert _tokens("बास्केटबल") == _tokens("बास्केटबलः")
    assert _tokens("इष्टर्न") == _tokens("इस्टर्न")
    assert _tokens("ट्रष्ट") == _tokens("ट्रस्ट")
    assert _tokens("भिडिओ") == _tokens("भिडियो")


def test_a_real_cluster_difference_is_not_forced_to_parity():
    """Owner said all SPELLING VARIANTS are correct, not that all words merge."""
    assert _tokens("कार्तिक") != _tokens("कात्तिक")
    assert _tokens("कार्तिक").startswith("k a: r t")
    assert _tokens("कात्तिक").startswith("k a: t t")


def test_gold_controls_are_untouched():
    for w, want in GOLD_CONTROLS.items():
        assert _tokens(w) == want, "%s: Gold control moved" % w


def test_acronym_is_curated_not_a_threshold_change():
    """Two-letter FC cannot pass the >= 3 letter-name-unit test on purpose."""
    for w in ("एफसी", "एफसीः", "एफसीमाथि"):
        assert w in R._LETTER_ACRONYM_SET, w
    src = io.open(R.__file__, encoding="utf-8").read()
    assert "len(units) >= 3" in src, "do not lower the general acronym threshold"
    # Gold's AFC is still read letter-by-letter and is NOT disturbed.
    assert _tokens("एएफसी") == "e e ph s i"


def test_all_new_rows_are_overrides_not_echo_pins():
    """ECHO (verified == engine) would freeze the engine-of-the-day."""
    rows = {r[0]: r for r in _rows()}
    for w in NEW_ROWS:
        r = rows[w]
        assert len(r) == 12, (w, len(r))
        assert r[1] != r[2], "%s is an ECHO pin" % w
        assert r[4] == "is_loanword", w
        assert r[6] == "YES", w           # native_verified (provenance)
        assert r[10] == "NATIVE", w       # phones_source (independence column)
        assert r[8] == "TOKEN_OVERRIDE", w
        assert r[9] == "FULL_PRONUNCIATION", w
        assert "2026-11-07" in r[11], w


def test_no_systemic_loan_rule_was_added():
    """Native phonology must not move; loan fixes are per-word rows."""
    # Values verified against the 206,700-row BEFORE capture at 6371356.
    assert _tokens("व्यवसाय") == "b y a b a s a: y a"
    assert _tokens("व्यवसायमा") == "b y a b a s a: y a m a:"
    assert _tokens("अपरेशन") == "a p a r e s a n"   # vowel after /p/ -> keep
    assert _tokens("अपग्रेड") == "a p g r e D"      # no vowel -> drop


def test_lexicon_shape_and_census():
    rows = _rows()
    # 9608 at 8f65922 + 62 owner-ruled loan-join rows (2026-11-08) = 9670,
    # + 13 owner-ruled dative-spelling rows (2026-11-09) = 9683,
    # + 6 owner-correction rows (2026-11-10) = 9689,
    # + 8 autonomous v4 cycle-1 spelling-variant rows (2026-11-12) = 9697,
    # + 31 cycle-2 + 6 cycle-3 spelling-variant rows (+owner review 2026-11-19) = 10499. (+152 auto_094238 2026-12-05) (+119 auto_114235 2026-12-05) (+14 strict review 20261205_194346) (-3 va package prunes 2026-12-05) (+8 compound-schwa fixes 2026-12-06) (+4 owner rulings 2026-12-06)
    # (+14 strict review 20261205_194346)
    assert len(rows) == 14557, ("governed data row count moved", len(rows))
    words = [r[0] for r in rows]
    assert len(set(words)) == len(words), "duplicate lexicon word rows"
    assert sum(1 for r in rows if r[4] == "is_loanword") == 5345
    with io.open(LEX, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    assert "\r\n" not in raw, "CRLF would inject \\r into the last column"
