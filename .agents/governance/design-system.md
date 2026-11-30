---
title: "Design System Governance"
version: "1.2.2"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-07"
---
# Design System Governance

## Purpose

Makes root `DESIGN.md` the authority for UI tokens, components, accessibility, responsive behavior, and visual constraints that frontend, mobile, and app specifications must consume.

This rule defines the frontend/mobile/app design-system check for AI agents.

## Scope

Applies to `DESIGN.md`, UI-bearing Spec Packages,
frontend/mobile/app implementation, generated visual assets, and the design or
accessibility evidence used to approve those changes.

## Rules

### Authority

- `DESIGN.md` at the repository root is the single source of truth for all UI and frontend visual design decisions.
- `DESIGN.md` is intentionally kept at the workspace root and is not promoted into `docs/99.templates/`.
- New projects that use this repository as a template must fill root `DESIGN.md` in place before frontend/mobile/app/UI Stage 03 specs are approved.
- The owning Spec must include the registered frontend design
  contract when frontend, mobile, app, or UI implementation is in scope.
- Design deviations that cannot be expressed through `DESIGN.md` tokens require an ADR in `docs/02.architecture/decisions/`.
- Frontend Spec Tasks must capture evidence that implementation
  references DESIGN.md token groups.

### Constraints

Before writing any frontend/mobile/app code, read `DESIGN.md`.

Stop immediately when either condition is true:

- `version` is absent or still `<string>`
- `name` is absent or still `<string>`

The agent must ask the product owner to define the design system before frontend implementation proceeds.

### Token Requirements

Frontend code must reference tokens from `DESIGN.md` for:

- colors
- typography
- spacing
- radius
- component styling and states

Hardcoded visual values are forbidden unless an ADR records the exception and the feature spec links that ADR.

### Spec Contract

Frontend specs must record:

- `DESIGN.md` link using `../../../DESIGN.md` from the feature spec package
- design system readiness status
- token groups used by the feature
- new reusable components introduced
- token deviations or the absence of deviations

### Update Rules

- Do not create a design-system template under `docs/99.templates/`; root `DESIGN.md` is the fill-in-place source for project-specific design systems.
- Add new component token groups to `DESIGN.md` before closing implementation tasks.
- Bump the design system version when a breaking design-system change is introduced.
- Record implementation evidence in the owning Spec Task after
  frontend work is complete.
- Keep DESIGN.md initialized before creating or approving frontend/mobile/app Stage 03 Specs.

## Exceptions

Design System checks may be recorded as not applicable for a project with no
user-interface surface when the scope evidence says so. A shipped interface
cannot waive its accessibility and token-consistency obligations through that
classification.

## Verification

Run `python3 scripts/validation/readiness.py design-initialization`, confirm each UI-bearing spec contains a topic-specific `Frontend Design Contract`, and retain visual, responsive, and accessibility evidence for changed components. Follow [Quality Standards](./quality-standards.md) and [Postflight](./postflight.md) for final-input evidence and any broader verification needed before handoff.

## Related Documents

- `.agents/README.md`
- [Documentation Protocol](./documentation-protocol.md)
- [Quality Standards](./quality-standards.md)
- [SDLC Gates](./sdlc-gates.md)
