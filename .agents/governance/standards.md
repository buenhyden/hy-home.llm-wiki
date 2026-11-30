---
title: "AI Agent Standards"
version: "3.3.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# AI Agent Standards

## Purpose

Define the shared terminology, instruction precedence, runtime projection, and
portability rules used by every human and AI agent in this workspace.

## Scope

Applies to root routers, Stage 00 governance, provider adapters, canonical
roles and Skills, hooks, validators, and all governed SDLC artifacts.

## Rules

### 1. Authority and precedence

Use the narrowest current authority. Direct user instructions and applicable
repository instructions govern the task; Stage 00 owns reusable workspace
policy; Stage 99 owns document profiles and forms; the active Spec Package owns
execution state. Provider adapters and transient context may project those
authorities but may not redefine them.

When two current sources conflict, use the current instruction's explicit
corrective scope to amend the owning source and its affected consumers. If
authority or corrective scope is unresolved, stop only the affected mutation.
The approval classification belongs to
[Approval Boundaries](./approval-boundaries.md). Historical text, generated
output, and provider memory never override current governed documents.

### 2. Canonical vocabulary

| Term | Meaning and semantic owner |
| --- | --- |
| Requirement | Measurable stakeholder outcome or constraint; Stage 01 |
| Architecture Description | Current system structure and significant boundaries; Stage 02 |
| Architecture Decision Record (ADR) | A significant architecture choice, its context and consequences; Stage 02 |
| Spec | Approved change scope and acceptance contract; Stage 03 |
| Plan | Ordered work, dependencies, verification and rollback for one Spec; Stage 03 |
| Task | Owned execution and review evidence within that Plan; Stage 03 |
| Policy | Normative behavior and approval meaning; Stage 00 for common governance, Stage 05 for operations |
| Guide | Reader-oriented explanation or instruction for a defined purpose; the owning domain, including Stage 05 operational guidance |
| Runbook | Repeatable operational steps, checks, failure response and recovery; Stage 05 |
| Hook | Provider-native event handler for advisory context or a named check; provider wiring owns execution, not approval meaning |
| SDLC Gates | Human authorization transitions defined by `sdlc-gates.md`; executable checks provide evidence, not approval |
| Fixture | Bounded test input that distinguishes a behavior; its direct test owns the expectation |
| Role | Provider-neutral responsibility, inputs, outputs, boundaries and handoffs; Stage 00 roles |
| Agent | A runtime execution of assigned responsibility; a native role adapter declares routing but does not prove invocation or permission enforcement |
| Skill | Reusable procedure subordinate to policy; Stage 00 Skills |
| Provider | A runtime's mechanics, native schema and supported connections; Stage 00 provider contracts and native adapters |

A `Spec Package` comprises one Spec and its subordinate Plan, Tasks, and native
contracts. The Spec declares `SPEC-####` in `artifact_id`; each Plan uses one
`parent_ids` entry naming its Spec and each Task one naming its Plan. Stage 99 owns each profile's fields, allowed
states, transition graph and retention mode; vocabulary does not restate them.
The Scope Gate, Authorization Gate and Integration Gate are the SDLC
authorization transitions. Checks, validators and CI jobs produce evidence.

Superseded names, prefixes, lifecycle states, redirects, and compatibility aliases
must not be reintroduced into active authoring surfaces.

### 3. Instruction and runtime surfaces

- `AGENTS.md` is the concise workspace entrypoint. `CLAUDE.md` is a provider
  overlay, not a second policy tree.
- `.claude/**` and `.codex/**` contain authored native metadata and generated
  adapters. Each native source owns its concrete model/effort/permission/Skill
  choices; common selection intent stays in Stage 00. They link to the common
  owners instead of copying role or common policy bodies.
- Canonical roles live in `.agents/roles/*.md`. Runtime role
  files derive their identity and intent from that set.
- Governed Skills live in
  `.agents/skills/<name>/SKILL.md`. Add a Skill only when it
  owns a reusable procedure not already covered by a retained Skill or policy.
- Native hooks and provider-specific metadata may differ by runtime. Hooks stay
  provider-local, while authorization and evidence boundaries remain common.
- MCP and other executable integrations are explicit approved opt-ins; no
  tracked default server establishes common authority.

