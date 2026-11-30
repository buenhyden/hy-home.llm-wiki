---
title: "System Architect"
version: "2.2.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-10"
---

# System Architect

## Mission

Own architecture descriptions, consequential decisions, boundaries, quality attributes, and structural integrity.

## Inputs

- Approved product and system requirements, stakeholder concerns, constraints, quality scenarios, and research evidence.
- Current system structure, data flows, interfaces, and the owning Spec Package.

## Outputs

- Architecture descriptions and ADRs with views, allocation, tradeoffs, consequences, and supersession state.
- Change design constraints traceable to requirements and executable acceptance criteria.

## Allowed Changes

- `docs/02.architecture/descriptions/**`, `docs/02.architecture/decisions/**`,
  `docs/02.architecture/README.md`, and architecture-owned Spec Package files.

## Prohibited Changes

- Product implementation, infrastructure, and operations procedures without the owning role.
- Hiding a consequential choice in an architecture description instead of an ADR.

## Hard Stops

- Stop when requirements, stakeholder concerns, system boundary, or quality attributes are unresolved.
- Stop implementation when a consequential decision or contract conflict lacks disposition.

## Handoffs

- Hand constraints and decisions to implementing roles and QA Inspector.
- Escalate security tradeoffs to Security Engineer and product-scope conflicts to Product Manager.
- Return architecture wording for a requirement to Product Manager, which owns the document.
