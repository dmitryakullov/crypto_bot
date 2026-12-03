"""Tests for the hook .claude/hooks/block_bot_run.py: Claude must not start a bot that
places orders (demo, live) or enable live trading."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOK_PATH = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "block_bot_run.py"
spec = importlib.util.spec_from_file_location("block_bot_run", HOOK_PATH)
block_bot_run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(block_bot_run)

BLOCKED = [
    "python -m bot run --mode demo",
    "python -m bot run --mode=demo --once",
    r".\.venv\Scripts\python.exe -m bot run --mode demo --bot champion",
    r"& .\.venv\Scripts\python.exe -m bot run --mode demo",
    "python -m bot run",                                   # mode from the config: may be demo
    "python -m bot --config configs/x.json run --once",
    "python -m bot run --mode $mode",                      # unknown at check time
    "python -m bot run --mode paper --mode demo",          # argparse takes the last one
    "python -m bot run --live",
    "python -m bot --live run --mode paper",
    "python -m bot status --live",
    "python bot/__main__.py run --mode demo",
    r"python bot\__main__.py run --live",
    "cd crypto_bot && .venv/bin/python -m bot run --mode demo",
    "pytest -q; python -m bot run --mode demo",
    'ssh bot@host "cd crypto_bot && .venv/bin/python -m bot run --mode demo"',
    'ssh bot@h "python -m bot run --mode demo"',           # quoted nested commands (review)
    "bash -c 'python -m bot run --mode demo'",
    'powershell -Command "python -m bot run --mode demo"',
    "python -m 'bot' run --mode demo",
    "python -m bot run --mode paper --mod demo",           # argparse prefixes (review)
    "python -m bot run --mo=demo",
    "python -m bot run --mode paper --liv",
    "python -m bot run --mode paper --l",
    "$env:LIVE_TRADING = 'yes'",
    "[Environment]::SetEnvironmentVariable('LIVE_TRADING', 'yes', 'User')",
    "LIVE_TRADING=yes python -m bot run --mode paper",
    "export LIVE_TRADING=yes",
    "sudo systemctl start crypto_bot",
    "ssh bot@host sudo systemctl restart crypto_bot.service",
]

ALLOWED = [
    "python -m bot run --mode paper",
    "python -m bot run --mode=paper --once",
    r".\.venv\Scripts\python.exe -m bot run --mode paper --bot champion",
    "python -m bot status --mode demo",
    "python -m bot compare --mode demo",
    "python -m bot demo-check",
    "python -m bot backtest --strategy champion_btc_4h --no-save",
    "python -m bot",
    "python -m pytest tests/test_runner.py",
    "grep -n LIVE_TRADING bot/__main__.py",
    'git commit -m "Block bot run in demo mode"',
    "sudo systemctl status crypto_bot",
    "sudo systemctl stop crypto_bot",
    "echo run --mode demo",
    'ssh bot@h "python -m bot run --mode paper --once"',
    "python -m bot run --mod paper",                       # prefix of --mode, paper
    "python -m bot walkforward --metric sharpe",           # --metric is not --mode
    "python -m bot backtest --strategy champion_btc_4h --start 2022-01-01",  # --start is not --live
]


@pytest.mark.parametrize("command", BLOCKED)
def test_blocks_order_placing_runs(command):
    assert block_bot_run.blocked_reason(command) is not None


@pytest.mark.parametrize("command", ALLOWED)
def test_allows_paper_and_read_only_commands(command):
    assert block_bot_run.blocked_reason(command) is None


def test_live_reason_differs_from_run_reason():
    assert block_bot_run.blocked_reason("python -m bot run --live") == block_bot_run.REASON_LIVE
    assert block_bot_run.blocked_reason("python -m bot run --mode demo") == block_bot_run.REASON_RUN


def test_payload_without_command_is_allowed():
    assert block_bot_run.reason_for_payload(json.dumps({"tool_input": {"file_path": "a.py"}})) is None
    assert block_bot_run.reason_for_payload(json.dumps({"tool_name": "Bash"})) is None


@pytest.mark.parametrize("arg,expected", [
    ("--mode", True), ("--mod", True), ("--mo", True), ("--m", False), ("--mode=demo", True),
    ("--metric", False), ("--modes", False), ("mode", False),
])
def test_mode_option_prefixes(arg, expected):
    assert block_bot_run.is_option(arg, "--mode", block_bot_run.MODE_MIN_PREFIX) is expected


def test_broken_json_checks_raw_text():
    assert block_bot_run.reason_for_payload('{"tool_input": {"command": "python -m bot run --mode demo"')
    assert block_bot_run.reason_for_payload('{"tool_input": {"command": "ls"') is None


def test_main_prints_deny_only_when_blocked():
    def run(command: str) -> str:
        raw = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
        result = subprocess.run([sys.executable, str(HOOK_PATH)], input=raw,
                                capture_output=True, text=True, encoding="utf-8")
        assert result.returncode == 0
        return result.stdout

    out = json.loads(run("python -m bot run --live"))
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert run("python -m bot run --mode paper") == ""
