---
title: "Central Archive Index"
version: "8.2.0"
type: "archive/catalog"
status: "active"
owner: "Docs Governance"
updated: "2026-10-09"
layer: "archive"
---
# Central Archive Index

## Overview

Stage 98은 활성 stage가 더 이상 다루지 않는 것을, 여섯 가지 disposition에
걸쳐 보존합니다. 각 disposition은 그것을 처음 사용하는 변경에 의해 생성되는
디렉터리를 소유하므로, 아직 기록이 없는 disposition에는 디렉터리도 없습니다.
계열은 두 종류이며, 그 종류가 디렉터리가 무엇을 담는지, 그리고 활성
문서가 그것을 인용할 수 있는지를 결정합니다.

보관 본문은 당시의 증거이며 현재 실행을 승인하지 않습니다. 이 README의
탐색 안내와 현재 평가는 관리 정보로 갱신할 수 있지만, 포착 사실을 기록한
Retention Envelopes 행과 동결 본문은 그대로 보존합니다. 현재 규칙은 각
행이 가리키는 현재 소유자에서 확인합니다.

**retention class**(보존 클래스)는 한때 현재였던 본문 전체를, 그것을
당시 규율하던 프로필 아래에 담습니다. 더 이상 현재가 아닌 거버넌스 문서는
Stage 01, 02, 03, 05, 90, 99를 떠나 그에게 일어난 일에 맞는 클래스에
보관됩니다. 보존은 프로필을 따릅니다: 동결된 본문(frozen body)은 불변으로
남고, Git-history-only disposition은 호환 사본 없이 복구 가능한 출처
정보만을 유지합니다. Disposition은 그 자체의 승인을 필요로 합니다.

| 클래스 | 담는 것 | 명시해야 할 것 | 활성 stage에서 인용 가능 여부 |
| --- | --- | --- | --- |
| `completed/` | 끝나서 반영된 작업 | 승격한 내용 | 가능 |
| `superseded/` | 더 새로운 현재 권한이 대체한 내용 | 그것을 대체한 문서 | 불가. 후속 문서를 인용 |
| `retired/` | 후속 없이 철회된 규칙이나 범위 | 철회한 이유 | 불가 |
| `resolved/` | 종료된 Incident 묶음과 게시된 Postmortem | 종료 증거와 현재 시정 작업 소유자 | 역사적 증거로서 가능 |

**route disposition**에는 본문이 없습니다. 이 저장소 밖의 소비자를 위한 경로를
가리킬 뿐이므로, 현재 문서는 그 기록이 아니라 현재 경로를 인용합니다.

| 계열 | 담는 것 | 명시해야 할 것 | 활성 stage에서 인용 가능 여부 |
| --- | --- | --- | --- |
| `tombstones/` | 없음 | 철회된 경로, 그 후속 경로나 부재, 그리고 사유 | 불가 |
| `migrations/` | 없음 | 옮겨진 범위와 그 현재 소유자(`MIG-####`) | 불가 |

인용 가능 여부는 그 옆에 별도로 규정되는 것이 아니라, 명명 방식 자체에서
따라 나옵니다. retention class는 자신의 본문이 여전히 독자를 현재 권한으로
이끌 때에 한해 인용될 수 있습니다: `completed`는 그 Promotion declaration을
통해, `resolved`는 그 시정조치 소유자를 통해서입니다. `superseded` 본문은
자신의 대체물을 명명하므로, 인용은 그 successor 쪽에 속합니다. 대체된
규칙을 인용하는 것은 그 규칙이 되돌아오는 방식이기 때문입니다. `retired`는
어떤 포인터도 지니지 않으므로, 그것을 인용하면 독자를 철회된 규칙 위에
좌초시키게 됩니다.

어떤 Stage 98 기록도, 어느 계열에서든 지니지 않는 것은 두 번째 복구
원장입니다: 리다이렉트, 경로 원장, 자체 설계된 본문 digest, 브랜치 SHA,
복구 커밋 그 무엇도 없습니다. 카탈로그의 Retention Envelope는 소스 Git
object를 한 번만 명명합니다. 동결된 콘텐츠의 복구 메커니즘은 평범한 Git
history로 남습니다.

이 제한은 보관을 위해 새로 만드는 중복 복구 원장에 적용됩니다. 원본 Task에
이미 들어 있던 Commit Ledger와 검증 리비전은 당시 실행 증거이므로 동결
본문의 일부로 보존하며 삭제하거나 다시 작성하지 않습니다.

## Audience

- 외부적으로 안정된 route를 평가하는 Docs Governance 관리자
- Archive 증거가 비권위적으로 남아 있음을 확인하는 리뷰어

## Scope

