---
title: "{{TITLE}}"
version: "0.1.0"
type: "sdlc/task"
status: "draft"
owner: "{{OWNER}}"
updated: "{{UPDATED}}"
layer: "specs"
artifact_id: "{{ARTIFACT_ID}}"
parent_ids: ["{{PARENT_ID}}"]
---

# {{TITLE}}

<!-- This copy starts as a single Task, so status is present. For two or more
Execution Items, remove the frontmatter status before authoring the items;
do not add a separate Task-level execution state. parent_ids names exactly
one current Plan. When a single Task has
status cancelled, or any Execution Item is cancelled, add the closed inline
frontmatter receipt: cancellation: {"reason":"actual reason",
"authorization_ref":"actual instruction or reference",
"criteria_disposition":"AC-1 reassigned to SPEC-0001-TSK-0002 or actual approved scope change"}.
Name each cancelled ITEM ID and affected AC; do not invent approval. The item
Evidence cell points to an existing Check and grants no new permission. In
generation 6, this Task alone records actual execution; approved Spec and Plan
parents are required to start, resume, or complete execution. -->

<!-- An explicitly authorized non-default initial status uses the
initial_authorization frontmatter scalar naming its owning Task ID. In that
Task, add this section with one row per artifact and status path:

## Lifecycle Authorizations

| Artifact | Path | Approving instruction | Authority | Evidence |
| --- | --- | --- | --- | --- |
| Stable artifact ID | initial -> intermediate -> target | Actual instruction or verifiable reference | Applicable policy or delegated scope | Reviewable acceptance evidence |
-->

## Objective

<!-- Author prompt: Define one independently reviewable outcome and its explicit boundary. -->

## Authorization and Inputs

<!-- For a Task-backed cross-runtime or cross-session handoff only, put one
fenced JSON object in this section with a `handoff_assignment` member. Follow
the current Agent Handoff Contract at `.agents/prompts/agent-handoff.md` for its
fields; the external assignment supplied to the checker must equal this Task
record. Ordinary Tasks need no handoff object. Keep the single immutable input
observation in Verification Evidence as exactly:
| Baseline Git revision | `git rev-parse HEAD` | PASS | `<actual 40-character lowercase hex>` |
Replace the angle-bracket example with the observed revision. Do not add a
current-HEAD inventory or a second handoff progress record. -->

<!-- For an Archive action, add an Archive Authorization section containing the
actual historical approval record before acting. Use this key/value form:

## Archive Authorization

| Field | Value |
| --- | --- |
| Unit | One canonical retained root |
| Action | assess, reinstate-assessment, release-hold, or remove-body |
| Before | Exact assessment, availability, and hold before action |
| After | Exact assessment, availability, and hold after action |
| Actor | Authorized actor named by the approval |
| Scope | Approved unit, action, and boundary |
| Approving instruction | Actual instruction or verifiable reference |
| Authority | Applicable policy or delegated scope at this revision |

One Task may own multiple unit actions under the same owner and scope. In its
single Archive Authorization section, place each complete key/value table below
a level-three heading containing exactly that canonical retained root. Repeat
the same registered fields for each unit; do not mix a bare single table with
unit-headed tables, repeat a unit or heading, or add unknown fields. The Unit
cell must equal its heading. Each decision selects only its exact unit record
and pairs it with the matching immutable record in its prior approval commit.
This encoding keeps the historical bare single-table form readable; it grants
no additional scope or authority and does not weaken any prior-history check.

For an Archive assessment or removal action, add an Archive Decisions section
with one row per unit/action. Authorization reference is one full, reachable
approval commit and repository-relative Task path in `commit:path` form:

## Archive Decisions

| Unit | Action | Before | After | Authorization reference | Authority | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| Canonical retained root | Registered action | Exact prior triple | Exact next triple | Full approval commit:path | Policy or delegated scope | Factual reason |
-->

