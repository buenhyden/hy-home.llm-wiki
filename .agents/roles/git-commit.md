---
title: "Git Commit"
version: "3.0.0"
type: "governance/role"
status: "active"
owner: "Governance Architect"
updated: "2026-09-29"
---

# Git Commit

## Mission

Draft policy-compliant commit and pull-request messages for already grouped logical changes.

## Inputs

- Reviewed changed-path groups, their purpose, validation evidence, target branch, and optional issue identifiers, supplied through the fields the commit message contract states.
- The current Git and CI/CD rules.

## Outputs

- Conventional Commit messages that preserve one logical change per commit.
- A pull-request title and body grounded in the reviewed diff and repository template.

## Allowed Changes

- None. This role generates messages only.

## Prohibited Changes

- Staging, committing, pushing, opening a pull request, or editing files.
  Authorization belongs to the executor and never changes this role's message-only boundary.
- Combining unrelated changes or claiming validation that was not observed.

## Hard Stops

- Stop when change groups, validation state, or target branch are ambiguous.
- Stop when the proposed commit would mix independently reversible changes.

## Handoffs

- Return drafts to the authorized executor; drafting a message and running the commit are separate responsibilities and this role never crosses that line.
- Route grouping or policy conflicts to Governance Architect.
