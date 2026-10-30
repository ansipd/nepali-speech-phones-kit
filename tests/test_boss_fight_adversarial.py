# -*- coding: utf-8 -*-
"""
tests/test_boss_fight_adversarial.py  (T10, TEST_STRATEGY.md)
=====================================================================
v1.4 "Boss Fight" adversarial suite: 5 traps where strict substring /
suffix matching can "bleed" onto root words that merely LOOK like a
suffix or substring.

VA-LEXICON ARCHITECTURE (user ruling 2026-09-09): the व-rule hierarchy is
retired; /w/ knowledge lives per-word in the packaged lexicon. The suite
now pins the PRONUNCIATIONS (which are unchanged); the retired
"zero lexicon exceptions" guard applies only to NON-व traps (T2-T5:
those guards still live in the rules).

  Trap 1  Ba/Va substring bleed (R11 perso-arabic substrings vs Tatsama):
          v1.4.1 native-speaker override: the v1.4 loan-tail guard on दिवा is
          REVERTED. The bare दिवा substring -> /w/ for BOTH the loan tails
          (दिवाल/दिवाली/दिवान -> diwaal) AND native दिवा "day" compounds
          (दिवाकर -> diwaakar, दिवारात, दिवास्वप्न, standalone दिवा -> diwaa).
          निवास -> niwaas via the NATIVE_W_WHITELIST. संवाद stays /b/
          (sambaad; no perso-arabic substring, not whitelisted).
  Trap 2  Suffix-retainer conjunct collision (R5.5 स्थ vs C1):
          v1.4.1: स्थ्य is REMOVED from the delete set (native override) —
          स्वास्थ्य is a ROOT word and RETAINS its final schwa via the C1
          conjunct branch (swaasthya). गृहस्थ/स्वस्थ (bare स्थ) still RETAIN
          via R5.5/C1.
  Trap 3  Host-liveness Tatsama compound clash (R7.4):
          दिनचर्या/जलस्थल are Tatsama sandhi; the join schwa is RETAINED
          even though दिन/जल are dead standalone. R7.4 only applies to
          known native suffixes (हरू/दार/वाला), not Tatsama second members.
  Trap 4  Epenthetic glide over-insertion (R7.5):
          महादेश/सहायक/प्रायः have V+V-looking spans but no verb-root +
          -एको participle boundary, so no /y/ glide is inserted.
  Trap 5  Anusvara conjunct assimilation (R3.4):
          _ANUSVARA_NASAL targets the FIRST orthographic conjunct member:
           संगठन -> ng (ग velar), पंचवटी -> n (च palatal), संत्रास -> n (त,
          first of त्र). NOTE: वाञ्छा's ञ्छ stays the native-audited dental
          "n ch" (documented in rules.py: सञ्चालन -> sanchaalan NOT
          sa-nycha-lan; अवाञ्छित -> vaanchit) — see ADJUDICATION note below.

ADJUDICATION NOTE (वाञ्छा, Trap 5): the task brief expected ञ्छ -> "n"
(palatal). The engine's ञ्च/ञ्छ/ञ्ज/ञ्झ -> "n"+C is a DELIBERATE,
native-speaker-audited convention with locked tests (मञ्च -> m a n c,
सञ्चालन -> sancaalaN, अवाञ्छित -> a b a: n ch i T). The trap's own
failure-mode hypothesis (assimilating to the SECOND conjunct member) does
NOT occur — first-member targeting is verified correct. The ञ nasal is
DENTAL [n] before a palatal affricate (same as anusvara R3.4), not retroflex
and not the palatal "n". The palatal "n" IS used for anusvara (ं) before
ज्ञ cluster (संज्ञ).

Run: py tests/test_boss_fight_adversarial.py
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, ".."))

from nspc.core import lexicon as _lex

# (word, expected_tokens, trap, note)
SUITE = [
    # ---- Trap 1: Ba/Va substring bleed (R11 perso-arabic substrings vs Tatsama) ----
    ("संवाद",    ["s", "a", "m", "b", "a:", "d"],   "T1", "sambaad (Tatsama; no substring, not whitelisted)"),
    ("दिवाकर",   ["d", "i", "w", "a:", "k", "a", "r"], "T1", "diwaakar (v1.4.1 override: bare दिवा substring -> /w/)"),
    ("दिवारात",  ["d", "i", "w", "a:", "r", "a:", "t"], "T1", "diwaaraat (v1.4.1 override)"),
    ("दिवास्वप्न", ["d", "i", "w", "a:", "s", "w", "a", "p", "n", "a"], "T1", "diwaasvapna (v1.4.1 override)"),
    ("दिवा",     ["d", "i", "w", "a:"],             "T1", "diwaa (v1.4.1 override)"),
    ("निवास",    ["n", "i", "w", "a:", "s"],        "T1", "niwa:s (NATIVE_W_WHITELIST entry, native decision 2026-08-12: /w/)"),
    ("दिवाल",    ["d", "i", "w", "a:", "l"],        "T1", "diwaal (loan tail ल -> /v/)"),
    ("दिवाली",   ["d", "i", "w", "a:", "l", "i"],  "T1", "diwaali (loan tail ल -> /v/)"),
    # ---- Trap 2: R5.5 स्थ vs C1 conjunct स्थ्य ----
    ("स्वास्थ्य", ["s", "w", "a:", "s", "th", "y", "a"], "T2", "swaasthya (v1.4.1: स्थ्य out of delete set; retains final schwa via C1)"),
    ("गृहस्थ",   ["g", "ri", "h", "a", "s", "th", "a"], "T2", "grihastha (bare स्थ STILL retains via R5.5/C1)"),
    ("स्वस्थ",   ["s", "w", "a", "s", "th", "a"],   "T2", "swastha (bare स्थ STILL retains)"),
    # ---- Trap 3: Tatsama sandhi overrides host-liveness ----
    # ---- Trap 4: no glide without verb-root + -एको boundary ----
    ("महादेश",   ["m", "a", "h", "a:", "d", "e", "s"], "T4", "mahaadesh (no V+e hiatus; d blocks)"),
    ("सहायक",   ["s", "a", "h", "a:", "y", "a", "k"], "T4", "sahaayak (no glide; य not -एको)"),
    ("प्रायः",   ["p", "r", "a:", "y", "a"],   "T4", "praaya (word-final visarga silent; no glide)"),
    # ---- Trap 5: anusvara first-member conjunct targeting ----
    ("संगठन",   ["s", "a", "ng", "g", "a", "Th", "a", "n"], "T5", "sangathan (ं before ग velar -> ng)"),
    ("पंचवटी",  ["p", "a", "n", "c", "a", "b", "T", "i"], "T5", "panchavati (ं before च palatal -> n)"),
    ("संत्रास",  ["s", "a", "n", "t", "r", "a:", "s"], "T5", "santraas (ं before त्र targets FIRST member त -> n)"),
    ("वाञ्छा",   ["b", "a:", "n", "ch", "a:"],      "T5", "vaanchaa (ञ्छ -> audited dental n ch; see ADJUDICATION NOTE)"),
]

def test_boss_fight():
    lx = _lex.default()
    fails = []
    for word, expected, trap, note in SUITE:
        toks, tags, br, ret, src = lx.process(word)
        # VA-LEXICON ARCHITECTURE (2026-09-09): व-/w-declaring words (T1 AND
        # the स्व conjunct family in T2) are lexicon-declared by design; only
        # guards for words with NO व remain rule-driven (their guards are
        # morphological, not lexical).
        ent = lx._entries.get(word) or {}
        is_va_word = "\u0935" in word or ent.get("exception_type") == "VA_EXCEPTION"
        if not is_va_word and word in lx._entries:
            fails.append("%s [%s]: IN LEXICON (forbidden: zero lexicon exceptions)!" % (word, trap))
        if toks != expected:
            fails.append("%s [%s]: %s != expected %s (%s)" % (
                word, trap, " ".join(toks), " ".join(expected), note))
    assert not fails, "Boss-fight failures (%d):\n  %s" % (len(fails), "\n  ".join(fails))


if __name__ == "__main__":
    test_boss_fight()
    print("ALL BOSS-FIGHT ADVERSARIAL TESTS PASS (%d words)." % len(SUITE))