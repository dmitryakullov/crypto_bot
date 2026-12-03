"""Claude Code Stop hook: runs pytest at the end of each Claude response, but only if
the code changed since the last green run.

- A fingerprint (hash of paths and contents) of the files that can affect the tests
  (WATCHED: bot/, tests/, configs/, evals/, .claude/, CLAUDE.md, pytest and dependency files) is compared
  with the fingerprint saved after the last green run. Same fingerprint - pytest is skipped,
  so a conversational answer costs nothing.
- Tests pass: the fingerprint is saved, nothing is printed.
- Tests fail: returns decision=block, and Claude receives the pytest output
  so it can fix the code before finishing.
- If Claude was already stopped once by this hook (stop_hook_active)
  and the tests still fail, the hook no longer blocks (to avoid looping)
  and shows the user a warning instead.
- No git: the fingerprint cannot be computed, pytest runs every time (the old behaviour).
- pytest is not installed for this Python (no .venv yet): a warning, no block.
"""

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATE_FILE = Path(".claude") / ".last_green_tests"  # relative to the project root, in .gitignore
# Everything the tests import or read: tests/test_evals.py loads evals/, test_hooks_wiring.py
# reads .claude/settings.json, the eval workspace test checks CLAUDE.md.
WATCHED = ("bot", "tests", "configs", "evals", ".claude", "CLAUDE.md", "pytest.ini", "pyproject.toml",
           "requirements*.txt")
MAX_OUTPUT_CHARS = 4000


def fingerprint(root: Path) -> str | None:
    """Hash of the watched files (tracked and untracked, not ignored); None without git."""
    try:
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *WATCHED],
            cwd=root, capture_output=True, timeout=30, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    digest = hashlib.sha256()
    for name in sorted(set(filter(None, listed.decode("utf-8", "replace").split("\0")))):
        digest.update(name.encode("utf-8") + b"\0")
        try:
            digest.update((root / name).read_bytes())
        except OSError:
            digest.update(b"<missing>")  # deleted from the working tree but still in the index
        digest.update(b"\0")
    return digest.hexdigest()


def read_state(root: Path) -> str | None:
    try:
        return (root / STATE_FILE).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def write_state(root: Path, value: str) -> None:
    try:
        (root / STATE_FILE).write_text(value + "\n", encoding="utf-8")
    except OSError:
        pass  # only an optimisation: next time the tests simply run again


def run_pytest(root: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"],
        cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, timeout=300,
    )


def decide(payload: dict, root: Path = PROJECT_ROOT) -> dict | None:
    """What to print for Claude Code (None - nothing, the response finishes normally)."""
    if importlib.util.find_spec("pytest") is None:
        return {"systemMessage": (
            f"Tests were not run: pytest is not installed for {sys.executable}. "
            "Create .venv and install requirements.txt (docs/new_machine.md).")}

    current = fingerprint(root)
    if current is not None and current == read_state(root):
        return None  # nothing changed since the last green run

    result = run_pytest(root)
    # 0 = all tests passed, 5 = no tests at all (not an error)
    if result.returncode in (0, 5):
        if current is not None:
            write_state(root, current)
        return None

    output = (result.stdout + result.stderr).strip()[-MAX_OUTPUT_CHARS:]
    if payload.get("stop_hook_active"):
        return {"systemMessage": "Warning: pytest tests are still failing. The task is not considered done."}
    return {
        "decision": "block",
        "reason": (
            "pytest is failing. Per the Definition of Done in CLAUDE.md the task is not done. "
            "Fix the code (do not delete or skip tests) and run pytest again.\n\n"
            + output
        ),
    }


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    response = decide(payload)
    if response is not None:
        print(json.dumps(response, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
