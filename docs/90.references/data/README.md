---
title: "Data Index"
version: "0.2.6"
type: "common/readme"
status: "active"
owner: "Docs Governance"
updated: "2026-10-05"
---
# Data Index

## Overview

이 패키지는 Stage 90의 Data 계열을 색인합니다. Data 패키지는 구조화된
데이터셋의 스키마와 출처를, 그것이 담는 사실과 오래된 것으로 취급되는
경계와 함께 기록합니다.

## Audience

- Data 패키지를 추가하거나 갱신하는 데이터 관리자.
- 스키마, 출처, 또는 신선도 사실을 소비하는 엔지니어와 리뷰어.
- Technical Writer 하에서 Data 패키지를 작성하거나 검증하는 AI 에이전트, 색인 유지는 Docs Governance가 담당합니다.

## Scope

이 패키지는 Data 스키마와 출처를 소유합니다. 기준과 관찰된 증거는 Audit에
속하고, 근거 기반 연구 질문과 주장은 Research에 속하며, 활성 런타임 정책은
각각의 소유 Stage에 속합니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| None | No direct child documents are indexed. |

## Usage

각 Data 패키지는 번호가 매겨진 디렉터리
(`data/[0-9][0-9][0-9][0-9]-<slug>/`)이며, 패키지 `README.md`와 하나 이상의
`m####-*.md` 멤버로 구성되어 스키마, 출처, 생성 및 갱신 명령, 저장소 사실,
신선도 경계를 기록합니다. 프로필, 식별, 라이프사이클, 섹션 형태는 오직
[Stage 99 registry](../../99.templates/registry.json)에 의해서만 정의됩니다.

## Related Documents

- [References Hub](../README.md)
- [Audits](../audits/README.md)
- [Research](../research/README.md)
- [Stage 99 registry](../../99.templates/registry.json)
