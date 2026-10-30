# -*- coding: utf-8 -*-
"""
nspc/core/schema.py
===================
Strict data-schema validators (production-readiness §10).

Every validator returns a list of problem strings (empty == valid) and FAILS
LOUDLY: invalid rows are reported, never silently skipped. These are the
mandatory checks for:

  * the Pronunciation Gold (data/gold/gold.tsv);
  * the lexicon registry (data/gold/verified_lexicon.tsv).

Row readers use named columns (csv.DictReader) so a column shuffle does not
silently corrupt numeric-index assumptions.
"""
import os
import csv
import re

from . import inventory as _inv
from . import resources as _res

# ---------------------------------------------------------------------------
# Allowed enum values (mirror docs §29.7)
# ---------------------------------------------------------------------------
ENTRY_KINDS = {"TOKEN_OVERRIDE", "TAG_EXCEPTION"}
VERIFICATION_SCOPES = {"FULL_PRONUNCIATION", "SCHWA_ONLY", "TAG_BEHAVIOR_ONLY",
                       "UNVERIFIED"}
PHONES_SOURCES = {"NATIVE", "GOLD_DERIVED", "ENGINE", "NONE"}
EXCEPTION_TYPES = {
    "SCHWA_EXCEPTION", "VA_EXCEPTION", "LOANWORD_PRONUNCIATION",
    "CLUSTER_EXCEPTION", "LEXICAL_PRONUNCIATION", "CONTEXT_DEFAULT",
    "MORPHOLOGICAL_EXCEPTION", "NORMALIZATION_VARIANT", "OTHER_VERIFIED",
    "GOLD_VERIFIED_SCHWA",
}
# `native_verified` records HOW a row's reading was established:
#   YES    - a native ear (the owner) confirmed THIS row's reading.
#   AUTO   - machine-accepted: written by an OOV auto-resolver from the
#            engine's own output. One notch BELOW native. It is NOT a claim
#            that the reading is wrong — only that no human heard it.
#            (owner ruling 2026-10-27: the blanket YES on all 8,057
#            auto-resolver rows was not credible — "native verified should
#            only be gold … it can't be 100 percent".)
#   NO     - explicitly not verified.
#   LEGACY - pre-schema curated rows, verification provenance unknown.
#   This column is PROVENANCE ONLY. Nothing in the pipeline reads it to decide
#   a pronunciation (lexicon.py compiles rows on entry_kind + phones_source).
#   Owner ruling 2026-10-27: "we should regard the lexicon entries 100 percent"
#   — every row is used at full trust; AUTO records "no human heard THIS word",
#   never "this reading is doubtful". Do not downgrade a reading because of it.
NATIVE_VERIFIED = {"YES", "NO", "LEGACY", "AUTO"}
RETAIN = {"TRUE", "FALSE"}

# Canonical token shape: a phone token is exactly one of the inventory tokens.
def _is_canonical_phones(s):
    """True if `s` is a space-separated sequence of canonical inventory
    tokens, e.g. 'a g a S T'. Compact strings like 'paryaTak' are INVALID."""
    if not s or not s.strip():
        return False
    parts = s.split()
    if not parts:
        return False
    for p in parts:
        if p not in _inv.VALID:
            return False
    return True


def _clean(p):
    return (p or "").strip()


# Devanagari punctuation that is NOT a word character: danda । U+0964, double
# danda ॥ U+0965, abbreviation sign ॰ U+0970. They live INSIDE the Devanagari
# block U+0900-U+097F, so a naive "is Devanagari" test wrongly accepts them --
# which is how फुङलिङ। reached the registry (purged 2026-09-28).
_DEVA_PUNCT = "\u0964\u0965\u0970"
_MATRA = ("\u093e\u093f\u0940\u0941\u0942\u0943\u0944\u0945\u0946\u0947"
          "\u0948\u0949\u094a\u094b\u094c")          # vowel signs (no virama)
_LEAD_SIGN = _MATRA + "\u0902\u0901\u0903"           # + anusvara/chandrabindu
_NON_NEPALI = "\u0945\u0949\u0911\u0931"             # candra E/O, rra w/ nuqta
# Characters that may legitimately occur inside a lexicon word, beyond the
# Devanagari block and ASCII alphanumerics: ZWJ / ZWNJ, apostrophes, hyphen.
_WORD_EXTRA = "\u200c\u200d'\u2019-"

_MATRA_PAIR = re.compile("[%s][%s]" % (_MATRA, _MATRA))
_VIRAMA_RUN = re.compile(r"(.)\u094d\1\u094d\1")


