#!/usr/bin/env bash
# validate-security.sh
# Local security check for Project-Template.
# Fails on enforced security findings. Optional tool skips are reported as warnings/N/A.

set -uo pipefail

SKIP_JS_LINT=false
case "${1-}" in
  "") [[ "$#" -eq 0 ]] || { echo "usage: validate-security.sh [--skip-js-lint]" >&2; exit 2; } ;;
  --skip-js-lint) [[ "$#" -eq 1 ]] || { echo "usage: validate-security.sh [--skip-js-lint]" >&2; exit 2; }; SKIP_JS_LINT=true ;;
  *) echo "usage: validate-security.sh [--skip-js-lint]" >&2; exit 2 ;;
esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null || (cd "$SCRIPT_DIR/../.." && pwd))"
# shellcheck source=../lib/stack-discovery.sh
source "$REPO_ROOT/scripts/lib/stack-discovery.sh"
FAILURES=0
SECRET_SCAN_RESULTS="$(mktemp)"
SECRET_SCAN_INVENTORY="$(mktemp)"
BANDIT_RESULTS="$(mktemp)"
JS_LINT_RESULTS="$(mktemp)"
SECRET_SCAN_EXCLUDE_DIR_ARGS=(
  --exclude-dir=".git"
  --exclude-dir=".next"
  --exclude-dir=".venv"
  --exclude-dir="build"
  --exclude-dir="coverage"
  --exclude-dir="dist"
  --exclude-dir="node_modules"
  --exclude-dir="_workspace"
  --exclude-dir=".agent-work"
)

trap 'rm -f "$SECRET_SCAN_RESULTS" "$SECRET_SCAN_INVENTORY" "$BANDIT_RESULTS" "$JS_LINT_RESULTS"' EXIT

relpath() {
  local path="$1"
  printf '%s\n' "${path#"$REPO_ROOT"/}"
}

summarize_secret_matches() {
  local result_file="$1"
  local match_count

  match_count="$(wc -l < "$result_file" | tr -d ' ')"
  echo "  Match count: $match_count"
  awk -F: -v root="$REPO_ROOT/" '{ sub("^" root, "", $1); print "    - " $1 ":" $2 }' "$result_file" | head -n 5
}

filter_secret_scan_allowlists() {
  grep -v "REPLACE_ME" \
    | grep -v "EXAMPLE" \
    | grep -v "sample" \
    | grep -v "pragma: allowlist secret" \
    | grep -vE "secrets\.[A-Z0-9_]+|\$\{\{[[:space:]]*secrets\." \
    | grep -vE "<KEY_NAME>|<secret store|<team that|<ignored \\.env" \
    | grep -vE "(TOKEN|SECRET|PASSWORD|API_KEY).*PATTERN"
}

# Run one grep scan and keep its three outcomes apart: an unfiltered match is a
# finding, no match is clean, and a grep or filter error is a failed scan. A
# plain `if grep | filter` would fold the error into the clean branch.
scan_secret_pattern() {
  local scan_target="$1"
  shift
  local -a pipe_status
  local grep_status filter_status

  grep "$@" | filter_secret_scan_allowlists > "$SECRET_SCAN_RESULTS"
  pipe_status=("${PIPESTATUS[@]}")
  grep_status="${pipe_status[0]}"
  filter_status="${pipe_status[1]}"

  if (( grep_status > 1 || filter_status > 1 )); then
    echo "  ❌ FAIL: Secret scan of '$scan_target' could not complete (grep=$grep_status filter=$filter_status)."
    FAILURES=$((FAILURES + 1))
  elif [[ -s "$SECRET_SCAN_RESULTS" ]]; then
    echo "  ❌ FAIL: Potential hardcoded secret assignment found in '$scan_target'."
    summarize_secret_matches "$SECRET_SCAN_RESULTS"
    FAILURES=$((FAILURES + 1))
  fi
}

run_secret_scan_for_target() {
  local scan_target="$1"
  local scan_path="$REPO_ROOT/$scan_target"
  local pattern

  [[ -e "$scan_path" ]] || return 0

  for pattern in "${SECRET_PATTERNS[@]}"; do
    if [[ -d "$scan_path" ]]; then
      scan_secret_pattern "$scan_target" -rEIn "$pattern" "$scan_path" \
        "${SECRET_SCAN_EXCLUDE_DIR_ARGS[@]}" \
        --exclude="*.local.md" \
        --exclude="settings.local.json"
    else
      scan_secret_pattern "$scan_target" -HEIn "$pattern" "$scan_path"
    fi
  done
}

