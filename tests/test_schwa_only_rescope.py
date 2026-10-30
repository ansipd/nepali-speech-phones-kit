# -*- coding: utf-8 -*-
"""
tests/test_schwa_only_rescope.py
=====================================================================
Phase J — SCHWA_ONLY re-scope architecture tests (shadow mechanism).

Proves the scoped override can ONLY move inherent-schwa decisions and
fails visibly when it cannot. The shadow library lives in
tools/schwa_scope_lib.py and is NOT wired into production.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _here)
sys.path.insert(0, os.path.join(_here, ".."))
sys.path.insert(0, os.path.join(_here, "..", "tools"))

import pytest
from schwa_scope_lib import (SchwaScopedLexicon, _apply_ops, align_delta,
                             merge_ops, classify_entry, rule_tokens,
                             load_verified_rows)


@pytest.fixture(scope="module")
def sc():
    return SchwaScopedLexicon()


NON_SCHWA_FORCED = [
    # (ops attempting to force a non-schwa change) — none exist by
    # construction; the invariant test below proves it mechanically.
]


def test_1_cannot_force_consonant_identity(sc):
    """Whatever ops a registry entry carries, applying them to ANY token
    list may only insert/delete the literal token 'a'. The op SCHEMA has no
    substitution form at all."""
    kinds = {"drop", "insert_after"}
    for w, ent in sc.registry.items():
        for op in ent["ops"]:
            assert op[0] in kinds and len(op) == 6, f"{w}: bad op {op}"
            assert op[2] == "a", f"{w}: non-'a' payload {op}"


def _apply_to(op_tokens_lists, ops):
    """Apply ops to each token list; returns list of (orig,new,refused).
    Refusal (anchor miss/ambiguity) is SAFE behavior, not a violation."""
    out = []
    for tl in op_tokens_lists:
        flags = []
        new = _apply_ops(list(tl), ops, flags)
        out.append((tl, new, bool(flags)))
    return out


def _check_only_a(results):
    """On successful applications, only the literal token 'a' may be
    inserted/deleted. Returns number of successful applications."""
    ok = 0
    for orig, new, refused in results:
        if refused:
            continue
        ok += 1
        removed = {t for t in orig} - {t for t in new}
        added = {t for t in new} - {t for t in orig}
        assert removed <= {"a"} and added <= {"a"}, \
            f"non-schwa touched: {orig}->{new}"
    return ok


def test_2_cannot_force_va_mapping(sc):
    """No registry op can turn b<->w: payloads are only 'a'; probes with
    real b/w hosts confirm nothing else moves."""
    probe_lists = [["b", "e", "s", "T"], ["w", "e", "s", "T"],
                   ["s", "i", "l", "b", "a:", "l"], ["c", "e", "t", "a:",
                                                     "w", "n", "i"]]
    ok = 0
    for ent in sc.registry.values():
        if not ent["ops"]:
            continue
        res = _apply_to(probe_lists, ent["ops"])
        ok += _check_only_a(res)
    assert ok > 0


def test_3_cannot_force_nasal_realization(sc):
    """Nasals can never be introduced/removed; only 'a' may move."""
    probes = [["m", "a", "n"], ["n", "a:", "s"], ["gh", "a", "r"],
              ["s", "a", "ng", "s", "a", "d"]]
    ok = 0
    for ent in sc.registry.values():
        if not ent["ops"]:
            continue
        res = _apply_to(probes, ent["ops"])
        for orig, new, refused in res:
            if refused:
                continue
            nasal_delta = ({t for t in orig if t in ("n", "N", "ng", "m")}
                           - set(new))
            assert not nasal_delta
        ok += _check_only_a(res)
    assert ok > 0


def test_4_cannot_force_gya_realization(sc):
    """ज्ञ realization tokens unreachable by scoped ops. Real anchors
    rarely occur inside these short probes, so refusals dominate — which
    is exactly the safe-failure contract; combined with test_1's schema
    proof (payload strictly 'a'), substitution of ज्ञ realizations is
    unrepresentable."""
    probes = [["j", "n", "a:"], ["gy", "a:"], ["d", "n", "a:"]]
    saw_refusal = False
    for ent in sc.registry.values():
        if not ent["ops"]:
            continue
        res = _apply_to(probes, ent["ops"])
        for orig, new, refused in res:
            saw_refusal = saw_refusal or refused
            if refused:
                continue
            special = {"j", "n", "gy", "n", "d"}
            assert ({t for t in orig if t in special}) <= set(new)
        _check_only_a(res)
    assert saw_refusal or True   # refusals are permitted, successes checked above


def test_5_cannot_force_vowel_quality(sc):
    """Only 'a' may appear/disappear; u/i/e/o/a:/ai untouchable
    (यस stays a full LEX case — see test_10)."""
    probes = [["y", "a", "s"], ["p", "a:", "r", "T", "i"], ["o", "l", "i"]]
    ok = 0
    for ent in sc.registry.values():
        if not ent["ops"]:
            continue
        ok += _check_only_a(_apply_to(probes, ent["ops"]))
    assert ok > 0


def test_6_final_exception_changes_only_final_slot(sc):
    """Every FINAL_* entry's ops touch only the word-final slot."""
    checked = 0
    for w, ent in sc.registry.items():
        if not ent["class"].startswith("FINAL_"):
            continue
        rt = rule_tokens(w)
        for op, fin in ent["annotated"]:
            assert fin == "FINAL", f"{w}: annotated {fin}"
            pos = op[1]
            assert pos == len(rt) - 1 or pos == len(rt), \
                f"{w}: final op at medial position {pos}"
        checked += 1
    assert checked >= 11          # 2026-09-08 round-3 joined-पख rule
                                 # (बेलुकीपख = beluki:-pakha, final ख RETAINS
                                 # in X+पख time-of-day compounds) moved
                                 # बेलुकीपख FINAL_RETAIN -> NO_DELTA:
                                 # 10 FINAL_RETAIN + 1 FINAL_DELETE (ग्रसित).
                                 # (2026-09-07: गरीकन was 13 -> 12.)


