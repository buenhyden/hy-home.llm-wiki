---
title: "Scripts & Utilities"
version: "1.13.2"
type: "common/readme"
status: "active"
owner: "Docs Governance"
updated: "2026-10-14"
---
# Scripts & Utilities

> 활성 최소 거버넌스 자동화, 검증 검사, 저장소 유틸리티.

## Overview

`scripts/`는 이 언어 무관(language-agnostic) 프로젝트 템플릿의 활성 자동화 서페이스입니다. 거버넌스, 문서, CI 검증, 보안 검사, 선택적 저장소 인텔리전스를 위해 스크립트를 재사용 가능하게 유지합니다. 스택별 스타터와 클라우드/배포 실험은 Stage 00 예제 수용(example-admission) 계약을 통해서만 `examples/`에 들어갈 수 있으며, 결코 활성 프로젝트 디스커버리 입력이 되지 않습니다.

부트스트랩과 릴리스 준비는 변경 전에 폐기된(retired) 런타임 네임스페이스를 거부합니다.
릴리스 준비는 자신의 생략 목록을 도출하는 동안 예제 수용을 한 번 검증하며,
배포(distribution) 검증은 결과 파일시스템을 별도로 검사합니다. 이 라이프사이클
검사들은 선택된 `ws validate` 프로파일을 대체하지도, 네이티브 프로바이더 실행을
증명하지도 않습니다.

## Audience

이 색인은 어떤 스크립트가 활성 상태인지 추측하지 않고도 저장소 자동화를 실행, 검증,
갱신해야 하는 인간과 에이전트를 위한 것입니다.

## Scope

### In Scope

- 활성 `ws` 명령과 그것이 호출하는 스크립트.
- 명시적 문서와 검증 커버리지를 갖춘 직접 헬퍼 명령.
- 활성 GitHub 워크플로가 사용하는 CI 전용 스크립트.
- `python3 scripts/validation/workspace.py script-inventory`가 강제하는 스크립트
  인벤토리 규칙.

### Out of Scope

- 파생 프로젝트를 위한 애플리케이션 스택 스캐폴딩(scaffolding).
- 소유자가 없는 호환성 래퍼(wrapper)나 투기적(speculative) 자동화.
- 설정 명령이 도구를 설치하거나 환경을 변경하는 것.

## Structure

이 디렉터리는 아래 Documents에 나열된 직접 하위 경로로 구성됩니다.

## Documents

각 디렉터리는 그것을 호출하는 주체와 그것이 변경할 수 있는 대상에 따라 이름이
붙습니다. 스크립트는 자신이 다루는 주제가 아니라 자신을 받아들이는 계약을 가진
디렉터리에 속합니다.

| Area              | Contract                                                                                      |
| :---------------- | :-------------------------------------------------------------------------------------------- |
| `ws.sh`           | 유일한 워크스페이스 진입점(entry point).                                                          |
| `lib/`            | 공유 모듈. 진입점이 아니며, 직접 호출되지 않습니다.                                                  |
| `validation/`     | `ws validate`에서 도달 가능한 읽기 전용 프로덕션 구성원; 테스트를 임포트하지 않습니다.               |
| `qa/`             | 읽기 전용 검증 바깥에서의 증거 수집과 변경: 포매팅, 범위가 정해진 보안 검사, SBOM.                 |
| `setup/`          | 워크스페이스 라이프사이클: 환경 설정, 부트스트랩, 릴리스 준비.                                    |
| `docs/`           | 문서 색인 유지 보수와 격리된 MkDocs 소스 준비.                                                    |
| `harness/`        | 에이전트 런타임 디스패치와 그것이 소비하는 아티팩트.                                              |

`validation/`과 `qa/`는 거버넌스 정책이 이미 명시한 규칙 하나로 나뉩니다:
`ws validate`는 읽기 전용이며, 읽기 전용으로 실패하는 대신 저장소 파일을 변경하는
실행은 목록화된 실패 조건입니다. 그 실행 범위 밖에서 포매팅하거나, 수정하거나, 증거를
산출하는 스크립트는 `qa/`에 속합니다.

`tests/template_contract/`는 프로덕션 스크립트 트리 밖에서 저장소 계약 테스트를
소유합니다. `ws validate --profile regression`은 단일 `contract-tests` 구성원을 통해 전체
스위트에 도달하며, 이 구성원은 각 의미(semantic) 계열 디렉터리 아래의 모든
`test_*.py`를 발견합니다. `contract-tests`와 그에 초점을 맞춘
`document-lifecycle-tests` 구성원은 템플릿 유지 보수에만 적용됩니다. 유효한 파생
아이덴티티는 이들을 적용 불가로 보고합니다. 유효하지 않거나 누락된 아이덴티티는
실패합니다. 실제 문서, 라이프사이클, 런타임, 하니스(harness), 보안 등 공유
검증기들은 파생 검증에서도 계속 활성 상태입니다. 배포(distribution) 검증기는
릴리스 준비와 부트스트랩이 소비하는 허용된 스켈레톤 README 목록도 소유합니다.
그것의 명시적 `--reset-history` 인덱스 작업은 먼저 프로젝트 콘텐츠가 제거되어
있어야 합니다. 일반적인 인덱스 갱신은 수작업으로 유지되는 카탈로그를 보호된 상태로
유지합니다. 부트스트랩은 자신의 Stage 01 인테이크를 생성하기 전에 항상 유지 보수
이력을 지웁니다. `tests/template_contract/support/`는 공유 픽스처와 기반 클래스를
보관하지만 테스트 클래스는 결코 보관하지 않습니다. 예약된 형제 디렉터리인
`tests/application/`은 파생 프로젝트가 선언한 스택에 속합니다.

`scripts/**` 아래의 파이썬 파일은 800줄 미만을 유지합니다.
`python3 scripts/validation/workspace.py script-inventory`가 이 한도를
강제하며 예외 목록을 소유합니다. 각 예외는 왜 그 파일이 여전히 하나의 파일이어야
하는지 이름을 붙이며, 이 검사는 그 목록을 양방향으로 읽습니다: 목록에 없는 파일이
한도를 넘으면 실패하고, 목록에 있는 파일이 더는 한도를 넘지 않으면 그 항목이
제거될 때까지 실패합니다. 어떤 항목은 구조적 이유가 아니라 기록된 부채(debt)이며
그렇게 명시하고, 소유자와 그것을 해소하는 조건을 함께 적습니다. 파일은 줄 수를
맞추기 위해서가 아니라 그 자체의 구조가 요구할 때 분리됩니다.

## Usage

- 대상 스크립트가 존재하고 여기에 활성 상태로 등록되어 있지 않으면 `ws` 명령을 추가하지 않습니다.
- `ws validate`는 읽기 전용을 유지하고, `PATH`에서 selected-profile prerequisite를 사용할 수 없으면 빠르게 실패합니다. 우발적인 구성 읽기가 아니라 정규 리프 레지스트리가 그 전제 조건 집합을 소유합니다. 저장소를 변경하는 포매팅은 명시적 `ws format`에서 실행하고 diff를 검토한 뒤 수정된 파일을 다시 staging합니다. 최종 index의 pre-commit 스타일 검사는 읽기 전용입니다.
- 최종 인계(handoff)는 현재 변경에 적용되는 워크스페이스 계약과 고유한 보안 검사, 실행한 로컬 훅의 실제 결과를 보고합니다. 구현 수용에서 완료한 `regression`을 같은 입력으로 다시 실행하지 않으며, 미실행 또는 `N/A`를 통과로 기록하지 않습니다.
- `ws dispatch`는 브랜치를 만들거나, Task 파일을 스캐폴딩하거나, 머신 특정 링크를 내보내서는 안 됩니다.
- 생성된 인텔리전스와 SBOM 부재-보고(absence-report) 아티팩트는 초기화된 메타데이터나 저장소 컨텍스트에서 프로젝트 아이덴티티를 도출해야 합니다. 개인 경로나 재사용 가능한 체크아웃 이름을 생성된 증거에 하드코딩하지 않습니다.
- `ws setup`으로 도구를 설치하거나 런타임 환경을 만들지 않습니다. 대신 `.agents/governance/environment-readiness.md`에서 핵심, 선택된 프로파일 검증, 명시적 워크플로, 선택적, 조건부 전제 조건 클래스를 보고합니다.
- Node.js/Express.js, Python/Django/FastAPI, React/Next.js, React Native, Flutter, 데이터 분석 파이썬, 테스트/QA, GitHub Actions 도구는 인테이크가 활성화할 때까지 조건부 스택 프로파일로 취급합니다.
- 스택별 스크립트는 조건부로 유지하거나 examples로 옮깁니다.
- 현재 소유자, 직접 명령, 검증기 커버리지가 없는 한 호환성 래퍼를 활성 `scripts/`에 유지하지 않습니다.

