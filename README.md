---
title: "Project-Template"
version: "1.5.0"
type: "common/readme"
status: "active"
owner: "Project Maintainers"
updated: "2026-10-07"
---
# Project-Template

> 언어와 프레임워크를 강제하지 않는 AI-native 프로젝트 거버넌스 템플릿.

## Overview

이 저장소(`Project-Template`)는 새 프로젝트가 복제해 사용할 수 있는 language-agnostic,
governed autonomous SDLC workspace입니다. 애플리케이션 스택 대신 문서 생명주기, AI agent
진입점, 검증 명령, Git/CI 경계, 재사용 가능한 문서 양식을 제공합니다.

파생 프로젝트는 product와 stack intake를 완료한 뒤 Stage 01 요구사항에서 시작합니다.
이 저장소의 `dev` maintenance 문서는 템플릿 자체의 변경 증거이며 새 제품의 요구사항이나
설계로 자동 승계되지 않습니다.

## Audience

- 이 템플릿에서 새 저장소를 시작하는 프로젝트 소유자
- SDLC 문서와 품질 검증을 운영하는 maintainer
- `AGENTS.md`, `CLAUDE.md`를 통해 작업하는 AI agents
- GitHub metadata, CI/CD, 보안 검증을 검토하는 운영자

## Scope

이 workspace는 다음을 제공합니다.

- `.agents/`의 governance, roles, skills와 provider adapter 경계
- Requirements → Architecture → Spec Packages → Operations의 SDLC 흐름
- `docs/90.references/`의 stable-ID 비권위 참고 자료와 연구 증거
- `docs/98.archive/`의 비현재 증거와 disposition catalog; 보존 방식은 문서 profile에 따라 적용
- `docs/99.templates/`의 문서 contract, governance, reusable forms
- `.claude/`, `.codex/` provider-native adapter와 `scripts/` validation automation
- `bash scripts/ws.sh validate`로 연결되는 local/CI 품질 검증

기본 application framework, database, deployment platform, production scaffold, 사용자
전역 설정과 credential은 범위 밖입니다. `_workspace/**`는 분석과 dry-run 같은
repo-support 임시 산출물을 격리하며 log, token, auth file, shell history 저장소가 아닙니다.

## Structure

| Path | Responsibility |
| --- | --- |
| `AGENTS.md`, `CLAUDE.md` | 지원 provider의 얇은 runtime adapter |
| `.claude/`, `.codex/` | Claude와 Codex의 provider-native runtime configuration |
| `.github/` | repository metadata, pull request 양식, CI workflow |
| `.agents/` | governance, roles, skills, provider routes를 소유하는 공통 governance 권위 |
| `docs/01.requirements/` | 숫자 경로의 단일 Requirement Package |
| `docs/02.architecture/` | 현재 architecture description과 지속적인 decision record |
| `docs/03.specs/` | Spec Package와 그 안의 Spec, Plan, Task, 선택적 native contract 및 검증 증거 |
| `docs/05.operations/` | 숫자 경로의 guide, policy, runbook과 incident/postmortem |
| `docs/90.references/` | research, audit, data package의 비권위 증거 |
| `docs/98.archive/` | 비현재 증거와 disposition catalog; 동결 원문과 metadata-only 기록의 보존 경계 |
| `docs/99.templates/` | 문서 registry, contracts, template forms |
| `scripts/` | bootstrap, validation, security, maintenance automation |
| `tests/` | 템플릿 contract test와 파생 애플리케이션 test의 경계 |
| `.agents/evaluations/` | 템플릿과 파생 프로젝트의 평가 자료; 정책 권한 없음 |
| `_workspace/README.md` | 분석과 dry-run 같은 repo-support 임시 산출물을 위한 격리된 작업 공간 |

## Usage

새 프로젝트에서는 [Project Initialization Intake](.agents/governance/project-initialization-intake.md)를
완료하고 `bash scripts/ws.sh bootstrap --dry-run ...` 결과를 검토한 뒤 실제 bootstrap을
실행합니다. 생성된 Stage 01 draft를 프로젝트 사실로 채우고, upstream 문서가 승인될 때만
다음 stage 문서를 만듭니다.

변경 작업은 [SDLC Gates](.agents/governance/sdlc-gates.md)와
[Documentation Protocol](.agents/governance/documentation-protocol.md)을 먼저 읽습니다.
비사소한 변경은 `docs/03.specs/####-*/` Spec Package와 해당 Stage 99 form에서 시작합니다.
작업 시작 전에 선택 검사와 필요한 도구를 확인합니다. 구현 변경의 최종 handoff에는
공통 전체 검증을 실행합니다.

```bash
bash scripts/ws.sh validate --profile changed --base HEAD --stage author --plan
bash scripts/ws.sh validate
```

`setup`은 사전 요건을 보고하며 도구를 설치하지 않습니다. `validate`의 기본값은
읽기 전용 `full` 검증입니다. 일반 현행 문서 변경에는
`--profile changed --base HEAD --stage author`로 profile·관계·링크·상태를 검사합니다.
구현·정책·미분류 변경은 해당 단계의 검사 집합으로 확대합니다. commit hook은
`--stage commit`, PR은 `--stage pr` 입력을 사용하며 worktree와 staged 입력을 혼동하지 않습니다.
실제 검사 구성과 사용법은 [Workspace commands](./scripts/README.md)가 안내합니다.
포맷 수정은 `bash scripts/ws.sh format`으로 명시적으로 실행하고 diff를 검토합니다.
전체 파일 hook 검사는 hook 자체나 설정을 변경했을 때 별도 입력으로 확인합니다.
같은 입력의 전체 검증을 commit·push·merge마다 반복하지 않습니다. 단계별 소유자는
[Git Workflow](.agents/governance/git-workflow.md)를 따릅니다.

CI는 workspace identity와 대상 브랜치에 따라 유지보수 원본, 배포 skeleton,
초기화된 파생 프로젝트를 구분합니다. 적용 경계는
[CI/CD Workflow](.agents/governance/ci-cd-workflow.md)를 따릅니다.
기본 템플릿의 application stack 부재는 측정된 application coverage를 의미하지 않습니다.

실제 secret은 환경 또는 secret store에서 관리하고 repository에는 placeholder 이름만 둡니다.
외부 배포나 publish는 명시적 승인과 보호된 environment 승인 요건을 통과해야 합니다.

## Related Documents

- [Workspace agent router](./AGENTS.md)
- [Documentation hub](./docs/README.md)
- [Common agent governance](.agents/README.md)
- Spec Packages (`docs/03.specs/README.md`)
- Supporting reference evidence (`docs/90.references/README.md`)
- Template Catalog (`docs/99.templates/README.md`)
- [Workspace commands](./scripts/README.md)
- [Test surface](./tests/README.md)
- [Evaluation surface](./.agents/evaluations/README.md)
- [Design system](./DESIGN.md)
