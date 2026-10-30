# -*- coding: utf-8 -*-
"""`tools/oov_auto_resolve.py` must refuse a Gold typo at intake.

2026-09-29. This resolver writes `LEXICAL_PRONUNCIATION` rows
(`is_irregular_sandhi`, `sanctioned_conjunct`) -- a NON-exempt exception type --
and was the LAST ingest path without a typo guard. A scraped one-medial-matra
typo of a Gold word would therefore be appended, tripping
`tests/test_typo_guard.py::test_lexicon_holds_no_unexempted_typo_rows`, which
rejects the WHOLE batch and rolls it back -- the exact failure that silently
killed the tatsama resolver (`1058441`).

`test_typo_guard.py` drives `apply_oov_attemptB.py`; nothing drove this path, so
this file closes that gap. The resolver's real `main()` is exercised in
`--dry-run` (no gate, no write) via a subprocess.
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools import typo_guard as tg                        # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")


def _synthetic_typo():
    """A Gold word with one MEDIAL matra dropped -> (typo, gold).

    Synthesised, not hard-coded: the guard fires only on words absent from Gold
    AND the lexicon, so a literal fixture rots as the registry grows. (Same
    reasoning as `test_typo_guard._synthetic_typo`.)
    """
    gold = tg.load_gold()
    lx_words = set()
    with io.open(LEX, encoding="utf-8-sig") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 9 and p[0].strip():
                lx_words.add(p[0].strip())
    for g in sorted(gold):
        for i in range(len(g) - 1):                 # medial only
            if g[i] in tg.MATRAS:
                c = g[:i] + g[i + 1:]
                if c and c not in gold and c not in lx_words \
                        and tg.typo_of(c) == g:
                    return c, g
    raise AssertionError("could not synthesise a typo fixture")


def _run_dry(batch_path):
    """Drive the real resolver; no gate, no lexicon write."""
    env = dict(os.environ)
    env["TMPDIR"] = os.path.join(ROOT, ".pytest_tmp")
    return subprocess.run(
        [sys.executable, "tools/oov_auto_resolve.py",
         "--batch", batch_path, "--tag", "test_typo_oov", "--dry-run"],
        capture_output=True, text=True, cwd=ROOT, env=env)


def test_oov_resolver_holds_a_gold_typo(tmp_path):
    """The typo must be HELD (routed to review), never appended."""
    typo, gold = _synthetic_typo()

    batch = str(tmp_path / "oov_typo_batch.tsv")
    with io.open(batch, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tGenerated_Phones\tFlag_Reason_Category\n")
        # Gold_Pattern_Mismatch forces the non-exempt LEXICAL_PRONUNCIATION
        # branch regardless of the fixture's spelling, so the guard is always
        # the thing under test -- never an accidental LOANWORD exemption.
        fh.write("%s\tk a r i\tGold_Pattern_Mismatch\n" % typo)

    r = _run_dry(batch)
    assert r.returncode == 0, r.stderr[-800:]
    assert "new lexicon rows : 0" in r.stdout, (
        "the typo %r was appended -- the guard is not wired into the OOV "
        "resolver:\n%s" % (typo, r.stdout))
    assert "typo of Gold %s" % gold in r.stdout, (
        "the colliding Gold word %r was not reported:\n%s" % (gold, r.stdout))


def test_oov_resolver_dry_run_is_side_effect_free(tmp_path):
    """--dry-run must not touch the lexicon or write a backup."""
    typo, _g = _synthetic_typo()
    lex_before = os.path.getsize(LEX)

    batch = str(tmp_path / "oov_typo_batch2.tsv")
    with io.open(batch, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tGenerated_Phones\tFlag_Reason_Category\n")
        fh.write("%s\tk a r i\tGold_Pattern_Mismatch\n" % typo)

    r = _run_dry(batch)
    assert r.returncode == 0, r.stderr[-800:]
    assert os.path.getsize(LEX) == lex_before, "dry-run modified the lexicon"
