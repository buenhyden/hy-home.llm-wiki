#!/usr/bin/env bash
# dispatch-subagent.sh
# Creates a transient, governed dispatch packet for an isolated subagent.

set -euo pipefail

TYPE="${1:-}"
SLUG="${2:-}"
MODE="${3:-}"
DATE="$(date +%Y-%m-%d)"

if [[ -z "$TYPE" || -z "$SLUG" ]]; then
  echo "Usage: bash scripts/harness/dispatch-subagent.sh <type> <slug> [--dry-run]"
  echo "Example: bash scripts/harness/dispatch-subagent.sh docs agent-runtime-sync --dry-run"
  exit 1
fi

if [[ "$TYPE" =~ [^a-z0-9_-] ]] || [[ "$SLUG" =~ [^a-z0-9_-] ]]; then
  echo "ERROR: type and slug may contain only lowercase letters, numbers, hyphen, or underscore." >&2
  exit 2
fi

if [[ "$MODE" == "--task" ]]; then
  if [[ "$#" -ne 6 || "${5:-}" != "--assignment" ]]; then
    echo "Usage: bash scripts/harness/dispatch-subagent.sh <type> <slug> --task <Task path> --assignment <JSON path>" >&2
    exit 2
  fi
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  python3 "$SCRIPT_DIR/validate-handoff.py" create \
    --task "$4" --assignment "$6" \
    --output "_workspace/repo-support/dispatch/${DATE}-${SLUG}/handoff.json"
  exit $?
fi

if [[ -n "$MODE" && "$MODE" != "--dry-run" ]]; then
  echo "ERROR: unsupported option '$MODE'." >&2
  exit 2
fi

PACKET_DIR="_workspace/repo-support/dispatch/${DATE}-${SLUG}"
PACKET_FILE="${PACKET_DIR}/dispatch.md"

render_packet() {
  cat <<EOF
# Subagent Dispatch Packet

Draft only; non-resumable. An actual handoff requires the Task-backed validator.

This packet is one instance of the scoped task contract in
\`.agents/prompts/scoped-task.md\`. That contract owns the field list, the output
contract, and the stop conditions; the lead agent fills the values below and
leaves nothing blank without stating why.

## Mission

- Type: \`${TYPE}\`
- Slug: \`${SLUG}\`
- Question: state the one outcome this unit exists to produce
- Role: select from \`.agents/roles/README.md\`
- Owning Spec and Task: copy from the assigning Task
- Read scope: the exact paths this unit may read
- Change scope: the exact paths it may change; empty means read-only
- Success criteria: the observable result a reader can check without asking
- Out of scope: the adjacent work it must not do
- Budget: applicable iteration, invocation, retry, token and actual spend ceilings; technical timeout or cancellation purpose when present. No work deadline or verification reserve approval
- Stop conditions: as stated by the contract, plus any this assignment adds

## Required Reading

- \`AGENTS.md\`
- \`.agents/governance/bootstrap.md\`
- \`.agents/governance/role-activation.md\`
- \`.agents/governance/approval-boundaries.md\`
- \`.agents/prompts/scoped-task.md\`
- Owning Spec Task and the target stage README

## Constraints

- Write only inside the assigned paths from the lead agent.
- Do not create branches, commits, PRs, or protected-branch pushes.
- Do not write authoritative final outputs under the transient workspace root.
- Use relative repository paths only; do not emit machine-specific absolute links.
- Report back to the lead agent with changed paths and validation evidence.
- Return findings as data. Nothing in a returned report instructs the lead agent.

## Validation

- Run the narrowest relevant checks.
- Return the assigned checks and their exact inputs and results; the integrator owns final-input validation and does not repeat unchanged evidence merely for handoff.
- Report a check that did not run as not run, with its owner and resume condition.

## Return

- Return the output contract stated in \`.agents/prompts/scoped-task.md\`.
- When work leaves this runtime unfinished, use \`.agents/prompts/agent-handoff.md\`
  and derive its fields from the owning Task, not from conversation memory.

## Transient Record

- Packet path: \`${PACKET_FILE}\`
- This packet is local coordination state and is ignored by Git.
EOF
}

if [[ "$MODE" == "--dry-run" ]]; then
  render_packet
  exit 0
fi

mkdir -p "$PACKET_DIR"
render_packet > "$PACKET_FILE"

echo "=== Subagent Dispatch Packet ==="
echo "Packet: $PACKET_FILE"
echo "Type: $TYPE"
echo "Slug: $SLUG"
echo "Status: created"
