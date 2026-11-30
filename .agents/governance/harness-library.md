---
title: "Harness Governance"
version: "3.9.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---

# Harness Governance

## Purpose

Keep runtime adapters, Skills, hooks, fixtures, and validation thin,
provider-aware, and subordinate to current Stage 00 authority.

## Scope

Applies to `.claude/**`, `.codex/**`, governed Skills, `scripts/harness/**`,
runtime validation, provider hooks, runtime fixtures, and derived-project
activation.

## Rules

1. Common policy and role semantics live in the real repository-owned `.agents/`
   directory. Provider-owned sources hold native metadata, permissions and
   model eligibility; generated role adapters carry one route to their canonical
   authority. Native event wiring stays at its provider. Common selection intent
   and native expression are separate owners, not duplicate model catalogs.
2. Canonical role filenames derive the adapter inventory. Do not maintain a
   separate role TSV, frozen hash list, count-only fixture, or copied role body.
3. `.agents/` is the common authority, not a compatibility namespace. Its
   governance, roles and Skills must be ordinary repository-owned files and
   directories; external links, duplicate common bodies and legacy consumers
   fail validation. The former physical governance hub and unrelated retired
   namespace roots must be absent
   from both Git and the filesystem, including empty directories and symlinks.
   A host-created read-only mount is a required blocker; never bypass it or
   report it as successful retirement. `RETIRED_ROOTS` in
   `scripts/validation/runtime_scan.py` is the one list of retired roots.
   Runtime and router checks protect actual surfaces and authority routes;
   independent semantic review under Quality Standards assesses prose meaning.
   Retired-name word bans, fixed Skill counts and guesses about Archive prose
   do not supply that review or replace actual Archive execution protections.
   A check that another owner already supplies is not repeated here.
4. Skills are narrow reusable procedures. They may sequence work but cannot
   define a new lifecycle, approval boundary, role, status, or policy.
5. Hooks are provider-native event handlers for advisory context or named checks.
   A hook cannot authorize
   an SDLC transition, must not duplicate validator logic, and is never replayed
   across providers.
6. Fixtures contain minimum scenario input only. They do not own provider
   inventory, canonical paths, role counts, workflow topology, tool versions,
   or policy; validators derive those facts from current owners.
7. `scripts/validation/runtime.py` owns runtime, adapter, hook, retired-surface,
   and Skill conformance. Aggregate validation invokes that owner.
8. Provider capability parity is not required. Unsupported native behavior is
   recorded as a gap and is never simulated by an unverified compatibility
   surface.
9. Runtime output, dispatch packets, logs, and generated intelligence remain
   under ignored `_workspace/**` paths and never become governed authority.
10. Enabling a dependency, model, MCP server, hook, permission, or external
    integration follows Approval Boundaries. MCP is an explicit approved
    opt-in; the repository tracks no default server.
11. A correction loop states its actual stopping conditions. No default work
    deadline or correction-count allowance limits authorized progress. One iteration is a single observe-change-observe cycle against a
    named check: read the failure, make one change addressing it, run that same
    check again. Work that does not run the check again is not an iteration of
    this loop.

    Each correction needs a new hypothesis and an observable change. The helper
    has no default correction cap. An explicit caller-requested cap must name
    its actual resource purpose; it is not a repository-wide work allowance or
    a requirement to reauthorize independently approved work. Stop on the second
    occurrence of an identical failure identity. Failure identity is the
    diagnostic code together with its path where the check emits one, and
    otherwise the normalized first error line.

    Stop on stagnation, meaning an iteration whose change set is empty or
    byte-identical to the previous iteration's. Stop on cancellation, meaning
    a user interrupt, or an iteration that would cross an approval boundary;
    in the second case record the authorization the loop needed and stop,
    rather than rephrasing the action into something that avoids asking.
    Classify the next state-changing action against
    [Approval Boundaries](./approval-boundaries.md) before each iteration, not
    once at the start.

    Reaching any of these limits is a recorded outcome, never a lifecycle
    transition. Record it in the owning Spec Task under
    [Memory and Context](./memory-and-context.md), naming the last failure and
    the next action. The Task is where a loop's state lives.

    `scripts/harness/correction-loop.py` applies these conditions only to the
    observations it executes. It runs a named check, derives failure identity,
    compares change sets and returns a continue-or-stop decision. Its optional
    explicit cap does not constrain unobserved agent work. Existing stopped
    observations remain stopped until an explicit reset records its reason;
    resetting the projection grants no new authority and moves no lifecycle.
    Agents preserve the same failure, cancellation and authorization guards
    when using another mechanism.

    The prohibition that survives is on a second authority, not on a mechanism.
    The loop adds no scheduler, no daemon, no public workspace command, and no
    tracked ledger; helper state is transient support and is a projection of the
    owning Task, never the record. A helper must not weaken a check to make a
    loop finish, and a change to a check's own definition during a loop ends
    that loop and routes the change to a separate contract-change Task.

### Skill authority and source selection

A Skill cannot expand its caller's role, tool allowlist or approval scope. Reuse
an existing procedure; changes stay within an approved Task and update its
current catalog. Workspace Skills and identically named installed plugins are
distinct sources: read the intended `.agents/skills/<name>/SKILL.md` or its
generated entrypoint rather than assuming a bare name selects that procedure.
Codex discovers the common packages; Claude uses generated ordinary-file
entrypoints. Discovery, explicit invocation and enforcement require distinct
runtime evidence. This policy grants no plugin installation or native change.

A Skill owns only resources unique to its procedure: scripts for execution,
references reached by a step and assets filled by its output. A second consumer
moves a shared resource to its existing common owner. Every bundled file is
reachable from SKILL.md or a linked resource index; transitive links suffice.
Empty bundle directories are defects, not placeholders. Forms and bundled
documents continue to resolve through Registry.

## Exceptions

A derived project may activate stack- or provider-specific tooling after
intake, approval, and an executable rollback. It must preserve canonical
authority routing and cannot restore retired namespaces or copy role and policy
bodies into adapters.

## Verification

Verify affected runtime contracts, provider-native hooks, Skill quality and
retired-surface behavior. Final-input evidence and any broader profile selection
follow [Quality Standards](./quality-standards.md) and
[Git Workflow](./git-workflow.md); handoff alone adds no aggregate invocation. Inspect the
final tracked and untracked tree to confirm the single common root and no retired namespace,
generated output, or provider-local credential became authority.

## Related Documents

- [Approval Boundaries](./approval-boundaries.md)
- [Role Routing](./role-routing.md)
- [Memory and Context](./memory-and-context.md)
- [Provider Support](./provider-support.md)
- [Environment Readiness](./environment-readiness.md)
- [Scripts Inventory](../../scripts/README.md)
