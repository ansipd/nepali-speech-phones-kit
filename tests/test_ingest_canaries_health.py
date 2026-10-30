# -*- coding: utf-8 -*-
"""tests/test_ingest_canaries_health.py — the canaries must stay nonces.

Owner ruling 2026-10-01 (FR-2026-10-01-01). The ingest wiring tests depend on
`tests/_ingest_canaries.py` holding words the pipeline can never ingest. That is
a property, so it gets a guard.

**Why this test matters more than it looks.** The old fixtures failed silently:
the harvest pinned `स्मार्टबोर्ड` and four wiring tests broke with messages
(`skipped (in lexicon)`, `appended (new) == 0`) that pointed at the *trap*
rather than at the fixture. `कमेण्ट` was the same landmine, unfired. This test
converts that failure mode into one loud, correctly-attributed failure.

If this test fails, a canary has been compromised. The fix is one line: rotate
it in `tests/_ingest_canaries.py` to one of the verified `ALTERNATES`, then
re-run this file.
"""
import importlib.util
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import _ingest_canaries as CANARY                                 # noqa: E402
from tools import ingest_filters as F                             # noqa: E402
from nspc.core.text import phonemize_text                         # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")


def _load(name, relpath):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(ROOT, relpath))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ARL = _load("_arl_canary", os.path.join("tools", "auto_resolve_loans.py"))


def ph(w):
    return phonemize_text(w)[0]["phones"].split()


def _words(path, col=0):
    out = set()
    if not os.path.exists(path):
        return out
    with io.open(path, encoding="utf-8-sig") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) > col and p[col].strip():
                out.add(p[col].strip())
    return out


def _corpus_words():
    path = ARL.CORPUS
    out = set()
    if not os.path.exists(path):
        return out
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            t = ln.strip()
            if t:
                out.add(t)
    return out


def _fail(w, why, alternates):
    raise AssertionError(
        "INGEST CANARY COMPROMISED: %s\n"
        "  canary   : %s\n"
        "  FIX      : rotate it in tests/_ingest_canaries.py to one of\n"
        "             ALTERNATES = %s\n"
        "             then re-run tests/test_ingest_canaries_health.py.\n"
        "  CONTEXT  : FR-2026-10-01-01 — the nightly harvest must never be able\n"
        "             to disarm the guard it is checked by."
        % (why, w, alternates))


# --- 1. the canaries must be absent everywhere the pipeline reads -----------

def test_canaries_are_not_in_the_lexicon():
    lex = _words(LEX, 0)
    for w in (CANARY.NONCE, CANARY.NONCE_T4):
        if w in lex:
            _fail(w, "it is now IN the lexicon — a harvest pinned it.",
                  CANARY.ALTERNATES if w == CANARY.NONCE else CANARY.ALTERNATES_T4)


def test_canaries_are_not_in_gold():
    gold = _words(GOLD, 1)
    for w in (CANARY.NONCE, CANARY.NONCE_T4):
        if w in gold:
            _fail(w, "it is now IN Gold.", CANARY.ALTERNATES)


def test_canaries_are_not_in_the_corpus():
    """Absent from the corpus == cannot be flagged == cannot be harvested."""
    words = _corpus_words()
    if not words:
        return                                    # corpus is a rolling overwrite
    for w in (CANARY.NONCE, CANARY.NONCE_T4):
        if w in words:
            _fail(w, "it now APPEARS in the corpus — rotate it before it is "
                     "ingested.", CANARY.ALTERNATES)


# --- 2. the canaries must still pass every gate the real resolvers apply ----

def test_canaries_pass_the_loan_signature_gate():
    for w in (CANARY.NONCE, CANARY.NONCE_T4):
        if not ARL.is_loan(w):
            _fail(w, "is_loan() now rejects it, so auto_resolve_loans.py would "
                     "hold it before the trap runs.", CANARY.ALTERNATES)


def test_canaries_pass_the_typo_and_sequence_guards():
    vocab = _words(GOLD, 1) | _words(LEX, 0)
    for w in (CANARY.NONCE, CANARY.NONCE_T4):
        if F.invalid_sequence(w):
            _fail(w, "the sequence sanitizer now rejects it.", CANARY.ALTERNATES)
        hit = F.typo_suspect(w, vocab)
        if hit:
            _fail(w, "the typo guard now flags it as a typo of %r." % (hit[0],),
                  CANARY.ALTERNATES)


def test_canaries_are_not_tokenizer_artifacts_or_fragments():
    vocab = _words(GOLD, 1) | _words(LEX, 0)
    srt = sorted(_corpus_words())
    for w in (CANARY.NONCE, CANARY.NONCE_T4):
        cls, why = ARL.artifact_class(w)
        if cls == "HARD":
            _fail(w, "artifact_class() now calls it a HARD artifact (%s)." % why,
                  CANARY.ALTERNATES)
        frag = ARL.corpus_fragment(w, srt, vocab)
        if frag:
            _fail(w, "it is now a tokenizer fragment of %r." % frag,
                  CANARY.ALTERNATES)


# --- 3. both halves stay in the inventory and the traps must fire -----------

