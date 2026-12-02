# -*- coding: utf-8 -*-
"""A5: READ-ONLY full-population invariant finder (v4, 2026-11-12).

Why this exists
---------------
`tools/oov_flag_corpus.py` skips every Gold word and every governed lexicon
word, so the overnight loop could never see an error inside the population it
already knows. This tool scans the WHOLE corpus instead. It does not edit the
engine, Gold, the governed lexicon, or any reading.

It rebuilds the frozen v4 spelling-variant parity groups over ALL words,
including Gold / governed / standalone words, and emits machine-readable
candidates with:

  * an INDEPENDENT authority (live Gold row or a real governed OVERRIDE that is
    not an ECHO and was not written by an earlier `auto_*` cycle);
  * a verdict (`AUTO_FIX` or `HOLD` with a reason);
  * a repetition `shape` signature for the v4 ledger.

`AUTO_FIX` here is a CANDIDATE, not a write. Only a full v4 cycle with a
fresh-interpreter A/B, row classification, gate, and byte-proven commit may
apply it. No accuracy percentage is produced: this is a CONSISTENCY oracle.

Batching
--------
One fresh interpreter per <= `--batch-size` words, because the engine memoises
onto function objects. A single long-lived process is not used.

Usage
-----
    python tools/full_population_finder.py --cycle-tag 20261112_1400
    python tools/full_population_finder.py --corpus audit/corpus_latest.txt \
        --out audit/full_population_candidates.tsv --batch-size 10000
"""
import argparse
import collections
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.repetition_ledger import (           # noqa: E402
    batch_candidates, load as load_ledger,
    update as update_ledger, write as write_ledger,
)

POLICY = os.path.join(ROOT, "tools", "v4_invariant_policy.json")
CORPUS = os.path.join(ROOT, "audit", "corpus_latest.txt")
FREQ = os.path.join(ROOT, "audit", "corpus_freq_baseline_20261106.tsv")
GOLD = os.path.join(ROOT, "data", "gold", "gold.tsv")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
STANDALONE = os.path.join(ROOT, "nspc", "data", "standalone_words.tsv")
OUT = os.path.join(ROOT, "audit", "full_population_candidates.tsv")
SUMMARY = os.path.join(ROOT, "audit", "full_population_summary.json")
LEDGER = os.path.join(ROOT, "audit", "repetition_ledger.json")

VISARGA = "\u0903"
SHORT_DAT = "\u0932\u093e\u0907"      # लाइ
LONG_DAT = "\u0932\u093e\u0908"       # लाई


def load_policy(path=POLICY):
    with io.open(path, encoding="utf-8") as fh:
        p = json.load(fh)
    if p.get("policy_id") != "NSPC-INVARIANT-POLICY-v1-20261112":
        raise ValueError("unexpected invariant policy: %r" % p.get("policy_id"))
    return p


def devanagari(w):
    return bool(w) and "\u0900" <= w[0] <= "\u097f"


def read_words(path, limit=0):
    out, seen = [], set()
    with io.open(path, encoding="utf-8-sig", errors="ignore") as fh:
        for ln in fh:
            w = ln.strip()
            if not w or w.startswith("#") or not devanagari(w) or w in seen:
                continue
            seen.add(w)
            out.append(w)
            if limit and len(out) >= limit:
                break
    return out


def worker(words_path, out_path):
    """One fresh interpreter == one batch. Writes word<TAB>reading<TAB>status."""
    from nspc.core import lexicon as _lex
    lx = _lex.Lexicon()
    with io.open(words_path, encoding="utf-8") as src, \
            io.open(out_path, "w", encoding="utf-8", newline="\n") as dst:
        for line in src:
            w = line.strip()
            if not w:
                continue
            try:
                toks = lx.process(w)[0]
                reading = " ".join(toks) if toks else ""
                status = "OK" if toks else "NO_TOKENS"
            except Exception as exc:               # noqa: BLE001
                reading, status = "", "ERR:" + type(exc).__name__
            dst.write("%s\t%s\t%s\n" % (w, reading, status))


class _TempDir(object):
    """Throwaway directory that also works where tempfile's own 0o700 creation
    cannot be reopened by its owner (a Windows DACL quirk)."""

    def __init__(self, prefix):
        self.prefix = prefix
        self.path = None

    def __enter__(self):
        self.path = tempfile.mkdtemp(prefix=self.prefix)
        try:
            probe = os.path.join(self.path, ".probe")
            with io.open(probe, "w", encoding="utf-8") as fh:
                fh.write("x")
            os.unlink(probe)
        except OSError:
            shutil.rmtree(self.path, ignore_errors=True)
            self.path = os.path.join(
                tempfile.gettempdir(),
                self.prefix + next(tempfile._get_candidate_names()))
            os.makedirs(self.path, 0o777)
        return self.path

    def __exit__(self, *exc):
        shutil.rmtree(self.path, ignore_errors=True)
        return False


