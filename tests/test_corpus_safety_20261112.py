# -*- coding: utf-8 -*-
"""A3 / A4 data-loss guards for the (still PAUSED) harvest loop.

2026-11-12 production-readiness audit:
  A3  tools/scrape_corpus.py opened --out with "w" and wrote ONLY the words
      from the current crawl, erasing 196,842 accumulated distinct words.
  A4  tools/night_shift.py's scrape call omitted --counts-out; the default
      overwrote audit/corpus_freq.tsv with just that run's counts, losing the
      accumulated frequency dimension.

These tests are PURE: they never hit the network, never run a crawl and never
write into audit/. No automation is unpaused by this change.
"""
import importlib.util
import inspect
import io
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def scrape():
    return _load("scrape_corpus_for_test", "tools/scrape_corpus.py")


@pytest.fixture(scope="module")
def night():
    return _load("night_shift_for_test", "tools/night_shift.py")


# --------------------------------------------------------------------- A3 ---
def test_a3_union_never_drops_an_accumulated_word(scrape):
    prior = ["पहिलो", "दोस्रो", "तेस्रो"] * 100
    new = ["तेस्रो", "नयाँ"]
    merged = scrape.union_word_lists(prior, new)
    assert set(prior) <= set(merged), "A3 regression: accumulated words lost"
    assert merged[:3] == ["पहिलो", "दोस्रो", "तेस्रो"], "order must be stable"
    assert merged[-1] == "नयाँ"
    assert len(merged) == len(set(merged)), "union must stay deduplicated"


def test_a3_union_ignores_blank_and_comment_lines(scrape):
    merged = scrape.union_word_lists(
        ["# header", "", "शब्द", ""], ["", "शब्द", "अर्को"])
    assert merged == ["शब्द", "अर्को"]


def test_a3_empty_prior_corpus_is_fine(scrape):
    assert scrape.union_word_lists([], ["एक", "दुई"]) == ["एक", "दुई"]
    assert scrape.read_corpus_words(None) == []


def test_a3_read_corpus_words_roundtrip(scrape, tmp_path):
    p = tmp_path / "corpus.txt"
    p.write_text("# header\nएक\nदुई\n", encoding="utf-8")
    words = scrape.read_corpus_words(str(p))
    assert words[1:] == ["एक", "दुई"]
    assert scrape.read_corpus_words(str(tmp_path / "missing.txt")) == []


def test_a3_default_out_mode_is_union(scrape):
    """Tripwire: the SAFE mode must be the default, never opt-in."""
    src = inspect.getsource(scrape.main)
    assert 'default="union"' in src, "A3: default out-mode moved away from union"
    assert 'args.out_mode == "union"' in src, "A3: union branch was removed"
    assert '"replace" restores the old destructive' in src or \
           "--out-mode replace DISCARDS" in src


def test_a3_real_file_write_never_loses_accumulated_words(scrape, tmp_path):
    """FUNCTIONAL proof: the actual write path, on real files, no network."""
    corpus = tmp_path / "corpus_latest.txt"
    prior = ["पुरानो_%d" % i for i in range(500)]
    corpus.write_text("# accumulated corpus\n" + "\n".join(prior) + "\n",
                      encoding="utf-8")
    new = ["पुरानो_7", "नयाँ_एक", "नयाँ_दुई"]
    final, snap, prior_n, lost = scrape.write_corpus(str(corpus), new)
    assert prior_n == 501, prior_n          # includes the comment line
    assert lost == 0
    assert set(prior) <= set(final), "A3 REGRESSION: words were erased"
    assert set(new) <= set(final)
    on_disk = scrape.read_corpus_words(str(corpus))
    assert set(prior) <= set(on_disk), "A3 REGRESSION: on-disk corpus shrank"
    assert len(on_disk) == len(set(on_disk)), "corpus must stay deduplicated"
    assert os.path.isfile(snap) and os.path.getsize(snap) > 0, \
        "A10: dated snapshot missing"
    assert set(on_disk) == set(scrape.read_corpus_words(snap))


def test_a3_replace_mode_is_explicit_and_still_snapshotted(scrape, tmp_path):
    corpus = tmp_path / "corpus_latest.txt"
    corpus.write_text("पुरानो\n", encoding="utf-8")
    final, snap, prior_n, lost = scrape.write_corpus(
        str(corpus), ["मात्र_नयाँ"], out_mode="replace")
    assert final == ["मात्र_नयाँ"]
    assert prior_n == 0 and lost == 0
    assert os.path.isfile(snap), "even a deliberate replace must be recoverable"
    with pytest.raises(ValueError):
        scrape.write_corpus(str(corpus), ["x"], out_mode="bogus")


def test_a3_main_uses_the_guarded_writer(scrape):
    """Tripwire: main must not regress to a raw `open(..., \"w\")` write."""
    src = inspect.getsource(scrape.main)
    assert "write_corpus(args.out, ordered" in src, \
        "A3: the guarded writer was bypassed"
    assert 'raise RuntimeError("A3 union lost' in \
        inspect.getsource(scrape.write_corpus), \
        "A3: the union lost-words assertion was removed"


# --------------------------------------------------------------------- A4 ---
def test_a4_scrape_argv_always_passes_counts_out(night):
    argv = night.scrape_argv(60, 2, 8000, "06:45",
                             "D:/workspace/audit/corpus_freq_20261112_0100.tsv")
    assert "--counts-out" in argv, "A4: frequency dimension would be lost"
    i = argv.index("--counts-out")
    assert argv[i + 1].endswith(".tsv")
    assert "--deadline" in argv and "06:45" in argv
    assert "tools/scrape_corpus.py" == argv[0]


def test_a4_scrape_argv_rejects_empty_counts_path(night):
    with pytest.raises(ValueError):
        night.scrape_argv(60, 2, 8000, "06:45", "")


def test_a4_night_shift_calls_the_guarded_builder_and_checks_the_file(night):
    """Tripwire: main must not regress to a hand-built argv with no flag."""
    src = inspect.getsource(night.main)
    assert "scrape_argv(" in src, "A4: scrape_argv was bypassed"
    assert '"--counts-out", counts_out' not in src, \
        "A4: hand-built argv reappeared in main"
    assert "corpus_freq_%s.tsv" in src, "A4: per-run dated counts path lost"
    assert "A4 counts file missing/empty" in src, \
        "A4: the non-empty counts assertion was removed"


def test_a4_frozen_frequency_baseline_is_untouched():
    """The frozen 11-06 baseline must remain byte-stable across tool edits."""
    p = os.path.join(ROOT, "audit", "corpus_freq_baseline_20261106.tsv")
    with io.open(p, "rb") as fh:
        data = fh.read()
    import hashlib
    assert hashlib.sha256(data).hexdigest() == \
        "6325646354f656b6335a9ea3fb2b188005360a86eaf3998c458aa20a5cfe3fcd"
