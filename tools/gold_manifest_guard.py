"""Guard the reviewed authoritative Gold without stale upstream amendments.

The reviewed fingerprint is an explicit dataset-provenance decision, not a new
phonetic judgment and not an editable automation allowlist. Owner Gold changes
must be accompanied by a deliberate reviewed manifest update in a later commit.
"""
import csv
import hashlib
import io
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def assert_reviewed_gold_unchanged(root=ROOT):
    manifest_path = os.path.join(root, "data", "verified", "reviewed_gold_manifest.json")
    gold_path = os.path.join(root, "data", "gold", "gold.tsv")
    with io.open(manifest_path, encoding="utf-8") as fh:
        manifest = json.load(fh)
    raw = io.open(gold_path, "rb").read()
    actual = hashlib.sha256(raw).hexdigest()
    assert actual == manifest["sha256"], (
        "Authoritative Gold changed from its reviewed dataset fingerprint. "
        "Do not rewrite Gold from engine output, Silver, or a loop. An intentional "
        "owner revision must update data/verified/reviewed_gold_manifest.json."
    )
    with io.open(gold_path, encoding="utf-8-sig", newline="") as fh:
        words = [(r.get("word") or "").strip()
                 for r in csv.DictReader(fh, delimiter="\t")]
    assert len(words) == manifest["rows"]
    assert len(set(words)) == len(words), "duplicate Gold words are not allowed"
    return manifest
