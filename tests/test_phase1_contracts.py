# -*- coding: utf-8 -*-
"""
tests/test_phase1_contracts.py
=====================================================================
Phase 1 — CORRECTNESS CONTRACTS (audit/ENGINE_REVIEW_2026-09-14.md §3).

Each test pins one Phase 1 fix so it cannot silently regress.

  1.1  eval_mode threading   every segment() call site in rules.py must
                             forward eval_mode, and a relational word must
                             realize host + tail under ONE mode.
  1.2  cache purity          Lexicon.process() must not mutate `_entries`.
  1.3  loud degradation      a missing resource / broken import must RAISE,
                             never silently yield an empty set or False.
  1.4  bounded diagnostics   ANCHOR_FAILURES must not grow without limit.
  1.5  no stale docstring    no docstring may claim the retired n->N rule.

NOTE on 1.1: the threading gap was behaviour-neutral when it was fixed (0
observable output changes over 4987 words x 3 modes), so a purely behavioural
test cannot detect a regression. The AST guard below is the real detector;
the consistency test is an invariant guard over the relational path.
"""
import ast
import os
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

import pytest

from nspc.core import composition as _comp
from nspc.core import lexicon as _lx
from nspc.core import normalize as _nz
from nspc.core import resources as _res
from nspc.core import rules as _rules

_MODES = ("NORMAL", "NO_GOLD_DERIVED", "RULE_GENERALIZATION")

# Relational words whose HOST carries a mode-sensitive morph stem, so the
# outer call's eval_mode visibly changes the output. (host, tail).
_RELATIONAL_CASES = [
    ("ऐनप्रति", "ऐन", "प्रति"),
    ("इन्डेक्सप्रति", "इन्डेक्स", "प्रति"),
    ("अलपत्रप्रति", "अलपत्र", "प्रति"),
    ("अगष्टप्रति", "अगष्ट", "प्रति"),
    ("ऐननेर", "ऐन", "नेर"),
    ("इन्डेक्सनेर", "इन्डेक्स", "नेर"),
]


def _seg(word, mode="NORMAL"):
    return list(_rules.segment(word, eval_mode=mode)[0])


# ---------------------------------------------------------------------------
# 1.1  eval_mode threading
# ---------------------------------------------------------------------------

def test_every_segment_call_in_rules_forwards_eval_mode():
    """Structural guard: no bare segment() call site inside rules.py may drop
    the evaluation mode.

    The 2026-09-14 review found five such sites (stem-composition x3, the
    relational tail x2). Behaviour happened to be identical at the time, so
    this is the only test that would catch a reintroduction.
    """
    src = pathlib.Path(_rules.__file__).read_text(encoding="utf-8")
    offenders = []
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        # only bare `segment(...)` inside this module
        if not (isinstance(fn, ast.Name) and fn.id == "segment"):
            continue
        if "eval_mode" not in {k.arg for k in node.keywords}:
            offenders.append(node.lineno)
    assert offenders == [], (
        "segment() call sites in rules.py that do not forward eval_mode: "
        "lines %s" % offenders)


@pytest.mark.parametrize("mode", _MODES)
@pytest.mark.parametrize("word,host,tail", _RELATIONAL_CASES)
def test_relational_host_realized_under_the_outer_mode(word, host, tail, mode):
    """The host region of a relational word must equal the host's mode-aware
    COMPOSITION realization under the same mode.

    NOTE: this is deliberately compared against
    composition.relational_host_realization(), not against
    segment(host, mode). A relational host is realized through the
    morph-stem/pipeline path (e.g. ऐन -> `ai n` under NORMAL), which
    legitimately differs from its plain rule realization (`ai n a`). The
    contract under test is that the OUTER call's eval_mode reaches the
    composition layer (rules.py:2908), not that host-in-context equals
    host-standalone.
    """
    host_expected = list(
        _comp.relational_host_realization(host, override=None,
                                          eval_mode=mode)[0])
    composed = _seg(word, mode)
    assert composed[:len(host_expected)] == host_expected, (
        "%s under %s realized its host as %s but the mode-aware composition "
        "of %s is %s" % (word, mode, composed[:len(host_expected)], host,
                         host_expected))


@pytest.mark.parametrize("mode", _MODES)
def test_relational_word_equals_host_composition_plus_tail(mode):
    """Full composition invariant: the whole relational word must equal the
    mode-aware host realization plus the tail realized under the same mode.

    The नेर tail is realized with the engine's explicit C2 retain override
    (rules.py:2922), mirrored here.
    """
    for word, host, tail in _RELATIONAL_CASES:
        host_expected = list(
            _comp.relational_host_realization(host, override=None,
                                              eval_mode=mode)[0])
        if tail == "नेर":
            tail_expected = list(_rules.segment(
                tail, tags=None, override=("C2", True, "pin"),
                eval_mode=mode)[0])
        else:
            tail_expected = list(_rules.segment(
                tail, tags=None, override=None, eval_mode=mode)[0])
        assert _seg(word, mode) == host_expected + tail_expected, (
            "composition of %s under %s is not host+tail consistent"
            % (word, mode))


