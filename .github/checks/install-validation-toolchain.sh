#!/usr/bin/env bash

# Install the pinned linters the canonical validation profile invokes.
#
# `ci-cd-workflow.md` §3 requires every job that invokes canonical validation
# to install that runtime in the same isolated job, so this is a helper each
# job calls rather than a shared job the others depend on.
#
# It exists because the same install ran verbatim in three jobs across two
# workflows, and the copies had already drifted apart by one dependency. Each
# pinned version now appears once; `test_ci_quality_declarations.py` binds the
# linter pins here to the ones in `.pre-commit-config.yaml`.
#
# Usage: install-validation-toolchain.sh [extra pinned pip spec ...]
#        install-validation-toolchain.sh --lint-format
#        install-validation-toolchain.sh --plan PLAN_JSON [--application]

set -euo pipefail

# Refuse a non-CI host before the first mutation, not after it.
#
# The callee keeps its own check: each script is entered directly, so each
# states its own boundary before installing anything.
if [[ "${CI:-false}" != true ]]; then
  echo "Validation toolchain installation is restricted to an explicit CI job." >&2
  echo "Run 'bash scripts/ws.sh setup' to report local prerequisites instead." >&2
  exit 1
fi
if [[ -z "${RUNNER_TEMP:-}" || ! -d "$RUNNER_TEMP" || ! -w "$RUNNER_TEMP" ]]; then
  echo "Validation toolchain requires a writable CI runner temp directory." >&2
  exit 1
fi
if [[ -z "${GITHUB_PATH:-}" || ! -f "$GITHUB_PATH" || ! -w "$GITHUB_PATH" ]]; then
  echo "Validation toolchain requires a writable GITHUB_PATH file." >&2
  exit 1
fi

install_shellcheck() {
  local shellcheck_workdir shellcheck_bin_dir
  shellcheck_workdir="$(mktemp -d "$RUNNER_TEMP/shellcheck.XXXXXX")"
  shellcheck_bin_dir="$RUNNER_TEMP/bin"
  mkdir -p "$shellcheck_bin_dir"
  curl -fsSL "https://github.com/koalaman/shellcheck/releases/download/v0.11.0/shellcheck-v0.11.0.linux.x86_64.tar.xz" |
    tar -xJ -C "$shellcheck_workdir"
  install -m 0755 "$shellcheck_workdir/shellcheck-v0.11.0/shellcheck" "$shellcheck_bin_dir/shellcheck"
  export PATH="$shellcheck_bin_dir:$PATH"
  printf '%s\n' "$shellcheck_bin_dir" >> "$GITHUB_PATH"
  if [[ "$(command -v shellcheck)" != "$shellcheck_bin_dir/shellcheck" ]]; then
    echo "Pinned ShellCheck is not available from the current CI PATH." >&2
    exit 1
  fi
}

