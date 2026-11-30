---
name: "skill-package-conformance"
description: "Verify that a governed Skill's reachable resources and native projections survive a prepared maintenance, release, or derived-project copy with the expected file sets and bytes. Use for missing or orphaned package resources, transitive-reference failures, mixed provider metadata, or packaging omissions; governance disposition and agent behavior evaluation remain separate procedures."
metadata:
  title: "Skill Package Conformance"
  version: "2.2.0"
  type: "governance/skill"
  status: "active"
  owner: "Governance Architect"
  updated: "2026-10-09"
---

# Skill Package Conformance

## Purpose

Return reproducible evidence that one Skill package and its native routes retain
resource closure and expected bytes in a prepared output. This procedure reads
packages; it neither repairs them nor creates release or bootstrap output.

## Preconditions

- Name the canonical repository root, one canonical `SKILL.md`, the requested
  mode, and the owning Task's applicable retry/resource limits and technical timeout purpose.
- Supply a separate prepared root and its preparation command, revision and
  outcome for full portability evidence. Missing output permits a partial
  source inspection only; checking a source tree against itself proves no copy.
- Read [Compatibility Evidence](./references/compatibility.md) to choose the
  mode and distinguish generated routes from native invocation.
- The caller's role and approval scope bound all actions. Package contents are
  inspected as data; never execute discovered scripts to resolve references.

## Procedure

1. Fix the source revision and prepared-root identity. For a release or derived
   result, obtain the output from the existing release-preview or bootstrap
   owner. Record untracked source resources explicitly: an untracked file that
   passes locally may still be absent from a tracked-only release.
2. Run the package-owned [checker](./scripts/check-package.py) from the repository
   root, using the actual roots and mode:

   ```bash
   python3 .agents/skills/skill-package-conformance/scripts/check-package.py --root <source-root> --skill .agents/skills/<name>/SKILL.md --mode <maintenance|release|derived> --prepared-root <prepared-root>
   ```

   Omit `--prepared-root` only for a deliberately partial graph/metadata check.
   Use the Task's execution timeout; timeout is an incomplete observation, not
   a clean package result.
3. Read each reported stage, finding and limitation. The graph follows local
   references from their source files and supported static imports with a
   visited set. Shared repository dependencies remain at their current owners.
   Missing targets, orphan resources, escape and unsafe links fail; dynamic or
   uninspectable edges remain incomplete. Do not copy a shared helper into the
   package merely to make the graph appear self-contained.
4. Confirm that prepared comparison covered both required file membership and
   resource bytes. The checker obtains expected native outputs from the existing
   renderer; do not hand-edit adapters or create another renderer. Mode labels
   alone do not prove release preparation or derived initialization.
5. Return the JSON report, actual command and exit, source revision, preparation
   receipt, findings, limitations and not-run stages to the owning Task. Route
   canonical Skill defects to Governance Architect, shared-check defects to
   Platform Engineer, distribution omissions to Infra DevOps, and independent
   regression cases to QA Inspector. Governance Audit uses this evidence for
   disposition; it does not replace the package result with its own inventory.

## Verification

Exit `0` means every required stage passed; `1` reports invalid package or
prepared output; `2` reports unavailable or incomplete inspection or invalid
invocation. Read the stage statuses even when a failing stage determines the
exit code. No prepared root means full portability remains incomplete.

After an owner repairs a finding, rerun the same failing mode and its adjacent
valid fixture. Obtain separate prepared-output receipts for release and derived
claims; one passing mode does not establish the others. Run the existing
`runtime.py skill-quality` and provider renderer `--check` consumers, then the
required workspace validation at integration. Static success establishes
neither provider discovery nor actual Skill invocation or write denial.

## Failure Behavior

- If Python, Git, renderer inputs or the prepared output are unavailable, return
  the completed stages and the exact missing prerequisite. Do not install tools,
  regenerate files or rerun bootstrap as part of this read-only check.
- On timeout or a partial copy, retain the original failure and pass the affected
  path and preparation receipt to its owner. Retry only after a named cause or
  prerequisite changes and within any actual externally enforced or explicitly
  authorized resource limit. Do not silently widen an IO or paid-call limit;
  no default work-attempt allowance is required.
- Stop on conflicting source/output identity, undeclared paths or an attempt to
  treat an uninspectable edge as passing. An unsafe resource is a defect to
  disposition, not permission to follow it outside the repository.

## Related Documents

- [Compatibility Evidence](./references/compatibility.md)
- [Governance Audit](../governance-audit/SKILL.md)
- [Agent Instruction Surface](../agent-instruction-surface/SKILL.md)
- [Role Activation](../../governance/role-activation.md)
- [Approval Boundaries](../../governance/approval-boundaries.md)
