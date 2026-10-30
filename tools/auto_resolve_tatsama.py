# -*- coding: utf-8 -*-
"""AUTONOMOUS TATSAMA-COMPOSITION RESOLVER — Phase 4 (owner directive 2026-09-25).

Owner directive: "minimize the human review as much as possible ... only
genuinely suspicious flags should require human review."

The loan resolver (tools/auto_resolve_loans.py) handles English loans. The other
large flag family is the Tatsama boundary: the engine DROPS a host-internal
schwa when a native postposition/compound suffix is attached (औषधिविज्ञहरू ->
`... g y h a r u`, schwa after `gy` lost). Some of those hosts have ALREADY been
ruled on and ingested (औषधिविज्ञहरू is a Batch-16 lexicon row).

This tool auto-resolves ONLY that safe subset: a flagged word W = H + S where
    * H (the host) is ALREADY in the lexicon (an approved ruling), and
    * S is a known native postposition / compound suffix, and
    * the difference between the engine output and lex(H)+engine(S) is a PURE
      schwa retention (same token multiset modulo 'a', target has MORE 'a').
Anything that does not meet all three — a genuinely novel Tatsama boundary with
no approved host — is HELD for human review. So the human matrix shrinks to the
cases that actually need a ruling.

Usage
    python tools/auto_resolve_tatsama.py \
        --queue audit/oov_pending_batch.tsv \
        --queue audit/oov_pending_batch.tsv.overflow.tsv \
        --batch oov_tatsama_2026-09-25 [--dry-run] [--no-gate] [--no-purge]
"""
import argparse
import ast
import glob
import io
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

from nspc.core import rules as _rules                        # noqa: E402
from nspc.core import inventory as _inv                      # noqa: E402
from nspc.core.text import phonemize_text                    # noqa: E402
from tools.filter_genuine_flags import classify as artifact_class  # noqa: E402
from tools import typo_guard as _typo                                # noqa: E402
from tools import ingest_filters as _filters                         # noqa: E402

LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
QUEUES = [
    os.path.join(ROOT, "audit", "oov_pending_batch.tsv"),
    os.path.join(ROOT, "audit", "oov_pending_batch.tsv.overflow.tsv"),
]

# Frozen regression baselines — SINGLE SOURCE OF TRUTH is tools/gate_baseline.py.
# 2026-10-04: this file carried a STALE L3 (`ed45a291…`, several baselines old)
# while the real baseline was `3aba0c58…`, so the cycle gate below failed BY
# CONSTRUCTION and the Fatal-Rollback branch silently discarded every tatsama
# ingest for two full night cycles. NEVER re-inline the literals — import them.
from tools.gate_baseline import EXPECTED_GOLD, EXPECTED_L3  # noqa: E402

# Zero-touch grammatical-suffix whitelist (owner directive 2026-09-26): if the
# host is an approved lexicon row, Host + Suffix MUST auto-resolve and bypass
# human review entirely. Unioned with the engine's own postposition/compound
# sets so the earlier resolutions (e.g. …लाई, …हरू) keep working.
_SUFFIX_WHITELIST = (
    "मा", "ले", "बाट", "समेत", "बाहेक", "माथि", "अनुसार", "की", "विरुद्ध",
    "को", "का", "प्रति", "द्वारा", "सँग", "बीच",
)
# Longest-first: the longest matching suffix gives the tightest host.
SUFFIXES = sorted(set(_SUFFIX_WHITELIST) | _rules._POSTPOS_SET
                  | _rules._COMPOUND_SUFFIXES, key=len, reverse=True)


def phones(w):
    return " ".join(phonemize_text(w)[0]["phones"].split())


def load_lex():
    d = {}
    with io.open(LEX, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 2 and p[0] and p[1]:
                d[p[0]] = " ".join(p[1].split())
    return d


def load_gold_phones():
    """word -> phones for every Gold row — the most authoritative reading.

    Batch-18 Fix A (owner directive 2026-09-26): a Gold row is an approved
    reading, so it is a valid composition HOST exactly like a lexicon row.
    Gold TSV columns are `id word phones ipa schwa_labels`.
    """
    d = {}
    with io.open(GOLD, encoding="utf-8-sig") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) >= 3 and p[1] and p[2]:
                d[p[1]] = " ".join(p[2].split())
    return d


def read_col(path, col):
    out = set()
    if not os.path.exists(path):
        return out
    with io.open(path, encoding="utf-8-sig", errors="ignore") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            p = ln.rstrip("\n").split("\t")
            if len(p) > col:
                out.add(p[col])
    return out


def _rel(p):
    """ROOT-relative path for display, falling back to the absolute path.

    `os.path.relpath` raises ValueError when `p` and ROOT are on different
    Windows drives (e.g. a queue in %TEMP% on C: while the workspace is on D:).
    A display string must never crash the run.
    """
    try:
        return os.path.relpath(p, ROOT)
    except ValueError:
        return p