def _word_cell_defect(w):
    """Describe why `w` is not a valid lexicon word cell, or return None.

    A row whose word cell fails any of these tests is DEAD or corrupt:
    `lexicon.lookup()` canonicalises the query, and no clean corpus token can
    ever produce such a string, so the row can never match — it is pure noise
    in a registry whose whole value is being small enough to audit. Six such
    rows (doubled matras) and eight more (glued dandas) had accumulated from
    crawls predating the Step 1a filter and the scraper's danda strip; purged
    2026-09-28.

    These rules mirror `tools/_zt_generate._ARTIFACT_RULES` (the Step 1a
    intake filter) one-for-one, so that what may ENTER the registry and what
    may be STORED in it are the same set. The parity is asserted over the whole
    registry by `tests/test_schema_validation.py`, so the two cannot drift.
    """
    if not w:
        return "empty word cell"
    if w[0] in _LEAD_SIGN:
        return "leading sign fragment (U+%04X)" % ord(w[0])
    for c in w:
        if c in _NON_NEPALI:
            return "non-Nepali Devanagari char U+%04X" % ord(c)
        if c in _DEVA_PUNCT:
            return "Devanagari punctuation U+%04X" % ord(c)
        if "\u0900" <= c <= "\u097F" or c in _WORD_EXTRA:
            continue
        if c.isascii() and c.isalnum():
            continue
        return "non-word character U+%04X (%r)" % (ord(c), c)
    if _MATRA_PAIR.search(w):
        return "two consecutive matras (impossible in Nepali)"
    if _VIRAMA_RUN.search(w):
        return "repeated virama-consonant run"
    return None


def _ipa_symbols(s):
    """The IPA symbol sequence with all whitespace removed.

    The Gold's `ipa` column is an audit/human rendering of `phones`, and it
    sometimes closes a conjunct ligature (त्र rendered 't̪r' rather than
    't̪ r'). That is typographic, not phonetic — the symbol sequence is
    identical. The invariant worth enforcing is SYMBOL-level derivability, so
    whitespace is normalized away before comparison. A genuine symbol
    difference (stored 'w e n i' vs derived 'w ə n i') is still reported.
    """
    return "".join(s.split())


def _read_tsv(path):
    """Open a TSV that may have a '#'-prefixed header comment line, returning
    a csv.DictReader whose fieldnames are the stripped header names. Data rows
    are those that do not start with '#' (comment rows are skipped)."""
    fh = open(path, encoding="utf-8", newline="")
    header = None
    for line in fh:
        if line.startswith("#"):
            # Header comment line: '# col1\tcol2\t...'
            header = line.lstrip("#").strip()
            break
        header = line.strip()
        break
    else:
        fh.close()
        return None, fh
    fieldnames = [c.strip() for c in header.split("\t")] if header else None
    reader = csv.DictReader(fh, delimiter="\t", fieldnames=fieldnames)
    # Skip any remaining comment lines inside the reader.
    rows = []
    for row in reader:
        first = row.get(fieldnames[0]) if fieldnames else None
        if first is not None and str(first).lstrip().startswith("#"):
            continue
        rows.append(row)
    return rows, fh


# ---------------------------------------------------------------------------
# Pronunciation Gold
# ---------------------------------------------------------------------------
# REMOVED 2026-09-15: GOLD_COLUMNS / GOLD_SCOPES / GOLD_PHONES_SOURCES.
# They described the retired 12-column Gold schema and were referenced only
# by the legacy `validate_gold_tsv`, which now delegates to
# `validate_authoritative_gold`. The live Gold schema is AUTH_GOLD_COLUMNS.

# Authoritative master Gold schema (2026-08-11 migration):
# data/gold/gold.tsv — id | word | phones | ipa | schwa_labels
# (relocated in-repo 2026-09-14; was an absolute path outside the checkout)
AUTH_GOLD_COLUMNS = ["id", "word", "phones", "ipa", "schwa_labels"]

# REDESIGN (2026-09-08): ः (visarga) is DROPPED — speakers ignore it entirely
# in speech. There is NO H token in the redesigned inventory (deleted along
# with sh/S/ny/v/jn/tr/i:/u:). The guard below keeps validating that H never
# sneaks back into stored phone data.
VISARGA_TOKEN = "H"


