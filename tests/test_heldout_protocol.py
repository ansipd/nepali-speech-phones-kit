# -*- coding: utf-8 -*-
"""Guard the blind held-out set (2026-12-05).

The held-out set is only useful if it stays *out of sample*. These tests pin
the frozen sheets, prove no held-out word is in Gold or the governed lexicon,
and prove the scorer detects both ordinary errors and contamination.
"""
import hashlib
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import build_heldout as B          # noqa: E402
from tools import score_heldout as S          # noqa: E402
from tools import apply_oov_attemptB as A     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLDOUT = os.path.join(ROOT, "audit", "heldout")
WORDS = os.path.join(HOLDOUT, "HELDOUT_WORDS.tsv")
AREAS = os.path.join(HOLDOUT, "HELDOUT_AREAS.tsv")


def _frozen_hash(path):
    with io.open(path + ".sha256", encoding="utf-8") as fh:
        return fh.read().split()[0]


def _item_hash(path):
    rows = S.load_sheet(path)
    return hashlib.sha256(
        "\n".join(r["item"] for r in rows).encode("utf-8")).hexdigest()


def test_word_sheet_is_frozen():
    assert os.path.isfile(WORDS)
    assert _item_hash(WORDS) == _frozen_hash(WORDS)


def test_area_sheet_is_frozen():
    assert os.path.isfile(AREAS)
    assert _item_hash(AREAS) == _frozen_hash(AREAS)


def test_word_sheet_is_blind():
    gold = S.load_gold_words()
    lex = S.load_lexicon_words()
    rows = S.load_sheet(WORDS)
    assert len(rows) == 500
    for r in rows:
        assert r["kind"] == "word"
        assert r["item"] not in gold, "held-out word is now in Gold: %s" % r["item"]
        assert r["item"] not in lex, "held-out word is now pinned: %s" % r["item"]
    with io.open(WORDS, encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n")
    assert "engine" not in header, "ear sheet must not reveal engine phones"


def test_engine_sidecars_cover_every_item():
    for sheet, sidecar in ((WORDS, WORDS + ".engine.tsv"),
                           (AREAS, AREAS + ".engine.tsv")):
        ids = [r["id"] for r in S.load_sheet(sheet)]
        side = S.load_sheet(sidecar)
        assert [r["id"] for r in side] == ids
        assert all(r["engine_phones"].strip() for r in side)


def test_apply_tool_knows_the_heldout_words():
    sheet_words = {r["item"] for r in S.load_sheet(WORDS)}
    assert A.load_heldout_words() == sheet_words


def test_draw_is_deterministic():
    freq = B.load_freq(B.FREQ)
    gold = B.load_gold_words(B.GOLD)
    lex = B.load_lexicon_words(B.LEX)
    a = B.draw_words(freq, gold, lex, B.DEFAULT_BANDS, 80)
    b = B.draw_words(freq, gold, lex, B.DEFAULT_BANDS, 80)
    assert a == b
    assert len(a) == 80
    assert all(w not in gold and w not in lex for w, _ in a)


def test_scorer_counts_matches_and_misses():
    rows = []
    picked = [r for r in S.load_sheet(WORDS) if r["kind"] == "word"][:3]
    for i, r in enumerate(picked):
        engine = S.engine_reading(r["item"])
        rows.append({
            "id": r["id"], "kind": "word", "item": r["item"],
            "token_count": r["token_count"],
            # two exact matches + one deliberate miss
            "ear_phones": engine if i < 2 else "zzz",
        })
    gold = S.load_gold_words()
    lex = S.load_lexicon_words()
    res = S.score_rows(rows, gold, lex)
    assert res["word_total"] == 3
    assert res["word_ok"] == 2
    assert res["word_accuracy_pct"] == 66.67
    assert len(res["misses"]) == 1
    assert res["contaminated"] == []


def test_scorer_flags_a_contaminated_word():
    gold = S.load_gold_words()
    lex = S.load_lexicon_words()
    # nanar is a Gold word; putting it on a word sheet must be caught.
    rows = [{"id": "X", "kind": "word", "item": "नगर",
             "token_count": "10", "ear_phones": "n a g a r"}]
    res = S.score_rows(rows, gold, lex)
    assert res["contaminated"], "Gold word on the sheet must be flagged"
    assert res["blind"] is False
    relaxed = S.score_rows(rows, gold, lex, allow_contaminated=True)
    assert relaxed["blind"] is True


def test_area_sheet_has_the_review_areas():
    kinds = {r["kind"] for r in S.load_sheet(AREAS)}
    for needed in ("date", "phone", "abbrev", "mixed", "colloquial",
                   "quantity"):
        assert needed in kinds, "missing area: %s" % needed


# --- Agent pre-screen (owner directive 2026-12-05) -------------------------

def _prescreen_rows():
    from tools import prescreen_heldout as P
    silver = P.load_reading(P.SILVER, 0, 1)
    side = S.load_sheet(WORDS + ".engine.tsv")
    side += S.load_sheet(AREAS + ".engine.tsv")
    return P.review(side, silver)


def test_prescreen_is_deterministic_and_covers_every_item():
    a = _prescreen_rows()
    b = _prescreen_rows()
    assert a == b
    assert len(a) == 528


def test_prescreen_has_no_open_items():
    # The owner-ruled items were the only suspicious ones; after the
    # 2026-12-05 fixes the screen is clean.
    rows = _prescreen_rows()
    bad = {r["item"] for r in rows if r["verdict"] == "SUSPICIOUS"}
    assert bad == set(), bad


def test_only_owner_rulings_carry_ear_phones():
    from tools import prescreen_heldout as P
    for sheet in (WORDS, AREAS):
        rows = S.load_sheet(sheet)
        assert all((r.get("prescreen") or "") in ("OK", "SUSPICIOUS")
                   for r in rows)
        for r in rows:
            want = r["item"] in P.OWNER_CONFIRMED
            got = bool((r.get("ear_phones") or "").strip())
            assert got == want, (r["item"], r.get("ear_phones"))
            assert (r.get("ear_verdict") == "OWNER_OK") == want, r["item"]
    confirmed = {r["item"] for r in S.load_sheet(WORDS) + S.load_sheet(AREAS)
                 if (r.get("ear_verdict") or "") == "OWNER_OK"}
    assert confirmed == P.OWNER_CONFIRMED


def test_adjudications_are_three_tuples():
    from tools import prescreen_heldout as P
    for item, value in P.ADJUDICATED.items():
        assert len(value) == 3, item
        verdict, note, suggest = value
        assert verdict in ("KEEP", "SUSPICIOUS"), item
        assert note, item
        if verdict == "SUSPICIOUS":
            assert suggest, item
