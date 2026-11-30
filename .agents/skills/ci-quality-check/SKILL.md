---
name: "ci-quality-check"
description: "Diagnose workspace quality failures and specify the owning check change without creating a second workflow or hook inventory. Use when a CI failure must be traced to its contract or a proposed check needs reproducible evidence; executable changes go to Platform Engineer and workflow changes to Infra DevOps."
metadata:
  title: "CI Quality Check"
  version: "4.2.0"
  type: "governance/skill"
  status: "active"
  owner: "QA Inspector"
  updated: "2026-10-07"
---

# CI Quality Check

## Purpose

Diagnose quality failures and return an owned repair with reproducible
evidence. Shared executable checks belong to Platform Engineer, workflow wiring
to Infra DevOps, and independent regression tests to QA Inspector.

## Preconditions

- Each claim carried out of this Skill names the file it was read from.
  [CI/CD Workflow](../../governance/ci-cd-workflow.md) owns the delivery rules,
  [GitHub Repository Governance](../../governance/github-repository-governance.md)
  owns what may block a merge, and
  [Quality Standards](../../governance/quality-standards.md) owns the
  thresholds. A claim with no file behind it is an opinion.
- The present workflow, hook, and check inventory is read from its own sources:
  `.github/workflows/**`, `.github/checks/**`, `.pre-commit-config.yaml`, and
  the validation profiles under `scripts/validation/**`. This Skill never
  restates that inventory.
- The input names the failed job/member, revision, command/output and available
  resource and cancellation conditions. No work deadline, reserve or mandatory
  attempt budget applies. A change to a check is a separately owned mutation under
  [Approval Boundaries](../../governance/approval-boundaries.md).

## Procedure

1. Read the current inventory from its owners before forming any conclusion.
   Enumerate the workflows, their jobs, the configured hooks, and the validation
   profile membership directly from the files above.
2. Resolve the claim under review to its owning contract. Merge-blocking status
   is owned by GitHub Repository Governance; check composition is owned by the
   validation profiles; thresholds are owned by Quality Standards.
3. For a diagnosis, reproduce the failure with the narrowest local command the
   failing job runs, then widen only if the narrow command passes. Verification
   below names how to obtain that command from the profile registry rather than
   from memory.
4. For a new or defective check, return the rule, failing fixture, expected
   result and affected profile to Platform Engineer. Hand workflow permission,
   timeout and branch-filter changes to Infra DevOps, and independent tests to
   QA Inspector. Each owner changes its own paths under the approved Task;
   this diagnosis never grants the caller those write permissions.
5. Preserve the template's language neutrality. A stack check is not applicable
   only when current stack discovery proves the stack absent; missing required
   tooling on an active stack is incomplete, not a successful skip.
6. Read [Git Workflow](../../governance/git-workflow.md) for the current phase's
   required route and compare it with the actual hook in `.pre-commit-config.yaml`.
   Resolve selected checks from the current profile registry, then execute the
   applicable route. The commit hook currently uses
   `python3 scripts/validation/cli.py --profile changed --base HEAD --stage commit`;
   manual `fast` remains available under its declared profile purpose.
   Local invocations consume no prior result. For final-input review, apply
   Quality Standards' evidence-retention rule to actual completed observations;
   a launcher or discovered test list alone proves neither toolchain nor
   completed execution.
7. For hosted claims, apply CI/CD Workflow's PR, integrated push, release and
   schedule boundaries. Read actual run/job/producer-step evidence; missing
   equivalence keeps the complete selected profile. A main identity tag is not
   a successful QA or release result.
8. When consolidation is proposed, trace live callers under CI/CD Workflow's
   retirement rule and apply Quality Standards' necessity and retirement
   criteria to tests, production scanners and their callers.
   Compare actual job, event, trust boundary, action inputs and environment;
   normalized command or setup text alone cannot establish redundancy.
   Record the current requirement or consumer, applicable inputs, distinct
   assurance and keep/change/delete evidence before handing a removal to its
   owner. For a discontinued requirement, record the authorized disposition
   instead of inventing a replacement check. Do not delete a rare operation
   merely to shorten CI.