if [[ "${1:-}" == --plan ]]; then
  if (( $# != 2 && $# != 3 )) || [[ ! -f "$2" ]] ||
    { (( $# == 3 )) && [[ "$3" != --application ]]; }; then
    echo "Usage: install-validation-toolchain.sh --plan PLAN_JSON [--application]" >&2
    exit 2
  fi
  plan_path="$2"
  application_required=false
  if (( $# == 3 )); then application_required=true; fi

  # This mode consumes only the selected PR plan. The contract helper has
  # already bound it to the event's base and candidate; recheck the tool shape
  # before any host mutation so an unexpected requirement cannot become a skip.
  selected_tools="$(python3 -I - "$plan_path" "$application_required" <<'PY'
import json
import pathlib
import sys

pins = {
    "PyYAML": "6.0.1",
    "jsonschema": "4.10.3",
    "markdownlint-cli2": "0.23.0",
    "prettier": "3.8.3",
    "yamllint": "1.38.0",
    "ruff": "0.16.6",
    "shellcheck": "0.11.0",
    "detect-secrets-hook": "1.5.0",
    "pip-audit": "2.9.0",
    "corepack": "0.34.6",
    "npm": None,
    "trivy": None,
    "rsync": None,
}
try:
    plan = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
except (OSError, UnicodeError, json.JSONDecodeError) as exc:
    raise SystemExit(f"Selected validation plan is unreadable: {exc}") from exc
if not isinstance(plan, dict) or type(plan.get("application_required")) is not bool:
    raise SystemExit("Selected validation plan lacks application applicability")
if plan["application_required"] != (sys.argv[2] == "true"):
    raise SystemExit("Selected validation plan and application option disagree")
tools = plan.get("required_tools")
if not isinstance(tools, list):
    raise SystemExit("Selected validation plan lacks required tools")
seen = set()
for tool in tools:
    if not isinstance(tool, dict) or tool.get("class") != "required":
        raise SystemExit("Selected validation plan has invalid tool declaration")
    name = tool.get("name")
    if not isinstance(name, str) or name not in pins or name in seen:
        raise SystemExit("Selected validation plan has unknown or duplicate tool")
    if tool.get("version") not in (None, pins[name]):
        raise SystemExit("Selected validation plan has an unsupported tool version")
    seen.add(name)
    print(name)
PY
  )" || exit 1

  # Check host-only requirements before any package install or download.
  while IFS= read -r selected; do
    case "$selected" in
      npm|trivy|rsync)
        command -v "$selected" >/dev/null || {
          echo "Selected validation requires $selected, which is unavailable." >&2
          exit 1
        }
        ;;
    esac
  done <<< "$selected_tools"

  pip_specs=()
  npm_specs=()
  if [[ "$application_required" == true ]]; then
    pip_specs+=(pre-commit==4.6.2)
  fi
  while IFS= read -r selected; do
    case "$selected" in
      "") ;;
      PyYAML) pip_specs+=(PyYAML==6.0.1) ;;
      jsonschema) pip_specs+=(jsonschema==4.10.3) ;;
      yamllint) pip_specs+=(yamllint==1.38.0) ;;
      ruff) pip_specs+=(ruff==0.16.6) ;;
      detect-secrets-hook) pip_specs+=(detect-secrets==1.5.0) ;;
      pip-audit) pip_specs+=(pip-audit==2.9.0) ;;
      markdownlint-cli2) npm_specs+=(markdownlint-cli2@0.23.0) ;;
      prettier) npm_specs+=(prettier@3.8.3) ;;
      corepack) npm_specs+=(corepack@0.34.6) ;;
      shellcheck) install_shellcheck ;;
      npm|trivy|rsync) ;;
      *) echo "Selected validation tool is unsupported." >&2; exit 1 ;;
    esac
  done <<< "$selected_tools"
  if (( ${#npm_specs[@]} )); then npm install -g "${npm_specs[@]}"; fi
  if (( ${#pip_specs[@]} )); then python3 -m pip install "${pip_specs[@]}"; fi
  exit 0
fi

lint_format_only=false
if [[ "${1:-}" == --lint-format ]]; then
  lint_format_only=true
  shift
  if (( $# != 0 )); then
    echo "The lint-format toolchain accepts no extra packages." >&2
    exit 2
  fi
fi

# Keep the installed versions explicit alongside their pre-commit owners.
npm install -g markdownlint-cli2@0.23.0 prettier@3.8.3

install_shellcheck

checks_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "$lint_format_only" == true ]]; then
  # Publication checks only lint and format the exact main checkout. Keep
  # their toolchain small enough for the bounded release job.
  python3 -m pip install yamllint==1.38.0 ruff==0.16.6
  exit 0
fi

bash "$checks_dir/install-stack-toolchain.sh" validation

# Keep the pip install last. detect-secrets reads the line after the
# pinned detect-secrets spec as its value and reports the whole block.
python3 -m pip install PyYAML==6.0.1 jsonschema==4.10.3 "$@" yamllint==1.38.0 pre-commit==4.6.2 ruff==0.16.6 detect-secrets==1.5.0