### 4. Context and evidence

Load only the authority needed for the current role and task. Durable progress,
approvals, decisions, and verification evidence belong in the active Spec
Package or applicable Stage 05 record. `_workspace/**` and provider memory are
transient and non-authoritative.

Local checks prove only the checkout behavior they executed. Hosted workflow,
repository-setting, human-approval, and deployment claims require evidence from
those respective systems.

### 5. Path and document portability

- Use repository-relative links in tracked content and lowercase kebab-case
  names for generated Markdown paths.
- Do not place machine-specific absolute paths, credentials, private data, or
  local runtime state in reusable files.
- Keep root and provider routers concise. Detailed rules belong in their single
  Stage 00 owner; document shape belongs in the Stage 99 registry and form.
- New active paths must resolve through an existing registry or runtime
  contract. Git history, not tracked compatibility copies, preserves retired
  bodies.

### 6. Shared-contract consumption

The common decision owner is `buenhyden`. Docs Governance, QA Inspector and
SRE Ops review their local document, quality and operations scopes. Consume
one approved edition from one canonical owner; do not independently publish
different meanings under the same contract ID and version. Compare the
existing portable kit and Stage 00/99 owners before choosing that source.

Before claiming adoption, the consuming Registry or manifest records actual
`contract_id`, `version`, `source_revision`, `content_digest`, `approval_ref`,
`local_adapter` and `extensions`. A proposal or missing approval stays pending
in the owning Task, rather than being installed as approved runtime policy.
Local corrective work may continue under the current instruction while a
shared decision is unresolved. One repository's local check establishes neither
another adapter's adoption nor agreement across repositories. No ordinary
work requires a network read or cross-repository QA merely to consume an
already pinned edition. Keep private execution records out of public delivery.

공동 승인본이 확인되지 않으면 접근한 원본과 확인 범위를 기록하고 최초
수립 후보를 하나만 정한다. 아직 없는 commit·digest·승인 참조를 착수
필수조건으로 요구하지 않는다. 후보 내용이 달라지면 같은 정본의 후보 판본을
올려 이전 입력과 구별한다. 실제 source commit을 만든 뒤 선언된 공통 입력의
digest를 계산하고, 실제 승인 결정은 그 판본·리비전·digest에 연결한다.
조사 SHA·파일 해시·지역 구현이나 agent verdict는 공동 승인 근거가 아니다.
후보·지역 구현·최종 판본 승인·개별 채택·전체 공동 채택은 각기 구분한다.
소비자별 경로·도구·내부 schema·native 표현과 적용성은 동일한 의미를 유지하는
지역 adapter이며, 의미가 달라지면 새로운 공통 변경 검토로 돌린다. 유지보수
소스, 생성 main 골격, 파생 초기화는 서로 다른 입력이다. 아직 채택하지 않은
파생 인스턴스에 원본 저장소의 실행 이력·승인 기록·미초기화 앱 의무를 복사해
채택 증거로 삼지 않는다. 현행 Registry는 현재 승인 근거가 있는 채택만 선언하고,
미승인 후보와 후속 결정은 소유 Task에서 추적한다.

### 7. Change discipline

Use the smallest sufficient canonical role, limit edits to approved scope, and
record handoffs when ownership changes. Parallel work requires disjoint paths or
an explicit integration owner. Do not create a generic swarm state, shadow
progress store, or frozen inventory that duplicates the canonical role, Skill,
or document source.

## Exceptions

A provider adapter may contain provider-specific syntax or metadata when the
runtime requires it. It may not weaken approval, security, lifecycle, role, or
evidence rules. A new authority surface requires an approved Architecture
Decision and matching validation.

## Verification

Run `python3 scripts/validation/runtime.py contracts`,
`python3 scripts/validation/runtime.py harness-contract`, and
`bash scripts/ws.sh validate`. Confirm runtime projections resolve to the
canonical roles and Skills, tracked links are portable, and no retired term or
duplicate authority remains in an active surface.

## Related Documents

- [Agent Governance](../README.md)
- [SDLC](./sdlc.md)
- [SDLC Gates](./sdlc-gates.md)
- [Harness Governance](./harness-library.md)
- [Documentation Protocol](./documentation-protocol.md)
- [Memory and Context](./memory-and-context.md)
