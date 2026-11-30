#!/usr/bin/env bash
# Prepare or normalize a coverage artifact for declared stacks when possible.

set -euo pipefail

COVERAGE_FILE="${1:-${COVERAGE_FILE:-coverage/coverage.xml}}"
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
# shellcheck source=../../scripts/lib/stack-discovery.sh
source "$REPO_ROOT/scripts/lib/stack-discovery.sh"

# Reports written before this run started were produced by an earlier or
# unrelated run; only a report newer than this marker answers to this run.
RUN_MARKER="$(mktemp)"
trap 'rm -f "$RUN_MARKER"' EXIT

run_coverage_for_package() {
  local package_dir="$1"
  local package_manager="$2"
  local install_cmd=()
  local coverage_cmd=()

  case "$package_manager" in
    npm)
      install_cmd=(npm ci)
      coverage_cmd=(npm run test:coverage)
      ;;
    pnpm)
      install_cmd=(corepack pnpm install --frozen-lockfile)
      coverage_cmd=(corepack pnpm test:coverage)
      ;;
    yarn)
      install_cmd=(corepack yarn install --immutable)
      coverage_cmd=(corepack yarn test:coverage)
      ;;
    *)
      return 1
      ;;
  esac

  (
    cd "$package_dir"
    if [[ "${CI:-false}" == "true" ]]; then
      "${install_cmd[@]}"
    elif [[ ! -d node_modules ]]; then
      echo "Skipping local coverage for ${package_dir#"$REPO_ROOT"/}; node_modules is absent."
      return 0
    fi
    "${coverage_cmd[@]}"
  )
}

# Adopt a generated report only when exactly one answers to this run.
#
# This searched with `-print -quit` and adopted whichever report the traversal
# reached first. Directory order is not a ranking, so with several packages the
# artifact that represented the project was whichever one `find` happened to
# reach, and a report left by an unrelated or earlier producer could be adopted
# as the current measurement.
#
# Ambiguity is now refused instead of resolved arbitrarily: naming the
# candidates asks the caller for the contract rather than inventing one.
copy_single_coverage_report() {
  local target="$1"
  local reports=()

  mapfile -t reports < <(find "$REPO_ROOT" \
    -path "$REPO_ROOT/.git" -prune -o \
    -path "$REPO_ROOT/node_modules" -prune -o \
    -path "$REPO_ROOT/.venv" -prune -o \
    -path "$REPO_ROOT/venv" -prune -o \
    -path "$REPO_ROOT/_workspace" -prune -o \
    \( -path "*/coverage/coverage.xml" -o -path "*/coverage/lcov.info" \) \
    -type f -newer "$RUN_MARKER" -print | sort)

  [[ "${#reports[@]}" -gt 0 ]] || return 1

  if [[ "${#reports[@]}" -gt 1 ]]; then
    echo "Coverage preparation failed: ${#reports[@]} generated reports were found and none of them is declared as the project's measurement." >&2
    for report in "${reports[@]}"; do
      echo "  ${report#"$REPO_ROOT"/}" >&2
    done
    echo "Set COVERAGE_FILE to the report this run should enforce, or set COVERAGE_COMMAND to produce one." >&2
    exit 1
  fi

  mkdir -p "$(dirname "$target")"
  cp "${reports[0]}" "$target"
  echo "Prepared coverage artifact from ${reports[0]#"$REPO_ROOT"/} -> ${target#"$REPO_ROOT"/}"
}

run_explicit_coverage_command() {
  local command_text="${COVERAGE_COMMAND:-}"
  [[ -n "$command_text" ]] || return 0

  echo "Running explicit coverage command from COVERAGE_COMMAND."
  (
    cd "$REPO_ROOT"
    bash -c "$command_text"
  )
}

run_explicit_coverage_command

# One producer per run. `COVERAGE_COMMAND` is the caller naming how this
# project measures itself, so the automatic JavaScript path is not a fallback
# to add to it: running both installed dependencies and executed the same
# `test:coverage` script a second time, and the report the later producer wrote
# silently replaced the one the caller asked for.
PACKAGE_MANIFESTS=()
if [[ -z "${COVERAGE_COMMAND:-}" ]]; then
  mapfile -t PACKAGE_MANIFESTS < <(stack_discovery_find_package_manifests "$REPO_ROOT")
fi

if [[ -n "${COVERAGE_COMMAND:-}" ]]; then
  echo "Automatic JavaScript coverage preparation skipped: COVERAGE_COMMAND owns this run."
elif [[ "${#PACKAGE_MANIFESTS[@]}" -eq 0 ]]; then
  echo "Automatic JavaScript coverage preparation skipped: no active JavaScript package manifests."
else
  for package_json in "${PACKAGE_MANIFESTS[@]}"; do
    package_dir="$(dirname "$package_json")"
    # A manifest that cannot be read is a failure, not a package without the
    # script. The reader this replaced returned the same status for both, so an
    # unparseable manifest silently produced no coverage for its package.
    if ! declares_coverage="$(
      stack_discovery_package_script_presence "$package_json" test:coverage
    )"; then
      echo "Coverage preparation failed for ${package_json#"$REPO_ROOT"/}: the package manifest could not be read." >&2
      exit 1
    fi
    if [[ "$declares_coverage" != true ]]; then
      echo "Coverage preparation skipped for ${package_json#"$REPO_ROOT"/}: no test:coverage script."
      continue
    fi
    package_manager="$(stack_discovery_package_manager_for_dir "$package_dir" || true)"
    if [[ -z "$package_manager" ]]; then
      echo "Coverage preparation skipped for ${package_json#"$REPO_ROOT"/}: no supported lockfile."
      continue
    fi
    run_coverage_for_package "$package_dir" "$package_manager"
  done
fi

if [[ -f "$REPO_ROOT/$COVERAGE_FILE" || -f "$COVERAGE_FILE" ]]; then
  echo "Coverage artifact already present at $COVERAGE_FILE."
  exit 0
fi

copy_single_coverage_report "$REPO_ROOT/$COVERAGE_FILE" || {
  echo "No generated coverage artifact found; check-coverage.sh will enforce the derived stack contract."
  echo "For non-JavaScript stacks, generate coverage before this step or set COVERAGE_COMMAND to a stack-specific command."
}
