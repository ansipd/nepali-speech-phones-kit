# Integration/test-hook environment

The feature branch passed the complete Windows gate before integration. The first integration commit attempt exposed a different Git Bash environment: its native `python`, `python3` and `python.exe` PATH entries cannot import pytest. A global pip install correctly refused to mutate uv-managed Python (PEP 668).

## Resolution: project-local venv, no shared hook edit

- Created an isolated `.venv` in the feature worktree using `py -3.12 -m venv .venv`.
- Installed only `pytest==9.1.1` (and its ordinary package dependencies) in that environment.
- Confirmed `.venv/Scripts/python.exe -c "import pytest"` succeeds from PowerShell **and Git Bash**.
- `.gitignore` already excludes `.venv/`, so dependency files are not included in the commit.
- `run_tests.sh` already prioritizes a project-local `.venv/Scripts/python.exe` before its PATH scan. The actual pre-commit hook therefore needs **no change** and still performs the full suite and fuzz checks.
- The uv-managed base Python runtimes were not modified. `py -3.12` still resolves Python 3.12.11.

An earlier proposal to supply a default `PYTHON` inside `.git/hooks/pre-commit` was initially unapplied, but its delayed approval subsequently applied it. Once the local-venv route was validated, that temporary override was removed. The restored hook matched the original backup byte-for-byte, with SHA-256 `5FE24B08FDBD1183D08BB584DA67909A4481577D05FAD69C976DA65B7122F1F4`. The original was preserved in thread-temp `nspc-integration-hook-backup/pre-commit.before`; the successful feature commit used the original hook and local venv, with no skipped checks.

The small Windows compatibility launchers created during the earlier Python-repair task used the installed Python 3.12.11 after the launcher repair; the separate validated 3.11.15 runtime also remained available for test tooling. Older launcher versions are preserved in thread-temp `nspc-integration-tool-shims-backup`. PATH convenience does not replace the actual hook's validated project-local runtime.

The complete gate was measured in parallel with `pytest-xdist` on eight workers, retaining every test and the full 543-input fuzz campaign. The fuzz runner's optional isolated processes also preserve serial behavior, fail-fast handling, timeout cleanup and every original input. Their worker-behavior tests no longer repeat the five extremely large inputs as a scheduling experiment; the actual fuzz campaign still covers all of them.

The successful feature commit is `ece04d9c1858ed86183487f3450458ae7aa9d322`. It uses the original hook with Python 3.12, pytest 9.1.1 and xdist installed in the ignored project-local `.venv`. Full validation is recorded separately in `accepted/full_gate.log`. The merged-tree check adds `websockets` to that isolated environment because the latest independent review commit includes a browser-helper import check. These packages are development/test dependencies, not new production dependencies of NspC.

The final integration is prepared in a clean worktree so it cannot absorb or overwrite the user's uncommitted main-checkout audit, judgment, or validation-data work.

This is isolated development/test tooling, not a change to NSPC's phonological code or its standard-library production runtime dependencies.
