# -*- coding: utf-8 -*-
"""Phase 4 Attempt B — batch-generic, guarded, self-gating resolver.

Designed for the UNATTENDED overnight loop (owner instruction 2026-09-24:
"it is night and continue autonomously; I can only review in the morning").

It applies ONLY the owner's already-established rulings to a flag batch:

  1. Foreign_Loanword_Mishandling + Consonant_Crush
     -> register with the ENGINE's own output (verified == engine). This is
        output-neutral: the engine returns verified_phones, which is exactly
        what it already produced. It cannot change any pronunciation; it only
        marks the word resolved so the flag queue surfaces fresh words.

  2. Gold_Pattern_Mismatch (INTERNAL_SCHWA)
     -> restore the host's internal schwa: target = standalone(host)+suffix.
        This DOES change output, so it is protected by TWO mandatory guards:
          * host guard  — host must be verified (gold/lexicon) or corpus-attested
          * pin guard   — never write a reading a test already pins differently
        A row failing either guard KEEPS the engine output and is held.

Then it runs the Layer 1-3 gate IN-PROCESS and, on ANY failure, restores the
pre-write backup automatically (Fatal Rollback). Nothing is left broken.

Usage:
    python tools/oov_auto_resolve.py --batch audit/oov_flagged_500_batch.tsv \
        --tag auto_cycle1 [--dry-run] [--no-gate]
"""
import argparse
import ast
import csv
import glob
import io
import os
import shutil
import subprocess
import sys
import time
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from nspc.core import lexicon as _lex                      # noqa: E402
from nspc.core import normalize as _nz                     # noqa: E402
from nspc.core import rules as _rules                      # noqa: E402
from nspc.core.text import phonemize_text as _phonemize    # noqa: E402
from tools import typo_guard as _typo                      # noqa: E402
from tools import ingest_filters as _filters               # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
CORPUS = os.path.join(ROOT, "audit", "corpus_latest.txt")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")

# Frozen regression baselines — SINGLE SOURCE OF TRUTH is tools/gate_baseline.py.
# 2026-10-04: this file carried a STALE L3 (`ed45a291…`) while the real baseline
# was `3aba0c58…`, so the cycle gate below failed BY CONSTRUCTION and the
# Fatal-Rollback branch silently discarded every OOV ingest. NEVER re-inline.
from tools.gate_baseline import EXPECTED_GOLD, EXPECTED_L3  # noqa: E402

# A conjunct that is sanctioned Sanskrit phonotactics, not a loan cluster.
_SANSKRIT_CONJUNCT = ("क्ष", "ज्ञ", "त्र", "श्र", "द्य", "ह्म", "द्ध", "द्भ")


def _canon(w):
    """Lexicon keys must be CANONICAL.

    lexicon.lookup() queries `canonicalize(word)` while the loader keys entries by
    the RAW word, so any row whose key is not canonical is a DEAD entry that can
    never match (4 such rows were created on the 2026-09-24 night run).
    canonicalize subsumes NFC (फ़ाट्छ U+095E -> फ़ाट्छ) and also rewrites matra
    order (असाेज -> असोज), so this single guard covers both failure modes.
    """
    return _nz.canonicalize(w)


def bypassed_reading(lx, word):
    """The rule-path (lexicon-bypassed) reading of `word`, or None.

    THE CANONICAL ECHO DEFINITION, behaviourally identical to
    tools/auto_resolve_loans.py:bypassed_reading and
    tools/apply_oov_attemptB.py:bypassed_reading: pop the word's own entry from
    the loaded lexicon, run the rule path, restore the entry in a `finally`.
    Read-only. Returns None on any failure so callers fail OPEN -- a real
    override must never be suppressed because the bypass could not be computed
    (the two errors are not symmetric).
    """
    s = _nz.canonicalize(word)
    saved = lx._entries.pop(s, None)                       # noqa: SLF001
    try:
        toks, *_ = lx.process(word)
        return " ".join(toks)
    except Exception:                                      # noqa: BLE001
        return None
    finally:
        if saved is not None:
            lx._entries[s] = saved                         # noqa: SLF001


