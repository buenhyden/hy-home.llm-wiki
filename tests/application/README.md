---
title: "Application Test Surface"
version: "0.1.3"
type: "common/readme"
status: "active"
owner: "QA Inspector"
updated: "2026-10-05"
---
# Application Test Surface

## Overview

이 디렉터리는 파생 프로젝트가 선언한 애플리케이션 스택이 소유하는 테스트를 위해
예약되어 있습니다. 베이스 템플릿은 스택과 그 테스트 프레임워크가 존재하기 전부터
애플리케이션 경계를 명시하기 위해 이 색인을 갖추고 있습니다.

## Audience

애플리케이션 동작을 추가하는 파생 프로젝트 관리자, 그리고 어떤 테스트가 재사용 가능한
템플릿을 검증하는지 파생 애플리케이션을 검증하는지 판단하는 에이전트.

## Scope

단위(unit), 통합(integration), 컴포넌트(component), 엔드투엔드(end-to-end) 등 스택별
테스트는 프로젝트 인테이크(intake)가 런타임과 테스트 프레임워크를 선택한 뒤 여기에
속합니다.

저장소가 소유하는 템플릿 계약 테스트는 형제 트리인 `tests/template_contract/`에
속합니다. 프로덕션 코드는 두 테스트 트리 중 어느 쪽도 임포트해서는 안 되며, 템플릿 계약
테스트는 애플리케이션 테스트를 임포트해서는 안 됩니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| — | No application test is tracked in the base template |

## Usage

이 테스트들을 실행 가능하게 만드는 스택 매니페스트와 프로젝트 인테이크가 갖추어진
뒤에만 여기에 테스트를 추가합니다. 저장소 계약 테스트는 `tests/template_contract/`
아래에 유지하고, 인계(handoff) 전에 `bash scripts/ws.sh validate`를 실행합니다.

### Authority Boundary

[Quality Standards](../../.agents/governance/quality-standards.md)가
필요한 테스트 유형, 커버리지 기대치, 통과 의미론을 소유합니다.
[Project Initialization Intake](../../.agents/governance/project-initialization-intake.md)가
파생 스택이 언제 이 요건들을 활성화하는지를 소유합니다. 이 색인은 프레임워크를
선택하지도, 애플리케이션 동작을 선언하지도 않습니다.

## Related Documents

- [Project Test Surface](../README.md)
- [Quality Standards](../../.agents/governance/quality-standards.md)
- [Project Initialization Intake](../../.agents/governance/project-initialization-intake.md)
- [Scripts and Utilities](../../scripts/README.md)
