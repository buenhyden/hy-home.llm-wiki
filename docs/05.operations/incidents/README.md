---
title: "Operations Incidents Index"
version: "2.3.0"
type: "common/readme"
status: "active"
owner: "SRE Ops"
updated: "2026-10-14"
---
# Operations Incidents Index

## Overview

Incident 기록은 영향, 시간 순서, 대응, 복구, 학습, 시정 조치를 보존합니다.

## Audience

- incident commander와 대응자
- 서비스, 보안, 신뢰성 소유자
- 시정 후속 조치를 책임지는 리뷰어

## Scope

이 package는 incident 증거와 그 사후 분석을 소유합니다. 반복 가능한 대응 절차는
Runbooks에 속하고, 지속적인 의무는 Policies에 속하며, 시정 구현은 active Spec
Package에 속합니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| None | No direct child documents are indexed. |

## Usage

각 incident는 `incidents/YYYY/inc-####-slug/` 폴더를 소유합니다. incident가
감지되면 `incident.md`가 그 폴더를 엽니다. 안정화 이후 사건의 위험, 복구의
중요도, 반복 가능성, 실제 사후 분석 소비자를 평가하여 postmortem 작성 여부와
그 근거·담당자를 incident의 `Follow-up`에 기록합니다. 작성하기로 한 경우
`postmortem.md`를 같은 폴더에 둡니다. postmortem은 자신의 incident 없이는
존재하지 않습니다. 판단 기준은
Template Operations SLO Policy가
소유합니다. Incident는 `artifact_id`로
`inc-YYYY-####`를 사용하고 Postmortem은 `inc-YYYY-####-PM`을 사용하며, 각각의
`component` 값은 `incident`와 `postmortem`입니다.
Incident는 미확인 원인을 단정하지 않고, 확인된 사실, severity, 영향, 역할, 시간이
기록된 chronology, 조치, 완화, 커뮤니케이션, 현재 다음 단계, 증거를 기록합니다.
Postmortem을 작성하는 경우 영향, timeline, 원인, 탐지와 대응, 학습, 시정 조치에
blameless한 언어를 사용합니다. 모든 시정 조치는 소유자, 검토·재개 조건,
tracking ID, 검증 방법을 명시합니다. 명시적으로 선택한 날짜가 있다면 실제
일정으로 기록하되 작업 허가의 전제 조건으로 취급하지 않습니다. resolved된
Incident 묶음은 postmortem 작성 결정과
필요한 경우 게시된 Postmortem, 현재 시정 작업 소유자를 확인한 뒤
`resolved/` disposition으로 이동합니다. 이동 전에 같은 사건이 실제로 재발하면
`resolved`에서 `investigating`으로 다시 열고, 기존 종결 필드는 바꾸지 않으며
재발 이유·범위를 Timeline에 기록합니다. 이동 후의 재발은 새 Incident입니다.

연도 segment는 이 저장소가 허용하는 유일한 날짜 기반 경로입니다.
`topology_controls.date_path_exceptions`는 이 package 아래에서만 이를 허용하며,
그 외 모든 문서는 날짜가 없는 안정적인 경로를 유지합니다.

아래 Documents table은 개별 기록이 아니라 연도 폴더를 색인합니다. 연도별 row는
그 해의 첫 incident가 생기면 나타납니다.

사실에 기반한 chronology를 사용하고, 비난을 피하며, 영향을 받은 범위와 증거를
보존하고, 각 시정 조치를 active owner에 연결합니다.

## Related Documents

- [Operations](../README.md)
- [Spec Packages](../../03.specs/README.md)