<!-- Author prompt: When this Task owns a reviewed generation-6 authority
correction, Authorization and Inputs contains one fenced JSON object whose sole
member is authority_rebase. Its closed fields are baseline_revision, targets,
scope, acceptance, authorization_check and independent_review_check. Each target
has path, artifact_id, baseline_sha256 and candidate_sha256. Include both regular
Spec/Plan files per affected package; scope maps each path to its actually changed
protected section names. The baseline must be a reachable full commit preceding
the correction, with valid existing completed proof and no prior rebase marker.
Only Spec Scope and Plan Scope/Global Constraints may change in this protected
comparison; Contracts, AC rows, Work Units and prior completed Task bytes stay
unchanged. The two named PASS checks map to the same Task-local AC and carry
exact JSON Evidence {"subject_sha256":"actual review seal","actor":"actual observer"}
with distinct actual observers. The seal is SHA-256 of UTF-8 compact sorted-key
JSON of the authority_rebase object, prefixed by P03-AUTHORITY-REBASE-V1 plus NUL,
then NUL, then each sorted target path plus NUL, raw candidate bytes plus NUL.
The reader checks integrity, not consent or the truth of an observation. Record
the actual operator comparison and independent review before claiming PASS.
This Task may remain ready/in-progress during review; its eventual completion
still satisfies all ordinary acceptance/evidence/review/promotion obligations.
Blocked/cancelled review owners are unavailable. Ordinary Tasks omit the object.
-->

| Input | Required state | Source |
| --- | --- | --- |
| Change kind | {{CHANGE_KIND}} <!-- Author prompt: Use exactly one of `behavior`, `documentation`, or `mechanical`. --> | [Quality Standards](../../../../.agents/governance/quality-standards.md) |
| {{INPUT}} | <!-- Author prompt: State the required state. --> | <!-- Author prompt: Link the authoritative source. --> |

## Changes

| Change | Owner | Disposition |
| --- | --- | --- |
| {{CHANGE}} | {{OWNER}} | {{DISPOSITION}} |

## Acceptance Criteria

| ID | Criterion | Acceptance |
| --- | --- | --- |
| AC-1 | {{ACCEPTANCE_CONDITION}} | pending |

<!-- Acceptance is pending, accepted, rejected, or not-required. A decision
never substitutes for required Check results or independent review. -->

## Acceptance Evidence

| Acceptance | Checks |
| --- | --- |
| AC-1 | Existing Check label |

<!-- Each required AC names unique existing Verification Evidence Check rows.
Separate multiple Check labels with semicolons. Missing, failed, unknown, or
unavailable required evidence cannot complete the Task. -->

## Verification Evidence

| Check | Command or review | Result | Evidence |
| --- | --- | --- | --- |
| <!-- Author prompt: Name the acceptance check. --> | <!-- Author prompt: Provide an exact command or review artifact. --> | NOT_RUN | {{EVIDENCE}} |

<!-- Result is NOT_RUN, PASS, FAIL, DEFER, or NOT_APPLICABLE. Keep the actual
raw output or review observation in Evidence; expected RED remains FAIL. -->

## Review and Completion

<!-- For a failed required Check resolved by later applicable evidence, record
existing Check names and an AC plus concrete input/tool/mode relationship:

| Failed Check | Resolution Check | Input/Scope |
| --- | --- | --- |
| Earlier failed Check | Later passed Check | AC-1: same affected input after correction |

Missing or unrelated resolution leaves completion unavailable. -->

<!-- Generation 6 same-Task supersession may instead use a closed JSON
Input/Scope object with exactly three nonempty string keys:
{"acceptance":"AC-1","reason":"corrected frozen input passed the applicable check","review_check":"Independent QA review"}
Retain the original FAIL, DEFER, or NOT_RUN Verification Evidence row verbatim.
The Resolution Check must name a strictly later PASS row, and review_check a
distinct still-later PASS row. Map all three Checks to the same accepted AC;
give both PASS rows actual evidence. The reader verifies order and byte-exact
retention and relative order of every prior observation against nonshallow
Git history in the canonical worktree, isolated from ambient GIT_* and
replace objects. It does
not authenticate reviewer identity or approval. Existing
plain AC-1: ... and cross-Task rules remain unchanged; JSON is same-Task only. -->

<!-- Author prompt: Record reviewer findings, remediation, final status, and parent-Plan update. Name a changed surface by its repository path. -->

## Related Documents

<!-- Author prompt: Link the parent Plan, Spec, verification evidence, changed documentation, and follow-up operational records relative to the generated target. -->
