#!/usr/bin/env bash
# PostToolUse hook (Edit|Write): ruff-format the edited backend .py file, then report
# lint issues without fixing them. No --fix: it would delete the unused imports that
# scaffold + TODO files rely on. Exit 2 sends the lint report back to Claude.
set -euo pipefail

file=$(jq -r '.tool_input.file_path // .tool_response.filePath // empty')
case "$file" in
  "$CLAUDE_PROJECT_DIR"/backend/*.py) ;;
  *) exit 0 ;;
esac

cd "$CLAUDE_PROJECT_DIR/backend"
uv run --quiet ruff format --quiet "$file"
if ! report=$(uv run --quiet ruff check --no-fix "$file" 2>&1); then
  echo "$report" >&2
  exit 2
fi
