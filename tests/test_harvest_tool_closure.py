# -*- coding: utf-8 -*-
"""The harvest tool CLOSURE must be a test-guarded invariant.

Found 2026-11-06 while reviewing production readiness: the clean single-commit
release shipped `tools/oov_flag_corpus.py`, but NOT the module it imports at
module load (`tools.oov_batch_audit`). Result: `python tools/oov_flag_corpus.py
--help` raised ModuleNotFoundError, and the `reflag` stage inside
`night_shift.resolve()` could never run. Two further tools named by the paused
morning-report automation (`cluster_recent_lexicon.py`,
`lexicon_bypass_measure.py`) were also absent. None of them is an engine change;
all three were restored byte-identical from
`D:\\workspace_cleanup_20261030\\tools_one_off\\`.

The v1.1.0 cleanup selected a "closure" of harvest scripts by hand. A hand-
picked file list is not an invariant. These tests make it one: every stage
script named by the orchestrator must exist, every `from tools.X import ...`
anywhere in the shipped tree must resolve, and the whole tool directory must
import in one fresh interpreter.
"""
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TOOLS = os.path.join(ROOT, "tools")

# Exactly the scripts night_shift.resolve() shells out to, in stage order,
# plus the two the 08:00 morning-report automation names.
HARVEST_STAGES = (
    "auto_resolve_loans.py",
    "auto_resolve_tatsama.py",
    "oov_flag_corpus.py",
    # A5 full-population invariant finder (2026-11-12): READ-ONLY, but it is
    # now a real resolve() stage, so its closure is a hard invariant too.
    "full_population_finder.py",
    # v4 repetition -> PROPOSAL adapter (2026-11-12): READ-ONLY, but it is a
    # real resolve() stage, so its closure is a hard invariant too.
    "repetition_promote.py",
    "_zt_generate.py",
    "autosuppress.py",
    "apply_oov_attemptB.py",
    "postgen_audit.py",
    "run_gate.py",
    "scrape_corpus.py",
    "night_shift.py",
    # 08:00 morning report
    "cluster_recent_lexicon.py",
    "lexicon_bypass_measure.py",
)

# Modules that are imported (not shelled out to), so a missing file is a hard
# ImportError rather than a failed stage.
IMPORTED_MODULES = (
    "oov_batch_audit.py",       # oov_flag_corpus.py:37, module-level import
    "repetition_ledger.py",     # full_population_finder.py, module-level import
)

_IMPORT_RE = re.compile(
    r"^\s*(?:from|import)\s+(tools\.[A-Za-z_][A-Za-z0-9_]*)", re.M)


def _py_files(*dirs):
    out = []
    for d in dirs:
        base = os.path.join(ROOT, d)
        if os.path.isdir(base):
            out.extend(sorted(os.path.join(base, f) for f in os.listdir(base)
                              if f.endswith(".py")))
    return out


def test_every_harvest_stage_script_exists():
    missing = [s for s in HARVEST_STAGES + IMPORTED_MODULES
               if not os.path.isfile(os.path.join(TOOLS, s))]
    assert not missing, "harvest tool closure broken, missing: %s" % missing


def test_every_tools_module_reference_resolves():
    """A `from tools.X import Y` whose target was left out of a cleanup is a
    silent dead pipeline. Scan the shipped tree, not a hand-written list."""
    present = {os.path.basename(p)[:-3] for p in _py_files("tools")}
    bad = []
    for path in _py_files("tools", "tests"):
        with io.open(path, encoding="utf-8", errors="ignore") as fh:
            for mod in _IMPORT_RE.findall(fh.read()):
                leaf = mod.split(".", 1)[1]
                if leaf not in present:
                    bad.append((os.path.relpath(path, ROOT), mod))
    assert not bad, "unresolvable tools.* imports: %s" % bad


def test_the_flag_library_is_importable_and_complete():
    """The exact failure: the flagger could not even reach --help."""
    from tools.oov_batch_audit import flags_for, FIX
    assert callable(flags_for)
    assert set(("CONSONANT_CRUSH", "INTERNAL_SCHWA", "TERMINAL_SCHWA",
                "UNHANDLED_LOAN", "UNHANDLED_LATIN", "ACRONYM_OR_SLASH",
                "NUMERIC_RANGE")) <= set(FIX)


def test_whole_tool_directory_imports_in_a_fresh_interpreter():
    """One process, all modules. Catches a missing dependency that a static
    scan cannot see (a module that imports another module at runtime)."""
    mods = sorted("tools." + os.path.basename(p)[:-3]
                  for p in _py_files("tools")
                  if not p.endswith("__init__.py"))
    code = ("import sys; sys.path.insert(0, %r)\n" % ROOT +
            "".join("import %s\n" % m for m in mods))
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                       capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")


def test_scraper_preserves_real_token_frequency(tmp_path, monkeypatch):
    """2026-11-06 production-readiness finding: the scraper deduplicated at
    SOURCE, so it threw away frequency and made "words used in daily life"
    unmeasurable. --counts-out must count EVERY occurrence. The deduped corpus
    that the harvest pipeline consumes must stay unchanged (first-seen order).
    """
    import tools.scrape_corpus as sc
    page = "<p>नेपालमा नेपालमा काठमाडौं</p>"     # 3 tokens, 2 distinct
    monkeypatch.setattr(sc, "fetch", lambda url: page)
    monkeypatch.setattr(sc, "SOURCES", ["https://example.test/"])
    monkeypatch.setattr(sc.time, "sleep", lambda s: None)
    out = tmp_path / "words.txt"
    counts = tmp_path / "freq.tsv"
    monkeypatch.setattr(sys, "argv", [
        "scrape_corpus.py", "--pages", "0",
        "--out", str(out), "--counts-out", str(counts),
        "--ignored", str(tmp_path / "latin.txt"),
        "--hindi-ignored", str(tmp_path / "hindi.txt")])
    sc.main()
    with io.open(out, encoding="utf-8") as fh:
        assert fh.read().splitlines() == ["नेपालमा", "काठमाडौं"]
    freq = {}
    with io.open(counts, encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("#") or not ln.strip():
                continue
            w, n = ln.rstrip("\n").split("\t")
            freq[w] = int(n)
    assert freq == {"नेपालमा": 2, "काठमाडौं": 1}
