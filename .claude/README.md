---
title: "Claude Runtime Surface"
version: "1.3.0"
type: "common/readme"
status: "active"
owner: "Governance Architect"
updated: "2026-10-14"
---
# Claude Runtime Surface

## Overview

이 디렉터리는 tracked 상태인 Claude-native settings, provider-local 세션 훅,
정규 Stage 00 역할별 하나의 얇은(thin) 어댑터, 공통 Skill별 하나의 생성된
entrypoint를 담고 있습니다.

## Audience

Claude-native 동작을 변경하는 유지 관리자, 그리고 Claude 런타임 메타데이터에서
공통 authority로 가는 로컬 경로를 해석(resolve)하는 에이전트.

## Scope

여기서 소유하는 것은 [role-projections.json](./role-projections.json),
`settings.json`, `hooks/**`, `agents/*.md`, 그리고
생성된 `skills/*/SKILL.md` entrypoint입니다. 루트 `CLAUDE.md`는 공통 진입점 `AGENTS.md`,
bootstrap과 승인 정책을 직접 import합니다. `AGENTS.md`에는 provider 전용 문법이 없습니다.
네이티브 원본은 모델·effort·도구·Skill 설정과 선택 제한을 소유합니다.
생성된 역할 메타데이터는 이름, 설명과 하나의 정규 역할 경로를 가지며 모든
역할에 `tools` allowlist를 유지합니다. 그 allowlist를 생략하면
해당 역할에 모든 subagent 도구가 부여되므로, 이는 수작업으로 제거되는 대신
projected(투영) 됩니다. Skill은 명시적인 사용자 invocation을 요구하고 공통
본문을 읽습니다. 어떠한 `allowed-tools` 권한 부여나 중복 절차도 도입되지 않습니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| [role-projections.json](./role-projections.json) | 모델·effort·권한·Skill 설정과 선택 제한의 단일 네이티브 원본 |
| [settings.json](./settings.json) | Claude-native 권한(파괴적 명령·secret 파일 거부, 보호된 Git/GitHub 작업 확인, bypass 모드 비활성화), lifecycle wiring, native auto memory 비활성화 |
| [hooks/](./hooks/) | provider-local 세션 시작 라우팅 |
| [agents/](./agents/) | 정규 역할별 하나의 네이티브 어댑터 |
| [skills/](./skills/) | 공통 Skill을 읽는 explicit-call entrypoint |

## Usage

공통 역할·class·Skill 본문은 공통 소스를, Claude 모델·도구·Skill 메타데이터는
이 디렉터리의 native 원본을 변경합니다. 승인된 유지 관리 작업 중에만
`python3 scripts/harness/render-provider-projections.py --write`를 사용해
재생성합니다. `--check`는 쓰기 없이 tracked 어댑터 바이트를 비교합니다.
정규 파일명이 역할과 Skill 멤버십을 도출하며, 인벤토리를 별도로 복사하지
않습니다.

권고성(advisory) SessionStart 훅은 자신만의 저장소 루트를 사용하고, 파일명을
보고하지 않으며, 유효하지 않은 루트나 Git 조회 오류에 대해 exit 1을 반환합니다.
등록된 타임아웃은 15초로 유지됩니다. 훅 결과는 조치를 승인하지 않으며 Codex에
의해 결코 재생(replay)되지 않습니다. 직접적인 shell 테스트는 네이티브 이벤트
전달이나 신뢰(trust)를 증명하지 않습니다.
[Postflight](../.agents/governance/postflight.md)에 따라 최종 입력과 영향을 받는
검증을 확인하며, 인계만으로 aggregate를 추가 실행하지 않습니다.

원본의 `configured` 상태는 유지보수용 선택입니다. 생성 release와 파생 intake는
class 모델·effort와 eligibility를 비우고 `intake`로 표시합니다. 역할 발견 경로와
기존 도구 allowlist는 유지하며, 실제 모델 상속·계정 접근은 별도 관측합니다.
목적지 선택은 [Model Policy](../.agents/governance/model-policy.md)를 따릅니다.

### Authority Boundary

공통 정책은 [.agents](../.agents/README.md)가 소유하며, 검증된 지원 범위와
제약은 [Provider Support Matrix](../.agents/governance/provider-support.md)에
있습니다. 역할의 동작, 승인, 모델 정책, SDLC는 이 어댑터에서 비롯되지 않습니다.
provider가 생성한 컨텍스트는 일시적(transient)으로 남으며, 소유하는 Spec
Package가 현재 범위, 승인, 실패, 실행 증거를 보유합니다.
이 surface에 의해 활성화되는 provider 메모리, MCP 서버, 새 모델 매핑은 없습니다.

## Related Documents

- [Provider Support Matrix](../.agents/governance/provider-support.md)
- [Harness Governance](../.agents/governance/harness-library.md)
- [Role Routing](../.agents/governance/role-routing.md)
- [Claude root adapter](../CLAUDE.md)
