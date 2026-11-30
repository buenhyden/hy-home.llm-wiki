---
name: "rule-conformance-audit"
description: "Measure a declared rule against the repository's own corpus and history to find a rule that is declared, believed, and not actually enforced. Use this Skill when a check reports green but the rule it names may never have run, when a policy statement has no observed enforcement, when a limit or prohibition needs its real violation count before it is trusted, or when deciding whether an existing check's reach matches the rule it claims to cover."
metadata:
  title: "Rule Conformance Audit"
  version: "2.1.0"
  type: "governance/skill"
  status: "active"
  owner: "QA Inspector"
  updated: "2026-10-09"
---

# Rule Conformance Audit

## Purpose

Measure a declared rule against the repository's own corpus and history, and
return whether that rule is enforced, unenforced, or enforced over a narrower
reach than it claims.

This Skill carries no rule of its own. It reads whatever rule its owner
declares and asks a single question the owner cannot answer about itself: has
this rule actually been obeyed, and if it was violated, did anything report it?
A rule and the check that names it can both be correct while nothing connects
them, and that state is invisible from either side.

## Preconditions

- One rule is named, together with the document that owns it. A rule with no
  owner is a different finding and belongs to `governance-audit`.
- The rule is observable in tracked evidence: file content, commit history,
  configuration, or command output. A rule about intent or about work done
  outside this repository cannot be measured here and is recorded as
  unmeasurable rather than as satisfied.
- The audit is read-only. It changes no tracked file. A repair that follows is
  a scoped mutation under
  [Approval Boundaries](../../governance/approval-boundaries.md).
- The check that claims to enforce the rule is read from its own source, not
  from a description of it. Name the population, revision and any applicable
  actual resource/cancellation conditions.
  Skill portability observations come from
  [Skill Package Conformance](../skill-package-conformance/SKILL.md); this audit
  measures the reach of that result rather than implementing its graph.

## Procedure

1. State the rule as a predicate over concrete evidence before looking at
   anything. "Subjects are at most seventy-two characters" is measurable.
   "Commits are well described" is not, and saying so early prevents an audit
   that can only confirm itself.

2. Name the check that is supposed to enforce it and read that check's own
   source. Record its reach in the same terms as the predicate: which files,
   which stage, which commits, which paths. Reach is where this class of defect
   lives, so a vague answer here is the finding.

3. Measure the predicate over the whole population, not a sample the check
   already covers. Sampling only what the check reads reproduces the blind spot
   under audit. Count conformant and non-conformant separately and keep the
   non-conformant identifiers.

4. Compare the two results. A measurable rule lands in one of three outcomes,
   and naming which one is the point of the audit. A rule that could not be
   stated as a predicate never reached this step and is recorded as
   `unmeasurable` instead. Choosing between them is a reading rather than a
   lookup, so the worked cases that separate them live in
   [`references/outcome-vocabulary.md`](./references/outcome-vocabulary.md);
   read it here, and read it especially before recording `enforced`, which is
   the one an unexamined green run produces by default.

   - **Enforced.** No violations, and a deliberate violation is reported. Both
     halves are required: zero violations with a check that reports nothing is
     the defect, not the proof.
   - **Unenforced.** Violations exist in the population and the check reports
     green. Establish why the check did not see them — an empty input, a
     narrower path set, a stage that never ran, a filter applied above it.
   - **Narrower than claimed.** The check reports correctly over a subset. Name
     the uncovered remainder in the same terms as the predicate.

5. Confirm any "enforced" or repaired result with a deliberate violation in an
   isolated disposable fixture prepared by its authorized owner. Observe both
   failing and adjacent valid states; never seed a defect into the current
   worktree during this read-only audit. A check never seen to fail has not
   been shown to enforce the predicate.

6. Return the result to the owning Spec Task owner with every field below, including
   the ones that came out empty. This audit cannot name a fixed command, because
   the caller chooses the rule; what it can fix is the shape of the answer, and
   a missing field is how an unasked question disguises itself as a clean one.

   ```text
   conformance_audit:
     predicate: the rule as a test over tracked evidence
     rule_owner: the document that declares it
     check: the check claiming to enforce it, or none
     check_reach: files, stage, paths, or commits it actually reads
     population: what the predicate was measured over
     conformant: count
     non_conformant: count, with identifiers
     outcome: enforced | unenforced | narrower_than_claimed | unmeasurable
     seeded_break: what was broken, what reported, and how it was restored
   ```

   When the outcome is not `enforced`, the repair and the check that would hold
   it closed are separate named work, not part of this audit.

## Verification

The audit is complete when the step 6 record survives these four readings. They
are ordered so the cheapest disqualification comes first.

1. **Every field is present.** A field left out is an unasked question, and an
   incomplete audit is worth less than none because it will be cited as one.
2. **`population` is wider than `check_reach`.** If they are equal, the audit
   measured the check against itself and can only ever return `enforced`.
3. **`non_conformant` carries identifiers, not just a number.** A count with
   nothing behind it cannot be re-checked by the next reader, and the identifiers
   are what the repair works from.
4. **`seeded_break` is filled whenever `outcome` is `enforced`.** A check that
   has not been seen to fail has not been shown to enforce anything, so this is
   the one field that turns the outcome from a belief into a measurement.

Where the caller's own tooling produces the counts, quote its output rather
than the conclusion drawn from it, and read that output rather than its exit
code alone: one run can report more than one thing at a time.

## Failure Behavior

- STOP when the rule cannot be expressed as a predicate over tracked evidence,
  and record it as unmeasurable with the reason. An unmeasurable rule reported
  as satisfied is worse than no audit.
- STOP before repairing anything. Measuring and changing in one pass loses the
  before-state that makes the result reviewable.
- Report a check whose reach cannot be determined from its own source as
  undetermined reach. That is a finding about the check, not a gap in the audit.
- Record a skipped, empty, or not-applicable check result as exactly that. It is
  the signature of this defect class, not a pass.
- Never adjust the predicate to match what the check happens to cover. The
  distance between them is the result being measured.
- If history, a tool or an isolated fixture is unavailable, or the audit times
  out, preserve the measured subset and mark the remaining population
  unmeasured. Retry only the missing measurement after its prerequisite changes
  under actual resource/cancellation conditions; a partial population cannot
  earn enforced. No general work deadline or audit-attempt budget is required.

## Related Documents

- [Outcome Vocabulary](./references/outcome-vocabulary.md)

- [Quality Standards](../../governance/quality-standards.md)
- [Formatting and Linting Ownership](../../governance/formatting-and-linting.md)
- [Budget and Context](../../governance/budget-and-context.md)
- [CI Quality Check](../ci-quality-check/SKILL.md)
- [Governance Audit](../governance-audit/SKILL.md)
- [QA Inspector](../../roles/qa-inspector.md)
