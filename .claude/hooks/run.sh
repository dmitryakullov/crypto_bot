# Starts a hook script with a working Python, on Windows (Git Bash) and on Linux/macOS.
#
#   sh .claude/hooks/run.sh [--optional] <script.py>
#
# Python candidates, in order: the project .venv (Windows or POSIX layout), then python3,
# python and "py -3" from PATH. A PATH candidate is used only if it really starts (on Windows
# "python3" may be a Microsoft Store stub). Hook scripts use only the standard library.
#
# No working Python:
#   - by default exit 2: for a PreToolUse hook this blocks the tool call, so the .env and
#     bot-run guards fail closed instead of silently switching off (decision #28);
#   - with --optional exit 0 and a warning for the user (used by the Stop hook with tests,
#     which must not trap Claude in a loop when there is no Python at all).
#
# Only shell built-ins are used (no dirname etc.), so the script works with an empty PATH.

optional=0
if [ "${1:-}" = "--optional" ]; then
    optional=1
    shift
fi

if [ $# -lt 1 ]; then
    echo "crypto_bot hook: run.sh needs a script name; the tool call is blocked." >&2
    exit 2
fi

case "$0" in
    */*) hooks_dir=${0%/*} ;;
    *) hooks_dir=. ;;
esac
root=${CLAUDE_PROJECT_DIR:-$hooks_dir/../..}
name=$1
script=$hooks_dir/$name
shift

for py in "$root/.venv/Scripts/python.exe" "$root/.venv/bin/python"; do
    if [ -x "$py" ]; then
        exec "$py" "$script" "$@"
    fi
done

for py in python3 python; do
    if command -v "$py" >/dev/null 2>&1 \
        && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 8))' </dev/null >/dev/null 2>&1; then
        exec "$py" "$script" "$@"
    fi
done

if command -v py >/dev/null 2>&1 && py -3 -c '' </dev/null >/dev/null 2>&1; then
    exec py -3 "$script" "$@"
fi

message="crypto_bot hook: no working Python found (.venv, python3, python, py)"
if [ "$optional" = 1 ]; then
    printf '{"systemMessage": "%s; %s was not run."}\n' "$message" "$name"
    exit 0
fi
echo "$message; the tool call is blocked (fail closed). Install Python 3 or create .venv." >&2
exit 2
