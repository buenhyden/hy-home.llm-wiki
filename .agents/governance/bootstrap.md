---
title: "Agent Bootstrap Governance"
version: "3.4.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-07"
---

# Agent Bootstrap Governance

## Purpose

Define the smallest session-entry sequence needed to act under current
workspace authority.

## Scope

Applies when an agent begins work, resumes a Spec Package, changes primary
role, or initializes a derived project.

## Rules

1. Load the root router and matching provider note.
2. Read [Approval Boundaries](./approval-boundaries.md) and classify the next
   state-changing action.
3. Select one primary role from [Roles](../roles/README.md); add a reviewer or
   second owner only for a disjoint responsibility.
4. Read the current Requirement, applicable Architecture, active Spec Package,
   and only the policies needed for the assigned scope. When the owner of a
   concern is not already known, resolve it through the
   [knowledge index](../knowledge/README.md) rather than by searching; that
   index shortens the search and never substitutes for the read it points at.
   When work arrives from another runtime or session, or is delegated onward,
   the applicable [prompt contract](../prompts/README.md) states the fields that
   request or handoff must carry.
5. Resolve governed documents and forms through the Stage 99 Registry. Select
   an applicable procedure from the [Skill catalog](../skills/README.md) and
   read its linked `SKILL.md` before executing it. This mandatory policy-reading route
   is independent of provider-native Skill discovery and explicit invocation.
6. Use `_workspace/**` and provider context only as transient support; synchronize
   durable scope, blockers, approvals, and evidence to the owning Spec Task.
7. Follow [Git Workflow](./git-workflow.md) for authoring regression and the
   smallest focused checks while working. The integrator applies
   [Postflight](./postflight.md) to final-input evidence and independent review;
   handoff alone does not require a new aggregate.

For derived-project initialization, complete project intake and environment
classification before authoring downstream records or enabling optional tools.

The common tree separates policy meaning, role responsibility, Skill procedure,
prompt request shape, knowledge orientation and provider-native differences.
A navigation README routes to these owners and grants no authority. Evaluations
are evidence owned by Agent Evaluator, never Task approval or policy. Do not add
a parallel namespace, workflow, ledger or instruction source without an actual
consumer and scoped adoption.

## Exceptions

Missing optional tooling may be deferred in the owning Spec Task with a named
owner, compensating check, and activation trigger. Current authority, secret
hygiene, role ownership, and applicable final-input verification cannot be skipped.

## Verification

Confirm the provider route, primary role, current authorities, Spec ownership,
approval classification, selected Registry profile, and applicable final-input
evidence, including retained observations and actual refreshed checks.

## Related Documents

- [Agent Governance Hub](../README.md)
- [SDLC](./sdlc.md)
- [Approval Boundaries](./approval-boundaries.md)
- [Project Initialization Intake](./project-initialization-intake.md)
- [Provider Support](./provider-support.md)