def test_pins():
    """word -> {pinned phone strings} from every test dict literal."""
    pins = {}
    for path in glob.glob(os.path.join(ROOT, "tests", "*.py")):
        try:
            tree = ast.parse(io.open(path, encoding="utf-8").read())
        except Exception:                                  # noqa: BLE001
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            for k, v in zip(node.keys, node.values):
                if not (isinstance(k, ast.Constant)
                        and isinstance(k.value, str)):
                    continue
                if not any("\u0900" <= c <= "\u097f" for c in k.value):
                    continue
                ph = None
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    ph = v.value
                elif (isinstance(v, ast.List) and v.elts
                      and all(isinstance(e, ast.Constant)
                              and isinstance(e.value, str) for e in v.elts)):
                    ph = " ".join(e.value for e in v.elts)
                if ph:
                    pins.setdefault(k.value, set()).add(" ".join(ph.split()))
    return pins


def gold_accuracy():
    import csv as _csv
    from nspc.core.text import phonemize_text
    rows = list(_csv.DictReader(io.open(GOLD, encoding="utf-8-sig"),
                                delimiter="\t"))
    # Join ALL occurrences (a numeral Gold row expands to several words).
    # No-op on every single-word Gold row (2026-10-11).
    ok = sum(1 for r in rows
             if " ".join(" ".join(o["phones"].split())
                         for o in phonemize_text(r["word"]))
             == " ".join(r["phones"].split()))
    return ok, len(rows)


def l3_sha():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools",
                                                       "segment_snapshot.py")],
                         capture_output=True, text=True, cwd=ROOT)
    for tok in out.stdout.split():
        if tok.startswith("sha256="):
            return tok.split("=", 1)[1]
    return ""


