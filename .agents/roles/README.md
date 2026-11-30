---
title: "Governance Roles"
version: "2.4.0"
type: "common/readme"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# Governance Roles

## Overview

이 패키지는 워크스페이스가 사용하는 현재의 정규 역할 파일들
(current canonical role files)을 담고 있습니다. 각 역할은 미션과 소유 경계
(ownership boundaries)를 하나의 현재 계약 안에 결합합니다.

## Audience

오케스트레이터, 전문 에이전트, 런타임 어댑터 유지 관리자, 그리고 리뷰어는
소유권을 선택하고 검증하기 위해 이 패키지를 사용합니다.

## Scope

역할 파일은 미션, 입력, 출력, 허용된 변경과 금지된 변경, hard stop, 그리고
handoff를 소유합니다. `.claude/agents/*.md`와 `.codex/agents/*.toml`에 있는
provider-native projections(공급자 네이티브 프로젝션)는 정규 파일명을
따르고, 자신의 네이티브 메타데이터를 보존하며, 역할 본문을 복사하지 않고 이
파일들로 라우팅합니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| [agent-evaluator.md](./agent-evaluator.md) | Agent Evaluator |
| [backend-engineer.md](./backend-engineer.md) | Backend Engineer |
| [code-reviewer.md](./code-reviewer.md) | Code Reviewer |
| [docs-governance.md](./docs-governance.md) | Docs Governance |
| [frontend-engineer.md](./frontend-engineer.md) | Frontend Engineer |
| [git-commit.md](./git-commit.md) | Git Commit |
| [governance-architect.md](./governance-architect.md) | Governance Architect |
| [infra-devops.md](./infra-devops.md) | Infra DevOps |
| [ops-manager.md](./ops-manager.md) | Ops Manager |
| [platform-engineer.md](./platform-engineer.md) | Platform Engineer |
| [product-manager.md](./product-manager.md) | Product Manager |
| [qa-inspector.md](./qa-inspector.md) | QA Inspector |
| [researcher.md](./researcher.md) | Researcher |
| [risk-manager.md](./risk-manager.md) | Risk Manager |
| [security-engineer.md](./security-engineer.md) | Security Engineer |
| [sre-ops.md](./sre-ops.md) | SRE Ops |
| [system-architect.md](./system-architect.md) | System Architect |
| [technical-writer.md](./technical-writer.md) | Technical Writer |
| [role-projections.json](./role-projections.json) | Provider-neutral role descriptions and model classes |

## Usage

[Role Activation](../governance/role-activation.md)과 [Role Routing](../governance/role-routing.md)이 역할 선택과 배정 규칙을 소유합니다.

## Related Documents

- [Role activation](../governance/role-activation.md)
- [Role routing](../governance/role-routing.md)
- [Approval boundaries](../governance/approval-boundaries.md)
- [Provider support matrix](../governance/provider-support.md)
