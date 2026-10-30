# -*- coding: utf-8 -*-
"""
tests/test_allowlist_ratchet.py
===============================
Phase 4.1 of the 2026-09-14 engine review: an allowlist RATCHET.

`test_gold_derived_consistency.py` asserts that every Gold≠engine row is
*listed* in `tests/gold_engine_differences.py`. It does NOT assert that the
list never grows — so the debt could silently increase (fix one word, break
two, add two entries, suite stays green).

This test pins the current size. Every future change must either keep the
allowlist at or below the ratchet, or visibly raise the constant here (which
is exactly the review moment the ratchet exists to force).

When entries are retired (engine catches up with Gold), LOWER the constant —
never raise it without a documented reason.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))

import gold_engine_differences as _ged  # noqa: E402

# 2026-09-15 (post-Phase 2C + R9 repeal): 205 entries.
# History: 243 (2026-09-14 Phase 2 start) -> 217 (Track A) -> 209 (यस)
#          -> 207 (बारे) -> 206 (चट्याङ्ग) -> 205 (R9 repeal)
#          -> 202 (word-final tatsama ं->m: एवं, स्वयं, स्वयंले)
#          -> 198 (Group D owner ruling: एकत्व बदला हासिल हिँड्न aligned to Gold)
#          -> 171 (Groups A+B+C owner ruling: 7 rows retired, 18 corrected;
#                  +3 inflected forms resolved)
#          -> 170 (नर्दन curated row removed; resolves after stem correction)
#          -> 168 (participial -सित: विकसित, अनुशासित gold overrides)
#          -> 149 (2026-09-15 compound-suffix batch: 19 rule-path rows resolved)
#          -> 131 (final-schwa RETAIN_FINAL batch: 18 rows resolved).
#          -> 122 (Phase A harness + WS-C small wins: G5 joins, G6 final, G7 glide)
#          -> 123 (सिंह re-allowlisted: heteronym lion=singha vs surname singh)
#          -> 116 (WS-B tatsama suffix layer: 13 over-deleted rows fixed)
#          -> 109 (WS-C batch 2: दारी काल यापन व्यापी ग्राही बाबु, screened)
#          -> 97  (WS-C owner-ruled families -कारी/-नीतिक/-प्रसाद/-मान + whitelist)
#          -> 88  (WS-D loan detector + 7 gold-backed loan clusters)
#          -> 72  (WS-D curation)
#          -> 1   (F-1 fix + 71 frozen)
#          -> 0   (2026-09-15: सिंह heteronym resolved via CLR bigram — lion
#                  default retain, surname delete on a name-prev / animal
#                  retain on जङ्गल/दरबार context).
ALLOWLIST_RATCHET = 0


def test_allowlist_does_not_grow():
    entries = _ged.GOLD_ENGINE_DIFFERENCES
    n = len(entries)
    assert n <= ALLOWLIST_RATCHET, (
        "Gold/engine allowlist grew to %d (ratchet %d). Every new entry must "
        "be a reviewed decision: investigate the ENGINE/Gold first, and if "
        "the debt is genuinely accepted, raise ALLOWLIST_RATCHET with a "
        "reason — never let it drift silently."
        % (n, ALLOWLIST_RATCHET)
    )


def test_allowlist_ratchet_is_not_stale():
    """A ratchet far above the real size is useless — nudge it down whenever
    entries are retired, so the gate keeps its teeth."""
    n = len(_ged.GOLD_ENGINE_DIFFERENCES)
    assert n >= ALLOWLIST_RATCHET - 25, (
        "Allowlist is %d but the ratchet still says %d — lower "
        "ALLOWLIST_RATCHET to the current size (or close)."
        % (n, ALLOWLIST_RATCHET)
    )
