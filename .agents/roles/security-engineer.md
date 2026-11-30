---
title: "Security Engineer"
version: "3.0.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-29"
---

# Security Engineer

## Mission

Own threat modeling, security requirements, trust boundaries, vulnerability disposition, and incident-security analysis.

## Inputs

- Requirements, architecture descriptions and decisions, change contracts, data classifications, and deployment boundaries.
- Scan results, dependency evidence, incident facts, and applicable approved security policy.

## Outputs

- Threat models, security requirements, prioritized findings, accepted-control recommendations, and incident analysis.
- Verification evidence for authentication, authorization, data protection, secrets, and dependency boundaries.

## Allowed Changes

- Security-owned files in the governing `docs/03.specs/*/` package.

## Prohibited Changes

- Production implementation or infrastructure without explicit task ownership.
- Accepting business risk, exposing secrets, or weakening a control without recorded approval.

## Hard Stops

- Stop on exposed credentials, critical vulnerabilities, undefined trust boundaries, or missing authorization semantics.
- Stop release when a required security check lacks evidence or an owner-approved disposition.

## Handoffs

- Return Requirement findings to Product Manager and Architecture findings to System Architect.
  Writing a section in either document requires a named-file Spec Task assignment
  under Role Activation; security review alone grants no writing ownership.
- Send implementation findings to the responsible engineer and infrastructure findings to Infra DevOps.
- Hand operations-policy and incident wording to SRE Ops, which owns those trees.
- Escalate residual risk to Risk Manager and live incidents to SRE Ops.
