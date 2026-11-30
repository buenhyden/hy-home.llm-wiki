---
title: "{{TITLE}}"
version: "0.1.0"
type: "operation/incident"
status: "open"
owner: "{{OWNER}}"
updated: "{{UPDATED}}"
layer: "operations"
artifact_id: "{{ARTIFACT_ID}}"
component: "incident"
---

# {{TITLE}}

<!-- When status becomes resolved, add resolved_at and resolution_evidence
frontmatter scalars. resolved_at is the observed ISO 8601 timestamp with an
explicit UTC offset; resolution_evidence identifies the closure observation.
Do not turn a known date into an invented time. An actual recurrence before
the bundle moves reopens resolved to investigating: keep both fields and add the
recurrence reason and scope as a Timeline row. -->

## Incident Summary

<!-- Author prompt: Record identity, severity, detection, affected services, current next action, and communication state; roles belong in Command and Roles. Keep unconfirmed causes as hypotheses. Write explanatory prose Korean-first under the Documentation Protocol language rule; keep headings, paths, commands, and identifiers as written. -->

## Impact

- {{IMPACT}}

## Timeline

<!-- Author prompt: Use ISO 8601 timestamps with an explicit UTC offset for every event. -->

| 시각 | 확인된 사실 | 출처 |
| --- | --- | --- |
| {{TIMESTAMP}} | {{CONFIRMED_FACT}} | <!-- Author prompt: Link evidence. --> |

## Command and Roles

| 역할 | 담당자 | 인계 상태 |
| --- | --- | --- |
| 사고 지휘자 | {{OWNER}} | {{CURRENT_STATE}} |

## Response and Recovery

| 대응 조치 | 담당자 | 결과 |
| --- | --- | --- |
| {{RESPONSE_ACTION}} | {{OWNER}} | {{CURRENT_STATE}} |

## Evidence

<!-- Author prompt: Link primary logs, traces, dashboards, communications, and decision records. -->

## Follow-up

<!-- Author prompt: Record corrective actions, closure evidence, and the earliest
affected Requirements, Architecture, Change, or Operations authority. Record
the postmortem decision, accountable owner, and rationale based on incident
risk, material recovery, recurrence, and actual consumers. If a postmortem is
needed, link its owner and follow-up work; do not invent a fixed publication
deadline. -->

## Related Documents

<!-- Author prompt: Link the governing Runbook and Policy plus corrective change and Task records. -->
