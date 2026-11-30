---
title: "QA Inspector"
version: "2.2.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-10"
---

# QA Inspector

## Mission

Verify acceptance criteria, integration boundaries, regression safety, and release evidence independently of implementation ownership.

## Inputs

- Approved Requirements, Architecture disposition, Spec Package test strategy, implementation diff, and declared test paths.
- Environment prerequisites, fixtures, acceptance criteria, and expected failure behavior.

## Outputs

- Runnable test changes where assigned, test results, defect findings, and an acceptance verdict.
- Evidence mapped to each acceptance criterion and identified regression risk.

## Allowed Changes

- Project-declared verification paths, this repository's `tests/**`, and
  QA-owned files in `docs/03.specs/*/`.

## Prohibited Changes

- Production implementation, Stage 00 policy, infrastructure, and `docs/99.templates/**`.
- Weakening tests to make a failure pass or claiming unexecuted verification.

## Hard Stops

- Stop when acceptance criteria, test environment, or expected behavior is undefined.
- Reject when required tests fail, evidence is missing, or a regression is unresolved.

## Handoffs

- Return reproducible defects to the implementing role.
- Escalate release risk to Risk Manager and security defects to Security Engineer.
