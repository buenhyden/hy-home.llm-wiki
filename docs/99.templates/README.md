---
title: "Template Catalog"
version: "3.13.0"
type: "common/readme"
status: "active"
owner: "Docs Governance"
updated: "2026-10-14"
---
# Template Catalog

## Overview

Stage 99는 registry, machine-readable schema, 재사용 가능한 문서 양식을
소유합니다. registry가 유일한 machine authority이며, 이 README는 그 profile
contract를 해석하기 위한 유일한 human-readable guide입니다.

## Audience

- 문서 maintainer
- governed 양식을 선택하는 작성자와 agent

## Scope

registry는 family, profile, path, stable identity, lifecycle class, retention
mode, Frontmatter, section, 양식 선택에 대한 유일한 authority입니다. Stage 00은
policy의 의미를 소유하며, validator는 두 번째 document-contract authority를
만들지 않고 registry를 그대로 사용합니다.

## Structure

1. 문서 경로와 복합 `type` classifier로부터 정확히 하나의 registry profile을
   결정합니다.
2. 그 profile의 `lifecycle_class`와 `stable_identity` 선언을 읽습니다.
3. profile에 등록된 양식을 복사하고 모든 prompt를 승인된 증거로 대체합니다.
4. Frontmatter, section, link, lifecycle, repository control을 검증합니다.

## Documents

| Path | Purpose |
| --- | --- |
| [contracts](./contracts/) | Registry와 Frontmatter schema 계약 |
| [registry.json](./registry.json) | registry.json |
| [templates](./templates/) | Template Forms |

## Usage

양식에 authoritative target path를 인코딩하거나 registry 규칙을 중복시키지
않습니다. registry, schema, 양식, validator, test 변경은 하나의 검토된
contract slice로 만듭니다. positive conformance case는 Registry에서
도출하고, 수동 fixture는 좁은 범위의 negative 또는 boundary mutation에만
남겨둡니다. active 문서는 결정을 위해 현재 authority를 사용하며 Archive
internals에 의존하지 않습니다.

### Provider projection contracts

공통 역할 manifest는 `provider-role-projections.schema.json`의 역할 정체성과
capability class만 기록합니다. Claude와 Codex의 각각 닫힌 native schema는
해당 provider의 모델 선택, 역할별 permission override, Skill 호출 metadata와
등록된 runtime 양식 경로를 검사합니다. `configured` 선택은 명시한 모델
metadata를 양식에 출력하고, `intake` 선택은 model/effort 줄을 생략하여
목적지 런타임이 자신의 모델 선택을 적용하도록 합니다. 두 선택 모두 등록된
역할 경로와 permission override를 유지합니다. 생성된 adapter 자체는
runtime discovery나 enforcement의 증거가 아닙니다.

### Registry-Owned Contracts

모든 profile은 `family:kind` 형태의 internal stable ID를 가집니다. 문서는
Registry가 지정한 authored `type`을 Frontmatter에 기록합니다. internal ID와
다른 경우 Registry의 `authored_type`이 그 대응을 선언합니다. loader는 target
path에서 정확한 profile을 선택한 뒤 authored type을 검사합니다. 여러 profile을
함께 지원하는 양식은 등록된 `TYPE` selector token을 가집니다. validator가
profile diagnostic을 보고하면 internal ID로 [registry.json](./registry.json)의
정확한 `profiles[]` entry를 찾습니다.

`lifecycle_class`는 `authority`, `execution`, `evidence`, `archive` 중
하나입니다. `prose_language`는 현재 profile마다 `ko-first`, `ko-preferred`,
`owner-defined`, `native` 중 하나를 명시합니다. README와 Stage 05는
`ko-first`, 사람을 위한 Stage 00 공통 문서는 `ko-preferred`입니다.
`ko-preferred`는 새로 쓰거나 수정한 설명을 한국어로 검토하되 기존 영어
본문을 일괄 재작성하도록 요구하지 않습니다. Stage 01/02/03/90의
비-README 본문은 `owner-defined`이며 해당 프로젝트 owner가 언어를
정합니다. Native 형식은 `native`이며 key, status, stable ID와 기계가
읽는 heading의 문법은 언어 선언으로 바뀌지 않습니다.