### 명령 오류와 모드

알 수 없는 명령이나 지원되지 않는 인자는 어떤 대상도 실행하기 전에 종료 코드
2로 종료합니다. `ws docs`는 기본으로 `build`를 실행합니다. `serve`는 유일한 다른
모드입니다. `ws format`은 검사 옵션을 받지 않고 파일을 수정합니다. 읽기 전용 검사는
`ws validate`를 사용합니다.

```bash
bash scripts/ws.sh help
bash scripts/ws.sh validate --profile full
bash scripts/ws.sh validate
bash scripts/ws.sh format
```

`ws format`은 선택된 모든 포매터 훅을 실행하며, 파일을 변경하는 훅을 포함해
어느 훅이든 실패를 보고하면 실패를 반환합니다. 변경 사항(diff)을 검토하고 더 이상
변경이 발생하지 않을 때까지 다시 실행하고 수정된 파일을 다시 staging합니다. 선택적 포매터 도구가 없으면 훅이
실행되지 않았다고 보고되며, 이는 포매팅 증거가 아닙니다. 전체 훅 구성은
`pre-commit run --all-files --show-diff-on-failure`로 별도로 확인합니다. `full`
검증의 성공이 그 결과를 대체하지는 않습니다.

### Active Workspace Commands

`scripts/ws.sh`는 다음 활성 명령만 노출합니다:

| Command            | Purpose                                                                        |
| :----------------- | :----------------------------------------------------------------------------- |
| `setup`            | 도구를 설치하거나 파일을 쓰지 않고, 핵심·선택된 프로파일 검증·명시적 워크플로·선택적·스택 프로파일 조건부 로컬 전제 조건과 `.env`에서 누락된 `.env.example` 키를 보고합니다. |
| `validate`         | 선택된 프로파일에 등록된 전제 조건만 확인한 뒤, 기본으로 `full`을 실행하거나 요청된 `--profile`을 실행합니다. |
| `format`           | 선택적 포매터 도구가 있을 때 저장소를 변경하는 포맷/수정 훅을 실행합니다. |
| `validate-derived` | 부트스트랩 이후의 엄격한 파생 프로젝트 활성화 검사를 실행합니다. |
| `validate-distribution` | `main` 릴리스 템플릿 스켈레톤이 허용된 README 가이드만 포함하는지 검증합니다. |
| `release-prep`     | `dev` 이력을 변경하지 않고 `_workspace/repo-support/previews/` 아래에 깨끗한 릴리스 템플릿 미리보기를 만들며, 복사된 provider 모델 선택을 파생 프로젝트 intake 상태로 전환합니다. |
| `docs`             | 문서를 빌드하거나 서빙(serve)합니다.                                              |
| `sbom`             | 최소 SBOM을 생성합니다.                                                          |
| `intelligence`     | 저장소 인텔리전스 아티팩트를 생성합니다.                                          |
| `dispatch`         | 무시되는 일시적 서브에이전트 디스패치 패킷을 만듭니다.                            |
| `bootstrap`        | 새 프로젝트를 위해 템플릿을 개인화(personalize)합니다.                            |
| `help`             | 명령 목록을 표시합니다.                                                          |

### Script Inventory

`Status` 열과 보유 근거(retention basis) 마커는
`validation/workspace.py script-inventory`가 검증합니다. 인벤토리에 있다는 것은
스크립트가 소유되고 연결되어 있음을 의미하며, 그 자체로 그 스크립트가 베이스
템플릿에서 항상 활성 상태임을 증명하지는 않습니다.

- `active-ws`: `scripts/ws.sh`를 통해 연결되어 있으므로 **Basis: ws consumer**로 보유됩니다.
- `active-ci`: `ws validate` 밖에서 활성 GitHub 워크플로가 호출하므로 **Basis: CI consumer**로 보유됩니다.
- `active-direct`: 인간이나 에이전트가 문서화된 직접 명령을 의도적으로 호출하므로 **Basis: documented direct governance use**로 보유됩니다.
- `reserved-direct`: 로컬 훅이나 향후 직접 사용 조건에 명시적 소유자와 검증 경로가 있을 때만 **Basis: reserved direct use**로 보유됩니다.
- `optional-example`: 활성 `scripts/` 밖에 보유되며, 활성 워크플로나 `ws.sh`가 이를 요구해서는 안 됩니다.
- **Basis: derived-project conditional value**는 이 베이스 템플릿에서는 깔끔하게 건너뛸 수 있지만, 파생 프로젝트가 문서, 의존성, 컨테이너, 스택 매니페스트를 추가한 뒤 활성화되는 스크립트를 표시합니다.

현재 감사 결과: `scripts/` 안에 소유자가 없거나 연결되지 않은 추적 `.sh`/`.py`
파일은 없습니다. 조건부 무동작(no-op) 동작은 삭제 신호가 아니라 받아들여진 템플릿
준비도 오버헤드입니다.
`scripts/**/__pycache__/**`, `*.pyc`, `*.pyo`와 같이 추적되는 생성된 캐시
아티팩트는 로컬에 무시되는 캐시 파일이 존재하더라도 무효입니다.

