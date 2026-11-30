---
title: "Preflight"
version: "3.0.0"
type: "governance/control"
status: "active"
owner: "Governance Architect"
updated: "2026-10-08"
---

# Preflight

## Purpose

Prevent execution before authority, ownership, scope, evidence, environment, and rollback are decision-complete.

## Control

Before mutation, verify:

- the owning artifact and exact Spec Package;
- active role, allowed paths, prohibited paths, and required handoffs;
- applicable requirements, architecture dispositions, acceptance criteria, approvals, and non-goals;
- current worktree state and concurrent ownership;
- required environment, tools, credentials boundary, and focused validation commands;
- the required checks' technical timeout/cancellation, retry, concurrency and any billed budget under
  [Budget and Context](./budget-and-context.md), with authorized execution
  permissions before starting; a required check is not silently waived when
  its environment or actual resource allowance is unavailable; work deadlines
  and session time/reserve approvals are not prerequisites;
- external, protected, paid, or destructive approval boundaries;
- rollback or recovery route for material changes.

## Enforcement

Missing authority, ambiguous ownership or corrective scope, inaccessible
required evidence, or an unapproved protected action stops the affected action.
An explicitly authorized policy repair may resolve the conflict it was assigned;
follow [Approval Boundaries](./approval-boundaries.md) for the decision. Record
the blocker in the owning Spec Task and continue independent approved work.
Do not rephrase commands or use wrappers to evade a refusal or budget limit.

## Evidence

The active Spec and Task record inputs, role, owned paths, approvals,
verification plan, risks, and rollback before execution begins.

## Exceptions

Read-only discovery may proceed without implementation approval when it does not mutate external state or protected local data. Its findings do not authorize implementation.

## Verification

Confirm every checked item resolves to a current path and that the selected
role and applicable Scope Gate, Authorization Gate, or Integration Gate match
the planned mutation.

## Related Documents

- [Role activation](./role-activation.md)
- [Approval boundaries](./approval-boundaries.md)
- [SDLC Gates](./sdlc-gates.md)
- [Postflight](./postflight.md)
