---
title: "Governance Policies Index"
version: "2.1.1"
type: "common/readme"
status: "active"
owner: "Governance Architect"
updated: "2026-10-05"
---
# Governance Policies Index

## Overview

이 패키지는 자율 SDLC를 위한 현재의 규칙(rule)과 통제(control)를 담고 있습니다.
각 관심사는 하나의 소유 파일을 가지며, 삭제된 호환성 절차와 정책 사본은
리다이렉트가 아니라 Git을 통해 복구됩니다.

## Audience

거버넌스 질문을 해결하거나 강제 가능한(enforceable) 워크스페이스 계약을
변경하는 에이전트와 인간.

## Scope

규칙(rule)은 지속되는 의미를 서술합니다. 통제(control)는 그 의미를 시행
(enforcement), 증거, 예외, 검증에 결부시킵니다. 운영상의 제품 절차는 Stage
05에 속하고, 문서 형식은 Stage 99에 속하며, 실행 상태는 현재의 Spec
Package에 속합니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| [approval-boundaries.md](./approval-boundaries.md) | Approval Boundaries |
| [bootstrap.md](./bootstrap.md) | Agent Bootstrap Governance |
| [budget-and-context.md](./budget-and-context.md) | Budget and Context Control |
| [ci-cd-workflow.md](./ci-cd-workflow.md) | CI/CD Workflow Governance |
| [data-handling.md](./data-handling.md) | Data Handling |
| [design-system.md](./design-system.md) | Design System Governance |
| [documentation-protocol.md](./documentation-protocol.md) | Documentation Protocol |
| [environment-readiness.md](./environment-readiness.md) | Environment Readiness |
| [example-admissions.json](./example-admissions.json) | example-admissions.json |
| [formatting-and-linting.md](./formatting-and-linting.md) | Formatting and Linting Ownership |
| [git-workflow.md](./git-workflow.md) | Git Workflow Governance |
| [github-repository-governance.md](./github-repository-governance.md) | GitHub Repository Governance |
| [harness-library.md](./harness-library.md) | Harness Governance |
| [memory-and-context.md](./memory-and-context.md) | Memory and Context |
| [model-policy.md](./model-policy.md) | Model Policy & Reasoning Effort |
| [postflight.md](./postflight.md) | Postflight |
| [preflight.md](./preflight.md) | Preflight |
| [project-initialization-intake.md](./project-initialization-intake.md) | Project Initialization Intake |
| [provider-support.md](./provider-support.md) | Provider Support Matrix |
| [quality-standards.md](./quality-standards.md) | Agent Quality and Safety Standards |
| [role-activation.md](./role-activation.md) | Role Activation |
| [role-routing.md](./role-routing.md) | Role Routing |
| [sdlc-gates.md](./sdlc-gates.md) | SDLC Gates |
| [sdlc.md](./sdlc.md) | Autonomous SDLC |
| [standards.md](./standards.md) | AI Agent Standards |
| [template-document-lifecycle.md](./template-document-lifecycle.md) | Template Document Lifecycle and Ownership |

## Usage

정책을 추가하기 전에, 어떤 현재의 소유자도 그 규칙을 흡수할 수 없음을
증명합니다. 정책은 의미론적(semantic)으로 유지하고, 통제는 관측 가능하게
유지하며, 런타임 고유의 절차는 provider 또는 운영 surface에 유지합니다.
공통 점검에는 `bash scripts/ws.sh validate`를 통해 `scripts/validation/**`를
사용합니다. provider 어댑터는 다른 provider의 훅을 재생(replay)하지 않습니다.

### Authority Boundary

소유 파일을 다시 서술하는 대신 그 파일을 수정합니다. `sdlc.md`는 워크플로를
소유하고, `sdlc-gates.md`는 그 세 가지 전이(transition)를 소유하고,
`approval-boundaries.md`는 보호된 조치와 예외를 소유하고,
`template-document-lifecycle.md`는 current-only 보존(retention)을 소유하며,
`harness-library.md`는 provider-native 어댑터, 훅, 실행 통합(executable
integration) 제약을 소유합니다.

## Related Documents

- [Agent Governance Hub](../README.md)
- [SDLC](./sdlc.md)
- [Roles](../roles/README.md)
- [Providers](../README.md)
- Document Registry (`docs/99.templates/registry.json`)
