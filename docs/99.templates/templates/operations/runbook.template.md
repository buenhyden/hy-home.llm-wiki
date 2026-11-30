---
title: "{{TITLE}}"
version: "0.1.0"
type: "operation/runbook"
status: "draft"
owner: "{{OWNER}}"
updated: "{{UPDATED}}"
layer: "operations"
artifact_id: "{{ARTIFACT_ID}}"
---

# {{TITLE}}

## Purpose

<!-- Author prompt: 이 반복 절차가 다루는 운영 조건과 안전한 종료 결과를 설명합니다. -->

## Trigger and Preconditions

<!-- Author prompt: 실행 시점, 적용 범위, 필요한 입력과 권한, 영향 범위, 중단 조건을 명시합니다. -->

- [ ] {{PRECONDITION}}

## Procedure

<!-- Author prompt: 각 단계에 조치, 입력·권한, 기대 신호, 실패·중단 조건과 다음 담당자를 연결합니다. -->

1. {{PROCEDURE_STEP}}

## Verification

<!-- Author prompt: 실제 종료 판정, 확인 신호, 증거 위치와 인계 담당자를 명시합니다. -->

| 확인 항목 | 기대 결과 |
| --- | --- |
| <!-- Author prompt: 정확한 명령 또는 관측을 적습니다. --> | {{EXPECTED_RESULT}} |

## Recovery and Escalation

<!-- Author prompt: 현재 구현에 맞는 안전한 수정 또는 복구와 중단·상향 보고 조건을 함께 기록합니다. -->

1. {{RECOVERY_STEP}}

| 상향 보고 조건 | 대상 | 담당자 |
| --- | --- | --- |
| {{ESCALATION_CONDITION}} | {{ESCALATION_TARGET}} | {{OWNER}} |

## Related Documents

<!-- Author prompt: 적용 Policy, 변경 Spec, 관련 Runbook과 사건 기록을 상대 경로로 연결합니다. -->
