---
title: "Agent Quality and Safety Standards"
version: "4.3.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-14"
---
# Agent Quality and Safety Standards

## Purpose

Define proportional correctness, safety, review, testing, and evidence
expectations for human- and agent-produced work.

## Scope

Applies to source, tests, documents, governance, runtime adapters, automation,
operations, and the evidence used for Spec, pull-request, release, or handoff
decisions.

## Rules

### 1. Evidence follows risk and change type

Every change must have evidence for the behavior or contract it affects. Do not
manufacture coverage, TDD, deployment, security, or hosted-enforcement claims
for a surface that does not exist.

Every current Task records one `Change kind` row in its existing Authorization
and Inputs table. Use `behavior` when the Task changes executable behavior,
`documentation` when it changes only authored meaning or guidance, and
`mechanical` for a deterministic representation change that preserves meaning
and behavior. Classify the whole Task by its strongest effect; any executable
behavior change makes it `behavior`. The row names this document or another
current authority as its source. Execution items inherit the whole Task's
strongest change kind; splitting a Task into items cannot lower its evidence
obligation.

| Change type | Minimum evidence |
| --- | --- |
| Documentation or governance only | Relevant document, Registry, link, runtime, or workspace checks; review of authority conflicts |
| Implementation behavior | Reproducing or RED evidence, GREEN test result, REFACTOR review, and stack checks |
| CI or GitHub metadata | Workflow and metadata validators, local workspace check, and hosted evidence for hosted claims |
| Runtime, hook, or harness | Runtime contracts, deterministic replay where applicable, and workspace check |
| Security-sensitive | Scoped security checks, secret checks, threat/risk review, and workspace check |
| Operations | Procedure-specific verification, rollback route, and current incident or release evidence |

Applicability follows the declared project purpose and changed contract. The
base Project-Template validates its governance and delivery implementation.
Kubernetes, Docker, blog and Vault checks apply only when the corresponding
surface is active in the derived project and the changed inputs affect it.
Do not install or demand absent application tools solely to make an unrelated
stage look complete. An unavailable tool for an applicable check is incomplete
evidence, not a reason to relabel that check as not applicable.

Before work starts, record scope, prerequisites, expected commands, actual
resource constraints and cancellation/failure handling in the owning Task.
Mandatory attempt budgets or exhausted historical counters do not gate a
currently authorized handoff; explicit user cancellation and actual resource
constraints remain facts.
Do not require a work deadline, session time budget or final-verification
reserve approval. Elapsed time is an observation, not execution authority. The
non-executing profile plan exposes the selected leaves and required tools.
A changed classification or prerequisite invalidates the affected plan.

Ordinary Markdown-only changes select common diff/style/commit checks at their
existing local stages and document-content checks only. The changed route uses
this classification on any branch when current profiles are unambiguous; an
ordinary document PR does not select application tests or coverage. Local
authoring includes read-only diff whitespace checks. Local document content
checks cover four concerns: Registry profile and
shape, document relationships, links, and lifecycle/status consistency. The repository-confined document-link leaf applies in local CLI, hooks and
isolated Actions checkouts. Its source and target enumeration rejects outside
paths, unsafe links and unsupported file kinds before reading; it fetches no
network destinations. Actions presence is not an applicability exemption.
PR document checks retain profile/shape, relationships, links and lifecycle. Relationship
checks cover identity, parent and package relationships, acceptance references
and other declared document dependencies. Exact leaves belong to the profile
registry. A document serving as executable configuration, authority or generated
distribution input is classified by that role; a Markdown suffix alone cannot
exclude its affected contract checks. Common style checks include read-only
formatting and linting for the selected document inputs; they do not activate
application tests or coverage. Staged formatting/lint and delivery security
retain their separately assigned scope in
[Git Workflow](./git-workflow.md).

### 2. Testing and coverage

The base template has no application coverage obligation before a derived
project declares an implementation stack. Once a stack is active, changed core
behavior requires appropriate unit and integration tests. The project quality
owner declares the measured scope, risk, baseline, measurement environment and
line coverage threshold in its current policy or Task. No universal percentage
or stricter-only exception applies. The delivery adapter consumes the explicit
`COVERAGE_THRESHOLD` percentage; missing applicable configuration is incomplete
evidence. A passing percentage does not replace behavior-boundary proof.

