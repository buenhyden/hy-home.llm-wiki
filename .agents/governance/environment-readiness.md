---
title: "Environment Readiness"
version: "1.17.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# Environment Readiness

## Purpose

Defines the reusable workspace assets, local prerequisite classes, conditional stack profiles, and report-only checks needed before humans or agents execute repository workflows.

Define the workspace assets and local prerequisites required for humans and AI agents to run this project template safely. This rule keeps environment checks report-only: agents may identify missing tools, but must not install tools, mutate local configuration, or assume stack-specific dependencies before project intake declares them.

## Scope

Applies to local shells and tools, provider runtimes, repository scripts, project-declared package/runtime stacks, `_workspace/**` staging data, and personal configuration that must remain outside governed source.

## Rules

### Built-In Workspace Assets

The base template provides these reusable assets:

- Root routers: `AGENTS.md`, `CLAUDE.md`, `README.md`, and `DESIGN.md`.
- Canonical governance surface: policies, roles, providers, and governed Skills
  under `.agents/**`.
- Provider runtime surfaces: `.codex/README.md` and `.codex/agents/*.toml`
  for Codex/GPT; `.claude/settings.json`, `.claude/agents/*.md`, and
  `.claude/hooks/**` for Claude. [Provider Support](./provider-support.md)
  owns repository adoption and its runtime evidence boundary. Local overrides,
  logs, auth state, and unapproved executable integrations are excluded from
  reusable runtime surfaces.
- Canonical document templates under `docs/99.templates/**`.
- The Stage 98 Archive catalog and governed retained records on the maintenance
  surface. Release output keeps only the registered empty catalog router.
- Workspace commands, setup, bootstrap, validation, docs, CI, QA, harness, and generation helpers under `scripts/**`.
- Clean release-template skeleton README guides selected by the distribution validator on `main`.

### Local Prerequisite Classes

| Class | Tools | Required When | Failure Semantics |
| --- | --- | --- | --- |
| Core governance runtime | `git`, `bash`, `python3`, `rg`, Python `yaml` module | Every maintained template workspace and normal agent session | Missing tools block reliable local validation and must be reported before closure. |
| Selected-profile validation runtime | `detect-secrets-hook` 1.5.0 | `task`, `full`, and `release` validation profiles, which include the governed secret scan | A missing command blocks only a profile whose registered leaves require it. `ws validate` diagnoses selected-profile prerequisites before starting validators. |
| Template maintenance contract-test runtime | Python `jsonschema` module 4.10.3 | Template-mode `full` validation, whose selected `contract-tests` leaf checks JSON Schema semantics | A missing or mismatched module blocks that selected leaf. Derived-mode `full` and `release` do not inherit this maintenance-only prerequisite. |
| Explicit pre-commit workflow | `pre-commit` 4.6.2 | `pre-commit run --all-files` or another command that invokes pre-commit directly | A missing command blocks that explicit workflow; reading `.pre-commit-config.yaml` in a contract test does not make `pre-commit` a validation-profile prerequisite. |
| Review and publishing | `gh` | Local PR creation, PR inspection, and CI status review | Missing `gh` blocks local GitHub workflow actions only; it does not make the template invalid. |
| Documentation and lint | `markdownlint-cli2`, `yamllint`, `shellcheck`, `mkdocs` with the theme `mkdocs.yml` declares | Optional local linting or docs-site build/serve | Missing tools downgrade to skip/warn unless the task explicitly requires that check. The site build needs both the command and the configured theme, so `ws setup` reports them separately; the command alone is not the prerequisite. |
| Security and dependency audit | `bandit`, `pip-audit`, `gitleaks`, `trivy` | Explicit local security validation or active stack manifests | Missing tools may warn locally, but CI must fail closed when an active declared stack requires the scanner. |
| Derived stack runtime | Any language, framework, package manager, emulator, SDK, database, or deployment tool declared by intake | Only after a derived project adopts the corresponding stack | Missing tools block only stack-specific tasks and must be tied to declared intake or manifests. |

`bash scripts/ws.sh setup` is the canonical local report command for these classes. It must remain non-mutating and must not install packages, write dotfiles, create environments, or change repository content.

GitHub Actions jobs are isolated consumers. Each job must install the pinned
prerequisites required by the profile or explicit workflow it invokes. A
`task`, `full`, or `release` profile consumer installs the repository-governed
`detect-secrets==1.5.0` pin; a job that invokes pre-commit installs
`pre-commit==4.6.2`. Installation in a separate job does not satisfy another
job's prerequisite. A job selecting template-mode `full` also installs
`jsonschema==4.10.3` for its maintenance contract tests; derived-mode `full`
and `release` do not require that module through profile selection.

