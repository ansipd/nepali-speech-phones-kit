# -*- coding: utf-8 -*-
"""Zero-Touch autonomous target generator (v3).

For each residual flag, decide the target by the resolution hierarchy:
  1. curated DISCARD (impossible sequences / corpus typos)   -> suppress
  2. curated CORRECT (loan व -> /w/ glide)                   -> explicit target
  3. flagger-style schwa restoration: peel the longest suffix the flagger would
     peel; if host+suffix (engine readings) differs from the engine output, that
     restored form IS the target (Schwa-Boundary Rule on the engine's own host)
  4. RISK GATE (owner ruling 2026-09-28): a word whose flag category carries
     Consonant_Crush or Gold_Pattern_Mismatch is NOT pinned by fiat. Freezing the
     engine's reading for a crush/gold flag risks enshrining an artifact (the pin
     review found 4 clear artifacts among 93 such pins). It is routed to the
     Escalation Vault for human review instead.
  5. otherwise the engine reading is accepted                  -> PIN
     (the sanctioned pin-by-fiat path is kept for loan-family words only)

Outputs:
  audit/zt_targets.tsv     Word <tab> Target_Phones   (pins + corrections)
  audit/zt_discards.tsv    Word <tab> Reason          (suppressed artifacts)
  audit/autonomous_vault.tsv   Word <tab> Generated_Phones <tab> Flag_Category
                               <tab> Reason <tab> Date   (APPEND-only review queue)
"""
import argparse
import io
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")
from nspc.core.text import phonemize_text
from nspc.core import rules as _rules
from nspc.core.normalize import canonicalize as _canon
from tools.auto_resolve_loans import is_loan

QUEUE = os.path.join(ROOT, "audit", "oov_pending_batch.tsv")
OUT_T = os.path.join(ROOT, "audit", "zt_targets.tsv")
OUT_D = os.path.join(ROOT, "audit", "zt_discards.tsv")
VAULT = os.path.join(ROOT, "audit", "autonomous_vault.tsv")

# Flag families that must NOT be pinned by fiat (owner ruling 2026-09-28):
# a crush / gold-mismatch reading may itself be the artifact, so freezing it in
# the lexicon is unsafe. These go to the Escalation Vault for human review.
VAULT_FAMILIES = ("Consonant_Crush", "Gold_Pattern_Mismatch")
VAULT_REASON = {
    "Consonant_Crush": "engine reading has >=4 consecutive consonant phonemes; "
                       "pinning it may enshrine a coda-deletion/epenthesis artifact",
    "Gold_Pattern_Mismatch": "host-internal schwa differs from the standalone "
                             "host; pinning it may enshrine a schwa-cascade artifact",
}
VAULT_HEADER = "Word\tGenerated_Phones\tFlag_Category\tReason\tDate"

DISCARD = {
    "राष्ट्र्रपति": "impossible र्र्र (typo for राष्ट्रपति)",
    "पार्र्र्र्छ": "impossible 4x r",
    "इन्डोआथ्र्र्रो": "impossible 3x r",
    "ल्च्द्यको": "impossible onset cluster l-c-d-y",
    "क्भ्म्च्ब्": "gibberish (no vowel)",
    "क्ष्क्ष्क्ष्": "gibberish (repeated क्ष्)",
    "ँभ्ल्ँक्ष्त्": "gibberish (chandrabindu mid-cluster)",
    "सङ्ग्र्रह": "doubled र्र (typo for सङ्ग्रह)",
    "मत्स्त्यगन्धाको": "garbled (extra त; correct मत्स्यगन्धा)",
    "विष्ण्ॉहरि": "Hindi-only ॉ vowel sign (garbled)",
    "कन्स्ट्रसन": "corpus typo for कन्स्ट्रक्सन",
    "वर्त्स्य": "garbled conjunct (no attested word)",
    "इएक्स": "garbled latin-letter run (X)",
}
CORRECT = {
    "यूनिवर्स": "y u n i w a r s",
    "इडवार्ड": "i D w a r D",
    "वन्डरल्याण्ड": "w a n D a r l y a: N D",
}

# --- Step 1 (rule-based): corpus-artifact detection --------------------------
# A corpus artifact -- a typo, a keyboard mash, a fragment, or a formatting
# marker (separator / bracket / symbol / enumeration) -- routes to DISCARD and
# then to the suppression list, NEVER to the vault. The vault is a queue of
# *linguistic* decisions, not a dump for scrape noise. This runs BEFORE the
# curated DISCARD dict and BEFORE the vault gate.
_MATRA = ("\u093e\u093f\u0940\u0941\u0942\u0943\u0944\u0945\u0946\u0947"
          "\u0948\u0949\u094a\u094b\u094c")          # vowel signs (no virama)
