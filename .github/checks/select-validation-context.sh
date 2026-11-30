#!/usr/bin/env bash
# Select CI inputs from the manifest and the event's target branch.
set -euo pipefail

CHECKS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${1:?repository root is required}"
TARGET_BRANCH="${2:?target branch is required}"
MODE="$(python3 "$CHECKS_DIR/../../scripts/setup/project-template-identity.py" mode "$ROOT")"

case "$TARGET_BRANCH" in
  main|dev) ;;
  *) echo "Unsupported CI target branch." >&2; exit 1 ;;
esac

PROFILE=full
RELEASE_ACTION=none
if [[ "$MODE" == template ]]; then
  if [[ "$TARGET_BRANCH" == main ]]; then
    PROFILE=release
    RELEASE_ACTION=distribution
  else
    RELEASE_ACTION=preview
  fi
fi
printf 'mode=%s\nprofile=%s\nrelease_action=%s\n' "$MODE" "$PROFILE" "$RELEASE_ACTION"
