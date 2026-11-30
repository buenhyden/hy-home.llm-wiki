---
title: "GitHub Repository Surface"
version: "0.6.0"
type: "common/readme"
status: "active"
owner: "Infra DevOps"
updated: "2026-10-14"
---

# GitHub Repository Surface

## Overview

이 디렉터리는 최소 구성의 언어 중립 governance template을 위한 GitHub 전용
metadata를 보관합니다. 기본 application stack을 전제하지 않고 저장소
governance를 설명하고 검증합니다.

루트에 README가 없으면 GitHub가 `.github/`에서 저장소 README를 찾기 때문에 이
파일의 이름은 `README.md`가 아니라 `repository-surface.md`입니다. 이곳에 README
이름의 파일을 하나 더 두면 그 역할을 두고 루트 index와 경쟁하게 됩니다.

## Audience

workflow, check, GitHub metadata를 변경하는 infra 담당자와, 이 저장소가 선언한
GitHub 동작을 evidence로 인용하기 전에 확인해야 하는 agent를 대상으로 합니다.

## Scope

이곳이 소유하는 대상은 workflow, check helper, workflow helper script, issue 및
pull request form, `CODEOWNERS`, security policy, workflow scanner 설정입니다.

AI instruction layer는 이곳이 소유하지 않습니다. 공통 authority는 `.agents/`에
있고, Claude와 Codex는 각자의 디렉터리에 provider-native adapter를 둡니다.

## Structure

`workflows/`는 실행 topology를, `checks/`와 `scripts/`는 native helper를,
issue 및 PR form은 협업 입력을 제공합니다. 아래 Documents 표는 직접 구성 요소로
안내하고 Workflow Inventory는 실제 workflow consumer와 연결됩니다.

## Usage

변경 범위를 담당 Task에 연결하고 `python3 scripts/validation/delivery.py workflows`,
`python3 scripts/validation/delivery.py metadata`, `bash scripts/ws.sh validate`로
검증합니다. 실제 hosted 결과와 활성화 여부는 담당 Task의 관측 증거로 확인합니다.

## Authority Boundary

[GitHub Repository Governance](../.agents/governance/github-repository-governance.md)는
branch protection, code owner, Actions 보안, token, secret 및 code scanning,
required check, AI instruction layer에 대한 Stage 00 authority입니다. 이 surface는
그 authority를 반영합니다.

이 안내서는 native file과 그 소비자를 설명할 뿐, 별도의 병렬 규칙 집합을 소유하지
않습니다. [CI/CD Workflow](../.agents/governance/ci-cd-workflow.md)는 실행과
release 경계를,
[Environment Readiness](../.agents/governance/environment-readiness.md)는
전제 조건 분류를,
[Quality Standards](../.agents/governance/quality-standards.md)는
evidence와 조건부 application coverage를 소유합니다. validation profile은
명시적 pre-commit workflow와 별개로 각자의 전제 조건을 선택합니다.

## Workflow Inventory

| Workflow | Classification | Purpose |
| :--- | :--- | :--- |
| `ci-global.yml` | CI/CD workflow | PR의 base SHA와 실제 candidate에 묶인 canonical `changed --stage pr` 계획을 한 controller에서 한 번 선택하고 선택된 도구와 leaf를 실행합니다. 활성 application verifier와 단일 coverage producer는 각자의 실제 결과를 기록합니다. 통합 push에서는 동일 QA를 다시 실행하지 않습니다. |
| `ci-security.yml` | Security workflow | 전용 runner label을 요구하는 PR 실행에서 독립 Gitleaks secret scan을 실행하고 redacted SARIF를 하루 동안 보존합니다. schedule/manual에서는 trusted main의 전체 local security와 CodeQL Actions 분석을 추가로 실행합니다. 통합 push의 중복 검사는 없습니다. |
| `pr-lint.yml` | CI/CD workflow | 전용 runner label을 요구하는 PR 실행에서 base revision의 commit schema로 Pull Request 제목 형식을 검증합니다. |
| `release.yml` | Release automation | 신뢰된 `main`의 고정 SHA와 명시적 SemVer로 changelog PR을 먼저 준비하거나, 병합된 정확한 changelog와 tag·asset digest를 확인한 뒤 버전 release를 게시합니다. 기존 tag와 공개 asset은 바꾸지 않습니다. |
| `release-template-pr.yml` | Release automation | `dev`의 실제 생성기로 preview를 만들고 현재 `main`의 changelog blob을 유지합니다. `main` 기반 generated branch에 명시적으로 staging한 뒤 게시 전에 committed candidate release profile을 실행하고 검토용 PR 본문을 렌더링합니다. |
| `ai-remediation.yml` | Diagnostics | 모든 head branch에서 실패한 지정 workflow run의 허용 목록 metadata를 격리 runner에서 보존합니다. 실패한 head의 내용을 checkout하거나 실행하지 않으며, 그 artifact를 내려받거나 수정 사항을 push하지 않습니다. |
| `labeler.yml` | Repository automation | stack 중립적인 저장소 metadata를 사용해 PR에 label을 붙입니다. PR head를 checkout하거나 실행하지 않으며, fork PR의 읽기 전용 token으로는 label 쓰기가 실패할 수 있습니다. |
| `stale.yml` | Repository automation | 30일 동안 활동이 없는 issue와 PR에 `status: stale` 라벨만 붙입니다. 자동으로 닫지 않으며 상태 판단은 담당자와 소유 Task가 합니다. QA나 merge 요건이 아닙니다. |