| Status        | Script                              | Purpose                                                                                                                                                                                                                   |
| :------------ | :---------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| active-ws     | `validation/security.py`                       | Basis: ws consumer and documented direct governance use; derived-project conditional value. `secret-scan`과 `dependency-audit`를 통해 거버넌스된 detect-secrets 검증과 활성 의존성 감사를 소유합니다. |
| active-ws     | `setup/bootstrap-project.sh`              | Basis: ws consumer. `ws bootstrap`으로 템플릿 워크스페이스를 트랜잭션 방식으로 개인화하고, 명시적 아이덴티티를 원자적으로 `derived`로 전환하며, 활성화가 실패하면 부트스트랩 이전 트리를 복원합니다. |
| active-ws     | `setup/lib/bootstrap-common.sh`           | Basis: ws consumer. source 전용 부트스트랩 파일시스템 안전성, 원자적 게시, 공유 변환 헬퍼를 제공합니다. 직접 실행은 거부됩니다. |
| active-ws     | `setup/lib/bootstrap-documents.sh`        | Basis: ws consumer. source 전용 부트스트랩 문서 선택, 플레이스홀더 변환, 스테이지 초기화, 등록된 Requirement Package 생성을 담당합니다. 직접 실행은 거부됩니다. |
| active-ws     | `setup/lib/bootstrap-identity.sh`         | Basis: ws consumer. setup이 소유하는 아이덴티티 CLI를 위한 source 전용 부트스트랩 아이덴티티 검증 및 전환 어댑터입니다. 직접 실행은 거부됩니다. |
| active-ws     | `setup/lib/bootstrap-rollback.sh`         | Basis: ws consumer. source 전용 부트스트랩 잠금, 트랜잭션 스냅숏, 롤백, 정리 라이프사이클을 담당합니다. 직접 실행은 거부됩니다. |
| active-ws     | `setup/project-template-identity.py`      | Basis: ws consumer. 워크스페이스 아이덴티티 조회, 이름 검증, 원자적 전환을 위해 setup이 소유하는 공개 인자 파서입니다. |
| active-ws     | `setup/prepare-release-template.sh`       | Basis: ws consumer. 분류된 `dev` 유지 보수 이력을 삭제하지 않고 Stage 98 Archive 콘텐츠를 릴리스 서페이스에서 제외하면서, `ws release-prep`으로 `_workspace/repo-support/previews/` 아래에 유효한 템플릿 아이덴티티를 갖춘 엄격한 릴리스 템플릿 미리보기를 빌드합니다. 복사된 provider 매니페스트와 네이티브 어댑터를 intake 상태로 투영합니다. |
| active-ci     | `setup/render-release-pr-body.py`         | Basis: CI consumer. 저장소 템플릿과 명시적 릴리스 컨텍스트로부터 현재 릴리스 풀 리퀘스트 본문을 호출자가 선택한 임시 저장소 아래에 씁니다. |
| active-ci     | `setup/versioned-release.py`              | Basis: ci consumer. 명시적 `release.yml` dispatch에서 고정된 main 커밋으로 버전별 `CHANGELOG.md`를 준비하고, 검토 후 병합된 동일 커밋의 릴리스 태그·아카이브·노트를 불변으로 발행합니다. |
| active-ws     | `docs/build-docs.sh`                     | Basis: ws consumer; derived-project conditional value. `ws docs`로 저장소 서페이스 전반의 Registry 선택 Markdown과 범위가 한정된 추적 네이티브 문서, GitHub 구성을 빌드하거나 서빙합니다. 숨김 소스 포함 여부는 선택된 경로에서 도출하고, 명시적인 파생 `docs_dir`은 보존합니다. 보유된 Archive 본문은 사이트 소스가 아니며, Archive 루트는 카탈로그를 선언하는 Registry 프로파일에서 읽고, 카탈로그와 경로 처분은 선택된 상태로 유지됩니다. 구성이 없으면 N/A이고, 구성된 사이트에 MkDocs가 없으면 NOT_RUN(종료 코드 2, 차단)입니다. 기본 출력은 `_workspace/repo-support/previews/docs-site/`이며, 임시 소스는 종료 후 제거됩니다. 보유된 출력은 워크스페이스 QA와 공존합니다. 빌드된 사이트가 있어도 `ws validate`와 `pre-commit run --all-files`는 모두 0으로 종료합니다. |
| active-direct | `harness/collect-context.sh`                | Basis: documented direct governance use. 운영자가 명시적으로 요청할 때 편집(redact)된 로컬 진단 번들을 수집하는 direct command(직접 명령)입니다. Incident Response Runbook이 로컬 조사용으로 이 명령을 지정하며, 호스팅된 실패 진단은 저장소 코드를 실행하지 않습니다. |
| active-direct | `qa/redact-diagnostics.py`             | Basis: documented direct governance use. 명시적으로 전달된 진단 스트림을 폐쇄 실패(fail-closed) 방식으로 편집하는 direct helper(직접 헬퍼)입니다. 로컬 호출자는 편집된 출력만 게시합니다. |
| active-ws     | `lib/diagnostic_secrets.py`             | Basis: ws consumer. 워크스페이스 검증과 로컬 진단 편집이 공유하는 정규 자격 증명 패턴 레지스트리입니다. |
| active-ci     | `lib/release_pr_body.py`                | Basis: CI consumer. 파일을 쓰거나 호스팅 결과를 주장하지 않고, 현재 템플릿과 불변의 명시적 컨텍스트로부터 현재 릴리스 풀 리퀘스트 내용을 순수하게 렌더링합니다. |
| active-ws     | `lib/detect_secrets_policy.py`          | Basis: ws consumer. 워크스페이스 계약 검증과 보안 소유자가 공유하는 단일 detect-secrets 버전, 플러그인, 필터, 베이스라인 인자, 제외 규칙 권위입니다. |
| active-direct | `harness/validate-handoff.py` | Basis: documented direct governance use. direct command(직접 명령)로 현재 Spec Task의 명시적 assignment 및 승인 영수증과 Git·파일 해시를 비교하여 일시적 handoff 생성·수락을 검사합니다. 수신자의 현재 인간 승인 비교는 별도 확인입니다. |
| active-ws     | `harness/dispatch-subagent.sh`              | Basis: ws consumer. `ws dispatch`로 무시되는 일시적 서브에이전트 디스패치 패킷을 만듭니다. |
| active-ws     | `harness/generate-repo-intelligence.py`     | Basis: ws consumer. 하드코딩된 템플릿 체크아웃 이름이 아니라 초기화된 `DESIGN.md` 아이덴티티나 저장소 루트 이름을 사용해 `ws intelligence`로 저장소 인텔리전스 아티팩트를 생성합니다. |
| active-direct | `harness/render-provider-projections.py`     | Basis: documented direct governance use and release-prep consumer. 공통 역할 의도, 양쪽 provider 매니페스트와 등록된 Stage 99 폼으로부터 결정적인 역할·Skill 어댑터를 확인하거나 명시적으로 쓰는 direct command(직접 명령)입니다. 복사된 릴리스 미리보기 안에서만 `--derive-intake`가 provider 모델 선택을 비우고 어댑터를 다시 생성합니다. |
| active-direct | `harness/correction-loop.py`                 | Basis: documented direct governance use. 자신이 실행하는 반복에 명시된 보정 루프(correction-loop) 중단 조건을 적용하는 direct command(직접 명령)를 제공합니다. 이름이 지정된 검사에 대해 계속 또는 중단을 결정하며, 스케줄링하거나 추적 파일을 변경하지 않고, 자신이 실행하지 않는 루프는 제한하지 않습니다. |
| active-direct | `harness/memory-store.py`                     | Basis: documented direct governance use. [Memory and Context](../.agents/governance/memory-and-context.md) rule 10이 지정한 두 provider 공용 기억 저장소의 direct command(직접 명령)입니다. 메인 worktree의 무시되는 `.workspace-memory/memory.sqlite3` 하나만 읽고 쓰며, 개정은 추가만 하고 Task 상태·승인을 저장하지 않습니다. |
| active-ws     | `qa/generate-sbom.sh`                  | Basis: ws consumer; derived-project conditional value. 매니페스트가 없으면 파생 프로젝트 아이덴티티를 담은 스택 중립적 부재 보고서를 생성하고, 의존성 매니페스트가 선언된 뒤에는 실제 SBOM 생성기를 요구합니다. |
| active-ws     | `lib/document_contracts.py`                  | Basis: ws consumer. type, binding, registry, frontmatter, repository, flow, validation 모듈을 재노출하는 공개 문서 계약 서페이스입니다. |
| active-ws     | `lib/document_contract_types.py`             | Basis: ws consumer. 공유되는 불변 문서, Registry, 라이프사이클, 진단 타입과 폐쇄된 계약 값입니다. |
| active-ws     | `lib/spec_plan_authority.py`                | Basis: ws consumer. Git에서 Spec/Plan 계약 세대를 선택하고 Task 소유 실행 상태를 읽기 전용으로 투영합니다. |
| active-ws     | `lib/execution_cli.py`                      | Basis: ws consumer. Task 소유 실행 뷰의 읽기 전용 text/JSON 명령을 제공합니다. |
| active-ws     | `lib/task_proof.py`                         | Basis: ws consumer. 세대별 Task AC 의미·ID·Check 매핑과 Plan 작업 단위의 완료 증명 입력을 비교합니다. |
| active-ws     | `lib/task_history.py`                       | Basis: ws consumer. 보존된 Git Task 이력에서 실행 시작의 실제 관측을 읽습니다. |
| active-ws     | `lib/document_path_binding.py`               | Basis: ws consumer. 저장소 경로를 정규화하고 Registry 대상 패턴을 안정적인 패키지 번호에 바인딩합니다. |
| active-ws     | `lib/registry_parsing.py`                    | Basis: ws consumer. 폐쇄된 Registry JSON 형태를 타입이 지정된 프로파일 및 라이프사이클 계약으로 파싱합니다. |
| active-ws | `lib/historical_profile_migrations.py` | Basis: ws consumer. Historical Registry reader가 이미 commit된 P02 profile 이관 선언의 닫힌 형태를 과거 계약 문맥에서만 해석합니다. 현재 admission 또는 Task 승인 검증은 수행하지 않습니다. |
| active-ws | `lib/registry_archive_parsing.py` | Basis: ws consumer. Archive 평가·승인·인용·출처의 폐쇄된 Registry 선언을 검증합니다. |
| active-ws     | `lib/registry_profile_parsing.py`            | Basis: ws consumer. Registry 프로파일 객체 하나를 타입이 지정된 프로파일로 파싱하거나, 실패한 필드를 지목하는 거부 결과로 반환합니다. |
| active-ws     | `lib/registry_validation.py`                 | Basis: ws consumer. Registry 아이덴티티, 라이프사이클, 대상, 폼, 저장소 참조 불변량을 검증합니다. |
| active-ws     | `lib/registry_loading.py`                    | Basis: ws consumer. Registry 파싱과 검증을 조합하고, 경로와 메타데이터로부터 프로파일 아이덴티티를 해석합니다. |
| active-ws     | `lib/frontmatter_parsing.py`                 | Basis: ws consumer. 결정적 진단과 함께 엄격한 평면 스칼라 Frontmatter를 파싱합니다. |
| active-ws     | `lib/document_diagnostics.py`                | Basis: ws consumer. 문서, 아이덴티티, 저장소 진단을 만들고 공유 아이덴티티 리졸버를 해석합니다. |
| active-ws     | `lib/identity_history.py`                    | Basis: ws consumer. Git 이력에서 발급된 아티팩트 아이덴티티를 읽고 최고 수위(high-water mark)를 검증합니다. |
| active-ws | `lib/frozen_generation.py` | Basis: ws consumer. 동결 문서가 처음 보존된 Git 시점의 Registry 계약으로 해당 세대를 검증합니다. |
| active-ws | `lib/legacy_archive_contract.py` | Basis: ws consumer. Registry 이전 Archive 원문의 계약을 역사적 provenance로 해석하는 제한된 reader입니다. |
| active-ws     | `lib/archive_history.py`                     | Basis: ws consumer. 동결된 Archive 본문을 Git이 보관한 보유 스냅숏과 비교합니다. |
| active-ws     | `lib/archive_invocation.py`                  | Basis: ws consumer. 한 문서 계약 호출에서 Archive Git preflight 컨텍스트를 만들고 관련 검사에 공유합니다. |
| active-ws     | `lib/archive_envelopes.py`                   | Basis: ws consumer. 각 Archive 봉투(envelope) 행의 보유 루트, 원래 경로, 소스 Git 객체, 바이트 단위로 동일한 이동을 검증합니다. |
| active-ws     | `lib/archive_assessments.py`                 | Basis: ws consumer. Archive Retention Assessments 행을 판정하고, 결정에 묶인 단위 전체의 `git-history-only` 제거를 허용합니다. |
| active-ws | `lib/archive_reassessment.py` | Basis: ws consumer. 이미 승인된 보관 HEAD의 동결 상태를 격리 검증하여 같은 보호 상태의 사전 승인 재평가와 index/worktree 및 병합 부모 일치를 확인합니다. |
| active-ws | `lib/archive_authorization.py` | Basis: ws consumer. 당시 Task와 승인 근거를 단위·행위·범위에 연결하고 이력상 선행 여부를 검증합니다. 실제 동의 인증은 승인 경계가 담당합니다. |
| active-ws | `lib/archive_citations.py` | Basis: ws consumer. 현재 평가를 먼저 적용하는 공통 인용 판정과 동결 링크의 원본 revision 문맥을 검증합니다. |
| active-ws     | `lib/document_projection.py`                 | Basis: ws consumer. 작성된 Markdown을 보이는 본문으로 투영하고 정책 잔여물을 읽습니다. |
| active-ws     | `lib/repository_contracts.py`                | Basis: ws consumer. 아티팩트 식별자를 그것을 소유하는 저장소 경로에 바인딩합니다. |
| active-ws     | `lib/document_validation.py`                 | Basis: ws consumer. 프로파일로 선택된 문서 하나를 검증합니다. |
| active-ws     | `lib/document_invocation.py`                 | Basis: ws consumer. 같은 현재 문서 경로와 텍스트에 대한 파싱·검증 결과를 계약 및 역사 검사 사이에 전달합니다. |
| active-ws     | `lib/document_content.py`                    | Basis: ws consumer. 두 검증기가 함께 쓰는 섹션, 날짜, 네이티브 헤더 기본 요소를 공유합니다. |
| active-ws     | `lib/template_assets.py`                     | Basis: ws consumer. 등록된 템플릿 애셋 하나를 그 프로파일 계약에 대해 검증합니다. |
| active-ws     | `lib/document_lifecycle.py`                    | Basis: ws consumer. 라이프사이클 타입과 스냅숏 모듈을 재노출하는 공개 라이프사이클 서페이스입니다. |
| active-ws     | `lib/lifecycle_types.py`                       | Basis: ws consumer. 공유 라이프사이클 문서 및 진단 값 타입입니다. |
| active-ws     | `lib/lifecycle_snapshot.py`                    | Basis: ws consumer. 현재 ADR, Incident Package, WIP 스냅숏 불변량입니다. |
| active-ws | `lib/task_effective.py` | Basis: ws consumer. 공통 Task 상태와 수용 증거를 폐쇄 실패로 읽고, 유효한 Task에서 Spec/Plan 부모 상태 요약을 계산합니다. |
| active-ws | `lib/prospective_authority.py` | Basis: ws consumer. `lib/task_effective.py`가 소비하는 generation6 권한 비교기로, 이전 완료 Task의 입력을 보존하고 별도 Task에 결합된 승인 범위 추가를 검증합니다. 기록은 사용자 동의를 인증하지 않습니다. |
| active-ws | `lib/authority_rebase.py` | Basis: ws consumer. `lib/prospective_authority.py`가 소비하는 generation6 읽기 전용 보조 검사로, 이전 완료 Task 증거를 보존하면서 현재 Task의 독립 검토와 정확한 Spec/Plan 후보 바이트에 묶인 제한적 권한 문구 수정을 검증합니다. 기록은 사용자 동의를 인증하지 않습니다. |
| active-ws | `lib/authority_rebase_history.py` | Basis: ws consumer. `lib/authority_rebase.py`가 소비하는 읽기 전용 도달 가능 역사 후보 선택기입니다. 원래 후보의 전체 바이트와 같은 receipt/검토 관찰을 한 commit에서 찾고, 현행 부모의 후속 추가 작업은 기존 prospective 비교기로 판정합니다. 승인이나 PASS cache를 만들지 않습니다. |
| active-ws | `lib/release_secret_baseline.py` | Basis: ws consumer. `release-prep`의 `setup/prepare-release-template.sh`가 실제 제외한 tracked regular 유지보수 파일의 검토된 비기밀 finding만 preview baseline에서 제거합니다. 남는 파일·미확인 경로·기밀 finding은 거절하며 소스 baseline과 scanner 설정은 보존합니다. 생성 baseline의 정합성은 소스 standalone 검사의 성공을 뜻하지 않습니다. |
| active-ws | `lib/task_evidence.py` | Basis: ws consumer. Task 검증·수용 증거 표, 실패 해결 귀속, 다른 Task의 Check 참조, 보존된 시작 상태를 읽는 공유 증거 파서입니다. |
| active-ws | `lib/task_resolution.py` | Basis: ws consumer. 6세대 Task의 구조화된 동일 Task 해소 영수증에서 원래 관측과 이후 PASS·검토 증거의 범위, 순서, Git 보존 여부를 검증합니다. |
| active-ws | `lib/task_status_sync.py` | Basis: ws consumer. Task에서 도출한 Spec/Plan 상태를 기본 미리보기로 표시하고, 명시적 `--write`에서 두 부모 문서의 status 필드만 갱신하는 범위 제한 CLI 구현입니다. |
| active-ws     | `lib/lifecycle_transitions.py`                 | Basis: ws consumer. 변경된 거버넌스 문서의 상태를 `HEAD`에서 선언한 상태와 비교하고, 어떤 프로파일 전환도 선언하지 않은 이동을 거부합니다. |
| active-ws     | `lib/release_projection.py`                  | Basis: ws consumer. `PROJECT_TEMPLATE_RELEASE_SOURCE`가 명시된 릴리스 브랜치에서 정확한 `origin/dev` 커밋의 엄격한 릴리스 미리보기를 임시 로컬 복제본에 재생성하고, 전체 결과를 `origin/main` 기반 후보 인덱스의 경로·바이트·모드·심볼릭 링크와 비교합니다. 원본 저장소의 문서·인덱스·참조를 변경하지 않으며 승인이나 소스 QA를 증명하지 않습니다. |
| active-ws     | `lib/document_identity.py`                     | Basis: ws consumer. 문서 계약 검증과 라이프사이클 검증이 소비하는, 레지스트리 기반의 공유 문서 아이덴티티 리졸버와 결정적 아이덴티티 진단입니다. |
| active-ws     | `lib/project-template-identity.sh`             | Basis: ws consumer. `DESIGN.md` 플레이스홀더나 체크아웃 디렉터리 이름에 의존하지 않고 재사용 가능한 베이스 템플릿과 파생 프로젝트를 구분하는 매니페스트 기반 셸 어댑터입니다. |
| active-ws     | `lib/project_template_identity.py`             | Basis: ws consumer. setup, 릴리스, 검증 호출자가 사용하는 import 전용의 엄격한 schema-v1 워크스페이스 아이덴티티 로더이자 원자적 비교 후 교체(compare-and-swap) 전환 API입니다. |
| active-ws     | `lib/markdown_links.py`                        | Basis: ws consumer. Archive 라이프사이클 강제에서 사용하는, 괄호 짝을 인식하는 인라인 및 참조 스타일 Markdown 링크 추출용 공유 파이썬 헬퍼입니다. |
| active-ws     | `lib/stack-discovery.sh`                       | Basis: ws consumer; CI consumer; derived-project conditional value. 활성 스택 매니페스트, 의존성 매니페스트, Dockerfile, JavaScript 패키지 매니저를 탐색하는 공유 셸 헬퍼입니다. |
| active-ws     | `lib/stack_discovery.py`                       | Basis: ws consumer; derived-project conditional value. 하드코딩된 앱 디렉터리 없이 활성 스택 매니페스트와 루트를 탐색하는 공유 파이썬 헬퍼입니다. |
| active-ci     | `lib/commit_contract.py`                       | Basis: ci consumer. Commitizen 설정의 단일 문법, 생성된 Git 예외, breaking footer를 릴리스 소비자에 전달합니다. |
| active-ws     | `qa/format-code-style.sh`              | Basis: ws consumer. 읽기 전용 `ws validate` 밖에서, `ws format`을 통해 저장소를 변경하는 포맷/수정 훅을 실행합니다. |
| active-ws     | `setup/setup-environment.sh`              | Basis: ws consumer; derived-project conditional value. `ws setup`으로 도구를 설치하거나 파일을 쓰지 않고, 핵심 거버넌스 런타임, 선택된 프로파일 검증 런타임, 명시적 워크플로, 리뷰/게시, docs/lint, 보안, 스택 조건부 전제 조건 상태와 `.env` 키 커버리지를 보고합니다. |
| active-ws     | `validation/readiness.py`              | Basis: ws consumer and documented direct governance use. 모듈들이 제공하는 준비도 검사를 세 개의 명시적 명령 뒤에 조합하고, DESIGN.md 초기화를 소유합니다. |
| active-ws     | `validation/docs_scan.py`              | Basis: ws consumer. 준비도 검사가 기반으로 삼는 저장소 스캔 기본 요소를 공유합니다. |
| active-ws     | `validation/docs_inventory.py`         | Basis: ws consumer. README 색인, Documents 표, 템플릿 인벤토리를 검증합니다. |
| active-ws     | `validation/docs_topology.py`          | Basis: ws consumer. docs 디렉터리, 스테이지, 패키지 토폴로지를 검증합니다. |
| active-ws     | `validation/docs_links.py`             | Basis: ws consumer. 문서 링크 대상, 경로 레이블, import 경로를 검증합니다. |
| active-ws     | `validation/docs_prose.py`             | Basis: ws consumer. 문서 언어, 표 형태, 문구 위생을 검증합니다. |
| active-ws     | `validation/readme_index.py`           | Basis: ws consumer. README Documents 표의 직접 구성원 선택, 행 렌더링, 빈 상태 행을 생성기·기록 초기화·색인 검사가 함께 쓰도록 제공합니다. |
| active-ws     | `validation/spec_evidence.py`          | Basis: ws consumer. Stage 03 패키지 완전성, 추적성, 현재 Task 분류와 완료 증거를 검증합니다. |
| active-ws     | `validation/transitions.py`            | Basis: ws consumer. 변경된 거버넌스 문서에서 선언되지 않은 상태 이동을 보고하는 `lifecycle-transitions` 구성원을 소유합니다. 명시된 릴리스 소스 입력은 정확한 생성 결과가 증명된 경우에만 릴리스 변환을 허용하며, 입력이 없으면 일반 비교를 유지합니다. |
| active-direct | `docs/update-doc-readme-index.sh`        | Basis: documented direct governance use. 문서 인벤토리가 바뀐 뒤 docs 상대 경로 README 색인을 갱신하는 direct command(직접 명령)입니다. |
| active-ws     | `validation/documents.py`                      | Basis: ws consumer; documented direct governance use. `contracts`와 `cross-links` 명령을 통해 등록된 문서 구조, 아이덴티티, 링크 해석을 소유합니다. `contracts`는 레지스트리, 등록된 템플릿 애셋, 또는 선택된 거버넌스 경로를 검증합니다. `cross-links`는 엄격한 UTF-8 퍼센트 디코딩과 저장소 경계 확인으로 활성 문서와 네이티브 루트/프로바이더 서페이스의 저장소 내부 Markdown 링크를 검증합니다. 격리된 Actions checkout에서도 같은 저장소 경계로 실행하며 네트워크 대상이나 저장소 외부 파일은 읽지 않습니다. |
| active-direct | `validation/final_index_style.py`              | Basis: documented direct governance use. Final-index pre-commit 훅이 호출하는 direct command. Staged index와 설정을 기준으로 읽기 전용 스타일 검사를 실행합니다. |
| active-direct | `validation/commit_message_exceptions.py`      | Basis: documented direct governance use. commit-msg 훅이 호출하는 direct command. Commitizen의 생성 메시지 접두사 예외를 정확한 Git 형태로 제한합니다. |
| active-direct | `validation/project_view.py`                   | Basis: documented direct governance use. 선택된 Spec Package와 Task를 읽기 전용으로 Project 제안 JSON에 투영하는 direct command; 저장소 파일은 변경하지 않습니다. |
| active-ws     | `validation/validate-code-style.sh`            | Basis: ws consumer; documented direct governance use. 기본 애플리케이션 스택을 도입하지 않고, 읽기 전용 `ws validate`를 통해 공백과 줄 끝을 검증합니다. |
| active-ws     | `validation/workspace_shell_tokens.py` | Basis: ws consumer. 셸과 텍스트 줄을 경로 검증기가 확인하는 워크스페이스 경로 토큰으로 파싱합니다. |
| active-ws     | `validation/workspace_python_values.py` | Basis: ws consumer. 모듈을 실행하지 않고 파이썬 경로 표현식과 선언된 범위 쓰기를 평가합니다. |
| active-ws     | `validation/workspace_python_calls.py` | Basis: ws consumer. 파이썬 싱크 호출과 표현식 호출을 등록된 출력 경로에 대해 검증합니다. |
| active-ws     | `validation/workspace_python_statements.py` | Basis: ws consumer. 파이썬 문장을 순회하며 등록된 출력 트리를 벗어나는 경로 쓰기를 보고합니다. |
| active-ws     | `validation/workspace_paths.py` | Basis: ws consumer. 추적되는 참조, 선택된 워크스페이스 트리, Stage 00 거버넌스 토폴로지를 검증합니다. |
| active-ws     | `validation/workspace_constants.py` | Basis: ws consumer. 워크스페이스 하위 명령들이 공유하는 워크스페이스 경로 요구 사항, 허용 접두사, 등록된 `_workspace/**` 리프, 시크릿 패턴을 보관합니다. |
| active-ws     | `validation/workspace_portability.py` | Basis: ws consumer. 파일시스템 간 체크아웃에 안전하지 않거나 까다로운 저장소 경로를 보고합니다. |
| active-ws     | `validation/workspace_inventory.py` | Basis: ws consumer. 추적되는 모든 스크립트가 하나의 인벤토리 행, 하나의 보유 근거, 하나의 활성 소비자를 갖도록 강제합니다. |
| active-ws     | `validation/workspace_version_drift.py` | Basis: ws consumer. 워크플로, 매니페스트, 컨테이너 파일 전반에 선언된 Node, Python, Docker 버전을 비교합니다. |
| active-ws     | `validation/workspace_examples.py` | Basis: ws consumer. 예제 서페이스를 수용 원장(admissions ledger)에 맞추고, 수용되지 않은 예제 경로를 거부합니다. |
| active-ws     | `validation/workspace_containers.py` | Basis: ws consumer. 파생 스택이 선언한 경우 활성 Dockerfile과 compose 파일을 검증합니다. |
| active-ws     | `validation/workspace_distribution.py` | Basis: ws consumer. 릴리스 템플릿 서페이스를 허용된 배포 파일과 스켈레톤 가이드로 제한합니다. |
| active-ws     | `validation/workspace.py`                      | Basis: ws consumer and documented direct governance use; release-prep and strict-distribution consumer; derived-project conditional value. 명시적 명령을 통해 워크스페이스 계약 디스패치, 경로 안전성과 시크릿 안전 진단, 예제 수용, 이식성 경고, 스크립트 인벤토리, 버전 드리프트, 컨테이너 검사, 릴리스 배포를 소유합니다. |
| active-ws     | `validation/validate-derived-activation.sh`    | Basis: ws consumer. `ws validate-derived`로 부트스트랩 이후의 엄격한 파생 프로젝트 활성화 검사를 실행합니다. 명시적 파생 아이덴티티, 전체 검증, GitHub 메타데이터 플레이스홀더를 포함합니다. |
| active-ws     | `validation/delivery.py`                       | Basis: ws consumer. 모듈들이 제공하는 워크플로 및 메타데이터 검사를 두 개의 명시적 명령 뒤에 조합합니다. |
| active-ws     | `validation/delivery_scan.py`                  | Basis: ws consumer. 배포(delivery) 검사가 기반으로 삼는 워크플로 파일과 경로 기본 요소를 공유합니다. |
| active-ws     | `validation/workflow_shape.py`                 | Basis: ws consumer. 워크플로 파일 하나의 이벤트, 브랜치, 권한, 단계를 검증합니다. |
| active-ws     | `validation/workflow_roles.py`                 | Basis: ws consumer. 고정된 워크플로 인벤토리 없이 워크플로 아이덴티티를 도출하고, 안정적인 필수 증거 레인 이름을 보존하며, 중복된 의미적 목적을 거부합니다. |
| active-ws     | `validation/workflow_phase.py`                 | Basis: ws consumer. PR 품질, 수동 애플리케이션 검증, Gitleaks 및 예약/수동 보안 실행의 도달 가능성과 실패 전파를 검증합니다. |
| active-ws     | `validation/repo_metadata.py`                  | Basis: ws consumer. PR 템플릿 커버리지 문구, 인간 승인 문구, 보호된 브랜치 안전성, 파생 플레이스홀더를 포함해 워크플로가 아닌 GitHub 메타데이터 서페이스를 검증합니다. |
| active-ws     | `validation/cli.py`                            | Basis: ws consumer. validate 인자 파싱, 안정적인 프로파일 헤더와 진단, 프로세스 종료 상태의 유일한 소유자입니다. |
| active-ws     | `validation/profiles.py`                       | Basis: ws consumer. 불변 검증 리프, `fast`, `task`, `full`, `release`, `regression`, `lint-format` 멤버십, 선택된 프로파일 도구 확인, 정규화된 리프 아이덴티티, 루트 고정 실행, `/dev/null` 표준 입력, 조기 실패/집계 의미론을 소유합니다. |
| active-ci     | `validation/plan_contract.py`                  | Basis: ci consumer. 하나의 PR plan에 base, stage, candidate HEAD와 선택된 리프·도구·애플리케이션 적용 여부를 묶어 소비자 입력을 검증합니다. |
| active-ws     | `validation/index_snapshot.py`                 | Basis: ws consumer through validation_impact.py. 최종 index의 regular blob·mode·refs와 공개 GitHub 저장소 identity를 격리된 snapshot에 보존하고 원본 index 변경 및 snapshot 외부 읽기를 거부합니다. 원격 설정이나 자격증명은 복사하지 않습니다. |
| active-ws     | `validation/validation_impact.py`              | Basis: ws consumer and documented direct validation use. Author의 worktree, commit의 staged index tree, PR의 checkout 후보를 각 단계의 입력으로 삼아 변경 경로·부모 관계·삭제·이름 변경의 영향을 정규 리프에 매핑합니다. 알 수 없는 영향은 적용 가능한 범위로 확대하거나 명시적으로 실패합니다. |
| active-ws     | `validation/validation_prettier.py`            | Basis: ws consumer. 로컬 훅의 고정 버전과 추적된 JSON·JavaScript·TypeScript 파일의 읽기 전용 Prettier 검사만 소유합니다. |
| active-ws     | `validation/runtime.py`                        | Basis: ws consumer; documented direct governance use. 모듈들이 제공하는 런타임 검사를 네 개의 명시적 명령 뒤에 조합합니다. |
| active-ws     | `validation/runtime_scan.py`                   | Basis: ws consumer. 검사들이 기반으로 삼는 런타임 경로, 설정, 프로바이더 기본 요소를 공유합니다. |
| active-ws     | `validation/runtime_contracts.py`              | Basis: ws consumer. 네이티브 프로바이더 설정, 모델 정책, 매니페스트 인벤토리, 결정적 어댑터 프로젝션을 검증합니다. |
| active-ws     | `validation/runtime_boundaries.py`             | Basis: ws consumer. 폐기되었거나 금지된 프로바이더 또는 하니스 서페이스를 검증합니다. |
| active-ws     | `validation/skill_quality.py`                  | Basis: ws consumer. 거버넌스된 Skill 메타데이터, 권위 경로, 크기를 검증합니다. |
| active-ws     | `lib/commonmark_state.py` | Basis: ws consumer. 블록, 참조, 인라인, 프로젝션 단계가 공유하는 CommonMark 문법 상수와 파서 상태 레코드를 보관합니다. |
| active-ws     | `lib/commonmark_containers.py` | Basis: ws consumer. CommonMark 블록 단계를 위해 컨테이너 블록(목록 항목, 인용 블록, 펜스, HTML 블록)을 스캔합니다. |
| active-ws     | `lib/commonmark_references.py` | Basis: ws consumer. 여러 줄 레이블, 대상, 제목을 포함해 CommonMark 블록 단계 전반의 링크 참조 정의를 스캔합니다. |
| active-ws     | `lib/commonmark_blocks.py` | Basis: ws consumer. CommonMark 블록 단계를 실행하고, 이후 단계가 소비하는 블록 프로젝션과 인라인 세그먼트 레코드를 만듭니다. |
| active-ws     | `lib/commonmark_inline.py` | Basis: ws consumer. CommonMark 인라인 단계(코드 스팬, 링크, 자동 링크, 엔티티, 보호 스팬 색인)를 실행합니다. |
| active-ws     | `lib/commonmark_projection.py` | Basis: ws consumer. 블록 및 인라인 단계로부터 조합되어 거버넌스 검증이 읽는 문서 수준 Markdown 프로젝션을 만듭니다. |
| active-ws     | `validation/root_router_contracts.py`          | Basis: ws consumer. `runtime.py doc-governance`가 노출하는 정확한 루트 라우터, 프로바이더 오버레이, 활성 권위 링크, 중복 거버넌스 진단을 소유합니다. |
| active-ci     | `qa/validate-security.sh`              | Basis: CI consumer; derived-project conditional value. 명시적인 로컬/Security CI 시크릿 스캐너 구성 가드레일, 출력이 정제된 집중 시크릿 스캔, 변경된 거버넌스/런타임 파일 스캔, CI에서 폐쇄 실패하는 활성 스택 SAST 검사를 실행합니다. |
| active-ws     | `ws.sh`                             | Basis: ws consumer. 통합 워크스페이스 명령 진입점입니다. |

