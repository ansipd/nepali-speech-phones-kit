# -*- coding: utf-8 -*-
"""
tests/test_clr_per_token_regression.py
======================================
NATIVE-VERIFIED permanent CLR regression: pronunciation must be resolved PER
TOKEN OCCURRENCE from context — never assigned globally to every occurrence of
a spelling.

These are the §19 sentences from docs/PRODUCTION_ACCURACY_LOOP.md (2026-08-10).

Occurrence model (mandatory, production-readiness §6)
-----------------------------------------------------
Results are keyed by ordered occurrence records, NOT ``dict[word]``. Repeated
identical spellings are resolved independently:
  * ``तिमी सुनको आवाज सुन`` — the first ``सुन`` is inside सुनको (a noun
    compound); the final ``सुन`` is the clause-final mid-polite imperative.
  * ``तिमी सुनको आवाज सुन`` vs ``त सुनको आवाज सुन`` — same surface, different
    occurrence -> different pronunciation (suna vs sun).
  * ``तर`` in ``मैले घरतिर तिर चलाए तर रमेशले तर खाएन`` appears twice with
    two readings (conjunction tara vs noun tar).

The test runs the SINGLE public pipeline (nspc.core.text.phonemize_text) — the
same path the CLI and validation tools use. There is no second imitation of
production behavior in the test.

§19 status — CLOSED 2026-09-03 (wider clause-window CLR, §26)
-------------------------------------------------------------
All three former gaps are now hard assertions in test_per_token_clr_resolution:
  * सुन -> suna — mid-polite subject तिमी at clause start, bare stem
    clause-final (clr._p_midpol_subject_clause_final; clause window threaded
    text.phonemize_text -> lexicon.process -> bigram_context_override ->
    clr.resolve). Native ruling 2026-09-03: verbal बालेन keeps long a:
    (b a: l e n a), parallel to खाएन; the doc §19 table's short-a "balena"
    was a transcription typo.
  * बालेन -> ba:lena — object बत्ति/बत्ती + verb-negative (spelling-variant
    fix in clr._p_verb_neg_object_prev).
  * तिर -> tir — bare तिर directly before a चला-operative verb is the verb
    तिर्नु "paid" (clr._p_tir_operative_next).
There are NO known §19 gaps left: every target is a hard-fail assertion and
any new gap fails the suite.

Usage:
  python -m pytest tests/test_clr_per_token_regression.py -v
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import text as _text


# Each case is (sentence, [(sentence_id, token_index, surface, expected), ...]).
# Expected = space-joined canonical phone tokens. Only the words whose phones
# matter are listed; the walker still runs the FULL sentence so every occurrence
# sees its real prev/nxt context through the public pipeline.
# 2026-09-03: the former §19 gaps are now plain hard targets (is_gap=False) —
# closed by the wider clause-window CLR (§26): सुन=suna via the mid-polite
# clause-subject construction, बालेन=ba:lena via the बत्ति object fix
# (long a: per native ruling 2026-09-03), तिर=tir via the चला-operative rule.
CASES = [
    ("तिमी सुनको आवाज सुन", [
        (0, 0, "तिमी", "t i m i", False),
        (0, 1, "सुनको", "s u n k o", False),
        (0, 2, "आवाज", "a: w a: j", False),
        (0, 3, "सुन", "s u n a", False),
    ]),
    ("त सुनको आवाज सुन", [
        (0, 0, "त", "t a", False),
        (0, 1, "सुनको", "s u n k o", False),
        (0, 2, "आवाज", "a: w a: j", False),
        (0, 3, "सुन", "s u n", False),    # intimate verb DELETE — PASSING
    ]),
    ("बालेनले बत्ति बालेन", [
        (0, 0, "बालेनले", "b a: l e n l e", False),
        (0, 1, "बत्ति", "b a t t i", False),
        (0, 2, "बालेन", "b a: l e n a", False),
    ]),
    ("मैले घरतिर तिर चलाए तर रमेशले तर खाएन", [
        (0, 0, "मैले", "m ai l e", False),
        (0, 1, "घरतिर", "gh a r t i r a", False),  # घर+postposition तिर
        (0, 2, "तिर", "t i r", False),      # verbal (paid), तिर्नु
        (0, 3, "चलाए", "c a l a: y e", False),
        (0, 4, "तर", "t a r a", False),    # conjunction
        (0, 5, "रमेशले", "r a m e s l e", False),
        (0, 6, "तर", "t a r", False),      # noun (lentil dish)
        (0, 7, "खाएन", "kh a: y e n a", False),
    ]),
]


def _walk(sent):
    """Run the FULL sentence through the single public pipeline and return an
    ordered list of (sentence_id, token_index, surface, phones) occurrence
    records — one per word token, preserving every repeated spelling."""
    records = []
    for r in _text.phonemize_text(sent):
        records.append((r["sentence_id"], r["token_index"], r["text"], r["phones"]))
    return records


def test_per_token_clr_resolution():
    fails = []
    for sent, expected in CASES:
        got = _walk(sent)
        got_map = {(sid, idx): (surf, phones)
                   for sid, idx, surf, phones in got}
        # Every EXPECTED occurrence must exist and match. Known §19 gaps are
        # tracked separately (test_known_clr_gap) and excluded here.
        for sid, idx, surf, want, is_gap in expected:
            if is_gap:
                continue
            key = (sid, idx)
            if key not in got_map:
                fails.append("%s: occurrence %s (%s) not produced" % (sent, key, surf))
                continue
            gsurf, gphones = got_map[key]
            if gsurf != surf:
                fails.append("%s: occurrence %s surface mismatch: got %s, expected %s"
                             % (sent, key, gsurf, surf))
            elif gphones != want:
                fails.append("%s: %s[%s] got %s, native target %s"
                             % (sent, surf, key, gphones, want))
    assert not fails, ("Per-token CLR regression failures:\n  "
                       + "\n  ".join(fails))


def test_per_token_preserves_both_repeated_occurrences():
    """The §19 sentence with TWO तर occurrences must preserve BOTH independently:
    a dict[word] model would silently overwrite one of them."""
    records = _walk("मैले घरतिर तिर चलाए तर रमेशले तर खाएन")
    tars = [r for r in records if r[2] == "तर"]
    assert len(tars) == 2, "expected exactly 2 तर occurrences, got %d" % len(tars)
    assert tars[0][3] == "t a r a", "first तर (conjunction) -> tara, got %s" % tars[0][3]
    assert tars[1][3] == "t a r", "second तर (noun) -> tar, got %s" % tars[1][3]


def test_sentence_boundary_prevents_context_leak():
    """§4: sentence boundaries (। . ! ?) must stop CLR context from crossing.
    'तिमी। गर' is two sentences: गर must NOT see तिमी as prev context."""
    records = _walk("तिमी। गर")
    assert len(records) == 2
    assert records[0][2] == "तिमी" and records[0][0] == 0
    assert records[1][2] == "गर" and records[1][0] == 1, \
        "गर must be in a NEW sentence (no prev context from तिमी)"
    assert records[1][3] == "g a r a", "bare गर (no तिमी context) -> gara"


# ---------------------------------------------------------------------------
# Wider clause-window CLR (§26) — permanent construction regressions.
# Added 2026-09-03 when the 3 §19 gaps were closed. These pin the NARROW
# conditions so future rule growth cannot silently broaden them.
# ---------------------------------------------------------------------------

def test_midpol_subject_construction_scope():
    """The mid-polite imperative construction fires ONLY with a same-clause
    mid-register subject and a clause-final bare stem. Every broadening
    must fail here:
      * intimate subject त/तँ in the clause -> noun default (sun);
      * a finite verb between subject and stem -> the stem is an object
        noun (sun);
      * connector तर closes the clause: the subject of the NEXT clause
        (तिमी) must not license a stem after the connector;
      * no subject in the clause at all -> noun default.
    """
    from nspc.core import text as _t
    def _phones(sent, idx):
        return _t.phonemize_text(sent)[idx]["phones"]
    # mid-polite subject + clause-final stem -> RETAIN (suna)
    assert _phones("तिमी सुनको आवाज सुन", 3) == "s u n a"
    # intimate subject -> DELETE (sun)
    assert _phones("त सुनको आवाज सुन", 3) == "s u n"
    # finite verb in the clause -> object noun (sun)
    assert _phones("तिमी सुन किनिस्", 1) == "s u n"
    # connector closes the clause: तिमी before तर cannot license सुन after
    assert _phones("तिमीले तर खायो र सुन", 4) == "s u n"
    # no subject -> noun default
    assert _phones("सुन", 0) == "s u n"


def test_tir_verbal_rule_scope():
    """The verbal तिर rule fires ONLY directly before a चला-operative
    verb. Postposition readings (the corpus default) must be untouched."""
    from nspc.core import text as _t
    def _phones(sent, idx):
        return _t.phonemize_text(sent)[idx]["phones"]
    # §19 sentence: bare तिर before चलाए -> verbal tir (halanta)
    assert _phones("मैले घरतिर तिर चलाए", 2) == "t i r"
    # postposition default: time-approximation construction (corpus)
    assert _phones("साँझ ६ बजे तिर आयो", 3) == "t i r a"


def test_balen_verbal_long_a():
    """Native ruling 2026-09-03: the verbal बालेन (negative past of बाल्नु,
    बत्ति object) keeps the long a: — b a: l e n a — parallel to खाएन
    (kh a: y e n a). Both lamp-spellings बत्ती and बत्ति license the verb."""
    from nspc.core import text as _t
    def _phones(sent, idx):
        return _t.phonemize_text(sent)[idx]["phones"]
    assert _phones("बालेनले बत्ति बालेन", 2) == "b a: l e n a"
    assert _phones("बत्ती बालेन", 1) == "b a: l e n a"
    # name default: title + name stays the proper noun (ba:len)
    assert _phones("मेयर बालेन", 1) == "b a: l e n"


def test_pronoun_verb_rule_halanta_omitted():
    """§20 permanent principle: तँ/त (colloquial, halanta omitted) -> DELETE;
    तिमी/तपाईं -> RETAIN. Bare default preserved. Both spellings must work."""
    from nspc.core import lexicon as _lex
    lx = _lex.default()
    cases = [
        # (prev, target, expected)
        ("तँ", "गर", "gar"),
        ("त", "गर", "gar"),
        ("तिमी", "गर", "gara"),
        ("तपाईं", "गर", "gara"),
        ("तँ", "सुन", "sun"),
        ("त", "सुन", "sun"),
        ("तिमी", "सुन", "suna"),
        ("तँ", "भन", "bhan"),
        ("तिमी", "भन", "bhana"),
        ("तँ", "हेर", "her"),
        ("तिमी", "हेर", "hera"),
        ("तँ", "रोक", "rok"),
        ("तिमी", "रोक", "roka"),
        ("तँ", "पढ", "paDh"),
        ("तिमी", "पढ", "paDha"),
    ]
    fails = []
    for prev, word, want in cases:
        got = "".join(lx.process(word, prev=prev, nxt=None)[0])
        if got != want:
            fails.append("%s %s: got %s, want %s" % (prev, word, got, want))
    assert not fails, "Pronoun-verb rule failures (halanta-omitted):\n  " + "\n  ".join(fails)
