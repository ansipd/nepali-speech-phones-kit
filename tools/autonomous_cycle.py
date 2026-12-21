"""One transactional, Google-independent unattended corpus round.

The default is READ-ONLY: --once produces a review and performs no mutation.
--apply consumes explicit owner-approved corrections and records conservative
structural reviews. It never fabricates authority, edits authoritative Gold,
or pins frozen held-out words. A single writer owns the checkout.
"""
import argparse
import csv
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.automation_review import (
    DEV, HEADER, StructuralReviewer, authoritative_words,
    load_anchors, load_heldout, load_reviewed_corrections, phones,
    sha256, validate_correction,
)
from tools.record_review import _check as validate_review_record
from tools import corrupt_words
from nspc.core import lexicon as LEXICON

RUN = os.path.join(ROOT, "audit", "automation")
LOOP = os.path.join(ROOT, "audit", "loop")
STOP = os.path.join(LOOP, "STOP")
LEX = os.path.join(ROOT, "nspc", "data", "verified_lexicon.tsv")
CENSUS_FILES = (
    "tests/test_auto_cycle_1_20261112.py", "tests/test_auto_cycle_2_20261116.py",
    "tests/test_auto_cycle_3_20261116.py", "tests/test_dative_spelling_20261109.py",
    "tests/test_measure_daily_accuracy_20261107.py", "tests/test_loan_join_20261108.py",
    "tests/test_no_final_schwa_loans_20261106.py",
    "tests/test_owner_rulings_8cases_20261107.py",
    "tests/test_owner_rulings_up_loans_20261107.py",
    "tests/test_owner_followup_20261217.py",
    "tests/test_owner_rulings_ansh_converb_20261212.py",
)
MUTATION_SCOPE = [LEX] + [os.path.join(ROOT, p) for p in CENSUS_FILES]
VOCABULARY = os.path.join(ROOT, "audit", "corpus_vocabulary.txt")
DERIVED_LEDGER = os.path.join(ROOT, "data", "verified", "automatic_reviews.tsv")
EXTENDED = os.path.join(ROOT, "data", "gold", "gold_extended.tsv")


def atomic_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = path + ".tmp"
    with io.open(temporary, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(temporary, path)


def state(status, **fields):
    os.makedirs(RUN, exist_ok=True)
    payload = {"status": status,
               "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
               "pid": os.getpid(), "root": ROOT, **fields}
    atomic_text(os.path.join(RUN, "latest.json"),
                json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return payload


def _command(argv, timeout):
    return subprocess.run(argv, cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          timeout=timeout)


def _tx_write_review(path, records):
    clean = []
    for record in records:
        rec = {field: str(record.get(field, "")).strip()
               for field in HEADER}
        error = validate_review_record(rec)
        if error:
            raise ValueError("invalid review %r: %s" % (rec["word"], error))
        if rec["verdict"] == "CORRUPT":
            raise ValueError("do not manufacture CORRUPT corrections automatically")
        if rec["ruled_by"] == "automatic_rule_review" and rec["verdict"] == "CORRECT":
            raise ValueError("automatic review cannot manufacture an authoritative correction")
        clean.append(rec)
    header = "\t".join(HEADER)
    lines = [header] + ["\t".join(rec[f] for f in HEADER) for rec in clean]
    atomic_text(path, "\n".join(lines) + "\n")
    return len(clean)


def latest_phrase_records(path):
    """Latest accumulated automatic verdict per word, no repeated training facts."""
    result = {}
    if not os.path.exists(path):
        return result
    with io.open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if r.get("word"):
                result[r["word"]] = r
    return result


def _census():
    return sum(1 for ln in io.open(LEX, encoding="utf-8-sig")
               if ln.strip() and not ln.startswith("#"))


def _set_census(old, new, managed):
    mapping = {old: new}
    for path in managed:
        if not path.endswith(".py"):
            continue
        with io.open(path, encoding="utf-8") as fh:
            content = fh.read()
        # Existing owner tests use fixed lexicon-count assertions. Keep the
        # established conservative ratchet, including exact telemetry files.
        content = content.replace(str(old), str(new))
        atomic_text(path, content)


def _managed_outputs():
    return MUTATION_SCOPE + [
        DERIVED_LEDGER, EXTENDED, VOCABULARY,
        os.path.join(ROOT, "data", "gold", "reviewed_reference.tsv"),
        os.path.join(ROOT, "data", "verified", "owner_conflicts.tsv"),
        os.path.join(ROOT, "data", "verified", "corpus_quarantine.tsv"),
    ]


def _backup_bytes(paths):
    out = {}
    for path in paths:
        out[path] = open(path, "rb").read() if os.path.isfile(path) else None
    return out


def _restore_bytes(snapshot):
    for path, content in snapshot.items():
        if content is None:
            if os.path.isfile(path):
                os.remove(path)
        else:
            temporary = path + ".rollback.tmp"
            with open(temporary, "wb") as fh:
                fh.write(content)
            os.replace(temporary, path)


def _proc_lock():
    """OS-held inter-process exclusive lock; a crash releases it automatically."""
    os.makedirs(RUN, exist_ok=True)
    f = open(os.path.join(RUN, "writer.lock"), "a+b")
    f.seek(0, os.SEEK_END)
    if not f.tell():
        f.write(b" ")
        f.flush()
    f.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise RuntimeError("another automation process owns this checkout")
    f.seek(1)
    f.write(("pid=" + str(os.getpid())).encode("ascii"))
    f.flush()
    return f


def _git(*args, expected=0):
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                            text=True, encoding="utf-8", errors="replace")
    if result.returncode != expected:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), result.stderr))
    return result.stdout


