---
name: "agent-eval"
description: "Judge whether a workspace agent surface produces the behavior it declares, by fixing the evaluated version before the rubric is written and recording the run against a threshold set in advance. Use this Skill when a role, Skill, prompt, or provider adapter must be evaluated, or when an evaluation result must be reproducible."
metadata:
  title: "Agent Eval"
  version: "2.2.0"
  type: "governance/skill"
  status: "active"
  owner: "Agent Evaluator"
  updated: "2026-10-09"
---

# Agent Eval

## Purpose

Judge whether a workspace agent surface produces the behavior it declares, and
return the evidence for improving it. Use this Skill when a role, Skill,
prompt, or provider adapter must be evaluated, or when an evaluation result
must be reproducible by a second reader.

## Preconditions

- One evaluated surface is named, and the revision that fixes it is recorded.
  A surface that moves during the evaluation has no reproducible result.
- The behavior under judgment is declared somewhere the evaluation can cite:
  the role's Mission, Inputs and Outputs, the Skill's Procedure, or the
  adapter's routed contract. A judgment with no declaration behind it is a
  preference.
- This procedure evaluates and reports. It edits nothing it evaluates and
  grants its caller no permission the caller does not already hold; a defect is
  returned to the role that owns the surface.
- Agent Evaluator alone owns evaluation records under `.agents/evaluations/`.
  Record the evaluated version, rubric, dataset and executable procedure so a
  result is reproducible; location in the common tree grants no policy authority.
- A declaration test is out of scope. Whether a role file carries its required
  sections is settled by the document contract; whether the role produces the
  behavior it declares is settled here.
- An evaluation result is a project fact. It becomes citable authority only
  through a Stage 90 reference package, which the Documentation Protocol owns.
- Canonical role intent is read from `.agents/roles/`, not from a provider
  adapter. Name the approved provider/tool route and any actual token/spend or
  provider retry ceilings before a model run; unavailable native access is not permission to
  select another model or paid path.

## Procedure

1. Name the evaluated surface and record the revision that fixes it. Every
   later step cites that revision, and a result carrying no revision is a
   result about nothing.
2. Read the declaration the surface makes about its own behavior, and restate
   it as the claims the evaluation will test. A claim the surface does not make
   is out of scope; note it as a gap in the declaration instead of grading
   against it.
3. Write the rubric before any case is run. Each criterion names the claim it
   tests, what a passing response contains, what a failing response contains,
   and how a partial response is scored. State the threshold that separates a
   pass from a failure for the surface as a whole.
4. Steps 1 to 3 complete before step 5 begins, and the ordering is the control
   rather than a suggestion. A threshold written after a result describes the
   result. A rubric revised once a run exists is a new rubric: it takes a new
   version, and the run it explains is recorded against the rubric that was in
   force when it ran.
5. Build the dataset. Each case states its input, the conditions it assumes,
   and which criterion it exercises. Cover the surface's declared cases first,
   then its stated boundaries, then the failure the surface says it stops on.
   For Skill selection, include direct, paraphrased and non-target requests and
   a comparable no-Skill baseline. Freeze the dataset before execution. A
   criterion no case exercises is unevaluated and is reported as such.
6. Run the dataset against the fixed revision and record what happened: the
   case, the response, the criterion, the score, and the rubric version. Record
   a run that could not complete as incomplete rather than omitting it. Capture
   actual tool calls, elapsed time, rework and available usage for both baseline
   and Skill runs; missing usage is unobserved, not zero. Label static fixtures,
   recorded responses and actual native runs separately.
7. Score against the threshold from step 3 and state the verdict for the
   surface. Report every unevaluated criterion alongside it; a threshold met on
   a partial set is met on a partial set.
8. Return each failure to the role that owns the evaluated surface, with the
   case that produced it, the criterion it missed, and the declaration it
   contradicts. The improvement is theirs to make.
9. Record the rubric, the dataset, and the run under `.agents/evaluations/**`, and record the
   verdict and the returned findings in the owning Spec Task.

## Verification

What a command settles here is narrow. The rubric, the threshold, and the
ordering are read, not run.

Confirm the recorded artifacts resolve through their owning contracts. Apply
[Quality Standards](../../governance/quality-standards.md) and Postflight to
selected checks, retained observations and broader validation where the phase
or unknown impact requires it. An evaluation handoff alone adds no aggregate.

The rest is reading, and these are the questions no command asks:

- Does every recorded run name the revision it ran against and the rubric
  version in force at the time?
- Was the threshold written before the first run? A rubric whose version equals
  the version of the run that first met it is the visible form of a threshold
  chosen afterwards.
- Which criterion has no case? Name it. An unnamed unevaluated criterion is how
  a partial pass is reported as a pass.
- Does every failure name the declaration it contradicts, rather than a
  reviewer's preference for a different behavior?
- Was any finding applied to the evaluated surface by this run? It should have
  been returned instead.

Record which of these were read, not that verification passed.

## Failure Behavior

- STOP before editing the evaluated surface. A defect is returned to its owner,
  never repaired here.
- STOP when the evaluated revision, the rubric, or the threshold is not
  established; an evaluation without all three is not reproducible.
- STOP when a result cannot be reproduced from the recorded procedure, and
  record the irreproducibility rather than the result.
- Report a relaxed threshold as a new rubric with its own version, never as a
  re-score of the same one.
- Report an unevaluated criterion as unevaluated rather than as a pass, and a
  partial pass as partial rather than rounding it up.
- Report an evaluation of a surface this role also authored as a
  separation-of-duties conflict, and route the judgment elsewhere.
- Preserve failed and timed-out attempts. Missing model/tool access stops the
  affected cases; retries respect actual approved resource or provider limits
  and cannot lower the rubric or silently substitute a provider. Return partial
  results and unevaluated cases when such a limit or cancellation stops a run;
  no general work-attempt budget is required.

## Related Documents

- [Evaluation Surface](../../evaluations/README.md)
- [Agent Evaluator](../../roles/agent-evaluator.md)
- [Quality Standards](../../governance/quality-standards.md)
- [Documentation Protocol](../../governance/documentation-protocol.md)
- Stage 90 References (`docs/90.references/README.md`)
