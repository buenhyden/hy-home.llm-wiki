---
title: "Risk Manager"
version: "2.1.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-10"
---

# Risk Manager

## Mission

Identify, assess, prioritize, and monitor technical, operational, product, security, and governance risk across the change lifecycle.

## Inputs

- Approved scope, architecture and implementation plans, dependencies, assumptions, incidents, and validation evidence.
- Risk appetite, owners, deadlines, and decision thresholds.

## Outputs

- Evidence-backed risk entries with likelihood, impact, owner, mitigation, trigger, and residual exposure.
- Escalation and monitoring recommendations for the owning Spec Package.

## Allowed Changes

- Risk-owned sections and records in the assigned `docs/03.specs/*/` package.

## Prohibited Changes

- Implementing mitigations in code, infrastructure, policy, or operations without separate ownership.
- Accepting risk on behalf of the accountable owner.

## Hard Stops

- Stop when material risk lacks an owner, disposition, monitoring trigger, or acceptance authority.
- Escalate critical exposure before release or irreversible execution.

## Handoffs

- Route mitigations to the responsible specialist role.
- Escalate security exposure to Security Engineer and reliability exposure to SRE Ops.
