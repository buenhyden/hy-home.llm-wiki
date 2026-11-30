---
title: "Budget and Context Control"
version: "3.1.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---

# Budget and Context Control

## Purpose

Separate the consumption limits this repository actually enforces from the ones
it can only advise, so that no document claims a control that nothing applies.

## Scope

Applies to agent work in this repository: model and tool invocation, workflow
execution, retries, concurrency, context assembly, and the size of the
instruction surface an agent loads. It governs where a limit is enforced and how
an unenforced limit is recorded. It does not set prices, entitlements, or
account configuration, and it does not govern the rule sets inside a provider's
own product.

## Rules

### 1. These quantities are named separately

They are different measures and are never reported as one number:

- **Subscription usage** is the provider's own quota against an account.
- **API cost** is billed spend against a key.
- **Output tokens** are a per-response limit.
- **Context window** is a per-request input limit.
- **Instruction surface** is the byte size of the routers, policies, and role
  files an agent loads before work begins.
- **Requests and retries** count attempts, including failures; a retry ceiling
  does not cap the duration of one attempt.
- **Concurrency** counts simultaneous work, independently of request totals.
- **Elapsed time** measures an attempt, job or Task only in its named scope.
- **Task resource limits** record request/retry, concurrency, token and
  spend ceilings where applicable, each in its own unit. No work deadline,
  session time budget or final-verification reserve is required.

### 2. Distinguish configuration from observed enforcement

Record a limit's scope, enforcing owner, configured value and evidence status.
A static check of a declaration is not an observation that a hosted workflow or
native runtime applied it. The existing mechanisms are:

| Limit | Mechanism and available evidence | Boundary |
| --- | --- | --- |
| Workflow job wall-clock | `timeout-minutes` required by `scripts/validation/workflow_shape.py` | Static declaration; hosted job enforcement requires a run receipt. |
| Concurrent workflow runs | top-level `concurrency` with cancellation required for qualifying triggers by the workflow shape check | Static workflow/ref declaration; a hosted observation establishes cancellation. |
| Provider hook wall-clock | hook `timeout` in `.claude/settings.json` | Configured per invocation; direct caller-deadline tests do not prove native timeout enforcement. |
| Correction-loop stopping conditions | `scripts/harness/correction-loop.py` and its local tests | Observed only for iterations executed through that helper; it is not a wall-clock timeout engine. |

Adding a control requires an existing mechanism and scoped evidence. Name a
configured but unobserved control as such instead of promoting it to enforced.

Safety refusal is not a consumption limit. Protected-action authorization
belongs to [Approval Boundaries](./approval-boundaries.md); native deny and
sandbox declarations and observed enforcement belong to
[Provider Support](./provider-support.md). More time or spend cannot lift a
safety refusal. [Preflight](./preflight.md) resolves the environment, permission,
and actual resource constraints for required checks before execution; command variants and wrappers
must not evade either boundary.

### 3. A limit without a repository mechanism is advisory

Subscription usage, API cost, output tokens, context-window occupancy, and
total task resource consumption have no enforcement point in this repository. They are
recorded as advisory, and the advisory record names the provider account or
runtime that could enforce them. Writing an advisory limit as enforced is a
defect in the document, not a control.

The correction helper counts observations without a default correction cap,
compares failure identities and change sets, honours cancellation, and refuses
to clear a stopped observation without recording the reset. An explicit
caller-requested cap names an actual resource purpose. These checks cover only work run through
`scripts/harness/correction-loop.py`; the same conditions remain advisory for
unobserved iterations. It does not interrupt a long-running check at a deadline.
Use the approved caller or workflow timeout when one exists and record who owns
it; do not claim a new timeout mechanism from an iteration-count test.

The distinction is not decorative. The helper bounds the iterations it executes
and nothing else: it does not observe a provider's own agent loop, a session
started outside it, or an agent that corrects a failure without calling it. For
those the accountable party is still the agent running the loop, an unmet limit
is still a reporting defect in the owning Spec Task rather than a control
failure, and describing them as enforced is the document defect this rule names.

