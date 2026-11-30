---
name: "repo-bootstrap"
description: "Initialize a clean released Project-Template clone from explicit intake, or diagnose incomplete clone setup while preserving inherited governance. Use for the template-to-derived transition; opening or resuming an approved change package belongs to spec-driven-sdlc."
metadata:
  title: "Repo Bootstrap"
  version: "3.1.0"
  type: "governance/skill"
  status: "active"
  owner: "Governance Architect"
  updated: "2026-10-09"
---

# Repo Bootstrap

## Purpose

Initialize a project that has cloned `Project-Template` so that intake precedes
authoring and the inherited governance surface stays intact. Use this Skill for
a first initialization or for a clone-readiness check after partial setup.

## Preconditions

- The intake fields come from
  [Project Initialization Intake](../../governance/project-initialization-intake.md)
  and the session-entry sequence from [Bootstrap](../../governance/bootstrap.md).
  Intake that is incomplete blocks authoring; it is not filled in with a guess.
- Inherited-document classification follows
  [Template Document Lifecycle](../../governance/template-document-lifecycle.md).
- Tool classification follows
  [Environment Readiness](../../governance/environment-readiness.md).
- Bootstrap output goes on a working branch; protected branches accept reviewed
  pull requests only. Confirm the clean release origin, template identity,
  authorized target paths and any purpose-reviewed technical IO timeout; retain the pre-bootstrap
  template name for later placeholder inspection.

## Procedure

1. Collect intake from the project owner before writing any file: project name
   and organization, the one-sentence goal, the implementation stack or an
   explicit undecided marker, the supported AI provider, and the deployment
   target or an explicit undecided marker.
2. Record the approved intake in the project's Requirement Package. When
   bootstrap itself needs tracked work, open one proportional Spec Package under
   `docs/03.specs/` and keep its scope, blockers, approvals, and evidence there.
3. Personalize the root surface with the intake values: the project README's
   overview, audience, and scope; the workspace entrypoint's project statement;
   the code-owner placeholders; the security contact placeholder; and the
   contribution guide's branch statement. Change only what intake supplies.
4. Leave the inherited governance surface unmodified. `.agents/`
   and `docs/99.templates/` are the template's authority, and provider hook
   directories are provider-native surfaces.
5. Run the personalizer with the intake from step 1 when automated
   personalization is wanted. It refuses to guess: `bash scripts/ws.sh bootstrap`
   with no argument exits 1 on `--name`, so pass at least
   `--name "<project name>"`, and pass `--intake-file <path>` to supply the rest
   of step 1 rather than a long flag list. Add `--dry-run` first to see what it
   would rewrite. Apply only the already authorized target, then verify its
   identity transition and the intake-backed fields; deferred optional choices
   remain explicit rather than becoming guessed values.
6. Classify every inherited maintenance document before authoring project stage
   documents. Template-maintenance history stays in Git and is not adopted as a
   project-owned record.
7. Run `bash scripts/ws.sh setup` to report local prerequisites, and classify
   any missing tool before treating it as a blocker.
8. Run `bash scripts/ws.sh validate-derived` and `bash scripts/ws.sh validate`.
   For a Skill portability claim, supply this actual initialized output and its
   bootstrap receipt to
   [Skill Package Conformance](../skill-package-conformance/SKILL.md). Record
   failures or permitted exceptions with their owners before the first pull
   request; package lifecycle changes use Spec-Driven SDLC.

## Verification

Inspect identity and intake-backed placeholders separately. Capture the
template name from `.project-template.json` before applying bootstrap: after
the transition its `project_name` is the new project name and is no longer a
valid leftover-template search term.

| Question | Command |
| --- | --- |
| Did the identity transition happen? | `python3 -c "import json;print(json.load(open('.project-template.json'))['workspace_mode'])"` |
| Where does the pre-bootstrap name remain? | `git grep -l -I -F '<recorded-template-name>' -- ':!docs/99.templates' ':!docs/98.archive' ':!.project-template.json'` |
| Are the declared hook types installed? | `bash scripts/ws.sh setup` |
| Does the workspace hold? | `bash scripts/ws.sh validate` |

The first must print `derived`; `template` means bootstrap has not run,
whatever else was edited by hand. Classify each result of the second command
against the approved personalization paths: retained common-contract provenance
is legitimate, while an intake-backed field left unchanged is a defect. Git
grep exit 1 means no match, not an unavailable command. The third prints a
disposition for each hook type the configuration installs, and a `commit-msg`
hook reported absent means commit messages are unchecked on this clone. The
fourth is the aggregate, and it is the last step rather than the only one: it
answers whether anything broke, never whether the three questions above were
asked.

Three questions stay with the reader: that intake is complete and recorded in
the Requirement Package, that the diff leaves the inherited governance surface
untouched, and that every inherited maintenance document is classified rather
than adopted as a project record.

## Failure Behavior

- STOP when any stage document would be authored before intake is complete.
- STOP when the diff modifies `.agents/`, `docs/99.templates/`,
  or a provider hook directory.
- STOP when a stack-specific default would be added to the base workspace; the
  template stays language-agnostic until intake declares a stack.
- STOP when validation fails and the failure is neither repaired nor recorded as
  a governed exception with an owner and a return condition.
- Missing prerequisites or timeout leave initialization incomplete. Preserve the
  dry-run/apply output, actual identity and changed paths; a partial attempt is
  not safely repeatable merely because no success line appeared. Reconcile the
  existing bootstrap rollback result before an authorized retry within the
  applicable actual resource and cancellation conditions. No ordinary work
  deadline or retry allowance is required. Never install tools or replace an existing derived project
  to make a readiness check pass.

## Related Documents

- [Bootstrap](../../governance/bootstrap.md)
- [Project Initialization Intake](../../governance/project-initialization-intake.md)
- [Template Document Lifecycle](../../governance/template-document-lifecycle.md)
- [Environment Readiness](../../governance/environment-readiness.md)
- [Approval Boundaries](../../governance/approval-boundaries.md)
- [Governance Architect](../../roles/governance-architect.md)
- [Spec-Driven SDLC](../spec-driven-sdlc/SKILL.md)
