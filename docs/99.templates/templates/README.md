---
title: "Template Forms"
version: "2.9.0"
type: "common/readme"
status: "active"
owner: "Docs Governance"
updated: "2026-10-08"
---
# Template Forms

## Overview

이 디렉터리는 family별로 묶인 모든 재사용 가능한 양식을 담고 있으며,
registry profile ID가 작성자가 사용할 양식을 결정합니다.

## Audience

- 작성자와 agent
- Template maintainer

## Scope

[registry](../registry.json)에서 필요한 `family:kind` profile ID를 찾은 뒤,
그 profile의 `template` asset을 복사합니다. profile ID가 authoritative한
선택을 제공하며, 양식이 위치한 하위 디렉터리는 양식을 둘러보는 사람을 위한
편의일 뿐 유지해야 할 두 번째 catalog가 아닙니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| [architecture](./architecture/) | Stage 02 양식 |
| [archive](./archive/) | Stage 98 양식 |
| [common](./common/) | README 공용 양식 |
| [governance](./governance/) | Stage 00 governance 양식 |
| [operations](./operations/) | Stage 05 양식 |
| [references](./references/) | Stage 90 양식 |
| [requirements](./requirements/) | Stage 01 양식 |
| [runtime](./runtime/) | provider runtime 양식 |
| [specs](./specs/) | Stage 03 Spec Package 양식 |

## Usage

registry가 양식을 선택합니다; 양식은 authoritative target, profile 규칙,
validator 동작을 선언하지 않습니다. validation 전에 모든 prompt를 대체하고
authoring comment를 제거합니다. Registry가 어떤 profile을 어떤 양식이
지원하는지를 기록하는 유일한 곳이므로, 이 README는 family 디렉터리만
나열하고 form-to-profile binding은 담지 않습니다. index generator가
Documents table을 작성합니다. Guide, Policy, Runbook 양식의 여섯 H2와
순서는 각각의 현행 Stage 99 profile에서 읽습니다. 양식의 `draft`는 새
사본의 시작 상태이며 현재 문서의 status를 덮어쓰지 않습니다. 작성
주석과 placeholder는 발행 전 실제 내용으로 교체합니다.

Generation 6 Spec와 Plan 양식은 승인 권한의
5개 상태만 저장합니다. 실행과 완료는 Task 증거에서 읽습니다. Task 양식은 기본 단일
Task의 `status`, local AC ID와 `Acceptance Evidence`를 제공합니다. 여러 실행 단위를 실제로 추적할 때만 `Execution Items` 표를
사용하고 frontmatter `status`를 제거합니다. `Acceptance Evidence`는 각 AC를
기존 `Verification Evidence`의 Check 이름에 연결합니다.

## Related Documents

- [Template Catalog](../README.md)
- [Document Contract Registry](../registry.json)
