---
title: "Agent Governance Hub"
version: "3.4.0"
type: "common/readme"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# Agent Governance Hub

## Overview

저장소가 소유하는 `.agents/` 디렉터리는 거버넌스 대상 AI 에이전트 작업을 위한
provider-neutral(공급자 중립) 제어 평면입니다. 과거의 물리적 Stage 00 허브를
대체하며, Stage 00은 번호가 매겨진 제품 단계가 아니라 논리적 거버넌스 책임으로
남습니다. 오직 `.agents/skills/`만 Codex 네이티브 탐색(discovery) 시맨틱스를
가집니다. 정책과 역할(role)은 자동 디렉터리 import가 아니라 명시적인 루트
지시문(root instructions)을 통해 로드됩니다.

## Audience

- 보호된 조치와 SDLC 전이(transition)를 승인하는 인간
- 정규 역할(canonical role)과 현재 권한을 선택하는 에이전트
- 런타임 어댑터, 검증, 문서 계약의 유지 관리자

## Scope

Stage 00은 공통 정책, 승인 경계(approval boundaries), 정규 역할, 공급자 경계,
거버넌스 대상 Skill, 소유자 안내와 허용된 검토 사실, 재사용 가능한 위임
계약을 소유합니다. Claude와 Codex는 네이티브 어댑터만 보유하며, 활성 범위, 태스크
상태, 승인, 실행 증거는 현재의 단일 Spec Package에 속합니다.

## Structure

[bootstrap](./governance/bootstrap.md)을 로드하고, [approval boundaries](./governance/approval-boundaries.md)를
통해 조치를 분류하고, 하나의 기본 [canonical role](./roles/README.md)을 선택한
뒤 [SDLC](./governance/sdlc.md)를 따릅니다. 거버넌스 대상 문서의 형식과
생애주기는 Stage 99 Registry (`docs/99.templates/registry.json`)를 통해
해결합니다. 최종 입력의 검증과 인계는 [Postflight](./governance/postflight.md)를
따릅니다. 인계만으로 새 aggregate 실행을 요구하지 않습니다.

## Documents

| Path | Purpose |
| --- | --- |
| [evaluations](./evaluations/) | Rubrics, datasets and run records; no instruction authority |
| [governance](./governance/) | Common policy, normative SDLC and provider support |
| [knowledge](./knowledge/) | Owner navigation and admitted reviewed facts |
| [prompts](./prompts/) | Reusable delegation and handoff input contracts |
| [roles](./roles/) | Canonical role contracts and native projection manifest |
| [skills](./skills/) | Explicit-call native procedure packages |

## Usage

하나의 관심사는 하나의 소유자를 가집니다. 정책은 의미를 소유하고, 역할은 책임을
소유하고, Skill은 재사용 가능한 절차를 소유하고, 프롬프트는 위임된 요청의
형태를 소유하고, knowledge는 소유자 안내와 허용된 사실을 보유하며, 공급자 파일은
오직 네이티브 차이만을 소유하고, Registry 프로필은 문서 형식을 소유하며,
검증기(validator)는 관측(observation)을 소유합니다. 규칙을 다른 계층에
복사하거나 편의를 위해 레거시 경로를 유지하지 않습니다. knowledge는 기존
소유자의 내용을 다시 서술하지 않으며, 프롬프트는 요청을 구속할 뿐 수신자가
할 수 있는 일을 결코 넓히지 않습니다.
공통 점검은 위에서 이름 붙인 aggregate 검증 경로를 사용해
`scripts/validation/**`를 통해 실행합니다. Provider-native 훅은 해당 공급자에만
국한되며 런타임 간에 재생(replay)되지 않습니다. MCP 통합은 명시적이고 승인된
opt-in이며, 기본으로 추적되는 서버는 없습니다.

검토된 재사용 사실은 기존 구현 또는 정책 소유자가 있으면 그곳에 남습니다.
그런 소유자가 없는 사실만 [Memory and Context](./governance/memory-and-context.md)의
승격·유효성·정정·삭제 규칙에 따라 common knowledge의 현재 기록으로 둘 수
있습니다. 필요한 출처 증거는 Stage 90에 남기며, 현재 사실 본문이나 Task 상태를
여러 곳에 복제하지 않습니다. 지도와 용어집은 계속 소유자를 안내합니다.

