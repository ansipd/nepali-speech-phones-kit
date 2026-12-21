"""Bounded case-marker confirmation must match all independent components."""
from tools.automation_review import StructuralReviewer


def pronounces(word):
    return {
        "नेपाल": "n e p a: l",
        "मा": "m a:",
        "ले": "l e",
        "नेपालमा": "n e p a: l m a:",
        "नेपालले": "n e p a: l l e",
        "अंग्रेजीमा": "a ng g r e j i m a:",
    }.get(word, "n a: m")


def test_authoritative_host_with_matching_case_marker_is_a_bounded_keep():
    reviewer = StructuralReviewer({}, phonemize=pronounces,
                                   case_hosts={"नेपाल": "n e p a: l"})
    row = reviewer.review("नेपालमा")
    assert row["verdict"] == "KEEP"
    assert row["ruled_by"] == "automatic_rule_review"
    assert row["source"] == "gold_host=नेपाल;marker=मा"
    assert "not a human listening verdict" in row["note"]


def test_unknown_host_is_never_promoted_from_case_shape():
    reviewer = StructuralReviewer({}, phonemize=pronounces,
                                   case_hosts={"नेपाल": "n e p a: l"})
    assert reviewer.review("अंग्रेजीमा")["verdict"] == "HOLD"


def test_existing_composition_confirmation_unchanged_without_case_optin():
    anchors = {"नेपाल": "n e p a: l", "ले": "l e"}
    row = StructuralReviewer(anchors, phonemize=pronounces).review("नेपालले")
    assert row["verdict"] == "KEEP"
    assert row["source"] == "host=नेपाल;suffix=ले"


def test_known_host_with_conflicting_case_reading_stays_quarantined():
    reviewer = StructuralReviewer({}, phonemize=lambda _: "n e p a l a",
                                   case_hosts={"नेपाल": "n e p a: l"})
    assert reviewer.review("नेपालमा")["verdict"] == "HOLD"