def test_eval_mode_actually_changes_relational_output():
    """Guard on the guard: if these words stopped being mode-sensitive, the
    consistency tests above would pass vacuously. Pin that they are."""
    sensitive = [w for w, _h, _t in _RELATIONAL_CASES
                 if _seg(w, "NORMAL") != _seg(w, "NO_GOLD_DERIVED")]
    assert sensitive, ("no relational test word is eval_mode-sensitive; the "
                       "consistency tests above are now vacuous")


# ---------------------------------------------------------------------------
# 1.2  Lexicon.process() must not mutate the shared cache
# ---------------------------------------------------------------------------

def test_process_does_not_mutate_entries():
    """process() is a READ path: calling it must leave `_entries` byte-for-byte
    as loaded. (It previously wrote `schwa_ops`/`scoped` onto the entry and
    popped `needs_scoping`, mutating shared state from a read.)"""
    lx = _lx.default()
    scoped_words = [w for w, e in lx._entries.items() if e.get("needs_scoping")]
    assert scoped_words, "no needs_scoping entries; test would be vacuous"

    snapshot = {w: dict(e) for w, e in lx._entries.items()}
    for w in scoped_words:
        lx.process(w)
    changed = [w for w in snapshot if lx._entries.get(w) != snapshot[w]]
    assert changed == [], (
        "process() mutated _entries for %d word(s): %s"
        % (len(changed), changed[:10]))


def test_process_is_idempotent_and_memoizes_off_entry():
    """Two calls must return identical tokens; the compiled ops must live in
    the private memo, not on the entry."""
    lx = _lx.default()
    word = next(w for w, e in lx._entries.items() if e.get("needs_scoping"))
    assert lx.process(word)[0] == lx.process(word)[0]
    assert "schwa_ops" not in lx._entries[word]
    assert "scoped" not in lx._entries[word]
    assert word in lx._scoped_ops, "compiled ops were not memoised"


# ---------------------------------------------------------------------------
# 1.3  silent degradation must become loud
# ---------------------------------------------------------------------------

def test_standalone_vocab_raises_when_resource_missing(monkeypatch):
    """standalone_words.tsv is a REQUIRED packaged resource. A read failure
    must raise (resources.py "Failure policy"), not degrade to an empty set
    which would silently disable the compound-join rule for every word."""
    monkeypatch.setattr(_rules, "_STANDALONE_VOCAB", None)

    def _boom(name, encoding="utf-8"):
        raise FileNotFoundError("simulated missing resource: %s" % name)

    monkeypatch.setattr(_res, "read_text", _boom)
    with pytest.raises(FileNotFoundError):
        _rules._standalone_vocab()


def test_standalone_vocab_loads_normally():
    """The resource must still load when present (the loud path must not be
    a regression on the happy path)."""
    vocab = _rules._standalone_vocab()
    assert isinstance(vocab, set) and len(vocab) > 0


def test_postpos_import_failure_is_not_swallowed(monkeypatch):
    """auto_tag() must not silently continue with post=False when the
    postposition set cannot be resolved - False is indistinguishable from a
    genuine 'not a postposition' and feeds U5 decisions."""
    monkeypatch.delattr(_rules, "_POSTPOS_SET")
    with pytest.raises(ImportError):
        _nz.auto_tag("घरमा")


# ---------------------------------------------------------------------------
# 1.4  bounded diagnostics
# ---------------------------------------------------------------------------

def test_anchor_failures_are_bounded_but_counted(monkeypatch):
    """ANCHOR_FAILURES keeps a bounded sample; ANCHOR_FAILURE_COUNT counts
    every occurrence, so a pathological run cannot grow the list without
    limit and the total is still fully accounted for."""
    monkeypatch.setattr(_lx, "ANCHOR_FAILURES", [])
    monkeypatch.setattr(_lx, "ANCHOR_FAILURE_COUNT", 0)
    n = _lx._ANCHOR_FAILURE_SAMPLE + 150
    for i in range(n):
        _lx.record_anchor_failure("शब्द%d" % i, ["fail"])
    assert len(_lx.ANCHOR_FAILURES) == _lx._ANCHOR_FAILURE_SAMPLE
    assert _lx.ANCHOR_FAILURE_COUNT == n


# ---------------------------------------------------------------------------
# 1.5  no docstring may claim the retired nasal-place rule
# ---------------------------------------------------------------------------

def test_no_docstring_claims_retroflex_nasal_neutralization():
    """The n->N neutralization was retired (owner ruling 2026-09-14). No
    module or function docstring may still advertise it."""
    retired = [
        "neutralizes retroflex nasals",
        "neutralizes retroflex",
    ]
    for mod in (_lx, _rules, _nz):
        src = pathlib.Path(mod.__file__).read_text(encoding="utf-8")
        for phrase in retired:
            assert phrase not in src, (
                "%s still advertises the retired rule: %r"
                % (mod.__name__, phrase))


def test_process_docstring_states_the_nasal_ruling():
    """Positive pin: the process() docstring must record that ण stays /N/."""
    doc = _lx.Lexicon.process.__doc__ or ""
    assert "retroflex" in doc.lower()
    assert "N" in doc and "n" in doc