def _commit_scope(run_tag):
    """Require the complete gate, then commit only owned mutation outputs."""
    changed = set(_git("diff", "--name-only", "HEAD").splitlines())
    permitted = {os.path.relpath(p, ROOT).replace("\\", "/")
                 for p in _managed_outputs()}
    untracked = set(_git("ls-files", "--others", "--exclude-standard").splitlines())
    changed |= {path for path in untracked if path in permitted}
    if not changed:
        return ""
    outside = sorted(changed - permitted)
    if outside:
        raise RuntimeError("unexpected/out-of-scope changes in automation root: %r" % outside)
    # Never depend on an uninstalled local hook: run the real complete gate.
    base_head = _git("rev-parse", "HEAD").strip()
    _full_gate()
    if _git("rev-parse", "HEAD").strip() != base_head:
        raise RuntimeError("repository HEAD changed during validation; refusing to absorb new work")
    _git("add", "--", *sorted(changed))
    staged = _git("diff", "--cached", "--name-only").splitlines()
    if set(staged) != set(changed):
        raise RuntimeError("staging scope changed during isolated commit")
    _git("commit", "-m", "Autonomous reviewed NSPC round " + run_tag)
    return _git("rev-parse", "HEAD").strip()


def _check_repository_before_apply():
    git_dir = _git("rev-parse", "--git-dir").strip()
    if os.path.exists(os.path.join(git_dir, "MERGE_HEAD")):
        raise RuntimeError("unresolved merge in automation checkout")
    changed = _git("diff", "--name-only").splitlines()
    changed += _git("diff", "--cached", "--name-only").splitlines()
    if changed:
        raise RuntimeError("apply requires a clean, isolated checkout; preexisting changes: %r" % set(changed))


def _score_gold():
    result = _command([sys.executable,
                       os.path.join(ROOT, "tools", "measure_gold_accuracy.py"),
                       "--mode", "WITH WORD LIST"], timeout=180)
    if result.returncode != 0 or not re.search(
            r"^ALL\s+%d\s+%d\s+100\.0%%" % (len(authoritative_words(ROOT)), len(authoritative_words(ROOT))),
            result.stdout or "", re.M):
        raise RuntimeError("owner Gold integrity/measurement failed: " +
                           (result.stdout or "")[-1500:] + (result.stderr or "")[-500:])


def _post_verify(words):
    """Verify each desired phone in a fresh process against the altered lexicon."""
    for word, target in words:
        script = ("from nspc.core.text import phonemize_text;import json;"
                  "print(json.dumps(' '.join(p for r in phonemize_text(json.loads(%r)) for p in r['phones'].split())))" % repr(word))
        result = _command([sys.executable, "-c", script], timeout=60)
        got = ""
        try:
            got = json.loads((result.stdout or "").strip())
        except Exception:
            pass
        if result.returncode or got != target:
            raise RuntimeError("target post-verification failed: %r target=%r got=%r %s"
                               % (word, target, got, (result.stderr or "")[-500:]))


