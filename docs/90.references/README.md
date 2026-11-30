---
title: "References Hub"
version: "3.7.9"
type: "common/readme"
status: "active"
owner: "Docs Governance"
updated: "2026-10-05"
---
# References

> Research, Audit, Data 증거를 위한 비권위적(non-authoritative) 참조 계층.

## Overview

`docs/90.references/`는 워크스페이스 감사, 외부 연구, 구조화된 참조
데이터에 쓰이는 Audit, Research, Data 문서 계열을 소유합니다. 현재
패키지는 Research, Audit, Data 색인을 통해 선택합니다. 그 결과는 소유
프로젝트를 위한 증거로 남을 뿐, 상속된 제품 승인이 되지는 않습니다.

Stage 90 문서는 결정을 승인하거나, 작업을 실행하거나, 활성 권한을
override하지 않습니다. Stage 00은 정책을, Stage 01은 요구사항을, Stage
02는 Architecture Description과 decision을, Stage 03은 변경 계약과 실행
증거를, Stage 05는 운영 절차를 소유합니다.

Stage 90은 구현을 인가하거나(cannot authorize implementation) 소유
권한을 대체할 수 없습니다.

## Audience

- 연구자와 증거 관리자
- 근거 기반 증거를 소비하는 엔지니어와 리뷰어
- Technical Writer 하에서 증거 패키지를 작성하는 에이전트, 색인 유지는 Docs Governance가 담당합니다

## Scope

범위에는 검토된 증거 패키지, 그 출처, 출처 정보(provenance), 한계,
신선도 기준이 포함됩니다. 각 프로젝트는 자신의 범위가 요구하는 패키지를
만듭니다.

범위 밖에는 원시 생성 색인, 활성 런타임 정책, 자신의 Spec Package
바깥에 있는 구현 계획, 사용자 또는 테넌트 설정, 시크릿, 라이브 훅 실행,
호스팅 CI 시행, 배포 상태가 포함됩니다.

## Structure

```text
90.references/
├── audits/
│   └── README.md
├── data/
│   └── README.md
├── research/
│   └── README.md
└── README.md
```

## Documents

| Path | Purpose |
| --- | --- |
| [audits](./audits/) | Audits Index |
| [data](./data/) | Data Index |
| [research](./research/) | Research Index |

## Usage

Audit는 기준과 관찰된 증거를 소유하고, Research는 질문과 근거 기반
주장을 소유하며, Data는 스키마와 출처를 소유합니다. Research 갱신은
출처 식별, 조회 일자, 증거 등급, 한계, 요구사항, 패키지 인벤토리, 교차
링크를 하나의 트랜잭션으로 갱신합니다. 정책 또는 구현 변경은 소유
stage에서 별도의 Spec을 필요로 합니다.

## Related Documents

- [Workspace router](../../AGENTS.md)
- [Research](./research/README.md)
- [Agent Governance](../../.agents/README.md)
- [Documentation Protocol](../../.agents/governance/documentation-protocol.md)
- [Git Workflow](../../.agents/governance/git-workflow.md)
- [Stage 99 Registry](../99.templates/registry.json)
