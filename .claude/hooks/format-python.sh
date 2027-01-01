#!/usr/bin/env bash
# Formats the Python file that Claude just wrote, and sorts its imports, so that CI finds no
# format error. Claude Code runs this after each Edit and Write and passes the tool call as JSON
# on standard input. The script never fails: a file that ruff cannot format stays as it is, and
# scripts/lint.sh reports it later.

edited_file=$(python3 -c '
import json, sys
print(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))
' 2>/dev/null)

case "$edited_file" in
  *.py) ;;
  *) exit 0 ;;
esac
[ -f "$edited_file" ] || exit 0

# The file can be in a worktree, so the ruff of the checkout that holds the file comes first.
checkout=$(git -C "$(dirname "$edited_file")" rev-parse --show-toplevel 2>/dev/null)
for ruff in "$checkout/.venv/bin/ruff" "${CLAUDE_PROJECT_DIR:-.}/.venv/bin/ruff"; do
  if [ -x "$ruff" ]; then
    "$ruff" check --select I --fix --quiet "$edited_file" >/dev/null 2>&1
    "$ruff" format --quiet "$edited_file" >/dev/null 2>&1
    exit 0
  fi
done
exit 0
