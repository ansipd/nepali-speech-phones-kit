# -*- coding: utf-8 -*-
"""Pure v4 repetition ledger for autonomous candidate finding.

A5 / v4 section 6: recurring shapes must become visible WITHOUT inventing a
rule. This module only records evidence. It never edits the lexicon, never
changes a reading, and never registers a scheduler.

A shape becomes a ``batch_candidate`` only after at least
``repetition_threshold_K`` occurrences across at least ``min_cycles`` distinct
cycle tags. Unsafe fold classes are permanently HOLD. Native fold shapes are
marked as rule candidates that still require a zero-diff full-corpus neutrality
proof; loan / compound / prefix / suffix shapes are BATCH_PIN_ONLY. A systemic
loan rule is forbidden.
"""
import io
import json
import os

LEDGER_VERSION = "NSPC-REPETITION-LEDGER-v1-20261112"


def empty():
    return dict(version=LEDGER_VERSION, cycles=[], shapes={})


def load(path):
    """Load a ledger, or return an empty one. Pure apart from one file read."""
    if not path or not os.path.isfile(path):
        return empty()
    with io.open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("version") != LEDGER_VERSION:
        raise ValueError("unsupported repetition ledger version: %r"
                         % data.get("version"))
    data.setdefault("cycles", [])
    data.setdefault("shapes", {})
    return data


def update(ledger, cycle_tag, shape_counts, policy):
    """Record one cycle's shape counts. Idempotent per cycle tag.

    ``shape_counts`` maps a shape signature to a non-negative occurrence count.
    The returned ledger is the same object, mutated in place, so callers can
    also use the return value.
    """
    if not cycle_tag:
        raise ValueError("a cycle tag is mandatory")
    if cycle_tag in ledger["cycles"]:
        return ledger                      # replay / retry: never double count
    ledger["cycles"].append(cycle_tag)

    k = int(policy["repetition_threshold_K"])
    min_cycles = int(policy["min_cycles"])
    unsafe = set(policy["unsafe_fold_classes"])
    safe = set(policy["safe_fold_classes"])

    for shape, raw_n in shape_counts.items():
        n = int(raw_n)
        if n <= 0:
            continue
        rec = ledger["shapes"].setdefault(
            shape, dict(occurrences=0, cycles={}, batch_candidate=False,
                        reason="NOT_YET_OBSERVED"))
        rec["cycles"][cycle_tag] = n
        rec["occurrences"] = sum(rec["cycles"].values())

        bad = sorted(c for c in unsafe if ("FOLD:" + c) in shape)
        if bad:
            rec["batch_candidate"] = False
            rec["reason"] = "UNSAFE_FOLD_CLASS:" + ",".join(bad)
            continue
        if len(rec["cycles"]) < min_cycles or rec["occurrences"] < k:
            rec["batch_candidate"] = False
            rec["reason"] = "BELOW_K_OR_CYCLES"
            continue

        fold_classes = [part.split(":", 1)[1]
                        for part in shape.split("|")
                        if part.startswith("FOLD:")]
        if fold_classes and all(c in safe for c in fold_classes):
            rec["batch_candidate"] = True
            rec["reason"] = "NATIVE_FOLD_REPETITION_NEUTRALITY_PROOF_REQUIRED"
        else:
            rec["batch_candidate"] = True
            rec["reason"] = "BATCH_PIN_ONLY_NO_SYSTEMIC_RULE"
    return ledger


def batch_candidates(ledger):
    """Return only shapes that have earned batch-candidate status."""
    return {s: r for s, r in ledger["shapes"].items()
            if r.get("batch_candidate")}


def write(path, ledger):
    """Write the ledger as stable UTF-8 JSON. Parent directory is created."""
    out_dir = os.path.dirname(path) or "."
    os.makedirs(out_dir, exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(ledger, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    return path