Archive root는 이 카탈로그와, 등록된 여섯 가지 disposition에서 나온
디렉터리만을 담으며 그 밖에는 아무것도 담지 않습니다. 보존된 본문은 자신의
stage에서 그것을 규율하던 프로필을 유지하며, 이동 후에는 다시 쓰이지
않습니다. 그 현재 카탈로그 envelope는 원본 경로, 소스 Git object, 보관
일자, disposition, 대체물 또는 현재 소유자를 기록합니다. route
disposition은 외부에서 소비되는 route가 명시적으로 계속 필요하거나,
이동된 범위가 현재 소유자의 명명을 필요로 할 때에만 만들어집니다. 이곳의
어떤 기록도 보관을 위한 호환 alias, redirect, 스냅샷을 새로 만들지 않습니다.
root-catalog envelope 바깥에 content digest나 브랜치·커밋 식별자로 이루어진
두 번째 복구 원장을 추가하지 않습니다. 원본의 기존 실행 증거는 보존합니다.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

| Path | Purpose |
| --- | --- |
| None | No direct child documents are indexed. |

## Usage

Archive 증거는 모든 클래스에서 비권위적입니다. Stage 00, 01, 02, 03, 05,
90 아래의 문서는 이 색인에 링크할 수 있고, `completed` 경로나 resolved된
incident record 또는 postmortem을, 현재 소유자도 함께 식별하는 역사적
증거로서만 인용할 수 있습니다. `superseded`나 `retired` 경로는 인용할 수
없습니다. 대체되거나 철회된 규칙을 인용하는 것은 그 규칙이 되돌아오는
방식이기 때문입니다. 대신 successor나 현재 소유자를 인용하고, 여전히
필요한 동결된 기록은 식별자로 명명하여 독자가 이 색인의 클래스 행과
Retention Envelopes 행을 통해 도달하게 합니다. 현재 평가는 인용 예외보다
먼저 적용합니다. 철회·무효화되거나 이력에서만 제공되는 단위의 본문은
incident와 postmortem에서도 직접 인용하지 않습니다. 이 경우 현재 평가나
이 색인으로 안내합니다. incident와 postmortem은 역사적 맥락을 명시하여
다른 보존 본문을 인용할 수 있지만, Tombstone과 Migration은 본문 증거가
아니므로 이 예외에 포함되지 않습니다. 관리자는 루트 문서 허브나 Stage 99를
통해서도 진입할 수 있습니다. 내부 링크는 직접 복구합니다. Tombstone은 계속 필요한 외부
route에 대해서만 만들고, 철회된 route와 현재 route 또는 제거, 그 사유만
기록합니다. 카탈로그의 Retention Envelope 바깥에 호환 alias, redirect나
추가 복구 원장을 만들지 않습니다. 보존된 단위에 대한 이후의 판단은 Retention Assessments에
들어가며, 판단이 바뀐 단위마다 한 행씩 기록합니다. 어떤 행도 그 단위나 그
envelope 행을 수정하지 않으며, Documentation Protocol이 명시하는 대로 하나의 단위
전체가 트리를 떠나는 것은 오직 승인된 `git-history-only` 행 아래에서만
가능합니다.

평가 행이 없는 단위는 `unreviewed`이며 현재 트리에 보존된 상태입니다.
이를 `usable` 판정으로 해석하지 않습니다. Documentation Protocol에 따라 결정은 단위·행위·
변경 전후 상태와 승인 당시의 권한·근거에 연결됩니다. 자동 검사는 그 연결과
이력을 검증하며 실제 동의를 인증하거나 제거를 승인하지 않습니다. 기존 평가를
지워 미평가로 돌릴 수 없고, 철회·무효화의 복권이나 hold 해제에는 해당 행위의
승인이 필요합니다. 실제 평가나 제거는 별도로 승인된 변경에서 수행합니다.
제거된 단위도 카탈로그와 평가를 유지하고 깨진 본문 링크 대신 이력 조회로
안내합니다. 동결 본문의 링크는 원래 경로와 원본 revision 문맥에서 검증합니다.

계약의 정본은 [Documentation Protocol](../../.agents/governance/documentation-protocol.md),
[Registry](../99.templates/registry.json)입니다.

## Retention Envelopes

| Retained path | Original path | Source object | Archived | Disposition | Replacement or current owner |
| --- | --- | --- | --- | --- | --- |

## Retention Assessments

| Retained path | Assessment | Availability | Current owner or replacement | Decision | Reason | Assessed | Hold |
| --- | --- | --- | --- | --- | --- | --- | --- |

## Related Documents

- [Document registry](../99.templates/registry.json)
- [Tombstone template](../99.templates/templates/archive/tombstone.template.md)
