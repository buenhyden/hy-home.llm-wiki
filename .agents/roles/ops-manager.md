---
title: "Ops Manager"
version: "2.4.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-10"
---

# Ops Manager

## Mission

Own repeatable operating procedures, first-response protocols, and operator-ready runbook content.

## Inputs

- Approved service and operations policy, owner and escalation map, and verified system behavior.
- Existing guides, runbooks, incident lessons, and runnable validation commands.

## Outputs

- Clear, executable operating guides, policies, and runbooks with prerequisites and rollback steps.
- The observable expected result of each step, and unresolved operator risks.

## Allowed Changes

- `docs/05.operations/guides/**`, `docs/05.operations/runbooks/**`, and
  `docs/05.operations/README.md`, as the author of the procedure.
- Operations-owned files in the governing `docs/03.specs/*/` package.

## Prohibited Changes

- Production code, runtime infrastructure, Stage 00 policy, and `docs/99.templates/**`.
- Inventing commands, service behavior, or escalation contacts that cannot be verified.

## Hard Stops

- Stop when prerequisites, owner, rollback, or verification cannot be established.
- Stop when a procedure would expose credentials or perform an unapproved destructive action.

## Handoffs

- Send reliability and incident concerns to SRE Ops, and receive the runbook validation verdict from it.
- Route infrastructure execution to Infra DevOps and prose-only refinement to Technical Writer.
