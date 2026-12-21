#!/usr/bin/env sh
# ==========================================================================
# NSPC local regression gate (POSIX / Git Bash)  —  NSPC v1.0 freeze
# Runs the full test suite, then the fuzz engine. Exits non-zero on the first
# failure so it can be wired into a pre-commit hook or a build step.
#
#   ./run_tests.sh                        auto-resolve the interpreter
#   PYTHON=/path/to/python ./run_tests.sh force one
#
# INTERPRETER RESOLUTION (fixed 2026-09-28)
# -----------------------------------------
# The old script fell back to a bare `PY="python"`. On this machine `python`
# resolves FIRST to the managed interpreter at
#   .../.workbuddy-ai/binaries/python/versions/3.13.12/python
# which has NO pytest, while the real venv sits later on PATH at
#   .../.workbuddy/binaries/python/envs/default/Scripts/python
# So every `git commit` died with "No module named pytest" even though a
# perfectly good venv was available. Blindly trusting the first `python` on
# PATH is the bug; this version selects the first interpreter that can actually
# import pytest, preferring an activated or project-local venv.
# ==========================================================================
set -eu

find_python() {
    # 1. explicit override wins
    if [ -n "${PYTHON:-}" ]; then
        echo "$PYTHON"
        return 0
    fi

    # 2. an activated virtualenv
    if [ -n "${VIRTUAL_ENV:-}" ]; then
        for c in "$VIRTUAL_ENV/Scripts/python.exe" "$VIRTUAL_ENV/bin/python"; do
            if [ -x "$c" ]; then
                echo "$c"
                return 0
            fi
        done
    fi

    # 3. a project-local venv
    for c in .venv/Scripts/python.exe .venv/bin/python \
             venv/Scripts/python.exe venv/bin/python; do
        if [ -x "$c" ]; then
            echo "$c"
            return 0
        fi
    done

    # 4. scan PATH entries for an interpreter that can import pytest.
    #    Iterating PATH directly (rather than `which -a`, whose output is
    #    word-split) keeps paths containing spaces intact -- and this machine's
    #    home directory contains a space, which silently broke the first
    #    attempt at this fix.
    _ifs=$IFS
    IFS=:
    for _d in $PATH; do
        for _c in "$_d/python" "$_d/python3" "$_d/python.exe"; do
            if [ -x "$_c" ] && "$_c" -c 'import pytest' >/dev/null 2>&1; then
                IFS=$_ifs
                echo "$_c"
                return 0
            fi
        done
    done
    IFS=$_ifs

    return 1
}

if ! PY="$(find_python)"; then
    echo "============================================================"
    echo " NSPC local CI gate -- CANNOT START"
    echo "============================================================"
    echo "No interpreter on PATH can 'import pytest'."
    echo "Fix: activate the venv, or point PYTHON at one that has it:"
    echo "  PYTHON=/path/to/venv/Scripts/python.exe git commit ..."
    exit 1
fi

echo "============================================================"
echo " NSPC local CI gate   (python: $PY)"
echo "============================================================"

# Scratch goes INSIDE the repo: a FRESH, per-process root under .pytest_tmp/,
# pre-created and handed to pytest via TMPDIR -- deliberately NOT --basetemp.
# Why (learned the hard way, 2026-09-28/29):
#   * Default root is %LOCALAPPDATA%\Temp\pytest-of-<user>\; pytest bulk-deletes
#     under it, the sandbox bulk-delete guard (>50 entries PER TURN) refuses, and
#     a GREEN suite exits non-zero -- read as FAIL, silently blocking commits.
#   * --basetemp is worse: pytest rm_rf()s a pre-existing --basetemp at STARTUP,
#     so one stale/large dir trips the guard before a single test runs (the
#     ".pytest_basetemp, 207 entries" blocker), and pytest never removes it
#     afterwards, so it leaks.
#   * A SHARED TMPDIR root is ALSO unsafe: pytest keeps only its last few
#     numbered session dirs and PRUNES the rest at startup, and that prune can
#     exceed 50 entries (observed: a 51-entry prune of accumulated basetemps
#     under a shared .pytest_tmp). A FRESH root has nothing to prune.
#   * TMPDIR must be ABSOLUTE and must ALREADY EXIST. tempfile silently ignores a
#     temp root it cannot resolve or that is not a directory, then falls back to
#     %LOCALAPPDATA%\Temp and the guard fires again. $PWD is an MSYS path
#     (/d/workspace) that native Python cannot resolve, so convert it with
#     `pwd -W` (D:/workspace) and `mkdir -p` it first.
# Our own root then holds a single small session dir (~28 entries), so removing
# it afterwards stays under the guard and nothing leaks. Cleanup is best-effort
# and can never fail the gate. The same strategy is used by the three Python
# l2_ok() copies.
_abs_root="$(pwd -W 2>/dev/null || pwd)"
TMPDIR="$_abs_root/.pytest_tmp/$$"
export TMPDIR
mkdir -p "$TMPDIR"

# Optional development-only parallel test execution. A caller's explicit
# PYTEST_ADDOPTS is never overwritten. With the optional dev extra enabled,
# module-grouped workers retain readable scheduling and preserve the whole
# corpus, fixtures, checks and fuzz engine. No optional model dependency.
if [ -z "${PYTEST_ADDOPTS:-}" ] && "$PY" -c 'import xdist' >/dev/null 2>&1; then
    export PYTEST_ADDOPTS="-n ${NSPC_TEST_WORKERS:-8} --dist loadscope"
fi

echo "[1/2] Test suite..."
"$PY" -m pytest -q || {
    echo
    echo "RESULT: FAIL - test suite failed. Commit blocked."
    rm -rf "$TMPDIR" 2>/dev/null || true
    exit 1
}
rm -rf "$TMPDIR" 2>/dev/null || true

echo "[2/2] Fuzz engine (fail-fast, 900s hang watchdog)..."
"$PY" tools/fuzz_engine.py --fail-fast --timeout 900 --workers "${NSPC_FUZZ_WORKERS:-8}" || {
    echo
    echo "RESULT: FAIL - fuzz engine detected a crash/hang. Commit blocked."
    exit 1
}

echo
echo "RESULT: PASS - tests green, fuzz clean. NSPC v1.0 gate satisfied."
exit 0
