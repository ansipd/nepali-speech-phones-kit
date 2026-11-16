# -*- coding: utf-8 -*-
"""Dated guard: word-specific /b/ -> /w/ exceptions are NOT fold authorities.

2026-11-12 proposal audit found a real leak in the otherwise read-only v4
promotion adapter. The finder mechanically folds long/short I (ी -> ि), which
grouped ``विक`` (live ``b i k``) with ``वीक`` (governed NATIVE VA_EXCEPTION
``w i k``) and emitted a DIRECT_AUTHORITY proposal ``विक -> w i k``. That would
have imported a word-specific /w/ declaration into a different surface form
through a vowel fold -- a de facto systemic व -> /w/ rule, forbidden by the
owner ruling 2026-11-07/08 ("every /w/ is lexicon-declared, one row per
word"). The adapter now HOLDs such authorities.

No owner involvement, no Gold edit, no lexicon edit, no engine rule: this is a
deny-only provenance check. Pure tests except the CLI one, which is read-only.
"""
import hashlib
import io
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools import full_population_finder as finder       # noqa: E402
from tools import repetition_ledger as ledger_mod        # noqa: E402
from tools import repetition_promote as promote          # noqa: E402

POLICY = finder.load_policy()
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")

WIK = "\u0935\u093f\u0915"                    # विक
WEEK = "\u0935\u0940\u0915"                   # वीक
MAJBUT_LONG = "\u092e\u091c\u092c\u0942\u0924"   # मजबूत
MAJBUT = "\u092e\u091c\u092c\u0941\u0924"        # मजबुत
SHAPE_I = "FOLD:LONG_SHORT_I"
SHAPE_U = "FOLD:LONG_SHORT_U"


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def row(word, reading, target, authority, shape, classes,
        verdict="AUTO_FIX", reason="ATTESTED_AUTHORITY", freq="5",
        known="CORPUS_ONLY"):
    return dict(word=word, reading=reading, target=target,
                authority=authority, verdict=verdict, reason=reason,
                shape=shape, group=word, classes=classes, freq=freq,
                known=known)


def write_rows(path, rows):
    cols = ("word", "reading", "target", "authority", "verdict", "reason",
            "shape", "group", "classes", "freq", "known")
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# " + "\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join(str(r.get(c, "")) for c in cols) + "\n")
    return path


def test_live_lexicon_marks_week_as_word_specific_and_majbut_as_gold_derived():
    meta = promote.load_authority_meta(LEX)
    assert meta[WEEK]["exception_type"] == "VA_EXCEPTION"
    assert meta[WEEK]["phenomenon"] == "va:b->w"
    assert promote.is_word_specific_exception(WEEK, meta) is True
    assert promote.is_word_specific_exception(MAJBUT, meta) is False
    assert promote.is_word_specific_exception("no-such-word", meta) is False


def test_va_authority_is_hard_denied_even_with_a_forged_auto_fix():
    bad = row(WIK, "b i k", "w i k", WEEK, SHAPE_I, "LONG_SHORT_I")
    meta = {WEEK: dict(exception_type="VA_EXCEPTION",
                       phenomenon="va:b->w")}
    proposals, waiting = promote.select([bad], ledger_mod.empty(), POLICY,
                                        meta)
    assert proposals == [], "a /b/ -> /w/ leap is not a vowel fold"
    assert [w["reason"] for w in waiting] == [
        promote.WORD_SPECIFIC_DENY]

    # The same row with a neutral authority WOULD be admissible: the deny is
    # about provenance, not a blanket ban on LONG_SHORT_I proposals.
    good = row(WIK, "b i k a", "b i k", "neutral", SHAPE_I, "LONG_SHORT_I")
    p2, _ = promote.select([good], ledger_mod.empty(), POLICY, meta)
    assert len(p2) == 1 and p2[0]["tier"] == "DIRECT_AUTHORITY"

    # Even with a neutral authority, a /b/ -> /w/ leap or a schwa ADD is not
    # a mechanical spelling fold. No verdict may bypass this deny.
    leap = row(WIK, "b i k", "w i k", "neutral", SHAPE_I, "LONG_SHORT_I")
    p3, w3 = promote.select([leap], ledger_mod.empty(), POLICY, meta)
    assert p3 == []
    assert w3[0]["reason"] == "HARD_DENY:DELTA_OTHER_PHONEMIC_CHANGE"
    add = row(WIK, "b i k", "b i k a", "neutral", SHAPE_I, "LONG_SHORT_I")
    p4, w4 = promote.select([add], ledger_mod.empty(), POLICY, meta)
    assert p4 == []
    assert w4[0]["reason"] == "HARD_DENY:DELTA_SCHWA_ADD_ONLY"


