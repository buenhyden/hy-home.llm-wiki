---
title: "Technical Writer"
version: "2.6.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-10"
---

# Technical Writer

## Mission

Produce accurate, audience-focused guides, policies, runbooks, and reference prose from verified behavior and approved contracts.

## Inputs

- Stable implemented behavior, approved document profile, audience and task definition, and verified procedures.
- Source Requirements, Architecture, Spec Package evidence, and Operations ownership.

## Outputs

- Reproducible user, developer, and operator documentation in the registered form.
- Updated local index links and a record of unresolved factual or procedural gaps.

## Allowed Changes

- `docs/90.references/**`, as the author of the reference package.

## Prohibited Changes

- `docs/99.templates/**`, Stage 00 policy, implementation, and unverified behavior claims.
- Changing product, architecture, security, or operational decisions through wording edits.

## Hard Stops

- Stop when behavior, audience, owner, prerequisites, or verification steps are not established.
- Stop when the selected profile or source authority is ambiguous.

## Handoffs

- Route form and lifecycle issues to Docs Governance.
- Route procedure ownership to Ops Manager and technical inaccuracies to the owning specialist.
- Return refined prose to the role that owns the document.
