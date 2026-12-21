# -*- coding: utf-8 -*-
"""Generic Attempt-B lexicon ingestion (supersedes the per-batch b6/b8/b10 tools).

Ingests an owner-reviewed `Word<TAB>Target_Phones` matrix into
`nspc/data/verified_lexicon.tsv`. Existing rows are UPDATED in place (their
exception_type / phenomenon are preserved — only phones / batch / retain / notes
are refreshed); absent rows are APPENDED as TOKEN_OVERRIDE / NATIVE.

Safety (all mandatory, all verified before any write):
  * ABORT if any target word is a Gold row (a lexicon override for a Gold word
    makes the engine diverge from the pinned Gold phones -> L1 drop).
  * ABORT if any target key is non-canonical (would be an unreachable dead key).
  * Timestamped .bak of the lexicon written before mutation.

FORWARD-ONLY ECHO-SKIP (plateau Directive 3 step 8, 2026-09-28)
---------------------------------------------------------------
A NEW candidate whose verified/target reading is *exactly* what the rule path
already produces (its lexicon-BYPASSED reading) is NOT appended. Such a row is
an ECHO row: it re-states the engine's own default, contributes nothing, and
permanently enlarges the maintenance surface — the measured plateau problem
(79 % of the whole registry / 81-84 % of recent ingestion).

Three properties make this safe, and they are the reason it is implementable:

  1. FORWARD-ONLY. It fires only where a row would be *appended*. An EXISTING
     row is updated in place exactly as before — never deleted, never skipped —
     so no pinned census can move and no load-bearing metadata is lost. The
     7,243 existing ECHO rows stay: 57 carry SCHWA_EXCEPTION rulings the schwa
     architecture keys off, and 621 are VA_EXCEPTION rows holding the /w/
     knowledge the 2026-09-09 owner ruling (rules.py:1336) says must live ONLY
     in the lexicon. A retroactive purge is FORBIDDEN — it would drop pinned
     census 125 -> 68 and fail L2, and it would delete that /w/ knowledge.
  2. GOVERNED. The engine reference is computed by the SAME bypass instrument
     the plateau measurement uses (tools/cluster_recent_lexicon.py /
     tools/_echo_skip_precheck.py): pop the row's own entry, run the rule path,
     restore. This tool imports that definition rather than re-deriving it, so
     the skip and the measurement cannot drift.
  3. CONSERVATIVE. If the bypass cannot be computed for any reason the candidate
     is KEPT (fail-open). Suppressing a real override is far worse than keeping
     one derivable row, and the two outcomes are not symmetric.

Because the change is genuinely forward-only, NO pinned census constant needs
updating. That is the proof, not an assumption: `tools/_echo_skip_precheck.py`
still reports pin 1 = 125 and pin 2 = 3.

Usage:
    python tools/apply_oov_attemptB.py --targets audit/oov_batch11_targets.tsv \
        --batch oov_attemptB_batch11_2026-09-25 [--dry-run]
"""
import argparse
import io
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from nspc.core import lexicon as _lex            # noqa: E402
from nspc.core import normalize as _nz            # noqa: E402
from nspc.core.normalize import canonicalize  # noqa: E402
from tools import typo_guard as _typo            # noqa: E402
from tools import ingest_filters as _filters     # noqa: E402
from tools import corrupt_words as _corrupt      # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
OUT_D = os.path.join(ROOT, "audit", "zt_discards.tsv")

# Blind held-out set (2026-12-05). These words are deliberately unverified: the
# rules alone read them so the out-of-sample number is real. Pinning one would
# silently convert the held-out test into an in-sample one, so the append path
# refuses them. See audit/heldout/PROTOCOL.md.
HELDOUT = os.path.join(ROOT, "audit", "heldout", "HELDOUT_WORDS.tsv")


def bypassed_reading(lx, word):
    """The rule-path (lexicon-bypassed) reading of `word`, or None.

    THE CANONICAL ECHO DEFINITION, imported in behaviour from
    tools/_echo_skip_precheck.py / tools/cluster_recent_lexicon.py: pop the
    word's own entry from the loaded lexicon, run the rule path, restore the
    entry in a `finally`. Read-only — `_entries` is restored on every exit.
    """
    s = _nz.canonicalize(word)
    saved = lx._entries.pop(s, None)                       # noqa: SLF001
    try:
        toks, *_ = lx.process(word)
        return " ".join(toks)
    except Exception:                                      # noqa: BLE001
        return None                                        # fail-open: keep row
    finally:
        if saved is not None:
            lx._entries[s] = saved                         # noqa: SLF001


