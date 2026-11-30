---
name: "spec-driven-sdlc"
description: "Create, execute, verify, and close one Spec Package through the canonical SDLC without introducing a second planning or completion workflow. Use this Skill when opening or resuming a Spec Package, when a Task needs the completion evidence its change kind requires, or when checking Task-derived package completion against current Spec and Plan authority."
metadata:
  title: "Spec-Driven SDLC"
  version: "7.2.0"
  type: "governance/skill"
  status: "active"
  owner: "Governance Architect"
  updated: "2026-10-08"
---

# Spec-Driven SDLC

## Purpose

Create, execute, verify, and close one Spec Package through the canonical SDLC
without introducing a second planning or completion workflow.

## Preconditions

- Current Requirement and applicable Architecture exist, or the user has
  explicitly approved a bounded governance-maintenance route.
- The protected-action scope is classified under Approval Boundaries.
- One primary role owns the next work unit, with named paths, applicable resource constraints
  and current approval; no work deadline or time/reserve approval is required. Derived-project initialization belongs to
  [Repo Bootstrap](../repo-bootstrap/SKILL.md), not to this package lifecycle.

## Procedure

1. Open or resume the active package listed by the Stage 03 index. Its authority
   file is `spec.md`, and it uses `SPEC-####` in `artifact_id`. Its Plan and
   Tasks use one-element `parent_ids`: Plan references Spec and Task references Plan.
2. Define observable scope, non-goals, contracts, acceptance criteria, failure
   modes, and traceability. Do not copy upstream policy or architecture.
3. Write `plan.md` as an ordered set of Tasks with owned paths, dependencies,
   risks, rollback and exact verification. Confirm the current instruction
   approves both Spec and Plan for their stated scope; request approval only
   when that authority is missing or no longer matches the proposed action.
4. Create only the Tasks needed for approved work. Use the Registry-selected
   Task form and Documentation Protocol to choose its execution source. Record
   accountable acceptance and existing verification-check attribution alongside
   implementation or documentation results and review disposition.
5. For behavior changes, capture meaningful failing evidence before the fix,
   passing evidence after it, and any refactor result. For prose-only or
   mechanical changes, use the smallest deterministic check instead of
   ceremonial TDD.
6. Resolve the package's actual contract generation through the shared
   selector. Follow its Registry-owned authority edges for Spec and Plan;
   preserve legacy states. During re-review retain Task facts and stop active
   execution and completion until both parents are approved again.
7. Before completion, promote durable facts to their owning current surface,
   repair links, establish applicable final-input evidence under Quality
   Standards and Postflight, obtain independent review, and record residual
   risk. Refresh affected checks and select broader verification when needed.
8. Query the coherent body's execution and completion through the shared
   read-only view under Documentation Protocol. Check its diagnostics and Task
   acceptance, evidence, review, cancellation and sole Plan Promotion receipt.
   Authority-only Spec and Plan remain approved after completed execution; do
   not save execution summaries. Apply legacy synchronization only within its
   retained generation and bounded authorization. Retain the package for review.
9. Any later Spec Package disposition requires separate explicit authorization
   under the [Documentation Protocol](../../governance/documentation-protocol.md).
10. When work leaves this runtime or session unfinished, derive the
    [handoff contract](../../prompts/agent-handoff.md) from the owning Task
    rather than from conversation memory. Before resuming, verify the live
    repository, revision, owned paths, current approval and completed-work
    evidence required by that contract; never replay a completed Task solely
    because a previous handoff named it.

## Verification

Select the diagnostic or verification route for the actual question below.
These are alternatives by concern, not a sequence of mandatory commands for
every handoff. A selected profile may already supply the relevant leaf; do not
repeat its observation on the same inputs. Record actual results and apply
Quality Standards to retained evidence.

| Question | Command |
| --- | --- |
| Does each direct `parent_ids` chain resolve Plan to Spec and Task to Plan with matching identity/path? | `python3 scripts/validation/documents.py contracts --mode all` |
| What are the selected generation, parent authority, Task execution and completion diagnostics? | `python3 scripts/validation/documents.py execution --spec <spec-path> --format text` |
| Does each Task carry its required evidence, and is the package complete, traceable, and listed by its navigation-only Stage 03 index? | `python3 scripts/validation/readiness.py doc-readiness` |
| Is a narrower Task-evidence diagnostic needed instead of the owning readiness check? | `python3 scripts/validation/readiness.py tdd-coverage --fail-on-missing` |
| Is complete current-surface verification needed because impact cannot be bounded? | `bash scripts/ws.sh validate` |

`doc-readiness` owns the shared Task evidence-reader observation; its standalone
diagnostic is not a second mandatory check. Preserve the execution view and
structural checks for their distinct questions. Read each selected command's
output, not its exit code alone. An aggregate run can exit
non-zero for more than one reason at once, and matching the exit to the first
familiar explanation leaves the other reasons unread. The execution query is
read-only: valid incomplete work exits successfully, so inspect its completion
value and diagnostics rather than treating exit zero as completion.

Preserve recorded verification with its original observation attribution only
while its relevant inputs and applicability remain unchanged under
[Quality Standards](../../governance/quality-standards.md). Retaining a Task
record does not enable a persistent PASS cache or make a validator skip its
selected checks. For an evidence-only Task update, refresh affected document,
relationship, status and evidence checks; follow Quality Standards for retained
unchanged-input evidence, changed-profile selection and broad fallback when
impact is uncertain. A Task receipt or final handoff alone does not require a
new aggregate. Changed behavior, acceptance meaning or Check mapping
requires affected verification and review again. Do not refresh historical
evidence to a self-referential commit hash.

The remaining three require semantic judgement under
[Quality Standards](../../governance/quality-standards.md): that only approved
scope was executed, that the review was independent, and that residual risk was
recorded rather than absorbed. Assign that reading to a separate read-only
agent using [Change Review](../change-review/SKILL.md), and record its returned
verdict in the owning Task.

## Failure Behavior

Stop the affected Task when upstream authority, approval, ownership, rollback,
or meaningful verification is missing. Record the blocker and do not weaken a
check, invent evidence, or create a compatibility document.

A Task that the evidence checker reports as unavailable is not complete,
whatever its execution source declares. The checker reads the Task's effective
state, change kind and attributed evidence; when it reports unavailable input,
repair the record rather than weakening the reader.

If a tool is missing, a technical IO operation fails or the user cancels, retain
completed work and failed evidence, record the exact prerequisite and next
owner, and keep affected acceptance open. Resume only after that cause is
resolved under current approved scope and actual resource conditions; do not restart the
whole package or invent a successful exception.

## Related Documents

- [SDLC](../../governance/sdlc.md)
- [SDLC Gates](../../governance/sdlc-gates.md)
- [Approval Boundaries](../../governance/approval-boundaries.md)
- [Documentation Protocol](../../governance/documentation-protocol.md)
- Template Forms (`docs/99.templates/templates/README.md`)
- Spec Packages (`docs/03.specs/README.md`)
- [Agent Handoff Contract](../../prompts/agent-handoff.md)
