---
name: "change-review"
description: "Classify the findings of a proposed change by severity and issue a verdict from a fixed set, so that two reviews of the same change produce comparable output. Use this Skill when a diff is reviewed against its approved scope, its acceptance criteria, and its validation evidence."
metadata:
  title: "Change Review"
  version: "2.2.0"
  type: "governance/skill"
  status: "active"
  owner: "Code Reviewer"
  updated: "2026-10-09"
---

# Change Review

## Purpose

Classify the findings of a proposed change by severity and issue a verdict from
a fixed set, so that two reviews of the same change produce comparable output.
Use this Skill when a diff is reviewed against its approved scope, its
acceptance criteria, and its validation evidence.

## Preconditions

- A defined change set exists: the diff, its changed-path inventory, and the
  revision that fixes it. A subject that moves during the review has no
  reproducible result.
- The contracts the change answers to are identifiable and current: the
  Requirement it serves, the accepted Architecture Decisions it touches, the
  acceptance criteria of its Spec Package, and the Stage 00 policy that binds
  its paths. A finding with no contract behind it is a preference.
- Confirm the reviewer is a separate agent from the author under
  [Role Activation](../../governance/role-activation.md), with read-only scope.
  Apply [Quality Standards](../../governance/quality-standards.md) to determine
  the semantic-review obligation and its evidence; a role-label change is not
  an independent assignment.
- This procedure reads and reports. It edits nothing it reviews, and it grants
  its caller no permission the caller does not already hold; a finding is
  recorded for its owner rather than repaired here.
- The change's validation commands, required tools and applicable resource constraints are
  supplied, or their absence is itself observable.
- Canonical role intent is read from `.agents/roles/`, not from a provider
  adapter.
- The fields an actionable finding carries beyond the three below are owned by
  [Quality Standards](../../governance/quality-standards.md); this Skill sets
  the severity rule and the verdict rule, not the report format.

## Procedure

1. Fix the review scope before reading for defects: the revision under review,
   the paths it changes, and the paths it is authorized to change. Record where
   these disagree; that disagreement is itself a candidate finding.
2. Collect the contracts named in the Preconditions and read them now, while
   nothing has been classified. Contracts gathered after a defect is found tend
   to be the ones that justify the tier already chosen.
3. Read the change and record each candidate defect in the finding form. A
   finding carries three parts: its **location**, the file and the line or
   symbol where it sits; its **evidence**, the observed text, behavior, or
   command output that shows it; and the **contract it violates**, named and
   cited as a current document rather than paraphrased. A candidate that cannot
   carry all three is not yet a finding. Without a location it is unactionable,
   without evidence it is an assertion, and without a contract it is a taste.
4. Classify every finding by applying these three rules. Two questions decide
   the tier: whether a current contract is violated, and whether merging the
   change as written realizes the violation.

   **Blocking.** A finding is blocking when a current contract is violated and
   merging the change as written realizes the violation. Realized means the
   defect is present in the merged result with no further change, no particular
   input, and no future edit required to reach it: a wrong result the change
   produces, data it exposes or destroys, a security control it removes or
   bypasses, a path it writes that its authorized scope does not cover, or an
   acceptance criterion it leaves unmet or unevidenced. Size, effort, and
   authorial intent are outside the test. A one-character defect that realizes
   a violation is blocking, and a large rewrite that realizes none is not.

   **Advisory.** A finding is advisory when a current contract is violated and
   merging the change as written does not realize the violation. Two shapes
   fall here: a latent violation, reachable only under an input, configuration,
   or later change that this diff does not introduce; and a violation of a
   quality standard that degrades the change without falsifying it, such as
   naming, structure, duplication, a test weaker than the contract asks for, or
   documentation that is stale rather than wrong. An advisory finding states
   what would satisfy the contract, and is not by itself grounds for
   withholding approval.

   **Informational.** A finding is informational when no current contract is
   violated. It records what a later reader would otherwise rediscover: an
   observation about the change's context, an unintended but permitted
   consequence, a follow-up the change makes available, or a preference held by
   the reviewer and by no rule. It carries no obligation and is stated as an
   observation rather than as a request. A preference the reviewer believes
   should bind is raised as a proposed contract change; it is not promoted into
   the advisory tier to give it force.

5. Resolve a tier that could be read two ways by answering the two questions in
   order rather than by weighing how serious the finding feels. When it is
   unclear whether a contract is current, read the contract; do not lower the
   tier to avoid the question.
