# -*- coding: utf-8 -*-
"""
nspc — Nepali Speech Phones Kit.

Public API (single production path):
  phonemize_word(word, prev=None, nxt=None, mode='default')
  phonemize_text(text, mode='default', formal=False)

Both go through nspc.core.text (the one shared pipeline: normalization ->
tokenization -> occurrence context -> CLR -> lexicon/rules -> canonical
phones), used by the CLI, the validation tools, and the tests alike.
"""
from ._version import __version__
from .core.text import phonemize_text, phonemize_word

__all__ = ["phonemize_text", "phonemize_word", "__version__"]
