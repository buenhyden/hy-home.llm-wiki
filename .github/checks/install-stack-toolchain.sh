#!/usr/bin/env bash
# Prepare only the active stack tools consumed by this isolated CI job.
set -euo pipefail

if [[ "${CI:-false}" != true ]]; then
  echo "Stack toolchain installation is restricted to an explicit CI job." >&2
  exit 1
fi

CHECKS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(pwd)"
PURPOSE="${1:?validation, application, coverage, or security is required}"
case "$PURPOSE" in
  validation|application|coverage|security) ;;
  *) echo "Unsupported stack toolchain consumer." >&2; exit 1 ;;
esac
# shellcheck source=../../scripts/lib/stack-discovery.sh
source "$CHECKS_DIR/../../scripts/lib/stack-discovery.sh"

python_manifests="$(
  stack_discovery_find_repo_files_named "$REPO_ROOT" pyproject.toml
  stack_discovery_find_repo_files_named "$REPO_ROOT" requirements.txt
)"
if [[ -n "$python_manifests" && "$PURPOSE" == validation ]]; then
  # Auditing dependencies needs a manifest to read; without one there is
  # nothing to audit.
  python3 -m pip install pip-audit==2.9.0
fi

# Bandit reads source, not dependencies, so it follows the same rule the
# security wrapper uses to pick roots: a manifest, or this repository's own
# Python under `scripts/`. Gating the install on a manifest alone left the
# wrapper demanding a tool CI had not installed.
if [[ "$PURPOSE" == security ]]; then
  if [[ -n "$python_manifests" ]] || find "$REPO_ROOT/scripts" -type f \
    -name '*.py' -print -quit 2>/dev/null | grep -q .; then
    python3 -m pip install bandit==1.9.4
  fi
fi

package_manifests="$(stack_discovery_find_package_manifests "$REPO_ROOT")"
corepack_prepared=false
while IFS= read -r manifest; do
  [[ -n "$manifest" ]] || continue
  package_dir="$(dirname "$manifest")"
  if [[ "$PURPOSE" == security ]]; then
    needs_lint="$(stack_discovery_package_script_presence "$manifest" lint)"
    [[ "$needs_lint" == true ]] || continue
  fi
  manager="$(stack_discovery_package_manager_for_dir "$package_dir" || true)"
  if [[ "$PURPOSE" == security && "${SECURITY_SKIP_JS_INSTALL:-false}" == true ]]; then
    [[ -n "$manager" ]] || { echo "Active lint package requires a supported lockfile." >&2; exit 1; }
    continue
  fi
  if [[ "$manager" == pnpm || "$manager" == yarn ]]; then
    if [[ "$corepack_prepared" == false ]]; then
      npm install -g corepack@0.34.6
      corepack_prepared=true
    fi
  fi
  [[ "$PURPOSE" == security ]] || continue
  (
    cd "$package_dir"
    case "$manager" in
      npm) npm ci ;;
      pnpm) corepack pnpm install --frozen-lockfile ;;
      yarn) corepack yarn install --immutable ;;
      *) echo "Active lint package requires a supported lockfile." >&2; exit 1 ;;
    esac
  )
done <<< "$package_manifests"
