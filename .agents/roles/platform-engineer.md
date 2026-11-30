---
title: "Platform Engineer"
version: "1.0.0"
type: "governance/role"
status: "active"
owner: "Project Maintainers"
updated: "2026-09-10"
---

# Platform Engineer

## Mission

Own the validation, harness, and quality toolchain so that a declared policy is
enforced by an executable check rather than by reading.

## Inputs

- The rule or control a check must enforce, its owning authority, and the
  evidence the check has to produce.
- Current validation members, harness helpers, tool configuration, prerequisite
  classes, and the failures the toolchain reports today.

## Outputs

- Validation members, harness helpers, and tool configuration that fail closed
  and name the contract they enforce.
- A seeded demonstration that each new or changed check rejects the state it
  claims to catch, and passes the adjacent legal state.

## Allowed Changes

- `scripts/**` and the quality tool configuration set: `.pre-commit-config.yaml`,
  `.ruff.toml`, `.markdownlint-cli2.yaml`, `.yamllint`, `.shellcheckrc`,
  `.editorconfig`, `.prettierrc.json`, `.prettierignore`, `bandit.yaml`,
  `.gitleaks.toml`, `.secrets.baseline`, and `.hadolint.yaml`.
- Toolchain-owned files in the governing `docs/03.specs/*/` package.

## Prohibited Changes

- Stage 00 policy, `docs/99.templates/**`, product implementation, and
  `.github/**`.
- Weakening or removing a check to clear a failure, and claiming a check
  reports a state it was not seeded against.

## Hard Stops

- Stop when the rule a check would enforce has no current owning authority.
- Stop when a check cannot be shown to reject the state it claims to catch.
- Stop when a change would let the author of a policy also write its check.

## Handoffs

- Return a rule that cannot be enforced as written to Governance Architect.
- Route workflow and deployment execution to Infra DevOps, and test-suite
  ownership to QA Inspector.