### Direct Commands

이 직접 명령들은 문서화된 범위의 작업에만 사용합니다. `bash scripts/ws.sh validate`는
표준적인 읽기 전용 전체 검사이며, 매 호출은 오래 걸리는 검증기들 앞에서
selected-profile prerequisite 검사를 수행합니다. `task` 프로파일은 schema engine을 요구하지 않으며, `task`, `full`, `release`는 `detect-secrets-hook`을
요구합니다. 템플릿 유지 보수의 `regression` 계약 테스트는 Python `jsonschema==4.10.3`과
`PyYAML==6.0.1`을 추가로 요구합니다. `full`과 릴리스 스켈레톤의 `release`는 유지 보수
계약 테스트를 실행하지 않으므로 이 모듈이 필요하지 않습니다. `ws setup`은 이
전제 조건을 보고만 하며 설치하지 않습니다. `pre-commit`은 그 명시적 워크플로가 호출될 때만 필요합니다. full
프로파일은 거버넌스된 `security.py` 시크릿 스캔과 의존성 감사를 소유합니다.
release 프로파일은 준비된 스켈레톤 위에서 현행 표면 리프들을 유지합니다. 엄격한 배포(distribution) 검증은
별도의 검사로 남습니다. `bash scripts/ws.sh format`과 포매터/수정 pre-commit
훅은 명시적 의도와 결과 diff 검토가 있을 때만 변경할 수 있습니다.
`bash scripts/qa/validate-security.sh`는 범위가 정해진 별도의 CI 래퍼 증거로
실행합니다. 그 래퍼는 `ws validate`에 조용히 삽입되지 않습니다.

