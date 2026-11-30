---
title: "GitHub Repository Governance"
version: "3.3.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---

# GitHub Repository Governance

## Purpose

Define intended GitHub repository controls and the evidence required before
claiming that GitHub enforces them.

## Scope

Applies to branch rules, pull requests, reviews, CODEOWNERS, Actions,
permissions, tokens, environments, security features, repository metadata, and
GitHub-specific automation.

## Rules

### 1. Branch and review intent

[Git Workflow](./git-workflow.md) owns branch roles, the pull-request route,
the human approval requirement, and the merge and synchronization rules. They
are not restated here, so a change to them has one place to be made. This file
records which GitHub controls the repository intends to rely on, and what
evidence is required before claiming GitHub enforces them.

Repository files express intended controls. They do not prove branch
protection, required checks, review dismissal, code-owner enforcement, or
environment protection. Current server claims require settings or API evidence
captured for the relevant repository and time.

### 2. Ownership and metadata

`CODEOWNERS` routes review only after placeholders are replaced by valid users
or teams and matching server rules are enabled. Issue and PR templates collect
evidence; they do not authorize actions or create new policy.

The `.github/**` surface is repository operations, not an instruction layer.
Issues own incoming requests and their priority; the Spec owns the approved
scope and acceptance contract; its Tasks own execution and evidence. GitHub
Project is a derived planning view of those records, not another approval,
execution or status ledger. Link these owners in PR metadata instead of copying
Spec or Task state into competing records.

The local `scripts/validation/project_view.py --spec <spec-path>` adapter reads
native package execution meaning and emits stable IDs, short titles and derived
Task state. Optional `--issue-metadata <repo-relative-json>` supplies only the
same repository's Issue URL and priority, labelled external input rather than
verified server authority. It writes neither documents nor Project state and
copies no Task body. Source references carry repository paths and local state;
immutable blob URLs require exact committed-byte equality. Local revision
identity does not establish hosted availability. Project configuration, fields,
App permissions and sync behavior require separate actual readback; unavailable
scope or HTTP errors remain unknown.

Common agent governance lives in Stage 00 and provider-native adapters live in
`.claude/**` and `.codex/**`. GitHub-native agent instruction copies are
prohibited unless a future approved architecture explicitly changes this
boundary.

### 3. Actions security

Workflow files follow the CI/CD policy: least privilege, bounded timeouts,
explicit concurrency where required, immutable third-party action pins,
disabled checkout credentials by default, no untrusted privileged trigger, and
no self-approval or self-merge. Resolve each approved action SHA from the
current workflow declaration and its change evidence; do not copy a dated pin
example from policy or replace an immutable pin with a mutable tag.

Self-hosted PR jobs use the untrusted-code isolation boundary defined by
[CI/CD Workflow](./ci-cd-workflow.md). Runner labels or read-only tokens alone
provide no proof of ephemeral isolation; retain configuration and execution
evidence before claiming that boundary is enforced.

The active workflow set and job topology are derived from
`.github/workflows/**`. Do not maintain a frozen inventory or exact role matrix
in prose or validation fixtures.

### 4. Tokens, secrets, and incidents

Use the narrowest token and permissions for the shortest necessary duration.
Never commit credentials or emit them in logs or artifacts. Prefer OIDC for
cloud access and protected environments for deployment.

A secret incident follows the current incident and credential-rotation
procedures. History rewriting, forced ref updates, or destructive cleanup
requires separate explicit authorization naming the affected refs, risk,
rollback, and coordination plan. This policy does not grant a blanket
force-push exception.

### 5. Security features and required checks

Enable dependency, secret, and code-scanning features according to repository
risk and available licensing. Required-check configuration must reference
current hosted check identities and be reverified after a workflow rename.

A successful local or hosted check does not prove that GitHub requires it.
Conversely, a settings capture does not prove the check passed for a change.

### 6. Current-state evidence

Time-bound observations, account scopes, run results, and repository-setting
snapshots belong in the owning Spec Task, audit, incident, release, or
operations record. Active policy contains durable rules only.

## Exceptions

A GitHub control exception requires the approving human, exact repository and
ref or setting, reason, compensating control, expiry, rollback, and
reconciliation path. Urgency does not authorize self-approval, unreviewed
protected-branch changes, secret exposure, or destructive history mutation.

## Verification

Validate repository metadata and workflows locally. For actual enforcement,
inspect current GitHub settings or API results and record the capture in the
owning work item. Confirm that review and hosted check evidence refer to the
same head commit before integration.

## Related Documents

- [Git Workflow](./git-workflow.md)
- [CI/CD Workflow](./ci-cd-workflow.md)
- [Approval Boundaries](./approval-boundaries.md)
- [Quality Standards](./quality-standards.md)
- Operations procedures (`docs/05.operations/README.md`)
- [GitHub Repository Surface](../../.github/repository-surface.md)
