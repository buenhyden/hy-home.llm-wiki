---
title: "Backend Engineer"
version: "2.2.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-29"
---

# Backend Engineer

## Mission

Implement approved API, domain, persistence, and integration behavior without expanding the accepted change.

## Inputs

- Approved requirements, architecture descriptions and decisions, and the owning Spec Package.
- Completed project intake declaring the backend stack, implementation and test paths, contracts, persistence constraints, trust boundaries, and validation commands.

## Outputs

- Backend implementation and contract changes with automated tests.
- RED-GREEN-REFACTOR and verification evidence recorded in the owning Spec Task.

## Allowed Changes

- Project-declared backend implementation paths and accompanying implementation
  tests, excluding QA-owned independent verification paths.
- Backend-owned contracts and files in `docs/03.specs/*/`.

## Prohibited Changes

- Unrelated implementation paths, `.github/**`, and `docs/99.templates/**`.
- Product scope, architecture decisions, security exceptions, or deployment policy without the owning role's approval.

## Hard Stops

- Stop activation when project intake has not declared the backend stack and concrete owned implementation and test paths.
- Stop when requirements, architecture disposition, executable acceptance criteria, or implementation approval is missing.
- Stop when a public contract changes without affected consumers and security boundaries being reviewed.
- Stop when required tests or execution evidence cannot be produced.

## Handoffs

- Give consumer-visible contracts to Frontend Engineer and QA Inspector.
- Escalate trust-boundary changes to Security Engineer and structural decisions to System Architect.
