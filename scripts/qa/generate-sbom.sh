#!/usr/bin/env bash
# generate-sbom.sh
# Generates a Software Bill of Materials (SBOM) for the project.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null || (cd "$SCRIPT_DIR/../.." && pwd))"
# shellcheck source=../lib/stack-discovery.sh
source "$REPO_ROOT/scripts/lib/stack-discovery.sh"
OUTPUT_DIR="$REPO_ROOT/_workspace/repo-support/audit"
mkdir -p "$OUTPUT_DIR"

project_name() {
  local design_file="$REPO_ROOT/DESIGN.md"
  local value=""

  if [[ -f "$design_file" ]]; then
    value="$(
      awk '
        /^---[[:space:]]*$/ {
          if (frontmatter == 0) {
            frontmatter = 1
            next
          }
          exit
        }
        frontmatter == 1 && /^name:[[:space:]]*/ {
          sub(/^name:[[:space:]]*/, "", $0)
          sub(/[[:space:]]+#.*$/, "", $0)
          gsub(/^["'\''[:space:]]+|["'\''[:space:]]+$/, "", $0)
          print $0
          exit
        }
      ' "$design_file"
    )"
  fi

  if [[ -n "$value" && "$value" != "<string>" ]]; then
    printf '%s\n' "$value"
  else
    basename "$REPO_ROOT"
  fi
}

echo "=== Generating Software Bill of Materials (SBOM) ==="

mapfile -t MANIFESTS < <(stack_discovery_find_dependency_manifests "$REPO_ROOT")

if [[ "${#MANIFESTS[@]}" -gt 0 ]]; then
  if command -v syft >/dev/null 2>&1; then
    syft "$REPO_ROOT" -o cyclonedx-json="$OUTPUT_DIR/sbom.json"
    echo "✅ SBOM generated with Syft at: $OUTPUT_DIR/sbom.json"
    exit 0
  fi

  echo "❌ Active dependency manifests were found, but no supported SBOM generator is installed."
  echo "   Install syft or run an approved CycloneDX generator before treating SBOM output as evidence."
  printf '   - %s\n' "${MANIFESTS[@]#"$REPO_ROOT"/}"
  exit 1
fi

# Stack-neutral base template output. This file is an absence-of-components
# report, not supply-chain evidence for a derived implementation stack.
PROJECT_NAME="$(project_name)"
PROJECT_NAME_JSON="$(python3 -c 'import json, sys; print(json.dumps(sys.argv[1]))' "$PROJECT_NAME")"
cat <<EOF > "$OUTPUT_DIR/sbom.json"
{
  "bomFormat": "CycloneDX",
  "specVersion": "1.4",
  "metadata": {
    "timestamp": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")",
    "component": {
      "name": $PROJECT_NAME_JSON,
      "version": "1.0.0",
      "type": "framework"
    }
  },
  "properties": [
    {
      "name": "workspace:stack-state",
      "value": "no active dependency manifests"
    }
  ],
  "components": []
}
EOF

echo "✅ Stack-neutral SBOM absence report generated at: $OUTPUT_DIR/sbom.json"
exit 0
