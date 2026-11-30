---
title: "Documentation Hub Index"
version: "1.8.17"
type: "common/readme"
status: "active"
owner: "Docs Governance"
updated: "2026-10-05"
---
# Documentation Hub

## Overview

`docs/`는 이 workspace의 정책, SDLC evidence, 비권위 참고 자료, archive catalog,
문서 양식을 연결하는 canonical documentation hub입니다. 각 stage README는 해당 폴더의
목적과 direct member를 안내하고, 세부 규칙은 Stage 00 또는 Stage 99 catalog가
소유합니다.

## Audience

- 요구사항부터 운영까지 문서 chain을 만드는 product·engineering·operations 담당자
- document contract와 cross-link를 유지하는 documentation maintainer
- 현재 stage와 필요한 upstream evidence를 판단하는 AI agents

## Scope

이 hub는 stage topology와 package navigation을 제공합니다. 활성 정책은
저장소 루트의 `.agents/`, project evidence는 `01`, `02`, `03`, `05`, 참고 자료는 `90`,
비현재 증거와 disposition catalog는 `98.archive`,
reusable form과 registry catalog는 `99.templates`에 둡니다.
각 문서의 세부 승인 상태와 책임자는 해당 문서 frontmatter가 나타냅니다.

## Structure

```text
docs/
├── 01.requirements/      # product requirements
├── 02.architecture/      # Architecture Descriptions and decisions
├── 03.specs/             # Spec Packages with Plans, Tasks, and optional native contracts
├── 05.operations/        # guides, incident packages, policies, runbooks
├── 90.references/        # research, audits, and data evidence
├── 98.archive/           # non-current evidence and disposition catalog
└── 99.templates/         # registry, catalog, reusable forms
```

## Documents

| Path | Purpose |
| --- | --- |
| [01.requirements](./01.requirements/) | Requirements Hub |
| [02.architecture](./02.architecture/) | Architecture Hub |
| [03.specs](./03.specs/) | Spec Packages |
| [05.operations](./05.operations/) | Operations Hub |
| [90.references](./90.references/) | References Hub |
| [98.archive](./98.archive/) | Central Archive Index |
| [99.templates](./99.templates/) | Template Catalog |

## Usage

작업자는 현재 stage README와 upstream 문서를 먼저 확인하고, 새 문서는
[Document Contract Registry](./99.templates/registry.json)가 지정한
profile과 template으로 생성합니다. `01.requirements → 02.architecture → 03.specs →
05.operations` 순서를 따르며, reference나 archive는 active authority를
대체하지 않습니다.

완료된 Spec Package는 별도 disposition 승인 전까지 Stage 03에 보존합니다.
[Archive catalog](./98.archive/README.md)는 profile별 보존 방식과 현재 소유자를
안내하며, 동결된 과거 원문은 새 문서 양식에 맞추어 다시 쓰지 않습니다.

README index 갱신 범위와 문서 언어는
[Documentation Protocol](../.agents/governance/documentation-protocol.md)이 정합니다.
변경 뒤에는 `bash scripts/ws.sh validate`로 metadata, section, cross-link,
lifecycle 검사를 확인합니다.

## Related Documents

- [Common Agent Governance](../.agents/README.md)
- [Repository overview](../README.md)
- [Documentation Protocol](../.agents/governance/documentation-protocol.md)
- [Template Catalog](./99.templates/README.md)
- [Workspace commands](../scripts/README.md)
