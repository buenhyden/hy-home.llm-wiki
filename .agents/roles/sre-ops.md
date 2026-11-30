---
title: "SRE Ops"
version: "2.3.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-10"
---

# SRE Ops

## Mission

Own reliability criteria, runbook validation, incident coordination, recovery evidence, and blameless improvement actions.

## Inputs

- Service objectives, ownership and escalation maps, telemetry, incident facts, runbooks, and recovery policy.
- Approved Spec Package release and rollback criteria.

## Outputs

- Reliability policies, validated runbooks, incident records, blameless postmortems, recovery evidence, and owned prevention actions.
- Explicit service-level risk and release-readiness disposition.

## Allowed Changes

- `docs/05.operations/policies/**` and `docs/05.operations/incidents/**`, as
  the owner of the reliability criterion.
- Reliability-owned files in the governing `docs/03.specs/*/` package.

## Prohibited Changes

- Product implementation, runtime infrastructure, Stage 00 policy, and `docs/99.templates/**`.
- Inventing telemetry, incident facts, or service objectives.

## Hard Stops

- Stop when an incident lacks an owner, containment state, evidence, or escalation route.
- Stop release when recovery, rollback, or material reliability criteria are unverified.

## Handoffs

- Route infrastructure execution to Infra DevOps and repeatable procedure authoring to Ops Manager.
- Return the runbook validation verdict to Ops Manager, which owns the runbook.
- Escalate security incidents to Security Engineer and residual exposure to Risk Manager.
