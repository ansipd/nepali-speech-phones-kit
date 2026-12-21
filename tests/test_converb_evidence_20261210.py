# -*- coding: utf-8 -*-
"""2026-12-10: corpus-evidenced -ेर/-एर converb retention.

Owner ruling: an inflected verb keeps the final /a/ of its -एर absolutive
(गरेर = g a r e r a), while non-inflected nouns ending in -ेर delete it
(उमेर = u m e r). The engine now recognises a verb stem when the accumulated
crawl attests at least two DIFFERENT finite/participial endings for it
(nspc/data/converb_stems.tsv), so dead-final stems such as सिक्/माग् no
longer lose the absolutive /a/.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from nspc.core.text import phonemize_word  # noqa: E402
from nspc.core.u5_reference import converb_evidence  # noqa: E402


def _ph(w):
    return " ".join(phonemize_word(w)["phones"].split())


def test_evidence_file_is_loaded():
    ev = converb_evidence()
    assert len(ev) > 500
    assert "सिक" in ev
    assert "माग" in ev


def test_dead_final_converbs_keep_final_a():
    # stems written with a virama used to fall through to the loan-coda DELETE
    assert _ph("सिकेर") == "s i k e r a"
    assert _ph("मागेर") == "m a: g e r a"
    assert _ph("उकालेर") == "u k a: l e r a"
    assert _ph("थालेर") == "th a: l e r a"


def test_live_final_converbs_still_keep_final_a():
    assert _ph("गरेर") == "g a r e r a"
    assert _ph("देखेर") == "d e kh e r a"
    assert _ph("सुनेर") == "s u n e r a"


def test_bare_er_nouns_still_delete():
    # Gold-pinned nouns: the -ेर is part of the noun, not an absolutive
    assert _ph("फेर") == "ph e r"
    assert _ph("बेर") == "b e r"
    assert _ph("सेर") == "s e r"
    assert _ph("घेर") == "gh e r"
    assert _ph("उमेर") == "u m e r"
    assert _ph("शमशेर") == "s a m s e r"
    assert _ph("अजमेर") == "a j a m e r"


def test_loans_still_delete():
    assert _ph("सफ्टवेर") == "s a ph T a w e r"
    assert _ph("मानवत्तेर") == "m a: n w a t t e r"
