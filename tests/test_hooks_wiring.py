"""The hook commands exactly as written in .claude/settings.json, run through sh the way
Claude Code runs them (Git Bash on Windows, sh on Linux/macOS). Checks the wiring, the
Python launcher .claude/hooks/run.sh and that the guards fail closed without Python."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
SH = shutil.which("sh")

pytestmark = pytest.mark.skipif(SH is None, reason="sh is not available")

ENV_NAME = "." + "env"  # the secrets file name, assembled so this file's text stays readable to the hook


def run_hook(command: str, payload: dict, project_dir: Path = ROOT, env_path: str | None = None):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(project_dir))
    if env_path is not None:
        env["PATH"] = env_path
    return subprocess.run([SH, "-c", command], input=json.dumps(payload), capture_output=True,
                          text=True, encoding="utf-8", env=env, timeout=60)


def command_with(script: str) -> str:
    for group in SETTINGS["hooks"]["PreToolUse"] + SETTINGS["hooks"]["Stop"]:
        for h in group["hooks"]:
            if script in h["command"]:
                return h["command"]
    raise AssertionError(f"{script} is not wired in settings.json")


def decision(result) -> str | None:
    assert result.returncode == 0, result.stderr
    if not result.stdout.strip():
        return None
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"]


def test_guards_fail_closed_and_go_through_the_launcher():
    matchers = {}
    for group in SETTINGS["hooks"]["PreToolUse"]:
        for h in group["hooks"]:
            assert h.get("onFailure") == "block"
            assert "run.sh" in h["command"] and ".venv/Scripts" not in h["command"]
            matchers[h["command"].split()[-1]] = set(group["matcher"].split("|"))
    assert {"Read", "Edit", "Write", "Grep", "Glob", "Bash", "PowerShell"} <= matchers["block_env.py"]
    assert {"Bash", "PowerShell"} <= matchers["block_bot_run.py"]


def test_env_guard_denies_secrets_and_allows_other_files():
    cmd = command_with("block_env.py")
    assert decision(run_hook(cmd, {"tool_name": "Read", "tool_input": {"file_path": ENV_NAME}})) == "deny"
    assert decision(run_hook(cmd, {"tool_name": "Read", "tool_input": {"file_path": "README.md"}})) is None


def test_bot_guard_denies_demo_and_allows_paper():
    cmd = command_with("block_bot_run.py")
    demo = {"tool_name": "Bash", "tool_input": {"command": "python -m bot run --mode demo"}}
    paper = {"tool_name": "Bash", "tool_input": {"command": "python -m bot run --mode paper"}}
    assert decision(run_hook(cmd, demo)) == "deny"
    assert decision(run_hook(cmd, paper)) is None


def with_absolute_sh(command: str) -> str:
    """The same command, but sh is called by its full path: needed when PATH is empty."""
    assert command.startswith("sh ")
    return '"' + SH.replace("\\", "/") + '"' + command[len("sh"):]


def copy_hooks_without_venv(tmp_path: Path) -> Path:
    """A project folder with only the hooks: no .venv, so run.sh must look in PATH."""
    shutil.copytree(ROOT / ".claude" / "hooks", tmp_path / ".claude" / "hooks")
    return tmp_path


def test_without_python_the_guard_blocks(tmp_path):
    project = copy_hooks_without_venv(tmp_path)
    empty = tmp_path / "empty_path"
    empty.mkdir()
    result = run_hook(with_absolute_sh(command_with("block_env.py")), {"tool_input": {"file_path": "README.md"}},
                      project_dir=project, env_path=str(empty))
    assert result.returncode == 2
    assert "no working Python" in result.stderr


def test_without_python_the_tests_hook_only_warns(tmp_path):
    project = copy_hooks_without_venv(tmp_path)
    empty = tmp_path / "empty_path"
    empty.mkdir()
    result = run_hook(with_absolute_sh(command_with("run_tests.py")), {}, project_dir=project, env_path=str(empty))
    assert result.returncode == 0
    assert "no working Python" in json.loads(result.stdout)["systemMessage"]


def test_without_venv_python_from_path_is_used(tmp_path):
    """A fresh clone without .venv (CI, a Linux server): the guard still works."""
    project = copy_hooks_without_venv(tmp_path)
    cmd = command_with("block_env.py")
    denied = run_hook(cmd, {"tool_name": "Read", "tool_input": {"file_path": ENV_NAME}}, project_dir=project)
    if denied.returncode == 2 and "no working Python" in denied.stderr:
        pytest.skip("no python3/python/py in PATH on this machine")
    assert decision(denied) == "deny"
