# -*- coding: utf-8 -*-
"""
tests/test_va_audit_evidence.py
===============================
Permanent व-audit evidence guard (production-readiness §va).

VA-LEXICON ARCHITECTURE (user ruling 2026-09-09): the old rule hierarchy is
retired and the packaged lexicon (nspc/data/verified_lexicon.tsv) is the
single source of /w/ truth. The evidence table (data/eval/va_evidence.tsv)
was a redesign-dropped artifact; the user's discriminative native judgments
(2026-08-11, 51 words) are now guarded DIRECTLY against the lexicon:

  * VA_B  — user judged /b/: must NOT be lexicon-declared /w/ (engine
             default /b/ covers them).
  * VA_W  — user judged /w/: must be declared /w/ in a TOKEN_OVERRIDE row
             (VA_EXCEPTION or equivalent phones-carrying row).
  * VA_INVALID — जवाफदार (user: dataset-invalid) — no row needed; judged
             only as evidence bookkeeping.
  * VA_SPELLING — ऊर्जावान् (spelling-corrected) — declared /w/.

Buckets locked here (user judgments 2026-08-11, unchanged by the
architecture ruling — the architecture moved WHERE /w/ lives, not WHICH
words are /w/):
"""
import sys, os, csv
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

ROOT = os.path.join(os.path.dirname(__file__), "..")
LEXICON = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")

# Locked buckets (word -> expected realization label).
# 2026-09-13 V8 update (supersedes 2026-09-09 judgments; user rulings
# 2026-09-12): अवरुद्व moved b->w (अव- prefix rule, gold a-war-...);
# जवाफ and जवाहरलाल moved w->b (gold b; free variants realized as b).
VA_B_LOCKED = {"गर्व", "पर्वत", "सार्वजनिक", "जवाफ", "जवाहरलाल"}
VA_W_LOCKED = {
    "वजन", "वेब", "वकालत", "वकिल", "वाइफ", "वजनदार", "वल्ड", "वायर्ड", "वार्स",
    "राजस्व", "स्वतन्त्र", "विश्वविद्यालय", "स्वतन्त्रता", "समन्वय", "महत्व",
    "मातृत्व", "स्वच्छता", "स्वतः", "स्वयम्", "क्विन्स", "महेश्वरी",
    "स्वभावतः", "स्वाद", "स्वीप", "स्वेट", "ह्रस्व",
    "अवरुद्व", "सम्भावना", "डेवाल्ड", "पावर", "फारवेस्ट",
    "रवाफबीच", "हवार्ड",
    "दिवान", "उम्मेदवार", "गढवाल", "गोठवाला", "घरवाला", "तलवार", "दूधवाला",
    "नेवार", "भगवान", "रिज्वान", "सलवार", "ऊर्जावान्",
}
VA_INVALID_LOCKED = {"जवाफदार"}
VA_SPELLING_LOCKED = {"ऊर्जावान्"}


def _read_lexicon_rows():
    """word -> {phones, exception_type, entry_kind, phones_source} for every
    TOKEN_OVERRIDE row that carries verified phones."""
    rows = {}
    with open(LEXICON, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 11:
                continue
            if parts[8].strip() != "TOKEN_OVERRIDE" or not parts[1].strip():
                continue
            rows[parts[0]] = {
                "phones": parts[1],
                "exception_type": parts[3].strip(),
            }
    return rows


def _declared_w(rows, word):
    """True if the word realizes /w/ — EITHER a lexicon row declares it OR
    the composition pipeline (stem row + attachment) rebuilds it with /w/.
    (The bare-row check alone under-counts: attached/derived forms of a
    /w/ stem are realized via _compose_verified_stem by design — the N1
    evaluation-integrity invariant forbids NATIVE rows for those.)"""
    row = rows.get(word)
    if row is not None and "w" in row["phones"].split():
        return True
    from nspc.core import lexicon as _lex
    toks, _, _, _, _ = _lex.default().process(word)
    return "w" in toks


def test_va_b_bucket_locked():
    rows = _read_lexicon_rows()
    for w in VA_B_LOCKED:
        assert not _declared_w(rows, w), \
            "%s is user-judged /b/ but lexicon declares /w/" % w


def test_va_w_bucket_locked():
    rows = _read_lexicon_rows()
    missing = [w for w in VA_W_LOCKED if not _declared_w(rows, w)]
    assert not missing, "user-judged /w/ words not lexicon-declared: %s" % missing


def test_va_invalid_and_spelling_locked():
    rows = _read_lexicon_rows()
    # जवाफदार: dataset-invalid per user judgment — but it DOES carry a
    # lexicon row (its composed form is well-formed); judgment is evidence
    # bookkeeping only.
    # ऊर्जावान् spelling-corrected; its व is confirmed /w/ (realized via
    # composition from the ऊर्जावान stem row under the N1-consistent
    # architecture).
    assert _declared_w(rows, "ऊर्जावान्"), \
        "ऊर्जावान् must be lexicon-declared /w/"
    from nspc.core import lexicon as _lex
    toks, _, _, _, _ = _lex.default().process("ऊर्जावान्")
    assert " ".join(toks) == "u r j a: w a: n"


def test_all_judged_words_covered():
    """Every user-judged /w/ word must be declared /w/ in the lexicon and
    every judged /b/ word must NOT be (no silent drops, no unresolved)."""
    rows = _read_lexicon_rows()
    for w in VA_B_LOCKED:
        assert not _declared_w(rows, w), "%s (/b/) declared /w/" % w
    for w in VA_W_LOCKED:
        assert _declared_w(rows, w), "%s (/w/) not declared" % w


def test_no_historical_v_claimed_as_pronunciation():
    """No judged word may carry the retired historical `v` token in its
    lexicon phones (the charter deleted `v`; /w/ is the spoken form)."""
    rows = _read_lexicon_rows()
    judged = VA_B_LOCKED | VA_W_LOCKED
    for w in judged:
        row = rows.get(w)
        if row is None:
            continue
        assert "v" not in row["phones"].split(), \
            "%s still carries the deleted `v` token" % w
