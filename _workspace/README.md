---
title: "Transient Support Tree"
version: "0.2.4"
type: "common/readme"
status: "active"
owner: "Governance Architect"
updated: "2026-10-08"
---
# Transient Support Tree

## Overview

이 트리는 진단(diagnostics), 미리보기(previews), 감사 결과, 디스패치 패킷, 저장소
인텔리전스 등 일시적인 작업 산출물을 보관합니다. 여기 있는 것은 어느 것도 추적되지
않고, 어느 것도 권위(authority)가 아니며, 어느 것도 증거로 남지 않습니다.

이 색인은 유일한 예외입니다. 어떤 트리가 일시적이라고 진술하는 문서 자체는 일시적인
내용이 아니므로, 이 문서는 추적되고 그 옆의 모든 것은 무시됩니다.

## Audience

저장소 명령이 산출한 결과물을 찾는 관리자, 그리고 여기서 발견한 것을 인용해도 되는지
판단하는 에이전트.

## Scope

여기서 소유하는 것: 두 개의 브랜치 루트와 그 아래 등록된 리프(leaf).

`repo-support/`는 `analysis`, `audit`, `dispatch`, `dry-run`, `intelligence`,
`previews`를 담습니다. `diagnostics/`는 `ci`, `hooks`, `validation`을 담습니다. 이
이름들을 벗어난 경로는 `python3 scripts/validation/workspace.py paths`가
거부하며, 이 명령은 이 절이 설명하는 것과 동일한 선언을 읽습니다.

여기서 소유하지 않는 것: 어떤 결정이든. 승인, 블로커, 방법론, 진행 상황, 실행
증거는 해당 결정을 소유하는 Spec Package나 적용되는 Stage 05 기록에 속합니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

이 README는 자신의 직접 하위 디렉터리만 나열합니다. 각 브랜치 아래의 개별 리프는
위 Scope 절에서 이름으로 설명합니다.

| Path | Purpose |
| --- | --- |
| `diagnostics/` | `ci`: 검증 실행 후 수집된 실패 진단 정보<br>`hooks`: 훅 실행 출력<br>`validation`: 로컬 검증 출력과 일시적 보정 루프(correction-loop) 상태 (producer: `ci`: `scripts/harness/collect-context.sh`, `.github/workflows/ai-remediation.yml`<br>`hooks`: 프로바이더 훅 런타임<br>`validation`: 검증 프로파일, `scripts/harness/correction-loop.py`) |
| `repo-support/` | `audit`: SBOM과 의존성 감사 출력<br>`dispatch`: 일시적인 거버넌스 디스패치 패킷<br>`previews`: `release-template` 아래의 릴리스 템플릿 미리보기, `docs-site` 아래의 문서 사이트 미리보기<br>`intelligence`: `intelligence/repository` 아래의 저장소 인텔리전스 아티팩트<br>`analysis`: 작업용 분석 출력<br>`dry-run`: 아무것도 변경하지 않는 리허설 출력 (producer: `audit`: `scripts/qa/generate-sbom.sh`<br>`dispatch`: `scripts/harness/dispatch-subagent.sh`<br>`previews`: `scripts/setup/prepare-release-template.sh`, `.github/workflows/ci-global.yml`, `scripts/docs/build-docs.sh`<br>`intelligence`: `scripts/harness/generate-repo-intelligence.py`<br>`analysis`: ad hoc 분석 명령<br>`dry-run`: dry-run 지원 명령) |

## Usage

이미 등록된 브랜치와 리프 아래에만 결과물을 쓰고, 새 리프를 추가할 때는 디렉터리를
만드는 대신 선언을 수정합니다. 여기에 쓰는 명령은 자신이 소유하는 프리픽스(prefix)를
선언하며, 검증은 자신의 선언과 어긋나는 결과물을 내는 명령을 보고합니다.

등록된 경로를 인용하는 typed Task의 `Verification Evidence` 표 행은 과거 실행의
관찰 기록입니다. 해당 행은 현재 출력 생성 명령의 소유권 선언으로 취급하지
않습니다. 등록되지 않은 경로, 표 밖의 명령과 실제 스크립트·워크플로 출력은
기존 경로 및 소유권 검사를 적용합니다. 기록 자체는 경로나 실행 권한을 승인하지
않습니다.

### Authority Boundary

[Documentation Protocol](../.agents/governance/documentation-protocol.md)
규칙 6이 이 트리가 무엇이고 무엇이 되어서는 안 되는지를 명시합니다.
[Data Handling](../.agents/governance/data-handling.md)이 진단 접근, 편집(redaction),
검토, 삭제를 소유합니다.

여기 있는 내용은 컨텍스트 우선순위의 가장 낮은 계층에 위치합니다. 소유 권한이 있는
현재 권위, 검토된 Stage 90 증거, 또는 검토된 프로젝트 사실과 충돌할 경우, 더 높은
계층이 우선하며 이 내용은 조정되는 대신 수정되거나 폐기됩니다.

자격 증명, 개인 키, 인증 저장소, 셸 이력, 편집되지 않은 로그, 승인되지 않은 개인
데이터는 절대 여기에 두지 않습니다. 이 트리 아래에 편집되지 않은 자격 증명이 있으면
`UNREDACTED_DIAGNOSTIC`으로 검증에 실패합니다. 보관 기간과 만료는 자동화된 검사가
없으며, 강제되는 대신 소유자가 기록으로 남깁니다.

## Related Documents

- [Documentation Protocol](../.agents/governance/documentation-protocol.md)
- [Data Handling](../.agents/governance/data-handling.md)
- [Memory and Context](../.agents/governance/memory-and-context.md)
- [Scripts and Utilities](../scripts/README.md)