def load_heldout_words(path=HELDOUT):
    """Words reserved for the blind held-out set; never pin them."""
    if not os.path.isfile(path):
        return set()
    out = set()
    with io.open(path, encoding="utf-8-sig") as fh:
        fh.readline()                       # header
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) > 2 and p[1] == "word" and p[2].strip():
                out.add(p[2].strip())
    return out


def load_targets(path):
    rows = []
    with io.open(path, encoding="utf-8-sig") as fh:
        fh.readline()
        for line in fh:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            w, t = line.split("\t")
            rows.append((w, t.strip()))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", required=True)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--exception-type", default="LEXICAL_PRONUNCIATION")
    ap.add_argument("--phenomenon", default="lexical_pronunciation")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    rulings = load_targets(args.targets)
    want = dict(rulings)

    bad = [w for w, _ in rulings if canonicalize(w) != w]
    if bad:
        sys.exit("ABORT: non-canonical target key(s): %s" % bad)

    gold = set()
    with io.open(GOLD, encoding="utf-8-sig") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) > 1:
                gold.add(p[1])
    conflict = [w for w, _ in rulings if w in gold]
    if conflict:
        sys.exit("ABORT: target(s) are Gold rows -> Layer 1 would drop: %s"
                 % conflict)

    note = ("owner ruling %s: explicit target from %s"
            % (time.strftime("%Y-%m-%d"), os.path.basename(args.targets)))

    lx = _lex.default()

    # --- linguistic-validation traps (owner directive 2026-09-29) ----------
    # Traps 1 (compound junction schwa) and 4 (transliteration variant) REWRITE
    # the target reading, so they run on `want` up front: both the in-place
    # update path and the append path then see the corrected target. Traps 2
    # (typo guard) and 3 (invalid sequence) DISCARD and are applied in the
    # append loop below, ahead of the ECHO-skip (the directive's mandated
    # order: a candidate must clear them before it is evaluated for ECHO-skip).
    from nspc.core.text import phonemize_text                     # noqa: E402

    stored = {}
    for _ln in io.open(LEX, encoding="utf-8"):
        if _ln.startswith("#") or not _ln.strip():
            continue
        _p = _ln.rstrip("\n").split("\t")
        if len(_p) >= 2 and _p[0].strip():
            stored[_p[0].strip()] = _p[1].split()

    def _phones_fn(w):
        if w in stored:
            return stored[w]
        try:
            return phonemize_text(w)[0]["phones"].split()
        except Exception:                                         # noqa: BLE001
            return []

    _vocab = gold | set(stored)
    _morphemes = _filters.loan_morphemes()
    _native = gold - _filters.core_morphemes()
    # word -> pinned reading, for trap 5 (E7 option A). A reading-less row must
    # NOT count as pinned, so the trap gets this map, not the bare `stored` set.
    _stored_reading = {k: " ".join(v) for k, v in stored.items()}

    rewritten = []
    for _w, _ph in list(want.items()):
        _cur = _ph.split()
        _rnote = ""
        _cs = _filters.compound_split(_w, _cur, _phones_fn, _morphemes,
                                      native=_native)
        if _cs:
            _cur = list(_cs[2])
            _rnote = ("compound junction schwa deleted (%s+%s)"
                      % (_cs[0], _cs[1]))
        _tf = _filters.translit_fix(_w, _cur)
        if _tf:
            _cur = list(_tf)
            _rnote = (_rnote + "; " if _rnote else "") + u"ण्ट->nT"
        if _rnote:
            want[_w] = " ".join(_cur)
            rewritten.append((_w, _ph, want[_w], _rnote))

    lines = io.open(LEX, encoding="utf-8").read().splitlines()
    out, updated, appended = [], [], []
    seen = set()
    for ln in lines:
        if ln.startswith("#") or not ln.strip():
            out.append(ln)
            continue
        parts = ln.split("\t")
        w = parts[0]
        if w in want and len(parts) >= 12:
            # EXISTING row: updated in place, exactly as before. The
            # forward-only ECHO-skip NEVER touches this branch — that is what
            # keeps every pinned census and all load-bearing metadata intact.
            seen.add(w)
            old = parts[1]
            parts[1] = want[w]
            parts[2] = want[w]
            parts[5] = args.batch
            parts[7] = "TRUE" if want[w].split()[-1] == "a" else "FALSE"
            parts[11] = "%s prev=%s" % (note, old)
            out.append("\t".join(parts))
            if old != want[w]:
                updated.append((w, old, want[w]))
        else:
            out.append(ln)

    echo_skipped = []
    typo_rejected = []
    discards = []
    nt_skipped = []
    heldout_skipped = []
    corrupt_skipped = []
    heldout = load_heldout_words()
    corrupt = _corrupt.load()
    gold_buckets = _typo._buckets(gold)
    for w, ph in rulings:
        if w in seen:
            continue
        # --- owner-ruled CORRUPT words: NEVER pin (2026-12-05) --------------
        # OCR/typo noise is not a lexical item. Pinning it would manufacture a
        # "correct" reading for garbage and poison the governed registry.
        if w in corrupt:
            corrupt_skipped.append(w)
            continue
        # --- blind held-out set: NEVER pin (2026-12-05) ---------------------
        # These words must stay rules-only so the out-of-sample measurement is
        # honest. Skipping here leaves an existing row untouched (there is
        # none by construction) and refuses a new append.
        if w in heldout:
            heldout_skipped.append(w)
            continue
        # the target may have been REWRITTEN by trap 1 / trap 4 above
        ph = want.get(w, ph)
        # --- trap 5: ण्ट spelling of an already-pinned न्ट word (SKIP) ------
        # Owner ruling 2026-10-01 (E7 option A). Both spellings read /n T/, so
        # an ण्ट candidate is a legitimate spelling of a word whose न्ट twin is
        # already pinned; appending it adds only a duplicate row carrying the
        # WRONG reading (retroflex + a spurious final /a/). A reading-less twin
        # does NOT count -- see the ingest_filters docstring.
        if _filters.retroflex_nt_duplicate(w, _stored_reading):
            nt_skipped.append(w)
            continue
        # --- trap 3: Unicode sequence sanitizer (DISCARD) -------------------
        # Runs FIRST: a structurally impossible sequence (matra before virama,
        # e.g. बे्रन्ट) has no correct reading, so it must never be evaluated
        # for the ECHO-skip or appended.
        _bad = _filters.invalid_sequence(w)
        if _bad:
            discards.append((w, "invalid Devanagari sequence %r" % _bad))
            continue
        # --- trap 6: doubled-र / doubled-anusvara scrape artifact (DISCARD) --
        # Owner ruling 2026-10-02: केन्द्र्र / संग्र्रहालय / बैंंकिङ are
        # misspellings -- discard at source, never pin.
        _dbl = _filters.doubled_artifact(w)
        if _dbl:
            discards.append((w, "doubled-consonant artifact %r" % _dbl))
            continue
        # --- trap 7: stem-schwa contradiction (DISCARD) ---------------------
        # R4, owner ruling 2026-10-03. R3 makes a derived form inherit its
        # PINNED ROOT's schwa, but this loop's target is generated with the
        # rule path -- the same rule that over-deletes. A candidate that drops
        # a schwa its own root keeps is the engine's own error and must not be
        # laundered into the lexicon as "verified". Measured: 25 of 25 such
        # disagreements were ECHO rows, 0 human overrides.
        _ss = _filters.stem_schwa_contradiction(w, ph, _stored_reading)
        if _ss:
            discards.append((w, "schwa contradicts pinned root %s (%s)"
                             % (_ss[0], " ".join(_ss[1]))))
            continue
        # TYPO GUARD (owner directive 2026-09-28). A candidate that is a
        # one-MEDIAL-matra near-miss of a Gold word is a misspelling, not a
        # word. It must not be appended -- and, just as important, it must not
        # be left in the registry to be used as evidence against a rule.
        # Worked case: the batch oov_night_20260928_0009 appended `कर्यकारी`
        # (Gold already held `कार्यकारी`), and that typo was then cited as the
        # counterexample that killed the medial-schwa rule in
        # audit/failed_rules.md FR-2026-09-28-01.
        g = _typo.typo_of_policy(w, args.exception_type, gold=gold,
                                 buckets=gold_buckets)
        if g:
            typo_rejected.append((w, g))
            continue
        # --- trap 2: strict typo guard (DISCARD) ----------------------------
        _ty = _filters.typo_suspect(w, _vocab)
        if _ty:
            discards.append((w, "typo of %s (%s)" % (_ty[0], _ty[1])))
            continue
        # FORWARD-ONLY ECHO-SKIP. A genuinely NEW candidate whose target equals
        # the lexicon-bypassed (rule-path) reading is not appended: the engine
        # already derives it, so the row would be pure maintenance. Existing
        # rows are never reached here (they are `seen`), so this cannot move a
        # pinned census.
        if bypassed_reading(lx, w) == ph:
            echo_skipped.append(w)
            continue
        out.append("\t".join([
            w, ph, ph, args.exception_type, args.phenomenon, args.batch,
            "YES", "TRUE" if ph.split()[-1] == "a" else "FALSE",
            "TOKEN_OVERRIDE", "FULL_PRONUNCIATION", "NATIVE", note,
        ]))
        appended.append(w)

    print("targets          : %d" % len(rulings))
    print("gold conflict    : 0 (checked)")
    print("updated (changed): %d" % len(updated))
    for w, o, n in updated:
        print("    ~ %-18s %-34s -> %s" % (w, o, n))
    print("updated (neutral): %d" % (len(seen) - len(updated)))
    print("appended (new)   : %d" % len(appended))
    print("echo-skipped     : %d  (forward-only: target == rule path; "
          "existing rows untouched)" % len(echo_skipped))
    for w in echo_skipped[:20]:
        print("    - %s" % w)
    print("nt-skipped       : %d  (ण्ट spelling of an already-pinned न्ट word; "
          "existing rows untouched)" % len(nt_skipped))
    for w in nt_skipped[:20]:
        print("    - %s" % w)
    print("heldout-skipped  : %d  (blind held-out word; must stay rules-only)"
          % len(heldout_skipped))
    for w in heldout_skipped[:20]:
        print("    - %s" % w)
    print("corrupt-skipped  : %d  (owner-ruled corrupt word; never pinned)"
          % len(corrupt_skipped))
    for w in corrupt_skipped[:20]:
        print("    - %s" % w)
    print("typo-rejected    : %d  (one medial matra from a Gold word; "
          "routed to zt_discards, never appended)" % len(typo_rejected))
    for w, g in typo_rejected[:20]:
        print("    - %-20s ~ Gold %s" % (w, g))
    print("targets rewritten: %d  (trap 1 compound junction / trap 4 ण्ट->nT)"
          % len(rewritten))
    for w, o, n, why in rewritten[:20]:
        print("    ~ %-18s %-34s -> %-30s [%s]" % (w, o, n, why))
    print("discarded (typo/seq): %d  (traps 2 & 3; never appended)"
          % len(discards))
    # R4 (2026-10-03): trap 7's own line -- the aggregate above also carries
    # traps 3/6, so it cannot tell an operator whether trap 7 is alive.
    # DERIVED from the discard list so it can never drift out of sync.
    print("schwa-contradicted: %d  (trap 7: candidate contradicts its pinned "
          "root; never appended)"
          % sum(1 for _w, _why in discards if _why.startswith("schwa contradicts")))
    for w, why in discards[:20]:
        print("    - %-18s [%s]" % (w, why))
    print("batch            : %s" % args.batch)

    if args.dry_run:
        return

    bak = LEX + ".pre_attemptB_%s.bak" % time.strftime("%Y%m%d_%H%M%S")
    shutil.copy2(LEX, bak)
    with io.open(LEX, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(out) + "\n")
    print("backup           : %s" % os.path.basename(bak))
    print("written          : %s" % LEX)

    if typo_rejected:
        with io.open(OUT_D, "a", encoding="utf-8", newline="\n") as fh:
            for w, g in typo_rejected:
                fh.write("%s\tprobable typo of Gold word %s "
                         "(differs by one medial matra)\n" % (w, g))
        print("typo discards    : %d appended to %s"
              % (len(typo_rejected), os.path.relpath(OUT_D, ROOT)))

    if discards:
        with io.open(OUT_D, "a", encoding="utf-8", newline="\n") as fh:
            for w, why in discards:
                fh.write("%s\t%s\n" % (w, why))
        print("trap discards    : %d appended to %s"
              % (len(discards), os.path.relpath(OUT_D, ROOT)))


if __name__ == "__main__":
    main()
