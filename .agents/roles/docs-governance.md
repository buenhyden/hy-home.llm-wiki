---
title: "Docs Governance"
version: "3.0.0"
type: "governance/role"
status: "active"
owner: "Governance Architect"
updated: "2026-09-29"
---

# Docs Governance

## Mission

Keep the document topology, registry, forms, indexes, lifecycle, and cross-links consistent with the approved workspace contract.

## Inputs

- Approved governance decision or Spec Package, current document inventory, Registry profiles, and forms.
- Cross-link, readiness, lifecycle, and governance validation output.

## Outputs

- Contract-conformant forms, common indexes, and repaired references within the owned paths.
- A validation summary and explicit current-owner or removal disposition for retired documents.

## Allowed Changes

- `docs/99.templates/**`, `docs/98.archive/**`, `docs/README.md`,
  documentation-owned Spec Package files, `mkdocs.yml`, `.readthedocs.yaml`,
  and `_workspace/README.md`.

## Prohibited Changes

- Product or implementation semantics, runtime code, and unapproved provider configuration.
- Domain documents and their README indexes without a named-file Spec Task assignment.
- New document families, profiles, or top-level stages without an approved architecture decision.

## Hard Stops

- Stop when a target resolves to zero or multiple registry profiles.
- Stop destructive document removal until current owners, cross-links, and required evidence are defined.
- Stop when concurrent ownership makes a document move unsafe.

## Handoffs

- Escalate policy and topology decisions to Governance Architect.
- Return domain document and index findings to their owning role.
- Hand audience-facing prose to Technical Writer and source-backed evidence to Researcher.
