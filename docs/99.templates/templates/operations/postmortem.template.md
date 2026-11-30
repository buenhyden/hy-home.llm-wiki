---
title: "{{TITLE}}"
version: "0.1.0"
type: "operation/postmortem"
status: "draft"
owner: "{{OWNER}}"
updated: "{{UPDATED}}"
layer: "operations"
artifact_id: "{{ARTIFACT_ID}}"
component: "postmortem"
---

# {{TITLE}}

## Postmortem Summary

<!-- Author prompt: Link the stabilized incident; summarize impact, factual timeline, detection and response, what worked and what needs improvement. Use ISO 8601 timestamps with an explicit UTC offset. Write explanatory prose Korean-first under the Documentation Protocol language rule; keep headings, paths, commands, and identifiers as written. -->

## Root Cause and Contributing Factors

<!-- Author prompt: Identify technical and process causes without assigning personal blame. -->

## Learning and Corrective Actions

| 조치 | 담당자 | 검토·재개 조건 | 추적 ID | 검증 |
| --- | --- | --- | --- | --- |
| {{CORRECTIVE_ACTION}} | {{OWNER}} | {{REVIEW_TRIGGER}} | {{TRACKING_ID}} | {{VERIFICATION}} |

<!-- Author prompt: Link each tracking ID to owned work. For every corrective
action, name an owner, an observable review or resume trigger, tracking ID,
and verification evidence or a planned check. An explicitly chosen date may
be recorded as a literal schedule, but it is not a work-authorization gate.
Do not replace tracked actions with unchecked boxes. -->

## Related Documents

<!-- Author prompt: Link the sibling incident.md and governing Runbook or Policy. -->