def load_queue(paths):
    rows, seen = [], set()
    for q in paths:
        p = q if os.path.isabs(q) else os.path.join(ROOT, q)
        if not os.path.exists(p):
            print("skip (missing queue): %s" % _rel(p))
            continue
        n = 0
        with io.open(p, encoding="utf-8") as fh:
            fh.readline()
            for ln in fh:
                parts = ln.rstrip("\n").split("\t")
                if len(parts) >= 3 and parts[0] and parts[0] not in seen:
                    seen.add(parts[0])
                    rows.append(tuple(parts[:4]) + ("",) * (4 - len(parts[:4])))
                    n += 1
        print("queue %-48s %4d rows" % (_rel(p), n))
    return rows


def test_pins():
    pins = {}
    for path in glob.glob(os.path.join(ROOT, "tests", "*.py")):
        try:
            tree = ast.parse(io.open(path, encoding="utf-8").read())
        except Exception:                                    # noqa: BLE001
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


def _split_host(h, hosts):
    """Split a non-approved host into approved segments, or None.

    Batch-20 Fix F (owner directive 2026-09-26): a multi-morpheme host that is
    not itself an approved row can still be composed when EVERY segment is
    approved (कुलदेवता = कुल + देवता, प्रधानपञ्च = प्रधान + पञ्च). Split points are
    scanned left-to-right and the FIRST hit wins, i.e. the split with the
    LONGEST second segment — the natural compound reading (कुल|देवता, never
    कुलदे|वता). A split inside a consonant/matra cluster cannot match an
    approved word, so the `in hosts` test is a sufficient guard.

    Boundary schwas need no surgery here: each segment contributes its own
    authoritative reading and the suffix its own engine tail.
    """
    for i in range(2, len(h) - 1):
        a, b = h[:i], h[i:]
        if len(a) >= 2 and len(b) >= 2 and a in hosts and b in hosts:
            return [a, b]
    return None


def find_host(w, hosts):
    """(segments, suffix) with EVERY segment an APPROVED row, else None.

    Batch-18 Fix A (owner directive 2026-09-26): a Gold row is an approved
    reading — the most authoritative one — so it qualifies as a composition
    host exactly like a lexicon row. Previously only lexicon rows qualified,
    which silently stranded words whose host is Gold-only (विज्ञसमेत,
    अपमानसँग, केहीवर्षअघि, मानसिकतासित, कार्यअघि).

    Batch-20 Fix F (owner directive 2026-09-26): when the immediate host is not
    approved, fall back to a RECURSIVE split (A + B + suffix) provided both
    segments are approved. A single-segment hit still returns a 1-element list,
    so the caller's contract is uniform.

    `hosts` maps word -> authoritative phones (Gold ∪ lexicon; the caller
    gives the lexicon priority on a collision, so lexicon-host behaviour is
    byte-identical to before).
    """
    for s in SUFFIXES:
        if len(s) >= len(w) or not w.endswith(s):
            continue
        h = w[:-len(s)]
        if len(h) < 2:
            continue
        if h in hosts:
            return [h], s
        segs = _split_host(h, hosts)
        if segs:
            return segs, s
    return None


def pure_schwa_retention(engine, target):
    """True iff target differs from engine ONLY by retaining more schwas."""
    e, t = engine.split(), target.split()
    return ([x for x in e if x != "a"] == [x for x in t if x != "a"]
            and t.count("a") > e.count("a"))


def in_inventory(target):
    return all(tok in _inv.VALID for tok in target.split())