_LEAD_SIGN = _MATRA + "\u0902\u0901\u0903"           # + anusvara/chandrabindu/visarga
# characters that may legitimately occur inside a Nepali corpus token
_WORDCHAR = re.compile(r"^[\u0900-\u097FA-Za-z0-9\u200c\u200d'\u2019\-]+$")
# Devanagari-block PUNCTUATION that is NOT a word character: danda । U+0964,
# double danda ॥ U+0965, abbreviation sign ॰ U+0970. They live inside
# U+0900-U+097F, so _WORDCHAR alone would wrongly accept them (e.g. फुङलिङ।).
_DEVA_PUNCT = "\u0964\u0965\u0970"
# Devanagari characters standard Nepali does NOT use. A token containing one is
# a Hindi/Marathi-source bleed -- the same class as the nukta the scraper drops
# at source -- so it is DISCARDed, never resolved:
#   * candra-E ॅ (U+0945) and candra-O ॉ (U+0949) -- Nepali writes
#     हकी/रेकर्ड/डलर/स्टक where Hindi writes हॉकी/रिकॉर्ड/डॉलर/स्टॉक. Before this
#     rule ॉ was read as "definitive loan evidence" in nspc/core/normalize.py,
#     which auto-pinned ~392 Hindi spellings into the lexicon (purged
#     2026-09-28; see audit/hindi_bleed_2026-09-28.md).
#   * rra-with-nuqta ऱ (U+0931) -- Marathi/Hindi; Nepali writes गर्यो, पुर्याउन.
# Evidence: 0 occurrences in Gold; ऱ 0 in the lexicon; only ॅ/ॉ had leaked in.
_NON_NEPALI_CHARS = "\u0945\u0949\u0911\u0931"

_ARTIFACT_RULES = [
    # Sound (measured over the 65,824-token corpus: ~0.36 % fire rate, all true
    # artifacts). Only rules that CANNOT match a well-formed Nepali word belong
    # here -- word-specific judgments stay in the curated DISCARD dict below.
    #
    # DROPPED after measurement (all had severe false positives):
    #   * "bare terminal virama" -- 1,110 legit hits (छैनन्, हेर्नुहोस्, सकेनन् …)
    #   * "trailing visarga"     --   262 legit hits (पुनः, प्रायः, अन्ततः …)
    #   * "doubled ra"           --    18 legit hits (अन्तर्राष्ट्रिय, मुर्रा …)
    ("leading sign (fragment)", lambda w: w[0] in _LEAD_SIGN),
    ("non-Nepali Devanagari char (ॅ ॉ ऑ ऱ)",
     lambda w: any(c in w for c in _NON_NEPALI_CHARS)),
    ("two consecutive matras (impossible)",
     lambda w: re.search("[%s][%s]" % (_MATRA, _MATRA), w) is not None),
    ("repeated virama-consonant run (gibberish)",
     lambda w: re.search(r"(.)\u094d\1\u094d\1", w) is not None),
    ("formatting separator/symbol",
     lambda w: _WORDCHAR.match(w) is None
     or any(c in w for c in _DEVA_PUNCT)),
]


def artifact_reason(w):
    """Return the artifact reason for a corpus token, or None if it is a word.

    SEALED 2026-09-28 (owner directive): the token is canonicalised FIRST.
    Until now this function tested the RAW token, which made its correctness
    depend on an upstream invariant -- `scrape_corpus.py:307` folds every token
    before writing the corpus. That invariant is real but unguarded, so any
    ingest path that wrote unfolded tokens would silently start discarding
    legitimate words here: rule 3 matches `ा`+`ै` literally, and the engine's
    own canonical form of that pair is the single matra `ौ`.

    Canonicalising here removes the dependency on the caller. It is a no-op for
    already-canonical input, which is what the scraper produces.
    """
    w = _canon(w)
    for reason, test in _ARTIFACT_RULES:
        if test(w):
            return reason
    return None


