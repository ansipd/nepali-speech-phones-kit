# -*- coding: utf-8 -*-
"""WIRING test for the forward-only ECHO-skip in the LOANS resolver.

WHY THIS EXISTS
---------------
`tests/test_echo_skip_wiring.py` proves the skip is wired into
`tools/apply_oov_attemptB.py`. The LOANS surface
(`tools/auto_resolve_loans.py`) grew its own copy of the same guard on
2026-09-29:

    if bypassed_reading(_lx, w) == " ".join(tgt):
        echo_skipped.append(w)
        continue

Nothing else exercises it. `tools/auto_resolve_loans.py` has no other test
that calls `main()`, so deleting the guard would leave the whole suite green
while the resolver silently re-ingests the derivable rows the owner just
purged (200 of the 213 loans rows appended on the night of 2026-09-29 were
exactly this class).

THE LOANS-SPECIFIC SUBTLETY
---------------------------
For a genuinely NEW candidate (`w in lex` was already skipped), the bypass
pops nothing and the rule path *is* the engine default, so

    bypassed_reading(lx, w) == " ".join(base)      ALWAYS

`tgt`, however, is `base` **plus the loan व->w glide** when the glide fires.
The two cases therefore split cleanly:

    no effective व-flip  ->  tgt == base == bypass  ->  ECHO      (skip)
    व-flip fired         ->  tgt != base == bypass  ->  OVERRIDE  (append)

So this file asserts BOTH directions: a no-व loan must be skipped, and a
व-glide loan (whose /w/ knowledge is real and load-bearing) must still reach
the append list. The second half is what stops a future "tighten the guard"
change from silently swallowing the glide rows.

This drives the REAL `main()` in `--dry-run` (returns before the write at
`auto_resolve_loans.py:567-571`), so the lexicon is never touched.
"""
import contextlib
import importlib.util
import io
import os
import re
import sys

import pytest

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from nspc.core import lexicon as _lex                      # noqa: E402
from nspc.core.normalize import canonicalize               # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
CORPUS = os.path.join(ROOT, "audit", "corpus_latest.txt")

# Inert, non-native tails glued onto a loan stem so the probe is absent from
# both the lexicon and the corpus. They carry no morpheme meaning; their only
# job is to make the word new. Kept deliberately non-word so a future crawl
# cannot accidentally ingest the probe.
_INERT_TAILS = ("क्वा", "त्थ", "ज्या")


def _load_ingest_module():
    spec = importlib.util.spec_from_file_location(
        "_auto_resolve_loans", os.path.join(ROOT, "tools",
                                            "auto_resolve_loans.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _read_word_col(path, col):
    out = set()
    with io.open(path, encoding="utf-8-sig", errors="ignore") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) > col:
                out.add(p[col])
    return out


def _load_corpus():
    out = set()
    if os.path.exists(CORPUS):
        with io.open(CORPUS, encoding="utf-8", errors="ignore") as fh:
            for ln in fh:
                t = ln.strip()
                if t:
                    out.add(t)
    return out


def _probe_words():
    """(echo_word, override_word) -- each a valid, absent, canonical loan.

    Generated from the module's OWN loan-stem table so the probe tracks the
    classifier. Classification uses the module's own predicate (that is the
    point: we assert main() *consults* it), but each probe's ECHO-ness is also
    re-derived independently from the raw rule path in the test body.
    """
    arl = _load_ingest_module()
    lx = _lex.default()
    lex = _read_word_col(LEX, 0)
    gold = _read_word_col(GOLD, 1)
    pins = arl.test_pins()
    curated = gold | lex
    srt = sorted(_load_corpus())

    echo, override = None, None
    for stem in arl._nz.LOAN_STEM_SIGNATURES:
        for tail in _INERT_TAILS:
            w = canonicalize(stem + tail)
            if not w or canonicalize(w) != w:
                continue
            if w in lex or w in gold or w in pins:
                continue
            if not arl.is_loan(w):
                continue
            if arl.corpus_fragment(w, srt, curated):
                continue
            base = arl.phones(w)
            tgt, idx = (base, [])
            if arl.VA in w:
                tgt, idx = arl.apply_w_flip(w, base)
                if idx and (arl.has_native_conjunct(w)
                            or arl.va_tail_is_native(w, curated)):
                    continue                     # would be HELD, not resolved
            bypass = arl.bypassed_reading(lx, w)
            if bypass is None:
                continue
            if bypass == " ".join(tgt):
                echo = echo or w
            else:
                override = override or w
        if echo and override:
            break
    return arl, lx, echo, override


@pytest.fixture(scope="module")
def probe_words():
    arl, lx, echo, override = _probe_words()
    assert echo, ("could not synthesise an absent ECHO loan probe; the loan "
                  "stem table or the lexicon may have shifted")
    assert override, ("could not synthesise an absent व-glide OVERRIDE loan "
                      "probe; the loan stem table or the lexicon may have "
                      "shifted")
    return arl, lx, echo, override


def _run_dry(queue_path, batch):
    """Drive the real main() with --dry-run; return its stdout."""
    arl = _load_ingest_module()
    argv = sys.argv
    sys.argv = ["auto_resolve_loans.py", "--queue", queue_path,
                "--batch", batch, "--dry-run"]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            arl.main()
    finally:
        sys.argv = argv
    return buf.getvalue()


def _count(out, label):
    m = re.search(r"%s\s*:\s*(\d+)" % re.escape(label), out)
    assert m, "could not find %r in tool output:\n%s" % (label, out)
    return int(m.group(1))


def _write_queue(path, words):
    """A minimal valid queue: header + one row per word.

    Column layout matches `load_queue`: Word / Generated_Phones /
    Flag_Reason_Category / Suggested_Fix. Only col 0 is consulted.
    """
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tGenerated_Phones\tFlag_Reason_Category\t"
                 "Suggested_Fix_or_Target_Phones\n")
        for w in words:
            fh.write("%s\t\tForeign_Loanword_Mishandling\t-\n" % w)