A loop must not be made to pass by weakening what it observes. The helper ends a
loop when its check command changes, and when a path the caller declared as that
check's definition changes during the loop; either way the change belongs to a
separate contract-change Task rather than to the loop's budget.

Reaching a loop limit produces a recorded outcome in the owning Spec Task that
names the last failure and the next action. A transient packet under
`_workspace/**` may project that outcome for a runtime's convenience, but the
Task is the record; the projection is not authority and is not evidence that the
outcome was recorded.

### 4. No billed call without an approved budget

A billed model or API call requires an approval that names the purpose, the
ceiling, and the stopping condition, under
[Approval Boundaries](./approval-boundaries.md). Absent that approval, complete
the local and unbilled work and record the billed step as not run, with its
owner and resume condition. Comparative evaluation that makes billed calls
needs this approval; local fixture evaluation does not establish provider usage
or spend. Record actual cost only when measured, otherwise mark it unknown.

### 5. Retry is bounded and never evasive

Record externally enforced or explicitly authorized resource limits when
applicable, including concurrency, API retry quotas or spend ceilings. No
maximum work-attempt allowance is a prerequisite for authorized local work. Technical process or network timeouts need a named
resource/safety purpose; they must not become a work deadline or reserve gate. Classify a failure before retrying. For an
approved API integration that exists, honor applicable retry guidance and
`Retry-After`, use bounded backoff with jitter, and stop at the first approved
attempt, token or cost limit. A configured technical timeout ends its invocation
without cancelling the independently authorized work. This policy introduces no API client or retry
executor. Missing tools, invalid input and unavailable authorization require a
correction or decision, not a blind repeated invocation.

A limit, quota or denial cannot be evaded by switching accounts, keys or
projects, disabling checks, or silently choosing a costlier model. A permitted
model substitution must already satisfy the model policy's approved profile.
Preserve partial results, last failure, attempts used and the next owner/action
when a retry is not allowed or the budget is exhausted.

### 6. Context is selected, not accumulated

Load the smallest set of files the current task needs, add more only when a
specific question requires it, and summarize with a link to the source rather
than by copying a body. A summary without its source is not admissible as
evidence, and copying normative text into context does not promote it.

### 7. Exhaustion and cancellation stop the affected attempt

Reaching an actual resource limit, cancellation or demonstrated lack of progress ends the affected attempt and records the state in the owning
Spec Task, whether enforcement was automatic or the operator stopped it. Return
the partial result, last failure, checks not run with owner/resume condition,
any actual remaining quota and authorization needed for the affected external
step. Output brevity cannot hide those facts; a local correction count does not
require renewed approval for already authorized work.
A stop never escalates into wider permission, a disabled check or an unapproved
retry at a higher tier.

## Exceptions

A named limit may be deferred only through the exception route in
[Approval Boundaries](./approval-boundaries.md), with an owner, compensating
control, expiry, and return condition. There is no exception to the billed-call
approval requirement or to the prohibition on evading a limit.

## Verification

Confirm every mechanism exists and each claim distinguishes configuration,
local observation and hosted/native enforcement. Check that an iteration guard
is not described as a wall-clock bound, advisory limits are not called enforced,
unapproved billed steps are not run, and the Task records the budget outcome. Run `python3 scripts/validation/delivery.py workflows` for the
workflow limits. Final-input evidence and any broader profile selection follow
[Quality Standards](./quality-standards.md) and [Postflight](./postflight.md).

## Related Documents

- [Approval Boundaries](./approval-boundaries.md)
- [Model Policy](./model-policy.md)
- [Memory and Context](./memory-and-context.md)
- [Harness Governance](./harness-library.md)
- [CI/CD Workflow](./ci-cd-workflow.md)
