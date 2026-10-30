# -*- coding: utf-8 -*-
"""
tests/test_reduplication_symmetry.py
====================================
Exact-copy reduplication symmetry (native ruling 2026-09-19).

A joined X+X reduplication follows the CVC.CVC coda rhythm: the FIRST copy's
final consonant closes (drops its inherent /a/); the SECOND copy must mirror
the first, so a `_DELETE_SCHWA` pair inside the second half must NOT fire.
The (ठ,म) काठमाडौं pair previously broke ठमठम -> "Th a m Th m"; the symmetry
guard yields "Th a m Th a m" (matching खलखल / झमझम).
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nspc.core.rules import g2p  # noqa: E402

SYMMETRIC = {
    "ठमठम": "Th a m Th a m",   # the fix: (ठ,म) must not fire on the 2nd ठ
    "खलखल": "kh a l kh a l",
    "झमझम": "jh a m jh a m",
    "थरथर": "th a r th a r",
    "सरसर": "s a r s a r",
    "कलकल": "k a l k a l",
    "चकचक": "c a k c a k",
    "हरहर": "h a r h a r",
    "घरघर": "gh a r gh a r",
    "बारबार": "b a: r b a: r",
    "टुकुटुकु": "T u k u T u k u",
}


def test_exact_reduplication_symmetry():
    fails = []
    for w, want in SYMMETRIC.items():
        toks, _, _ = g2p(w)
        got = " ".join(toks)
        if got != want:
            fails.append("%s: got %s, expected %s" % (w, got, want))
    assert not fails, "reduplication symmetry regressed: %s" % fails


def test_kaathmaadau_pair_still_fires():
    """The (ठ,म) coda pair must still delete in the non-reduplicative
    काठमाडौं — the symmetry guard is scoped to exact copies only."""
    toks, _, _ = g2p("काठमाडौं")
    assert " ".join(toks) == "k a: Th m a: D au~", " ".join(toks)
