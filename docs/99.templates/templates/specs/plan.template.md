---
title: "{{TITLE}}"
version: "0.1.0"
type: "sdlc/plan"
status: "draft"
owner: "{{OWNER}}"
updated: "{{UPDATED}}"
layer: "specs"
artifact_id: "{{ARTIFACT_ID}}"
parent_ids: ["{{PARENT_ID}}"]
---

# {{TITLE}}

<!-- parent_ids names exactly one current Spec. In generation 6, Plan status
records contract authority, not Task execution. Work Units have no independent
progress field. An explicitly authorized initial approved state names its
owning Task in initial_authorization and Lifecycle Authorizations. -->

## Global Constraints

<!-- Author prompt: Link the owning Spec's constraints; state only additional execution constraints here. -->

## Purpose

<!-- Author prompt: State the approved implementation strategy and outcome this Plan coordinates. -->

## Scope

<!-- Author prompt: Define in-scope outcomes, explicit non-goals, affected surfaces, and rollout boundaries. -->

## Dependencies

| Dependency | Required state | Owner | Blocking evidence |
| --- | --- | --- | --- |
| {{DEPENDENCY}} | {{REQUIRED_STATE}} | {{OWNER}} | {{ACCEPTANCE_EVIDENCE}} |

## Work Units

| Work Unit | Criteria | Work | Dependencies | Task | Verification |
| --- | --- | --- | --- | --- | --- |
| {{WORK_UNIT}} | {{CRITERIA}} | {{WORK}} | {{DEPENDENCY}} | {{TASK}} | {{VERIFICATION}} |

<!-- Each row routes work and verification to its Task; no progress or state
column is authored here. Criteria names the owning Spec's acceptance IDs. When
Task-local IDs differ, append `Task acceptance: AC-1, AC-2` to Verification while
retaining the Check labels. Each named local ID must exist in the bound Task;
all Task criteria remain independently mandatory. -->

## Verification

<!-- Author prompt: Map each work unit to exact tests, validation commands, review checkpoints, and observable pass conditions. -->

## Risks and Rollback

| Risk | Mitigation | Rollback trigger | Recovery owner |
| --- | --- | --- | --- |
| {{RISK}} | {{MITIGATION}} | <!-- Author prompt: State an observable trigger. --> | {{OWNER}} |

## Review and Handoff

<!-- Author prompt: Record approval, rollout ordering, reviewer assignments, operational handoff, and completion criteria. -->

## Promotion

<!-- Author prompt: This is the sole promotion receipt. Name every durable contract and its current Stage 00, 01, 02, or 05 owner. A Registry-realized contract names the rule delegating to Stage 99. If nothing was promoted, use one row with first cell `none`. -->

| Durable contract | Promoted to | Where |
| --- | --- | --- |
| {{DURABLE_CONTRACT}} | {{CURRENT_AUTHORITY_PATH}} | {{PLACE_INSIDE_THAT_DOCUMENT}} |

<!-- Author prompt: For a reviewed generation-6 current-authority correction
only, add the optional H2 Authority Rebase section before Related Documents.
Use exactly one Task | Receipt table row with the current review-owning Task ID
and its relative link to #authorization-and-inputs. Both affected Spec and Plan
route to the same exact receipt. Ordinary new documents omit this section.
Documentation Protocol and ADR-0034 own the meaning; the reader requires exact
baseline/candidate bytes, unchanged obligations and actual independent review.
The marker is a route, not approval or Task execution state. -->

## Related Documents

<!-- Author prompt: Link Requirements, Architecture Description or ADR, Spec, Tasks, verification evidence, and operational records. -->