Coverage evidence must contain nonempty measured line counts in XML or LCOV.
XML uses `lines-valid` and `lines-covered`; LCOV uses complete `LF` and `LH`
records. Counts must be nonnegative, covered lines cannot exceed measured
lines, and the total measured count must be positive. Any declared rate and
the configured threshold must be finite and within their percentage bounds.
Compare measured counts before rounding for display. Rate-only XML and text
percentage summaries do not establish coverage evidence.
A report the preparation step finds by search counts only when a producer
wrote it during the current run. A report already at the configured
`COVERAGE_FILE` path is taken as the caller's own artifact, so a caller must
not leave an earlier run's file there.

Implementation Tasks record RED, GREEN, and REFACTOR evidence. An exemption
must state the reason, owner, alternate evidence, and human approval. Pure
documentation work records the applicable contract checks instead of fake TDD
or coverage evidence.

Regressions, including unit tests, bind the current contract. Prefer isolated
positive and negative cases that exercise a meaningful behavior boundary.
Every permanent test or production scanner needs a current requirement or
consumer, applicable inputs, and distinct assurance. Retain a check for its
actual failure detection, not its historical presence. Evaluate these inputs
and its execution boundary before a keep, change or delete disposition.
Retire discarded-name absence assertions, completed-package live-state pins,
fixed Archive counts and live-corpus smoke tests when the selected canonical
leaf already checks their invariant. Record the retained owner and equivalent
assurance before removal; a test's age or name alone does not establish
redundancy. Preserve unique proof, tamper, recovery, lifecycle and boundary
checks, retained-provenance readers and Archive protections. Original
observations and historical evidence remain unchanged.

When the requirement itself is discontinued under current authorization,
record that disposition and remove its dedicated checker, callers and fixtures
without inventing a replacement obligation. Retired-name word bans, fixed Skill
counts and regex guesses about Archive instructions do not establish policy
meaning. Current Registry, runtime, path and Archive execution checks retain
their actual structural or behavioral contracts; they do not police arbitrary
prose. Independent semantic review owns the remaining meaning assessment.

For validator changes, measure the changed executable validator source against
the owning Task's approved coverage scope and threshold. That measurement does
not establish application coverage or reduce an applicable project threshold.

### 3. Safety baseline

- Never store credentials, tokens, private keys, auth databases, shell history,
  unredacted sensitive logs, or private personal data in tracked or generated
  workspace files.
- Do not execute destructive, external, paid, publishing, deployment, or
  protected-branch actions without the applicable approval.
- Keep tracked references portable and do not expose machine-specific paths.
- Record material assumptions, residual risk, rollback, and unavailable checks
  explicitly.
- A skipped, unavailable, or not-applicable check is not a pass.

### 4. Review quality

An actionable finding states severity, affected file and location, impact, and
a concrete remediation or blocking question. Reviewers must distinguish
observed defects from unexecuted hypotheses, reconcile duplicate findings, and
return one evidence-backed disposition.

Routine semantic verification is satisfied by **the applicable automated
checks plus an independent read-only agent review**. This covers meaning that
checks do not decide, including scope and acceptance alignment, authority
conflicts, reference meaning, claim support and residual risk. Neither a green
check nor an author's own reading supplies both parts. Independent assignment
follows [Role Activation](./role-activation.md); the existing
[Change Review](../skills/change-review/SKILL.md) procedure supplies the verdict.

Do not require a person to repeat the same semantic verification after both
parts are satisfied. The accountable owner still owns corrections and any fact
promotion, modification or erasure; the reviewer returns findings and edits
nothing under review, including its Task record.

Record the actual independent findings and disposition in that Task. Do not
add a parallel mandatory QA, readiness or review layer that repeats the same
semantic obligation; a distinct required concern must name its current owner,
affected inputs and additional assurance.

