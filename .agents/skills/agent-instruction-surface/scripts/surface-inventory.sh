#!/usr/bin/env bash
# Emit the three adapter-name sets the surface audit report needs.
#
# Owned by the agent-instruction-surface Skill and used by nothing else. The
# three enumerations were previously pasted into the procedure as a find
# pipeline each; they are mechanical, easy to mistype, and their whole value is
# that the three sets are produced the same way so a difference between them
# means a real difference rather than a difference in how they were listed.
#
# This prints the inventory only. Whether the sets agree is a verdict, and
# `python3 scripts/validation/runtime.py contracts` owns it.
set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "$REPO_ROOT"

emit() {
  local field="$1" dir="$2" pattern="$3" suffix="$4"
  printf '%s:' "$field"
  local name
  while IFS= read -r name; do
    printf ' %s' "${name%"$suffix"}"
  done < <(find "$dir" -maxdepth 1 -type f -name "$pattern" ! -name README.md -printf '%f\n' | sort)
  printf '\n'
}

emit canonical_roles .agents/roles '*.md' .md
emit claude_adapters .claude/agents '*.md' .md
emit codex_adapters .codex/agents '*.toml' .toml
