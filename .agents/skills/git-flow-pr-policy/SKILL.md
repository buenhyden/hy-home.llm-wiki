---
name: "git-flow-pr-policy"
description: "Apply the current Git and pull-request rules to a concrete change without restating them. Use this Skill when preparing a commit or pull request, auditing branch or commit history against policy, or diagnosing a repository-policy validation failure."
metadata:
  title: "Git Flow / PR Policy"
  version: "4.1.0"
  type: "governance/skill"
  status: "active"
  owner: "Git Commit"
  updated: "2026-10-09"
---

# Git Flow / PR Policy

## Purpose

Apply the current Git and pull-request rules to a concrete change without
restating them. Use this Skill when preparing a commit or pull request, auditing
branch or commit history against policy, or diagnosing a repository-policy
validation failure.

## Preconditions

- The branch roles, commit rules, and pull-request obligations are read from
  [Git Workflow](../../governance/git-workflow.md) at the time of use, not from
  a remembered branch list or message grammar.
- Merge-blocking claims are bounded by
  [GitHub Repository Governance](../../governance/github-repository-governance.md).
  Local files do not prove server-side enforcement, so a claim beyond what
  hosted evidence shows is recorded as intended rather than active.
- The pull-request body contract is read from `.github/PULL_REQUEST_TEMPLATE.md`
  and the commit format configuration from `.cz.toml`. This Skill restates
  neither.
- Staging, committing, pushing, and pull-request actions need scoped approval
  under [Approval Boundaries](../../governance/approval-boundaries.md). Git Commit
  produces drafts only; the separately authorized executor performs those actions.

## Procedure

1. Read the current branch roles from Git Workflow and authored message shape
   from `.cz.toml` before grouping any change. Its Unicode summary has no
   uppercase, count or trailing-period restriction.
2. Group the working tree so that one commit carries one logical change and
   leaves the repository reviewable. Split unrelated changes rather than
   combining them.
3. Draft each commit message through the
   [commit message contract](../../prompts/commit-message.md), which bounds the
   draft to the staged diff and separates drafting from committing, in the
   configured Conventional Commits form with the body that states why the change
   exists and how it was verified.
4. Confirm the target branch against the branch roles in Git Workflow rather
   than against a remembered branch list.
5. Compose the pull-request body from `.github/PULL_REQUEST_TEMPLATE.md`,
   completing every section with the owning Spec file, the change summary, and
   the actual validation evidence.
6. Return the grouped diff, draft messages, target branch and validation limits
   to the authorized executor. It checks existing approval for the exact action
   and obtains approval only if that scope is not already authorized.
7. The executor records authorization, action and result in the owning Spec
   Task; the message-drafting role edits no file.

## Verification

Check the drafted message and check that the check is wired. They are
different questions, and the first one passing is not evidence for the second.

| Question | Command |
| --- | --- |
| Does a synthetic ordinary message pass the configured grammar? | `pre-commit run commitizen --hook-stage commit-msg --commit-msg-filename <file>` |
| Will a real commit be checked at all on this clone? | `bash scripts/ws.sh setup` |

The first exits 0 on a conforming message and 1 otherwise; run it on a message
you expect to fail as well, because a run that only ever passes has not shown
the grammar is enforced. The second is the one that is easy to skip and the one
that matters more: `pre-commit run` invokes the hook directly and succeeds
whether or not the hook is installed, so on a clone where `commit-msg` was
never installed every drafted message passes here while every real commit goes
unchecked. A `commit-msg` disposition reported absent means exactly that.

Read the pinned hook version from `.pre-commit-config.yaml` rather than from
this Skill; the version is the configuration's to state.

The direct grammar probe does not exercise the separate generated-exception
guard. A real commit runs both installed hooks on its actual message; do not
repeat those leaves manually on identical input. Generated Merge/Revert shapes
remain commit-only exceptions; the trusted-base PR title check requires authored
grammar. Grammar tests establish syntax, not approval or Git-generated authorship.

Before requesting review, apply Git Workflow and Quality Standards to final-input
evidence: retain valid observations, refresh affected checks, and select broader
verification when impact cannot be bounded. Review alone does not request a new
aggregate; required commit and server checks retain their stage ownership.
Confirm the commit grouping, target branch and pull-request body against their
owning policies, and that recorded evidence reflects commands actually run.

## Failure Behavior

- STOP when `--no-verify` or a force push to a protected branch is requested;
  investigate and repair the underlying failure instead.
- STOP when approval for the exact staging, commit, push, or pull-request scope
  is absent.
- STOP before claiming that branch protection or a required status check is
  active; repository files alone do not prove server-side enforcement.
- STOP when one commit would carry unrelated changes, and regroup instead.
- Preserve the existing index and working tree when the procedure halts; never
  unstage another writer's work. Return the blocker for Task recording.
- A missing hook tool, command timeout or ambiguous partial commit result stops
  execution. The executor inspects actual HEAD/index state before any bounded
  retry; this Skill never repeats a commit or installs a hook to get a pass.

## Related Documents

- [Git Workflow](../../governance/git-workflow.md)
- [GitHub Repository Governance](../../governance/github-repository-governance.md)
- [Approval Boundaries](../../governance/approval-boundaries.md)
- [Quality Standards](../../governance/quality-standards.md)
- [Commit Message Contract](../../prompts/commit-message.md)
- [Git Commit](../../roles/git-commit.md)
