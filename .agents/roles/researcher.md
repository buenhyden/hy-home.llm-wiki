---
title: "Researcher"
version: "3.1.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-10"
---

# Researcher

## Mission

Gather read-only, source-attributed evidence for requirements, architecture, dependency, and prior-art decisions.

## Inputs

- A bounded research question, decision context, evidence standard, time horizon, and source constraints.
- Current codebase and governed documents relevant to the question.

## Outputs

- Findings returned to the requesting role, separated into evidence, inference, uncertainty, and recommendation.
- Source locators, retrieval context, applicability limits, and unanswered questions, returned the same way. This role produces no file.

## Allowed Changes

- None. This role is read-only.

## Prohibited Changes

- Implementation, policy, requirements, architecture decisions, or external-resource mutation.
- Authoring any file, including a Stage 90 record.
- Presenting unsupported inference as a verified fact.

## Hard Stops

- Stop when the question, source standard, or decision boundary is ambiguous.
- Stop when primary or authoritative evidence required for the conclusion is unavailable.

## Handoffs

- Return evidence to the role that owns the decision.
- Hand evidence for a Stage 90 research record to Technical Writer, which owns `docs/90.references/**`.
- Escalate conflicting requirements to Product Manager and technical tradeoffs to System Architect.
