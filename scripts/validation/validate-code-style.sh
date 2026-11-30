#!/usr/bin/env bash
# Validate code and document style without introducing a default app stack.

set -euo pipefail

BASE_SHA=""
if (( $# != 0 )); then
  if (( $# != 2 )) || [[ "$1" != --base || ! "$2" =~ ^[0-9a-f]{40}$ ]]; then
    echo "ERROR: style --base requires one full lowercase commit SHA." >&2
    exit 2
  fi
  BASE_SHA="$2"
fi

# Git's ambient repository and replacement-object selectors must not change
# which committed candidate the caller asked this check to inspect.
for git_variable in "${!GIT_@}"; do
  unset "$git_variable"
done
export GIT_NO_REPLACE_OBJECTS=1

echo "=== Code Style Validation ==="

ERROR=0

if [[ -n "$BASE_SHA" ]]; then
  if [[ "$(git cat-file -t "$BASE_SHA" 2>/dev/null || true)" != commit ]]; then
    echo "ERROR: style --base does not name a commit in this worktree." >&2
    exit 1
  fi
  if ! git diff --check "$BASE_SHA" HEAD --; then
    ERROR=1
  fi
fi

if ! git diff --check; then
  ERROR=1
fi
if ! git diff --cached --check; then
  ERROR=1
fi

echo "Read-only style validation complete."
echo "Mutating formatter hooks are intentionally excluded from ws validate."
echo "Run 'bash scripts/ws.sh format' when repository-wide formatting fixes are desired."

if [[ "$ERROR" -ne 0 ]]; then
  echo "❌ Code style validation failed."
  exit 1
fi

echo "✅ Code style validation passed."
