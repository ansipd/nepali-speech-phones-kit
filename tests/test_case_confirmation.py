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


def relational_pronouncer(word):
    return {"वर्ष": "b a r s a", "भित्र": "bh i t r a", "वर्षभित्र": "b a r s a bh i t r a",
            "नेपालतिर": "n e p a: l t i r a"}.get(word, "t i r a")


def test_curated_relational_marker_requires_exact_host_plus_marker_phones():
    reviewer = StructuralReviewer({}, phonemize=relational_pronouncer,
                                   case_hosts={"वर्ष": "b a r s a"})
    assert reviewer.review("वर्षभित्र")["verdict"] == "KEEP"


def test_frozen_target_is_not_automatically_added_to_training():
    reviewer = StructuralReviewer({}, phonemize=relational_pronouncer,
                                   case_hosts={"नेपाल": "n e p a: l"},
                                   heldout={"नेपालतिर"})
    row = reviewer.review("नेपालतिर")
    assert row["verdict"] == "HOLD"
    assert "held-out" in row["note"]
