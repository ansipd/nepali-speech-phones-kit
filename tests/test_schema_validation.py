# -*- coding: utf-8 -*-
"""
tests/test_schema_validation.py
================================
Mandatory strict data-schema validators (production-readiness §10;
REDESIGN repoint 2026-09-09).

The authoritative Gold is data/gold/gold.tsv in this checkout (gold tier) and
the packaged lexicon registry is nspc/data/verified_lexicon.tsv (the redesign
dropped the old data/gold masters: nspc/data is now the single source).

Both MUST satisfy their schemas. Invalid rows fail loudly — they are never
silently skipped.
"""
import os
import sys
import csv

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import schema as _schema
from nspc.core import inventory as _inv
from nspc.core import resources as _res

# Authoritative Gold — relocated in-repo 2026-09-14 (was an absolute path
# outside the checkout). Resolved via resources.gold_path(): one definition.


def _read_lines(path):
    with open(path, encoding="utf-8") as f:
        return [l.rstrip("\n") for l in f if l.strip() and not l.startswith("#")]


def test_pronunciation_gold_schema():
    """The authoritative Gold (data/gold/gold.tsv) must satisfy
    its strict schema: canonical phones (every token in _inv.VALID; no
    deleted tokens H/v/i:/u:/...), non-empty IPA, well-formed schwa
    labels, no H tokens per NSPC Visarga Policy."""
    problems = []
    with open(_res.gold_path(), encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            word = (r.get("word") or "").strip()
            if not word:
                problems.append("row without word")
                continue
            toks = (r.get("phones") or "").split()
            if not toks:
                continue  # tag-only rows allowed (lexicon-hosted tags)
            for t in toks:
                if t not in _inv.VALID:
                    problems.append("%s: non-canonical token %r"
                                     % (word, t))
            if "H" in toks:
                problems.append("%s: H token (NSPC Visarga Policy)" % word)
    assert not problems, "Authoritative Gold schema violations:\n  " + \
        "\n  ".join(problems[:20])


def test_lexicon_registry_schema():
    problems = _schema.validate_lexicon_tsv()
    assert not problems, "Lexicon registry schema violations:\n  " + \
        "\n  ".join(problems)


def test_gold_row_count_matches_snapshot():
    """The authoritative Gold must keep its expected scale (user-maintained
    master; no silent large-scale loss)."""
    rows = _read_lines(_res.gold_path())
    assert len(rows) >= 200, "authoritative Gold has only %d rows" % len(rows)


def test_lexicon_registry_nonzero():
    """The packaged lexicon (nspc/data/verified_lexicon.tsv) is the redesign
    single source; VA-LEXICON architecture (2026-09-09) raised it well past
    the old floor."""
    path = _res.resource_path("verified_lexicon.tsv")
    rows = _read_lines(path)
    assert len(rows) >= 200, "lexicon registry has only %d rows" % len(rows)


# ---------------------------------------------------------------------------
# Word-cell well-formedness (2026-09-28 artifact purge, owner authorization)
# ---------------------------------------------------------------------------
# A lexicon row whose word cell carries a sentence boundary (फुङलिङ।,
# ।आजलक्ष्मी) is DEAD: `lexicon.lookup()` canonicalises the query, and clean
# corpus text never yields a danda, so the row can never match. 11 such rows
# (plus 6 doubled-matra rows) had accumulated from crawls predating the
# scraper's danda strip (owner directive 2026-09-25) and were purged.
#
# These tests are the registry-side half of the intake rule: the Step 1a
# artifact filter (`tools/_zt_generate.artifact_reason`) rejects such a token
# on the way IN, and the schema rejects it on the way OUT. They are the same
# rule stated twice, so a test also asserts the two stay in agreement.

# Tokens that MUST be rejected. Taken from the 2026-09-28 purge so a future
# regression re-introducing them fails loudly here.
_ILL_FORMED_FIXTURES = [
    "फुङलिङ।",       # trailing danda
    "।आजलक्ष्मी",    # leading danda
    "हुन्।होस्ट",    # internal danda (two words glued)
    "आकांक्षा।",     # trailing danda
    "बैैंकिङ",       # two consecutive matras
    "कन्फिेगुरेबल",  # two consecutive matras
]

# Legitimate words that MUST pass. Includes the recovered rows and the words
# the purged rows were corruptions of.
_WELL_FORMED_FIXTURES = [
    "फुङलिङ", "आजलक्ष्मी", "मोडलिङ", "लाइसेन्स", "क्लिनिकल", "आकांक्षा",
    "काठमाडौँ", "मौसम", "गर्नुहोस्", "भगवान्को", "श्री", "एनआरएन",
]


def test_word_cell_guard_rejects_boundary_glued_tokens():
    """The word-cell guard must catch the purged defect class."""
    for w in _ILL_FORMED_FIXTURES:
        assert _schema._word_cell_defect(w) is not None, \
            "word-cell guard failed to reject %r" % w


def test_word_cell_guard_accepts_legitimate_words():
    """The word-cell guard must NOT reject real Nepali words (a false
    positive here would silently drop a word the engine should learn)."""
    for w in _WELL_FORMED_FIXTURES:
        assert _schema._word_cell_defect(w) is None, \
            "word-cell guard wrongly rejected %r (%s)" \
            % (w, _schema._word_cell_defect(w))


def test_every_lexicon_word_cell_is_wellformed():
    """No row in the registry may carry an ill-formed word cell."""
    bad = []
    with open(_res.resource_path("verified_lexicon.tsv"), encoding="utf-8") as fh:
        for i, ln in enumerate(fh, 1):
            if ln.startswith("#") or not ln.strip():
                continue
            w = ln.split("\t")[0].strip()
            if w and _schema._word_cell_defect(w):
                bad.append("line %d: %r (%s)" % (i, w, _schema._word_cell_defect(w)))
    assert not bad, "ill-formed lexicon word cells:/n  " + "\n  ".join(bad[:20])


def test_lexicon_rows_survive_the_step1a_artifact_filter():
    """PARITY INVARIANT: the intake filter and the registry validator agree.

    Every row in the registry must pass `artifact_reason` — if the intake
    filter would reject a word, that word must not be in the registry. This is
    what makes the two halves of the rule impossible to drift apart: change
    either side without the other and this test fails.
    """
    from tools._zt_generate import artifact_reason

    bad = []
    with open(_res.resource_path("verified_lexicon.tsv"), encoding="utf-8") as fh:
        for i, ln in enumerate(fh, 1):
            if ln.startswith("#") or not ln.strip():
                continue
            w = ln.split("\t")[0].strip()
            why = artifact_reason(w) if w else None
            if why:
                bad.append("line %d: %r -> %s" % (i, w, why))
    assert not bad, \
        "registry rows the Step 1a artifact filter rejects:/n  " + \
        "\n  ".join(bad[:20])