scan_nonignored_local_name_exceptions() {
  local relative_path
  local claude_relative
  local exclude_dir_arg
  local excluded_dir

  if ! git -C "$REPO_ROOT" ls-files -co --exclude-standard -z \
    -- "${SCAN_TARGETS[@]}" > "$SECRET_SCAN_INVENTORY" 2>/dev/null; then
    echo "  ❌ FAIL: Secret scan inventory could not be read."
    FAILURES=$((FAILURES + 1))
    return 0
  fi

  while IFS= read -r -d '' relative_path; do
    case "$relative_path" in
      *.local.md | settings.local.json | */settings.local.json) ;;
      *) continue ;;
    esac

    case "$relative_path" in
      .claude/settings.local.json) continue ;;
      .claude/*.local.md)
        claude_relative="${relative_path#.claude/}"
        [[ "$claude_relative" == */* ]] || continue
        ;;
    esac

    for exclude_dir_arg in "${SECRET_SCAN_EXCLUDE_DIR_ARGS[@]}"; do
      excluded_dir="${exclude_dir_arg#--exclude-dir=}"
      case "/$relative_path/" in
        *"/$excluded_dir/"*) continue 2 ;;
      esac
    done

    [[ -f "$REPO_ROOT/$relative_path" && ! -L "$REPO_ROOT/$relative_path" ]] || continue
    run_secret_scan_for_target "$relative_path"
  done < "$SECRET_SCAN_INVENTORY"
}

echo -e "\n=== Security Validation ==="

# 0. Secret Scanner Config Guardrail
echo "[ Check 0 ] Secret scanner config..."
GITLEAKS_CONFIG="$REPO_ROOT/.gitleaks.toml"
if [[ -f "$GITLEAKS_CONFIG" ]]; then
  if grep -q "docs/99" "$GITLEAKS_CONFIG" \
    || grep -q "POSTGRES_PASSWORD=" "$GITLEAKS_CONFIG" \
    || grep -qE "PASSWORD.*A-Za-z0-9" "$GITLEAKS_CONFIG"; then
    echo "  ❌ FAIL: .gitleaks.toml contains a broad template-path or sensitive-assignment allowlist."
    FAILURES=$((FAILURES + 1))
  else
    echo "  ✅ Gitleaks allowlist scope: OK"
  fi
else
  echo "  ⚠️ .gitleaks.toml missing; GitHub Gitleaks action will use defaults."
fi

# 1. Secret Scanning (Governed repository surfaces)
echo "[ Check 1 ] Secret Scanning..."
# Match likely secret assignments instead of raw keywords. Policy validators need
# to mention names like GITHUB_TOKEN, so keyword-only scanning creates false positives.
SECRET_PATTERNS=(
  '(^|[^A-Za-z0-9_])AWS_SECRET_ACCESS_KEY[[:space:]]*[:=][[:space:]]*['\''"]?[A-Za-z0-9/+=_.-]{12,}'
  '(^|[^A-Za-z0-9_])[A-Za-z0-9_]*(SECRET_KEY|PASSWORD|API_KEY|TOKEN|GH_TOKEN|GITHUB_TOKEN)[[:space:]]*[:=][[:space:]]*['\''"]?[A-Za-z0-9/+=_.-]{12,}'
)
SCAN_TARGETS=(
  "AGENTS.md"
  "CLAUDE.md"
  "README.md"
  ".env.example"
  ".agents"
  "scripts"
  ".github"
  ".claude"
  ".codex"
  "docs"
)

for target in "${SCAN_TARGETS[@]}"; do
  run_secret_scan_for_target "$target"
done
scan_nonignored_local_name_exceptions

if [ $FAILURES -eq 0 ]; then
  echo "  ✅ Secret scanning: OK"
fi

# 2. SAST (Python/Bandit)
echo "[ Check 2 ] SAST: Python (Bandit)..."
PYTHON_SAST_ROOTS=()
while IFS= read -r manifest; do
  [[ -n "$manifest" ]] || continue
  manifest_dir="$(dirname "$manifest")"
  if find "$manifest_dir" \
    -path "$manifest_dir/.venv" -prune -o \
    -path "$manifest_dir/venv" -prune -o \
    -type f -name "*.py" -print -quit | grep -q .; then
    PYTHON_SAST_ROOTS+=("$manifest_dir")
  fi
done < <(
  {
    stack_discovery_find_repo_files_named "$REPO_ROOT" "pyproject.toml"
    stack_discovery_find_repo_files_named "$REPO_ROOT" "requirements.txt"
  } | sort -u
)

# The template's own Python declares no manifest: it is repository tooling
# under `scripts/`, not an application stack. Selecting roots by manifest alone
# therefore skipped this check on the very tree that carries the Python, and it
# reported that as "not required". A derived project keeps using its manifests.
if [ "${#PYTHON_SAST_ROOTS[@]}" -eq 0 ] && [ -d "$REPO_ROOT/scripts" ]; then
  if find "$REPO_ROOT/scripts" -type f -name '*.py' -print -quit | grep -q .; then
    PYTHON_SAST_ROOTS+=("$REPO_ROOT/scripts")
  fi
fi

BANDIT_CONFIG_ARGS=()
if [ -f "$REPO_ROOT/bandit.yaml" ]; then
  # One policy for both entry points; the pre-push hook reads the same file.
  BANDIT_CONFIG_ARGS=(-c "$REPO_ROOT/bandit.yaml")