6. Select the verdict only now, from the classified set. Three verdicts exist
   and each states the basis it rests on.

   **approve** requires zero blocking findings and a stated validation basis:
   the traceability from the change to its accepted contracts, the tests the
   contracts require, and the evidence that those tests executed on this
   revision. Any advisory and informational findings are reported alongside the
   approval; approving does not close them.

   **request-changes** requires at least one blocking finding that revision
   within the change's approved scope can close. It is issued with the full
   classified set, so the author can see exactly which findings the next
   revision must clear.

   **reject** requires a blocking finding that revision within the change's
   approved scope cannot close: a critical security defect, a violation of an
   ownership or authorization boundary, a correctness failure with no remedy
   inside this change, or a premise the accepted contracts contradict. Reject
   names which of these applies and what would have to change elsewhere first.

7. Return the classified findings, verdict and validation basis to the Spec
   Task owner for recording. Name the semantic questions actually examined,
   paths read and any unreviewed or inconclusive scope, following the Quality
   Standards evidence contract. A read-only reviewer edits no Task; a verdict
   without its classified set is an opinion with a label.

The order in steps 4 through 6 carries the control. A verdict chosen first
selects its findings: a review that has decided to approve reads a realized
violation as latent, and one that has decided to reject promotes an observation
into a contract breach. Classifying each finding on its own, then reading the
verdict off the set, is what makes two runs comparable.

## Verification

What a command settles here is narrow, and saying so keeps a review from being
reported as verified when only a section was present.

**Inspect actual execution evidence, not just the author's summary.** Check
that the applicable commands ran, their output supports the claimed result,
and the observed inputs match the reviewed subject, including any uncommitted
diff. Reuse that evidence when it is current and sufficient. When evidence is
missing, stale, contradictory or insufficient, run the affected check and
inspect its actual output. Do not repeat an unchanged full profile merely to
establish that the reviewer is independent.

Final-input evidence follows [Git Workflow](../../governance/git-workflow.md)
and Quality Standards: retain valid unchanged-input observations, refresh
affected checks, and select broader verification when impact cannot be bounded.
Final handoff alone does not require another aggregate. Actual output is
reviewed by the independent agent. An unresolved failure on applicable current
inputs is a blocking finding under step 4, whatever the change claims about
its own checks. Resolve findings using current, sufficient evidence under
[Quality Standards](../../governance/quality-standards.md); retain a failed
aggregate's actual result rather than relabelling it as passed. A check that
is skipped or unavailable is not a pass and is recorded as unevidenced.

The rest is reading, and these are the questions no command asks:

- Does every finding carry its location, its evidence, and the named current
  contract it violates?
- Was each tier assigned by the two questions in step 4, or by how serious the
  finding felt while reading it?
- Which finding is the tier least defensible on? Name it. That is where the
  rule was applied loosely, and a second reader will classify it differently.
- Was the verdict read off the classified set? A set with no blocking finding
  under a request-changes verdict, or a blocking finding under an approve, is
  the visible form of a verdict chosen first.
- Does the approve verdict name the traceability, the required tests, and the
  execution evidence it rests on, rather than passing over their absence?

Record which of these were read, not that verification passed.

## Failure Behavior

- STOP before editing any file under review. This procedure produces findings
  and never their remedy, and a defect silently repaired during a review leaves
  no finding for its owner to answer.
- STOP before issuing approve when traceability, a required test, or execution
  evidence for this revision is absent. The absence is a blocking finding under
  step 4, not a caveat attached to an approval.
- STOP when the evidence needed for a reliable verdict is unavailable. Record
  what is missing and what would settle it rather than issuing a verdict from
  an incomplete basis; no verdict is the honest result of an unreadable change.
- Record a finding whose contract cannot be named as informational rather than
  promoting it. A preference stated as a requirement is the defect this tier
  split exists to prevent.
- Report a contract that two current documents state differently as a conflict,
  citing both and stating which is more authoritative and why, rather than
  selecting the one that supports the finding already written.
- Report an unconfirmed suspicion as unconfirmed, with what would confirm it,
  rather than omitting it or stating it as observed.
- Reconcile duplicate findings into one entry at the highest tier any of them
  earns, and say what was merged, so a count does not stand in for a severity.
- On tool absence, technical timeout or exhausted actual resource limit, return the inspected
  paths, findings and unchecked remainder without approval. Resume only the
  uncovered portion after the prerequisite changes; rerun affected findings
  when the reviewed revision changes, under applicable actual resource and
  cancellation conditions. No general review deadline or attempt allowance is required.

## Related Documents

- [Quality Standards](../../governance/quality-standards.md)
- [Approval Boundaries](../../governance/approval-boundaries.md)
- [SDLC Gates](../../governance/sdlc-gates.md)
- [Spec-Driven SDLC](../spec-driven-sdlc/SKILL.md)
- [Code Reviewer](../../roles/code-reviewer.md)