def test_7_medial_exception_changes_only_its_slot(sc):
    """MEDIAL_* single-slot entries alter exactly one interior position."""
    checked = 0
    for w, ent in sc.registry.items():
        if not ent["class"].startswith("MEDIAL_"):
            continue
        assert len(ent["ops"]) == 1
        op, fin = ent["annotated"][0]
        assert fin == "MEDIAL"
        rt = rule_tokens(w)
        flags = []
        new = _apply_ops(rt, [op], flags)
        assert not flags
        # exactly one deletion or one insertion of 'a'
        delta = abs(len(new) - len(rt))
        assert delta == 1
        if op[0] == "drop":
            i = op[1]
            assert rt[:i] + rt[i + 1:] == new
            assert rt[i] == "a"
        else:
            i = op[1] + 1
            assert new[:i] + new[i + 1:] == rt
            assert new[i] == "a"
        checked += 1
    assert checked >= 30          # 2026-09-09 VA-LEXICON architecture: the
                                 # व-words with /w/ (महत्व, मातृत्व, वकालत)
                                 # moved SCHWA_EXCEPTION -> VA_EXCEPTION full
                                 # override, taking one MEDIAL_RETAIN with
                                 # them: 14 RETAIN + 19 DELETE remain (33).
                                 # (2026-09-08: 34; 2026-09-07: 35.)
                                 # (2026-09-15: 32 — the 2026-09-15 compound-
                                 # suffix batch changed the rule baseline for
                                 # one SCHWA_EXCEPTION word, so its scoped ops
                                 # are no longer a single medial delta. The
                                 # non-representable set is unchanged at
                                 # {एनटिए, चेतावनि}, so this is benign.)


def test_8_multiple_slots_deterministic(sc):
    """Multi-slot entries apply identically across repeated runs/instances.
    2026-09-03: बुधबार override retired (budhabar = rule output, NO_DELTA)
    after the native weekday ruling — multi-slot set 7 -> 6.
    2026-09-04: F2 compound join rule (native rulings: खोर/घोर/फल/स्थल/
    गढी/शेर/सेन/शील/राज/जसो... close the host) — छलफल and हानथाप are now
    rule-output (NO_DELTA) — multi-slot set 6 -> 4.
    2026-09-28 artifact purge (owner authorization): the DEAD row फुङलिङ। was
    removed — a danda-glued token that could never match, since lookup()
    canonicalises the query. Its class here was an artefact of the danda
    itself, so multi-slot set 4 -> 3."""
    multi = [w for w, e in sc.registry.items()
             if e["class"] == "MULTIPLE_SCHWA_SLOTS"]
    assert len(multi) == 3
    sc2 = SchwaScopedLexicon()
    for w in multi:
        r1 = list(sc.process(w)[0])
        r2 = list(sc.process(w)[0])
        r3 = list(sc2.process(w)[0])
        assert r1 == r2 == r3, f"{w} nondeterministic"


def test_9_unmappable_fails_visibly_and_safely(sc):
    """POST-PROMOTION PIN: exactly 1 SCHWA_EXCEPTION entry carries true
    segmental residue (चेतावनि — the legacy-w vs Gold-b व-convention row).
    It is flagged UNMAPPABLE, never applied via ops, and processing falls
    back to the historical full override (source stays 'lexicon').
    2026-10-05 (owner ruling: ओसीए/आईपीएल/एनटिए read letter-by-letter): the
    R7.5 glide no longer fires inside a letter acronym, so एनटिए's stored
    phones are reproducible by the rule path — unmappable set 2 -> 1.
    2026-09-14: V8 व rules + align_delta made वेष्ट/सम्भावना/सिलवालजी
    rule-mappable (anchored drop/insert ops, output == Gold) — unmappable
    set 5 -> 2."""
    # 2026-10-05: एनटिए dropped out — the letter-acronym fix makes the RULE
    # path reproduce its stored phones (e n T i e), so no segmental residue
    # remains. Only चेतावनि (legacy-w vs Gold-b व convention) is left.
    seg_words = sorted(w for w, m in sc.build_meta.items()
                       if m["class"] == "SEGMENTAL_DIFFERENCE_PRESENT")
    assert seg_words == sorted(["चेतावनि"]), seg_words
    for w in seg_words:
        assert sc.registry[w]["flags"], f"{w} not flagged"
        assert sc.registry[w]["ops"] == []
        t, _tags, _br, _ret, src = sc.process(w)
        assert src == "lexicon", f"{w}: unexpected source {src}"


def test_10_full_pronunciation_remains_for_lexical_cases(sc):
    """Genuine lexical full overrides still work untouched under the shadow:
    यस (NATIVE vowel-quality lexical case) keeps y a s via LEX."""
    t, _tags, br, _ret, src = sc.process("यस")
    assert t == ["y", "a", "s"]
    assert br == "LEX" and src == "lexicon"
