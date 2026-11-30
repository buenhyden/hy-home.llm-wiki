---
title: "Codex Runtime Surface"
version: "2.1.0"
type: "common/readme"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# Codex Runtime Surface

## Overview

이 디렉터리는 Codex 안내와 정규 Stage 00 역할별 네이티브 어댑터를 담고 있습니다.

## Audience

Codex-native 동작을 변경하는 유지 관리자, 그리고 Codex 런타임 메타데이터에서
공통 authority로 가는 로컬 경로를 해석(resolve)하는 에이전트.

## Scope

여기서 관리하는 파일은 이 안내 문서, 네이티브 원본
[role-projections.json](./role-projections.json), 생성된 `agents/*.toml`,
native 기억만 끄는 [config.toml](./config.toml)입니다. 채택 범위와
네이티브 역할의 모델·권한 경계는
[Provider Support Matrix](../.agents/governance/provider-support.md)가 소유합니다.
루트 `AGENTS.md`에서 공통 거버넌스로 진입하고, 공통 Skill과 생성 메타데이터는
[Skill catalog](../.agents/skills/README.md)에서 찾습니다. Codex Skill 탐색은
`.agents/skills/`를 사용하며 명시적 invocation을 요구합니다.

정규 역할 위임은 `spawn_agent`에 `agent_type="<role id>"`와
`fork_turns="none"` 또는 양의 정수를 지정하고, handoff 필드
(`.agents/prompts/`)를 메시지에 담습니다. 전체 기록 fork(`fork_turns` 생략
또는 `"all"`)는 부모의 agent type·모델·reasoning effort를 상속하므로
`agents/`의 역할 어댑터가 적용되지 않습니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| [role-projections.json](./role-projections.json) | 모델·effort·권한·Skill 설정과 선택 제한의 단일 네이티브 원본 |
| [agents/](./agents/) | 정규 역할별 하나의 네이티브 어댑터 |
| [config.toml](./config.toml) | `[memories]` 생성·사용을 끄는 프로젝트 설정. 다른 key는 검증에서 거부 |

## Usage

공통 역할·class·Skill 본문은 공통 소스를, Codex 모델·권한·Skill 메타데이터는
이 디렉터리의 native 원본을 변경합니다. 승인된
`python3 scripts/harness/render-provider-projections.py --write`는 네이티브
프로젝션을 재생성합니다. `--check`는 쓰기 없이 드리프트를 검증합니다. 멤버십은
공통 파일에서 오며, 중복된 카운트나 인벤토리에서 오지 않습니다.

Codex는 project hook을 지원하지만, 이 저장소는 어떤 hook store도 채택하지
않습니다. Claude 훅은 여기서 결코 재생(replay)되지 않습니다. 가장 가까운 파일의
지시문 discovery, 프로젝트 신뢰(trust), 계정 모델 액세스, 네이티브
invocation, 권한 시행은 정적 파싱과는 다른 런타임 증거를 필요로 합니다.
[Postflight](../.agents/governance/postflight.md)에 따라 영향을 받는 검증과
실제 최종 입력을 확인합니다. 인계만으로 aggregate를 추가 실행하지 않습니다.

원본의 `configured` 상태는 유지보수용 선택입니다. 생성 release와 파생 intake는
class 모델·effort와 eligibility를 비우고 `intake`로 표시합니다. 역할 발견 경로와
기존 sandbox 제한은 유지하며, 실제 모델 상속·계정 접근은 별도 관측합니다.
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
- [Root AGENTS.md](../AGENTS.md)
