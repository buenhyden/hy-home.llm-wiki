---
title: "Git Workflow Governance"
version: "4.2.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# Git Workflow Governance

## Purpose

Define a reviewable, reversible Git and pull-request workflow without parallel
branch ledgers or copied commit provenance.

## Scope

Applies to contributors and agents that create branches, commits, tags, pull
requests, reviews, merges, worktrees, or release synchronization.

## Rules

### 1. Branch roles

- `main` is the clean release-template branch.
- `dev` is the template-maintenance integration branch.
- Development topics normally start from `dev`; `feat/`, `fix/`, `refactor/`,
  `docs/`, `ci/`, `test/`, `build/`, `chore/`, `perf/` and provider `codex/`
  names describe their work without a separate prefix gate. Hotfix branches
  start from `main`.
- Protected branches accept changes through reviewed pull requests only.
- A release branch based on `main` receives reviewed `release-prep` output for
  promotion. Project-maintenance documents do not enter the `main` skeleton.

### 2. Commits

- One commit represents one logical change and leaves the repository in a
  reviewable state.
- Use the Conventional Commit grammar in `.cz.toml`. That schema alone owns
  allowed types, optional scope and breaking-change markers and nonempty Unicode
  summary shape. No uppercase, character-count or trailing-period gate applies.
  Commitizen enforces it in the `commit-msg` hook; consumers
  read that schema instead of maintaining another grammar or type list.
- Preserve the empty-abort path. The separate local exception guard reads the
  same schema-owned generated Merge/Revert shapes after Commitizen's message-file
  comment/scissor normalization; a prefix alone is insufficient. It delegates
  ordinary grammar validation to Commitizen. These shapes identify syntax,
  not authenticated Git authorship. Pull-request titles use the trusted base
  `.cz.toml` without commit-only exceptions. The `release` type is reserved for
  the Stage 05 release procedure.
- Authored `!` and footer-block `BREAKING CHANGE`/`BREAKING-CHANGE` share release
  classification; body prose mentioning a marker does not become a footer.
  The existing release consumer records native Revert under Removed and omits
  generated merge entries. Commitizen bump metadata is disabled; the existing
  versioned-release prepare/publish path remains the sole version producer.
- Validate the actual local message and proposed squash title at their existing
  stages. Do not rewrite historical messages or add a historical-range gate to
  an ordinary change solely to impose the new authored grammar.
- Agent-authored commits include a short body explaining why the change exists
  and how it was verified.
- Reference an issue when known. The owning Spec Package supplies execution
  intent; do not create a separate branch/SHA tracking document.

Git already records branch ancestry and commit identity. Copy a full commit SHA
into a governed document only when an operational release, incident, rollback,
or external audit record needs that exact immutable identifier. The Documentation
Protocol also permits one immutable baseline input observation in the owning
Task. Do not maintain
branch-head snapshots, recovery-commit fields, or SHA inventories for ordinary
Spec progress.

### 3. Pull requests and review

- Use `.github/PULL_REQUEST_TEMPLATE.md` as the PR body source and complete all
  sections before requesting review.
- Target normal work to `dev`; target a reviewed release branch or hotfix to
  `main` as applicable.
- Record the owning Spec file, change summary, actual validation evidence,
  risks, and rollback.
- Semantic verification follows [Quality Standards](./quality-standards.md).
  Its independent agent verdict satisfies that review obligation together with
  the applicable checks; it is not the human authorization to merge.
- At least one authorized human approval is required before merge. Record that
  authorization separately from the semantic-review verdict.
- Local checks and hosted observations remain distinct. CI/CD Workflow owns
  current local aggregate and retained remote jobs. An authenticated scoped
  exception may permit integration without hosted success; preserve actual
  failures and do not claim server-side enforcement or bypass protection.

### 4. Merge and synchronization

- Use squash merge for ordinary feature, fix, refactor, and documentation PRs.
- Use squash merge for a release promotion PR as well. `main` is the clean
  release-template branch, so the reviewed `release-prep` output enters it as
  one commit rather than as the release branch's working history.
- Preserve hotfix identity with the repository-approved merge strategy, then
  open a focused PR carrying the reusable fix from `main` to `dev`.
- Do not force-push, bypass hooks with `--no-verify`, auto-approve, auto-merge,
  or push directly to a protected branch.
- Do not blanket-merge `main` back into `dev` when doing so would restore
  release-skeleton deletions; synchronize only reusable deltas.

### 5. Worktree and incomplete-work handling

Before cleanup, inspect `git status`, the active branch, and whether the
checkout is a normal repository or worktree. Preserve host-managed, unknown,
or concurrently owned worktrees. Remove or discard work only with explicit
approval that names the exact branch and path.

Incomplete but valuable work remains in its worktree and is recorded in the
owning Spec Task or PR. Do not create WIP commits or merge incomplete work
unless the user explicitly requests that workflow.

### 6. Required checks

Verification has one owner at each stage. The table allocates different
questions to their necessary inputs and trust boundaries; it does not reuse an
unproven PASS from another run. [Quality Standards](./quality-standards.md)
owns applicability, current-input evidence and the document-only scope. The
canonical profile registry owns exact leaf membership.