9. Record the audited claim, its owning contract, actual execution outcome and
   producer inputs in the owning Spec Task, with unavailable checks and limits.
   Identify verified hosted reuse explicitly if its owning contract permits it.

## Verification

"The narrowest affected check" is a route, not an instruction. A caller who
already knows which command that is does not need this Skill, so finding it is
the first step rather than an assumed input. Ask the profile registry what the
member actually runs:

```bash
python3 .agents/skills/ci-quality-check/scripts/profile-member-command.py <member>
```

`--list` names the members the registry declares, for when the failing
job's member is not obvious from the job name. The script is owned by this
Skill and used by nothing else, so it sits in this package rather than in the
shared script tree.

A member with `argv` prints a command you run directly, and that run is the
narrow check. A member with an adapter has no standalone command, so the
smallest honest run is the smallest profile containing it; say which, rather
than reporting a narrow result you did not get.

When the change added or moved a check, two more commands settle whether it is
actually registered rather than merely written:

| Question | Command |
| --- | --- |
| Is the new script registered and within its size limit? | `python3 scripts/validation/workspace.py script-inventory` |
| Do the profile and workflow declarations still agree? | `python3 scripts/validation/runtime.py contracts` |

Follow [Git Workflow](../../governance/git-workflow.md) for phase ownership.
Read the phase's current command, the actual hook entry where applicable, and
the profile registry's current membership before executing it; a remembered
profile name does not establish the required phase scope.
The integrator assesses applicable final-input evidence and independent review;
a delegated diagnosis supplies its focused observations. Apply Quality
Standards to retain valid unchanged-input leaf evidence and refresh affected
checks, including dependencies on index, history and refs. Unknown impact
selects the broader applicable scope; `bash scripts/ws.sh validate` remains the
direct complete current-surface route when needed. A final handoff or Task
receipt alone does not request another aggregate. Use Git Workflow's explicit
authoring regression route when required. Resolve prerequisites from selected
leaves rather than requiring every regression tool for a document check. No
retained local result substitutes for required generated-release, publication
candidate or hosted execution. An aggregate does not replace proof that the
diagnosed check actually executed and detected its intended failure.

The stack-absent question is the one most often handed to judgement when a
command already answers it. This template declares no stack, so the aggregate
runs on a stack-absent checkout by construction: read its stack lines,
which report each language check as not required rather than failed. A new
check that fails here has not skipped cleanly, whatever it does on a checkout
that has a stack.

Two questions do stay with the reader, because no command answers them: that
every claim carried into the Task names the file it was read from, and that no
merge-blocking claim exceeds GitHub Repository Governance. The second is the
one worth re-reading, since local files cannot prove server-side enforcement.

## Failure Behavior

- STOP before asserting that a check blocks merge; local files do not prove
  server-side enforcement. Record the claim as intended rather than active
  unless hosted evidence is available.
- Return a workflow missing required `permissions`, `timeout-minutes` or branch
  filters to Infra DevOps with the violated CI/CD contract.
- STOP when a stack-specific check fails instead of skipping on a stack-absent
  checkout.
- STOP when a proposed change would make the read-only validation route mutate
  documents or work state.
- Reject malformed or incomplete reuse proof. Run the owning check or report
  the required evidence incomplete; never convert a skipped producer or an
  unavailable hosted run into a pass.
- Record an unavailable or skipped check as unavailable or skipped. It is not a
  pass. On timeout retain the command, elapsed limit and partial output; do not
  claim an unperformed check passed. Resolve the selected prerequisite or
  purpose-reviewed technical IO limit under current authorization, then retry
  the affected command after its named cause changes. No work or attempt
  budget reapproval is required.

## Related Documents

- [CI/CD Workflow](../../governance/ci-cd-workflow.md)
- [GitHub Repository Governance](../../governance/github-repository-governance.md)
- [Quality Standards](../../governance/quality-standards.md)
- [Approval Boundaries](../../governance/approval-boundaries.md)
- [QA Inspector](../../roles/qa-inspector.md)
- [Platform Engineer](../../roles/platform-engineer.md)
- [Infra DevOps](../../roles/infra-devops.md)
