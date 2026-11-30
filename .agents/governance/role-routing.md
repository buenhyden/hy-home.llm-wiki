---
title: "Role Routing"
version: "3.3.0"
type: "governance/control"
status: "active"
owner: "Governance Architect"
updated: "2026-10-09"
---

# Role Routing

## Purpose

Ensure every provider adapter projects the canonical role files without
copying role policy or relying on a second inventory fixture.

## Control

The canonical inventory is the current Markdown filename set under
`.agents/roles/`, excluding its README. For each `<id>`:

- `.claude/agents/<id>.md` provides Claude-native metadata and one link to
  `roles/<id>.md`;
- `.codex/agents/<id>.toml` provides Codex-native metadata and one route to
  `roles/<id>.md`.

The common role manifest owns descriptions and abstract model classes. Each
provider-owned `role-projections.json` owns native model, effort, permission
and Skill metadata. Every Claude role projection declares a `tools` allowlist
granting what its canonical Inputs and Outputs require and nothing further;
an absent Claude allowlist grants every subagent tool and is a defect. The allowlist is tool-level and does not enforce
the role's path ownership. Mission, permissions, hard stops, and handoffs exist
only in the canonical role file.

A canonical definition establishes role availability. A generated adapter does
not prove provider discovery, and discovery does not activate the role for a
Task. Activation and its intake prerequisites belong to
[Role Activation](./role-activation.md).

## Enforcement

Runtime validation derives the role set from canonical role filenames and
rejects a missing, extra, duplicate, or mismatched adapter; more than one
canonical route; copied role sections; and concrete provider model metadata on common
role assets. It validates the common and both native source sets together;
intake keeps model mappings empty without dropping permission restrictions. No TSV, count-only fixture, or document table owns the role inventory.

## Evidence

Focused runtime validation records canonical/adaptor set equality, route
cardinality and provider metadata shape.

## Exceptions

There are no aliases. A role addition, removal, or rename changes the canonical
role file, both provider adapters, indexes, and runtime tests in one approved
logical change.

## Verification

Run `python3 scripts/validation/runtime.py contracts` and
`python3 scripts/validation/runtime.py skill-quality`, then inspect the changed
role and adapter diff.

## Related Documents

- [Roles](../roles/README.md)
- [Role Activation](./role-activation.md)
- [Provider Support](./provider-support.md)
- [Harness Governance](./harness-library.md)