def test_both_halves_are_still_loan_morphemes():
    morph = F.loan_morphemes()
    missing = [h for h in (CANARY.HOST, CANARY.GUEST) if h not in morph]
    if not missing:
        return
    _fail(CANARY.NONCE,
          "half/halves %s fell out of loan_morphemes(), so trap 1 can no "
          "longer split the canary." % missing, CANARY.ALTERNATES)


def test_trap1_fires_on_the_engines_own_reading():
    """The trap premise: ph(word) == ph(host) + ["a"] + ph(guest)."""
    r = F.compound_split(CANARY.NONCE, ph(CANARY.NONCE), ph,
                         F.loan_morphemes(),
                         native=_words(GOLD, 1) - F.core_morphemes())
    if not r:
        _fail(CANARY.NONCE,
              "compound_split() no longer fires on the engine's reading of the "
              "canary — the wiring tests would fail for a trap reason, which is "
              "exactly the confusion this canary exists to prevent.",
              CANARY.ALTERNATES)
    assert (r[0], r[1]) == (CANARY.HOST, CANARY.GUEST), r


def test_trap4_fires_on_the_canary():
    """Trap 4 must still fold ण्ट -> /n T/ in the canary's reading."""
    got = F.translit_fix(CANARY.NONCE_T4, ph(CANARY.NONCE_T4))
    if not got:
        _fail(CANARY.NONCE_T4,
              "translit_fix() no longer fires on the trap-4 canary — "
              "test_translit_target_is_rewritten would silently stop testing "
              "anything.", CANARY.ALTERNATES_T4)
    assert " ".join(got) == CANARY.corrected_t4_reading(), got


def test_naive_and_corrected_readings_differ():
    """If they were equal the traps would be no-ops and the tests vacuous."""
    assert CANARY.naive_reading() != CANARY.corrected_reading()
    assert CANARY.naive_reading() == " ".join(ph(CANARY.NONCE))
    assert CANARY.naive_t4_reading() != CANARY.corrected_t4_reading()
    assert CANARY.naive_t4_reading() == " ".join(ph(CANARY.NONCE_T4))


def test_trap1_fires_on_the_supplied_naive_reading():
    r = F.compound_split(CANARY.NONCE, CANARY.naive_reading().split(), ph,
                         F.loan_morphemes(),
                         native=_words(GOLD, 1) - F.core_morphemes())
    assert r is not None
    assert " ".join(r[2]) == CANARY.corrected_reading()


# --- 3b. the ECHO canary: a nonce that must NOT be rewritable ---------------

def test_echo_canary_is_a_nonce():
    """Absent from the lexicon, Gold and the corpus == cannot be harvested."""
    lex = _words(LEX, 0)
    gold = _words(GOLD, 1)
    corpus = _corpus_words()
    for w in (CANARY.ECHO_NONCE,) + CANARY.ALTERNATES_ECHO:
        assert w not in lex, w
        assert w not in gold, w
        assert not corpus or w not in corpus, w


def test_echo_canary_is_not_rewritten_by_any_trap():
    """The ECHO precondition: the final reading must equal the rule path.

    If a trap fired, the target would differ from the rule path and the skip
    would (correctly) NOT fire — the test would then pass for the wrong reason.
    """
    native = _words(GOLD, 1) - F.core_morphemes()
    morph = F.loan_morphemes()
    for w in (CANARY.ECHO_NONCE,) + CANARY.ALTERNATES_ECHO:
        assert F.compound_split(w, ph(w), ph, morph, native=native) is None, \
            "%s now fires trap 1, so it is no longer an ECHO" % w
        assert F.translit_fix(w, ph(w)) is None, \
            "%s now fires trap 4, so it is no longer an ECHO" % w


# --- 3c. the trap-5 canary PAIR: the dental twin + its retroflex spelling ---

def test_trap5_canary_pair_is_a_nonce():
    """Absent from the lexicon, Gold and the corpus == cannot be harvested."""
    lex = _words(LEX, 0)
    gold = _words(GOLD, 1)
    corpus = _corpus_words()
    for pair in ((CANARY.T5_DENTAL, CANARY.T5_RETRO),) + CANARY.ALTERNATES_T5:
        for w in pair:
            assert w not in lex, w
            assert w not in gold, w
            assert not corpus or w not in corpus, w


def test_trap5_pair_is_a_true_nt_minimal_pair():
    """The two spellings must differ by EXACTLY न -> ण in the न्ट/ण्ट slot."""
    for pair in ((CANARY.T5_DENTAL, CANARY.T5_RETRO),) + CANARY.ALTERNATES_T5:
        dental, retro = pair
        assert F.dental_twin(retro) == dental, pair
        assert F.dental_twin(dental) is None, pair


def test_trap5_fires_on_the_canary_pair():
    """Trap 5 must still skip the retroflex spelling when its twin is pinned."""
    pinned = {CANARY.T5_DENTAL: CANARY.t5_twin_reading()}
    got = F.retroflex_nt_duplicate(CANARY.T5_RETRO, pinned)
    if not got:
        _fail(CANARY.T5_RETRO,
              "retroflex_nt_duplicate() no longer fires on the trap-5 canary — "
              "test_retroflex_nt_duplicate_target_is_skipped_not_appended would "
              "silently stop testing anything.", CANARY.ALTERNATES_T5)
    assert got == CANARY.T5_DENTAL
    # the dental spelling is never its own duplicate
    assert F.retroflex_nt_duplicate(CANARY.T5_DENTAL, pinned) is None


