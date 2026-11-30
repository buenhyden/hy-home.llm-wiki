---
title: "Governed Skills Catalog"
version: "1.14.0"
type: "common/readme"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# Governed Skills Catalog

## Overview

이 패키지는 거버넌스 대상 워크스페이스 작업을 위한 좁고 재사용 가능한
절차들을 담고 있습니다.

## Audience

에이전트, 유지 관리자, 리뷰어는 실행 전에 기존 절차를 선택하고 그 소유
authority를 검증하기 위해 이 카탈로그를 사용합니다.

## Scope

이 카탈로그는 현재의 `skills/*/SKILL.md` 절차 인벤토리를 소유합니다. 공통
정책, 역할, 생애주기, 승인, 또는 provider 런타임 메커니즘은 소유하지 않습니다.
Skill은 SDLC Gate가 아닙니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| [agent-eval](./agent-eval/) | Evaluate whether an agent surface produces the behavior it declares |
| [agent-instruction-surface](./agent-instruction-surface/) | Audit and change the Stage 00 instruction authority and native adapters |
| [change-review](./change-review/) | Classify change findings by severity and issue a stated verdict |
| [ci-quality-check](./ci-quality-check/) | Diagnose quality checks and verify phase-owned execution evidence |
| [git-flow-pr-policy](./git-flow-pr-policy/) | Apply current Git and pull-request rules to a change |
| [governance-audit](./governance-audit/) | Audit governed surfaces and produce an actionable disposition |
| [ops-sop](./ops-sop/) | Produce a governed Stage 05 operational document |
| [repo-bootstrap](./repo-bootstrap/) | Initialize a project cloned from Project-Template |
| [research-brief](./research-brief/) | Run focused pre-implementation research and recommend |
| [risk-report](./risk-report/) | Score change risk with treatment, owner, and monitoring signal |
| [rule-conformance-audit](./rule-conformance-audit/) | Measure a declared rule against the corpus and history that should obey it |
| [skill-package-conformance](./skill-package-conformance/) | Verify resource closure and exact prepared package retention |
| [spec-driven-sdlc](./spec-driven-sdlc/) | Create, execute, verify, and close one Spec Package |

## Usage

[Harness Governance](../governance/harness-library.md), [Provider Support](../governance/provider-support.md), [Approval Boundaries](../governance/approval-boundaries.md)이 Skill 실행 경계를 소유합니다.

카탈로그의 trigger에 맞는 절차를 읽어 선택합니다. 공통 본문을 읽는 것과
provider-native invocation은 별개의 관측이며, native Skill 설정은 각 provider의
`role-projections.json`에서 생성됩니다. 각 절차의 입력·결과·실패 계약을 적용하되
호출자의 역할이나 승인 범위를 넓히지 않습니다. 검증은 현재 목적과 실제 입력으로
선택하고, 일반 작업 시간·시도 budget을 새 승인 요건으로 만들지 않습니다.

## Related Documents

- [Agent Governance Hub](../README.md)
- [Harness Governance](../governance/harness-library.md)
- [Approval Boundaries](../governance/approval-boundaries.md)
- Stage 99 Registry (`docs/99.templates/registry.json`)