def validate_authoritative_gold(path=None):
    """Validate the AUTHORITATIVE master Gold
    (data/gold/gold.tsv, the single source of pronunciation truth).
    Schema: id | word | phones | ipa | schwa_labels.

    Checks:
      * exactly 5 columns;
      * unique ids;
      * canonical phones (every token in inventory.VALID);
      * IPA deterministically derivable from phones (one-to-one);
      * schwa labels contain only [1]/[0] and never refer to the visarga.
    """
    problems = []
    if path is None:
        try:
            path = _res.gold_path()
        except FileNotFoundError as e:
            return [str(e)]
    if not os.path.exists(path):
        return ["authoritative Gold not found: %s" % path]
    seen_ids = set()
    seen_words = set()
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        if reader.fieldnames is None:
            return ["authoritative Gold has no header row"]
        for i, row in enumerate(reader, start=2):
            for col in AUTH_GOLD_COLUMNS:
                if col not in row or row[col] is None:
                    problems.append("row %d: missing column %r" % (i, col))
                    break
            else:
                rid = _clean(row["id"])
                word = _clean(row["word"])
                phones = _clean(row["phones"])
                ipa = _clean(row["ipa"])
                labels = _clean(row["schwa_labels"])
                if rid in seen_ids:
                    problems.append("row %d: duplicate id %r" % (i, rid))
                seen_ids.add(rid)
                if word in seen_words:
                    problems.append("row %d: duplicate word %r" % (i, word))
                seen_words.add(word)
                if not _is_canonical_phones(phones):
                    problems.append(
                        "row %d: phones not canonical: %r" % (i, phones))
                if phones and ipa:
                    deriv = _inv.to_ipa(phones.split())
                    if _ipa_symbols(deriv) != _ipa_symbols(ipa):
                        problems.append(
                            "row %d: IPA symbols not derivable from phones: "
                            "%r -> %r, stored %r" % (i, phones, deriv, ipa))
                # schwa labels: only [1]/[0], no visarga label.
                if labels:
                    for lab in labels.replace("][", "] [").split():
                        lab = lab.strip()
                        if lab not in ("[1]", "[0]"):
                            problems.append(
                                "row %d: invalid schwa label %r in %r"
                                % (i, lab, labels))
                # NSPC Visarga Policy (2026-08-13): ः → ∅. The H token
                # must NEVER appear in Gold phones.
                if VISARGA_TOKEN in phones.split():
                    problems.append(
                        "row %d: visarga token H in %r — forbidden by "
                        "NSPC Visarga Policy (ः → ∅)" % (i, word))
    return problems


def validate_gold_tsv(path=None):
    """LEGACY alias for `validate_authoritative_gold()`.

    HISTORY: this used to validate a 12-column Gold schema
    (id|word|context|phones|ipa|schwa_labels|usage|batch|native_verified|
    notes|verification_scope|phones_source) read from
    `data/gold/native_pronunciation_gold.tsv`. Both the schema and that file
    are gone: the authoritative Gold was rebuilt to 5 columns
    (id|word|phones|ipa|schwa_labels) and relocated in-repo to
    `data/gold/gold.tsv` (2026-08-11 schema, 2026-09-14 relocation). Left
    un-delegated it silently produced one "missing column 'context'" problem
    per Gold row. It now delegates, so a legacy caller gets real validation.
    """
    return validate_authoritative_gold(path)


# ---------------------------------------------------------------------------
# Lexicon registry
# ---------------------------------------------------------------------------
LEXICON_COLUMNS = ["word", "verified_phones", "engine_phones", "exception_type",
                   "phenomenon", "source_batch", "native_verified", "retain",
                   "entry_kind", "verification_scope", "phones_source", "notes"]


