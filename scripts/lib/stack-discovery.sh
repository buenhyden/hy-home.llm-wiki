#!/usr/bin/env bash
# Shared active-stack discovery helpers for shell validation checks.
#
# Source this file from repository scripts instead of hardcoding stack roots or
# duplicating manifest pruning rules.

stack_discovery_find_repo_files_named() {
  local repo_root="$1"
  local filename="$2"

  find "$repo_root" \
    -path "$repo_root/.git" -prune -o \
    -path "$repo_root/node_modules" -prune -o \
    -path "$repo_root/.venv" -prune -o \
    -path "$repo_root/venv" -prune -o \
    -path "$repo_root/docs/99.templates" -prune -o \
    -path "$repo_root/examples" -prune -o \
    -path "$repo_root/_workspace" -prune -o \
    -path "$repo_root/coverage" -prune -o \
    -path "$repo_root/dist" -prune -o \
    -path "$repo_root/build" -prune -o \
    -name "$filename" -type f -print
}

stack_discovery_find_package_manifests() {
  local repo_root="$1"
  stack_discovery_find_repo_files_named "$repo_root" "package.json"
}

stack_discovery_find_dependency_manifests() {
  local repo_root="$1"

  find "$repo_root" \
    -path "$repo_root/.git" -prune -o \
    -path "$repo_root/node_modules" -prune -o \
    -path "$repo_root/.venv" -prune -o \
    -path "$repo_root/venv" -prune -o \
    -path "$repo_root/docs/99.templates" -prune -o \
    -path "$repo_root/examples" -prune -o \
    -path "$repo_root/_workspace" -prune -o \
    -path "$repo_root/coverage" -prune -o \
    -path "$repo_root/dist" -prune -o \
    -path "$repo_root/build" -prune -o \
    \( -name "package-lock.json" -o -name "pnpm-lock.yaml" -o -name "yarn.lock" -o -name "requirements.txt" -o -name "pyproject.toml" -o -name "go.mod" -o -name "Cargo.toml" -o -name "pom.xml" -o -name "build.gradle" -o -name "build.gradle.kts" -o -name "Gemfile" -o -name "composer.json" -o -name "mix.exs" \) \
    -type f -print
}

stack_discovery_find_stack_manifests() {
  local repo_root="$1"

  find "$repo_root" \
    -path "$repo_root/.git" -prune -o \
    -path "$repo_root/node_modules" -prune -o \
    -path "$repo_root/.venv" -prune -o \
    -path "$repo_root/venv" -prune -o \
    -path "$repo_root/docs/99.templates" -prune -o \
    -path "$repo_root/examples" -prune -o \
    -path "$repo_root/_workspace" -prune -o \
    -path "$repo_root/coverage" -prune -o \
    -path "$repo_root/dist" -prune -o \
    -path "$repo_root/build" -prune -o \
    \( -name "package.json" -o -name "pnpm-lock.yaml" -o -name "yarn.lock" -o -name "package-lock.json" -o -name "pyproject.toml" -o -name "requirements.txt" -o -name "poetry.lock" -o -name "Pipfile" -o -name "go.mod" -o -name "Cargo.toml" -o -name "pom.xml" -o -name "build.gradle" -o -name "build.gradle.kts" -o -name "Gemfile" -o -name "composer.json" -o -name "mix.exs" -o -name "Dockerfile" -o -name "*.Dockerfile" \) \
    -type f -print
}

stack_discovery_find_dockerfiles() {
  local repo_root="$1"

  find "$repo_root" \
    -path "$repo_root/.git" -prune -o \
    -path "$repo_root/node_modules" -prune -o \
    -path "$repo_root/.venv" -prune -o \
    -path "$repo_root/venv" -prune -o \
    -path "$repo_root/docs/99.templates" -prune -o \
    -path "$repo_root/examples" -prune -o \
    -path "$repo_root/_workspace" -prune -o \
    -path "$repo_root/coverage" -prune -o \
    -path "$repo_root/dist" -prune -o \
    -path "$repo_root/build" -prune -o \
    \( -name "Dockerfile" -o -name "*.Dockerfile" \) -type f -print
}

stack_discovery_has_active_stack_roots() {
  local repo_root="$1"
  stack_discovery_find_stack_manifests "$repo_root" | grep -q .
}

stack_discovery_package_manager_for_dir() {
  local dir="$1"

  if [[ -f "$dir/package-lock.json" ]]; then
    printf '%s\n' "npm"
  elif [[ -f "$dir/pnpm-lock.yaml" ]]; then
    printf '%s\n' "pnpm"
  elif [[ -f "$dir/yarn.lock" ]]; then
    printf '%s\n' "yarn"
  else
    return 1
  fi
}

# Print a boolean for valid manifests; parsing errors must remain failures.
stack_discovery_package_script_presence() {
  python3 - "$1" "$2" <<'PY'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as stream:
        package = json.load(stream)
    if not isinstance(package, dict):
        raise ValueError("package must be an object")
    scripts = package.get("scripts", {})
    if not isinstance(scripts, dict):
        raise ValueError("scripts must be an object")
    name = sys.argv[2]
    if name in scripts and not isinstance(scripts[name], str):
        raise ValueError("script must be a string")
except (OSError, UnicodeError, ValueError):
    print("Invalid package script manifest.", file=sys.stderr)
    raise SystemExit(1)
print("true" if name in scripts else "false")
PY
}