# --- 3d. the trap-7 canary PAIR: a nonce root + a contradicting derivation ---

def test_trap7_canary_pair_is_a_nonce():
    """Absent from the lexicon, Gold and the corpus == cannot be harvested."""
    lex = _words(LEX, 0)
    gold = _words(GOLD, 1)
    corpus = _corpus_words()
    for w in (CANARY.T7_ROOT, CANARY.T7_DERIVED):
        assert w not in lex, w
        assert w not in gold, w
        assert not corpus or w not in corpus, w


def test_trap7_canary_clears_every_pre_trap_gate():
    """The wiring test drives the REAL resolver, so the canary must survive
    every guard that runs BEFORE trap 7 -- otherwise the test would fail for a
    reason that has nothing to do with the trap it guards."""
    vocab = _words(GOLD, 1) | _words(LEX, 0)
    w = CANARY.T7_DERIVED
    assert F.invalid_sequence(w) is None, "trap 3 now rejects the canary"
    assert F.doubled_artifact(w) is None, "trap 6 now rejects the canary"
    assert F.typo_suspect(w, vocab) is None, "trap 2 now rejects the canary"
    assert F.retroflex_nt_duplicate(w, {}) is None, "trap 5 now skips the canary"


def test_trap7_canary_readings_have_the_required_shape():
    """The fixture premise: the derived reading STARTS WITH the root reading
    (so the agreeing case inherits), and the contradicting reading drops
    exactly one root token. If either stops holding the test goes vacuous."""
    r = CANARY.t7_root_reading().split()
    assert CANARY.t7_agreeing_reading().split()[:len(r)] == r
    c = CANARY.t7_contradicting_reading().split()
    assert len(c) == len(CANARY.t7_agreeing_reading().split()) - 1
    assert c[:len(r)] != r


def test_trap7_fires_on_the_canary_pair():
    """Trap 7 must still fire on the contradiction and stay silent on the
    inheritance -- a predicate that fires on both (or neither) is useless."""
    roots = {CANARY.T7_ROOT: CANARY.t7_root_reading()}
    got = F.stem_schwa_contradiction(
        CANARY.T7_DERIVED, CANARY.t7_contradicting_reading(), roots)
    if not got:
        _fail(CANARY.T7_DERIVED,
              "stem_schwa_contradiction() no longer fires on the trap-7 canary "
              "-- test_trap7_discards_a_stem_schwa_contradiction would silently "
              "stop testing anything.", (CANARY.T7_ROOT,))
    assert got[0] == CANARY.T7_ROOT
    assert F.stem_schwa_contradiction(
        CANARY.T7_DERIVED, CANARY.t7_agreeing_reading(), roots) is None


def test_trap7_tatsama_fixture_is_not_vacuous():
    """The tatsama path compares the ENGINE's reading against the pinned host,
    so its fixture pins a host reading the engine does NOT produce. Guard that:
    if the fixture reading ever equals the engine's own derivation prefix, the
    wiring test would pass without trap 7 doing anything."""
    host = CANARY.t7_host_with_retained_schwa().split()
    derived = CANARY.t7_agreeing_reading().split()
    assert len(host) <= len(derived)
    assert host != derived[:len(host)], \
        "the tatsama fixture reading is now what the engine already produces"
    assert F.stem_schwa_contradiction(
        CANARY.T7_DERIVED, derived,
        {CANARY.T7_ROOT: CANARY.t7_host_with_retained_schwa()}) is not None
    assert F.stem_schwa_contradiction(
        CANARY.T7_DERIVED, derived,
        {CANARY.T7_ROOT: CANARY.t7_root_reading()}) is None


# --- 4. every rotation target must itself satisfy the invariant ------------

def test_alternates_are_also_clean():
    lex = _words(LEX, 0)
    gold = _words(GOLD, 1)
    corpus = _corpus_words()
    morph = F.loan_morphemes()
    native = gold - F.core_morphemes()
    for w in CANARY.ALTERNATES:
        assert w not in lex, w
        assert w not in gold, w
        assert not corpus or w not in corpus, w
        assert F.compound_split(w, ph(w), ph, morph, native=native) is not None, \
            "alternate %s does not fire trap 1" % w
    for w in CANARY.ALTERNATES_T4:
        assert w not in lex, w
        assert w not in gold, w
        assert not corpus or w not in corpus, w
        assert F.translit_fix(w, ph(w)) is not None, \
            "alternate %s does not fire trap 4" % w
    for pair in CANARY.ALTERNATES_T5:
        dental, retro = pair
        assert dental not in lex and retro not in lex, pair
        assert dental not in gold and retro not in gold, pair
        assert not corpus or (dental not in corpus and retro not in corpus), pair
        assert F.retroflex_nt_duplicate(retro, {dental: "x y"}) == dental, pair
