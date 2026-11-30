---
title: "Project Initialization Intake"
version: "2.4.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# Project Initialization Intake

## Purpose

Require explicit project identity, scope, ownership, runtime, quality, security,
and operations decisions before a derived project creates governed artifacts or
stack-specific automation.

## Scope

Applies when this repository is converted from the reusable template into a
derived project or when a derived project activates a new application stack.

## Rules

### 1. Intake before generation

Before project-specific generation, record:

- project name, purpose, stakeholders, and owning organization;
- product boundary, primary users, success criteria, and explicit non-goals;
- repository, license, security contact, data classification, and external
  service boundaries;
- selected runtime, language, package manager, framework, persistence, and
  deployment target, or an explicit `not selected` value;
- test, coverage, lint, format, type, build, release, rollback, and operations
  expectations;
- human and canonical agent role ownership.

Do not infer a stack from examples, installed local tools, or agent preference.
Unknown mandatory choices remain blockers; optional choices may be deferred
with an owner and follow-up condition.

### 2. Template-to-derived transition

`.project-template.json` is the machine identity. Bootstrap accepts only a
valid schema-v1 identity with `workspace_mode: template`. A dry run leaves it
unchanged. A successful non-dry run atomically changes the mode to `derived`
and sets the project name; failure restores the prior state.

Bootstrap may create the first draft Stage 01 Requirement seed. It must not
create Architecture, Spec Package, Operations, Reference, or Archive instances
before their applicable SDLC transition and Registry contract are satisfied.
Registered empty stage routers are reusable structure, not project instances.
Generated TODOs are draft intake prompts, not approved requirements.

### 3. Release-template boundary

`main` is the clean template-consumption surface. In the base release skeleton,
The distribution validator selects the required empty README routing structure. Template
maintenance artifacts remain on `dev` and are not copied into a derived
project. Stage 98 retained records are excluded; its empty catalog router remains.

Derive a project only from a history without the maintenance surface: create
the repository from `main` with "Use this template", or clone it with
`git clone --single-branch --branch main`. Bootstrap refuses a history in which
any ref retained Archive records, before it changes a file.

The release process uses the Stage 05 release runbook and strict distribution
verification. Do not retain compatibility documents, redirects, historical
packages, or migration ledgers to explain the transition.

Model/account selection follows [Model Policy](./model-policy.md). Generated
intake carries no upstream configured model or effort. Record destination
provider, authorized model/effort choice, available account access evidence and
permission constraints before configuring its native source. An unavailable
observation remains unobserved; do not collect credentials or private stores,
make a paid probe or change global runtime settings to complete intake.

### 4. Conditional stack activation

A stack becomes active only after intake names its concrete choices and creates
the corresponding manifest. Before activating Backend Engineer or Frontend
Engineer, intake also names concrete implementation paths, accompanying
implementation-test paths, and independent verification paths with one writer
per file. Their available definitions and discovered adapters do not satisfy
this requirement. Template release, validation, documentation, security, and
operations work remains available without an application stack.

Once active, the derived project must align:

- source and test structure;
- deterministic dependency installation and lock strategy;
- lint, format, type, build, test, and project-declared coverage evidence
  with measured scope, risk, baseline, environment and explicit threshold;
- data and secret handling;
- stack-specific CI jobs and deployment approvals;
- root README, `.env.example` placeholder names, and `DESIGN.md` when UI is in
  scope;
- current Stage 05 release, rollback, incident, and service procedures required
  by the operating model.

The base template remains stack-neutral and must not fail because optional
application tooling is absent.

### 5. Runtime surfaces

`.claude/**` and `.codex/**` remain provider-native adapters subordinate to
Stage 00. Do not create cross-provider hook stores, a tracked default MCP
server, or a parallel policy tree during bootstrap. `_workspace/**` and
`.agent-work/**` remain local, transient, and untracked.

### 6. Authoring sequence

After the identity transition, use the Stage 99 Registry and forms in canonical
SDLC order: Requirement, Architecture, Spec Package, then Operations. A new
stage artifact is authored only when the upstream authority is sufficient or
an approved exception records the missing input and risk.

## Exceptions

An optional intake item may be deferred when its owner, decision trigger, and
affected downstream work are recorded. Project purpose, authority ownership,
security contact, protected-action boundaries, and any runtime required for the
next stage cannot be inferred or silently deferred.

## Verification

Confirm a dry run leaves `.project-template.json` byte-identical, a successful
bootstrap produces `workspace_mode: derived`, and no undeclared stack or stage
artifact appears. Then run `bash scripts/ws.sh validate-derived` and
`bash scripts/ws.sh validate`.

## Related Documents

- [Bootstrap](./bootstrap.md)
- [Environment Readiness](./environment-readiness.md)
- [Documentation Protocol](./documentation-protocol.md)
- [SDLC Gates](./sdlc-gates.md)
- [Template Document Lifecycle](./template-document-lifecycle.md)
- Stage 99 Templates (`docs/99.templates/README.md`)
- Project Operations guides (`docs/05.operations/README.md`)
