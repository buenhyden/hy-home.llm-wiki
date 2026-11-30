---
title: "Agent Handoff Contract"
version: "4.3.0"
type: "governance/prompt"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---

# Agent Handoff Contract

## Purpose

Let a receiver resume one bounded assignment from current Task evidence and
public working state. A handoff transfers context, never human authorization
or another provider's private session state.

## Scope

Applies across runtimes, sessions and worktree owners. The receiving action
remains subject to its canonical role and current approval. A packet bound to
another repository or worktree is re-derived there after reconciliation; it is
not accepted by ignoring an identity mismatch.

## Inputs

The Task's Authorization and Inputs section owns one fenced JSON object with a
`handoff_assignment` member. The external assignment file supplied to the
checker contains that member's value and must equal the current Task record.
The Task retains its existing Baseline Git revision evidence row; do not add a
second baseline ledger. Registry owns Task document shape.

| Assignment field | Required meaning |
| --- | --- |
| `goal`, `non_goals`, `success_criteria` | One concrete outcome, explicit exclusions and an observable completion condition. |
| `role`, `writer` | Canonical responsibility and the one named writer for this assignment. |
| `read_paths`, `write_paths`, `changed_paths` | Explicit repository-relative files; writes stay inside approval and changed files stay inside the write list. An empty write list is read-only. |
| `approval` | Current receipt with `reference`, ISO `date`, `action` and exact `scope`; the receipt does not authenticate the human instruction. |
| `verification` | Each observed `command`, integer `exit_code` and `revision` selector `BASE` or `HEAD`. A `HEAD` entry also requires `attested_current: true` from the sender. |
| `redaction` | `attested: true` and a named `attestor`, after checking the selected content is secret-free. Unknown classification blocks persistence. |
| `budget` | Optional historical compatibility metadata only. Remaining iterations and retry counts never gate currently authorized execution; no work deadline, reserve or attempt-budget reapproval is required. |
| `blockers`, `not_run` | Explicit lists, including empty ones. Each not-run check names `check`, `owner` and `resume_condition`. |
| `partial_result`, `next_action` | Work to preserve and the next authorized step, including what must not be replayed. |
| `local_assignments` | Supplied writer/path assignments used to detect a local overlapping writer; this is not a global lock. |
| `selected_facts` | Explicit list of admitted common-knowledge files, or an empty list making no fact claim. Their review and freshness follow Memory and Context. |

The checker derives repository/common-Git identity, worktree, branch, owning
Spec/Task IDs, baseline/current commits and Task, changed-path and selected-fact
hashes. The baseline must remain an ancestor of current HEAD. It freezes
verification selectors to the actual baseline or HEAD hash in the packet.
`BASE` describes historical baseline evidence; `HEAD` is reserved for evidence
actually observed on the current state. Sender attestation is required because
resolving a selector cannot prove that a historical command ran on those bytes.
Do not change an old result to `HEAD` to make an otherwise stale packet pass.

## Output Contract

Use `scripts/harness/validate-handoff.py` directly from the relevant worktree.
The sender creates a new packet only after its Task assignment is complete:

```bash
python3 scripts/harness/validate-handoff.py create --task <task-path> --assignment <assignment-json> --output _workspace/repo-support/dispatch/<packet>.json
```

The receiver first compares the receipt with the current human instruction,
including revocation or narrower scope, then attests that comparison:

```bash
python3 scripts/harness/validate-handoff.py accept --task <task-path> --assignment <assignment-json> --packet <packet-path> --confirm-authorization <current-approval-reference>
```

Exit `0` reports the checked structure plus the caller's attestations; it does
not grant approval or prove secret freedom. Exit `2` is incomplete and stops
resume. Before writing, the receiver records its role, next-action approval
classification, identity/hash comparison and any stale or unresolved field in
the owning Task. A read-only receiver returns this record to the Task owner.

Resume requires current Spec and Plan authorization, safe typed direct-parent
identity/path resolution, and actual in-progress work from the shared Task and
package execution consumers under the selected contract generation. For the
authority-only contract, both parents must be approved; re-review preserves
Task facts while stopping active execution and completion. A blocked item stops
the entire Task's handoff even if another item is in progress. Invalid execution
or evidence input is unavailable; an item's state grants no additional
permission. A read-only execution view does not create a saved parent summary
or refresh evidence merely because the packet is new.

Completed Tasks stop automatic resume. Reconcile their actual recorded evidence
and reachable commit history with the integrator; never reopen or replay work
because a packet still names it. A live-state mismatch requires a new projection
from the reconciled Task, not an edit to the old packet's hashes.

Packets are ignored convenience projections, not a second progress store.
`dispatch-subagent.sh` draft/dry-run output remains non-resumable until this
check has succeeded. `collect-context.sh` produces diagnostics only; it does
not establish Task assignment, baseline or permission to resume.

## References

Read the current Task and its authority paths, the receiving role,
[Approval Boundaries](../governance/approval-boundaries.md),
[Memory and Context](../governance/memory-and-context.md) and
[Data Handling](../governance/data-handling.md). Treat the sender's summary and
attestations as claims to verify. No provider memory or private conversation
store supplies missing fields.

## Failure Behavior

- Stop affected writes when identity, HEAD, Task assignment, approval scope or
  a changed-file/fact hash is stale. Preserve partial work and return the
  conflict to the integrator without overwriting another writer.
- Missing mandatory fields, failed verification and not-run checks remain
  explicit. A packet cannot turn incomplete acceptance into a pass.
- Refuse overlapping named local writers. The checker sees only assignments
  supplied to it; unlisted workers and remote machines require coordination.
- Refuse persistence or transfer without a sender redaction attestation. Never
  carry credentials, private provider stores, authentication state or sensitive
  logs; scanners and hashes do not establish absence of all secrets.
- A missing tool, unreadable source or technical IO failure preserves the
  failure and partial result. Retry only after the cause changes inside the
  current approved scope and actual resource/cancellation conditions; do not silently regenerate state.
- Refuse a selected fact that is expired, unreviewed, source-changed,
  invalidated or erased. External invalidation, claim truth and sensitivity
  still require owner review beyond the local record check.

## Related Documents

- [Prompt Contracts Index](./README.md)
- [Memory and Context](../governance/memory-and-context.md)
- [Spec-Driven SDLC](../skills/spec-driven-sdlc/SKILL.md)
- [Approval Boundaries](../governance/approval-boundaries.md)
- [Provider Support Matrix](../governance/provider-support.md)
- [Scoped Task Contract](./scoped-task.md)
