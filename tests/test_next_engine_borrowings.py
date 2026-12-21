"""Focused evidence for the second bounded backport, not generic loan rules."""
import json

from nspc.core.mixed_script import transliterate_roman
from nspc.core.text import phonemize_text


def rd(text):
    return [" ".join(r["phones"].split()) for r in phonemize_text(text)]


def test_bare_loan_readings_stay_exact():
    assert rd("feedback") == ["ph i D b y a: k"]
    assert rd("deadline") == ["D e D l a: i n"]


def test_confirmed_loan_stems_keep_clusters_when_inflected():
    cases = {
        "feedbackहरू": ["ph i D b y a: k", "h a r u"],
        "feedbackमा": ["ph i D b y a: k", "m a:"],
        "feedbackलाई": ["ph i D b y a: k", "l a: i"],
        "deadlineहरू": ["D e D l a: i n", "h a r u"],
        "deadlineमा": ["D e D l a: i n", "m a:"],
        "deadlineमा हुनुपर्छ": ["D e D l a: i n", "m a:", "h u n u p a r ch a"],
    }
    for text, expected in cases.items():
        assert rd(text) == expected, text


def test_unknown_roman_inflection_is_not_overgeneralized():
    from nspc.core.mixed_script import _split_confirmed_loan_inflection
    assert _split_confirmed_loan_inflection("feedbackहरू") == "फिडब्याक हरू"
    assert _split_confirmed_loan_inflection("sectionहरू") is None
    assert _split_confirmed_loan_inflection("nagarहरू") is None
    assert transliterate_roman("feedback") == "फिडब्याक"


def test_punctuation_and_pause_metadata_preserved():
    text = "नगर,गएर सहेन; तरेन हैन—अझै ठीक छ। जब?"
    out = phonemize_text(text)
    assert [(r["punct_after"], r["pause"]) for r in out] == [
        (",", "short"), ("", "none"), (";", "short"),
        ("", "none"), ("—", "short"), ("", "none"),
        ("", "none"), ("।", "long"), ("?", "long"),
    ]
    assert all(not any(p in r["phones"] for p in ",;।—?") for r in out)
    assert all(" ".join(r["phones"].split()) ==
               " ".join(next(x["phones"] for x in phonemize_text(r["text"])).split())
               for r in out[:3])
    json.dumps(out, ensure_ascii=False)


def test_sentence_and_adjacent_punctuation_remain_compatible():
    out = phonemize_text("तिमी सुनको आवाज सुन। (गर), feedbackहरू!")
    s = [(r["text"], r["sentence_id"], r["punct_after"], r["pause"]) for r in out]
    assert s[3] == ("सुन", 0, "।", "long")
    assert s[4][:2] == ("गर", 1)
    assert s[4][2:] == ("),", "short")
    # Current bounded suffix punctuation is outside the token, as before.
    assert out[-1]["text"] in ("feedbackहरू", "फिडब्याक", "हरू")
    assert out[-1]["pause"] == "long"
    assert out[4]["prev"] is None


def test_punctuation_after_number_and_empty_input():
    out = phonemize_text("१०:३०।")
    assert out[-1]["pause"] == "long"
    assert ".join" not in "".join(r["phones"] for r in out)
    assert [r["punct_after"] for r in out][-1] == "।"
    assert phonemize_text("") == []
