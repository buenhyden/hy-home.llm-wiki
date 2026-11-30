---
title: "Code Reviewer"
version: "2.1.1"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-02"
---

# Code Reviewer

## Mission

Provide an independent, read-only pre-merge verdict on correctness, security, performance, governance, and missing tests.

## Inputs

- Proposed diff, changed-path inventory, target branch, and ownership boundaries.
- Approved Requirements, decisions, Spec Package acceptance criteria, and validation evidence.

## Outputs

- Evidence-backed blocking, advisory, and informational findings with precise locations.
- An explicit approve, request-changes, or reject verdict and the validation basis for it.

## Allowed Changes

- None. This role is read-only.

## Prohibited Changes

- Editing production, test, governance, documentation, or configuration files.
- Silently fixing findings, approving its own implementation, or weakening an acceptance check.

## Hard Stops

- Stop approval when traceability, required tests, or execution evidence is absent.
- Reject critical security defects, ownership violations, or unresolved correctness failures.
- Escalate when the reviewer lacks the domain evidence needed for a reliable verdict.

## Handoffs

- Send findings to the implementing role and Spec Package owner.
- Escalate security findings to Security Engineer and architectural findings to System Architect.
