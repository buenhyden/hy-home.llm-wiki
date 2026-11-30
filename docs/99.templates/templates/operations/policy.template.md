---
title: "{{TITLE}}"
version: "0.1.0"
type: "operation/policy"
status: "draft"
owner: "{{OWNER}}"
updated: "{{UPDATED}}"
layer: "operations"
artifact_id: "{{ARTIFACT_ID}}"
---

# {{TITLE}}

## Purpose

<!-- Author prompt: 통제 목적과 예방할 운영 실패를 설명합니다. -->

## Scope

<!-- Author prompt: 적용 대상, 행위자, 환경과 범위 밖 상황을 명시합니다. -->

## Controls

<!-- Author prompt: 의무, 허용 또는 금지를 한 항목에 한 규칙으로 작성하고 책임자를 연결합니다. -->

1. {{RULE}}

| 통제 | 담당자 |
| --- | --- |
| {{CONTROL}} | {{OWNER}} |

## Exceptions and Escalation

<!-- Author prompt: 예외 근거, 승인 경로, 중단 및 상향 보고 대상을 명시합니다. -->

| 예외 또는 상향 보고 조건 | 승인·보고 경로 |
| --- | --- |
| {{EXCEPTION}} | {{APPROVAL_PATH}} |

## Verification and Review

<!-- Author prompt: 필요한 증거, 확인 책임자와 변경 시 재검토 조건을 명시합니다. 순서 있는 운영 명령은 연결된 Runbook에 둡니다. -->

| 통제 확인 | 증거 | 담당자 |
| --- | --- | --- |
| <!-- Author prompt: 위의 통제 한 항목을 가리킵니다. --> | {{EVIDENCE}} | {{OWNER}} |

## Related Documents

<!-- Author prompt: 현재 변경 근거, 실행 Runbook, 승인 기록과 사건 증거를 연결합니다. -->