def test_echo_candidate_is_actually_not_appended(probe_words, tmp_path):
    """The REAL append loop must refuse a loan whose resolved reading equals
    its rule-path reading. This is the assertion nothing else makes."""
    arl, lx, echo, _override = probe_words
    # Independent semantic check: a no-flip loan's rule path IS its resolution.
    base = arl.phones(echo)
    assert arl.bypassed_reading(lx, echo) == " ".join(base), (
        "probe %r is not a clean ECHO: bypass != rule path" % echo)

    qp = str(tmp_path / "queue_echo.tsv")
    _write_queue(qp, [echo])
    out = _run_dry(qp, "test_loans_wiring_echo")

    assert _count(out, "echo-skipped") == 1, (
        "ECHO loan %r was NOT skipped by the real append loop:\n%s"
        % (echo, out))
    assert _count(out, "auto-resolved") == 0, (
        "ECHO loan %r was APPENDED -- the guard is not wired in:\n%s"
        % (echo, out))
    assert echo in out, "skipped word not reported: %r" % echo


def test_override_candidate_is_actually_appended(probe_words, tmp_path):
    """And the guard must not swallow the व->w glide: a loan whose glide fired
    has tgt != rule path and must reach the append list."""
    arl, lx, _echo, override = probe_words
    base = arl.phones(override)
    tgt, idx = arl.apply_w_flip(override, base)
    assert idx, "probe %r has no व-flip; not a real OVERRIDE" % override
    assert arl.bypassed_reading(lx, override) == " ".join(base)
    assert " ".join(tgt) != " ".join(base)

    qp = str(tmp_path / "queue_override.tsv")
    _write_queue(qp, [override])
    out = _run_dry(qp, "test_loans_wiring_override")

    assert _count(out, "auto-resolved") == 1, (
        "व-glide OVERRIDE loan %r was NOT appended -- the guard is "
        "over-firing:\n%s" % (override, out))
    assert _count(out, "echo-skipped") == 0, (
        "व-glide OVERRIDE loan %r was wrongly skipped:\n%s" % (override, out))


def test_dry_run_did_not_touch_the_lexicon(probe_words, tmp_path):
    """Guard the guard: the wiring tests must be incapable of writing."""
    before = os.path.getmtime(LEX)
    size_before = os.path.getsize(LEX)
    arl, _lx, echo, _override = probe_words
    qp = str(tmp_path / "queue_noop.tsv")
    _write_queue(qp, [echo])
    _run_dry(qp, "test_loans_wiring_noop")
    assert os.path.getmtime(LEX) == before and os.path.getsize(LEX) == size_before, (
        "dry-run modified the lexicon -- the test is not safe to run")
