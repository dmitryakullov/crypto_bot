"""Claude Code PreToolUse hook: blocks tools that access the .env file
(API keys). .env.example and other names where ".env" is followed by a dot or a letter are allowed.

Only paths and commands are checked (file_path, path, notebook_path, pattern, glob, command),
not the edit content (old_string, new_string, content): otherwise documentation
that mentions this file could not be edited.

Decision #28. Protection against accidents, not against deliberate bypass. The bot program
(python -m bot ...) reads the file itself; this is not blocked because the command does not contain its name.
"""

import json
import re
import sys

# ".env" as a standalone name: not followed by a letter/digit/_/dot (i.e. not .env.example, not .envrc)
ENV_PATTERN = re.compile(r"(?<![\w.])[.]env(?![\w.])", re.IGNORECASE)

# tool_input fields that hold paths and commands (Read/Edit/Write/Grep/Glob/NotebookEdit/Bash/PowerShell)
CHECKED_FIELDS = ("file_path", "path", "notebook_path", "pattern", "glob", "command")

DENY_REASON = (
    "Access to the .env file (API keys) is forbidden by the project settings (decision #28). "
    "Only the user enters and checks the keys; to check the connection use the "
    "command python -m bot demo-check. The .env.example file is allowed."
)


def texts_to_check(raw: str) -> list[str]:
    """Strings to check. If the JSON cannot be parsed, the whole raw text."""
    try:
        tool_input = json.loads(raw).get("tool_input", {})
    except (json.JSONDecodeError, ValueError, AttributeError):
        return [raw]  # JSON not parsed: check the raw text (stricter, instead of letting it through)
    if not isinstance(tool_input, dict):
        return [json.dumps(tool_input, ensure_ascii=False)]  # unexpected shape: be strict
    return [str(tool_input[key]) for key in CHECKED_FIELDS if tool_input.get(key) is not None]


def is_blocked(raw: str) -> bool:
    return any(ENV_PATTERN.search(text) for text in texts_to_check(raw))


def main() -> int:
    if not is_blocked(sys.stdin.read()):
        return 0
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": DENY_REASON,
        }
    }, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
