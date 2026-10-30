# -*- coding: utf-8 -*-
"""Step 1a invariant seal (owner directive 2026-09-28).

THE HOLE
--------
`artifact_reason()` tested the **raw** token and never called `canonicalize()`.
Rule 3 ("two consecutive matras") therefore matched `ा`+`ै` literally, while the
engine's own canonical form of that pair is the single matra `ौ`. The filter was
correct only because of an **upstream** invariant -- `scrape_corpus.py:307`
folds every token before writing the corpus. Nothing guarded that invariant, so
any ingest path that wrote unfolded tokens would have silently resumed
discarding legitimate words: measured on the pre-fold deep crawl, that is
**136 false positives**, all from rule 3 (787 -> 651).

THE SEAL
--------
`artifact_reason()` now canonicalises before evaluating any rule, and
`sanitize_word()` canonicalises so the queue holds canonical words regardless of
the producer. These tests fail instantly if either half of that is removed.
"""
import importlib.util
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

CORPUS = os.path.join(ROOT, "audit", "corpus_latest.txt")

# The decomposed legacy encoding of the AU vowel: base consonant + <aa matra>
# + <ai matra> instead of the precomposed <ौ U+094C>.
AA_AI = "\u093e\u0948"
AU = "\u094c"


def _load_zt():
    spec = importlib.util.spec_from_file_location(
        "_zt_generate_seal", os.path.join(ROOT, "tools", "_zt_generate.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------
# 1. the filter tolerates unfolded input  (the seal itself)
# --------------------------------------------------------------------------

def test_filter_does_not_fire_on_unfolded_aa_ai():
    """An unfolded <au> token must NOT be called an artifact.

    Before the seal this returned 'two consecutive matras (impossible)' for
    every one of the 136 tokens. That is the regression this test pins.
    """
    zt = _load_zt()
    for w in ("काठमाडाैँ", "सयाैं", "माैलाउँदो", "राठाैर"):
        assert AA_AI in w, "fixture %r lost its aa+ai sequence" % w
        r = zt.artifact_reason(w)
        assert r is None, (
            "unfolded %r was rejected as an artifact (%s) -- the Step 1a seal "
            "has been removed" % (w, r))


def test_fold_is_a_real_fold_not_a_skip():
    """Guard the guard: the fixture must actually contain the pair, and the
    engine's canonical form must genuinely collapse it."""
    from nspc.core.normalize import canonicalize
    assert canonicalize("काठमाडाैँ") == "काठमाड" + AU + "ँ"
    assert AA_AI not in canonicalize("काठमाडाैँ")


def test_filter_still_rejects_a_genuine_double_matra():
    """The seal must not blunt rule 3: a genuinely impossible doubled matra
    (not an <au> encoding) is still an artifact."""
    zt = _load_zt()
    for w in ("युुरोपका", "पुुस्तक", "खोज्नुहोेस्"):
        assert zt.artifact_reason(w) is not None, (
            "%r is a genuine doubled matra and must still be rejected" % w)


def test_filter_still_rejects_the_other_artifact_classes():
    """Rules 1, 2, 4, 5 must be unaffected by the canonicalisation."""
    zt = _load_zt()
    assert zt.artifact_reason("ुएुको") is not None        # leading sign
    assert zt.artifact_reason("बैंक।") is not None         # formatting/danda
    assert zt.artifact_reason("काठमाडौँ") is None          # a clean word


# --------------------------------------------------------------------------
# 2. the queue normaliser canonicalises  (the second half of the seal)
# --------------------------------------------------------------------------

def test_sanitize_word_canonicalises():
    zt = _load_zt()
    out = zt.sanitize_word("काठमाडाैँ")
    assert out is not None
    assert AA_AI not in out, (
        "sanitize_word returned an unfolded token (%r) -- the queue could "
        "still hold a non-canonical word" % out)
    assert out == "काठमाडौँ"


def test_sanitize_word_still_strips_and_rejects():
    zt = _load_zt()
    assert zt.sanitize_word("।आजलक्ष्मी") == "आजलक्ष्मी"   # edge danda stripped
    assert zt.sanitize_word("हुन्।होस्ट") is None           # internal danda


# --------------------------------------------------------------------------
# 3. the live corpus satisfies the invariant
# --------------------------------------------------------------------------

def test_live_corpus_contains_no_unfolded_aa_ai():
    """If the scraper ever stops folding, this fails at the source."""
    if not os.path.exists(CORPUS):
        return                      # rolling artifact; absent on a fresh clone
    hits = []
    with io.open(CORPUS, encoding="utf-8-sig") as fh:
        for ln in fh:
            w = ln.strip()
            if w and AA_AI in w:
                hits.append(w)
    assert not hits, (
        "the live corpus holds %d unfolded aa+ai token(s), e.g. %s -- the "
        "scraper has stopped canonicalising" % (len(hits), hits[:5]))
