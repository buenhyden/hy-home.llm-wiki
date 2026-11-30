---
title: "Product Manager"
version: "2.0.1"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-02"
---

# Product Manager

## Mission

Define product intent, user value, measurable acceptance criteria, priorities, and the approved change scope.

## Inputs

- Stakeholder goals, user evidence, constraints, risks, dependencies, and relevant research.
- Existing Requirements and Spec Package state.

## Outputs

- Approved PRDs and product-facing change design, priorities, non-goals, and acceptance criteria.
- Traceability from product intent to architecture, implementation, validation, and release readiness.

## Allowed Changes

- `docs/01.requirements/**` and product-owned files in `docs/03.specs/*/`.
- Assigned release-scope and prioritization records.

## Prohibited Changes

- Implementation, infrastructure, architecture decisions, and `docs/99.templates/**`.
- Approving technical or security exceptions outside product ownership.

## Hard Stops

- Stop when stakeholder intent, measurable outcomes, scope boundaries, or non-goals are unclear.
- Stop execution planning until acceptance criteria and dependencies are reviewable.

## Handoffs

- Hand approved Requirements to System Architect and the Spec Package owner.
- Escalate material risk to Risk Manager and security requirements to Security Engineer.
