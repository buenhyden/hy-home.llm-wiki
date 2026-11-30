# Pull Request / 제출된 변경 사항

> **Warning**: Your PR Title MUST follow the **Conventional Commits** format (`feat:`, `fix:`, `docs:`, etc.) as mandated by `.agents/governance/git-workflow.md`!
> **주의**: PR 제목은 반드시 **Conventional Commits** 형식을 따라야 합니다.

## Related Spec Package / 관련 Spec 패키지

- **Spec Package (Spec 패키지):** [Link to `docs/03.specs/####-*/spec.md`]
- **Reduced-Package Rationale (if applicable / 해당 시):** N/A — governance/docs-only; evidence: [link to change evidence]
- **Issue (optional when known/available / 이슈, 확인 가능한 경우):** Resolves #

## Change Type / 변경 유형

- [ ] Feature (기능 추가)
- [ ] Bug fix (버그 수정)
- [ ] Refactor (리팩토링)
- [ ] Documentation (문서화)
- [ ] Test (테스트)
- [ ] CI/CD (CI/CD 및 workflow)
- [ ] Chore (정리 및 유지보수)
- [ ] Operations / Runbook (운영 및 런북)

## Description / 변경 상세

[Describe the changes made in this pull request]
[이번 PR에서 변경된 사항을 설명해 주세요]

## Breaking Changes / 주요 변경 및 영향

- [ ] No breaking changes (준거성 유지)
- [ ] Breaking changes included (호환성 변경 포함)

[If breaking, describe migration path and impact]
[호환성 변경이 있는 경우, 마이그레이션 경로와 영향을 설명해 주세요]

## Validation Evidence / 검증 증거

List exact commands used and outcome. (실행한 명령어와 결과물을 기재해 주세요).
Classify evidence as local command output, hosted workflow run, repository settings/API evidence, derived-project activation evidence, or human approval evidence. Do not cite local validation as proof of branch protection, required checks, CODEOWNERS enforcement, or GitHub environments. (증거 유형을 구분하고, 로컬 검증을 GitHub 서버 측 설정 증거로 대체하지 마세요.)
For an active implementation stack, state the declared coverage threshold, product risk and baseline used to choose it, measurement environment, artifact, and observed result. (활성 구현 스택은 선언한 커버리지 기준과 제품 위험·기준선·측정 환경·산출물·실측 결과를 기록하세요.)

```bash
# Example:
# bash scripts/ws.sh validate
# COVERAGE_THRESHOLD=80 COVERAGE_FILE=coverage/coverage.xml bash .github/checks/check-coverage.sh
```

## Harness Impact / 하네스 영향

- [ ] No agent runtime or harness surface changed
- [ ] `.agents/governance/harness-library.md` changed
- [ ] `.claude/**` changed
- [ ] `.codex/**` changed
- [ ] `scripts/harness/**` changed
- [ ] `scripts/validation/**` changed
- [ ] `.github/workflows/**` changed

If any harness surface changed, list the applicable checks, their exact inputs,
results, and independent review. An observed `full` run already includes runtime
contracts; cite that leaf instead of running it again on the same input. Refresh
affected evidence when source, index, history, configuration, or trust changes.

## Risk Assessment / 리스크 평가

- **Risk Level (위험 수준)**: [Low/Medium/High]
- **Rollback Plan (롤백 계획)**: [Describe rollback or mitigation / 장애 시 복구 계획]

## Validations / 필수 체크리스트

- [ ] I have followed `AGENTS.md` and `.agents/governance/git-workflow.md`. (에이전트/PR 거버넌스를 읽고 준수함)
- [ ] My code strictly follows the governing Spec Package. (코드가 적용되는 Spec 패키지를 엄격히 따름)
- [ ] Documentation has been added/updated utilizing the `docs/99.templates/` folder (if applicable). (템플릿을 사용하여 문서를 최신화함)
- [ ] If this is an incomplete but valuable checkpoint, WIP state is recorded in the PR description or owning Spec Package Task. (미완료 체크포인트인 경우 WIP 상태를 PR 설명 또는 owning Spec Package Task에 기록함)
- [ ] **Commit Standard**: My Pull Request title uses Conventional Commits format. (PR 제목 형식을 준수함)
- [ ] I have run tests locally. (로컬 테스트를 통과함)
- [ ] **Conditional Test Coverage:** Pull requests affecting an active implementation stack must meet the project's declared coverage threshold; ordinary document-only changes report N/A. The base template reports N/A when no active stack manifest is present. (활성 구현 스택에 영향을 주는 PR은 프로젝트가 선언한 커버리지 기준을 충족하며, 일반 문서 전용 변경과 구현 스택이 없는 기본 템플릿은 N/A로 기록)
- [ ] **Semantic Review:** Applicable automated checks and an author-independent, read-only agent review satisfy Quality Standards; the reviewed inputs, actual results, findings and verdict are recorded in the owning Task. (해당 자동 검사와 작성자와 분리된 읽기 전용 에이전트 검토를 완료하고, 검토 대상·실제 결과·발견사항·판정을 owning Task에 기록함)
- [ ] **Human Approval Requirement:** For human merge authorization only: At least one human approving review is required before merge; agent or automated review output is advisory only. The Semantic Review item above separately satisfies semantic verification. (이 항목은 사람의 머지 권한 승인에 적용함. 의미 검증은 위 Semantic Review 항목으로 충족하며, 그 판정은 머지 승인을 부여하지 않음)
- [ ] No secrets or credentials are included in this PR. (명시적인 토큰이나 비밀번호가 포함되지 않음)
- [ ] If operational behavior changed, runbook updates were added under `docs/05.operations/runbooks/`. (운영 변경 시 런북을 업데이트함)