### Areas adopted after re-review

`knowledge`와 `prompts`의 현재 범위는
[knowledge 인덱스](./knowledge/README.md)와 [prompt 인덱스](./prompts/README.md)에
있습니다. 프롬프트의 consumer는 bootstrap, scoped Skill, harness dispatch와
context collection, commit-message 경로입니다. 각 문서는 소비자를 명시하고,
소비자가 사라지면 사용되지 않는 형식으로 남기는 대신 철회합니다.

`evaluations`는 architecture decision collection의 부분 개정으로 채택되었습니다. 기존 루브릭·데이터셋·
실행 기록의 위치만 통합하며, Agent Evaluator가 단독으로 소유합니다. 이 자료는
지시문·정책이 아니며 Stage 03의 승인·상태나 Stage 90의 검토된 증거를 대체하지
않습니다. 실행 가능한 계약 검사는 계속 `tests/`가 소유합니다.

### Areas reviewed and not adopted

아래의 각 영역은 이 루트의 후보로 검토되었으나 채택되지 않았습니다. 열(column)은
그 책임을 이미 지니고 있는 소유자, 또는 해당 영역이 통과하지 못한 consumer
테스트를 명시합니다. 이후에 채택하려면 동일한 요청의 반복이 아니라 새로운
근거(evidence)가 필요합니다.

| 영역 | 기존 소유자, 또는 실패한 소비자 테스트 |
| --- | --- |
| providers | provider support matrix, common model intent와 native projection source가 이미 support, mapping, adoption을 소유합니다 |
| rules | 현재 consumer가 없음. Claude Markdown 규칙과 Codex 실행 정책은 형식, 로딩, 권한 의미가 서로 다릅니다 |
| workflows | 실행 consumer가 없음. 재사용 가능한 절차는 Skill이 소유합니다 |
| commands | 유지하거나 이전(migrate)할 entrypoint가 존재하지 않음 |
| output-styles | 저장소 consumer가 없음. 공급자 출력 선호도는 user-scope 상태입니다 |
| agent-memory | memory 규칙이 이미 승격, 정정, 삭제, 만료를 관장합니다. 어떤 저장소도 consumer를 가지지 않습니다 |
| agent-memory-local | provider-local 상태는 이미 추적되지 않습니다(untracked) |
| external role catalogs | 정규 역할이 현재 책임을 소유합니다. 외부 본문을 별도 authority로 채택하지 않습니다. 후보 조사 출처는 Stage 90 evidence와 Git history에 남습니다 |

Skill 출처 선택은 [공통 카탈로그](./skills/README.md), 모델 접근 관측은
[Model Policy](./governance/model-policy.md), 현재 지원·채택·시행의 구분은
[Provider Support](./governance/provider-support.md)가 소유합니다. 과거 계정과
런타임 관측은 현재 설정이나 승인이 아닙니다. 사용자 전역 Skill, 메모리,
인증 상태를 이 허브가 읽거나 변경하도록 승인하지 않습니다.

### Native Projection Maintenance

[Claude](../.claude/README.md)와 [Codex](../.codex/README.md)는 각자의 네이티브
형식을 소유합니다. [공통 manifest](./roles/role-projections.json)는 간결한 역할 설명과 추상 모델
class 배정을 소유합니다. 구체 모델·effort·권한·Skill 메타데이터는 각 provider의
`role-projections.json`이 소유하며, 역할 동작과 공통 선택 의미는 각각의
정규 문서(canonical document)에 남습니다. 역할 멤버십(membership)은 역할 파일에서
오고, Skill 멤버십은 등록된 공통 Skill 패키지에서 옵니다.
읽기 전용 드리프트 탐지를 위해서는
`python3 scripts/harness/render-provider-projections.py --check`를 실행합니다.
승인된 `--write`는 공통·native source와 Stage 99 form으로부터 어댑터를 재생성합니다.
그 diff를 검토하고 두 번째 실행이 아무것도 바꾸지 않는지 검증합니다.
기본으로 채택되는 MCP 서버, 공급자 메모리, 모델 업그레이드, 추가 훅은 없습니다.

## Related Documents

- Stage 99 Registry (`docs/99.templates/registry.json`)
- Requirements (`docs/01.requirements/README.md`)
- Architecture (`docs/02.architecture/README.md`)
