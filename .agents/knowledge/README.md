---
title: "Common Knowledge Index"
version: "2.0.1"
type: "common/readme"
status: "active"
owner: "Governance Architect"
updated: "2026-10-05"
---
# Common Knowledge Index

## Overview

이 패키지는 에이전트가 올바른 소유자를 빠르게 찾기 위해 읽는 선별된
orientation 자료와 기존 소유자가 없는 검토된 재사용 사실을 담을 수 있습니다.
지도와 용어집은 소유자를 안내하고, 사실은 출처와 유효 범위를 갖춘 하나의
현재 기록으로 유지합니다.

## Audience

세션을 시작하거나 주 역할(primary role)을 변경하는 에이전트, 그리고 어떤
관심사가 어느 소유자로 귀결되는지를 한눈에 확인해야 하는 유지 관리자.

## Scope

project map과 glossary는 기존 역할을 유지합니다. 규칙, 역할 계약, Skill 절차,
문서 형식, Task 실행 상태는 해당 소유자를 가리키며 여기로 복사하지 않습니다.
기존 구현 또는 정책 소유자가 없는 검토된 사실만
[Memory and Context](../governance/memory-and-context.md)의 요건을 충족한 뒤
등록된 knowledge 문서의 Entries에 둘 수 있습니다. Stage 90은 필요한 출처
증거를 담고, 동일한 현재 사실 본문을 중복해서 보유하지 않습니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| [glossary.md](./glossary.md) | Workspace Glossary |
| [project-map.md](./project-map.md) | Project Map |

## Usage

[Memory and Context](../governance/memory-and-context.md)와 [Bootstrap](../governance/bootstrap.md)이 사실 등록과 읽기 경계를 소유합니다.

## Related Documents

- [Agent Governance Hub](../README.md)
- [Agent Bootstrap Governance](../governance/bootstrap.md)
- [Memory and Context](../governance/memory-and-context.md)
- [Prompt Contracts](../prompts/README.md)
- Stage 90 References (`docs/90.references/README.md`)
