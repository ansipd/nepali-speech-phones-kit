# -*- coding: utf-8 -*-
"""Owner ruling 2026-12-05 — corrupt words are not lexical items.

पर्च्डले (OCR/typo artifact) is ruled CORRUPT. It must never be pinned
into Gold/the lexicon and must never re-enter an audit review pool, where
an agent could mistakenly "pass it as correct".

(कामरू was initially included here, then the owner clarified it is the
Indian place name कामरूप — kamru — and it stays as a governed lexicon row.)

The single source of truth is ``audit/loop/CORRUPT_WORDS.tsv``; the audit
pool builder and the OOV ingester both consult ``tools/corrupt_words.py``.
"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tools import corrupt_words  # noqa: E402

RULED = {"पर्च्डले"}


def _col(path, col):
    out = set()
    with io.open(path, encoding="utf-8") as fh:
        for k, line in enumerate(fh):
            if k == 0 or not line.strip() or line.startswith("#"):
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) > col and p[col].strip():
                out.add(p[col].strip())
    return out


def test_registry_contains_owner_ruled_words():
    assert RULED <= corrupt_words.load()


def test_corrupt_words_are_not_governed():
    gold = _col(os.path.join(ROOT, "data", "gold", "gold.tsv"), 1)
    lex = _col(os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv"), 0)
    assert not (RULED & gold), "corrupt word pinned in Gold"
    assert not (RULED & lex), "corrupt word pinned in the lexicon"


def test_owner_sample_excludes_corrupt_words(tmp_path):
    pool = tmp_path / "pool.txt"
    out = tmp_path / "sample.tsv"
    pool.write_text("\n".join(sorted(RULED | {"नेपाल", "सरकार", "काठमाडौं"})) + "\n",
                    encoding="utf-8")
    subprocess.run([sys.executable,
                    os.path.join(ROOT, "tools", "make_owner_sample.py"),
                    "--pool", str(pool), "--out", str(out),
                    "--random", "20"],
                   cwd=ROOT, check=True, capture_output=True)
    text = out.read_text(encoding="utf-8")
    for word in RULED:
        assert word not in text, "%s leaked into the owner sample" % word
