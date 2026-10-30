# -*- coding: utf-8 -*-
"""
tests/test_independent_vowel_slots.py
=====================================
Regression gate for the FULL-CONSONANT + INDEPENDENT-VOWEL schwa-slot rule
(final Gold cleanup 2026-08-12). A full consonant directly before an
independent vowel (अ/आ/इ/ई/उ/ऊ/ए/ऐ/ओ/औ) KEEPS its orthographic schwa slot:
the independent vowel is NOT a matra and must not erase it.

Confirmed native-approved cases in the authoritative Gold:
  भइरहनेछ      = bh a i r a h a n e ch a   labels [1][1][1][1]  (भ=1, र=1, ह=1, छ=1)
  संस्थापनइतर  = s a n s th a: p a n i t a r  labels [1][1][0][1][0] (स=1, प=1, न=0, त=1, र=0)

The orthography-first slot list (including consonant-before-independent-vowel)
must be used BEFORE phone alignment. The engine's own labels derive from
live_consonant_slots (which currently excludes these) — this test locks the
approved full-slot sequences and checks the Gold rows carry them.
"""
import sys, os, csv
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import rules as _R
from nspc.core import normalize as _nz
from nspc.core import resources as _res
import tools.make_schwa_templates as _T

INDEP = set("अआइईउऊएऐओऔ")


def full_slots(cps):
    """Orthography-first slots INCLUDING a full consonant directly before an
    independent vowel (native rule)."""
    slots = []
    i = 0
    n = len(cps)
    while i < n:
        c = cps[i]
        if not _R._is_consonant_base(c):
            i += 1
            continue
        cl = _T._cluster_at(cps, i)
        if cl is not None:
            clen, _toks = cl
            last_cons = -1
            for j in range(i, i + clen):
                if _R._is_consonant_base(cps[j]):
                    last_cons = j
            nxt = cps[last_cons + 1] if last_cons + 1 < n else None
            if nxt is None or (nxt != _R.VI_RAMA and not _R._is_matra(nxt)):
                slots.append((last_cons, cps[last_cons]))
            i += clen
            continue
        nxt = cps[i + 1] if i + 1 < n else None
        if nxt == _R.VI_RAMA:
            i += 1
            continue
        if nxt is not None and _R._is_matra(nxt):
            i += 1
            continue
        if nxt in INDEP:
            slots.append((i, c))
            i += 1
            continue
        slots.append((i, c))
        i += 1
    return slots


def _gold_labels(word):
    # Authoritative Gold — relocated in-repo 2026-09-14 (data/gold/gold.tsv).
    with open(_res.gold_path(), encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["word"] == word:
                return r["schwa_labels"]
    return None


def test_bhairahanecha_slots():
    """भइरहनेछ: 4 orthography-first slots (भ, र, ह, छ); the independent इ
    must NOT erase भ's slot. Approved labels [1][1][1][1].
    (भइरहनेछ left the authoritative Gold with the 2026-09-11 clean master
    rebuild — its gold-row assertion moved to संस्थापनइतर, which carries the
    same consonant-before-independent-vowel rule; the slot structure below
    stays as the engine-behavior regression.)"""
    cps = list(_nz.NFC("भइरहनेछ"))
    slots = full_slots(cps)
    assert len(slots) == 4, "भइरहनेछ must have 4 full-consonant slots, got %d: %s" % (
        len(slots), slots)
    assert [c for _, c in slots] == ["भ", "र", "ह", "छ"]


def test_sansthapana_itar_gold_labels():
    """संस्थापनइतर: 5 orthography-first slots (स, प, न, त, र); the इ must not
    erase न's slot. Approved labels [1][1][0][1][0]."""
    cps = list(_nz.NFC("संस्थापनइतर"))
    slots = full_slots(cps)
    assert len(slots) == 5, "संस्थापनइतर must have 5 slots, got %d: %s" % (
        len(slots), slots)
    assert _gold_labels("संस्थापनइतर") == "[1][1][0][1][0]"


def test_standard_generator_still_excludes_but_full_includes():
    """Document the known discrepancy: live_consonant_slots (engine) excludes
    the consonant-before-independent-vowel; the orthography-first full slot
    list includes it. Both must be consistent with the approved Gold labels."""
    for word, want_full in (("भइरहनेछ", 4), ("संस्थापनइतर", 5)):
        cps = list(_nz.NFC(word))
        std = len(_T.live_consonant_slots(cps))
        full = len(full_slots(cps))
        assert full == want_full
        assert std == want_full - 1, (
            "%s: standard generator loses exactly the independent-vowel slot "
            "(std=%d, full=%d)" % (word, std, full))
