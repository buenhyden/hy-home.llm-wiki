---
title: "Audits Index"
version: "0.1.4"
type: "common/readme"
status: "active"
owner: "Docs Governance"
updated: "2026-10-05"
---
# Audits Index

## Overview

이 패키지는 Stage 90의 Audit 계열을 색인합니다. Audit 패키지는 명시된 범위와
기준을, 그것을 점검하며 관찰한 증거와 함께 기록합니다. Audit 패키지가 없으면
Documents 표에는 빈 상태 행 하나만 남습니다.

## Audience

- Audit 패키지를 추가하거나 갱신하는 감사자와 증거 관리자.
- 발견 사항을 그 기준과 증거로 거슬러 추적하는 엔지니어와 리뷰어.
- Technical Writer 하에서 Audit 패키지를 작성하거나 검증하는 AI 에이전트, 색인 유지는 Docs Governance가 담당합니다.

## Scope

이 패키지는 Audit 기준과 관찰된 증거를 소유합니다. 근거 기반 연구 질문과 주장은
Research에 속하고, 스키마와 출처는 Data에 속하며, 활성 런타임 정책과
시정조치 추적은 각각의 소유 Stage에 속합니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| None | No direct child documents are indexed. |

## Usage

각 Audit 패키지는 번호가 매겨진 디렉터리
(`audits/[0-9][0-9][0-9][0-9]-<slug>/`)이며, 패키지 `README.md`와 하나 이상의
`m####-*.md` 멤버로 구성되어 패키지에 명시된 기준에 대한 발견 사항, 격차,
시정조치, 검증 상태를 기록합니다. 프로필, 식별, 라이프사이클, 섹션 형태는 오직
[Stage 99 registry](../../99.templates/registry.json)에 의해서만 정의됩니다.

## Related Documents

- [References Hub](../README.md)
- [Research](../research/README.md)
- [Data](../data/README.md)
- [Stage 99 registry](../../99.templates/registry.json)
