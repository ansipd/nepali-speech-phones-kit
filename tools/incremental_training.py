"""Atomically add bounded, confirmed case forms to existing derived data.

This is the normal automatic-news path, not a repair path for authoritative Gold,
whole-corpus staleness, or explicit corrections. It never uses Silver as truth.
"""
import csv
import json
from pathlib import Path
import os
import sys
import tempfile

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from nspc.core.inventory import to_ipa
from nspc.core.text import phonemize_word
from tools.automation_review import authoritative_words, load_heldout
from tools.build_gold_extended import wtype

REQUIRED = ("word", "phones", "ipa", "word_type", "provenance", "source", "freq")
RANK = {"verified": 0, "owner_ruling": 1, "owner_correction": 2,
        "owner_confirmation": 3, "owner_target": 4, "audit_correction": 2.5,
        "audit_confirmation": 3.5, "audit_target": 4.5, "inflection": 5,
        "composition": 6, "gold_variant": 7, "silver_match": 8, "converb": 9,
        "spelling_variant": 10, "lexicon": 11, "numeral": 12,
        "auto_rule_confirmation": 12.5}
PROTECTED_PROVENANCE = {"verified", "owner_ruling", "owner_correction",
                         "owner_confirmation", "audit_correction", "audit_confirmation"}


def eligible_case_record(record):
    return (record.get("verdict") == "KEEP" and record.get("ruled_by") == "automatic_rule_review"
            and record.get("source", "").startswith("gold_host=")
            and ";marker=" in record.get("source", ""))


def apply_case_confirmations(root, records):
    root = Path(root)
    records = [record for record in records
               if eligible_case_record(record) or record.get("verdict") == "HOLD"]
    before = (root / "data/gold/gold.tsv").read_bytes()
    destination = root / "data/gold/gold_extended.tsv"
    gold = set(authoritative_words(root))
    heldout = set(load_heldout(root))
    with destination.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")
        if reader.fieldnames != list(REQUIRED):
            raise RuntimeError("incremental update requires the validated seven-column derived format")
        existing = list(reader)
    if any(row.get("provenance") == "silver_match" for row in existing):
        raise RuntimeError("legacy Silver-derived rows require a complete review rebuild, not an increment")
    rows = {}
    for row in existing:
        if row["word"] in rows:
            raise RuntimeError("ambiguous existing derived row requires a complete review rebuild: " + row["word"])
        rows[row["word"]] = row
    added, preserved, protected, removed_on_hold = 0, 0, [], 0
    for record in records:
        # HOLD is an exclusion, not a pronunciation fact. Later HOLD status
        # may not silently leave an earlier automatic-derived row in training.
        word = record.get("word", "")
        if (record.get("verdict") == "HOLD" and word not in gold and word not in heldout
                and word in rows and rows[word].get("provenance") == "auto_rule_confirmation"):
            del rows[word]
            removed_on_hold += 1
    for record in records:
        if record.get("verdict") != "KEEP":
            continue
        word, reading = record["word"], " ".join(record["reading"].split())
        if word in gold or word in heldout or (word in rows and rows[word].get("provenance") in PROTECTED_PROVENANCE):
            protected.append(word)
            continue
        current = phonemize_word(word)
        if " ".join(current["phones"].split()) != reading:
            raise RuntimeError("automatic case confirmation no longer matches the engine: " + word)
        if word in rows:
            preserved += 1
            continue
        new = {"word": word, "phones": reading, "ipa": to_ipa(reading.split()),
               "word_type": wtype(word, "auto_rule_confirmation"),
               "provenance": "auto_rule_confirmation", "source": record["source"], "freq": ""}
        rows[word] = new
        added += 1
    if added or removed_on_hold:
        temporary = destination.with_suffix(".increment.tmp")
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".cases-", suffix=".tmp",
                                         mode="w", encoding="utf-8", newline="", delete=False) as file:
            temporary = Path(file.name)
            writer = csv.DictWriter(file, fieldnames=REQUIRED, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            ordered = sorted(rows.values(), key=lambda row: (RANK.get(row["provenance"], 13), row["word"]))
            writer.writerows(ordered)
        try:
            os.replace(temporary, destination)
            assert before == (root / "data/gold/gold.tsv").read_bytes()
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
    result = {"confirmed": sum(eligible_case_record(record) for record in records),
              "added": added, "preserved": preserved,
              "protected": protected, "removed_on_hold": removed_on_hold}
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return result


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--ledger", default="data/verified/automatic_reviews.tsv")
    args = parser.parse_args(argv)
    root = Path(args.root)
    ledger = Path(args.ledger)
    if not ledger.is_absolute():
        ledger = root / ledger
    if not ledger.is_file():
        return 0
    with ledger.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    apply_case_confirmations(root, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
