"""Conservative automatic review for the unattended corpus coordinator.

No external pronunciation list is read. Gold and explicit reviewed data anchor
component analyses; unsupported words receive HOLD, never a default KEEP.
The phrase ``reviewed`` here means a bounded reproducible structural check,
not a human/native-speaker listening verdict. Only corrections independently
recorded as CORRECT/VERIFIED can be applied by the apply stage.
"""
import csv
import hashlib
import io
import os
import re

from nspc.core import inventory as INV
from nspc.core.normalize import canonicalize
from nspc.core import rules as RULES
from nspc.core.text import phonemize_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEV = re.compile(r"^[\u0900-\u097f]+$")
HEADER = ["word", "verdict", "reading", "note", "correction_of",
          "ruled_date", "ruled_by", "source"]
REVIEWED_PROVENANCE = {
    "verified", "owner_ruling", "owner_correction", "owner_confirmation",
    "audit_correction", "audit_confirmation",
}


def phones(word):
    return " ".join(p for record in phonemize_text(word)
                    for p in record["phones"].split())


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_anchors(root=ROOT, provenance=None):
    """Read ONLY reviewed anchors from the rebuilt extended file, not Silver."""
    result = {}
    path = os.path.join(root, "data", "gold", "gold_extended.tsv")
    io_available = os.path.isfile(path)
    if not io_available:
        raise FileNotFoundError("missing reviewed anchor set")
    with io.open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            if provenance is not None and row.get("provenance") != provenance:
                continue
            if row.get("provenance") not in REVIEWED_PROVENANCE:
                continue
            word = (row.get("word") or "").strip()
            reading = " ".join((row.get("phones") or "").split())
            if word and reading:
                result[word] = reading
    if not result:
        raise ValueError("anchor set is empty")
    return result


BASE_CASE_MARKERS = frozenset({"मा", "ले", "लाई", "को", "का", "की", "हरू", "देखि", "सم्म", "बाट", "सँग"})


CASE_MARKERS = BASE_CASE_MARKERS | frozenset({
    "\u0924\u093f\u0930", "\u0924\u0930\u094d\u092b", "\u0905\u0918\u093f", "\u092a\u091b\u093f", "\u092a\u091b\u093e\u0921\u093f",
    "\u092c\u093f\u0928\u093e", "\u0935\u093f\u0928\u093e", "\u0935\u093f\u0930\u0941\u0926\u094d\u0927", "\u0915\u0948",
    "\u0905\u0917\u093e\u0921\u093f", "\u092a\u094d\u0930\u0924\u093f", "\u092c\u093e\u0930\u0947", "\u092e\u093e\u0925\u093f", "\u0928\u091c\u093f\u0915",
    "\u0932\u0917\u093e\u092f\u0924", "\u0935\u0930\u093f\u092a\u0930\u093f",
})
CASE_MARKERS |= RULES._POSTPOS_SET - frozenset({"पनि", "पहिले", "भरि", "मै", "सम्मै", "साथै"})


