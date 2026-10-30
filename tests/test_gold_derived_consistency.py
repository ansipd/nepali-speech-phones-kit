# -*- coding: utf-8 -*-
"""
tests/test_gold_derived_consistency.py
=====================================
AUTHORITATIVE Gold ↔ engine consistency (production-readiness §13, Gold
migration 2026-08-11; REDESIGN repoint 2026-09-09).

The authoritative Gold is data/gold/gold.tsv in this checkout. It is
user-reviewed pronunciation truth. The default interpretation when
Gold ≠ engine is:

  investigate the ENGINE/rules/lexicon first — never rewrite Gold to match
  the engine.

This test asserts:
  1. The authoritative Gold's phones are re-derivable from the current
     engine+lexicon UNLESS a difference is explicitly documented as
     reviewed handling (allowlist below). This catches stale rules the
     moment they drift.
  2. The Gold phones use only canonical tokens from the charter inventory
     (_inv.VALID; no deleted tokens: H, v, i:, u:, ...).
  3. NATIVE-fixed rows (added to the allowlist) are NOT silently re-derived.
"""
import sys, os, csv
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import lexicon as _lex
from nspc.core import inventory as _inv

ROOT = os.path.join(os.path.dirname(__file__), "..")
# Authoritative Gold — relocated in-repo 2026-09-14 (was an absolute path
# outside the checkout). Resolved through resources.gold_path() so there is
# exactly ONE definition of where the Gold lives.
from nspc.core import resources as _res


def _read_gold():
    with open(_res.gold_path(), encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _engine_phones(word):
    from nspc.core import text as _text
    recs = _text.phonemize_text(word)
    for r in recs:
        if r["text"] == word:
            return r["phones"]
    return None


def test_authoritative_gold_schema_valid():
    """Gold phones are canonical: every token is in the charter inventory
    (_inv.VALID) — the deleted tokens (H, v, i:, u:, i~, u~, tr, sh, S, ny,
    jn) must never reappear."""
    rows = _read_gold()
    bad = []
    for r in rows:
        toks = (r.get("phones") or r.get("phone") or "").split()
        for t in toks:
            if t not in _inv.VALID:
                bad.append((r["word"], t))
    assert not bad, "authoritative Gold schema violations: %s" % bad[:10]


def test_gold_matches_engine_except_documented():
    """The authoritative Gold's phones must equal the current engine output,
    except for a documented reviewed-difference allowlist. A new drift here
    means the engine/rule has changed away from native truth."""
    lx = _lex.default()
    rows = _read_gold()

    # Documented reviewed differences: (word, gold_phones, engine_phones,
    # reason). Loaded from tests/gold_engine_differences.py (the user-edited
    # authoritative Gold rows where the engine rule has not yet caught up).
    # When the engine is fixed to match, the entry must be removed.
    sys.path.insert(0, ROOT)
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import gold_engine_differences as _ged
    REVIEWED = _ged.GOLD_ENGINE_DIFFERENCES

    mismatches = []
    for r in rows:
        word = r["word"]
        stored = (r.get("phones") or r.get("phone") or "").strip()
        if not stored:
            continue
        entry = lx._entries.get(word)
        if entry and entry.get("tokens"):
            prod = " ".join(entry["tokens"])
        else:
            prod = _engine_phones(word) or ""
        if prod and prod != stored:
            doc = REVIEWED.get(word)
            if doc and doc[0] == stored and doc[1] == prod:
                continue
            mismatches.append((word, stored, prod))
    assert not mismatches, (
        "authoritative Gold disagrees with engine (%d): investigate the "
        "ENGINE/rules/lexicon first — do NOT rewrite Gold. Examples: %s"
        % (len(mismatches), mismatches[:8])
    )


def test_visarga_rows_forbid_canonical_H():
    """NSPC Visarga Policy (2026-08-13): ALL ः words must carry NO H token.
    The H token is forbidden in Gold phones."""
    rows = _read_gold()
    for r in rows:
        w = r["word"]
        toks = (r.get("phones") or r.get("phone") or "").split()
        if "ः" in w:
            assert "H" not in toks, \
                "visarga word %s must NOT carry H (NSPC Visarga Policy), got %r" \
                % (w, r.get("phones") or r.get("phone"))


def test_ordinary_ha_unchanged():
    """Ordinary ह maps to h (/ɦ/), never H. The visarga token is ONLY for ः."""
    rows = _read_gold()
    for r in rows:
        toks = (r.get("phones") or r.get("phone") or "").split()
        if "ह" in r["word"] and "ः" not in r["word"]:
            assert "H" not in toks, \
                "ordinary ह word %s must not use visarga token H" % r["word"]
