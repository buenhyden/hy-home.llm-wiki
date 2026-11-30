---
title: "Architecture Hub"
version: "2.11.0"
type: "common/readme"
status: "active"
owner: "System Architect"
updated: "2026-10-05"
---

# Architecture Hub

## Overview

Stage 02는 현재 Architecture Description과, workspace를 여전히 지배하는 소수의
지속적인 decision을 소유합니다.

## Audience

구조적 경계와 그 결과를 평가하는 아키텍트, Spec 작성자, runtime maintainer, 리뷰어,
agent가 대상입니다.

## Scope

`descriptions/`는 현재 view와 requirement disposition을 소유합니다. `decisions/`는
지속적인 선택을 소유합니다. superseded된 본문과 구현 이력은 active decision log에
남지 않습니다.

## Structure

승인되었거나 active한 [Requirements](../01.requirements/README.md)에서 시작하고,
구조적이거나 지속적인 선택일 때만 Stage 02를 변경하며,
[Spec Package](../03.specs/README.md)를 통해 경계가 정해진 작업을 실행합니다.

## Documents

| Path | Purpose |
| --- | --- |
| None | No direct child documents are indexed. |

## Usage

`AD-####` 또는 `ADR-####`와 짝을 이루는 `####-slug.md`를 사용합니다. 하나의
architectural concern에는 하나의 current decision만 유지하고, 양식은
[Stage 99 Registry](../99.templates/registry.json)를 통해 결정합니다.

`Documents` 표는 이 디렉터리의 직접 구성원만 안내합니다. 개별 AD와 ADR은 각
collection 디렉터리에서 찾고, 유효 상태와 대체 관계는 해당 문서와 Registry가 소유합니다.

## Related Documents


- [Requirements](../01.requirements/README.md)
- [Spec Packages](../03.specs/README.md)
- [Operations](../05.operations/README.md)
- [Documentation protocol](../../.agents/governance/documentation-protocol.md)