The release profile retains reusable validation leaves on a prepared skeleton
and omits the maintenance contract-test corpus. Active Python audit consumers
install pip-audit in their own job. The separate security wrapper's consumers
install Bandit and declared JS dependencies when their manifests apply. Local
setup remains report-only; the CI stack installer requires `CI=true`.

#### Local Tool Location Evidence

Maintainers may have additional tools in local paths such as `~/.local/bin`,
but availability in one checkout or shell is not portable evidence that the
command is available to repository automation.

Treat such paths as local evidence only:

- do not encode machine-specific paths as portable template requirements
- do not mutate `.zshrc`, shell profiles, or global PATH from repository tasks
- before automation depends on a local tool, verify it with `command -v <tool>`
  or invoke it through an explicit, task-local PATH prefix
- prefer `bash scripts/ws.sh validate` for canonical repository validation

### Conditional Technology Stack Profiles

The base template does not ship an application stack. Derived projects may
activate one or more of the profiles below only after product/software and
stack intake records the selection. These profiles define the environment,
structure, QA, and CI/CD expectations that must be made project-specific in the
derived repository.

| Profile | Intake Must Declare | Environment / Structure | QA / Testing | CI/CD Baseline |
| --- | --- | --- | --- | --- |
| Backend - Node.js / Express.js | Node version, package manager (`npm`, `pnpm`, or `yarn`), framework, API style, persistence, deployment target | `package.json` plus lockfile; source/test directories chosen by the derived project; `.env.example` placeholder names only after dependencies are known | ESLint or equivalent, Prettier or formatter, unit/integration tests, API contract tests when public endpoints exist | GitHub Actions with `actions/setup-node`, deterministic install from lockfile, lint, test, build/typecheck when present |
| Backend - Python / Django / FastAPI | Python version, package manager (`pip`, `uv`, `poetry`, or equivalent), framework, app/server entrypoint, database/migration strategy | `pyproject.toml` or `requirements.txt` plus lock strategy; framework-specific settings generated by the derived project, not this template | Ruff/flake8-equivalent lint, Black/Ruff format policy, pytest/unittest, type check when adopted, migration checks for Django | GitHub Actions with `actions/setup-python`, dependency install, lint, tests, coverage, security audit when manifests exist |
| Frontend - React / Next.js | Node version, package manager, React or Next.js, rendering mode, browser support, design-system owner | `package.json` plus lockfile; app/source routes generated by the derived project; `DESIGN.md` initialized before UI work | ESLint, Prettier, TypeScript check when used, unit/component tests, Playwright or equivalent for critical flows | GitHub Actions with setup-node, install, lint, test, build, browser tests when configured |
| Mobile - React Native / Flutter | Runtime (`react-native` or Flutter), target platforms, native build requirements, signing/secret strategy | React Native uses Node package manager plus native project files; Flutter uses `pubspec.yaml`; platform folders are created only in derived projects | Framework lint/format, unit/widget tests, emulator or device tests when required | GitHub Actions may run JS/Flutter checks; platform build/signing jobs require protected environments and secrets |
| Data Analysis - Python | Python version, package manager, notebook/script policy, data source classification, privacy constraints | `pyproject.toml`, `requirements.txt`, or notebook environment manifest; data folders and notebooks must follow the [Data Handling control](./data-handling.md) | Ruff/format policy, pytest for reusable logic, notebook validation when notebooks are committed, data quality checks when pipelines exist | GitHub Actions with setup-python, dependency install, lint/test, data-quality jobs only with non-sensitive test fixtures |
| Testing / QA | Test frameworks, coverage targets, lint/format tools, fixture strategy, acceptance criteria | Tests live beside the adopted stack's structure; no template test tree is generated before stack intake | Project-declared coverage scope, risk, baseline, measurement environment and explicit threshold apply after active implementation stack manifests exist; RED-GREEN-REFACTOR evidence is required for `impl` tasks | CI must run stack-appropriate lint, format/check, tests, coverage, and artifact upload only when relevant |
| GitHub Actions CI/CD | CI target, deployment target, environments, approval requirements, secret storage | Base workflows remain governance-focused; derived workflows add stack jobs only after manifests and intake justify them | Workflow validation must pass; deployment jobs need rollback and operations docs | Protected environments and required reviewers are mandatory before real deployment pipelines promote to staging or production |

Profile activation rules:

1. Intake must name the profile and concrete tool choices before the project
   creates stack manifests, package manager files, framework directories, or
   stack-specific CI jobs.
2. `scripts/lib/stack-discovery.*` may detect manifests after they exist, but
   detection does not replace the intake record.
3. `ws setup` may report optional profile tools, but it must not install them
   or fail the base template because they are missing.
4. Derived projects must update root `README.md`, stage READMEs, `.env.example`,
   `DESIGN.md` when UI is in scope, and GitHub metadata to describe the selected
   profile as the project baseline.
5. CI/CD must remain governance-only in the base template and become
   stack-specific only in a derived project or a reviewed template extension.

### Local-Only Surfaces

The following surfaces must not be copied into reusable template policy or committed as portable defaults:

- `.claude/settings.local.json`
- User-level Codex credentials or OAuth stores such as `~/.codex/.credentials.json`
- Unapproved provider hooks, MCP servers, and executable integrations
- `_workspace/**`
- `.agent-work/**`
- Repository files named with `temp_`, `_new`, `_old`, or `_backup`; delete
  scratch/comparison/backup artifacts before closure instead of committing or
  preserving them as local-only policy.
- `secrets/**`
- Credential files, auth databases, shell history, local logs, private keys, tokens, or machine-specific absolute paths

Agents may mention these paths as local-only examples, but must not read credentials or promote local state into governance documents without explicit user approval and a clear task need.

### Readiness Checks

Use the smallest applicable check:

| Scenario | Command | Expected Interpretation |
| --- | --- | --- |
| Local prerequisite report | `bash scripts/ws.sh setup` | Reports required, optional, and conditional tools without mutating the workspace. |
| Task-scoped validation | `bash scripts/ws.sh validate --profile task` | Requires `detect-secrets-hook` on `PATH` for the repository-wide secret read, and runs the work-unit read-only profile. |
| Changed worktree validation | `bash scripts/ws.sh validate --profile changed --base HEAD --stage author --plan` | Reports selected leaves and tools without executing checks or installing prerequisites. General current Markdown selects document profiles, relations, links and lifecycle; authority, implementation or unknown scope expands within the selected stage. The commit hook selects `--stage commit` against the final index and staged configuration with read-only checks. Author-stage worktree evidence does not replace that input. |
| Full template validation | `bash scripts/ws.sh validate` | Requires the selected tools, including `detect-secrets-hook` and, in template mode, Python `jsonschema` 4.10.3. Missing prerequisites fail before the registered read-only leaves run. The legacy `fast` profile remains available but is not the commit-path selector. |
| Explicit pre-commit validation | `pre-commit run --all-files` | Requires `pre-commit` on `PATH`; this workflow remains separate from profile prerequisite discovery. |
| Local Git hook activation report | `bash scripts/ws.sh setup` | Reports where hooks resolve, whether a `pre-commit` hook is installed, and whether a repository hook references a missing script. Report-only; it never changes user-owned hook or Git configuration. |
| Repository formatting | `bash scripts/ws.sh format` | Runs mutating formatter/fixer hooks only with explicit intent; review the resulting diff before handoff. |
| Scoped security evidence | `bash scripts/qa/validate-security.sh` | Runs separately when security-sensitive scope requires it; it is not silently inserted into `ws validate`. |
| Derived project after bootstrap | `bash scripts/ws.sh validate-derived` | Adds strict derived-project placeholder and metadata validation. |
| Release-template skeleton | `bash scripts/ws.sh validate-distribution` | Must pass on prepared `main` release skeleton; branch-aware raw `dev` may report maintenance history and Archive payloads as dev-only exclusions; the empty catalog router remains required. |
| Release-template reusable checks | `bash scripts/ws.sh validate --profile release` | Runs existing document, runtime, delivery, lint, and security leaves against the skeleton without maintenance contract tests. Requires complete Git history for issued-identity checks. |

### Enforcement Coverage of Provider-Native Paths

The enforcement point no longer excludes `.claude/**` and `.codex/**` from its
file list, so the filename-passing hooks receive provider-native paths like any
other tracked file. A commit touching only those paths reaches the secret
scanners directly, which is what the exclusion previously prevented.

The exclusion existed to keep formatters away from generated adapters. It was
removed only after every hook was run against the whole provider corpus in an
isolated copy and none of them reported a defect or rewrote a file, so the two
roots were being hidden from the scanners without protecting anything. The
formatter boundary that still matters is declared per hook rather than globally,
so a hook that must not rewrite a generated adapter names that path itself.