| Point | Required check |
| --- | --- |
| Before execution | Record purpose, changed surfaces, prerequisite plan, actual resource constraints and cancellation/failure handling in the owning Task; no work deadline or verification-reserve approval |
| While authoring | Meaningful affected negative/boundary regressions for changed behavior; the explicit regression profile supplies broader acceptance only when that scope or unknown impact requires it |
| Local ordinary Markdown authoring | Common read-only diff hygiene plus profile/shape, document relationships, links and lifecycle checks; no implementation regressions solely because prose changed |
| Commit | Always-run changed-impact check with `python3 scripts/validation/cli.py --profile changed --base HEAD --stage commit`; final-index lint/format is read-only on staged bytes/configuration, and changes require explicit writer then restaging |
| Commit message | Existing Commitizen hook using `.cz.toml`, then the separate exact generated-exception guard on the actual message file |
| Push | Commit/PR grammar, delivery metadata and current-input checks or security observations applicable to that delivery; no unconditional application suite after commit |
| Pull request to `dev` or `main` | Changed-impact verification, including selected read-only format/lint checks, using a validated PR-base-to-candidate comparison in an isolated ephemeral job, including repository-confined document links, plus independent semantic review and human integration authorization |
| Integrated `dev` or `main` push | Operational metadata and authorized release/tag operations only; no repetition of authoring or PR QA |
| Final handoff | Integrator reviews applicable final-input evidence and independent review, retains valid unchanged-input leaf results, and refreshes affected checks; unresolved impact selects the complete applicable `full` scope through `bash scripts/ws.sh validate` |
| Release preparation and publication | Stage 05 procedure; strict generated-byte verification and the committed materialized candidate's `release` profile; publication runs the selected read-only `lint-format` profile on its exact candidate before publishing |
| Applicable server build or deployment | Read-only format/lint validation of the selected candidate before build or deployment; one consuming check owner for the same purpose, inputs and trust boundary |
| Scheduled or manually invoked security | Independent purpose-specific security observations with their own prerequisites |

The authoring acceptance result belongs to the implementation change, not each
commit containing its documentation. Relevant executable or contract changes
invalidate affected evidence; run the affected checks again. A whole suite is
not repeated merely because a commit, push or handoff occurred. Archive
behavior changes include the targeted `archive-contract-tests` acceptance.

The direct authoring regression route is
`python3 scripts/validation/cli.py --profile regression`. The profile registry
owns its members. Known ordinary document changes select their applicable
document and common checks; known implementation changes use affected
regressions, while unknown authoring impact retains broader acceptance. Commit and PR fallback remains bounded to those
stages and does not schedule that suite. Current-surface final validation and
authoring regression answer separate questions; this allocation creates no
cross-invocation PASS cache.

Commit and PR stages select the affected static or contract checks for their
current inputs. Unknown classification expands to the complete applicable
stage scope or reports a blocker; it must not silently omit an obligation.
An ordinary-document-only PR selects document content checks and common
diff/style/commit observations at their existing stages; application verification
and coverage report not applicable for that impact. Common PR style checks
include code-style hygiene and Markdown linting; these do not select an
application suite. Ambiguous, authority or implementation changes retain the
conservative stage scope. An explicit
generated release candidate is a distinct input and retains strict release
verification. The stage plan identifies its base, changed paths, selected checks
and required tools before execution. Local invocations run selected checks directly and
consume no cross-invocation result cache. Repository-confined document-link
validation also applies to isolated Actions candidates; missing applicable
link checks remain incomplete evidence, not an Actions-only N/A.

The integrator applies Quality Standards' final-input evidence rule across
handoffs. Neither final handoff nor a Task receipt alone requires a new
aggregate. Actual index, history or ref changes invalidate checks that consume
those inputs even when source bytes are unchanged; refresh those checks rather
than relabeling their earlier result. Unknown impact retains the broader
applicable scope. Generated release bytes and the
materialized release tree are different inputs from the authoring tree and
require their own verification. [CI/CD Workflow](./ci-cd-workflow.md) owns
hosted trust boundaries and the single SemVer tag/Release producer.

A failed or unavailable required check remains incomplete unless the governing
authority permits a scoped, prospectively recorded exception. Preserve actual
hosted outcomes; a local result supplies no hosted PASS or permission to bypass
server protection. Historical task-specific merge exceptions stay in their
original Task and grant no standing exception to future work.

## Exceptions

A deviation must name the exact branch or commit, approving user, reason,
rollback, and reconciliation path before integration. Urgency does not
authorize an unreviewed protected-branch action or destructive worktree cleanup.

## Verification

Inspect `git status`, branch ancestry, staged diff, commit messages, PR body,
human review, and check results. Confirm ordinary progress depends on Git and
the owning Spec rather than a separate SHA ledger, then retain applicable
final-input evidence and its independent review. Record actual affected or
aggregate executions without inventing a new run for retained evidence.

## Related Documents

- [Agent Governance](../README.md)
- [Approval Boundaries](./approval-boundaries.md)
- [CI/CD Workflow](./ci-cd-workflow.md)
- [Quality Standards](./quality-standards.md)
- Operations procedures (`docs/05.operations/README.md`)

### Generated release transition proof

A main-based generated release is admitted by the normal transition hook only when explicit PROJECT_TEMPLATE_RELEASE_SOURCE identifies the current fetched origin/dev commit, HEAD matches current fetched origin/main, full history is readable and the entire candidate index exactly matches a regenerated strict release preview, including paths, bytes, modes and symlinks. The read-only check may use disposable temporary files, but must not change original documents, index, refs or worktree registrations. Its provenance result authenticates neither human consent nor source QA. The operator and separate reviewer bind the exact source/main/candidate to their actual approval and check evidence in the owning delivery Task. Without the explicit proof, ordinary type/status rules apply; malformed, stale or altered proof fails closed. No historical authoring admission or hook skip is restored. RUN-0002 owns producer invocation and the separate source, preview and committed-release validation phases.
