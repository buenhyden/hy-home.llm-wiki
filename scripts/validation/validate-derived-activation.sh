#!/usr/bin/env bash
# validate-derived-activation.sh
# Strict post-bootstrap activation check for repositories derived from Project-Template.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${PROJECT_TEMPLATE_ROOT:-$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null || (cd "$SCRIPT_DIR/../.." && pwd))}"
source "$REPO_ROOT/scripts/lib/project-template-identity.sh"

echo "=== Derived Project Activation Validation ==="

echo "[ Check 1 ] Explicit derived workspace identity..."
if ! WORKSPACE_MODE="$(project_template_workspace_mode "$REPO_ROOT")"; then
  echo "❌ Derived-project activation requires a valid workspace identity manifest."
  exit 1
fi
if [[ "$WORKSPACE_MODE" != "derived" ]]; then
  echo "❌ Derived-project activation requires workspace_mode 'derived'; found '$WORKSPACE_MODE'."
  exit 1
fi

echo "[ Check 2 ] Base workspace validation..."
bash "$REPO_ROOT/scripts/ws.sh" validate

echo "[ Check 3 ] Strict GitHub metadata placeholders..."
python3 "$REPO_ROOT/scripts/validation/delivery.py" metadata --strict-derived

echo "✅ Derived-project activation validation passed."
