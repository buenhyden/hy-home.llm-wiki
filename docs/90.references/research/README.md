---
title: "Research Index"
version: "0.5.9"
type: "common/readme"
status: "active"
owner: "Docs Governance"
updated: "2026-10-05"
---
# Research Index

## Overview

이 패키지는 Stage 90의 Research 계열을 색인합니다. 각 프로젝트는 검토된 증거
패키지를 선택하고, 출처와 요구사항 추적성을 잃지 않으면서 그것을 갱신합니다.

## Audience

- Research 패키지를 추가하거나 갱신하는 연구자와 증거 관리자.
- 근거 기반 주장과 인용을 소비하는 엔지니어와 리뷰어.
- Technical Writer 하에서 Research 패키지를 작성하거나 검증하는 에이전트, 색인 유지는 Docs Governance가 담당합니다.

## Scope

이 패키지는 Research 질문과 근거 기반 주장을 소유합니다. 기준과 관찰된 증거는
Audit에 속하고, 스키마와 출처는 Data에 속하며, 활성 런타임 정책은 각각의
소유 Stage에 속합니다.

Research 패키지는 질문, 출처 기록, 주장, 한계, 권고를 등록된 식별자를 통해
서로 연결합니다. 브랜치와 저장소 관찰은 증거이지, 외부 Source나 런타임 채택이
아닙니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| None | No direct child documents are indexed. |

## Usage

각 Research 패키지는 번호가 매겨진 디렉터리
(`research/[0-9][0-9][0-9][0-9]-<slug>/`)이며, 패키지 `README.md`와 하나
이상의 `m####-*.md` 멤버로 구성됩니다. 모든 멤버는 Research Questions, Method,
Sources, Claim-Source Matrix, Findings, Limitations, Recommendations,
Related Documents를 기록합니다. 프로필, 식별, 라이프사이클, 섹션 형태는 오직
Stage 99 registry에 의해서만 정의됩니다.

## Related Documents

- [References Hub](../README.md)
- [Audits](../audits/README.md)
- [Data](../data/README.md)
- [Stage 99 registry](../../99.templates/registry.json)