## Evidence Boundary

- inventory와 governance 문서는 의도한 GitHub 동작을 설명할 뿐이며, required check, branch protection, CODEOWNERS review 강제, environment, code scanning, secret scanning이 활성화되어 있음을 증명하지 않습니다.
- `bash scripts/ws.sh validate`, workflow validator, metadata validator, security validation, harness replay의 로컬 명령 출력은 해당 checkout에서 저장소 로컬 명령이 어떻게 동작했는지만 증명합니다.
- hosted workflow evidence에는 GitHub Actions run/check 식별 정보가 있어야 합니다. server-side 강제를 주장하려면 저장소 설정 또는 API evidence가 있어야 합니다.
- derived project의 엄격한 검사는 placeholder가 교체되고 `DERIVED_PROJECT_REQUIRED=true`나 활성 stack manifest 같은 활성화 설정이 갖춰진 뒤에만 시작됩니다.
- 활성 stack의 coverage 기준은 프로젝트가 위험·baseline·측정 환경에 맞게 `COVERAGE_THRESHOLD`로 선언합니다. workflow의 `vars.COVERAGE_THRESHOLD` 참조는 구성 경로일 뿐 GitHub 변수 설정이나 hosted 실행의 증거가 아닙니다.
- PR을 계기로 실행되는 job은 `project-template-pr-ephemeral` runner label을 요구합니다. 이 label은 배치 의도이며 일회용 worker, host socket·내부망·영구 credential 차단의 증거가 아닙니다. 해당 runner의 실제 등록, 격리, 실행 결과와 required-check 설정은 owning Spec Task의 별도 관측으로 확인합니다.
- 유지보수 source tree에서 완료한 검사는 `release-template-pr.yml`이 생성한 skeleton bytes의 검사로 전환되지 않습니다. 이 workflow의 committed candidate `release` 검사가 생성 결과를 소유하며, `release.yml`의 publication lint/format은 병합된 정확한 main candidate를 다시 소비합니다.

## GitHub Governance Change Boundary

- workflow와 GitHub metadata 변경은 governed intake, 활성 stack manifest, template-extension task가 구체적인 stack을 선언하지 않는 한 stack 중립을 유지해야 합니다.
- 로컬 workflow validation은 저장소 파일의 동작만 증명하며, GitHub server-side branch protection, required check, environment protection, CODEOWNERS review 강제를 증명하지 않습니다.
- 승인으로 `.github/**` 편집을 허가할 수 있지만, 각 변경에는 여전히 소유 Spec Task evidence, 명시적인 risk note, 그리고 `delivery.py workflows`, `delivery.py metadata`, `bash scripts/ws.sh validate`를 통한 대응 검증이 필요합니다.
- 외부 skill의 CI/CD, Docker, deployment, secret 패턴은 adapter 입력입니다. 별도의 governed activation record 없이 clone 시점 secret, 기본 deployment 대상, stack 전용 job을 base template에 추가해서는 안 됩니다.

## Working Agreement

서술형 inventory를 실제 workflow 파일과 일치하게 유지합니다.
`scripts/validation/repo_metadata.py`는 행 coverage와 classification을 검사하고,
workflow topology와 실행은 YAML과 해당 script가 계속 소유합니다.
handoff 전에 `python3 scripts/validation/delivery.py workflows`,
`python3 scripts/validation/delivery.py metadata`,
`bash scripts/ws.sh validate`로 검증합니다.

## Documents

| Path | Purpose |
| --- | --- |
| `workflows/` | CI/CD, security, release-note, diagnostics, repository automation job |
| `checks/` | coverage 준비와 활성 스택의 프로젝트 선언 기준을 검사하는 quality-check helper |
| `scripts/` | 생성 내용을 YAML 밖에 두기 위한 workflow helper |
| `ISSUE_TEMPLATE/` | 구조화된 bug 및 feature request form |
| [PULL_REQUEST_TEMPLATE.md](./PULL_REQUEST_TEMPLATE.md) | PR 추적성, validation evidence, risk checklist |
| [CODEOWNERS](./CODEOWNERS) | placeholder ownership map이며, `@your-org/*`가 교체될 때까지 비활성입니다 |
| [SECURITY.md](./SECURITY.md) | 취약점 보고 정책 |
| `dependabot.yml` | dependency update 일정과 그룹 구성 |
| `labeler.yml` | labeler workflow가 읽는 path-to-label map |
| [zizmor.yml](./zizmor.yml) | workflow scanner 설정 |
| [actionlint.yaml](./actionlint.yaml) | PR 전용 runner label의 Actionlint 구문 인식 설정; 실제 runner 등록 증거는 아님 |

디렉터리 항목은 생성된 site index가 아니라 원본 저장소 위치를 가리킵니다. 해당
디렉터리는 repository browser에서 확인합니다.

## Related Documents

- CI/CD 및 infrastructure 소유권: [`.agents/roles/infra-devops.md`](../.agents/roles/infra-devops.md)
- 승인 경계: [`.agents/governance/approval-boundaries.md`](../.agents/governance/approval-boundaries.md)
- Git workflow 및 PR 정책: [`.agents/governance/git-workflow.md`](../.agents/governance/git-workflow.md)
- GitHub 저장소 governance: [`.agents/governance/github-repository-governance.md`](../.agents/governance/github-repository-governance.md)