def validate_lexicon_tsv(path=None):
    """Validate the verified lexicon registry. Returns list of problems.

    Rules:
      * unique word per intended entry (a word may appear at most once);
      * allowed entry_kind / verification_scope / phones_source;
      * valid exception_type (or explicit safe fallback);
      * valid phenomenon (or safe fallback category);
      * TOKEN_OVERRIDE phones all canonical;
      * required fields cannot silently be blank;
      * invalid rows FAIL loudly (never skipped).
    """
    problems = []
    if path is None:
        path = _res.resource_path("verified_lexicon.tsv")
    if not os.path.exists(path):
        return ["lexicon file not found: %s" % path]
    seen_words = set()
    rows, fh = _read_tsv(path)
    if rows is None:
        return ["lexicon has no header row"]
    for i, row in enumerate(rows, start=2):
        word = _clean(row.get("word"))
        if not word:
            problems.append("row %d: blank word" % i)
            continue
        if word in seen_words:
            problems.append("row %d: duplicate word %r" % (i, word))
        seen_words.add(word)

        # A word cell must be a well-formed Nepali token. A boundary-glued
        # token (फुङलिङ।, ।आजलक्ष्मी) or a doubled-matra token is unmatchable
        # and must never enter the registry -- the extractor sanitises at the
        # source, and this is the belt-and-braces check that fails loudly if
        # one slips through.
        _bad = _word_cell_defect(word)
        if _bad:
            problems.append("row %d (%s): ill-formed word cell -- %s"
                            % (i, word, _bad))

        kind = _clean(row.get("entry_kind"))
        scope = _clean(row.get("verification_scope"))
        psrc = _clean(row.get("phones_source"))
        nv = _clean(row.get("native_verified"))
        exc = _clean(row.get("exception_type"))
        phen = _clean(row.get("phenomenon"))
        retain = _clean(row.get("retain"))

        if kind not in ENTRY_KINDS:
            problems.append("row %d (%s): invalid entry_kind %r"
                            % (i, word, kind))
        if scope not in VERIFICATION_SCOPES:
            problems.append("row %d (%s): invalid verification_scope %r"
                            % (i, word, scope))
        if psrc not in PHONES_SOURCES:
            problems.append("row %d (%s): invalid phones_source %r"
                            % (i, word, psrc))
        if nv not in NATIVE_VERIFIED:
            problems.append("row %d (%s): invalid native_verified %r"
                            % (i, word, nv))
        if retain not in RETAIN:
            problems.append("row %d (%s): invalid retain %r"
                            % (i, word, retain))
        if exc not in EXCEPTION_TYPES:
            problems.append("row %d (%s): invalid exception_type %r "
                            "(use LEXICAL_PRONUNCIATION if unknown)"
                            % (i, word, exc))
        if not phen:
            problems.append("row %d (%s): blank phenomenon "
                            "(use legacy_verified_override if unknown)"
                            % (i, word))
        # TOKEN_OVERRIDE rows MUST carry canonical phones (unless phones
        # legitimately NONE — but a TOKEN_OVERRIDE without phones is a
        # data error; TAG_EXCEPTION may have phones_source=NONE).
        verified = _clean(row.get("verified_phones"))
        # व-audit guard (§va): a VA_EXCEPTION claimed as 'va:b->v' must actually
        # contain a canonical 'v' phone in its verified phones. A label that
        # claims b->v while the phones are 'b' (or 'w' while phones are 'v')
        # is a metadata contradiction and must be flagged.
        if exc == "VA_EXCEPTION" and verified and not verified.startswith("(tag"):
            vtoks = verified.split()
            phen = phen or ""
            if "va:b->v" in phen and "v" not in vtoks:
                problems.append(
                    "row %d (%s): VA_EXCEPTION phen=va:b->v but verified_phones "
                    "contain no 'v': %r (metadata contradiction)" % (i, word, verified))
            if "va:b->w" in phen and "w" not in vtoks:
                problems.append(
                    "row %d (%s): VA_EXCEPTION phen=va:b->w but verified_phones "
                    "contain no 'w': %r (metadata contradiction)" % (i, word, verified))
        if kind == "TOKEN_OVERRIDE":
            if psrc in ("NATIVE", "GOLD_DERIVED"):
                if not verified or verified.startswith("(tag"):
                    problems.append(
                        "row %d (%s): TOKEN_OVERRIDE has no canonical "
                        "verified_phones (phones_source=%s)"
                        % (i, word, psrc))
                elif not _is_canonical_phones(verified):
                    problems.append(
                        "row %d (%s): TOKEN_OVERRIDE phones not canonical: %r"
                        % (i, word, verified))
            else:
                problems.append(
                    "row %d (%s): TOKEN_OVERRIDE must have "
                    "phones_source NATIVE or GOLD_DERIVED, got %r"
                    % (i, word, psrc))
        elif kind == "TAG_EXCEPTION":
            if verified and not _is_canonical_phones(verified):
                problems.append(
                    "row %d (%s): TAG_EXCEPTION verified_phones not "
                    "canonical: %r" % (i, word, verified))
            if psrc != "NONE":
                problems.append(
                    "row %d (%s): TAG_EXCEPTION should have phones_source "
                    "NONE (no invented phones), got %r"
                    % (i, word, psrc))
    fh.close()
    return problems


def validate_all():
    """Run every schema validator; returns (ok, [problems])."""
    problems = []
    problems += validate_authoritative_gold()
    problems += validate_lexicon_tsv()
    return (not problems, problems)