Retain the reviewed subject and paths, writer and separate reviewer identity,
applicable authority and acceptance criteria, actual check results, semantic
findings, verdict, limitations and residual risk in the owning Task's existing
verification and review sections. Bind evidence to the reviewed inputs: a
revision alone is insufficient when uncommitted changes exist. A source,
authority or relevant input change invalidates the affected evidence and
requires the affected checks and semantic review again. An unchanged result
need not be repeated merely at another phase or handoff.

Missing, failed, unavailable or inconclusive required evidence and unresolved
blocking findings leave the affected review incomplete. A not-applicable check
needs its applicability reason and is never reported as a pass. Review does
not settle an unspecified requirement or grant a new scope decision; return
that decision to its authorized owner.

Semantic verification and protected-action authorization are distinct. A
review verdict, including `approve`, grants no human approval for Requirements,
Spec authorization, Git merge, deployment or any other action reserved by
[Approval Boundaries](./approval-boundaries.md). Existing user authorization
remains valid for its actual scope; this review process creates no additional
approval request. Hosted enforcement still requires its own evidence.

### 5. Verification and validation

Three words are used for three different things. A **check** is an observation
that reports a result and changes no state. A **profile** is a named set of
checks run together. The third term names the human authorization points
`SCOPE_GATE`, `AUTHORIZATION_GATE`, and `INTEGRATION_GATE`, which
[SDLC Gates](./sdlc-gates.md) owns and this document does not redefine.

A check produces evidence for verification and, where required, an authorized
person's decision at one of those authorization points; it never reaches one
itself. Adding a check therefore adds no authorization
point, and a passing profile authorizes no lifecycle transition. Every other
document routes to these two definitions, and to
[SDLC Gates](./sdlc-gates.md) for the authorization points, rather than
restating any of the three.

Verification checks conformance to a specified rule or contract. Validation
confirms that the result meets its intended stakeholder use. Commands such as
`bash scripts/ws.sh validate` provide verification despite the command name;
acceptance criteria in the owning Requirement or Spec provide the intended-use
validation basis.

A check earns verification credit only once a deliberate break has shown it
reports. A check that has never failed is an untested claim about the tree
rather than evidence about it, and passing is the state it would hold either
way. A new or changed check is proved by a seeded break against an isolated copy
of the applicable input; preserve the user working tree. The seed asserts the
specific finding rather than that some finding appeared, and a quantified check
also asserts that its input was not empty. A seed the replaced code already
reported proves a restatement, not new coverage.

A check that cannot be triggered is recorded as unreachable with the reason,
not left to look proven. Recording it keeps the untriggerable case
distinguishable from the untested one, which is the same distinction the
skipped-check rule draws for a check that did not run.

Local command output does not prove GitHub settings, hosted workflow execution,
human approval, or deployment results. Capture each claim from its actual
evidence source.

Validation composition is leaf-owned. Each leaf declares its execution form,
required and optional binaries, and applicability condition in the canonical
profile registry. Prerequisite checks derive only from the selected profile;
an optional, unavailable, or not-applicable leaf remains distinct from a pass.
Within one aggregate run, a normalized leaf identity executes at most once.
Identity follows the resolved executable and arguments or named adapter, not
only a job or profile label. The profile registry owns membership; orchestration
must not define a second set of checks.

This uniqueness rule applies within the invocation. Command or setup text
normalized across workflows does not prove duplication across jobs, events,
trust boundaries, action inputs or environment. Phase ownership and actual
input relationships determine retirement; index, PR and generated-release
observations retain their distinct purposes and required checks. Local final-index formatting/lint provides read-only feedback on staged bytes
and staged configuration. Explicit format writers are followed by restaging
and only affected rechecks. Server
PR, build and deployment checks validate the selected candidate read-only as a
final defense at their execution boundary. These distinct modes and trust
boundaries do not discharge one another; within each boundary the same purpose
and inputs have one check owner.

One invocation may share read-only preparation and parsed input only while
its repository, Git context, contract and input bytes remain the same. Such
sharing is not a cached verification verdict and must not cross invocations
or isolated fixture inputs. Unavailable preparation retains its diagnostics.

