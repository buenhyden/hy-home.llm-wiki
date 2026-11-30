---
title: "Evaluation Surface"
version: "1.2.0"
type: "common/readme"
status: "active"
owner: "Agent Evaluator"
updated: "2026-10-07"
---
# Evaluation Surface

## Overview

이 서페이스(surface)는 워크스페이스 자체의 에이전트 지시 집합 — 역할(role), Skill, 프롬프트,
프로바이더 어댑터 — 이 선언한 대로 동작하는지 판단하는 데 쓰이는 루브릭, 데이터셋, 실행
기록을 보관합니다. 템플릿 자체의 에이전트 계약 평가가 여기의 첫 소비자이며, 파생 프로젝트는
자신이 출시하는 모델 또는 에이전트 동작의 평가를 같은 서페이스에 추가합니다. 현재
`agent-contract-rubrics.json`, `agent-contract-datasets.json`,
`agent-contract-runs.json`은 템플릿 절차의 버전별 평가와 미실행 조건을 기록합니다.

## Audience

이 서페이스를 소유하는 Agent Evaluator, 이 서페이스가 채점하는 역할들, 평가 자료를 추가하는
파생 프로젝트의 관리자, 그리고 평가 결과를 거버넌스된 증거로 인용할 수 있는지 판단하는
에이전트.

## Scope

여기서 소유하는 것: 워크스페이스 에이전트 서페이스의 평가. 루브릭은 평가 대상 서페이스가
무엇을 산출해야 하는지와 합격과 실패를 가르는 임계값을 명시하고, 데이터셋은 사례를
제공하며, 실행 기록은 실제로 일어난 일을 보관합니다. 파생 프로젝트는 인테이크(intake)
단계에서 스택을 선언할 때, 자신이 출시하는 동작에 대해 동일한 세 가지를 추가합니다.

여기서 소유하지 않는 것: 저장소 자체의 계약 테스트(contract test)로, `tests/template_contract/`
아래에 있습니다. 그 테스트에는 선언과 실행 동작을 확인하는 검사 모두 포함될 수 있습니다.
역할 파일이 필수 섹션을 갖추었는지 확인하는 검사와, 고정된 역할 버전에 실제 입력을 주고
선언한 동작의 산출물을 기준별로 채점하는 평가는 증거의 목적과 단위가 다릅니다. 커버리지
임계값과 테스트 유형 요건은 로컬 규칙이 아니라 Stage 00 규칙입니다.

역시 여기서 소유하지 않는 것: 평가 대상 서페이스 자체. Agent Evaluator는 결함을 소유한
역할에 결과(finding)를 반환할 뿐 결코 직접 수정하지 않으며, 실패한 결과를 통과시키기 위해
루브릭이나 임계값을 완화하지 않습니다.

## Local Constraints

Agent Evaluator만 이 디렉터리의 루브릭, 데이터셋, 실행 기록을 소유합니다. 이 기록은
역할·Skill·프롬프트·어댑터가 선언한 동작에 관한 평가 증거이며, 정책, Skill 등록부,
provider 런타임 설정 또는 승인 권한이 아닙니다. 원본 루브릭·데이터셋·실행 기록은 고정된
버전과 해시를 보존합니다. 수정이 필요하면 새 버전과 선행 기록의 연결을 남기며, 이미
기록된 점수나 실패를 덮어쓰지 않습니다.

Skill 평가에서는 같은 과제의 Skill 없는 조건과 Skill 있는 조건을 비교합니다. 각 조건의
입력, 평가 대상 버전, 실행 절차, 시도 번호, 원시 응답과 도구 기록, 측정 가능한 시간·사용량을
재현 가능하게 연결하고, 사례별 criterion ID와 scorer, 부분 점수의 근거를 기록합니다.
사람이 채점하는 기준은 채점자와 calibration 절차·불일치 처리를 명시합니다. 사례별 결과를
보존한 뒤 전체 기준의 집계 방법과 임계값을 적용합니다. 사례별 점수, 기준별 평가 판정,
채점자와 채점 시점, 집계 결과와 미평가 기준은 해당 버전의 루브릭·실행 JSON에 둡니다.
소유 Spec Task에는 이 원본을 참조하여 작업 수용·증거 승격 판단과 반환한 finding을 기록하며,
점수표를 복제하지 않습니다.

현재 Documents의 아홉 JSON은 기존 평가의 실제 범위입니다. 일부 기존 실행에는
Skill 없는 기준선의 오염, 미관측 사용량, 불완전한 기준 판정이 명시되어 있습니다. 이를
깨끗한 비교나 전체 합격으로 해석하지 않습니다. 새 실행 결과는 실제 평가가 수행되고
고정된 절차를 충족했을 때만 추가합니다. 별도 harness, 결과 디렉터리 또는 사례 수는
현재 이 인벤토리의 약속이 아닙니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| [agent-contract-rubrics.json](./agent-contract-rubrics.json) | Frozen criteria, thresholds and evaluated source hashes |
| [agent-contract-datasets.json](./agent-contract-datasets.json) | Versioned direct, paraphrased, non-target and failure cases |
| [agent-contract-runs.json](./agent-contract-runs.json) | Actual local outcomes, costs, provenance and unobserved native cases |
| [agent-contract-native-rubrics.json](./agent-contract-native-rubrics.json) | Frozen package and handoff criteria and source digests before model execution |
| [agent-contract-native-datasets.json](./agent-contract-native-datasets.json) | Direct, paraphrased, non-target and paired no-Skill prompts for both providers |
| [agent-contract-native-datasets-v1.1.json](./agent-contract-native-datasets-v1.1.json) | Amended no-target-reading baseline control frozen before model calls; original version retained |
| [agent-contract-native-runs.json](./agent-contract-native-runs.json) | Automatic approval review blocked the first launch before any model call; all case scores and usage remain unobserved |
| [agent-contract-native-runs-v1.1.json](./agent-contract-native-runs-v1.1.json) | Authorized Claude and Codex calls, actual traces/usage, contaminated baselines and incomplete verdicts |
| [agent-contract-native-activation-v1.0.json](./agent-contract-native-activation-v1.0.json) | Two interactive Claude user-slash Skill expansions proved by exact new session events; historical failed probes and incomplete overall rubrics retained |

## Usage

[Agent Eval](../skills/agent-eval/SKILL.md)은 실행 절차,
[Agent Evaluator](../roles/agent-evaluator.md)는 작성 책임,
[Quality Standards](../governance/quality-standards.md)는 검증 기준을 정의합니다.
이 README의 Documents 표는 실제 구성원 파일의 색인이며 원본 기록을 대신하지 않습니다.

## Related Documents

- [Quality Standards](../governance/quality-standards.md)
- [Project Initialization Intake](../governance/project-initialization-intake.md)
- [Documentation Protocol](../governance/documentation-protocol.md)
- [Agent Evaluator](../roles/agent-evaluator.md)
- Stage 90 References (`docs/90.references/README.md`)