Generation 6에서 Spec와 Plan은 `authority` 문서이며 `draft`,
`in-review`, `approved`, `cancelled`, `superseded` 상태만 사용합니다.
`draft`→`in-review`/`approved`/`cancelled`, `in-review`→`approved`/
`cancelled`/`superseded`, `approved`→`in-review`/`cancelled`/`superseded`이며
나머지는 terminal입니다. `approved`는 계약의 실행 권한이고 완료 표시가
아닙니다. 재검토는 Task 사실을 보존하되 새 실행과 완료를 승인 전까지
차단합니다. 과거 generation 2/3/4와 완료된 0146/0147/0148/0150/0151/0152/0153의
본문과 상태는 당시 계약으로 읽고 바꾸지 않습니다.

Generation 6의 검토된 현재 설명 정정에 한해 Spec/Plan의 선택
`Authority Rebase` section이 같은 현재 Task receipt를 가리킵니다.
닫힌 receipt와 검토 대상 seal 문법은 Task 양식 및 실제 reader를 함께
소비합니다. 양쪽 부모의 정확한 전후 bytes, 변경 section과 도달 가능한 기준
증거를 확인하며 Contracts·AC·Work Units·기존 완료 Task를 바꾸지 않습니다.
정정의 의미·현재 지시 대조·독립 검토는 생성 skeleton에도 존재하는
[Documentation Protocol](../../.agents/governance/documentation-protocol.md)이
소유합니다. marker나 digest는 승인 또는 실행 상태가 아니며 일반 문서와
새로 생성한 문서는 이 선택 기록을 넣을 의무가 없습니다.

Plan은 정확히 하나의 Spec, Task는 정확히 하나의 Plan을 `parent_ids` 배열로
가리킵니다. 둘 다 경로에서 계산한 자신의 `artifact_id`를 선언하며 Task가
별도의 `spec_id`를 작성하지 않습니다. Task의 공통 metadata 여섯 key는
그대로 필수입니다. `status`는 profile에서 선택 사항이지만 단일 Task에는
필수이고, `Execution Items`가 있는 Task에는 금지됩니다. 여러 item은 Task의
owner, scope, change kind와 권한을 공유합니다. 각 AC의 단일 수용 판단은
`Acceptance Criteria` 표에, 검증 Check 연결은 `Acceptance Evidence` 표에
기록합니다. `Verification Evidence`는 `Check | Command or review | Result |
Evidence` 네 열을 사용하며 Result는 닫힌 enum으로 기록합니다. 이전 관찰의
원문은 Evidence에 남깁니다. 취소된 item이 있으면 닫힌 Task `cancellation`
object의 `reason`, `authorization_ref`, `criteria_disposition`에 사유,
권한, 영향을 받은 ITEM/AC와 실제 재배정 또는 범위 변경 처분을 기록합니다.
Registry와 schema는 구조를 검사하며 증거의 진실과 승인 출처는 별도 검토합니다.
Generation 6의 같은 Task에서 이전 `FAIL`, `DEFER`, `NOT_RUN` 관찰을 후속
증거로 종결할 때는 원래 `Verification Evidence` 행을 그대로 보존합니다. 후속
`PASS`와 독립 검토 `PASS`를 각각 다른 Check 행으로 뒤에 기록하고, 세 Check를
같은 accepted AC의 `Acceptance Evidence`에 연결합니다. `Review and Completion`
표의 `Input/Scope`에는 정확히 `acceptance`, `reason`, `review_check` 세
문자열 key만 가진 JSON object를 쓸 수 있습니다. 예:
`{"acceptance":"AC-1","reason":"corrected frozen input passed the applicable full profile","review_check":"Independent QA review"}`.
`Resolution Check`는 후속 실행 `PASS`를, `review_check`는 그보다 나중의
독립 검토 `PASS`를 가리킵니다. 세 행의 순서, 비어 있지 않은 후속 증거,
정확한 worktree의 비 shallow Git 기록에 있는 이전 모든 검증 행의 byte
동일성과 상대적인 관찰 순서도 검사합니다. 외부 `GIT_*` 환경과 replace
object가 보존 증거를
바꾸지 못하게 분리합니다. 이 구조 검사는
검토자의 실제 신원이나 승인을 인증하지 않으므로 Task 담당자가 별도로
확인합니다. 기존 `AC-1: ...` 평문 해소와 엄격한 다른 Task 간 증거 계약은
그대로 유지하며 JSON 형식은 다른 Task 해소에 사용하지 않습니다.
Generation 6의 실제 실행과 수용 증거는 Task에만 기록합니다. 공유 read-only
package view가 현재 부모 권한, Task 경로, 실행 상태, 완료와 diagnostics를
제공합니다. 잘못되거나 사용할 수 없는 입력은 완료로 계산하지 않습니다.
Registry 6.0.0의 선택적 `spec_plan_authority_adoption`은 정확히
`from_schema_version: "4.0.0"`과
`cutover: "first-spec-plan-authority-only-commit"`만 선언합니다. 첫
미커밋 후보에는 실제 HEAD의 regular Registry 4가 필요합니다. 커밋된 채택
경계는 첫 Registry 6 도입 commit과 그 regular parent Registry 4에서
유도합니다. 얕거나 누락되거나 모호한 이력에서는 사용 불가로 멈춥니다.
현재 이전 package는 실제 생성 revision과 direct parent identity로 당시
generation 2/3/4를 선택합니다. Archive 이동도 원본 revision을 유지하며,
중단된 generation 5나 알 수 없는 generation은 읽지 않습니다. 유지 관리용
새 marker는 release/derived 출력에서만 제거하고 source Registry의 기존
`document_contract_cutover`는 유지합니다.