The changed-input route selects canonical leaves by declared stage, current
Registry, dependency classification and project applicability. Author input is
the worktree against an explicit Git base; commit input is the final staged
index and its configuration, and PR input is the validated candidate checkout.
The executable plan and consuming checks bind the same input. A temporary
canonical checkout may materialize staged input without mutating source/index. Unknown or
authority-changing inputs expand to the complete applicable stage scope or
stop with an actionable blocker. A stage must not silently omit checks or
expand ordinary prose into an unrelated implementation suite. Its plan explains
selection, fallback and prerequisites without executing checks. The Git
Workflow stage allocation remains the single owner of when checks run.

Local invocations run the selected canonical checks directly and consume no
persistent PASS cache. Final-input review may retain actual completed leaf
evidence whose relevant inputs remain unchanged. The owning Task records the
observed input relationship and independent review: source and candidate bytes,
validator modules, toolchain and configuration, and the Git index, history and
refs wherever that check consumes them. Compare these dependencies with the
actual final inputs; unchanged source files alone do not establish unchanged
Git-dependent evidence. Refresh affected checks after a dependency changes.
Missing or unavailable proof requires fresh execution; uncertain impact selects
the broader applicable stage scope or leaves an actionable blocker. A Task
receipt or handoff alone does not invalidate unrelated observations. This
evidence assessment neither creates a result cache nor discharges required
execution at a different stage, input or trust boundary.

A wider test result covers a narrower request only when actual completed,
successful case IDs include every requested case and the toolchain is bound.
Discovery alone proves no execution; a narrower-first run does not discharge a
wider suite, and `test` and `test:coverage` are distinct commands. This inclusion
rule does not enable validators to skip execution using a prior result.

Canonical validators remain read-only. `bash scripts/ws.sh validate` remains
the direct complete applicable current-surface `full` profile when that scope
is needed. Final handoff requires applicable final-input evidence and
independent review, not a newly executed aggregate solely because work is being
handed off or a Task receipt changed. Retain valid leaf evidence, refresh the
affected checks, and use the complete applicable scope when impact cannot be
bounded. The explicit `regression` profile owns implementation regression
separately; [Git Workflow](./git-workflow.md) owns its authoring obligation and
conservative fallback. Prerequisites derive from selected leaves, so a document
check does not require the whole regression toolchain. Generated release trees,
committed publication candidates and hosted observations retain their distinct
required verification; source evidence cannot substitute for them.

### 6. Check latency

Feedback speed is a property of where a check runs, not a target every check
must meet. Two of the numbers below are sourced and one set is this
repository's own decision; they are kept apart on purpose.

- Sourced: DORA's continuous-integration guidance states that a commit's
  automated tests should give feedback "in a few minutes", with "an upper
  limit of about 10 minutes", and that longer acceptance and performance work
  belongs in later pipeline stages rather than the commit path. The hosted
  required checks are held to that.
- Not sourced: pre-commit publishes no hook-latency figure. Any second-level
  local target here is therefore a repository decision, and is written as a
  direction rather than an enforced threshold: the commit path should stay in
  seconds, the work-unit path in tens of seconds, and the handoff path may
  take minutes.

Latency is not a check and has no threshold that fails a run. A measured
regression is recorded in the owning Spec Task with the command, the input,
and the environment, because a number taken on a different tree or a
contended host is not comparable to one that is not.

Correctness is never traded for speed. A check is not narrowed, skipped, or
moved to a later stage to meet a latency figure; it is narrowed only when the
narrower input still answers the same question.

### 7. Completion

A work unit is complete only when:

- the final diff remains within approved scope and current authority;
- required focused checks pass and their results are recorded;
- no broken link, unresolved contradiction, deprecated compatibility surface,
  tracked secret, or temporary artifact remains;
- durable conclusions are incorporated into their owning current documents;
- the owning Spec Task, risks, rollback, and handoff state reflect the result;
- the applicable postflight control passes.

