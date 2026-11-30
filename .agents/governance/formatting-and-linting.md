---
title: "Formatting and Linting Ownership"
version: "1.9.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# Formatting and Linting Ownership

## Purpose

State which tool owns the shape of each tracked file type, what happens to a
type no tool claims, and how a declaration that cannot take effect is
recognized.

## Scope

Applies to `.pre-commit-config.yaml`, the tool configurations it and the
validation profiles read, and any file that declares formatting or linting
behavior for this workspace. It governs ownership and boundaries. It does not
govern the rule sets inside a linter's own configuration, which each tool owns.

## Rules

### 1. One tool contract, distinct execution boundaries

`.pre-commit-config.yaml` owns formatter and linter versions and file scopes.
Local final-index hooks provide read-only lint and format feedback on staged
bytes and staged configuration. Formatting/fixing is an explicitly invoked
writer, followed by review, restaging and checks of changed inputs. Hooks do
not silently correct the candidate. Canonical worktree and server checks consume the same
tool contracts for their selected corpus in read-only mode.
[Git Workflow](./git-workflow.md) owns when PR, build, deployment and publication
checks run; the profile registry owns their applicable leaves. Server checks
provide a final defense on their actual candidate and report violations without
rewriting it. Ordinary-document PRs retain common style and document-content
checks; they do not activate application tests or coverage. A tool configuration
outside these adopted consumers binds only its explicit invocations. Every
current declaration agrees with its consumer or is corrected.

The workflow declares execution in CI; actual execution requires hosted run
evidence. Local hooks are advisory. Whether a failing hosted result blocks a
push or merge is a repository setting that no workflow file proves, so it is
read from the repository and recorded as a dated fact in
the Stage 90 Data family (`docs/90.references/data/README.md`) rather than
asserted here. A local Git hook runs
only where the developer's own configuration lets it: `core.hooksPath` may
divert every hook away from this repository, and a repository hook may be
absent or reference a script that no longer exists. Because that state is
user-owned, this repository reports it through `bash scripts/ws.sh setup` and
never installs, enables, disables, or rewrites it. Treat a local hook result as
an early signal, never as proof that the enforcement point ran.

A local hook can also be emptied by the configuration's own file filters, which
is a different failure from a diverted hook and was reproduced rather than
reasoned about. The hook configuration used to exclude the two provider-native
roots globally, and a hook that passes no filenames receives an empty file list
when a commit stages only those paths. Observed on 2026-09-06 in an isolated
clone: a commit staging only a provider adapter path skipped every hook,
including the document and governance check and both secret scanners, and exited
0. A control commit that added one ordinary tracked file ran them.

Two changes answered that, and they answer different halves of it. The document
and governance check runs regardless of the filtered file set, because the
profile it invokes observes the whole workspace rather than the staged files.
The global exclusion of the provider roots was then removed, so the
filename-passing hooks reach a provider-only commit instead of matching nothing.
The always-run hook executes
`python3 scripts/validation/cli.py --profile changed --base HEAD --stage commit`.
It selects and checks the final index candidate with its staged configuration.
Authoring worktree observation is a separate explicit stage. Unstaged bytes or
configuration cannot stand in for final-index evidence. General current
Markdown uses document profiles, relations, links and status; authority,
implementation or unknown scope expands within the commit stage. It consumes no
prior local verdict. Its exact input scope is reported by the selected plan. Evidence
validity follows [Quality Standards](./quality-standards.md). A formatter's
changed bytes invalidate earlier evidence; rerun the affected checks against
the resulting tree before claiming completion.

Removing it was checked before it was decided. Every hook was run against the
whole provider corpus in an isolated copy on 2026-09-10: none reported a defect
and none rewrote a file. The exclusion was therefore protecting nothing and
hiding two roots from the secret scanners, which is the opposite of what a
global exclusion is for. A formatter that must not rewrite a generated adapter
names that path in its own hook, where the reason is visible next to the tool it
constrains.

Each provider path still needs an owner for the observation a staged hook cannot
make, because a hook only ever reads the files one commit touches. Secrets are
covered at the commit by the staged scanners and repository-wide by the
`secret-scan` member and the hosted Gitleaks job, which is not a `pre-commit`
hook and so was never affected by the exclusion. Provider TOML is parsed by the
runtime contract check for the adopted `.codex/agents/*.toml` role adapters.
[Provider Support](./provider-support.md) owns that adoption boundary. Shell
files are owned by `shell-lint`.