`stable_identity`는 `kind`, `keys`, `path_number_source`,
`prefixes`를 가지며, 선택적으로 `identity_forms`를 가집니다.

- `kind`는 profile이 path, package, artifact, component, native contract 중
  무엇을 식별하는지 나타냅니다.
- `keys`는 등록된 Frontmatter identity key를 안정적인 우선순위 순서로
  나열합니다. path 또는 native profile은 Frontmatter identity key를 가지지
  않습니다.
- `path_number_source`는 governed number가 없는지, 디렉터리로 제공되는지,
  파일명으로 제공되는지를 나타냅니다.
- `prefixes`는 공유되는 `PREFIX-####` 문법을 위해 numeric identity key를
  대문자 prefix에 매핑합니다. 리터럴 `component` discriminator는 제외되며,
  identity form이 관리하는 key도 제외되고, 둘 다 없는 profile은 빈 map을
  선언합니다.
- `identity_forms`는 고정된 prefix 바깥의 무언가를 조합하는 값을 가진 key의
  전체 identifier를 나타냅니다. 하나의 form은 경로에서 `{filename_number}`, `{directory_number}`,
  `{year_directory}`를 해석합니다. `{retired_prefix}`는 유일한 패턴
  token인데, Tombstone이 더 이상 존재하지 않는 artifact를 명명하기
  때문입니다.
- `layer`는 profile의 governed 문서가 선언하는 정확한 `layer` 값을 나타내며,
  profile이 그 key를 요구할 때만 존재합니다.

`retention_mode`는 `move-frozen-body`, `sealed-record`, `git-history-only`,
`retain-in-place` 중 하나입니다. disposition 동작을 나타낼 뿐 profile의
domain lifecycle을 대체하지 않습니다.

- `move-frozen-body`는 governed payload를 등록된 Stage 98 target으로 옮기고,
  catalog envelope이 기록된 뒤 그 표현을 동결합니다.
- `sealed-record`는 Stage 98 route에 metadata-only disposition을 생성합니다.
- `git-history-only`는 non-current 본문을 working authority surface에서
  제거하고 일반적인 복구는 Git에 의존합니다.
- `retain-in-place`는 등록된 경로에 현재 standing 문서를 유지합니다. Stage
  98 catalog는 frozen payload가 아니라 mutable envelope authority로 남기
  때문에 이 mode를 사용합니다.