class StructuralReviewer:
    """Evaluate exact verified component composition, never outside-list votes."""

    def __init__(self, anchors, phonemize=phones, case_hosts=None, heldout=None):
        self.anchors = dict(anchors)
        self.phonemize = phonemize
        # Only an explicit authoritative Gold subset may anchor case endings.
        self.case_hosts = dict(case_hosts or {})
        self.heldout = frozenset(heldout or ())
        self._suffixes = sorted(
            (w for w in self.anchors if len(w) >= 2),
            key=len, reverse=True)
        self._hosts = sorted(self.anchors, key=len, reverse=True)

    def review(self, word):
        word = word.strip()
        if not DEV.fullmatch(word) or canonicalize(word) != word:
            return self._hold(word, "noncanonical spelling or script")
        if word in self.heldout:
            return self._hold(word, "frozen held-out target; not training material")
        if word in self.anchors:
            return self._hold(word, "already independently reviewed; no new fact")
        reading = self.phonemize(word)
        if not reading or any(t not in INV.VALID for t in reading.split()):
            return self._hold(word, "engine failed inventory validity")
        if self.case_hosts:
            case_result = self._case_review(word, reading)
            if case_result is not None:
                return case_result
        for host in self._hosts:
            if len(host) < 3 or len(host) + 2 > len(word):
                continue
            if not word.startswith(host):
                continue
            # Prefer a longer host, but only accept a complete recognized
            # second component. This rejects greedy partial splits.
            for suffix in self._suffixes:
                if host + suffix != word:
                    continue
                target = self.anchors[host] + " " + self.anchors[suffix]
                if reading == target:
                    return {"word": word, "verdict": "KEEP",
                            "reading": reading, "note":
                            "automatic structural review: exact verified "
                            "component composition; not a human listening claim",
                            "correction_of": "", "ruled_by":
                            "automatic_rule_review", "source":
                            "host=" + host + ";suffix=" + suffix}
                return self._hold(word,
                    "component composition conflicts with observed context")
        return self._hold(word,
            "no independent reviewed component analysis; no auto-pronunciation")

    def _case_review(self, word, reading):
        """Verify only Gold-host + curated grammatical-marker concatenations."""
        for marker in sorted(CASE_MARKERS, key=len, reverse=True):
            if marker not in (RULES._POSTPOS_SET | RULES._RELATIONAL_ELEMENTS) or len(word) <= len(marker):
                continue
            if not word.endswith(marker):
                continue
            host = word[:-len(marker)]
            if host not in self.case_hosts:
                continue
            proposed = self.case_hosts[host] + " " + self.phonemize(marker)
            if proposed != reading:
                return self._hold(word,
                    "case-marker composition conflicts with the observed reading")
            return {"word": word, "verdict": "KEEP", "reading": reading,
                    "note": "bounded case-marker confirmation with an authoritative "
                            "Gold host; not a human listening verdict",
                    "correction_of": "", "ruled_by": "automatic_rule_review",
                    "source": "gold_host=" + host + ";marker=" + marker}
        return None

    @staticmethod
    def _hold(word, note):
        return {"word": word, "verdict": "HOLD", "reading": "",
                "note": note, "correction_of": "", "ruled_by":
                "automatic_rule_review", "source": "unresolved_quarantine"}


def load_heldout(root=ROOT):
    out = set()
    path = os.path.join(root, "audit", "heldout", "HELDOUT_WORDS.tsv")
    if not os.path.isfile(path):
        return out
    with io.open(path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            item = (row.get("item") or "").strip()
            if row.get("kind") == "word" and item:
                out.add(item)
    return out


def authoritative_words(root=ROOT):
    words = set()
    with io.open(os.path.join(root, "data", "gold", "gold.tsv"),
                 encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            word = (row.get("word") or "").strip()
            if word:
                words.add(word)
    return words


def load_reviewed_corrections(root=ROOT):
    """Explicitly reviewed CORRECT/FIX targets; no native Google fallback."""
    corrections = {}
    histories = [
        (os.path.join(root, "data", "verified", "review_ledger.tsv"), False),
        (os.path.join(root, "data", "verified", "owner_rulings.tsv"), True),
    ]
    protected = authoritative_words(root)
    for path, owner_sheet in histories:
        if not os.path.isfile(path):
            continue
        with io.open(path, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                status = (row.get("status") if owner_sheet
                          else row.get("verdict")) or ""
                status = status.strip().upper()
                if status not in {"CORRECT", "FIX", "VERIFIED"}:
                    continue
                by = "owner" if owner_sheet else (row.get("ruled_by") or "")
                if not owner_sheet and by.strip().lower() != "owner":
                    continue
                word = (row.get("word") or "").strip()
                target = " ".join((row.get("phones") or row.get("reading") or "").split())
                if not word or word in protected or not target:
                    continue
                if any(t not in INV.VALID for t in target.split()):
                    continue
                corrections[word] = target
    return corrections


def validate_correction(word, target, root=ROOT):
    """Final dictionary / frozen-set screen before any guarded write."""
    if word not in load_reviewed_corrections(root):
        return "no explicit owner correction authority"
    if load_reviewed_corrections(root)[word] != target:
        return "target differs from recorded correction"
    if word in authoritative_words(root):
        return "authoritative Gold changed automatically is forbidden"
    if word in load_heldout(root):
        return "frozen held-out item may not enter rules or lexicon"
    if not DEV.fullmatch(word) or canonicalize(word) != word:
        return "corrupt or noncanonical key"
    if not target or any(t not in INV.VALID for t in target.split()):
        return "noncanonical target"
    return ""