# --- word sanitisation (owner authorization 2026-09-28) ----------------------
# The flag queue is built by splitting scraped article text on whitespace, so a
# token can carry a SENTENCE BOUNDARY with it:
#
#   ।आजलक्ष्मी   -- the previous sentence's terminator glued to the next word
#   फुङलिङ।      -- the word's own terminator glued on
#
# The scraper strips dandas at source (owner directive 2026-09-25), so a fresh
# crawl never produces these; but a legacy queue file or an older corpus
# snapshot can still carry them. Step 1a's rule 5 correctly rejects such a
# token AS WRITTEN -- which throws away the legitimate word inside it, and lets
# `फुङलिङ।` reach the lexicon as a DEAD row (unmatchable, since lookup()
# canonicalises the query and clean text never yields a danda).
#
# So the edge boundary is stripped BEFORE Step 1a runs. A token with an INTERNAL
# boundary (हुन्।होस्ट = two words glued) cannot be recovered by stripping and
# is deliberately left alone: Step 1a discards it as the artifact it is.
_STRIP_EDGE = _DEVA_PUNCT + ".,;:!?\"'\u2018\u2019\u201c\u201d()[]{}|/\\*#_"
_EDGE_DASH = "-\u2013\u2014"          # hyphen / en-dash / em-dash: edges only


def sanitize_word(w):
    """Strip sentence-boundary punctuation from a queue token's edges.

    Returns the cleaned word, or None when the token cannot be cleaned into a
    well-formed Nepali word (an internal danda, or a residual non-word char).
    The None case is what Step 1a's rule 5 then discards.
    """
    s = w.strip()
    while s and (s[0] in _STRIP_EDGE or s[0] in _EDGE_DASH):
        s = s[1:]
    while s and (s[-1] in _STRIP_EDGE or s[-1] in _EDGE_DASH):
        s = s[:-1]
    if not s:
        return None
    # SEALED 2026-09-28: canonicalise so the queue holds the engine's own
    # canonical form regardless of what the corpus writer did. Together with
    # `artifact_reason`'s own fold this makes the pair independent of any
    # upstream producer.
    s = _canon(s)
    if any(c in s for c in _DEVA_PUNCT):
        return None
    if _WORDCHAR.match(s) is None:
        return None
    return s


SUF = sorted(_rules._POSTPOS_SET | _rules._COMPOUND_SUFFIXES, key=len, reverse=True)


def rows(path):
    """Return [(word, flag_category), ...] from a queue TSV.

    Column 1 = Word, column 3 = Flag_Reason_Category (TitleCase, ';'-joined).
    A missing category column yields an empty string (word is still processed,
    just never vaulted).

    The word is passed through `sanitize_word` first, so a sentence boundary
    glued to the token (।आजलक्ष्मी / फुङलिङ।) is stripped BEFORE it can become a
    lexicon cell. A token that cannot be cleaned (internal danda) is dropped
    here — Step 1a would only discard it downstream anyway."""
    out = []
    with io.open(path, encoding="utf-8-sig") as fh:
        fh.readline()
        for ln in fh:
            ln = ln.rstrip("\n")
            if not ln.strip() or ln.startswith("#"):
                continue
            parts = ln.split("\t")
            w = sanitize_word(parts[0])
            if w is None:
                continue
            cat = parts[2] if len(parts) > 2 else ""
            out.append((w, cat))
    return out


def ph(w):
    return " ".join(phonemize_text(w)[0]["phones"].split())


def restored(w):
    """Return the flagger-style schwa-restored target, or None.

    Loan hosts are NOT restored: the Loan-Classifier Rule accepts the engine's
    schwa-dropping/coda reading for English loans (directive 2026-09-27).
    """
    for p in SUF:
        if len(p) < len(w) and w.endswith(p):
            host = w[:-len(p)]
            if len(host) >= 2:
                if is_loan(host):
                    return None
                tgt = (ph(host) + " " + ph(p)).strip()
                if tgt != ph(w):
                    return tgt
            break
    return None


def vault_families(category):
    """The vault-triggering families present in a ';'-joined category string."""
    cats = [c.strip() for c in category.split(";") if c.strip()]
    return [c for c in cats if c in VAULT_FAMILIES]


def loanish(w):
    """True when `w`, or its longest native-suffix-stripped host, is a loan.

    The host check matters: फिल्प्सको / कनेक्ट्सले / ट्रस्ट्सका are English loans
    wearing a native suffix, so `is_loan(full_word)` is False but the host
    (फिल्प्स, कनेक्ट्स, ट्रस्ट्स) is a loan."""
    if is_loan(w):
        return True
    for p in SUF:
        if len(p) < len(w) and w.endswith(p) and len(w) - len(p) >= 2:
            return is_loan(w[:-len(p)])
    return False