Task Acceptance Criteria uses ID, Criterion and Acceptance. The latter is the
single criterion decision: pending, accepted, rejected or not-required. It is
not execution progress. Accepted still requires successful mapped checks and
independent review; a checkbox or authored word alone supplies neither. A
not-required criterion needs actual approved withdrawal or cancellation
disposition and cannot disappear from accountability. Preserve original
criterion meaning when assigning IDs or migrating a prior acceptance decision.

Task acceptance has stable local IDs and binds each required criterion to
existing, uniquely named Verification Evidence checks through the Registry's
Acceptance Evidence shape. Completion requires every mandatory criterion and
required check, plus resolved independent review. A checkbox, terminal item
state or selected passing row cannot substitute for that proof. In particular,
an unresolved required failure for the same relevant inputs remains blocking
even when another linked row passed.

Verification Evidence uses Check, Command or review, Result and Evidence.
Result is exactly NOT_RUN, PASS, FAIL, DEFER or NOT_APPLICABLE; raw output and
context belong to Evidence. Preserve existing raw result strings when migrating
them into Evidence. Acceptance uses pending, accepted, rejected or not-required
and remains distinct from results, authorization, integration and disposition.
An expected RED observation is FAIL with its reproduction context, not PASS.
A negative test that observes the rejection or error it expects passes:
record PASS and name the observed rejection in Evidence. That expected
rejection is not an open required failure.

Inside the existing Review and Completion section, a failure-resolution table
uses Failed Check, Resolution Check and Input/Scope. Each row references an
existing failed Check and a later successful Check mapped to the affected AC.
Input/Scope names that AC and explains the concrete input, tool or mode
relationship; the AC alone does not establish applicability. Missing, unrelated
or unknown resolution is unresolved. Structural checks validate the declaration;
independent review checks its historical support. A new optional row, metadata
edit or attribution alone cannot renew unchanged completion evidence.

For current Tasks whose Registry contract permits reviewed scope resolution,
an original FAIL, DEFER or NOT_RUN observation may be resolved within the same
Task by a later actual PASS for the same acceptance criterion when an explicit
applicability reason and independent scope review establish the concrete
relationship. Preserve the original observation and
its position byte-for-byte. The distinct successful scope review must follow
both observations, map to that criterion, and assess the actual inputs,
operation, role and applicable authorization. The executing owner compares
authorization with the authenticated user instruction; the reviewer supplies
an actual independent review. Neither command-label similarity nor an authored
declaration establishes equivalence or consent. Registry owns the optional
record shape and its generation boundary; structural validation checks only
shape, ordering and references. This route creates no cached PASS, waives no
mandatory check, and does not relax historical or cross-Task provenance rules.

Keep expected RED observations and historical failures with their original raw
result, command, input and time context; record the distinct successful current
evidence and explain what resolved the failure. A failure is historical only
when its input relationship and resolution are reviewable, never because its
label was changed. An expected RED result proves reproduction, not successful
acceptance. Unknown or unavailable evidence remains incomplete. Structural
checks cannot authenticate command execution, evidence truth or human consent;
independent review evaluates these claims within its stated limits.

Changing relevant scope, acceptance or input invalidates affected completion
evidence. Preserve completed Task history and open a new Task for new work;
do not reopen a completed Task to make old evidence appear current.

Completion has no time-based grace window. Obsolete active content is merged or
removed when its current replacement is ready; Git history supplies recovery.

## Exceptions

A tool-specific substitute is allowed when it checks the same changed behavior
and failure class and the owning Spec records why the normal check is
unavailable. A substitute cannot erase a failure, silently lower coverage,
waive human authorization, or claim evidence it did not produce.

## Verification

Run the narrowest affected tests first, then the profile the Git Workflow
phase table names for the point being reached.
For security-sensitive work also run `bash scripts/qa/validate-security.sh`.
Inspect the final diff and record actual pass, fail, skipped, and unavailable
outcomes in the owning Spec Task.

## Related Documents

- [Preflight](./preflight.md)
- [Postflight](./postflight.md)
- [Approval Boundaries](./approval-boundaries.md)
- [CI/CD Workflow](./ci-cd-workflow.md)
- [Formatting and Linting Ownership](./formatting-and-linting.md)
- [SDLC Gates](./sdlc-gates.md)
