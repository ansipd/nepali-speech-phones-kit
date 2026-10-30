# -*- coding: utf-8 -*-
"""
tests/test_loan_suffix_family.py
=====================================================================
Accuracy gate for CONJUNCT-FINAL English loans taking Nepali suffixes
(fix 2026-09-03, loan-suffix gate).

Before the fix, the R7 join-schwa suppression lived only in segment()'s
step-3 (single-consonant) path. Hosts ending in a CONJUNCT (ग्राउन्ड न्ड,
बसपार्क र्क, बैङ्क ङ्क) had their join index land on the cluster's second
member, which is consumed by the step-2 conjunct path — so the cluster's
trailing inherent /a/ was resurrected before the suffix:

    ग्राउन्डमा  -> g r a: u n D a m a:   (WRONG — spurious a after D)
    बसपार्कमा  -> b a s p a: r k a m a: (WRONG — spurious a after k)

The fix (rules.py step-2 conjunct path) drops the cluster's trailing /a/
when the recorded R7 join position is the cluster's final consonant and
the host drops there, mirroring the step-3 suppression:

    ग्राउन्डमा  -> g r a: u n D m a:    (ground-ma)
    बसपार्कमा  -> b a s p a: r k m a: (bas-pa:rk-ma, matching पार्कमा)
    बैङ्कमा    -> b ai ng k m a:      (bank-ma; बैङ्क curated foreign loan)

NOTE (Option A, 2026-09-15): the ा+उ in ग्राउन्ड is TWO vowels `a: u`, not
the diphthong `au` — R9's coalescence was repealed, so every word follows
the letter mapping. बैङ्क's `ai` is unaffected: that comes from the
independent vowel ै, which IS `ai` by composition.

Also part of this fix:
  * बसपार्क verified-lexicon entry RETYPED SCHWA_EXCEPTION ->
    LOANWORD_PRONUNCIATION (English bus+park loan compound) so the
    loader's foreign tag enables the R7 host-drop.
  * बैङ्क added to the curated English loans (ङ्क is not in the
    rule-detected loan coda list — native अङ्क/पङ्ख C1 RETAIN
    counterexamples exist).

Native conjunct-final controls (झुन्ड, अङ्क, बर्दघाट) keep their vowel at
joins — their hosts are not loan-tagged, so host_drops is False there.
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex

# (word, expected_tokens, note)
LOAN_SUFFIX = [
    # ग्राउन्ड (ground) — न्ड conjunct-final loan
    ("ग्राउन्ड",     ["g", "r", "a:", "u", "n", "D"],              "graund (standalone)"),
    ("ग्राउन्डमा",   ["g", "r", "a:", "u", "n", "D", "m", "a:"],   "graund-ma (no spurious a)"),
    ("ग्राउन्डको",   ["g", "r", "a:", "u", "n", "D", "k", "o"],    "graund-ko"),
    ("ग्राउन्डहरू",  ["g", "r", "a:", "u", "n", "D", "h", "a", "r", "u"], "graund-haru"),
    ("ग्राउन्डले",   ["g", "r", "a:", "u", "n", "D", "l", "e"],    "graund-le"),
    ("ग्राउन्डसँग",  ["g", "r", "a:", "u", "n", "D", "s", "a~", "g", "a"], "graund-sanga"),
    # बैङ्क (bank) — ङ्क cluster-final curated loan
    ("बैङ्क",       ["b", "ai", "ng", "k"],                   "baingk (standalone)"),
    ("बैङ्कमा",     ["b", "ai", "ng", "k", "m", "a:"],        "baingk-ma"),
    ("बैङ्कको",     ["b", "ai", "ng", "k", "k", "o"],         "baingk-ko"),
    ("बैङ्कहरू",    ["b", "ai", "ng", "k", "h", "a", "r", "u"], "baingk-haru"),
    ("बैङ्कले",     ["b", "ai", "ng", "k", "l", "e"],         "baingk-le"),
    # बसपार्क (bus park) — र्क conjunct-final loan compound
    ("बसपार्क",     ["b", "a", "s", "p", "a:", "r", "k"],     "bas-pa:rk (standalone)"),
    ("बसपार्कमा",   ["b", "a", "s", "p", "a:", "r", "k", "m", "a:"], "bas-pa:rk-ma"),
    ("बसपार्कको",   ["b", "a", "s", "p", "a:", "r", "k", "k", "o"],  "bas-pa:rk-ko"),
    ("बसपार्कहरू",  ["b", "a", "s", "p", "a:", "r", "k", "h", "a", "r", "u"], "bas-pa:rk-haru"),
    ("बसपार्कले",   ["b", "a", "s", "p", "a:", "r", "k", "l", "e"],  "bas-pa:rk-le"),
    # पार्क precedent (was already clean — pins the reference form)
    ("पार्क",       ["p", "a:", "r", "k"],                    "pa:rk (standalone)"),
    ("पार्कमा",     ["p", "a:", "r", "k", "m", "a:"],         "pa:rk-ma (reference)"),
    # X+पार्क loan compounds (2026-09-03 has_park_loan_tail rule): the
    # corpus park names — final र्क is an English coda, drops standalone
    # AND at suffix joins. मधुपर्क (Vedic ritual) is the native exclusion.
    ("रत्नपार्क",   ["r", "a", "t", "n", "a", "p", "a:", "r", "k"], "ratna-pa:rk (Ratna Park)"),
    ("रत्नपार्कमा", ["r", "a", "t", "n", "a", "p", "a:", "r", "k", "m", "a:"], "ratna-pa:rk-ma"),
    ("मित्रपार्क",  ["m", "i", "t", "r", "a", "p", "a:", "r", "k"], "mitra-pa:rk"),
    ("फनपार्क",    ["ph", "a", "n", "p", "a:", "r", "k"],    "phan-pa:rk (Fun Park)"),
    ("स्मृतिपार्क", ["s", "m", "ri", "t", "i", "p", "a:", "r", "k"], "smriti-pa:rk"),
    ("शहीदपार्क",   ["s", "a", "h", "i", "d", "p", "a:", "r", "k"], "shahi:d-pa:rk (Martyrs' Park)"),
    ("ड्रिमपार्क",   ["D", "r", "i", "m", "p", "a:", "r", "k"], "Drim-pa:rk (Dream Park)"),
    ("स्पार्क",     ["s", "p", "a:", "r", "k"],               "spa:rk (English 'spark' loan)"),
    # बस-PRESERVE at the पार्क join (native ruling 2026-09-03): बस keeps
    # its schwa in prefixed बसपार्क place-names (नयाँबसपार्क = naya-bas-
    # pa:rk), mirroring बसपार्क = bas-pa:rk.
    # VETO 2026-09-25 (owner, batch 16): the pin VALUE is realigned to the
    # pin's own stated intent and to standalone बसपार्क (b a s p a: r k). The
    # engine's rules happen to crush the बस schwa for a PREFIXED host
    # (नयाँबसपार्क -> naya-bs-pa:rk) even though rules.py:1156-1163 documents
    # _COMPOUND_HOST_PRESERVE to keep it; the lexicon now overrides both forms
    # (see apply_batch16_hygiene_2026-09-25.py).
    ("नयाँबसपार्क", ["n", "a", "y", "a:~", "b", "a", "s", "p", "a:", "r", "k"],
     "naya:-bas-pa:rk (New Bus Park, Gongabu — बस keeps 'a')"),
    ("नयाँबसपार्कमा", ["n", "a", "y", "a:~", "b", "a", "s", "p", "a:", "r", "k", "m", "a:"],
     "naya:-bas-pa:rk-ma"),
]

# Loan hosts that were ALREADY clean — must stay clean.
CLEAN_LOANS = [
    ("डाउनलोडमा",  ["D", "a:", "u", "n", "l", "o", "D", "m", "a:"], "daunlod-ma"),
    ("क्याम्पमा",   ["k", "y", "a:", "m", "p", "m", "a:"],     "kya:mp-ma"),
    ("रिपोर्टको",   ["r", "i", "p", "o", "r", "T", "k", "o"],  "riporT-ko"),
    ("फिल्ममा",     ["ph", "i", "l", "m", "m", "a:"],         "philm-ma"),
    ("इन्टरनेटले",  ["i", "n", "T", "a", "r", "n", "e", "T", "l", "e"], "inTarneT-le"),
    ("बसमा",       ["b", "a", "s", "m", "a:"],                "bas-ma"),
]

# Native conjunct-final hosts — keep the vowel at joins (C1 RETAIN hosts).
NATIVE_CONTROLS = [
    ("झुन्ड",      ["jh", "u", "n", "D", "a"],                "jhunda (native C1 retain)"),
    ("झुन्डमा",    ["jh", "u", "n", "D", "a", "m", "a:"],     "jhunda-ma (a kept)"),
    ("अङ्क",       ["a", "ng", "k", "a"],                      "aNgka (native C1 retain)"),
    ("अङ्कमा",     ["a", "ng", "k", "a", "m", "a:"],           "aNgka-ma (a kept)"),
    ("मञ्च",       ["m", "a", "n", "c"],                       "maNch (C1-Lneg)"),
    ("मञ्चमा",     ["m", "a", "n", "c", "m", "a:"],            "maNch-ma (native ruling 2026-09-03)"),
    ("बर्दघाट",    ["b", "a", "r", "d", "a", "gh", "a:", "T"], "bardagha:T (C6)"),
    ("बर्दघाटमा",  ["b", "a", "r", "d", "a", "gh", "a:", "T", "m", "a:"], "bardagha:T-ma (a kept)"),
    # Native र्क words — the पार्क-tail rule must NOT touch them (तर्क/सम्पर्क/
    # सतर्क keep their final schwa via C1; मधुपर्क is the Vedic exclusion).
    ("तर्क",       ["t", "a", "r", "k", "a"],                  "tarka (native र्क retain)"),
    ("सम्पर्क",    ["s", "a", "m", "p", "a", "r", "k", "a"],   "samparka (native र्क retain)"),
    ("सतर्क",      ["s", "a", "t", "a", "r", "k", "a"],        "satarka (native र्क retain)"),
    ("मधुपर्क",    ["m", "a", "dh", "u", "p", "a", "r", "k", "a"], "madhuparka (Vedic ritual, native)"),
]


def test_conjunct_final_loan_suffix_joins():
    lx = _lex.default()
    fails = []
    for word, expected, note in LOAN_SUFFIX:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)" % (word, toks, expected, note))
    assert not fails, "conjunct-final loan + suffix failures: %s" % fails


def test_clean_loans_unchanged():
    lx = _lex.default()
    fails = []
    for word, expected, note in CLEAN_LOANS:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)" % (word, toks, expected, note))
    assert not fails, "clean loan families regressed: %s" % fails


def test_native_conjunct_controls_keep_schwa():
    lx = _lex.default()
    fails = []
    for word, expected, note in NATIVE_CONTROLS:
        toks, _, _, _, _ = lx.process(word)
        if toks != expected:
            fails.append("%s: got %s, expected %s (%s)" % (word, toks, expected, note))
    assert not fails, "native conjunct controls changed: %s" % fails


# ── स्टन्ट (stunt), Gold id-978 — REVIEWER-CONFIRMED 2026-09-19 ─────────────
# English loan ending in the retroflex conjunct coda न्ट. The final schwa is
# dropped by the loan-rt-coda rule; the MEDIAL schwa after the initial स्ट
# cluster is RETAINED. Confirmed value: `s T a n T` (IPA `s ʈ ə n ʈ`),
# schwa labels [1][0].
def test_confirmed_stunt_loan_coda():
    import csv
    lx = _lex.default()
    toks, tags, _, _, _ = lx.process("स्टन्ट")
    assert toks == ["s", "T", "a", "n", "T"], (
        "स्टन्ट regression: got %s (Gold id-978 confirmed = s T a n T)" % toks)
    assert tags.get("foreign") is True, "स्टन्ट must stay tagged as a foreign loan"
    gold = {r["id"]: r for r in csv.DictReader(
        open(os.path.join(_here, "..", "data", "gold", "gold.tsv"),
             encoding="utf-8"), delimiter="\t")}
    assert gold["978"]["word"] == "स्टन्ट"
    assert gold["978"]["phones"] == " ".join(toks) == "s T a n T", (
        "Gold id-978 must match the confirmed value `s T a n T`; got %r"
        % gold["978"]["phones"])


if __name__ == "__main__":
    test_conjunct_final_loan_suffix_joins()
    test_clean_loans_unchanged()
    test_native_conjunct_controls_keep_schwa()
    test_confirmed_stunt_loan_coda()
    print("ALL LOAN-SUFFIX FAMILY + CONTROL CHECKS PASS.")
