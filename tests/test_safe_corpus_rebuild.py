"""Fault-boundary tests for derived corpus generation, not pronunciation labels."""
import csv
import json
from pathlib import Path

import pytest

from tools import safe_corpus_rebuild as safe


def fixture_root(tmp_path):
    root = tmp_path / "root"
    (root / "data/gold").mkdir(parents=True)
    (root / "data/verified").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "data/gold/gold.tsv").write_text('G1\tgold_one\tg o l d\nG2\tgold_two\tg o l d\nG3\tprotected_break\tp r o\n', encoding="utf-8")
    (root / "data/gold/gold_extended.tsv").write_text("PREVIOUS_COMPLETE_DATASET\n", encoding="utf-8")
    (root / "tools/build_gold_extended.py").write_text("def phones(word):\n    return word\n", encoding="utf-8")
    return root


DRIVER = safe.CHILD_DRIVER + r'''
def _build():
    with open(b.OUT, 'w', encoding='utf-8') as file:
        file.write('word\tphones\n')
        for word in ('gold_one', 'ordinary_one', 'ordinary_two', 'protected_break'):
            p = b.phones(word)
            if p:
                file.write(word + '\t' + p + '\n')
b._build_gold_extended = _build
b._build_gold_extended()
print('CHILD_BUILD_COMPLETE', flush=True)
'''


PROBING_BUILDER = r'''
import os, sys
def phones(word):
    if os.environ.get('NSPC_TEST_FATAL_WORD') == word:
        sys.exit(-1073741819)
    return word
'''


def test_headerless_gold_remains_protected(tmp_path):
    root = fixture_root(tmp_path)
    assert {'gold_one', 'gold_two', 'protected_break'} <= safe.protected_words(root)


def test_unverified_native_fault_is_held_and_rebuilt_without_a_reading(tmp_path, monkeypatch):
    root = fixture_root(tmp_path)
    (root / 'tools/build_gold_extended.py').write_text(PROBING_BUILDER, encoding='utf-8')
    monkeypatch.setenv('NSPC_TEST_FATAL_WORD', 'ordinary_two')
    output_gold = (root / 'data/gold/gold.tsv').read_bytes()
    safe.rebuild(root, driver=DRIVER, timeout=30)
    assert (root / 'data/gold/gold.tsv').read_bytes() == output_gold
    expanded = (root / 'data/gold/gold_extended.tsv').read_text(encoding='utf-8')
    assert 'ordinary_one' in expanded
    assert 'ordinary_two' not in expanded
    with (root / safe.QUARANTINE_RELATIVE).open(encoding='utf-8') as file:
        rows = list(csv.DictReader(file, delimiter='\t'))
    assert len(rows) == 1
    assert rows[0]['word'] == 'ordinary_two'
    assert rows[0]['verdict'] == 'HOLD'
    assert 'reading' not in rows[0]


def test_protected_gold_fault_never_becomes_quarantined(tmp_path, monkeypatch):
    root = fixture_root(tmp_path)
    (root / 'tools/build_gold_extended.py').write_text(PROBING_BUILDER, encoding='utf-8')
    monkeypatch.setenv('NSPC_TEST_FATAL_WORD', 'protected_break')
    with pytest.raises(RuntimeError, match='protected Gold/reviewed'):
        safe.rebuild(root, driver=DRIVER, timeout=30)
    assert not (root / safe.QUARANTINE_RELATIVE).exists()
    assert (root / 'data/gold/gold_extended.tsv').read_text(encoding='utf-8') == 'PREVIOUS_COMPLETE_DATASET\n'


def test_explicit_ruling_is_protected(tmp_path):
    root = fixture_root(tmp_path)
    (root / 'data/verified/review_ledger.tsv').write_text('word\tverdict\nowner_decision\tKEEP\nunknown\tHOLD\n', encoding='utf-8')
    assert 'owner_decision' in safe.protected_words(root)
    assert 'unknown' not in safe.protected_words(root)


def test_normal_errors_do_not_get_disguised_as_native_quarantine(tmp_path):
    root = fixture_root(tmp_path)
    driver = "raise ValueError('ordinary-programming-error')"
    with pytest.raises(RuntimeError, match='ordinary-programming-error'):
        safe.rebuild(root, driver=driver, timeout=30)
    assert not (root / safe.QUARANTINE_RELATIVE).exists()
    assert (root / 'data/gold/gold_extended.tsv').read_text(encoding='utf-8') == 'PREVIOUS_COMPLETE_DATASET\n'
