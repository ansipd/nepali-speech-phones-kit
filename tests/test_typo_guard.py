# -*- coding: utf-8 -*-
"""Typo guard: a phonemizer must not be asked to accommodate a misspelling.

Owner directive 2026-09-28. The autonomous OOV pipeline appended `कर्यकारी`
(Gold already held `कार्यकारी`), and that typo was then cited as the
counterexample that got the medial-schwa rule declared impossible in
`audit/failed_rules.md` FR-2026-09-28-01. A typo must never enter the registry,
and must never be usable as evidence against a rule.

Two layers are tested:
  * `typo_guard.typo_of`      -- the orthographic criterion
  * `apply_oov_attemptB.main` -- the WIRING (driven for real, in --dry-run)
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

from tools import typo_guard as tg                        # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _load_ingest_module():
    spec = importlib.util.spec_from_file_location(
        "_apply_oov_attemptB_typo", os.path.join(ROOT, "tools",
                                                 "apply_oov_attemptB.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------
# 1. the criterion fires on the real case
# --------------------------------------------------------------------------

def test_karyakari_typo_is_detected():
    """The worked case: the dropped medial `ा` in कर्यकारी."""
    assert tg.typo_of("कर्यकारी") == "कार्यकारी"


@pytest.mark.parametrize("typo,gold", [
    ("सहेज", "सहज"),          # dropped medial े
    ("कर्ड", "कार्ड"),        # dropped medial ा
    ("सन्स", "सेन्स"),        # dropped medial े
    ("कालेज", "कलेज"),        # inserted medial ा
])
def test_other_real_typos_are_detected(typo, gold):
    assert tg.typo_of(typo) == gold


# --------------------------------------------------------------------------
# 2. legitimate minimal pairs are NOT flagged  (the precision guard)
# --------------------------------------------------------------------------

@pytest.mark.parametrize("a,b", [
    ("वा", "वश"),             # 'or' vs 'control' -- substitution
    ("द्वारा", "द्वार"),      # FINAL matra added: instrumental morphology
    ("सवार", "सवारी"),        # FINAL matra dropped: morphology
    ("जवान", "जवानी"),        # FINAL matra dropped: morphology
    ("वेट", "वाट"),           # weight vs watt -- both valid loans
    ("लिस्ट", "लस्ट"),        # list vs lust
    ("बर्ड", "बोर्ड"),        # bird vs board
])
def test_minimal_pairs_are_not_typos(a, b):
    """A one-matra difference is NOT sufficient: Nepali has real minimal pairs.
    Only a MEDIAL edit counts, and only where the result is unattested."""
    gold = tg.load_gold()
    if a in gold or b in gold:
        return                    # in-Gold words are never candidates anyway
    assert tg.typo_of(a) != b, "%r must not be called a typo of %r" % (a, b)


def test_a_word_in_gold_is_never_a_typo():
    """`c not in GOLD` is the guard that keeps real words safe."""
    assert tg.typo_of("कार्यकारी") is None      # it IS the Gold word
    assert tg.typo_of("काठमाडौँ") is None


def test_policy_layer_exempts_loans_and_va_rows():
    """Loans have unstable orthography and the व set is owner-ruled, so a
    medial-matra difference there is not corruption."""
    assert tg.typo_of("लिस्ट") is not None                    # orthographic hit
    assert tg.typo_of_policy("लिस्ट", "LOANWORD_PRONUNCIATION") is None
    assert tg.typo_of_policy("स्वगत", "VA_EXCEPTION") is None
    assert tg.typo_of_policy("कर्यकारी", "LEXICAL_PRONUNCIATION") == "कार्यकारी"


# --------------------------------------------------------------------------
# 3. THE WIRING: the real intake must refuse and route the typo
# --------------------------------------------------------------------------

def _run_dry(targets_path, batch):
    ap = _load_ingest_module()
    argv = sys.argv
    sys.argv = ["apply_oov_attemptB.py", "--targets", targets_path,
                "--batch", batch, "--dry-run"]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            ap.main()
    finally:
        sys.argv = argv
    return buf.getvalue()


def _count(out, label):
    m = re.search(r"%s\s*:\s*(\d+)" % re.escape(label), out)
    assert m, "could not find %r in tool output:\n%s" % (label, out)
    return int(m.group(1))


def _synthetic_typo():
    """A Gold word with one MEDIAL matra dropped.

    Synthesised rather than hard-coded because the guard fires only on the
    APPEND branch: an existing row hits `if w in seen: continue` first, so a
    word already in the registry would never reach the guard. (That is correct
    forward-only behaviour -- and it is why the real कर्यकारी fixture failed
    here before the purge.)
    """
    gold = tg.load_gold()
    lx_words = set()
    with io.open(LEX, encoding="utf-8-sig") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 9 and p[0].strip():
                lx_words.add(p[0].strip())
    for g in sorted(gold):
        for i in range(len(g) - 1):                 # medial only
            if g[i] in tg.MATRAS:
                c = g[:i] + g[i + 1:]
                if c and c not in gold and c not in lx_words \
                        and tg.typo_of(c) == g:
                    return c, g
    raise AssertionError("could not synthesise a typo fixture")


def test_intake_refuses_a_typo_candidate(tmp_path):
    """Drives the REAL main(): a typo must be rejected and NOT appended."""
    typo, gold = _synthetic_typo()
    tp = str(tmp_path / "typo_targets.tsv")
    with io.open(tp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\ttarget\n")
        fh.write("%s\ta b a\n" % typo)

    out = _run_dry(tp, "test_typo_wiring")
    assert _count(out, "typo-rejected") == 1, (
        "the intake did not reject %r:\n%s" % (typo, out))
    assert _count(out, "appended (new)") == 0, (
        "the typo %r was APPENDED -- the guard is not wired into intake:\n%s"
        % (typo, out))
    assert gold in out, "the Gold word it collides with was not reported"


def test_intake_dry_run_does_not_write_discards(tmp_path):
    """--dry-run must remain side-effect free, including the discard log."""
    typo, _g = _synthetic_typo()
    disc = os.path.join(ROOT, "audit", "zt_discards.tsv")
    before = os.path.getsize(disc) if os.path.exists(disc) else 0
    tp = str(tmp_path / "typo_targets2.tsv")
    with io.open(tp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("word\ttarget\n")
        fh.write("%s\ta b a\n" % typo)
    _run_dry(tp, "test_typo_wiring_dry")
    after = os.path.getsize(disc) if os.path.exists(disc) else 0
    assert after == before, "dry-run wrote to zt_discards.tsv"


def test_lexicon_holds_no_unexempted_typo_rows():
    """Registry invariant: after the purge, no non-exempt row is a Gold typo."""
    gold = tg.load_gold()
    buckets = tg._buckets(gold)
    bad = []
    with io.open(LEX, encoding="utf-8-sig") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) < 9 or not p[0].strip():
                continue
            if tg.typo_of_policy(p[0].strip(), p[3].strip(),
                                 gold=gold, buckets=buckets):
                bad.append(p[0].strip())
    assert not bad, (
        "%d non-exempt Gold-typo row(s) still in the registry: %s"
        % (len(bad), bad[:10]))
