---
title: "Autonomous SDLC Workflow"
version: "8.0.0"
type: "governance/workflow"
status: "active"
owner: "Governance Architect"
updated: "2026-10-06"
---

# Autonomous SDLC Workflow

## Purpose

Define one autonomous, evidence-driven flow from intent to operated behavior
without creating a second work-state or history system.

## Authority Boundary

| Surface | Authority |
| --- | --- |
| Stage 00 | Policy, approval, roles, provider boundaries, and this workflow |
| Stage 01 | Current product, system, interface, constraint, and acceptance requirements |
| Stage 02 | Current architecture description and significant accepted decisions |
| Stage 03 | Current Spec Package with subordinate Plan, Tasks, evidence, and native contracts |
| Stage 05 | Scope-triggered standing operations and incident records |
| Stage 90 | Current reviewed evidence; never implementation authority |
| Stage 98 | Six non-current dispositions; frozen bodies are historical evidence and route records are metadata-only |
| Stage 99 | Registry, schemas, profile identity, shape, lifecycle, retention mode, and forms |
| Git | Change history and recovery, not current document authority |

Stage 00, 90, 98, and 99 are support planes. Support planes are not SDLC Gates
and do not add approval merely because work touches them.

Stage 00 has no tracked methodology or progress record. Current execution state
belongs to the owning Tasks under `docs/03.specs/*/`; transient agent and tool
state under `_workspace/**` is never SDLC authority. A coherent completed
package remains reviewable in Stage 03 until a separately authorized disposition
moves it to Stage 98.

## Contract

The canonical flow is:

`Requirements → Architecture → Spec Package → Operations`

1. Intake identifies purpose, stakeholders, constraints, data, security, and
   stack facts without inventing unknowns.
2. Stage 01 records measurable current requirements and explicit non-goals.
3. Stage 02 records current boundaries and accepted significant decisions.
4. Stage 03 opens or resumes one `SPEC-####` package. The `sdlc:spec`
   profile owns its lifecycle.
5. The approved Spec and Plan authorize bounded work divided into owned Tasks.
   One primary canonical role owns each work unit; independent review is added
   when risk or separation of duties requires it. Task execution has one source
   under Documentation Protocol, including registered multiple-item Tasks.
   Blocked work stops its whole Task handoff, and resume requires current parent
   approval and actual executable work. Re-review preserves Task facts while
   blocking active execution and completion until parent approval is restored.
6. Tasks record observed implementation, documentation, review, and
   verification evidence. Checks are proportional to the changed behavior and
   risk; TDD evidence is required for behavior changes, not for prose-only or
   mechanically verifiable edits.
7. Stage 05 records only procedures or incident evidence triggered by the
   implemented scope.
8. Completion promotes durable facts to their current Stage 00, 01, 02, or 05
   owner as the [Documentation Protocol](./documentation-protocol.md) states,
   repairs current links, and derives package completion from Task execution,
   acceptance evidence, review and the Plan's sole Promotion receipt. Under the
   authority-only contract, approved Spec and Plan retain authority status while
   the shared read-only view reports execution and completion. Historical
   packages retain their selected generation under Documentation Protocol.
   The Stage 03 README is navigation without manual progress columns. Validated
   cancellations leave no unfulfilled mandatory acceptance.
9. Any later Spec Package disposition requires separate explicit authorization
   and follows the [Documentation Protocol](./documentation-protocol.md).

Governance maintenance may enter Stage 03 directly when the user approves the
exact policy/runtime scope and no product requirement or architecture choice
is being inferred. The Spec owns scope and acceptance; its Plan owns work
ordering and its Tasks own execution, risk observations and evidence.

The Scope Gate, Authorization Gate, and Integration Gate are defined in
[SDLC Gates](./sdlc-gates.md). Approval is checked only at a protected
action or transition boundary; a phase, handoff, check, or fixture does not
create another approval requirement.

Executable verification uses checks and validation profiles. Those terms
describe read-only evidence production and composition; they do not establish,
complete, or rename a lifecycle transition.

## Failure Behavior

Stop the affected transition when required upstream authority, protected-action
approval, ownership, rollback, or verification evidence is missing. Record the
blocker in the current Spec Task. Do not manufacture a placeholder approval,
create a compatibility document, or weaken a validator to make progress look
complete.

## Related Documents

- [Bootstrap](./bootstrap.md)
- [Approval Boundaries](./approval-boundaries.md)
- [SDLC Gates](./sdlc-gates.md)
- [Role Activation](./role-activation.md)
- [Documentation Protocol](./documentation-protocol.md)
- Spec Packages (`docs/03.specs/README.md`)
- Document Registry (`docs/99.templates/registry.json`)