def load_vault_words(path):
    """Words already present in the vault (for append dedup)."""
    seen = set()
    if not os.path.exists(path):
        return seen
    with io.open(path, encoding="utf-8-sig") as fh:
        for i, ln in enumerate(fh):
            ln = ln.rstrip("\n")
            if i == 0 or not ln:
                continue
            seen.add(ln.split("\t", 1)[0])
    return seen


def write_vault(path, records):
    """APPEND new vault records, creating the header if the file is new."""
    if not records:
        return 0
    new_file = not os.path.exists(path) or os.path.getsize(path) == 0
    with io.open(path, "a", encoding="utf-8", newline="\n") as fh:
        if new_file:
            fh.write("\ufeff" + VAULT_HEADER + "\n")
        for w, gen, cat, reason in records:
            fh.write("%s\t%s\t%s\t%s\t%s\n"
                     % (w, gen, cat, reason, time.strftime("%Y-%m-%d")))
    return len(records)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", default=QUEUE,
                    help="flag queue TSV (default: audit/oov_pending_batch.tsv)")
    ap.add_argument("--targets", default=OUT_T)
    ap.add_argument("--discards", default=OUT_D)
    ap.add_argument("--vault", default=VAULT)
    args = ap.parse_args()

    queue = rows(args.queue)
    pins, corr, disc, vault = [], [], [], []
    n_loanfix = 0
    n_rule_artifact = 0
    n_loan_crush = 0
    n_crush = n_gold = n_combined = 0
    seen_vault = load_vault_words(args.vault)

    for w, cat in queue:
        # Step 1a: rule-based artifact (typo / mash / fragment / formatting)
        why = artifact_reason(w)
        if why:
            disc.append((w, why))
            n_rule_artifact += 1
            continue
        # Step 1b: curated discard
        if w in DISCARD:
            disc.append((w, DISCARD[w]))
            continue
        if w in CORRECT:
            corr.append((w, CORRECT[w]))
            n_loanfix += 1
            continue
        r = restored(w)
        if r:
            corr.append((w, r))
            continue
        # RISK GATE: crush / gold-mismatch readings are never pinned by fiat.
        fams = vault_families(cat)
        if fams:
            # Loan-coda exemption (directive 2026-09-28 pt.2, reconciled with the
            # owner's 2026-09-28 vault ruling). A LONE Consonant_Crush flag on a
            # loan-family word is a known FALSE POSITIVE: English codas
            # (प्रोडक्ट्स -> ...D k T s, स्टक्स -> s T k s) legitimately trip the
            # >=4-consonant heuristic. Such a word takes the sanctioned loan PIN
            # path instead of the vault. The vault is preserved for genuine risk:
            # a crush flag on a NON-loan word still vaults, and a
            # Gold_Pattern_Mismatch always vaults (it is never loan-exempt).
            if fams == ["Consonant_Crush"] and loanish(w):
                n_loan_crush += 1
                pins.append((w, ph(w)))
                continue
            n_crush += "Consonant_Crush" in fams
            n_gold += "Gold_Pattern_Mismatch" in fams
            n_combined += len(fams) > 1
            if w not in seen_vault:
                seen_vault.add(w)
                reason = "; ".join(VAULT_REASON[f] for f in fams)
                vault.append((w, ph(w), cat, reason))
            continue
        pins.append((w, ph(w)))

    with io.open(args.targets, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tTarget_Phones\n")
        for w, p in pins + corr:
            fh.write("%s\t%s\n" % (w, p))
    with io.open(args.discards, "w", encoding="utf-8", newline="\n") as fh:
        for w, r in disc:
            fh.write("%s\t%s\n" % (w, r))
    n_vault = write_vault(args.vault, vault)

    print("residual : %d" % len(queue))
    print("pinned   : %d  (incl. %d loan-coda crush exempted from the vault)"
          % (len(pins), n_loan_crush))
    print("restored : %d" % (len(corr) - n_loanfix))
    print("loan-fix : %d  %s" % (n_loanfix, list(CORRECT)))
    print("vaulted  : %d  (crush=%d gold=%d combined=%d) -> %s"
          % (n_vault, n_crush, n_gold, n_combined,
             os.path.relpath(args.vault, ROOT)))
    print("discarded: %d  (rule-artifact=%d curated=%d)"
          % (len(disc), n_rule_artifact, len(disc) - n_rule_artifact))
    print()
    print("--- restored targets (first 25) ---")
    for w, t in corr[3:28]:
        print("   %-24s %s" % (w, t))


if __name__ == "__main__":
    main()
