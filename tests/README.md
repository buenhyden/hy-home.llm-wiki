---
title: "Project Test Surface"
version: "0.3.4"
type: "common/readme"
status: "active"
owner: "QA Inspector"
updated: "2026-10-09"
---
# Project Test Surface

## Overview

이 디렉터리는 저장소가 소유하는 템플릿 계약 테스트를 파생 애플리케이션의 선언된 스택이
소유하는 테스트로부터 분리합니다. 베이스 템플릿은 자신의 계약 스위트(suite)와, 애플리케이션
동작을 선언하지 않으므로 애플리케이션 테스트에 대해서는 README 경계만 함께 배포합니다.

## Audience

테스트를 배치하는 파생 프로젝트의 관리자, 그리고 실패한 검사가 어느 트리에 속하는지
판단하는 에이전트.

## Scope

여기서 소유하는 것:

- `template_contract/`: 저장소가 소유하는 거버넌스, 문서, 런타임, 딜리버리(delivery),
  설정, 참조, 프로파일, 워크스페이스 계약 테스트와 그 한정된 픽스처(fixture).
- `application/`: 스택이 선언된 뒤 파생 프로젝트의 단위, 통합, 컴포넌트, 엔드투엔드
  테스트.

두 트리는 서로 다른 이유로 실패하며 서로 바꿔 쓸 수 없습니다. 프로덕션 코드는 어느
테스트 트리도 임포트해서는 안 됩니다.

`.gitignore`는 검증기가 실행 중에 생성하는 이 디렉터리 아래의 임시 경로를 제외합니다.
그 경로들은 작업 파일일 뿐 결코 추적되지 않습니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| [template_contract](./template_contract/) | active |
| [application](./application/) | reserved |

## Usage

애플리케이션 테스트를 실행 가능하게 만드는 스택 매니페스트와 함께 `application/`
아래에 추가하고, `.github/checks/prepare-coverage.sh`가 커버리지 검사가 읽는
아티팩트를 산출하도록 둡니다. 저장소 계약 테스트는 `contract-tests` 리프(leaf)를 통해
실행하거나, `tests/template_contract/`를 기준으로 unittest discovery를 실행합니다.
인계(handoff) 전에 변경의 실제 목적과 입력에 따라 선택된 검사를 실행하고,
실행한 명령·결과·미실행 이유를 소유 Task에 기록합니다. 전체 계약 스위트는
변경된 동작이 요구하거나 영향 범위를 좁힐 수 없을 때 실행합니다.

| Family | Ownership |
| --- | --- |
| `documents/` | 레지스트리, 문서, 아키텍처, 요구사항, 운영 계약 |
| `lifecycle/` | 현재 문서 라이프사이클과 처분(disposition) 계약 |
| `diagnostics/` | 시딩된 진단 배출과 편집(redaction) 증거 |
| `profiles/` | 검증 구성, 실행, 준비도(readiness), 디스커버리 |
| `runtime/` | 에이전트 거버넌스, 프로바이더, Skill, 보안, 픽스처 권위 |
| `delivery/` | CI 워크플로와 품질 선언 계약 |
| `setup/` | 부트스트랩, 포매팅 경계, 릴리스 미리보기 계약 |
| `references/` | 참조 토폴로지와 리서치 증거 계약 |
| `workspace/` | 워크스페이스 식별자, 경로, 인벤토리, 분석기 계약 |
| `support/` | 공유 테스트 전용 헬퍼; 발견 가능한 테스트 클래스 없음 |
| `fixtures/` | 계약 테스트가 읽는 공유 픽스처 데이터; 발견 가능한 테스트 클래스 없음 |

전체 저장소 계약 스위트는 다음으로 실행합니다.

```bash
python3 -m unittest discover \
  --start-directory tests/template_contract \
  --top-level-directory . \
  --pattern 'test_*.py'
```

### Authority Boundary

[Quality Standards](../.agents/governance/quality-standards.md)가
커버리지 임계값, 필요한 테스트 유형, 건너뛰었거나 사용할 수 없는 검사는 통과가 아니라는
규칙을 소유합니다.
[Project Initialization Intake](../.agents/governance/project-initialization-intake.md)가
그 요건들이 언제부터 적용되는지를 소유합니다.

커버리지 강제는 활성 스택 매니페스트가 있어야 조건부로 적용됩니다. 파생 프로젝트가
매니페스트를 선언하기 전까지, 커버리지 검사는 통과했다고 보고하는 대신 적용되지
않았다고 보고합니다.

## Related Documents

- [Quality Standards](../.agents/governance/quality-standards.md)
- [Project Initialization Intake](../.agents/governance/project-initialization-intake.md)
- [CI/CD Workflow](../.agents/governance/ci-cd-workflow.md)
- [Scripts and Utilities](../scripts/README.md)