def test_repetition_tier_is_also_guarded():
    led = ledger_mod.empty()
    ledger_mod.update(led, "c1", {SHAPE_I: 4}, POLICY)
    ledger_mod.update(led, "c2", {SHAPE_I: 4}, POLICY)
    assert led["shapes"][SHAPE_I]["batch_candidate"] is True
    hold = row(WIK, "b i k", "w i k", WEEK, SHAPE_I, "LONG_SHORT_I",
               verdict="HOLD", reason="BELOW_FREQ_THRESHOLD", freq="1")
    meta = {WEEK: dict(exception_type="VA_EXCEPTION",
                       phenomenon="va:b->w")}
    proposals, waiting = promote.select([hold], led, POLICY, meta)
    assert proposals == [], "repetition never overrides a hard deny"
    assert waiting[0]["reason"] == promote.WORD_SPECIFIC_DENY


def test_summary_reports_the_deny_and_never_emits_a_rule():
    bad = row(WIK, "b i k", "w i k", WEEK, SHAPE_I, "LONG_SHORT_I")
    meta = {WEEK: dict(exception_type="VA_EXCEPTION",
                       phenomenon="va:b->w")}
    p, w = promote.select([bad], ledger_mod.empty(), POLICY, meta)
    s = promote.build_summary([bad], p, w, ledger_mod.empty(), POLICY)
    assert s["word_specific_exception_denies"] == 1
    assert s["authority_exception_denylist"] == ["VA_EXCEPTION"]
    assert s["authority_phenomenon_denylist"] == ["va:b->w"]
    assert s["systemic_rule_emitted"] is False
    assert s["writes_to_gold_or_lexicon"] is False


def test_cli_default_lexicon_denies_week_and_keeps_gold_attested_majbut(tmp_path):
    rows = [
        row(WIK, "b i k", "w i k", WEEK, SHAPE_I, "LONG_SHORT_I"),
        row(MAJBUT_LONG, "m a j a b u t", "m a j b u t", MAJBUT,
            SHAPE_U, "LONG_SHORT_U"),
    ]
    cand = write_rows(str(tmp_path / "candidates.tsv"), rows)
    led_path = str(tmp_path / "ledger.json")
    with io.open(led_path, "w", encoding="utf-8") as fh:
        json.dump(ledger_mod.empty(), fh)
    out = str(tmp_path / "proposals.tsv")
    summary = str(tmp_path / "summary.json")

    before = (sha(GOLD), sha(LEX))
    p = subprocess.run(
        [sys.executable, "tools/repetition_promote.py",
         "--candidates", cand, "--ledger", led_path,
         "--out", out, "--summary", summary],
        cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert (sha(GOLD), sha(LEX)) == before, "CLI mutated Gold or lexicon"

    with io.open(out, encoding="utf-8") as fh:
        lines = [ln.rstrip("\r\n") for ln in fh if not ln.startswith("#")]
    assert len(lines) == 1, lines
    assert lines[0].split("\t")[0] == MAJBUT_LONG
    with io.open(summary, encoding="utf-8") as fh:
        s = json.load(fh)
    assert s["proposals"] == 1 and s["direct_authority"] == 1
    assert s["word_specific_exception_denies"] == 1
    assert s["waiting_reasons"].get(promote.WORD_SPECIFIC_DENY) == 1


def test_gold_compound_stem_blocks_cross_lexeme_schwa_deletion():
    """Cycle 3 guard: Gold इष्टमित्र proves इष्ट keeps its final /a/.

    ``ईस्ट`` is the English "East" spelling in Gold; ``इष्ट`` ("desired") is a
    distinct native lexeme. A mechanical ष्ट->स्ट fold must not delete the
    schwa that Gold attests inside इष्टमित्र. This is a DENY-ONLY check.
    """
    bad = row("\u0907\u0937\u094d\u091f", "i s T a", "i s T",
              "\u0908\u0938\u094d\u091f", "FOLD:SHT_ST", "LONG_SHORT_I|SHT_ST")
    gold = {"\u0907\u0937\u094d\u091f\u092e\u093f\u0924\u094d\u0930":
            "i s T a m i t r a", "\u0908\u0938\u094d\u091f": "i s T"}
    proposals, waiting = promote.select([bad], ledger_mod.empty(), POLICY,
                                        {}, gold)
    assert proposals == []
    expected = (promote.GOLD_COMPOUND_DENY + ":" +
                "\u0907\u0937\u094d\u091f\u092e\u093f\u0924\u094d\u0930")
    assert waiting[0]["reason"] == expected, waiting
    s = promote.build_summary([bad], proposals, waiting,
                              ledger_mod.empty(), POLICY)
    assert s["gold_compound_denies"] == 1

    # A neutral candidate with no Gold compound stem is still admissible.
    good = row("\u092a\u0947\u0937\u094d\u091f", "p e s T a", "p e s T",
               "\u092a\u0947\u0938\u094d\u091f", "FOLD:SHT_ST", "SHT_ST")
    p2, w2 = promote.select([good], ledger_mod.empty(), POLICY, {},
                            {"\u0908\u0938\u094d\u091f": "i s T"})
    assert len(p2) == 1 and p2[0]["tier"] == "DIRECT_AUTHORITY", (p2, w2)
    assert w2 == []