| Command                                                       | Use                                                                                                                                                                                |
| :------------------------------------------------------------ | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `bash scripts/ws.sh validate --profile changed --base <sha> --stage author\|commit\|pr [--plan] [--format text\|json]` | 실제 Git 기준 커밋과 단계별 후보에서 정규 리프를 선택합니다. `author`는 worktree, `commit`은 설정까지 포함한 정확한 staged index tree, `pr`은 checkout된 후보와 HEAD commit을 입력으로 삼습니다. Commit 단계 리프는 격리된 index checkout에서 읽기 전용으로 실행합니다. 일반 Markdown의 계약·관계·저장소 내부 링크·생애주기 영향도 선택하며 Actions checkout도 링크 검사를 실행합니다. `--plan --format json`은 선택 이유·도구와 `candidate`, `application_required`를 출력합니다. 애플리케이션 검사는 활성화된 파생 스택과 실제 영향이 있을 때 선택하며, 필요한 도구가 없으면 실패합니다. 알 수 없는 영향은 적용 가능한 범위로 확대하거나 명시적으로 실패합니다. Commitizen은 실제 commit message를 한 번 검증합니다. 기본 `bash scripts/ws.sh validate`는 `full`입니다. |
| `bash scripts/ws.sh validate --profile regression` | 템플릿 유지 보수의 전체 계약 회귀 테스트를 구현 authoring 수용에서 한 번 실행합니다. `full`은 현행 저장소 표면 검증을 담당합니다. |
| `bash scripts/ws.sh validate --profile lint-format --base <40-hex-commit>` | 배포 직전의 고정된 기준 커밋부터 현재 HEAD까지 공백 diff를 검사하고, 추적 Markdown lint·YAML lint·ShellCheck·Python 형식·고정 버전 Prettier를 읽기 전용으로 실행합니다. 선택된 도구나 정확한 포매터 버전이 없으면 실패합니다. |
| `python3 scripts/validation/final_index_style.py` | staged candidate와 설정을 읽기 전용으로 검사하는 pre-commit hook의 direct command입니다. 실패하면 명시적 `bash scripts/ws.sh format`으로 수정하고 변경을 검토한 뒤 다시 staging합니다. |
| `python3 scripts/validation/commit_message_exceptions.py <commit-msg-file>` | Commitizen의 commit-only 생성 메시지 예외를 동일한 `.cz.toml` 형태로 제한하는 commit-msg hook direct command입니다. |
| `python3 scripts/validation/project_view.py --spec docs/03.specs/<package>/spec.md [--issue-metadata <file>]` | 현재 로컬 Spec·Task의 유효 상태와 선택적 Issue priority를 읽기 전용 Project 제안 JSON으로 출력합니다. |
| `python3 scripts/harness/validate-handoff.py create --task <Task> --assignment <JSON> --output _workspace/repo-support/dispatch/<name>/handoff.json` / `accept --task <Task> --assignment <JSON> --packet <packet> --confirm-authorization <current-human-reference>` | Task 기록과 실제 Git/경로 상태에 대해 일시적 handoff를 생성·검사합니다. `accept`의 확인값은 수신자의 인간 지시 비교 증언이며 자동 승인 증명이 아닙니다. |
| `bash scripts/harness/collect-context.sh` | 운영자가 명시적으로 저장소 코드를 실행하기로 선택한 뒤에만 편집(redact)된 로컬 진단 번들을 수집합니다. 호스팅된 실패 실행 진단은 대신 허용목록(allowlist)에 있는 이벤트 메타데이터를 게시합니다. |
| `python3 scripts/qa/redact-diagnostics.py < INPUT` | 표준 입력으로 명시적으로 선택된 로컬 진단 스트림을 편집(redact)하고, 안전한 출력을 만들 수 없으면 폐쇄 실패(fail closed)합니다. |
| `python3 scripts/validation/readiness.py tdd-coverage [--fail-on-missing] [--tasks-dir PATH]` | 활성 또는 완료된 Stage 03 Spec 아래의 현재 Task를 변경 종류와 라이프사이클 처분(disposition)별로 요약합니다. `--fail-on-missing`은 누락되었거나 알 수 없는 분류와 필요한 완료 증거를 거부합니다. 완료된 동작(behavior) Task는 RED, GREEN, REFACTOR 증거를 요구합니다. |
| `bash scripts/docs/update-doc-readme-index.sh <docs-relative-dir>` | 선택된 docs-상대 경로 README의 기존 `## Documents` 절만 결정적으로 교체합니다. 다른 모든 바이트, 등록된 소유권/상태 행, 두 번째 실행이 무동작(no-op)이 되는 성질을 보존합니다. 숨김 및 복구 아티팩트는 제외됩니다. |
| `python3 scripts/harness/render-provider-projections.py --check` | 쓰기 없이 공통 역할 의도와 양쪽 provider 매니페스트로 렌더링된 모든 Claude와 Codex 역할·Skill 어댑터 바이트를 비교합니다. `--write`는 승인된 유지 보수 변경에서만 사용하고, 생성된 전체 diff를 검토합니다. `--derive-intake`는 `release-prep`이 복사한 미리보기 안에서만 사용합니다. |
| `python3 scripts/harness/correction-loop.py observe --check '<command>' --task <TSK-ID> [--guard PATH] [--max-corrections N]` | 이름이 지정된 검사에 대해 보정 루프(correction-loop) 반복을 한 번 실행하고 continue(종료 코드 1), stop(종료 코드 2), 또는 resolved(종료 코드 0)를 반환합니다. 자신이 실행하는 반복들에 명시된 반복 한도, 반복 실패 식별자, 정체(stagnation), 취소 중단을 적용합니다. `--guard`는 선언된 검사-정의 경로가 변경되면 루프를 종료시킵니다. 자신이 실행하지 않는 루프는 어떤 것도 제한하지 않으며, 그 상태는 기록이 아니라 일시적 지원(transient support)입니다. |
| `python3 scripts/harness/memory-store.py init --workspace-id <id>` / `put --memory-id <id> --tier <tier> --owner <role> --body-json <JSON> --source <path> --expected-revision <n>` / `read [--memory-id <id>] [--history]` / `backup` / `usage` | 공용 기억 저장소를 만들고(`init`만 생성), 기대 개정 비교와 할당량 검사를 한 트랜잭션으로 쓰며, 기본 조회는 현재 자격과 원본이 맞는 기억만 반환합니다. 충돌·할당량 초과는 기존 본문을 바꾸지 않고 실패하며, `backup`은 고정 백업 하나를 원자적으로 교체합니다. 물리 4 GiB는 관측값이며 강제 한도가 아닙니다. |
| `bash scripts/validation/validate-code-style.sh [--base <40-hex-commit>]` | 파일을 변경하지 않고 작업 트리·인덱스의 공백을 검사하며, 기준 커밋이 주어지면 커밋된 변경부터 HEAD까지의 공백 diff도 검사합니다. |
| `python3 tests/template_contract/profiles/test_validation_profiles.py`               | 파이썬이 소유하는 프로파일 멤버십과 디스패치, 집계/조기 실패(fail-fast) 실행, CLI 진단, `/dev/null` 표준 입력, 루트 고정(anchoring), 정규 테스트 배치, 직접 셸 위임을 검증합니다.                 |
| `python3 scripts/validation/readiness.py design-initialization`           | UI 작업 전에 루트 `DESIGN.md` 초기화 하드 스톱을 강제합니다.                                                                                                              |
| `python3 scripts/validation/readiness.py doc-readiness`                  | 아카이브 인용 경계, docs 토폴로지/패키지 이름 규칙, README/템플릿 색인 커버리지, Stage 03 완전성, 현재 Task 증거, 현재 문서 언어·형식 규칙을 확인합니다. |
| `python3 tests/template_contract/lifecycle/test_document_lifecycle_contracts.py`         | 레지스트리 라이프사이클, 선언된 상태 계정(accounting), Spec Package 완료/폐기(retirement) 처분, ADR 대체(supersession), 폐기된 라이프사이클 서페이스 거부에 초점을 맞춘 회귀 테스트를 실행합니다. |
| `python3 tests/template_contract/documents/test_archive_contracts.py` | 아카이브 보유, 인용, 동결된 본문(frozen-body), 경로 처분(route-disposition)에 초점을 맞춘 회귀 테스트를 실행합니다. |
| `python3 tests/template_contract/documents/test_document_contracts.py [StrictFrontmatterParserTests\|RegistryContractTests\|DocumentValidationTests]` | 모든 문서 계약 회귀 테스트를 실행하거나, 파서·레지스트리·문서 검증 클래스 중 하나에 초점을 맞춰 실행합니다. |
| `python3 tests/template_contract/documents/test_document_identity.py` | 레지스트리 문서 아이덴티티 해석과 공유 소비자 진단에 초점을 맞춘 회귀 테스트를 실행합니다. |
| `python3 tests/template_contract/runtime/test_fixture_authority.py` | 문서 픽스처가 오직 한정된 변경과 예외만 유지하며, 현재의 긍정적(positive) 커버리지는 Stage 99 레지스트리에서 도출됨을 증명합니다. |
| `python3 tests/template_contract/documents/test_requirements_contracts.py` | Stage 01 평면 패키지(flat-package), 전체 내부 요구사항 ID, 레지스트리/템플릿 계약 회귀 테스트를 실행합니다. |
| `python3 tests/template_contract/documents/test_architecture_contracts.py` | Stage 02 라우터, AD/ADR 아이덴티티, 양방향 대체(supersession) 계약 회귀 테스트를 실행합니다. |
| `python3 tests/template_contract/documents/test_spec_package_contracts.py` | Stage 03 패키지 완전성, 루트-DESIGN 경계, 레지스트리로 해석된 Spec 섹션, 픽스처-대상 일치(parity) 회귀 테스트를 실행합니다. |
| `python3 tests/template_contract/documents/test_operations_contracts.py` | Stage 05 2요소 Incident Package, 포스트모템(postmortem) 처분, 폐기된 Release 계열(family) 회귀 테스트를 실행합니다. |
| `python3 tests/template_contract/references/test_reference_contracts.py` | Stage 90 정확한 토폴로지, DAT 패키지, 비권위(non-authority), 폐기된 경로(retired-route) 회귀 테스트를 실행합니다. |
| `python3 tests/template_contract/documents/test_stage99_registry.py` | Stage 99 라이프사이클/아이덴티티 소유권, 대상 해석(target-resolution), 스키마 회귀 테스트를 실행합니다. |
| `python3 tests/template_contract/runtime/test_runtime_contracts.py` | 프로바이더-역할 픽스처, Claude 프론트매터, 활성 경로, 중복 정책, 공유 애셋 회귀 테스트를 실행합니다. |
| `python3 tests/template_contract/workspace/test_workspace_identity.py` | 워크스페이스 아이덴티티와 셸 어댑터 회귀 테스트를 직접 실행합니다. |
| `python3 scripts/validation/documents.py contracts --mode registry` | 템플릿이나 생성된 소비자를 검증하지 않고 문서 계약 레지스트리를 자체 검증합니다. |
| `python3 scripts/validation/documents.py contracts --mode templates [--path REPO_RELATIVE_FILE_OR_DIRECTORY]...` | 등록된 모든 템플릿 애셋을 검증하거나, 명시적으로 선택된 등록 애셋과 디렉터리만 결정적으로 확장합니다. |
| `python3 scripts/validation/documents.py contracts --mode paths --path REPO_RELATIVE_FILE_OR_DIRECTORY [--path ...]` | 전역 레지스트리 불변량(invariant)과 선택된 프로파일의 대상 및 폼 의존성을 강제하면서 선택된 거버넌스 문서를 검증합니다. |
| `python3 scripts/validation/runtime.py harness-contract`                | 폐기되었거나 금지된 프로바이더와 하니스 서페이스, 프로바이더별 훅/Skill 경계, 정규 진행-메모리(progress-memory) 경계를 확인합니다. |
| `python3 scripts/validation/workspace.py paths [--repo-root PATH] [--workspace-root PATH]` | 아티팩트 내용이나 시크릿 값을 출력하지 않으면서, 현재 추적되는 생산자/명령과 저장소가 명시적으로 선택한 무시되는 워크스페이스 트리를 검증합니다. 선택된 저장소 밖의 경로는 거부됩니다. |
| `python3 scripts/validation/workspace.py path-portability`                | 상대·절대 경로, 세그먼트, 공백, Windows 예약 문자에 대한 이식성(portability) 한도를 초과하는 저장소 경로에 대해 경고합니다.                             |
| `python3 scripts/validation/workspace.py script-inventory`                | 스크립트 인벤토리, 보유 분류, 직접 명령 등록, 활성 소비자, 폐기된 참조 경계를 검증합니다. |
| `python3 scripts/validation/workspace.py version-drift`                   | 활성 스택 매니페스트와 락파일(lockfile)의 선언 일치, Docker 이미지 태그의 고정 여부를 검증합니다. |
| `python3 scripts/validation/workspace.py containers`                      | 선택적 도구 경고와 건너뛰기(skip) 동작을 보존하면서 조건부 Dockerfile과 이미지 검사를 실행합니다. |
| `python3 scripts/validation/workspace.py template-distribution [--strict\|--warn-only]` | 릴리스 스켈레톤 레지스트리 계약과 허용된 문서 풋프린트를 검증합니다. 브랜치 인식(branch-aware) 모드가 기본값입니다. |
| `python3 scripts/validation/workspace.py example-admissions [--root PATH] [--surface tracked\|filesystem] [--release-surface]` | 거버넌스된 예제 수용(example-admission) 원장, 일반 파일 경계, 추적되거나 파일시스템 기반의 릴리스 동작을 검증합니다. |
| `python3 scripts/validation/runtime.py contracts`               | 폐쇄된 역할 프로젝션 매니페스트, 생성된 어댑터 바이트, 프로바이더 모델 정책, `.claude/settings.json` 훅 형태, Codex 구성, 로컬 설정 분리를 확인합니다. |
| `python3 scripts/validation/runtime.py skill-quality`               | 거버넌스된 Skill 메타데이터, 권위 경로, 크기를 검증합니다. |
| `python3 scripts/validation/runtime.py doc-governance`               | 정확한 루트와 프로바이더 라우터 구조, 권위 링크, 중복 거버넌스 부재를 검증합니다. |
| `python3 scripts/validation/delivery.py workflows` | 파생된 GitHub Actions 워크플로 아이덴티티, 안정적인 증거 레인(lane), 고유한 설정/실행 목적, 권한, 타임아웃, 보호된 브랜치 안전성, 액션 고정(pinning), PR 자동 승인 금지를 검증합니다. |
| `python3 scripts/validation/delivery.py metadata [--strict-derived]` | 워크플로가 아닌 GitHub 메타데이터, PR 템플릿 커버리지 문구, 인간 승인 요구 문구, CODEOWNERS, 워크플로 역할 분류, 엄격 모드가 활성화되었을 때의 파생 프로젝트 플레이스홀더를 검증합니다. |
| `python3 scripts/validation/security.py dependency-audit` | CI 필수 동작과 로컬 선택적 도구 동작을 보존하면서 활성 npm, pnpm, yarn, requirements, pyproject 의존성 서페이스를 감사합니다. |
| `python3 scripts/validation/security.py secret-scan` | 거버넌스된 detect-secrets 베이스라인으로 추적되거나 추적되지 않지만 무시되지 않는 저장소 파일을 스캔하고, 경로 기반 결과만 출력합니다. |
| `python3 tests/template_contract/runtime/test_security_contracts.py` | 보안 소유자 의존성, 스캐너 정책, 편집된 진단(redacted-diagnostic) 계약에 초점을 맞춘 테스트를 실행합니다. |
| `python3 tests/template_contract/runtime/test_root_router_contracts.py`               | 정확히 지원되는 루트 경로, 의미 링크, 씬(thin) 프로바이더 경계, 중복 거버넌스 제거에 대해 뮤테이션 테스트(mutation-test)를 수행합니다. |
| `python3 tests/template_contract/runtime/test_governance_runtime_contracts.py` | 정확히 지원되는 프로바이더 토폴로지, 네이티브 어댑터 집합, 씬(thin) 공통 라우팅 요약, 폐기된 프로바이더 부재를 확인합니다. |

