"""Isolate fatal native corpus-build inputs without inventing pronunciation.

The real builder runs in a child process. A native fatal exit cannot be caught
safely in its own process. If its last attempted word is outside Gold and all
explicit reviewed rulings, record that word as HOLD and restart with an empty
phone result so it is excluded from derived candidates. No pronunciation or
production pin is invented. Normal errors and protected-word crashes stop.
"""
import argparse
import csv
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
QUARANTINE_RELATIVE = "data/verified/corpus_quarantine.tsv"
FATAL_CODES = {-1073741819, -1073741571, -1073740791, -11, -6}


def _gold_words(path):
    words = set()
    if not path.exists():
        return words
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, delimiter="\t")
        first = next(reader, [])
        # Authoritative Gold historically has no header (ID, word, phones...).
        index = first.index("word") if "word" in first else 1
        if "word" not in first and len(first) > index:
            words.add(first[index])
        for row in reader:
            if len(row) > index and not row[0].startswith("#"):
                words.add(row[index])
    return words


def _review_words(path):
    words = set()
    if not path.exists():
        return words
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file, delimiter="\t"):
            word = row.get("word", "")
            if word and verdict_is_protected(row.get("verdict", "")):
                words.add(word)
    return words


def verdict_is_protected(verdict):
    return verdict.upper() not in {"", "HOLD", "REJECT"}


def protected_words(root):
    protected = _gold_words(root / "data/gold/gold.tsv")
    verified = root / "data/verified"
    for pattern in ("owner_rulings.tsv", "owner_review_*.tsv", "review_ledger*.tsv", "automatic_reviews*.tsv"):
        for path in verified.glob(pattern):
            protected.update(_review_words(path))
    return protected


def read_quarantine(root):
    path = root / QUARANTINE_RELATIVE
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        return {row["word"]: row for row in csv.DictReader(file, delimiter="\t")}


def _record_quarantine(root, entries, word, code):
    row = entries.get(word, {
        "word": word, "verdict": "HOLD", "process_exit": str(code),
        "first_seen": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    })
    row.update(verdict="HOLD", reason="native_fatal_during_derived_rebuild",
               process_exit=str(code), builder="build_gold_extended.py")
    entries[word] = row
    path = root / QUARANTINE_RELATIVE
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    fields = ["word", "verdict", "reason", "process_exit", "first_seen", "builder"]
    with temporary.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(entries[word] for word in sorted(entries))
    os.replace(temporary, path)


CHILD_DRIVER = r'''import os, json, pathlib, sys, importlib.util
sys.dont_write_bytecode = True
root = os.environ["NSPC_REBUILD_ROOT"]
sys.path.insert(0, root)
source = str(pathlib.Path(root, "tools", "build_gold_extended.py").resolve())
spec = importlib.util.spec_from_file_location("_nspc_target_corpus_builder", source)
b = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = b
spec.loader.exec_module(b)
journal = pathlib.Path(os.environ["NSPC_REBUILD_JOURNAL"])
skip = set(json.loads(os.environ.get("NSPC_REBUILD_SKIP", "[]")))
raw_phones = b.phones
if hasattr(raw_phones, "cache_clear"):
    raw_phones.cache_clear()
def checked_phones(word):
    journal.write_text(json.dumps({"word": word}, ensure_ascii=False), encoding="utf-8")
    if word in skip:
        return ""
    return raw_phones(word)
b.phones = checked_phones
b.OUT = os.environ["NSPC_REBUILD_OUT"]
b.CONFLICTS = os.environ["NSPC_REBUILD_CONFLICTS"]
'''


def _atomic_copy(source, destination):
    """Publish only completed child output outside the temporary build scope."""
    source, destination = Path(source), Path(destination)
    assert source.resolve() != destination.resolve()
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=destination.name + ".",
                                    suffix=".rebuild.tmp", delete=False) as file:
        temporary = Path(file.name)
    try:
        shutil.copyfile(source, temporary)
        os.replace(temporary, destination)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def rebuild(root=ROOT, max_quarantines=8, timeout=600, driver=None):
    root = Path(root).resolve()
    skipped = read_quarantine(root)
    protected = protected_words(root)
    collisions = sorted(protected & set(skipped))
    if collisions:
        raise RuntimeError("quarantined words now have protected rulings: " + ", ".join(collisions))
    driver = driver or (CHILD_DRIVER + '\nb._build_gold_extended()\nprint("CHILD_BUILD_COMPLETE", flush=True)\n')
    with tempfile.TemporaryDirectory(prefix="nspc-safe-corpus-") as workspace:
        workspace = Path(workspace)
        for attempt in range(max_quarantines + 1):
            journal = workspace / f"attempt-{attempt}.json"
            env = os.environ.copy()
            env.update(NSPC_REBUILD_ROOT=str(root),
                       NSPC_REBUILD_OUT=str(workspace / "gold_extended.tsv"),
                       NSPC_REBUILD_CONFLICTS=str(workspace / "owner_conflicts.tsv"),
                       NSPC_REBUILD_JOURNAL=str(journal),
                       NSPC_REBUILD_SKIP=json.dumps(sorted(skipped), ensure_ascii=False),
                       PYTHONDONTWRITEBYTECODE="1", NSPC_DISABLE_NEURAL="1", NSPC_ENABLE_NEURAL="0")
            try:
                process = subprocess.run([sys.executable, "-c", driver], cwd=root, env=env,
                                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("isolated corpus rebuild exceeded its time limit") from exc
            if process.returncode == 0:
                generated = workspace / "gold_extended.tsv"
                if not generated.is_file():
                    raise RuntimeError("child reported success without a derived dataset")
                _atomic_copy(generated, root / "data/gold/gold_extended.tsv")
                conflicts = workspace / "owner_conflicts.tsv"
                if conflicts.is_file():
                    _atomic_copy(conflicts, root / "data/verified/owner_conflicts.tsv")
                print(f"derived rebuild complete: quarantined={len(skipped)}", flush=True)
                return process.stdout
            code = process.returncode - (1 << 32) if process.returncode > (1 << 31) else process.returncode
            if process.returncode not in FATAL_CODES and code not in FATAL_CODES:
                raise RuntimeError("corpus rebuild failed (%d): %s %s" %
                                   (process.returncode, process.stdout[-2000:], process.stderr[-3000:]))
            try:
                word = json.loads(journal.read_text(encoding="utf-8"))["word"]
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise RuntimeError("fatal rebuild exit outside a traced word: " + str(process.returncode)) from exc
            if word in protected:
                raise RuntimeError("native crash on protected Gold/reviewed word; refusing to skip: " + word)
            if word in skipped:
                raise RuntimeError("already-quarantined word remained in the build path: " + word)
            if len(skipped) >= max_quarantines:
                raise RuntimeError("native-crash quarantine limit reached; no acceptance claim")
            _record_quarantine(root, skipped, word, code)
            print(f"quarantined derived-word native crash: {word} ({code})", flush=True)
    raise RuntimeError("quarantine loop did not complete")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--max-quarantines", type=int, default=8)
    args = parser.parse_args(argv)
    rebuild(Path(args.root), max_quarantines=args.max_quarantines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
