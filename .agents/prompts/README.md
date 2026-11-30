---
title: "Prompt Contracts Index"
version: "1.2.1"
type: "common/readme"
status: "active"
owner: "Governance Architect"
updated: "2026-10-05"
---
# Prompt Contracts Index

## Overview

이 패키지는 위임된 작업을 위한 재사용 가능한 입력·출력 합의를 담고 있습니다:
수신자에게 무엇이 주어지는지, 수신자가 무엇을 반환해야 하는지, 어떤 범위
안에서 행동할 수 있는지, 어떤 참조를 읽어야 하는지, 그리고 진행할 수 없을
때 무엇을 하는지. 프롬프트 계약은 요청의 형태이지, 정책의 내용이 아닙니다.

## Audience

작업을 subagent에게 위임하거나, 다른 런타임 또는 세션으로 작업을 넘기거나,
초안 산출물(artifact)을 요청하는 모든 역할, 그리고 그러한 요청을 구성하는
surface의 유지 관리자.

## Scope

여기서 소유하는 것은 위임(delegation)의 요청 및 응답 필드입니다. 여기서
소유하지 않는 것은 정책 본문, 역할 본문, Skill 절차, Stage 99 문서 형식입니다.
프롬프트는 자신이 의존하는 소유자를 명명하고 거기서 멈춥니다. 거버넌스 대상
문서가 산출물일 때, 프롬프트는 그 프로필의 섹션을 다시 서술하는 대신
Registry 프로필을 명명합니다.

프롬프트 계약은 요청을 구속합니다. 그것은 수신자가 할 수 있는 일을 결코
넓히지 않습니다: 그것은 수신자의 역할과 승인 경계(approval boundaries)가
결정하며, 역할이 허용하는 것보다 더 많은 것을 승인하는 것처럼 보이는 요청은
거부됩니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| [agent-handoff.md](./agent-handoff.md) | Agent Handoff Contract |
| [commit-message.md](./commit-message.md) | Commit Message Draft Contract |
| [scoped-task.md](./scoped-task.md) | Scoped Task Contract |

## Usage

[Role Activation](../governance/role-activation.md), [Approval Boundaries](../governance/approval-boundaries.md), [Agent Handoff](./agent-handoff.md)이 위임과 인계의 규칙을 소유합니다.

## Related Documents

- [Agent Governance Hub](../README.md)
- [Approval Boundaries](../governance/approval-boundaries.md)
- [Memory and Context](../governance/memory-and-context.md)
- [Governance Roles](../roles/README.md)
- [Common Knowledge Index](../knowledge/README.md)