### Remediation Workflow

사소하지 않은 스크립트 정리, 통합, 헬퍼 서페이스 변경 전에는 현재 Spec Plan과
`governance-audit` Skill을 사용합니다. Plan이 승인된 뒤에만 실행합니다.

모든 스크립트 개선(remediation)은 다음을 지켜야 합니다:

- 이 인벤토리, `scripts/ws.sh`, 활성 GitHub 워크플로 참조, 문서화된 Direct
  Commands, `.claude/**` 훅 소비자에서 시작합니다
- 무언가를 승격, 병합, 삭제하기 전에 `.agent-work/**`, `.claude/**`,
  `.codex/**`, `_workspace/**`, 로컬 캐시, 호환성 래퍼를 분류합니다
- 추적되는 스크립트나 추적되는 헬퍼 파일을 제거, 이동, 병합하기 전에 활성
  참조를 검색합니다
- 사용자가 명시적으로 로컬 정리를 요청하지 않는 한 무시되는 생성 캐시는
  로컬에만 유지합니다
- 스크립트 인벤토리 검증 동안 `scripts/`에 추적되는 생성된 파이썬 캐시
  아티팩트를 거부합니다
- 마무리 전에 `python3 scripts/validation/workspace.py script-inventory`,
  `python3 scripts/validation/runtime.py contracts`,
  `python3 scripts/validation/runtime.py harness-contract`,
  `bash scripts/ws.sh validate`를 다시 실행합니다

