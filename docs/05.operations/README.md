---
title: "Operations Hub"
version: "2.6.0"
type: "common/readme"
status: "active"
owner: "Ops Manager"
updated: "2026-10-09"
---
# Operations Hub

## Overview

Stage 05는 템플릿 워크스페이스 또는 파생 프로젝트의 실제 운영 조건에
적용하는 가이드, 정책, 절차와 사건 기록의 현재 위치입니다. 기본 템플릿에는
배포된 애플리케이션이 없으므로 이곳의 실행 절차는 저장소·CI·릴리스 템플릿
운영에 한정됩니다.

## Audience

- 운영자와 서비스 소유자
- 목표 지향 guidance를 따르는 사용자
- incident 대응자, 보안 소유자, 배포 maintainer

## Scope

각 문서의 경로·형식·상태·필수 섹션은
[Stage 99 Registry](../99.templates/registry.json)의 `operation:*` 프로필이
정합니다. 정책 의미와 실행 승인 경계는 해당 소유 문서가 정합니다.

| Family | Owns | Does not own |
| --- | --- | --- |
| Guide | 독자 목표, 사전 요구사항, 일반 사용 학습 흐름, 검증, 문제 해결; 주요 Diátaxis reader intent를 선언 | binding policy 또는 canonical emergency command sequence |
| Policy | MUST/SHOULD/MAY 의무, 금지사항, 예외, 승인, 시행, 검토 주기 | 순서가 정해진 실행 명령이나 Stage 00 agent governance |
| Runbook | 트리거된 반복 절차, 안전 경계, blast radius, 예상 signal, 검증, rollback, escalation, handoff | 제품 근거나 상시 policy 산문 |
| Incident | 사건 진행 중의 시각 기록 사실, 영향, 역할, 조치, 완화, 커뮤니케이션, 다음 단계, 증거 | 미확인 근본 원인이나 사후 판단 |
| Postmortem | 안정화 이후의 blameless 원인 분석, 학습, 추적되는 시정 조치 | 실시간 incident command나 미소유 checklist 항목 |

Requirements, 현재 architecture, change-local 작업은 각자의 stage에 남습니다.

## Structure

`guides/`는 독자 목표와 준비 흐름, `policies/`는 지속 의무,
`runbooks/`는 트리거된 반복 조치, `incidents/`는 사건별 사실과 필요할 때의
사후 분석을 보관합니다. 검증된 [Spec Packages](../03.specs/README.md)가
변경과 증거를 소유하며, 운영상의 학습은 영향을 받은 가장 이른 active
Requirement, Architecture Description 또는 ADR, 혹은 Spec Package로
되돌아갑니다.

## Documents

| Path | Purpose |
| --- | --- |
| [incidents](./incidents/) | Operations Incidents Index |

## Usage

새 작업에서는 먼저 트리거와 현재 승인 범위, 영향받은 입력, 담당자를
확인합니다. 학습과 초기 설정은 Guide, 사건 대응과 release·rollback은
해당 Runbook, 상시 의무는 Policy에서 읽습니다. 절차 실행의 기대 결과·실패
상태·다음 담당자를 소유 Task 또는 Incident 기록에 남깁니다. 문서 자체가
원격 변경, 게시, 시크릿 접근을 승인하지 않습니다.

문서를 수정할 때는 Registry 프로필과 등록된 양식을 선택하고 해당 문서에
`python3 scripts/validation/documents.py contracts --mode paths --path
<document-path>`를 적용합니다. 실제 변경 영향과 단계별 검사는
[Git Workflow](../../.agents/governance/git-workflow.md)가 정합니다. 로컬
검사, hosted 실행, 서버 설정, 사람의 승인은 각각 별도 증거입니다.

이 README는 이 디렉터리의 직접 구성원만 나열합니다. 각 Guide, Policy, Runbook은
각자의 status와 날짜를 가지며, Incidents package는 연도 폴더를 색인하기 때문에
등록된 README를 그대로 유지합니다. index generator가 Documents table을 작성하며,
직접 구성원이 없으면 표에는 빈 상태를 나타내는 한 행만 남습니다.

## Related Documents

- [Requirements](../01.requirements/README.md)
- [Architecture](../02.architecture/README.md)
- [Spec Packages](../03.specs/README.md)
- [Agent governance](../../.agents/README.md)
- [Stage 99 Registry](../99.templates/registry.json)
- [Git Workflow](../../.agents/governance/git-workflow.md)
- [Approval Boundaries](../../.agents/governance/approval-boundaries.md)