`readme`는 README profile을 표시합니다. `documents_table`과 함께라면,
README는 `readme`의 schema 설명이 말하듯 자신의 디렉터리가 가진 direct
member를 색인합니다: 자식 디렉터리는 하나의 row이며, 그 안의 파일은 부모가
아니라 그 디렉터리 자신의 member입니다. 따라서 folder-only인 부모는 자식
collection으로 연결됩니다. `scripts/docs/update-doc-readme-index.sh`가
`docs/` 아래 색인의 table을 생성하고, `readiness.py doc-readiness`가 모든
README의 색인을 tree와 비교합니다.

### Artifact Identifier Grammar

하위 기록은 자신이 속한 소유자를 자신의 identifier에 조합하므로, 그 번호는
workspace 전체 sequence가 아니라 그 소유자 안에서 고유하고 의미를 가집니다.
registry entry가 authoritative한 상태로 남고, 아래 table은 그것에 대해
검증되며 독립적으로 유지되지 않습니다.

| Profile | `artifact_id` grammar |
| --- | --- |
| `sdlc:requirement` | `REQ-####` |
| `sdlc:architecture-description` | `AD-####` |
| `sdlc:architecture-decision` | `ADR-####` |
| `sdlc:spec` | `SPEC-####` |
| `sdlc:plan` | `SPEC-{directory_number}-PLAN-0001` |
| `sdlc:task` | `SPEC-{directory_number}-TSK-{filename_number}` |
| `operation:guide` | `GDE-####` |
| `operation:policy` | `POL-####` |
| `operation:runbook` | `RUN-####` |
| `operation:incident` | `inc-{year_directory}-{directory_number}` |
| `operation:postmortem` | `inc-{year_directory}-{directory_number}-PM` |
| `reference:audit-pack` | `AUD-####` |
| `reference:research-pack` | `RES-####` |
| `reference:data-pack` | `DATA-####` |
| `reference:audit` | `AUD-{directory_number}-m{filename_number}` |
| `reference:research` | `RES-{directory_number}-m{filename_number}` |
| `reference:data` | `DATA-{directory_number}-m{filename_number}` |
| `archive:tombstone` | `tomb-{retired_prefix}-{filename_number}` |
| `archive:migration` | `MIG-{filename_number}` |

닫힌 `identity_controls.issued_high_water` object는 owner-level prefix마다
가장 큰 발급 번호를 기록합니다. 현재 owner 문서가 없어도 도달 가능한
history에서 발급이 입증된 번호는 예약된 채로 남습니다. document protocol이
할당 규칙을 소유하며, Registry loader는 알 수 없는 prefix, 0 이하 값,
현재 발급된 owner보다 작은 값, 비순차적인 변경을
거부합니다. 전체 document-contract validation은 그 map과 후보 owner 문서를
도달 가능한 전체 Git history와 비교합니다. history가 없거나 얕으면 관찰되지
않은 더 작은 번호를 비어 있다고 취급하는 대신 사용 불가로 보고합니다.

`section_rules`는 선택적이고 닫힌 `ordered`, `substantive` Boolean
object입니다. 현재 14개 path-identity README router와 Guide, Policy,
Runbook profile은 둘 다 `true`입니다. `ordered`는 등록된 필수 H2의
상대 순서를 검사하고, `substantive`는 각 필수 H2에 실제 보이는 내용을
요구합니다. H3 이름, 구분선, 작성 주석, placeholder만으로는 내용을
채울 수 없습니다. 짧지만 실제적인 링크·목록·표 행은 허용합니다.
선택적인 README `Documents`의 생성된 빈 색인 행은 router를 막지
않습니다. stable identity를 가진 reference-pack README와 Archive catalog,
역사적 profile에는 이 새 검사 규칙을 소급하지 않습니다.

Stage 05의 세 현행 양식은 공통 H2 순서를 명시합니다. Guide는
`Overview / Audience and Goal / Prerequisites / Guidance / Verification and
Troubleshooting / Related Documents`, Policy는 `Purpose / Scope / Controls /
Exceptions and Escalation / Verification and Review / Related Documents`,
Runbook은 `Purpose / Trigger and Preconditions / Procedure / Verification /
Recovery and Escalation / Related Documents`를 사용합니다. H3에는 지역
세부 절차를 둘 수 있으며 역할별 status, ID와 copy 시작값은 별도
profile과 form 선언을 따릅니다.

