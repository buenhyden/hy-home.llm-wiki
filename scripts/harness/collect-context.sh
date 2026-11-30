#!/usr/bin/env bash
# collect-context.sh
# Gathers deep diagnostic data (Logs, System, Network) for failure analysis.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REDACTOR="$SCRIPT_DIR/../qa/redact-diagnostics.py"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
DIAG_DIR="_workspace/diagnostics/ci/$TIMESTAMP"
mkdir -p "$DIAG_DIR"
REDACTION_TEMPS=()

# shellcheck disable=SC2317,SC2329  # Invoked by the EXIT trap below; the code
# for this check differs between shellcheck versions.
cleanup_redaction_temps() {
  local temp
  for temp in "${REDACTION_TEMPS[@]}"; do
    rm -f "$temp"
  done
}

trap cleanup_redaction_temps EXIT
trap 'exit 1' HUP INT TERM

write_redacted() {
  local file="$1"
  local tmp
  tmp="${file}.redacted"
  REDACTION_TEMPS+=("$tmp")
  if python3 "$REDACTOR" > "$tmp"; then
    if mv "$tmp" "$file"; then
      return 0
    fi
  fi
  rm -f "$tmp"
  return 1
}

echo "=== Collecting Deep Diagnostic Context ==="

# 1. Logs
echo "[ Context 1 ] Tail of recent logs..."
if [[ -d "logs" ]]; then
  {
    find logs -maxdepth 2 -type f -name "*.log" -print0 \
      | xargs -0 -r tail -n 100 2>/dev/null || true
  } | write_redacted "$DIAG_DIR/app_logs.txt"
fi
if [[ -f "docker-compose.yml" ]] && command -v docker-compose >/dev/null 2>&1; then
  { docker-compose logs --tail=100 2>/dev/null || true; } \
    | write_redacted "$DIAG_DIR/docker_logs.txt"
fi

# 2. System Metrics (CPU/Mem)
echo "[ Context 2 ] System snapshot (top)..."
top -b -n 1 | write_redacted "$DIAG_DIR/system_top.txt"

# 3. Network Status
echo "[ Context 3 ] Network snapshot (netstat)..."
if command -v netstat &> /dev/null; then
  { netstat -tulpn 2>/dev/null || true; } \
    | write_redacted "$DIAG_DIR/network_ports.txt"
else
  { lsof -i -P -n 2>/dev/null || true; } \
    | write_redacted "$DIAG_DIR/network_ports.txt"
fi

# 4. Git State
echo "[ Context 4 ] Git state..."
git log -n 5 --oneline | write_redacted "$DIAG_DIR/git_history.txt"
git diff | write_redacted "$DIAG_DIR/uncommitted_changes.diff"

# 5. Diagnostic Git snapshot. This does not establish the base commit, Task,
# approval, path hashes, or authority required by .agents/prompts/agent-handoff.md.
echo "[ Context 5 ] Diagnostic Git snapshot..."
{
  echo "diagnostic-only: not a resumable handoff"
  echo "contract: .agents/prompts/agent-handoff.md"
  echo "branch: $(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo unknown)"
  echo "head: $(git rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "upstream: $(git rev-parse --abbrev-ref '@{upstream}' 2>/dev/null || echo none)"
  echo "change-surface:"
  git status --porcelain=v1 -uall 2>/dev/null || true
  echo "note: compare a Task-backed packet with current human instruction before resume."
} | write_redacted "$DIAG_DIR/handoff_identity.txt"

echo ""
echo "✅ Diagnostic bundle created at: $DIAG_DIR"
echo "   Review classification and redaction before any separately authorized sharing."
echo "   Pattern redaction does not prove this diagnostic bundle is secret-free."
exit 0
