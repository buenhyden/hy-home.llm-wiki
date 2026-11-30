---
title: "Skill Package Compatibility Evidence"
version: "1.0.0"
type: "governance/skill-reference"
status: "active"
owner: "Governance Architect"
updated: "2026-09-29"
---

# Skill Package Compatibility Evidence

## Purpose

Select the prepared output and evidence boundary for
[Skill Package Conformance](../SKILL.md). Read this reference when choosing a
mode or interpreting a result that could be mistaken for native behavior.

## Reference

| Mode | Prepared output supplied by the caller | What a passing comparison supports |
| --- | --- | --- |
| maintenance | Separate checkout or fixture prepared from the stated maintenance revision | That copy retains the selected package and generated routes |
| release | Actual isolated output of the existing release preparation command | That release output retains the required resource set and bytes |
| derived | Actual isolated project after the existing bootstrap transition | That initialized output retains the package and routes; record derived identity separately |

The mode is a claim about the supplied output, not an instruction to create it.
The report must include the preparation command and outcome. A fixture copied by
hand can exercise comparison logic but cannot prove the release or bootstrap
consumer preserves resources. New files must enter the isolated fixture's Git
inventory when that consumer selects tracked files; this is not authorization
to stage the user's working tree.

The common package is the source. Claude's generated entrypoint routes back to
that package; Codex's generated `agents/openai.yaml` sits beside its common
entrypoint. Their metadata differ by provider. Compare each with the existing
renderer's output and preserve source bytes, rather than copying one provider's
metadata into the other. Current invocation policy is explicit-only; packaging
cannot enable implicit calls, change tools, or widen filesystem permissions.

The graph checks inspectable local resources and supported static imports.
Dynamic imports or source expressions have no inferred target and remain
incomplete. A shared repository dependency is checked at its owner rather than
counted as a package member. A reachable cycle is visited once; it does not
justify removing a resource or rerunning package code to discover an edge.

Keep the evidence levels separate: graph/metadata conformance, generated-byte
equality, actual distribution comparison, provider discovery, invocation, and
runtime permission enforcement. The first three do not establish the last
three. Account access, hooks and provider trust are outside this checker and
remain unobserved unless an independent native run supplies its own evidence.

## Related Documents

- [Skill Package Conformance](../SKILL.md)
- [Provider Support](../../../governance/provider-support.md)
- [Governed Skills Catalog](../../README.md)