def run_batches(words, batch_size):
    """Return (readings, status_counter, n_batches), one fresh process/batch."""
    if batch_size < 1:
        raise ValueError("batch-size must be >= 1")
    readings, status, n_batches = {}, collections.Counter(), 0
    me = os.path.abspath(__file__)
    with _TempDir("nspc_fpf_") as td:
        for i in range(0, len(words), batch_size):
            chunk = words[i:i + batch_size]
            idx = i // batch_size + 1
            bf = os.path.join(td, "words_%04d.txt" % idx)
            sf = os.path.join(td, "shard_%04d.tsv" % idx)
            with io.open(bf, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("\n".join(chunk) + "\n")
            r = subprocess.run(
                [sys.executable, me, "--worker", "--words", bf, "--out", sf],
                cwd=ROOT, capture_output=True, text=True, timeout=1800)
            if r.returncode != 0:
                raise RuntimeError("batch %d failed: %s\n%s"
                                   % (idx, r.stdout, r.stderr))
            with io.open(sf, encoding="utf-8") as fh:
                for line in fh:
                    w, reading, st = line.rstrip("\r\n").split("\t")
                    readings[w] = reading
                    status[st] += 1
            n_batches += 1
    return readings, status, n_batches


def load_gold(path=GOLD):
    d = {}
    with io.open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            p = line.rstrip("\r\n").split("\t")
            if p and p[0].isdigit() and len(p) >= 3 and p[2].strip():
                d[p[1]] = " ".join(p[2].split())
    return d


def load_governed_meta(path=LEX):
    """word -> provenance. `independent` is the hardened R3 authority gate."""
    d = {}
    with io.open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            r = line.rstrip("\r\n").split("\t")
            if len(r) < 11:
                continue
            phones = r[1].strip()
            if not phones:
                continue
            src, batch, engine = r[10].strip(), r[5].strip(), r[2].strip()
            d[r[0]] = dict(
                phones=phones, engine=engine, batch=batch, phones_source=src,
                independent=(src in ("NATIVE", "GOLD_DERIVED")
                             and phones != engine          # not an ECHO
                             and not batch.startswith("auto_")))
    return d


def load_standalone(path=STANDALONE):
    s = set()
    if not os.path.isfile(path):
        return s
    with io.open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            w = line.strip().split("\t")[0]
            if w and not w.startswith("#"):
                s.add(w)
    return s


def load_freq(path=FREQ):
    d = {}
    with io.open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            p = line.rstrip("\r\n").split("\t")
            if len(p) >= 2 and p[1].isdigit():
                d[p[0]] = int(p[1])
    return d


def fold(w, policy):
    s, cls = w, set()
    for a, b, name in policy["fold_pairs"]:
        if a in s:
            cls.add(name)
            s = s.replace(a, b)
    if s.endswith(VISARGA):
        cls.add("VISARGA")
        s = s.rstrip(VISARGA)
    return s, frozenset(cls)


def shape_signature(word, classes, policy):
    """Stable `FOLD:*|DATIVE:*|CASE:*` signature for the repetition ledger."""
    parts = ["FOLD:" + c for c in sorted(classes)]
    for suffix in sorted(policy["suffixes"], key=len, reverse=True):
        if word.endswith(suffix):
            if suffix in (SHORT_DAT, LONG_DAT):
                parts.append("DATIVE:" + suffix)
            else:
                parts.append("CASE:" + suffix)
            break
    return "|".join(parts) if parts else "UNCLASSIFIED"


def build_groups(words, readings, policy):
    groups = collections.defaultdict(lambda: dict(forms=set(), classes=set()))
    for w in words:
        if len(w) < 3 or not readings.get(w):
            continue
        key, cls = fold(w, policy)
        groups[key]["forms"].add(w)
        groups[key]["classes"] |= set(cls)
    return {k: g for k, g in groups.items() if len(g["forms"]) >= 2}


def classify_groups(groups, readings, gold, gmeta, governed, standalone,
                    freq, policy):
    safe = set(policy["safe_fold_classes"])
    unsafe = set(policy["unsafe_fold_classes"])
    threshold = int(policy["frequency_threshold"])
    rows, ok_rows = [], 0

    for key, g in groups.items():
        classes = frozenset(g["classes"])
        forms = sorted(g["forms"])
        good = {w: readings.get(w, "") for w in forms if readings.get(w)}
        if len(set(good.values())) <= 1:
            continue                         # no observed inconsistency

        def is_authority(w):
            return w in gold or (w in gmeta and gmeta[w]["independent"])

        def authority_value(w):
            return gold.get(w) or (gmeta.get(w) or {}).get("phones")

        authorities = [w for w in forms if is_authority(w)]
        had_governed_authority = any(w in gmeta for w in forms)
        authority_word = authority_reading = None
        if len(authorities) == 1:
            authority_word = authorities[0]
            authority_reading = authority_value(authority_word)
        elif authorities and len({authority_value(w) for w in authorities}) == 1:
            authority_word = authorities[0]
            authority_reading = authority_value(authority_word)

        for w in forms:
            r = good.get(w, "")
            if not r:
                continue
            known = ("GOLD" if w in gold else
                     "GOVERNED" if w in governed else
                     "STANDALONE" if w in standalone else "CORPUS_ONLY")
            row = dict(
                word=w, reading=r, target=authority_reading or "",
                authority=authority_word or "", group=key,
                classes="|".join(sorted(classes)),
                shape=shape_signature(w, classes, policy),
                freq=freq.get(w, 0), known=known)
            if w in gold:
                row.update(verdict="HOLD", reason="IS_GOLD_EVIDENCE")
            elif w in governed:
                row.update(verdict="HOLD", reason="HAS_GOVERNED_PIN")
            elif not authority_reading:
                row.update(verdict="HOLD", reason=(
                    "NO_INDEPENDENT_AUTHORITY" if had_governed_authority
                    else "NO_ATTESTED_AUTHORITY"))
            elif r == authority_reading:
                ok_rows += 1
                continue
            elif not classes or not (classes <= safe) or (classes & unsafe):
                row.update(verdict="HOLD", reason="UNSAFE_OR_UNVETTED_FOLD_CLASS")
            elif row["freq"] < threshold:
                row.update(verdict="HOLD", reason="BELOW_FREQ_THRESHOLD")
            elif w in standalone:
                row.update(verdict="HOLD", reason="STANDALONE_VOCAB_WORD")
            else:
                row.update(verdict="AUTO_FIX", reason="ATTESTED_AUTHORITY")
            rows.append(row)
    return rows, ok_rows


def write_candidates(path, rows):
    cols = ("word", "reading", "target", "authority", "verdict", "reason",
            "shape", "group", "classes", "freq", "known")
    out_dir = os.path.dirname(path) or "."
    os.makedirs(out_dir, exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# " + "\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join(str(r[c]) for c in cols) + "\n")
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", action="store_true",
                    help=argparse.SUPPRESS)
    ap.add_argument("--words", help=argparse.SUPPRESS)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--corpus", default=CORPUS)
    ap.add_argument("--policy", default=POLICY)
    ap.add_argument("--freq", default=FREQ)
    ap.add_argument("--summary", default=SUMMARY)
    ap.add_argument("--ledger", default=LEDGER)
    ap.add_argument("--no-ledger", action="store_true")
    ap.add_argument("--cycle-tag", default="")
    ap.add_argument("--batch-size", type=int, default=10000)
    ap.add_argument("--limit", type=int, default=0,
                    help="read only the first N corpus words (smoke tests)")
    a = ap.parse_args()

    if a.worker:
        if not a.words or not a.out:
            ap.error("--worker requires --words and --out")
        worker(a.words, a.out)
        return 0

    policy = load_policy(a.policy)
    words = read_words(a.corpus, a.limit)
    readings, status, n_batches = run_batches(words, a.batch_size)
    gold, gmeta = load_gold(), load_governed_meta()
    governed = set(gmeta)
    standalone, freq = load_standalone(), load_freq(a.freq)
    groups = build_groups(words, readings, policy)
    rows, ok_rows = classify_groups(groups, readings, gold, gmeta, governed,
                                    standalone, freq, policy)
    write_candidates(a.out, rows)

    shape_counts = collections.Counter(r["shape"] for r in rows)
    verdicts = collections.Counter(r["verdict"] for r in rows)
    known_rows = sum(1 for r in rows if r["known"] != "CORPUS_ONLY")
    summary = dict(
        policy_id=policy["policy_id"], source_registry=policy["source_registry"],
        scope=policy["scope"], population=len(words), batches=n_batches,
        read_status=dict(status), parity_groups=len(groups),
        candidate_rows=len(rows), auto_fix=verdicts["AUTO_FIX"],
        hold=verdicts["HOLD"], already_matching_authority=ok_rows,
        known_rows=known_rows,
        gold_rows_seen=sum(1 for w in words if w in gold),
        governed_rows_seen=sum(1 for w in words if w in governed),
        shapes=dict(shape_counts), output=os.path.abspath(a.out))
    if not a.no_ledger:
        tag = a.cycle_tag or time.strftime("%Y%m%d_%H%M%S")
        led = load_ledger(a.ledger)
        update_ledger(led, tag, shape_counts, policy)
        write_ledger(a.ledger, led)
        summary["ledger_cycles"] = len(led["cycles"])
        summary["batch_candidates"] = len(batch_candidates(led))

    with io.open(a.summary, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")

    print("population      : %d" % summary["population"])
    print("batches         : %d" % summary["batches"])
    print("candidates      : %d" % summary["candidate_rows"])
    print("auto_fix        : %d" % summary["auto_fix"])
    print("hold            : %d" % summary["hold"])
    print("known rows      : %d" % summary["known_rows"])
    print("shapes          : %d" % len(summary["shapes"]))
    print("batch_candidates: %d" % summary.get("batch_candidates", 0))
    print("read_status     : %s" % dict(status))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:                                      # noqa: BLE001
        pass
    raise SystemExit(main())
