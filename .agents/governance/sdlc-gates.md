---
title: "SDLC Gates"
version: "5.1.0"
type: "governance/control"
status: "active"
owner: "Governance Architect"
updated: "2026-10-07"
---

# SDLC Gates

## Purpose

Define only the transitions that move work along the canonical SDLC spine.

## Control

| Gate | Transition | Entry criteria | Exit evidence |
| --- | --- | --- | --- |
| Scope | Requirements → Architecture | current approved requirements and unresolved architectural concerns identified | reviewed Architecture Description and accepted required ADRs |
| Authorization | Architecture → Spec Package | current upstream authority, bounded scope, owner, risk, rollback, verification design, and protected-action approval when required | approved Spec and Plan with executable Tasks |
| Integration | Spec Package → Operations or closure | accepted Tasks, independent review disposition, and applicable final-input verification evidence | integrated behavior, triggered Operations records, promoted durable authority, and evidence-derived package completion |

Governance maintenance may use the Authorization Gate from explicit user
approval and current Stage 00/99 authority when product requirements and
architecture are not being changed.

The reserved vocabulary is:

- `gate`: one transition in the table above;
- `approval requirement`: a human decision before a protected action;
- `entry criteria` / `exit criteria`: conditions for a work unit;
- `check`: one executable verification;
- `validation profile`: a named collection of checks;
- `workflow job` / `workflow step`: CI units; and
- `threshold`: a numeric acceptance boundary.

## Enforcement

The current Spec Package and Registry-selected profiles provide authority
transitions. The shared package execution view supplies Task-owned execution
and completion evidence under Documentation Protocol. New authority-only
Spec/Plan statuses never encode execution progress; completion leaves approved
parents approved. Re-review preserves Task facts and stops active execution
and completion until both parents are approved. Historical packages keep their
selected contract generation. Validators report missing or inconsistent
evidence; they do not create lifecycle stages, approvals or document authorities.

Executable composition owns checks and validation profiles. Transition
authority remains limited to the three entries in the Control table. A
validator or aggregate may report transition evidence, but it must not create
another lifecycle transition from an executable check, profile, workflow job,
or threshold. Invocation contexts, changed-profile selection and full-profile
fallback follow [Quality Standards](./quality-standards.md). A package execution
query does not supply a reusable PASS verdict for another validation invocation.

## Evidence

Record the upstream authority and intended acceptance in the Spec. Record the
actual approving instruction when required, accountable owner, verification
result, review disposition, residual risk and next owner in the owning Task.
The existing Plan Promotion receipt identifies each durable contract's current
owner. Tables, hashes and passing checks establish no human consent.

## Exceptions

An exception may defer a named check only when
[Approval Boundaries](./approval-boundaries.md) allows it and records an owner,
compensating control, expiry, and return condition. It cannot approve missing
requirements, expose a secret, or bypass a protected branch.

## Verification

Resolve documents through the Stage 99 Registry and verify applicable current
links and status transitions. Before integration or final handoff, apply
[Quality Standards](./quality-standards.md) and [Postflight](./postflight.md)
to final-input evidence and independent review; refresh affected checks and
select broader verification when impact cannot be established.

## Related Documents

- [SDLC](./sdlc.md)
- [Approval Boundaries](./approval-boundaries.md)
- Spec Packages (`docs/03.specs/README.md`)
- Document Registry (`docs/99.templates/registry.json`)