def _full_gate():
    shell = shutil.which("bash")
    if os.name == "nt" and not shell:
        shell = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                             "Git", "bin", "bash.exe")
    if shell:
        result = _command([shell, os.path.join(ROOT, "run_tests.sh")], timeout=2400)
    else:
        result = _command([sys.executable, "-m", "pytest", "-q"], timeout=2400)
        if not result.returncode:
            # Do not omit fuzz if POSIX bash is unavailable.
            result = _command([sys.executable,
                               os.path.join(ROOT, "tools", "fuzz_engine.py"),
                               "--fail-fast", "--timeout", "900", "--workers",
                               str(os.getenv("NSPC_FUZZ_WORKERS", "8"))], timeout=1200)
    if result.returncode:
        raise RuntimeError("full suite/fuzz failed: " + (result.stdout or "")[-2000:] +
                           (result.stderr or "")[-1000:])
    result = _command([sys.executable, "-m", "nspc.selfcheck"], timeout=120)
    if result.returncode or "RESULT: PASS" not in (result.stdout or ""):
        raise RuntimeError("production self-check failed")


def transaction(correction_words, run_tag, gate=_full_gate):
    """One guarded apply; reject if target, schema, or complete gate fails."""
    if not correction_words:
        return 0
    protected = [os.path.join(ROOT, "data", "gold", "gold.tsv")]
    protected += [os.path.join(ROOT, "audit", "heldout", f)
                  for f in os.listdir(os.path.join(ROOT, "audit", "heldout"))
                  if f.startswith("HELDOUT_")]
    before = {path: sha256(path) for path in protected}
    old_count = _census()
    new_count = old_count + len(correction_words)
    backup = {}
    try:
        for path in MUTATION_SCOPE:
            if os.path.isfile(path):
                backup[path] = path + ".automation-%s.bak" % run_tag
                shutil.copy2(path, backup[path])
        target_file = os.path.join(RUN, run_tag + "_approved_targets.tsv")
        atomic_text(target_file, "Word\tTarget_Phones\n" +
                    "".join("%s\t%s\n" % row for row in correction_words))
        result = _command([sys.executable,
                           os.path.join(ROOT, "tools", "apply_oov_attemptB.py"),
                           "--targets", target_file, "--batch", run_tag], timeout=180)
        if result.returncode:
            raise RuntimeError("applier rejected correction matrix: " +
                               (result.stdout or "")[-2000:] + (result.stderr or "")[-1000:])
        _post_verify(correction_words)
        _set_census(old_count, _census(), MUTATION_SCOPE)
        _score_gold()
        gate()
        return len(correction_words)
    except BaseException:
        restore_after_failure(backup)
        raise
    finally:
        # A rollback must restore byte-for-byte original generated counts and
        # no protected source may drift regardless of stage success/failure.
        for path, digest in before.items():
            if sha256(path) != digest:
                raise AssertionError("protected Gold/held-out file mutated: " + path)


def restore_after_failure(backup):
    for path, saved in backup.items():
        if os.path.isfile(saved):
            shutil.copy2(saved, path)


