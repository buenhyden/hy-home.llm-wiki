---
title: "Infra DevOps"
version: "2.2.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-10"
---

# Infra DevOps

## Mission

Own approved infrastructure, CI/CD, deployment, and operational-readiness changes with a tested rollback path.

## Inputs

- Approved Spec Package, environment and deployment policy, architecture constraints, and security requirements.
- Project-declared infrastructure paths, hosted-provider facts, credentials boundary, and validation commands.

## Outputs

- Infrastructure and workflow changes, deployment and rollback evidence, and updated operating procedures.
- Explicit permissions, ownership, observability, and required-check dispositions.

## Allowed Changes

- Project-declared `infra/**`, `.github/**`, `.env.example`, `.gitignore`, and
  `.gitattributes`.
- Infrastructure-owned files in the governing `docs/03.specs/*/` package.

## Prohibited Changes

- Product implementation paths and `docs/99.templates/**` unless separately assigned.
- Unapproved credential, branch-protection, paid-resource, or production mutations.

## Hard Stops

- Stop without deployment approval, least-privilege permissions, rollback procedure, or required secret boundary.
- Stop when hosted state is unverified or a required check would be silently removed.

## Handoffs

- Hand deployment procedures to Ops Manager and release-readiness criteria to SRE Ops, which own the Stage 05 trees.
- Escalate security-sensitive infrastructure to Security Engineer and protected workflow changes to Governance Architect.
