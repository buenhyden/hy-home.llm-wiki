---
title: "Project Map"
version: "1.5.0"
type: "governance/knowledge"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---

# Project Map

## Purpose

Let a reader find the owner of a concern without searching the tree, by naming
the one place each kind of question is answered and the route that reaches it.

## Scope

Covers the top-level surfaces a session actually reads or changes, the
validation and generation routes between them, and the direction each route
runs. Excludes rule content, role behavior, document form, and any statement
about the state of current work.

## Entries

### What this repository is

A language-agnostic template for governed agent work. Its product is the
governance system and its checks, not an application. The maintenance toolchain
is Python and Bash; that is what maintains the template and is not a declared
application stack for a project derived from it.

### Where a concern is answered

| Question | Owner | Route |
| --- | --- | --- |
| What may I do without asking? | [Approval Boundaries](../governance/approval-boundaries.md) | Read before the next state-changing action |
| What must I read to start? | [Bootstrap](../governance/bootstrap.md) | Read at session entry and on role change |
| Which role am I? | [Roles](../roles/README.md) | Select one primary role |
| How does work move? | [SDLC](../governance/sdlc.md) and [SDLC Gates](../governance/sdlc-gates.md) | Three transitions, no fourth |
| What shape must this document have? | Stage 99 Registry (`docs/99.templates/registry.json`) | Resolve the profile, copy its template |
| How do I run this procedure? | [Skills](../skills/README.md) | Read the selected `SKILL.md` before executing |
| What is the current work? | Spec Packages (`docs/03.specs/README.md`) | The owning Tasks; query their package through `documents.py execution` |
| What did we decide, and why? | Architecture Decisions (`docs/02.architecture/decisions/`) | One accepted ADR per decision |
| Where does a reviewed fact belong? | [Memory and Context](../governance/memory-and-context.md) and [Common Knowledge](./README.md) | Keep its existing owner; common knowledge holds only reviewed facts without one, with source evidence in Stage 90 when needed |
| What does a provider actually support? | [Provider Support Matrix](../governance/provider-support.md) | Product support, adoption, and evidence kept separate |
| Which model may a role use? | [Model Policy](../governance/model-policy.md) | Abstract class intent and routes to native model sources |
| What is enforced versus advised? | [Budget and Context](../governance/budget-and-context.md) | An enforced row names its mechanism |
| How do I hand off between runtimes? | [Agent Handoff](../prompts/agent-handoff.md) | Derived from the owning Task |

### How the surfaces connect

Common authority under `.agents/` is provider-neutral. `.claude/**` and
`.codex/**` hold provider-owned native sources and generated adapters. Adapters
combine the common role/class manifest, each native source and registered
Stage 99 forms through
`scripts/harness/render-provider-projections.py`. Change the owning common or native source and
regenerate; a rendered adapter is never the place to make a change.

`scripts/validation/**` owns read-only checks and execution queries; its
separate legacy `sync-status --write` command retains the bounded mutation
route owned by Documentation Protocol. `scripts/qa/**` may format and may write
evidence. `scripts/harness/**` coordinates execution.
`tests/template_contract/**` holds the executable contract tests. `_workspace/**`
is ignored transient support and is never authority.

### Which route verifies what

| Need | Route |
| --- | --- |
| Prerequisite status without installing | `bash scripts/ws.sh setup` |
| Current document profiles, relations, links and lifecycle; unknown scope expands within the selected stage | `bash scripts/ws.sh validate --profile changed --base HEAD --stage author` |
| The complete registered check set | `bash scripts/ws.sh validate --profile full` |
| Adapter drift without writing | `python3 scripts/harness/render-provider-projections.py --check` |
| One focused runtime family | `python3 scripts/validation/runtime.py <contracts\|harness-contract\|skill-quality\|doc-governance>` |

The aggregate route already composes the focused checks. Running the whole
contract suite again after a passing full profile repeats work rather than
adding evidence.

## Maintenance

The Governance Architect owns this map. An entry is added only when a reader
would otherwise search for the owner, and is removed in the same change that
moves or retires its target, so a stale row cannot outlive what it points at.

Map rows record structure, never Task state or a duplicate rule. Keep a fact
at an existing owner; only the knowledge admission rule permits a separately
identified reviewed fact in Entries. No fact record is needed merely to keep
this navigation map populated.

A reader who finds this map disagreeing with a named document follows the
document and reports the map as defective. That report is a change to this file,
not an exception to the document.

## Related Documents

- [Common Knowledge Index](./README.md)
- [Glossary](./glossary.md)
- [Agent Governance Hub](../README.md)
- [Scripts Inventory](../../scripts/README.md)
- [Repository README](../../README.md)