fi

if [ "${#PYTHON_SAST_ROOTS[@]}" -eq 0 ]; then
  echo "  ✅ Python SAST: not required; no Python source found."
elif ! command -v bandit >/dev/null 2>&1; then
  if [ "${CI:-false}" = "true" ]; then
    echo "  ❌ FAIL: Bandit is required in CI when active Python source exists."
    FAILURES=$((FAILURES + 1))
  else
    echo "  ⚠️ WARNING: Bandit not installed, skipping local Python SAST."
  fi
else
  for python_root in "${PYTHON_SAST_ROOTS[@]}"; do
    if ! bandit "${BANDIT_CONFIG_ARGS[@]}" -r "$python_root" -ll -ii \
      > "$BANDIT_RESULTS" 2>&1; then
      echo "  ❌ FAIL: Bandit found security issues in '$(relpath "$python_root")/'."
      sed -n '1,120p' "$BANDIT_RESULTS"
      FAILURES=$((FAILURES + 1))
    else
      echo "  ✅ Bandit: OK for $(relpath "$python_root")"
    fi
  done
fi

# 3. SAST (JavaScript)
echo "[ Check 3 ] SAST: JavaScript..."
if [[ "$SKIP_JS_LINT" == true ]]; then
  echo "  JS SAST delegated to this candidate's application verifier."
else
JS_SAST_COUNT=0
JS_SAST_APPLICABILITY_ERRORS=0
while IFS= read -r package_json; do
  [[ -n "$package_json" ]] || continue
  package_dir="$(dirname "$package_json")"
  package_rel="$(relpath "$package_dir")"
  if ! needs_lint="$(stack_discovery_package_script_presence "$package_json" lint)"; then
    echo "  ❌ FAIL: Cannot determine lint applicability for $(relpath "$package_json")."
    FAILURES=$((FAILURES + 1))
    JS_SAST_APPLICABILITY_ERRORS=$((JS_SAST_APPLICABILITY_ERRORS + 1))
    continue
  fi
  if [[ "$needs_lint" != true ]]; then
    echo "  ✅ JS SAST: no lint script declared in $(relpath "$package_json")."
    continue
  fi
  JS_SAST_COUNT=$((JS_SAST_COUNT + 1))

  package_manager="$(stack_discovery_package_manager_for_dir "$package_dir" || true)"
  if [[ -z "$package_manager" ]]; then
    echo "  ❌ FAIL: $package_rel declares lint but has no supported lockfile."
    FAILURES=$((FAILURES + 1))
    continue
  fi
  if [[ "$package_manager" == "npm" ]] && ! command -v npm >/dev/null 2>&1; then
    echo "  ❌ FAIL: npm is required to lint $package_rel."
    FAILURES=$((FAILURES + 1))
    continue
  fi
  if [[ "$package_manager" != "npm" ]] && ! command -v corepack >/dev/null 2>&1; then
    echo "  ❌ FAIL: corepack is required to lint $package_rel with $package_manager."
    FAILURES=$((FAILURES + 1))
    continue
  fi
  if [[ ! -d "$package_dir/node_modules" ]]; then
    if [ "${CI:-false}" = "true" ]; then
      echo "  ❌ FAIL: $package_rel dependencies are missing; install dependencies before JS SAST."
      FAILURES=$((FAILURES + 1))
    else
      echo "  ⚠️ WARNING: $package_rel/node_modules missing, skipping local JS SAST."
    fi
    continue
  fi

  if [[ "$package_manager" == "npm" ]]; then
    lint_cmd=(npm run lint)
  elif [[ "$package_manager" == "pnpm" ]]; then
    lint_cmd=(corepack pnpm lint)
  else
    lint_cmd=(corepack yarn lint)
  fi
  if ! (cd "$package_dir" && "${lint_cmd[@]}") > "$JS_LINT_RESULTS" 2>&1; then
    echo "  ❌ FAIL: JavaScript lint found issues in '$package_rel/'."
    sed -n '1,120p' "$JS_LINT_RESULTS"
    FAILURES=$((FAILURES + 1))
  else
    echo "  ✅ JavaScript lint: OK for $package_rel"
  fi
done < <(stack_discovery_find_package_manifests "$REPO_ROOT")

if [ "$JS_SAST_APPLICABILITY_ERRORS" -gt 0 ]; then
  echo "  ❌ JS SAST applicability failed for $JS_SAST_APPLICABILITY_ERRORS package(s)."
elif [ "$JS_SAST_COUNT" -eq 0 ]; then
  echo "  ✅ JS SAST: not required; no active JavaScript lint scripts."
else
  echo "  ✅ JS SAST inspected $JS_SAST_COUNT active JavaScript package(s)."
fi
fi

# Final Result
if [ "$FAILURES" -gt 0 ]; then
  echo -e "\n❌ Security validation FAILED with $FAILURES failure(s)."
  exit 1
else
  echo -e "\n✅ Security validation PASSED for enforced local checks."
  exit 0
fi
