---
name: "agent-instruction-surface"
description: "Audit and change the common Stage 00 instruction authority and the two native provider adapter sets without creating another policy or inventory owner. Use this Skill when adding, removing, or renaming a canonical role or its native adapter, when adding or reviewing a governed Skill, or when auditing root routers, provider claims, hooks, MCP, or other executable integrations for authority drift."
metadata:
  title: "Agent Instruction Surface"
  version: "3.2.0"
  type: "governance/skill"
  status: "active"
  owner: "Governance Architect"
  updated: "2026-10-09"
---

# Agent Instruction Surface

## Purpose

Audit and change the common Stage 00 instruction authority and the two native
provider adapter sets without creating another policy or inventory owner.

## Preconditions

The boundaries this audit measures against are not restated here. A copy of a
rule is a second place it can change, and drift between an owner and its copy
is the defect this Skill exists to find; a procedure that carried its own copy
would be one of the surfaces under audit. Read each boundary from its owner
before forming a conclusion, and cite the owner rather than this Skill when
reporting one.

Name the source revision, changed surfaces, provider scope, owning Task and
applicable resource/cancellation constraints before starting. This procedure owns the change graph;
resource portability findings use
[Skill Package Conformance](../skill-package-conformance/SKILL.md).

### Required Reading

1. `.agents/README.md` — which surface owns policy, roles, Skills, prompts and
   knowledge; the one-concern-one-owner rule; provider-native hooks; and the
   MCP opt-in
2. `.agents/governance/standards.md`
3. `.agents/governance/harness-library.md`
4. `.agents/governance/role-routing.md`
5. `.agents/governance/approval-boundaries.md`
6. `.agents/governance/provider-support.md`
7. `.agents/governance/sdlc-gates.md` — the transitions the hard stops below
   forbid an adapter from weakening
8. `AGENTS.md` and `CLAUDE.md`

## Procedure

### Step 1 — Derive the Three Filename Sets

Run these commands from the repository root:

```bash
bash .agents/skills/agent-instruction-surface/scripts/surface-inventory.sh
```

The script is owned by this Skill and prints the three sets in the report's
own field names. It prints the inventory only; whether the sets agree is a
verdict, and `runtime.py contracts` owns it.

Compare the complete sorted sets. Do not use a fixed count, a hand-maintained
inventory, or a third projection as evidence.

### Step 2 — Check Authority and Adapter Content

For every native adapter, confirm exactly one route to its same-name canonical
role and only provider-required metadata or mechanics. Compare root and
provider files with their Stage 00 owners and reject copied policy or role
bodies.

### Step 3 — Check Executable Integrations and Provider Claims

Inspect native settings and tracked executable routes. Confirm every hook is
provider-local, every executable integration has recorded approval and
rollback, no default MCP server or credential baseline is tracked, and every
product-support claim cites official documentation. Distinguish tracked
adoption and static validation from verified native invocation in Task evidence.

### Step 4 — Change the Surface

For a role change, update the canonical role and its description/class in
`.agents/roles/role-projections.json`. Native model, effort, permission, Skill
and catalog metadata belong in `.claude/role-projections.json` or
`.codex/role-projections.json`; change only the affected provider source. Run
`python3 scripts/harness/render-provider-projections.py --write`, then `--check`;
never edit generated adapters manually. Keep the source, renderer, adapters,
and affected tests in one logical change. For a Skill change, update
`.agents/skills/<name>/SKILL.md` and refresh the governed Skill
catalog. Have the authorized source owner perform writes; selecting this Skill
does not expand the caller's role. For resource or distribution changes, obtain
the package-conformance report before handoff. Record scope and evidence in the
owning Spec Task.

### Step 5 — Report the Surface

Return every field, including the empty ones. An omitted field and a field with
nothing in it read the same in a report and mean opposite things: one says the
question was asked and answered, the other says it was never asked.

The report's form is
[`assets/surface-audit.schema.yaml`](./assets/surface-audit.schema.yaml),
which this Skill owns and nothing else uses. Fill every key it declares.

## Verification

Select commands for the questions affected by the actual input, and quote each
observed result next to the field it settles. Apply Quality Standards and
Postflight to retain valid evidence and refresh affected checks; handoff alone
adds no aggregate:

| Command | What it settles |
| --- | --- |
| `python3 scripts/validation/runtime.py contracts` | the canonical and native adapter sets agree, and no adapter was hand-edited |
| `python3 scripts/validation/runtime.py harness-contract` | no retired harness surface has come back, common authority holds, and Stage 00 tracks no work-state document |
| `python3 scripts/validation/runtime.py skill-quality` | no governed Skill carries a document-form block, a table whose header names an owned inventory, or a Registry profile beside a document path |
| `python3 scripts/validation/runtime.py doc-governance` | the root routers still resolve to their Stage 00 owners |
| `python3 scripts/harness/render-provider-projections.py --check` | the generated adapters match their manifest, with a second run changing nothing |
| `bash scripts/ws.sh validate` | broader current-surface verification when impact cannot be bounded or the current phase requires it |

The set-agreement row was measured, not assumed. Deleting one rendered
adapter and hand-editing another were both seeded: `runtime.py contracts` and
the renderer reported each, and `harness-contract` passed both times. It was
credited with this question for a while and answers a different one.

That skill-quality row states the three shapes the check reads, not the general rule. The
rule is that a Skill routes to an owner instead of republishing what the owner
holds; the check sees fenced form blocks, table headers, and a profile named
beside a path. Republication written as ordinary prose is outside its reach, so
a report that cites this command records what it settles rather than the rule.

A field in the report that no command settles is a judgement, and the report
says so rather than presenting it as an observation.

## Failure Behavior

On unavailable tooling or timeout, return the completed inventory and checks,
the unanswered report fields and the next owner. Retry only the affected check
after its prerequisite or source changes, under any applicable actual resource
limit and the failure, stagnation, cancellation and authorization conditions in
[Harness Governance](../../governance/harness-library.md). No ordinary work
budget or correction allowance is required.
Never regenerate or install a runtime merely to avoid reporting incomplete
native evidence.

### Hard Stops

- STOP on any canonical, Claude, or Codex filename-set difference.
- STOP when a root or provider adapter duplicates a policy or role body.
- STOP when an executable integration lacks explicit approval or rollback.
- STOP when a claim of successful native behavior lacks execution evidence.
  Product support and unadopted capabilities remain separately labeled.
- STOP when an adapter weakens Stage 00 lifecycle, approval, role, Scope Gate,
  Authorization Gate, or Integration Gate authority.

## Related Documents

- [Standards](../../governance/standards.md)
- [Harness Governance](../../governance/harness-library.md)
- [Approval Boundaries](../../governance/approval-boundaries.md)
- [Role Routing](../../governance/role-routing.md)
- [Provider Support](../../governance/provider-support.md)
- [Governance Architect](../../roles/governance-architect.md)
