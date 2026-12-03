"""Claude Code PreToolUse hook for Bash/PowerShell: Claude must not start a bot that
places orders on an exchange.

Blocked (decisions #7, #23, CLAUDE.md "Security rules"):
- `python -m bot ... --live` in any form;
- `python -m bot run` unless the mode is explicitly `--mode paper` (without --mode the mode
  comes from runtime.mode of whatever config is passed, so it could be demo);
- setting LIVE_TRADING in the environment;
- starting the server service: `systemctl start|restart|enable|reload crypto_bot`.

Allowed: everything else, including `run --mode paper`, `status`, `compare --mode demo`
(reads logs), `demo-check` (reads the balance) and backtests.

Quotes are removed before parsing, so a bot command nested in `ssh host "..."`,
`bash -c '...'` or `powershell -Command "..."` is seen too. argparse accepts unambiguous
option prefixes (`--mod demo`, `--liv`), so prefixes are matched as well. The price: a
commit message or an echo that quotes such a command is blocked too (fail closed).

Protection against accidents and misunderstandings, not against deliberate bypass
(for example python -c "import bot.runner ..."): see decision #28 for the same limitation.
The user's own terminal is not affected: hooks see only Claude's tool calls.
"""

import json
import re
import sys

# Command separators in sh and PowerShell, applied after the quotes are removed.
SEGMENT_SPLIT = re.compile(r"&&|\|\||[;|&\n]")
QUOTES = re.compile(r"[\"'`]")
LIVE_ENV = re.compile(
    r"(\benv:|\bexport\s+|^|[\s;&|])LIVE_TRADING\s*=|SetEnvironmentVariable\(\s*[\"']LIVE_TRADING",
    re.IGNORECASE)
# Shortest unambiguous argparse prefixes in bot/__main__.py: "--m" also matches --metric
# (argparse then fails), "--mo" is already --mode; "--l" is only --live.
MODE_OPTION, MODE_MIN_PREFIX = "--mode", 4
LIVE_OPTION, LIVE_MIN_PREFIX = "--live", 3
SERVICE = re.compile(r"\bsystemctl\b[^;&|\n]*\b(start|restart|enable|reload)\b[^;&|\n]*\bcrypto_bot\b")

REASON_LIVE = (
    "Claude never runs the bot in live mode and never sends real orders "
    "(CLAUDE.md, decision #7). Only the user can start live trading."
)
REASON_RUN = (
    "Claude may start the real-time bot only in paper mode, with an explicit --mode paper. "
    "A demo bot places orders on the exchange and is started by the user (decision #23)."
)
REASON_SERVICE = "The bot service on the server is started by the user (decisions #23, #49)."


def tokens(segment: str) -> list[str]:
    return segment.split()


def is_option(arg: str, option: str, min_prefix: int) -> bool:
    """arg (without "=value") is the option or a prefix of it that argparse accepts."""
    name = arg.partition("=")[0]
    return len(name) >= min_prefix and option.startswith(name)


def bot_args(toks: list[str]) -> list[str] | None:
    """Arguments after `-m bot` (or after bot/__main__.py); None if this is not the bot CLI."""
    for i, tok in enumerate(toks):
        if tok == "-m" and i + 1 < len(toks) and toks[i + 1] == "bot":
            return toks[i + 2:]
        if tok.replace("\\", "/").endswith("bot/__main__.py"):
            return toks[i + 1:]
    return None


def explicit_mode(args: list[str]) -> str | None:
    """The last --mode value (argparse takes the last one), or None if there is none."""
    mode = None
    for i, arg in enumerate(args):
        if not is_option(arg, MODE_OPTION, MODE_MIN_PREFIX):
            continue
        _, sep, value = arg.partition("=")
        if sep:
            mode = value
        elif i + 1 < len(args):
            mode = args[i + 1]
    return mode


def blocked_reason(command: str) -> str | None:
    """Why the command is blocked, or None if it is allowed."""
    if LIVE_ENV.search(command):
        return REASON_LIVE
    if SERVICE.search(command):
        return REASON_SERVICE
    for segment in SEGMENT_SPLIT.split(QUOTES.sub(" ", command)):
        args = bot_args(tokens(segment))
        if args is None:
            continue
        if any(is_option(arg, LIVE_OPTION, LIVE_MIN_PREFIX) for arg in args):
            return REASON_LIVE
        if "run" in args and explicit_mode(args) != "paper":
            return REASON_RUN
    return None


def reason_for_payload(raw: str) -> str | None:
    try:
        payload = json.loads(raw)
        command = payload.get("tool_input", {}).get("command")
    except (json.JSONDecodeError, ValueError, AttributeError):
        return blocked_reason(raw)  # unparsed input: check the raw text (stricter)
    if command is None:
        return None
    return blocked_reason(str(command))


def main() -> int:
    reason = reason_for_payload(sys.stdin.read())
    if reason is None:
        return 0
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
