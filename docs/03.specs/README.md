---
title: "Spec Packages"
version: "6.2.2"
type: "common/readme"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# Spec Packages

## Overview

Stage 03은 현재 governed된 구현 단위인 Spec Package를 담습니다. 각 package는
관찰 가능한 contract, 구현 계획, 실행 가능한 Task, 집중된 검증 증거, 그리고
선택적인 native interface contract를 함께 유지합니다.

## Audience

소유자, 아키텍트, 구현자, 리뷰어, 운영자가 이 stage를 사용해 하나의 경계가 정해진
변경을 승인하고 검증합니다.

## Scope

Stage 03은 현재 Spec Package를 담습니다. 각 package는 `spec.md`, `plan.md`, `tasks/`와 선택적 native contract를 포함합니다. Plan은 직접 Spec을, Task는 직접 Plan을 `parent_ids`로 명명합니다. 현재 상태와 완료 증거는 [SDLC](../../.agents/governance/sdlc.md)가 정의합니다.

## Structure

승인된 Requirements와 적용 가능한 Architecture에서 시작합니다. 하나의 Spec Package를
`sdlc:spec` profile이 선언한 lifecycle을 따라 이동시킵니다. Completion에는 승인된
Task, 지속 문서로의 promotion, current-link 복구, 검증 통과가 필요합니다.

## Documents

| Path | Purpose |
| --- | --- |
| None | No direct child documents are indexed. |

## Usage

현재 package를 열 때 [Spec-Driven SDLC](../../.agents/skills/spec-driven-sdlc/SKILL.md)와 [Documentation Protocol](../../.agents/governance/documentation-protocol.md)을 확인합니다. Generation 6 Spec/Plan 상태는 승인 권한이며 실행과 완료는 Task의 증거로 계산합니다. 완료된 0146/0147은 현재 검토를 위해 남아 있습니다.

## Related Documents

- [Requirements](../01.requirements/README.md)
- [Architecture](../02.architecture/README.md)
- [Operations](../05.operations/README.md)
- [SDLC](../../.agents/governance/sdlc.md)
- [Documentation Protocol](../../.agents/governance/documentation-protocol.md)
- [Stage 99 Registry](../99.templates/registry.json)
