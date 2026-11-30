#!/usr/bin/env bash
set -euo pipefail

fail() {
  printf 'SessionStart: %s\n' "$1" >&2
  exit 1
}

SCRIPT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)" || fail 'cannot resolve hook root'
PROJECT_DIR="$(cd -- "${CLAUDE_PROJECT_DIR:-$SCRIPT_ROOT}" 2>/dev/null && pwd -P)" || fail 'invalid project root'
[[ "$PROJECT_DIR" == "$SCRIPT_ROOT" ]] || fail 'project root does not own this hook'
GIT_ROOT="$(git -C "$PROJECT_DIR" rev-parse --show-toplevel 2>/dev/null)" || fail 'cannot inspect repository root'
[[ "$GIT_ROOT" == "$PROJECT_DIR" ]] || fail 'project directory is not the repository root'

BRANCH="$(git -C "$PROJECT_DIR" branch --show-current 2>/dev/null)" || fail 'cannot inspect branch'
CHANGED_FILES="$(
  git --no-optional-locks -C "$PROJECT_DIR" status --porcelain=v1 -z 2>/dev/null |
    {
      count=0
      while IFS= read -r -d '' entry; do
        count=$((count + 1))
        if [[ "${entry:0:2}" == *R* || "${entry:0:2}" == *C* ]]; then
          IFS= read -r -d '' _ || exit 1
        fi
      done
      printf '%s' "$count"
    }
)" || fail 'cannot inspect changed paths'

printf 'Branch: %s\n' "$BRANCH"
printf 'Changed files: %s\n' "$CHANGED_FILES"
printf 'Authority: .agents/governance/bootstrap.md\n'
printf 'Approval:  .agents/governance/approval-boundaries.md\n'
printf 'Postflight: .agents/governance/postflight.md (checks follow purpose and final inputs)\n'