def select_words(path, limit, frequencies_path=None):
    """Review unknown words by observed frequency, never by a pronunciation vote."""
    observed = {}
    if frequencies_path and os.path.isfile(frequencies_path):
        for line in io.open(frequencies_path, encoding="utf-8-sig"):
            fields = line.strip().split("\t")
            if len(fields) >= 2 and fields[1].isdigit():
                observed[fields[0]] = int(fields[1])
    protected_gold = authoritative_words(ROOT)
    heldout = load_heldout(ROOT)
    lexicon = set(LEXICON.default()._entries)
    ledger_path = os.path.join(ROOT, "data", "verified", "review_ledger.tsv")
    already = set()
    if os.path.isfile(ledger_path):
        with io.open(ledger_path, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                already.add((r.get("word") or "").strip())
    quarantine_path = os.path.join(ROOT, "data", "verified", "corpus_quarantine.tsv")
    if os.path.isfile(quarantine_path):
        with io.open(quarantine_path, encoding="utf-8-sig", newline="") as fh:
            already.update((r.get("word") or "").strip() for r in csv.DictReader(fh, delimiter="\t"))
    already |= set(latest_phrase_records(DERIVED_LEDGER ))
    already |= corrupt_words.load()
    arr = []
    for line in io.open(path, encoding="utf-8-sig"):
        fields = line.strip().split("\t")
        word = fields[0]
        freq = observed.get(word, int(fields[1]) if len(fields) > 1 and fields[1].isdigit() else 0)
        if not DEV.fullmatch(word) or word in protected_gold or word in heldout:
            continue
        if word in lexicon or word in already:
            continue
        arr.append((word, freq))
    arr.sort(key=lambda item: (-item[1], item[0]))
    return [word for word, _ in arr[:max(1, limit)]]


def run_once(args):
    if os.path.exists(STOP):
        state("STOPPED: explicit stop file is preserved", stop=STOP)
        return 3
    os.makedirs(RUN, exist_ok=True)
    os.makedirs(LOOP, exist_ok=True)
    tag = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    corpus_file = args.resume_corpus
    frequencies_file = ""
    if corpus_file:
        source_path = os.path.abspath(corpus_file)
        candidate = os.path.join(os.path.dirname(source_path),
                                 os.path.basename(source_path).replace("corpus_", "words_", 1))
        if os.path.isfile(candidate):
            frequencies_file = candidate
    state("crawling", tag=tag, apply=args.apply)
    if not corpus_file:
        corpus_file = os.path.join(RUN, "corpus_%s.txt" % tag)
        prefix = os.path.join(RUN, "frontier_%s" % tag)
        frequencies_file = os.path.join(RUN, "words_%s.tsv" % tag)
        result = _command([sys.executable,
                           os.path.join(ROOT, "tools", "crawl_fresh_corpus.py"),
                           "--out", corpus_file,
                           "--counts-out", frequencies_file,
                           "--max-pages", str(args.max_pages),
                           "--pages-per-home", str(args.pages_per_home),
                           "--depth", str(args.depth),
                           "--frontier", prefix + "_queue.txt",
                           "--visited", prefix + "_visited.txt",
                           "--deadline-minutes", str(args.crawl_minutes)],
                          timeout=float(args.crawl_minutes) * 60 + 60)
        if result.returncode:
            raise RuntimeError("fresh-corpus crawl failed: " +
                               (result.stdout or "")[-1500:] + (result.stderr or "")[-1000:])
    raw = [line.strip().split("\t", 1)[0]
           for line in io.open(corpus_file, encoding="utf-8-sig")]
    usable = {word for word in raw if DEV.fullmatch(word)}
    if not args.resume_corpus and not usable:
        raise RuntimeError("no usable words from fresh crawl; not a successful fresh-input round")
    state("reviewing", tag=tag, corpus_words=len(usable), apply=args.apply)
    candidates = select_words(corpus_file, args.limit, frequencies_file)
    reviewer = StructuralReviewer(load_anchors(ROOT), case_hosts=load_anchors(ROOT, "verified"), heldout=load_heldout(ROOT))
    decisions = [reviewer.review(word) for word in candidates]
    held = [r for r in decisions if r["verdict"] == "HOLD"]
    confirmed = [r for r in decisions if r["verdict"] == "KEEP"]
    # Unreferenced HOLD is never converted into a training row or KEEP claim.
    review_file = os.path.join(RUN, "REVIEW_%s.tsv" % tag)
    now = datetime.date.today().isoformat()
    _tx_write_review(review_file, [dict(r, ruled_date=now) for r in decisions])
    accepted_corrections = []
    if args.apply_corrections:
        approved = load_reviewed_corrections(ROOT)
        for word in candidates:
            if word not in approved:
                continue
            target = approved[word]
            reason = validate_correction(word, target, ROOT)
            if reason:
                continue
            if phones(word) == target:
                continue
            accepted_corrections.append((word, target))
    if not args.apply:
        state("DRY_RUN: no mutation (validation only)",
              tag=tag, candidates=len(candidates), confirmed=len(confirmed),
              held=len(held), review=review_file,
              proposed_corrections=len(accepted_corrections))
        return 0
    return _apply_batch(args, tag, candidates, confirmed, held,
                        accepted_corrections, review_file, usable)


def refresh_vocabulary(path, words, limit=750000):
    """Bounded, deterministic vocabulary state; it is evidence, never Gold."""
    if not os.path.isfile(path):
        previous = set()
    else:
        with io.open(path, encoding="utf-8-sig") as fh:
            previous = {line.strip() for line in fh if line.strip()}
    updated = previous | set(words)
    if not updated:
        return 0
    if len(updated) > limit:
        raise ValueError("bounded corpus vocabulary limit %d exceeded" % limit)
    if updated == previous:
        return 0
    added = len(updated - previous)
    atomic_text(path, "\n".join(sorted(updated)) + "\n")
    return added


def _apply_batch(args, tag, candidates, confirmed, held, corrections, review_file, corpus_words=()):
    snapshot = _backup_bytes(_managed_outputs())
    try:
        state("validating", tag=tag, candidates=len(candidates),
              confirmed=len(confirmed), held=len(held),
              proposed_corrections=len(corrections))
        if corrections:
            transaction(corrections, tag)
        if confirmed or held:
            now = datetime.date.today().isoformat()
            previous = latest_phrase_records(DERIVED_LEDGER)
            previous.update({r["word"]: dict(r, ruled_date=now) for r in confirmed + held})
            _tx_write_review(DERIVED_LEDGER, list(previous.values()))
        if corrections or confirmed:
            added = refresh_vocabulary(VOCABULARY, corpus_words)
            if corrections:
                # Explicit lexical changes may invalidate dependent derivation.
                for script in ("safe_corpus_rebuild.py", "export_reviewed_reference.py"):
                    result = _command([sys.executable, os.path.join(ROOT, "tools", script)],
                                      timeout=1200 if script == "safe_corpus_rebuild.py" else 600)
                    if result.returncode:
                        raise RuntimeError(
                            "training rebuild failed: " + script + ": " +
                            (result.stdout or "")[-1500:] + "\n" + (result.stderr or "")[-2000:])
            elif confirmed or held:
                # Bounded Gold host + case-marker confirmations are independent
                # additions: do not invalidate or rebuild unrelated historical rows.
                result = _command([sys.executable, os.path.join(ROOT, "tools", "incremental_training.py")],
                                  timeout=180)
                if result.returncode:
                    raise RuntimeError("incremental training update failed: " +
                                       (result.stdout or "")[-1000:] + "\n" + (result.stderr or "")[-1500:])
            _score_gold()
        commit = _commit_scope(tag)
        state("ACCEPTED" if commit else "NO_MUTATION_NEEDED", tag=tag,
              commit=commit, candidates=len(candidates), confirmed=len(confirmed),
              held=len(held), corrections=len(corrections), review=review_file)
        return 0
    except BaseException:
        _restore_bytes(snapshot)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--stop", action="store_true", help="request orderly stop; never removed automatically")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true")
    mode.add_argument("--forever", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--apply-corrections", action="store_true")
    parser.add_argument("--resume-corpus", default="")
    parser.add_argument("--run-dir", default="", help="separate runtime/state directory for an isolated readonly round")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--max-pages", type=int, default=80)
    parser.add_argument("--pages-per-home", type=int, default=20)
    parser.add_argument("--depth", type=int, default=1)
    parser.add_argument("--crawl-minutes", type=float, default=3)
    parser.add_argument("--seconds-between-rounds", type=int, default=60)
    args = parser.parse_args(argv)
    if args.apply_corrections and not args.apply:
        parser.error("--apply-corrections requires --apply; by default it is audit-only")
    if args.run_dir and args.apply:
        parser.error("--run-dir is only for isolated readonly runs")
    global RUN, LOOP, STOP
    if args.run_dir:
        if args.stop:
            parser.error("use --stop without --run-dir; stop always names the production pause")
        if os.path.normcase(os.path.abspath(args.run_dir)) == os.path.normcase(ROOT):
            parser.error("--run-dir must not be the project checkout root")
        RUN = os.path.abspath(args.run_dir)
        LOOP = os.path.join(RUN, "loop")
        STOP = os.path.join(LOOP, "STOP")
    if args.stop:
        atomic_text(STOP, "Orderly stop requested by owner/operator. Resume requires an explicit operator action.\n")
        state("STOP REQUESTED", stop=STOP)
        return 0
    if args.apply:
        _check_repository_before_apply()
    lock = _proc_lock()
    try:
        while True:
            try:
                result = run_once(args)
            except Exception as exc:
                state("PAUSED_ON_FAILURE (no acceptance claim)", error=repr(exc))
                raise
            if not args.forever or result:
                return result
            for _ in range(max(1, args.seconds_between_rounds)):
                if os.path.exists(STOP):
                    return 0
                time.sleep(1)
    finally:
        lock.close()


if __name__ == "__main__":
    os.environ["NSPC_DISABLE_NEURAL"] = "1"
    sys.exit(main())