### Authority Boundary

[Environment Readiness](../.agents/governance/environment-readiness.md)가
전제 조건 클래스와 도구 누락이 무엇을 의미하는지를 소유합니다.
[Quality Standards](../.agents/governance/quality-standards.md)가
무엇이 통과인지를 소유합니다. [Formatting and Linting Ownership](../.agents/governance/formatting-and-linting.md)가
어떤 도구가 어떤 파일 유형을 담당하는지를 소유합니다. 이 서페이스는 그 규칙들을
반영할 뿐 어느 것도 결정하지 않습니다.

이 서페이스가 실제로 소유하는 것은 프로즈(prose)가 아니라 머신 계약인 아래
인벤토리입니다:

- `scripts/README.md`는 `python3 scripts/validation/workspace.py script-inventory`가 검증하는 스크립트 인벤토리 소스입니다.
- `bash scripts/ws.sh validate`는 표준적인 전체 로컬 검사입니다.
- 직접 명령은 인벤토리와 Direct Commands 표 양쪽에 나열된 상태를 유지해야 합니다.
- 추적되는 모든 파이썬 스크립트는 선언된 줄 수 한도를 지키거나, 동일한 인벤토리 검사가 소유하는 기록되고 근거가 있는 예외를 가져야 합니다.
- 모든 활성 인벤토리 행은 그 스크립트가 왜 활성 `scripts/` 서페이스에 남아 있는지 설명하는 `Basis:` 마커를 가져야 합니다.

## Related Documents

- [Docs Home](../docs/README.md)
- Operations Index (`docs/05.operations/README.md`)
- [Environment Readiness](../.agents/governance/environment-readiness.md)
- [Documentation Protocol](../.agents/governance/documentation-protocol.md)