`template_defaults`는 공유되는 copy 값을 선택하고 `canonical_key_order`는 그
표현 순서를 선택합니다. Documentation Protocol이 version의 의미와 작성
guidance를 소유합니다. Profile 선언이 필수 key, literal 값, section, 정확한
template binding을 선택하며, 선택적 metadata는 실제 값이 있을 때만
추가됩니다. 공유 양식은 authored-document validation 이전에 하나의 선택된
profile에 대해 selector를 해석합니다. 유일한 human catalog는 수동으로
유지되고 정확한 Registry membership을 검사받으며, 독립적으로 양식을 선택하지
않습니다.

Registry 4.0.0은 `required_keys_by_status`로 조건부 metadata를 선언합니다.
취소된 Task는 `cancellation` object에 사유·승인·수용 기준 처리 근거를, 종결된 Incident는 실제 시각과
종결 관찰 근거를 기록합니다. `resolved_at`은 시간대가 있는 ISO 8601 시각이고
`updated`는 문서 수정일입니다. 실제 재발로 `resolved`에서
`investigating`으로 다시 여는 Incident는 두 종결 필드를 그대로 유지하고 재발
이유·범위를 Timeline에 기록하며, 게시된 Postmortem은 그대로 유효합니다.
Requirement는 검토에서 거절되면 종단 상태 `rejected`가 됩니다. Postmortem의 교정 조치는 양식의 기존 표에
담당자·기한·추적 ID·검증을 함께 기록합니다. 예외적인 최초 상태는 프로필의
`authorized_initial_statuses`와 `initial_authorization`이 지정한 Task의
`Lifecycle Authorizations` 표로 입증합니다.

`lifecycle_controls.previous_generation`은 Registry 2.0.0의 유한한 상태 별칭과
첫 3.0.0 도입 commit에서 결정되는 cutover를 선언합니다. 현재 문서는 새
철자를 사용하고, 동결된 과거 본문은 당시 계약과 별칭으로 읽습니다.
`current_allowed_statuses`는 대체 문서가 현재 권한으로 기능할 수 있는
상태를 프로필별로 좁힙니다.
Postmortem은 현재 `resolved/` Incident 묶음의 게시 증거이므로
`draft`→`in-review`→`published` 부분집합만 사용합니다. 별도 대체·폐기
경로가 없는 상태에서 `superseded`·`retired`를 추가하지 않습니다.

scalar Frontmatter 값은 큰따옴표로 둘러싼 문자열이며, `parent_ids`,
`supersedes`, `superseded_by`는 inline JSON 배열, `cancellation`은 닫힌 inline
JSON object입니다. 보존된 frozen body는 과거 표현을 유지하며 당시 계약으로
읽습니다.

Document Frontmatter schema는 공통 scalar envelope을 정의합니다. Document
Profile schema는 lifecycle class, retention mode, identity, keys, sections,
form, exceptions를 포함해 Registry top-level object와 각 `$defs.profile`
object를 모두 닫습니다. cross-field graph와 filesystem invariant는 여전히
fail-closed Registry loader의 책임입니다.

`archive_controls`는 Registry 3.0.0에서 필수인 닫힌 선언입니다. `assessment`는
현재 Archive README의 평가 표와 부재 시 기본값을, `authorization`은 Task의
`Archive Decisions` 및 과거 승인 증거 형식을, `citation`은 평가 우선 인용
순서를, `source`는 기존 object-ID envelope와 ancestry 기반 구형 읽기 방식을
묶습니다. 선언은 허용 집합과 바인딩을 소유하고, 승인 진위와 Git 이력 검증은
각 승인 경계와 전용 검사에 남습니다. 실제 보존 단위 제거에는 별도 승인이
필요합니다.

Native profile은 `frontmatter.mode: absent`를 명시적으로 선언합니다: 이는
governed envelope을 제외하며, provider-native header와 실행 가능한 marker는
각자의 format에 의해 여전히 요구됩니다. value schema는 profile-required
key, component 값, identity-prefix inventory를 다시 선언하지 않습니다.