The same failure returned on 2026-09-10 in a form the provider fix did not
cover, so the rule is stated generally: a global exclusion must not match a path
that a stage itself supplies. Git hands the commit message to its hook as
`.git/COMMIT_EDITMSG`, the global exclusion matched `.git/`, and the message
check therefore received an empty file list and reported `Skipped` with a zero
exit on every commit, while the grammar, the hook, and its stage were all
declared correctly. Reproduced by committing an over-limit subject on a clean
tree and by invoking the same hook on the same text at two paths, where only the
path differed. The entry was removed rather than narrowed, because
`pre-commit` takes its files from `git ls-files` and so never reaches that
directory at any other stage.

Installation is part of the same question. A bare `pre-commit install` installs
only the hook types the configuration names, so a stage declared here with no
hook type installing it is a check that cannot run on any clone that followed
the documented step. Every stage the configuration uses is named in its install
list, and `bash scripts/ws.sh setup` states a disposition for each of those
types rather than for the first one.

A member that owns a path only while a hand-kept list names it will drift from
the paths that exist. `.codex/` was absent from the `shell-lint` roots while the
exclusion also kept it from the hook, so a script stored there would have been
checked by nothing. The roots stay explicit, because a whole-tree walk would
also reach vendored and generated scripts this
repository does not own, and the list is bound to the shell files the
repository tracks so a script added outside it is reported instead of silently
unchecked.

### 2. A type is formatted, linted, or neither

Each tracked file type is claimed by at most one formatter and by any number of
linters. A type that no formatter claims is not unformatted by oversight; it is
linted or left alone by decision. Adopting a formatter for a type that has none
reformats the existing corpus and is a change of its own, not a side effect of
another change.

### 3. An unclaimed type is refused, not left open

A formatter that supports a type the enforcement point does not give it must be
refused in that formatter's own ignore or exclude file, so an invocation from an
editor, a hook, or an agent tool is a no-op rather than a silent rewrite. The
refused set is the complement of the claimed set, computed from the enforcement
point's own declaration.

### 4. Refusing a tool is not adopting it

A configuration file that only excludes is a refusal, not an activation, and the
intake boundary in [Environment Readiness](./environment-readiness.md) does not
treat it as adding a linter, formatter, or stack manifest. A refusal declares no
rule, enables no check, and installs no dependency; removing it would let an
external tool rewrite files this repository never claimed. An activation is the
opposite in every respect: it declares rules, runs in the enforcement point, and
obliges the corpus to conform. A file that does both is an activation.

### 5. A declaration that cannot take effect is removed

A configuration file naming a tool with no hook, no dependency, and no job here
is removed rather than kept as a statement of intent, unless it would take
effect after an intake activates its profile. A dormant declaration that an
intake would activate is kept and says what would activate it.

### 6. Two declarations of one tool answer to one check

When a tool runs through both the enforcement point and a validation profile,
its version is pinned once or a check requires the two pins to agree. The same
holds for a list that restates another declaration's contents: it is derived
from that declaration, or a check binds it to the declaration.

### 7. A skip is not a pass

A check that did not run is recorded as skipped, unavailable, or not-applicable,
never as a pass. A selected required tool that is unavailable or has the wrong
required version fails its check; a declared installation recipe supplies no
execution evidence. Where [Environment Readiness](./environment-readiness.md)
allows a missing optional tool to downgrade a check, the run names what it did
not execute; the downgrade governs the exit status, not the report.

## Exceptions

A tool may be excluded from a pin-agreement check when its two declarations use
different numbering schemes and no promised relation joins them. The exclusion
states which schemes and why.

## Verification

Run `python3 scripts/validation/delivery.py workflows` and
`bash scripts/ws.sh validate`. Check each formatter against its declared scope:
Prettier preserves its refused Markdown and YAML inputs and protected fixtures,
while read-only Ruff checks the Python files its hook claims and explicit
manual formatting writes only requested inputs. Confirm that claimed
types reach a formatting fixed point and that fixture exclusions resolve to
current files. `bash scripts/ws.sh format` attempts every selected hook and
returns nonzero when any hook reports a change or failure. A run missing an
optional linter names it rather than reporting an unqualified pass.

## Related Documents

- [Quality Standards](./quality-standards.md)
- [Environment Readiness](./environment-readiness.md)
- [CI/CD Workflow](./ci-cd-workflow.md)
- [Standards](./standards.md)
- [CI Quality Check](../skills/ci-quality-check/SKILL.md)
