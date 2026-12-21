@echo off
REM ==========================================================================
REM NSPC local regression gate (Windows)  —  NSPC v1.0 freeze
REM Runs the full test suite, then the fuzz engine. Exits non-zero on the
REM first failure so it can be wired into a pre-commit hook or a build step.
REM
REM   run_tests.bat            full gate
REM   set PYTHON=<path>        use a specific interpreter (e.g. a venv)
REM ==========================================================================
setlocal enabledelayedexpansion

set "PY=%PYTHON%"
if "%PY%"=="" if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if "%PY%"=="" if exist "venv\Scripts\python.exe"  set "PY=venv\Scripts\python.exe"
if "%PY%"=="" set "PY=python"

echo ============================================================
echo  NSPC local CI gate   (python: %PY%)
echo ============================================================

echo [1/2] Test suite...
if not defined PYTEST_ADDOPTS (
    "%PY%" -c "import xdist" >nul 2>&1
    if not errorlevel 1 set "PYTEST_ADDOPTS=-n 8 --dist loadscope"
)
"%PY%" -m pytest -q
if errorlevel 1 (
    echo.
    echo RESULT: FAIL - test suite failed. Commit blocked.
    exit /b 1
)

echo [2/2] Fuzz engine (fail-fast, 900s hang watchdog)...
"%PY%" tools\fuzz_engine.py --fail-fast --timeout 900 --workers 8
if errorlevel 1 (
    echo.
    echo RESULT: FAIL - fuzz engine detected a crash/hang. Commit blocked.
    exit /b 1
)

echo.
echo RESULT: PASS - tests green, fuzz clean. NSPC v1.0 gate satisfied.
exit /b 0