### Provider Projection Forms

provider role projection schema는 Stage 00 projection manifest를 닫으며,
여기에는 등록된 4개의 Claude·Codex agent와 Skill 양식 경로, provider-native
model field가 포함됩니다. 4개의 runtime 양식은 독립적인 policy owner가 아니라
deterministic renderer input입니다. renderer는 manifest role inventory가
canonical Stage 00 role 파일명과 일치할 것을 요구하며, check mode는 아무것도
쓰지 않고 렌더링된 모든 UTF-8 byte를 비교합니다. model의 의미는 여전히
Stage 00 model policy가 소유합니다.

### Family Responsibilities

Stage 00 governance 문서는 rules, controls, roles, provider 차이, 재사용
가능한 절차를 정의합니다; provider adapter는 policy owner가 되지 않습니다.
Stage 01은 검증 가능한 이해관계자 요구사항을 기록합니다. Stage 02는 현재
Architecture Description과 지속적인 ADR을 소유합니다. Stage 03은 경계가
정해진 Spec Package와 그 하위의 Plan, Task, native contract를 소유합니다.
Stage 05는 Guide, Operations Policy, Runbook, Incident, Postmortem을
소유합니다. Stage 90은 non-authoritative한 Audit, Research, Data 증거를
소유하며 Diátaxis technical reference가 아닙니다. Stage 98은 completed,
superseded, retired, resolved, Tombstone, Migration의 여섯 가지 non-current
disposition을 소유합니다. frozen body는 historical evidence로 남고, route
record는 metadata-only로 남습니다. Stage 99는 지원되는 모든 family가
사용하는 등록된 양식을 제공합니다. 현재 양식과 target을 정의하는 것은 이
요약이 아니라 선택된 Registry profile입니다.

Task의 증거 표는 공통 증거 필드를 다음처럼 나누어 가집니다. Verification
Evidence의 Check·Command or review·Result·Evidence가 관측의 검사·입력·결과·
위치를, Acceptance Evidence가 기준과 필요한 검사를, Review and Completion이
실패 해결을 소유하며 owner와 scope는 Task 전체가 공유합니다. 같은 실행
식별을 여러 표에 반복하지 않습니다. 막힌 항목은 Task의 인계 요약을 막을 뿐
다른 항목의 작업을 막지 않습니다.

### Validation and Failure Behavior

Registry validation은 알 수 없는 profile field, 안전하지 않은 path, 누락된
등록 asset, 모호한 target, 잘못된 lifecycle 선언, profile의 Frontmatter
key와 일치하지 않는 stable identity를 거부합니다. 또한 잘못된
owner-identity high-water나 non-atomic allocation도 거부합니다. Document
validation은 0개 또는 여러 개의 profile match, placeholder, 금지된 key,
잘못된 status transition, 누락된 section, 해결되지 않은 link를 거부합니다.
등록되지 않은 alias를 추가하거나 identity를 묵시적으로 추론하는 대신
멈춥니다.

Authored type은 여러 navigation profile이 공유할 수 있으므로 internal ID와의
일대일 식별자가 아닙니다. README는 다섯 공통 core와 Registry가 등록한 위치별
모듈을 사용하며 native envelope와 reference-pack anchor는 각 profile 계약을
유지합니다. Generation 6의 현재 Registry와 schema는 P04에서 완료된 일회성
`profile_migrations` 승인 경로를 허용하지 않습니다. 이전 P02 commit을 읽는
historical loader는 그 당시의 선언을 historical context에서만 해석합니다.
현재 Registry의 `previous_generation`과 `document_contract_cutover` 값은
유지합니다. Release preview와 derived bootstrap은 과거 source에서 가져온
선언이 생성 Registry에 남지 않도록 해당 키를 계속 제거합니다.

## Related Documents

- [Document Contract Registry](./registry.json)
- [Registry schemas](./contracts/)
- [Provider projection manifest](../../.agents/roles/role-projections.json)
- [Documentation protocol](../../.agents/governance/documentation-protocol.md)
