"""Tests for the hook .claude/hooks/block_env.py (decision #28): blocks paths and commands with .env,
but not edit content."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOK_PATH = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "block_env.py"
spec = importlib.util.spec_from_file_location("block_env", HOOK_PATH)
block_env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(block_env)


def payload(tool_name: str, **tool_input) -> str:
    return json.dumps({"tool_name": tool_name, "tool_input": tool_input})


BLOCKED = [
    payload("Read", file_path=r"C:\Users\user\Desktop\crypto_bot\.env"),
    payload("Read", file_path="C:/Users/user/Desktop/crypto_bot/.env"),
    payload("Read", file_path=".ENV"),
    payload("Edit", file_path="./.env", old_string="a", new_string="b"),
    payload("Write", file_path=".env", content="KEY="),
    payload("Grep", pattern="API_KEY", path=".env"),
    payload("Grep", pattern="KEY", glob=".env"),
    payload("Glob", pattern="**/.env"),
    payload("NotebookEdit", notebook_path=".env"),
    payload("PowerShell", command="Get-Content .env"),
    payload("PowerShell", command="Copy-Item .env.example .env"),
    payload("Bash", command="cat ./.env | head"),
    payload("Bash", command="type .env*"),
]

ALLOWED = [
    payload("Edit", file_path=r"C:\X\docs\decisions.md", old_string="x", new_string="keys in .env"),
    payload("Write", file_path="CLAUDE.md", content="secrets only in .env"),
    payload("Read", file_path=".env.example"),
    payload("Edit", file_path=".env.example", old_string="A=", new_string="A= # not .env"),
    payload("Read", file_path=r"C:\X\.venv\Scripts\python.exe"),
    payload("PowerShell", command=r".\.venv\Scripts\python.exe -m pytest"),
    payload("PowerShell", command="python -m bot demo-check"),
    payload("Bash", command="pip show python-dotenv"),
    payload("PowerShell", command="$env:PYTHONIOENCODING = 'utf-8'"),
    payload("Read", file_path=".envrc"),
]


@pytest.mark.parametrize("raw", BLOCKED)
def test_blocks_paths_and_commands_with_env(raw):
    assert block_env.is_blocked(raw)


@pytest.mark.parametrize("raw", ALLOWED)
def test_allows_edit_text_and_similar_names(raw):
    assert not block_env.is_blocked(raw)


def test_broken_json_checks_raw_text():
    assert block_env.is_blocked('{"tool_input": {"file_path": ".env"')  # truncated JSON
    assert not block_env.is_blocked('{"tool_input": {"file_path": "README.md"')


def test_unexpected_tool_input_type_is_checked_strictly():
    assert block_env.is_blocked(json.dumps({"tool_input": ["cat", ".env"]}))
    assert not block_env.is_blocked(json.dumps({"tool_input": ["cat", "README.md"]}))


def test_missing_tool_input_is_allowed():
    assert not block_env.is_blocked(json.dumps({"tool_name": "Read"}))


def test_main_prints_deny_only_when_blocked():
    def run(raw: str) -> str:
        result = subprocess.run([sys.executable, str(HOOK_PATH)], input=raw,
                                capture_output=True, text=True, encoding="utf-8")
        assert result.returncode == 0
        return result.stdout

    out = json.loads(run(payload("Read", file_path=".env")))
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert run(payload("Write", file_path="a.md", content=".env")) == ""
