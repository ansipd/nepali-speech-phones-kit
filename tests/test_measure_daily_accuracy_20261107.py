# -*- coding: utf-8 -*-
"""Guard the P1 measurement instrument (read-only, no accuracy overclaim)."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools import measure_daily_accuracy as m  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _inputs():
    return (m.load_freq(m.FREQ), m.load_gold(m.GOLD),
            m.load_lexicon_words(m.LEX))


def test_frozen_frequency_corpus_is_intact():
    # The default must be the TRACKED frozen baseline, not the gitignored live
    # crawl output: a clean clone has to reproduce the published numbers.
    assert m.FREQ.endswith("corpus_freq_baseline_20261106.tsv")
    assert os.path.isfile(m.FREQ)
    freq = m.load_freq(m.FREQ)
    assert len(freq) == 38275
    assert sum(c for _, c in freq) == 372837
    assert freq[0][0] == "तथा" and freq[0][1] == 3339


def test_band_table_math_and_coverage_totals():
    freq, gold, lex = _inputs()
    res = m.measure(freq, gold, lex, m.DEFAULT_BANDS)
    assert res["source_tokens"] == 372837
    assert res["gold_rows"] == 3721
    # 9689 + 8 cycle-1 rows (2026-11-12) = 9697
    # + 31 cycle-2 rows + 6 cycle-3 rows (2026-11-16) + 4 daily batches 004/006/012/013 (+owner review 2026-11-19) = 10499 (+152 auto_094238 2026-12-05) (+119 auto_114235 2026-12-05) (+14 strict review 20261205_194346) (-3 va package prunes 2026-12-05) (+8 compound-schwa fixes 2026-12-06) (+4 owner rulings 2026-12-06)
    # (+14 strict review 20261205_194346)
    assert res["lexicon_rows"] == 14557
    assert res["has_frozen_reference"] is False, "no accuracy claim without a reference"
    shares = [r["token_share_pct"] for r in res["bands"]]
    assert shares == [42.11, 53.31, 79.82, 88.54], shares
    for r in res["bands"]:
        assert r["verified_words"] + r["unverified_words"] == r["words"], r
        assert r["verified_token_pct"] + r["unverified_token_pct"] in (
            100.0, 99.99, 100.01), r
        assert r["gold_accuracy_pct"] == 100.0, r


def test_the_instrument_never_claims_out_of_sample_accuracy():
    freq, gold, lex = _inputs()
    res = m.measure(freq, gold, lex, (500,))
    assert "reference_accuracy_pct" not in res["bands"][0]
    # With a frozen reference the reported number is explicit and separate.
    ref = {"तथा": "t a th a:"}
    res2 = m.measure(freq, gold, lex, (500,), ref)
    assert "reference_accuracy_pct" in res2["bands"][0]
    assert res2["bands"][0]["gold_accuracy_pct"] == 100.0


def test_ear_sample_is_deterministic_and_only_unverified_words():
    freq, gold, lex = _inputs()
    a = m.draw_sample(freq, gold, lex, m.DEFAULT_BANDS, 40)
    b = m.draw_sample(freq, gold, lex, m.DEFAULT_BANDS, 40)
    assert a == b
    assert len(a) == 40
    assert all(w not in gold and w not in lex for w, _ in a)
    assert all(c > 0 for _, c in a)


def test_cli_prints_the_band_table():
    out = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools",
                                      "measure_daily_accuracy.py")],
        capture_output=True, text=True, encoding="utf-8", timeout=300,
        cwd=ROOT)
    assert out.returncode == 0, out.stderr
    assert "PROVENANCE: verified row != correct" in out.stdout
    assert "held-out accuracy is UNMEASURED" in out.stdout
    assert "unverified_tok%" in out.stdout
