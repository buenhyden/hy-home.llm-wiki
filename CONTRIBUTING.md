# Contributing

> 이 저장소에 기여하는 방법을 안내합니다. 상세 거버넌스 규칙은 `.agents/` 에 있습니다.

## Quick Start

1. **워크스페이스 규칙 숙지**: [`AGENTS.md`](./AGENTS.md) 와 [`.agents/governance/bootstrap.md`](.agents/governance/bootstrap.md) 를 먼저 읽으세요.
2. **브랜치 생성**: `dev` 브랜치에서 feature/fix/docs/chore/ci 브랜치를 만듭니다.
3. **변경 구현**: 비사소한 변경은 `docs/03.specs/####-*/` package에서 Spec, Plan, Task와 선택적 native contract를 함께 관리합니다.
4. **검증**: `bash scripts/ws.sh validate` 와 `pre-commit run --all-files --show-diff-on-failure` 를 실행하고 결과를 각각 기록합니다.
5. **PR 제출**: `.github/PULL_REQUEST_TEMPLATE.md` 의 모든 항목을 채워 PR을 엽니다.

## Branch Strategy

```
main          ← release-template skeleton
  └─ dev      ← integration (PR-only merge)
       ├─ feature/<slug>
       ├─ fix/<slug>
       ├─ docs/<slug>
       ├─ chore/<slug>
       └─ ci/<slug>

hotfix/<slug> ← branches from main, PRs to both main and dev
```

- `main` 과 `dev` 에는 직접 push 금지 — PR-only.
- 브랜치 상세 규칙: [`.agents/governance/git-workflow.md`](.agents/governance/git-workflow.md)

## Commit Convention

[Conventional Commits](https://www.conventionalcommits.org/) 형식을 사용합니다.

```
<type>(<scope>): <subject>

<body — what and why>
```

허용 타입과 상세 규칙은 [Git Workflow](.agents/governance/git-workflow.md)가 소유합니다.

1 commit = 1 logical change. 커밋 본문(body)에 변경 이유와 실제 검증 결과를 기재하세요.

## Pull Request Rules

- `.github/PULL_REQUEST_TEMPLATE.md` 의 모든 섹션을 완성하세요.
- 검증 명령어와 출력 결과를 **Validation Evidence** 섹션에 붙여넣으세요.
- PR 제목도 Conventional Commits 형식을 따릅니다.
- 비사소한 비-문서 변경은 먼저 owning `docs/03.specs/####-*/` package와 승인된 Plan을 준비하세요.

## Documentation Standards

- 새 lifecycle 문서(01, 02, 03, 05, 90)는 `docs/99.templates/registry.json`에서 profile과 form을 먼저 확인해야 합니다.
- SDLC transitions: [SDLC Gates](.agents/governance/sdlc-gates.md)
- 문서 프로토콜: [`.agents/governance/documentation-protocol.md`](.agents/governance/documentation-protocol.md)

## Governance References

| 문서                                                                                                                     | 역할                                                   |
| ------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------ |
| [`AGENTS.md`](./AGENTS.md)                                                                                               | 공통 Stage 00 권위와 Skill catalog로 연결하는 Codex 진입점 |
| [`.agents/governance/git-workflow.md`](.agents/governance/git-workflow.md)                     | 브랜치·커밋·PR 상세 규칙                               |
| [`.agents/governance/quality-standards.md`](.agents/governance/quality-standards.md)           | 코드 품질·테스트·커버리지 기준                         |
| [`.agents/governance/documentation-protocol.md`](.agents/governance/documentation-protocol.md) | 문서 작성·언어·링크 규칙                               |
| [`.agents/governance/sdlc-gates.md`](.agents/governance/sdlc-gates.md)                 | lifecycle 입력·승인·handoff·증거 기준                  |
| [`.agents/roles/README.md`](.agents/roles/README.md)                               | 역할별 ownership과 handoff 경계                        |
| `docs/05.operations/README.md` | 운영 스테이지 라우터. 신규 기여자·파생 프로젝트 온보딩 가이드가 있으면 이 라우터가 안내합니다 |

## For New Projects (Derived Repositories)

이 템플릿을 클론한 파생 프로젝트는 `.agents/governance/project-initialization-intake.md` 에서
product/software 및 stack intake를 먼저 완료한 뒤 기여 절차를 프로젝트에 맞게 조정하세요.

파생 프로젝트 초기화: [`.agents/governance/project-initialization-intake.md`](.agents/governance/project-initialization-intake.md)
