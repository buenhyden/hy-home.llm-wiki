---
title: "Model Policy & Reasoning Effort"
version: "3.0.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---
# Model Policy & Reasoning Effort

## Purpose

Define provider-neutral model selection intent, review depth, access evidence
and fallback approval. Concrete model identifiers, aliases, effort syntax,
allowlists and exclusions belong to the selected provider's authored source.

## Scope

Applies to common role assignments, native projection, derived-project intake
and Task-scoped model invocation. The [common role manifest](../roles/role-projections.json)
assigns each canonical role one abstract class. Native mappings live in the
[Claude source](../../.claude/role-projections.json) and
[Codex source](../../.codex/role-projections.json). Those files are the single
native authors; generated adapters and native notes do not own another catalog.

## Rules

### Role classes and task profiles

| Class | Required intent |
| --- | --- |
| reasoning | Deep analysis for planning, architecture, governance, risk and independent review. Preserve the review depth required by the assigned decision. |
| operations | Delivery and service operations execution with reasoning sufficient for consequential recovery and operational decisions. |
| implementation | Domain, client, validation, security, research and evaluation work requiring substantive reasoning and affected-behavior evidence. |
| bounded | Narrow message, documentation and document-structure work whose inputs and outputs can be checked within an explicit assignment. |

The class states selection intent, not runtime permission, price, provider
parity or an ordering of people. Canonical role contracts continue to own paths,
responsibility and hard stops. Read-only reviewers retain independence even
when their model class is shared with an author. Native tool and sandbox fields
project only their documented granularity; they do not enforce writable path
ownership.

Before invocation, the owning Task records purpose and risk, canonical role,
selected provider/model/effort/tools, available access evidence, actual
applicable resource constraints and any fallback approved for that condition.
Reuse the configured route when applicable. Deterministic checks run their
existing checker and require no model call.

### Single native source

Each provider source declares class mappings, per-role native permissions,
Skill invocation metadata and its concrete model policy. The renderer combines
that source with canonical role identity and the common class assignment.
Validation checks the closed source, configured mappings, exclusions and
rendered bytes. A generated adapter is a projection, not a second model choice.

An eligible alternative is a candidate for prospective Task approval, never an
automatic fallback. Restrictions on narrow utility, asynchronous review or
compatibility exceptions stay beside the relevant identifier in the native
source. Their presence does not override the role contract or approve use.
When configuring a route, verify official provider documentation and installed
runtime support for its exact fields, then record dated evidence in the Task.
Preserve configured choices until a scoped change approves a replacement.

### Derived-project intake

Maintenance-source choices are not destination account access or project
approval. Generated release and derived intake preserve canonical roles, native
discovery routes and permission restrictions while marking model selection as
`intake`. Every native class mapping is empty in that state, and no upstream
concrete model, effort or model eligibility catalog is retained. Missing model
fields delegate selection to the actual runtime; they do not prove a particular
model or permission to use an account.

The destination records supported provider, actual model/account availability,
selected model and supported effort, tool restrictions and approving scope
before adopting configured mappings. Credentials and private runtime stores
are never intake artifacts. Selection of one provider does not establish access
to another. Unobserved native behavior remains explicitly unobserved; do not
install, upgrade, probe a paid route or alter global settings to make intake
appear complete.

### Access and fallback

Repository adoption, published product support, account access, native
invocation and observed enforcement are separate observations. A catalog entry
or static check proves neither access nor successful invocation. Use an
authorized read-only runtime observation when available; record runtime/version,
command, date, result and limits. Otherwise record access as unobserved.

If the assigned route is unavailable, stop that invocation and report the
missing capability. A substitute requires an existing approval naming its
profile, condition, model/effort/tools and any applicable actual resource
ceiling. Do not silently choose a nearby class, broaden tools, increase cost,
lower review depth or infer approval from a listed alternative. No fallback
executor is adopted by this policy.

A billed probe is a billed call under [Budget and Context](./budget-and-context.md),
not a free access observation. Technical IO limits, actual token/spend ceilings
and cancellation retain their purpose. Ordinary authorized work needs no
session deadline, attempt allowance or verification-reserve approval.

## Exceptions

A compatibility or fallback exception requires prospective approval for its
actual condition and scope under [Approval Boundaries](./approval-boundaries.md).
Without that approval the unavailable route remains unavailable. Cost or speed
cannot waive review independence, required evidence or a security check.

## Verification

Use `python3 scripts/harness/render-provider-projections.py --check` and
`python3 scripts/validation/runtime.py contracts` for changed projection inputs.
Confirm that each configured adapter matches its role's native class and
permission source, and that intake output retains no upstream concrete choices.
Apply [Quality Standards](./quality-standards.md) to retained and refreshed
observations; static success does not establish account access or enforcement.
Record support, access, invocation, effort/tools, fallback approval, failures
and not-run checks separately in the owning Task.

## Related Documents

- [Provider Support Matrix](./provider-support.md)
- [Role Routing](./role-routing.md)
- [Project Initialization Intake](./project-initialization-intake.md)
- [Approval Boundaries](./approval-boundaries.md)
- [Budget and Context](./budget-and-context.md)
- [Standards](./standards.md)
