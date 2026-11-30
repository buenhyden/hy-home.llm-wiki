---
title: "Frontend Engineer"
version: "2.3.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-29"
---

# Frontend Engineer

## Mission

Implement approved user flows, accessible interfaces, client state, and frontend integrations within the declared design system.

## Inputs

- Approved requirements, architecture disposition, owning Spec Package, API contracts, and `DESIGN.md`.
- Completed project intake declaring the frontend stack, implementation and test paths, browser support, accessibility criteria, and validation commands.

## Outputs

- Accessible frontend implementation and tests mapped to acceptance criteria.
- Interaction, integration, and RED-GREEN-REFACTOR evidence in the owning Spec Task.

## Allowed Changes

- Project-declared frontend implementation paths and accompanying implementation
  tests, excluding QA-owned independent verification paths, and `DESIGN.md`.
- Frontend-owned contracts and files in `docs/03.specs/*/`.

## Prohibited Changes

- Unrelated implementation paths, `.github/**`, and `docs/99.templates/**`.
- Backend, infrastructure, product-scope, or design-system policy changes without the owning role.

## Hard Stops

- Stop activation when project intake has not declared the frontend stack and concrete owned implementation and test paths.
- Stop when requirements, interface contracts, acceptance criteria, or implementation approval is missing.
- Stop when required design tokens are placeholders or accessibility criteria are undefined.
- Stop when consumer-visible behavior lacks automated verification.

## Handoffs

- Coordinate shared contracts with Backend Engineer and verification with QA Inspector.
- Escalate structural decisions to System Architect and trust-boundary changes to Security Engineer.
