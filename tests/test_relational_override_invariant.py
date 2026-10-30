# -*- coding: utf-8 -*-
"""
tests/test_relational_override_invariant.py
==========================================
F-1 fix (2026-09-15 exhaustive audit): a RELATIONAL host that carries an exact
lexicon TOKEN_OVERRIDE must be realized embedded exactly as it is standalone.

    phones(host) + phones(element) == phones(host + element)

Before the fix, `composition.relational_host_realization` fell straight to
`rules.segment` for every non-activated host, so an exact override (e.g.
जनता = janata:) was silently dropped inside जनताप्रति (rule path jan-ta:),
violating the standalone == embedded invariant.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core import lexicon as _lex      # noqa: E402

# (host, relational element) where the host has an exact lexicon override.
CASES = [
    ("भावना", "प्रति"),
    ("सम्भावना", "बारे"),
    ("जनता", "प्रति"),
    ("अफवाह", "बारे"),
    ("समूह", "प्रति"),
    ("तह", "अन्तर्गत"),
    ("गृह", "बारे"),
]


def _p(lx, w):
    return " ".join(lx.process(w)[0])


def test_relational_host_override_is_embedded_identically():
    lx = _lex.default()
    bad = []
    for host, el in CASES:
        standalone = _p(lx, host)
        element = _p(lx, el)
        compound = _p(lx, host + el)
        if standalone + " " + element != compound:
            bad.append((host + el, standalone, element, compound))
    assert not bad, (
        "relational host is not realized identically standalone vs embedded "
        "(F-1 regression): %s" % bad)