def l2_ok():
    # Scratch MUST live inside the repo -- see the full note in
    # tools/auto_resolve_loans.py:l2_ok(). Use a FRESH per-process TMPDIR root:
    # --basetemp is rm_rf()'d at STARTUP (a stale dir blocks the gate) and a
    # SHARED TMPDIR root makes pytest prune old session dirs at startup, which
    # can exceed the sandbox guard's 50-entries-per-turn limit (seen: 51). A
    # fresh root has nothing to prune, so a 100%-green suite can never be
    # misread as a FAIL -> false Fatal Rollback.
    # (Fixed 2026-09-29; this is one of THREE pytest entry points.)
    _root = os.path.join(ROOT, ".pytest_tmp", str(os.getpid()))
    os.makedirs(_root, exist_ok=True)
    _env = dict(os.environ)
    _env["TMPDIR"] = _root
    try:
        out = subprocess.run([sys.executable, "-m", "pytest", "-q"],
                             capture_output=True, text=True, cwd=ROOT, env=_env)
    finally:
        try:
            shutil.rmtree(_root)
        except BaseException:                                # noqa: BLE001
            pass
    tail = (out.stdout or "")[-400:]
    # pytest's exit code is authoritative: 0 == all collected tests passed
    # (xfailed/skipped do not fail). Do NOT substring-match "failed" — the
    # summary line "1 xfailed" contains it and caused a false Fatal Rollback.
    return (out.returncode == 0), tail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-gate", action="store_true")
    args = ap.parse_args()

    lx = _lex.default()
    cache = {}

    def ph(w):
        if w not in cache:
            try:
                cache[w] = list(lx.process(w)[0])
            except Exception:                              # noqa: BLE001
                cache[w] = []
        return cache[w]

    gold = set()
    with io.open(GOLD, encoding="utf-8") as fh:
        for ln in fh:
            if ln.strip() and not ln.startswith("#"):
                parts = ln.split("\t")
                if len(parts) >= 2:
                    gold.add(parts[1])

    corpus = set()
    if os.path.exists(CORPUS):
        with io.open(CORPUS, encoding="utf-8", errors="ignore") as fh:
            corpus = {l.strip() for l in fh if l.strip()}

    pins = test_pins()
    suffixes = sorted(_rules._POSTPOS_SET | _rules._COMPOUND_SUFFIXES,
                      key=len, reverse=True)

    def reconstruct(word, engine_phones):
        toks = engine_phones.split()
        for p in suffixes:
            if len(p) < len(word) and word.endswith(p) and len(word) - len(p) >= 2:
                host = word[:-len(p)]
                hp, pp = ph(host), ph(p)
                if not hp or not pp or len(toks) <= len(pp):
                    break
                base = toks[:len(toks) - len(pp)]
                if [t for t in hp if t != "a"] != [t for t in base if t != "a"]:
                    break
                if hp.count("a") <= base.count("a"):
                    break
                verified = (host in gold) or (lx.lookup(host) is not None)
                attested = host in corpus
                return " ".join(hp + pp), host, (verified or attested)
        return None, None, False

    rows = list(csv.DictReader(io.open(os.path.join(ROOT, args.batch),
                                       encoding="utf-8-sig"), delimiter="\t"))
    existing = set()
    stored = {}
    with io.open(LEX, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            _p = ln.rstrip("\n").split("\t")
            existing.add(_p[0])
            if len(_p) >= 2:
                stored[_p[0]] = _p[1].split()

    # --- linguistic-validation traps (owner directive 2026-09-29) ----------
    # Four traps, applied in the mandated order. Traps 2 (typo guard) and 3
    # (invalid sequence) DISCARD and must clear a candidate before it is even
    # considered for ingestion; traps 1 (compound junction schwa) and 4
    # (transliteration variant) REWRITE the target reading.
    _goldset = _typo.load_gold()
    _vocab = _goldset | set(existing)
    _morphemes = _filters.loan_morphemes()
    _native = _goldset - _filters.core_morphemes()
    # word -> reading, for trap 5. A reading-less row (TAG_EXCEPTION stub) must
    # NOT count as pinned, so the map -- not `existing` -- is what the trap gets.
    _stored_reading = {k: " ".join(v) for k, v in stored.items()}

    def _phones_fn(w):
        if w in stored:
            return stored[w]
        try:
            return _phonemize(w)[0]["phones"].split()
        except Exception:                                     # noqa: BLE001
            return []

    discards = []

    BATCH = "oov_auto_%s" % args.tag
    new, held, skipped = [], [], []
    echo_skipped = []
    nt_skipped = []
    n_loan = n_schwa = 0
    # Typo-guard state, loaded once (see the per-row guard below).
    _gold = _typo.load_gold()
    _gb = _typo._buckets(_gold)
    for r in rows:
        w = r["Word"]
        eng = " ".join(r["Generated_Phones"].split())
        cats = r["Flag_Reason_Category"]

        # THIRD guard: lexicon keys must be CANONICAL. lookup() canonicalizes the
        # query but the loader keys by the RAW word, so a non-canonical key is a
        # dead entry that never matches (and, for a non-NFC key, also breaks
        # test_lex_host_composition_audit). Hold such words for review.
        if _canon(w) != w:
            held.append((w, eng, "-", "(none)",
                         "non-canonical spelling; lexicon keys must be canonical"))
            continue

        # --- trap 3: Unicode sequence sanitizer (DISCARD) -------------------
        # A structurally impossible Devanagari sequence (matra before virama,
        # e.g. बे्रन्ट) has no correct reading; never ingest it.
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
        # PINNED ROOT's schwa, but this loop's target is the ENGINE output --
        # produced by the same rule path that over-deletes. A candidate that
        # drops a schwa its own root keeps is the engine's own error and must
        # not be laundered into the lexicon as "verified". Measured: 25 of 25
        # such disagreements were ECHO rows, 0 human overrides.
        _ss = _filters.stem_schwa_contradiction(w, eng, _stored_reading)
        if _ss:
            discards.append((w, "schwa contradicts pinned root %s (%s)"
                             % (_ss[0], " ".join(_ss[1]))))
            continue

        if "Gold_Pattern_Mismatch" in cats:
            tgt, host, ok = reconstruct(w, eng)
            if tgt is None or not ok:
                held.append((w, eng, host or "-", tgt or "(none)",
                             "host not a verified/attested word"))
                tgt = eng
            elif w in pins and tgt not in pins[w]:
                held.append((w, eng, host or "-", tgt,
                             "test-pinned %s" % sorted(pins[w])))
                tgt = eng
            exc, phen = "LEXICAL_PRONUNCIATION", "is_irregular_sandhi"
            note = ("auto-run %s: host-internal schwa restored across the join "
                    "(owner ruling, standalone host + suffix)." % BATCH)
            if tgt == eng:
                note += " [guard: host unverified/pinned -> engine output kept]"
            n_schwa += 1
        else:
            tgt = eng
            if any(c in w for c in _SANSKRIT_CONJUNCT):
                exc, phen = "LEXICAL_PRONUNCIATION", "sanctioned_conjunct"
                note = ("auto-run %s: sanctioned Sanskrit conjunct, accepted "
                        "as generated (output-neutral)." % BATCH)
            else:
                exc, phen = "LOANWORD_PRONUNCIATION", "is_loanword"
                note = ("auto-run %s: English loan cluster, registered with "
                        "engine output (output-neutral)." % BATCH)
            n_loan += 1

        if w in existing:
            skipped.append(w)
            continue
        existing.add(w)

        # --- trap 5: ण्ट spelling of an already-pinned न्ट word (SKIP) ------
        # Owner ruling 2026-10-01 (E7 option A). The English "-ount/-ant"
        # family is written with either न or ण and BOTH read /n T/, so an ण्ट
        # candidate is a legitimate spelling of a word whose न्ट twin is very
        # often already pinned. Appending it adds only a duplicate row carrying
        # the WRONG reading (retroflex + a spurious final /a/: measured
        # अकाउण्ट -> a k a: u N T a vs pinned अकाउन्ट -> a k a: u n T).
        # A reading-less twin does NOT count -- see ingest_filters docstring.
        if _filters.retroflex_nt_duplicate(w, _stored_reading):
            nt_skipped.append(w)
            continue

        # --- traps 1 + 4: compound junction schwa / transliteration --------
        # Both REWRITE the target reading, so the row records knowledge the
        # engine's own derivation gets wrong (an OVERRIDE, not an ECHO).
        _cur = tgt.split()
        _cs = _filters.compound_split(w, _cur, _phones_fn, _morphemes,
                                      native=_native)
        if _cs:
            tgt = " ".join(_cs[2])
            note += (" + compound junction schwa deleted (%s+%s)"
                     % (_cs[0], _cs[1]))
        _tf = _filters.translit_fix(w, tgt.split())
        if _tf:
            tgt = " ".join(_tf)
            note += " + ण्ट->nT"

        # TYPO GUARD. A candidate that is ONE MEDIAL MATRA from a Gold word is a
        # scraped typo, not a spelling variant. Ingesting one fails the
        # test_lexicon_holds_no_unexempted_typo_rows invariant, which trips the
        # L2 gate and rolls the WHOLE batch back -- exactly what silently killed
        # the tatsama resolver on 2026-09-29. Reject here and hold for review.
        # typo_of_policy() is a no-op for the exempt LOANWORD_PRONUNCIATION and
        # VA_EXCEPTION types, so passing every row (incl. the loan rows) is safe.
        _g = _typo.typo_of_policy(w, exc, gold=_gold, buckets=_gb)
        if _g:
            held.append((w, eng, "-", "(none)",
                         "typo of Gold %s (one medial matra)" % _g))
            continue

        # --- trap 2: strict typo guard (DISCARD) ---------------------------
        _ty = _filters.typo_suspect(w, _vocab)
        if _ty:
            discards.append((w, "typo of %s (%s)" % (_ty[0], _ty[1])))
            continue

        # --- forward-only ECHO-SKIP ---------------------------------------
        # A genuinely NEW candidate whose final reading is EXACTLY what the
        # rule path already produces re-states the engine's own default: it
        # contributes nothing, permanently enlarges the maintenance surface,
        # and -- worst -- is written as an "output-neutral" self-pin
        # (verified_phones == engine_phones), which freezes an engine error as
        # VERIFIED data. That defect class is what produced
        # `ब्याकग्राउन्ड -> b y a: k a g r a: u n D` (corrected 2026-10-01).
        # Measured 2026-10-01: 7,203/9,386 rows (77.7 %) and 7/7 of the last
        # night-loan batch are exactly this. Mirrors the skip in
        # tools/auto_resolve_loans.py and tools/apply_oov_attemptB.py.
        # FORWARD-ONLY: `w in existing` was skipped above, so this can never
        # touch an existing row, move a pinned census, or delete metadata.
        # Fail-open: bypassed_reading() returns None if it cannot compute.
        if bypassed_reading(lx, w) == tgt:
            echo_skipped.append(w)
            continue

        retain = "TRUE" if tgt.split() and tgt.split()[-1] == "a" else "FALSE"
        new.append("\t".join([w, tgt, eng, exc, phen, BATCH, "YES", retain,
                              "TOKEN_OVERRIDE", "FULL_PRONUNCIATION", "NATIVE",
                              note]))

    print("batch rows       : %d" % len(rows))
    print("loan/crush rows  : %d" % n_loan)
    print("schwa rows       : %d" % n_schwa)
    print("new lexicon rows : %d" % len(new))
    print("held for review  : %d" % len(held))
    print("skipped (exists) : %d" % len(skipped))
    print("echo-skipped     : %d  (forward-only: target == rule path; "
          "existing rows untouched)" % len(echo_skipped))
    print("nt-skipped       : %d  (ण्ट spelling of an already-pinned न्ट word)"
          % len(nt_skipped))
    print("discarded (typo/seq): %d   (routed to audit/zt_discards.tsv)"
          % len(discards))
    # R4 (2026-10-03): trap 7's own line -- the aggregate above also carries
    # traps 3/6, so it cannot tell an operator whether trap 7 is alive.
    # DERIVED from the discard list so it can never drift out of sync.
    print("schwa-contradicted  : %d   (trap 7: candidate contradicts its pinned "
          "root; never appended)"
          % sum(1 for _w, _why in discards if _why.startswith("schwa contradicts")))
    for _w, _why in discards[:20]:
        print("    - %-18s [%s]" % (_w, _why))

    if args.dry_run:
        print("\n--- sample new rows ---")
        for r in new[:4]:
            print("  ", r[:160])
        print("--- held (engine output kept) ---")
        for w, eng, host, prop, why in held[:30]:
            print("   %-24s host=%-16s %s" % (w, host, why))
        return

    if not new:
        print("nothing to write; exiting without touching the lexicon.")
        return

    bak = LEX + ".pre_%s_%s.bak" % (BATCH, time.strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(LEX, bak)
    with io.open(LEX, "a", encoding="utf-8", newline="\n") as fh:
        for r in new:
            fh.write(r + "\n")
    held_path = os.path.join(ROOT, "audit", "oov_%s_held_for_review.tsv" % args.tag)
    with io.open(held_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tEngine_Phones\tHost\tProposed_Target\tReason\n")
        for w, eng, host, prop, why in held:
            fh.write("%s\t%s\t%s\t%s\t%s\n" % (w, eng, host, prop, why))
    print("backup           : %s" % os.path.basename(bak))
    print("appended         : %d rows -> %s" % (len(new), LEX))
    print("held file        : %s" % os.path.relpath(held_path, ROOT))

    if discards:
        _zd = os.path.join(ROOT, "audit", "zt_discards.tsv")
        with io.open(_zd, "a", encoding="utf-8", newline="\n") as fh:
            for _w, _why in discards:
                fh.write("%s\t%s\n" % (_w, _why))
        print("trap discards    : %d appended to audit/zt_discards.tsv"
              % len(discards))

    if args.no_gate:
        print("gate             : SKIPPED (--no-gate)")
        return

    # ---- Layer 1-3 gate, with automatic Fatal Rollback on any failure ----
    ok, total = gold_accuracy()
    l1 = (ok == EXPECTED_GOLD)
    print("L1 gold          : %d/%d %s" % (ok, total, "OK" if l1 else "FAIL"))
    sha = l3_sha()
    l3 = (sha == EXPECTED_L3)
    print("L3 snapshot      : %s %s" % (sha[:16], "OK" if l3 else "FAIL"))
    l2, tail = l2_ok()
    print("L2 suite         : %s" % ("OK" if l2 else "FAIL"))
    if not l2:
        print("   ...%s" % tail.strip().splitlines()[-1] if tail.strip() else "")

    if l1 and l2 and l3:
        print("GATE             : PASS — kept.")
    else:
        shutil.copy2(bak, LEX)
        print("GATE             : FAIL — Fatal Rollback restored %s"
              % os.path.basename(bak))


if __name__ == "__main__":
    main()