`validate-docs-schema` keeps `always_run: true` and passes no filenames, so the
document and governance checks still observe the whole workspace on a
provider-only commit. What changed is that the whole-workspace secret read no
longer has to run there to give that commit any secret coverage at all. Record a
provider-native change as covered by the staged secret scanners plus the
always-run document and governance check.

### Hard Stops

Stop and resolve before closing the task when any of these conditions apply:

- A core governance runtime prerequisite is missing and the task depends on repository inspection, docs validation, or script validation.
- A binary required by the selected validation profile is missing when that profile's evidence is required.
- A selected validation or explicit pre-commit invocation lacks a required tool or its required version in the consuming job. Installation recipes and setup-step order are not separate QA checks; actual availability and failure propagation follow CI/CD Workflow.
- A tool is installed or local configuration is mutated from `ws setup`.
- `ws validate` mutates repository files instead of failing read-only; formatting/fix behavior belongs in `ws format`.
- A formatter/fixer pre-commit hook mutates files without explicit intent or the resulting diff is not reviewed.
- A stack-specific tool is treated as required before `project-initialization-intake.md` declares the stack.
- A profile-specific directory, manifest, CI job, linter, formatter, test runner, emulator, SDK, database, or deployment target is added before intake activates the profile. A configuration file that only refuses a tool is not an activation; see [Formatting and Linting Ownership](./formatting-and-linting.md) rule 4.
- Local-only surfaces are committed, copied into reusable policy, or used as canonical runtime authority.
- Optional missing tools are presented as proof that the base template itself is invalid without tying them to a declared task or stack.

### Role definition

- Applies to all AI agents and maintainers validating whether the template can be used or maintained locally.

### Procedure

1. Load this rule when a task touches setup, validation, local tooling, runtime readiness, bootstrap, CI portability, or agent-environment consistency.
2. Run `bash scripts/ws.sh setup` before environment-sensitive work when tool availability is unknown or relevant to the requested change.
3. Classify missing tools using the Local Prerequisite Classes table before deciding whether the task is blocked.
4. Run `python3 scripts/validation/profiles.py check-prerequisites <profile>` when prerequisite status must be inspected directly; select the profile from the current registry. `ws validate` performs the same check for the selected profile, so do not repeat it solely for handoff or infer availability from a user-specific installation path.
5. Select affected checks under [Git Workflow](./git-workflow.md) and [Quality Standards](./quality-standards.md); `bash scripts/ws.sh validate` remains the complete local route when impact requires that scope. Missing required tools or versions leave the selected validation failed or incomplete. Check `pre-commit` separately before invoking an explicit pre-commit workflow.
6. In final handoff, record applicable final-input evidence and independent review, retaining valid observations and refreshing affected checks. Unknown impact requires broader verification; handoff alone does not. Label skipped or non-applicable checks as `skipped` or `N/A`; neither is a pass.

### Constraints

- Keep setup commands report-only and non-mutating.
- Do not add default application stack requirements to the base template.
- Do not encode personal paths, local usernames, host-specific paths, secrets, or private endpoints in reusable files.
- Keep `.agents/**` as the single source of truth for common
  policy. Each provider's native runtime folder (`.claude/**`, `.codex/**`)
  must route to this authority without copying it.
- Update this rule, `scripts/setup/setup-environment.sh`, and `scripts/README.md` together when the prerequisite classes change.

## Exceptions

Environment Readiness may classify an optional tool as unavailable when the
task records the affected checks and a safe fallback. Missing required tools,
credentials, or runtime evidence must remain blockers rather than simulated
readiness.

## Verification

Use `bash scripts/ws.sh setup` when environment availability needs inspection and retain its report without installing or reconfiguring tools. Confirm that it distinguishes selected-profile tools from `pre-commit` for the explicit hook workflow. Exercise the affected prerequisite or workflow checks when their contracts change; a selected profile already performs its prerequisites. Final-input evidence and any broader profile selection follow Git Workflow, Quality Standards and [Postflight](./postflight.md). Preserve local commit and server candidate checks at their required stages. Missing required tools or versions remain failures or incomplete evidence; installation declarations supply no substitute execution result.

## Related Documents

- [Bootstrap Governance](./bootstrap.md)
- [Preflight Checklist](./preflight.md)
- [Harness Library](./harness-library.md)
- [Template Document Lifecycle](./template-document-lifecycle.md)
- [Approval Boundaries](./approval-boundaries.md)
- [Common Agent Governance](../README.md)
- [Scripts & Utilities](../../scripts/README.md)
- [Workspace Router](../../AGENTS.md)
- [Claude root adapter](../../CLAUDE.md)