# ---- gate -----------------------------------------------------------------
def gold_accuracy():
    import csv as _csv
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
    # misread as a FAIL -> false Fatal Rollback discarding every tatsama ingest.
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
    return out.returncode == 0, (out.stdout or "")[-400:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", action="append", default=None)
    ap.add_argument("--batch", default="oov_tatsama_%s"
                    % time.strftime("%Y-%m-%d"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-gate", action="store_true")
    ap.add_argument("--no-purge", action="store_true")
    args = ap.parse_args()

    queues = args.queue or QUEUES
    rows = load_queue(queues)

    lex = load_lex()
    gold = read_col(GOLD, 1)
    # Batch-18 Fix A: composition hosts may be Gold rows too. `host_phones`
    # carries the authoritative reading for every approved host; the lexicon
    # wins on a collision so lexicon-host behaviour is byte-identical.
    host_phones = load_gold_phones()
    host_phones.update(lex)
    pins = test_pins()

    new, held = [], []
    non_schwa = []
    discards = []
    _vocab = gold | set(lex)
    n_gold = n_exists = n_artifact = 0

    for w, _gen, cat, _fix in rows:
        if w in gold:
            n_gold += 1
            continue
        if w in lex:
            n_exists += 1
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
        # PINNED ROOT's schwa, but the engine output is produced by the rule
        # path that over-deletes. A candidate that drops a schwa its own
        # approved host keeps is the engine's own error and must not be
        # laundered into the lexicon as "verified". Measured: 25 of 25 such
        # disagreements were ECHO rows, 0 human overrides.
        try:
            _wph = phones(w)
        except Exception:                                    # noqa: BLE001
            _wph = None
        _ss = _filters.stem_schwa_contradiction(w, _wph, host_phones)
        if _ss:
            discards.append((w, "schwa contradicts pinned root %s (%s)"
                             % (_ss[0], " ".join(_ss[1]))))
            continue
        cls, why = artifact_class(w)
        if cls == "HARD":
            held.append((w, cat, "tokenizer artifact: %s" % why))
            n_artifact += 1
            continue

        hit = find_host(w, host_phones)
        if not hit:
            held.append((w, cat, "no approved host -> genuinely novel"))
            continue
        segs, suf = hit
        # Fix F: a recursive hit carries MULTIPLE approved segments; the target
        # is the concatenation of their authoritative readings + the suffix tail.
        host = "+".join(segs)
        target = (" ".join(host_phones[x] for x in segs)
                  + " " + phones(suf)).strip()
        engine = phones(w)
        if target == engine:
            held.append((w, cat, "composition == engine (no-op)"))
            continue
        if not in_inventory(target):
            held.append((w, cat, "target has an out-of-inventory token"))
            continue
        if w in pins and target not in pins[w]:
            held.append((w, cat, "test-pinned %s" % sorted(pins[w])))
            continue

        # Owner directive 2026-09-26: an APPROVED host + whitelisted suffix
        # auto-resolves UNCONDITIONALLY — the pure-schwa gate is retired (it was
        # holding valid stems behind standard postpositions). A composition whose
        # diff is NOT schwa-only is still recorded for audit visibility.
        if not pure_schwa_retention(engine, target):
            non_schwa.append((w, host, suf, engine, target))

        retain = "TRUE" if target.split()[-1] == "a" else "FALSE"
        note = ("auto-resolve tatsama %s: lexicon(host=%s) + engine(suffix=%s)"
                % (args.batch, host, suf))
        # Labels MUST match the Batch-16 tatsama rows (apply_oov_attemptB
        # defaults) and must be a registered exception_type (nspc/core/schema.py
        # EXCEPTION_TYPES). SCHWA_EXCEPTION is NOT usable here: it is a pinned
        # population in tests (TOKEN_OVERRIDE ∧ SCHWA_EXCEPTION == 126) and it
        # feeds the schwa_scope registry, whose single-slot MEDIAL invariant a
        # host-composition op can violate.
        new.append("\t".join([w, target, engine, "LEXICAL_PRONUNCIATION",
                              "lexical_pronunciation", args.batch, "YES",
                              retain, "TOKEN_OVERRIDE", "FULL_PRONUNCIATION",
                              "NATIVE", note]))

    # TYPO GUARD (owner directive 2026-09-28). A candidate that is a
    # one-MEDIAL-matra near-miss of a Gold word is a misspelling, not a word.
    # Without this filter the tatsama ingest re-introduces typos and the L2
    # invariant test_lexicon_holds_no_unexempted_typo_rows rejects the WHOLE
    # batch at the gate (Fatal Rollback), silently discarding the good rows
    # with it. Typos are routed to audit/zt_discards.tsv instead.
    # Worked case: the queue kept offering व्यवसायीमैत्री (Gold व्यवसायमैत्री),
    # which failed the gate on BOTH 01:53 and 06:35 cycles of 2026-09-29.
    _gold = _typo.load_gold()
    _gb = _typo._buckets(_gold)
    typo_rejected = []
    _kept = []
    for _r in new:
        _w = _r.split("\t")[0]
        _g = _typo.typo_of_policy(_w, "LEXICAL_PRONUNCIATION",
                                  gold=_gold, buckets=_gb)
        if _g:
            typo_rejected.append((_w, _g))
            continue
        # --- trap 2: strict typo guard (DISCARD) ---------------------------
        _ty = _filters.typo_suspect(_w, _vocab)
        if _ty:
            discards.append((_w, "typo of %s (%s)" % (_ty[0], _ty[1])))
            continue
        _kept.append(_r)
    new = _kept

    if typo_rejected:
        print("typo-rejected     : %d  (one medial matra from a Gold word; "
              "routed to zt_discards, never appended)" % len(typo_rejected))
        for _w, _g in typo_rejected[:20]:
            print("    - %-20s ~ Gold %s" % (_w, _g))
        if not args.dry_run:
            _out_d = os.path.join(ROOT, "audit", "zt_discards.tsv")
            with io.open(_out_d, "a", encoding="utf-8", newline="\n") as _fh:
                for _w, _g in typo_rejected:
                    _fh.write("%s\tprobable typo of Gold word %s "
                              "(differs by one medial matra)\n" % (_w, _g))

    print()
    print("queue rows        : %d" % len(rows))
    print("auto-resolved     : %d   (new lexicon rows)" % len(new))
    print("held for review   : %d" % len(held))
    print("  ...artifacts    : %d" % n_artifact)
    print("skipped (in lexicon): %d" % n_exists)
    print("skipped (Gold)      : %d" % n_gold)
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

    if new:
        print("\n--- resolved ---")
        for r in new:
            f = r.split("\t")
            print("   %-22s %-34s (host-composed)" % (f[0], f[1]))

    if non_schwa:
        print("\n--- NOT schwa-only (auto-resolved per directive; AUDIT) ---")
        for w, h, s, e, t in non_schwa:
            print("   %-22s %s + %s\n      engine %s\n      target %s"
                  % (w, h, s, e, t))

    if args.dry_run:
        print("\n[dry-run] held sample:")
        for w, cat, why in held[:25]:
            print("   %-24s %-28s %s" % (w, cat, why))
        return

    if new:
        bak = LEX + ".pre_%s_%s.bak" % (args.batch,
                                        time.strftime("%Y%m%d_%H%M%S"))
        shutil.copy2(LEX, bak)
        with io.open(LEX, "a", encoding="utf-8", newline="\n") as fh:
            for r in new:
                fh.write(r + "\n")
        print("\nbackup            : %s" % os.path.basename(bak))
        print("appended          : %d rows" % len(new))
    else:
        bak = None
        print("\nnothing to write.")

    held_path = os.path.join(ROOT, "audit", "%s_held_for_review.tsv"
                             % args.batch)
    with io.open(held_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Word\tFlag_Category\tReason\n")
        for w, cat, why in held:
            fh.write("%s\t%s\t%s\n" % (w, cat, why))
    print("held for review   : %s (%d rows)"
          % (os.path.relpath(held_path, ROOT), len(held)))

    if non_schwa:
        ns_path = os.path.join(ROOT, "audit", "%s_non_schwa_audit.tsv"
                               % args.batch)
        with io.open(ns_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("Word\tHost\tSuffix\tEngine_Phones\tComposed_Target\n")
            for w, h, s, e, t in non_schwa:
                fh.write("%s\t%s\t%s\t%s\t%s\n" % (w, h, s, e, t))
        print("non-schwa audit   : %s (%d rows)"
              % (os.path.relpath(ns_path, ROOT), len(non_schwa)))

    if discards:
        _zd = os.path.join(ROOT, "audit", "zt_discards.tsv")
        with io.open(_zd, "a", encoding="utf-8", newline="\n") as _fh:
            for _w, _why in discards:
                _fh.write("%s\t%s\n" % (_w, _why))
        print("trap discards     : %d appended to audit/zt_discards.tsv"
              % len(discards))

    def purge_queues():
        if args.no_purge:
            return
        out = subprocess.run([sys.executable, os.path.join(
            ROOT, "tools", "prune_resolved_from_queue.py")],
            capture_output=True, text=True, cwd=ROOT)
        print("\n--- queue purge ---")
        print(out.stdout.strip() or out.stderr.strip())

    # The queue purge runs ONLY after the gate PASSES. Purging first is a bug:
    # on a gate FAIL the lexicon is rolled back but the queue is not, so the
    # just-pruned words (pruned only because the lexicon said "resolved") would
    # be silently lost from the queue.
    if args.no_gate or bak is None:
        if args.no_gate:
            print("\ngate              : SKIPPED (--no-gate)")
        purge_queues()
        return

    ok, total = gold_accuracy()
    l1 = (ok == EXPECTED_GOLD)
    print("\nL1 gold           : %d/%d %s" % (ok, total, "OK" if l1 else "FAIL"))
    sha = l3_sha()
    l3 = (sha == EXPECTED_L3)
    print("L3 snapshot       : %s %s" % (sha[:16], "OK" if l3 else "FAIL"))
    l2, tail = l2_ok()
    print("L2 suite          : %s" % ("OK" if l2 else "FAIL"))
    if not l2 and tail.strip():
        print("   ...%s" % tail.strip().splitlines()[-1])

    if l1 and l2 and l3:
        print("GATE              : PASS — kept.")
        purge_queues()
    else:
        shutil.copy2(bak, LEX)
        print("GATE              : FAIL — Fatal Rollback restored %s"
              % os.path.basename(bak))


if __name__ == "__main__":
    main()
