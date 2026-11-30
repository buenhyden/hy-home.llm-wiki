---
title: "Template Document Lifecycle and Ownership"
version: "9.0.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-06"
---

# Template Document Lifecycle and Ownership

## Purpose

Keep the working tree limited to current authority, current evidence, and
current work while delegating each document's state machine to Stage 99.

## Scope

Applies to governed documents, reusable forms, derived-project seeds, current
Spec Packages, `dev`-maintained Stage 90 evidence, and exceptional Stage 98
Tombstones.

## Rules

1. The selected Registry profile owns path, identity, allowed keys and sections,
   lifecycle states and transitions, form, exception class, and retention mode.
   Prose explains meaning and must not define a second state graph.
2. Profiles select only the common vocabulary their family actually produces.
   Requirement approval, ADR acceptance, Task execution, Incident response, and
   Postmortem publication remain distinct domain semantics. Withdrawal or
   supersession exists only where the profile declares and can satisfy it.
3. Stage 01, 02, 05, and standing Stage 00/99 documents retain current authority.
   Stage 03 contains current Spec work. Stage 90 contains only selected current
   Audit, Research, and Data evidence on the maintenance surface.
4. A Spec declares `SPEC-####` in `artifact_id`; its Plan and Tasks reference the
   direct owner through one-element `parent_ids`: Plan to Spec and Task to Plan.
   Tasks own execution input. Under the authority-only contract, Spec and Plan
   retain authority status and the shared read-only view derives execution and
   completion. Historical packages preserve their selected generation and
   bounded behavior under Documentation Protocol. Indexes carry navigation.
   Completion requires Task evidence, full acceptance coverage, review and the
   Plan's sole receipt promoting durable meaning to its current Stage 00, 01,
   02 or 05 owner.
5. Lifecycle state and disposition are separate contracts. The
   [Documentation Protocol](./documentation-protocol.md) owns disposition
   meaning, movement, citation, and current-authority boundaries.
6. Every profile selects one registered retention mode. Stage 98 catalog
   envelopes own provenance for moved or sealed records; this policy does not
   restate their fields or payload-mutation rules.
7. Historical-evidence citation and current-link repair follow the Documentation
   Protocol. No lifecycle state creates a redirect, compatibility copy, or
   current authority dependency by itself.
8. The maintenance surface retains its selected current Stage 90 evidence. The
   release-template projection keeps the registered empty routing structure. Generated evidence remains
   transient under `_workspace/**` unless a registered profile and approved
   owner explicitly promote it.
9. Runtime caches, diagnostics, previews, auth material, personal notes, and
   provider memory are never document authority. Hosted or live outcomes are
   not inferred from repository-static validation.

Derived-project bootstrap creates only the smallest current seed required by
intake. Template-maintenance Stage 90 bodies are omitted from the release
projection and are not copied into a derived project.

## Exceptions

A standing Incident or Postmortem may remain when law, audit, or operations
policy defines a current retention need. The owning Operations policy must name
that need. No exception creates a redirect or SHA-based recovery contract.

## Verification

Run Registry/document validation, lifecycle tests, current-link validation, and
strict distribution checks. Confirm no replaced, withdrawn, or resolved payload
remains current authority, completed Stage 03 packages await only explicitly
authorized disposition, and every retained body is coherent under its governing
profile and catalog envelope, and unselected Stage 90 packages, compatibility
copies, and redirects are absent. Confirm the maintenance source keeps its
current evidence while the release output retains only the skeleton admitted
by the distribution validator, with no maintenance records or broken links.

## Related Documents

- [SDLC](./sdlc.md)
- [Documentation Protocol](./documentation-protocol.md)
- Project Architecture (`docs/02.architecture/README.md`)
- Document Registry (`docs/99.templates/registry.json`)
