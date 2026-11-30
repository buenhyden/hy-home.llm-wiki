---
title: "Workspace Glossary"
version: "1.2.0"
type: "governance/knowledge"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---

# Workspace Glossary

## Purpose

Fix the meaning of the terms this workspace uses in a load-bearing way, so that
two readers who use the same word mean the same thing and neither has to infer
it from context.

## Scope

Covers terms whose ordinary meaning is wider or narrower than the workspace
meaning, and pairs of terms that are routinely confused. Excludes general
industry vocabulary, product names, and any term whose owning document already
defines it unambiguously at first use.

A definition here is a pointer with just enough text to disambiguate. Where a
term has an owning document, that document's definition governs.

## Entries

| Term | Meaning here | Owner |
| --- | --- | --- |
| Common authority | The provider-neutral control plane under `.agents/`. Not a compatibility namespace and not a provider surface. | [Agent Governance Hub](../README.md) |
| Adapter | A provider-native file carrying only native metadata and one route to canonical authority. Generated, never hand-edited. | [Harness Governance](../governance/harness-library.md) |
| Projection | The generated result of combining common intent and provider-owned metadata into a native form. A projection is never a source. | [Provider Support Matrix](../governance/provider-support.md) |
| Check | One executable observation with an owner and a diagnostic. A check produces evidence and never moves a lifecycle state. | [Quality Standards](../governance/quality-standards.md) |
| SDLC transition | The workspace reserves its transition vocabulary to one owning document, which this glossary points at rather than restates. | [SDLC Gates](../governance/sdlc-gates.md) |
| Document profile | The Stage 99 Registry entry that owns one document's identity, keys, sections, lifecycle, and template. Selects a form, never an execution. | Stage 99 Registry (`docs/99.templates/registry.json`) |
| Validation profile | A named collection of checks `ws validate` runs, such as `fast` or `full`. Selects executions, never a document's form. Bare "profile" is ambiguous between the two and is worth qualifying. | [SDLC Gates](../governance/sdlc-gates.md) |
| Skill | A narrow reusable procedure. A Skill cannot define a role, a lifecycle, an approval boundary, or an SDLC transition. | [Governed Skills Catalog](../skills/README.md) |
| Role | A responsibility contract with allowed changes, prohibited changes, hard stops, and handoffs. | [Governance Roles](../roles/README.md) |
| Prompt contract | A reusable input and output agreement for delegated work. It carries no policy, role, or form. | [Prompt Contracts](../prompts/README.md) |
| Knowledge | Owner navigation plus admitted reviewed facts that have no existing implementation or policy owner; never Task state or copied policy. | [Common Knowledge Index](./README.md) |
| Reviewed project fact | A sourced, owned claim with bounded validity and correction/erasure routes. Its existing owner keeps it; common knowledge admits only a fact without one. | [Memory and Context](../governance/memory-and-context.md) |
| Enforced limit | A limit a named mechanism in this repository applies. Everything else is advisory, however firmly it is stated. | [Budget and Context](../governance/budget-and-context.md) |
| Advisory limit | An obligation on the accountable agent with no mechanism applying it. Unmet, it is a reporting defect, not a control failure. | [Budget and Context](../governance/budget-and-context.md) |
| Correction loop | One observe, change, observe-again cycle against a named check. Work that does not re-run the check is not an iteration. | [Harness Governance](../governance/harness-library.md) |
| Failure identity | The diagnostic code with its path where a check emits one, otherwise the normalized first error line. Used to detect a repeat. | [Harness Governance](../governance/harness-library.md) |
| Handoff | A Task-backed projection rechecked against current Git, path, fact and approval state before resume; it transfers no authorization. | [Agent Handoff](../prompts/agent-handoff.md) |
| Product support | The provider ships the capability. Distinct from repository adoption and from executed runtime evidence. | [Provider Support Matrix](../governance/provider-support.md) |
| Repository adoption | This repository has chosen to use a supported capability. Absence of adoption is not evidence of missing support. | [Provider Support Matrix](../governance/provider-support.md) |
| Runtime evidence | An executed observation in a named runtime at a named version. A parsed file, a rendered byte, and a documented feature are not runtime evidence. | [Harness Governance](../governance/harness-library.md) |
| Not run | A check that was not executed. It is not a pass, and it names its owner and resume condition. | [Quality Standards](../governance/quality-standards.md) |
| Derived project | A repository created from this template and personalized by bootstrap. Its stack is declared at intake, not assumed here. | [Project Initialization Intake](../governance/project-initialization-intake.md) |
| Transient support | Ignored `_workspace/**` output. Useful, never authority, and never evidence that an outcome was recorded. | [Memory and Context](../governance/memory-and-context.md) |

## Maintenance

The Governance Architect owns this glossary. A term earns an entry only when its
absence has caused, or would plainly cause, two readers to act on different
meanings. A term is removed when its owning document defines it clearly enough
that the entry adds nothing.

When an owning document changes a term's meaning, this entry is corrected in the
same change. An entry that contradicts its owner is a defect in this file and
never a competing definition.

## Related Documents

- [Common Knowledge Index](./README.md)
- [Project Map](./project-map.md)
- [Documentation Protocol](../governance/documentation-protocol.md)
- [Quality Standards](../governance/quality-standards.md)
