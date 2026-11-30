---
name: "research-brief"
description: "Run focused technical research before implementation and return an evidence-backed recommendation. Use this Skill when a library, pattern, API, or architectural option must be evaluated, or when prior art must be gathered before a technical decision."
metadata:
  title: "Research Brief"
  version: "4.2.0"
  type: "governance/skill"
  status: "active"
  owner: "Researcher"
  updated: "2026-10-09"
---

# Research Brief

## Purpose

Run focused technical research before implementation and return an
evidence-backed recommendation. Use this Skill when a library, pattern, API, or
architectural option must be evaluated, or when prior art must be gathered
before a technical decision.

## Preconditions

- A decision question exists that the research will inform. Research without a
  decision to serve is out of scope.
- Researcher writes no file, including transient support files. Return findings
  to the requesting owner; that owner records them under its existing authority.
- A durable research record is a Stage 90 artifact whose form is owned by the
  Stage 99 `reference:research` profile. This Skill produces the analysis; the
  Registry owns the document shape when the result is promoted.
- Canonical role intent is read from `.agents/roles/`, not from
  a provider adapter.

## Procedure

1. Define the decision question, the success criteria that make one option
   better, and the binding constraints before searching anything. Record them
   with the fields the
   [scoped task contract](../../prompts/scoped-task.md) states, so the request
   carries its own scope, applicable actual resources and stop conditions rather
   than leaving them
   to be inferred.
2. Read local authority first: current Requirements, Architecture Descriptions,
   accepted Architecture Decisions, and the active Spec Package. If the question
   is already decided, report that decision instead of re-researching it.
3. Collect primary-source evidence in priority order: official documentation and
   changelogs, then the source repository and its issues, then peer-reviewed
   work when prior art is the question, then independent usage reports. Verify
   the publication date of every source.
4. For each option, obtain at least one primary source and one independent usage
   report before it is comparable.
5. Separate the result into facts, trade-offs, and open questions. A fact
   carries its source and verification state. A trade-off names what each option
   does better and the context that decides between them. An open question names
   why it matters and how it could be resolved.
6. Compare the options against the success criteria from step 1, weighting by
   those criteria rather than by a generic scoring grid.
7. State one recommendation with its rationale, its material assumptions, the
   residual risks, and the questions that must be answered before
   implementation.
8. Return the recommendation and evidence to the Spec Task owner for recording.
   Hand a durable research body to Technical Writer, who resolves the Stage 90
   form through the Registry. The researcher does not author either record.

## Verification

Most research ends in a Spec Task. The receiving owner records the
recommendation and selects the applicable Task evidence check through
`doc-readiness`, which owns the shared evidence-reader result:

```bash
python3 scripts/validation/readiness.py doc-readiness
```

The standalone `tdd-coverage --fail-on-missing` subcommand remains a narrower
diagnostic alternative when only Task evidence is being investigated; do not
require both commands for the same evidence-reader observation. Select fresh or
retained evidence under Quality Standards according to the actual Task inputs.
A structural result neither completes an unfinished Task nor proves research
claims; report unavailable evidence to the owner without editing the record.

**When a Stage 90 record is produced.** Confirm it resolves to its profile
before widening:

```bash
python3 scripts/validation/documents.py contracts --mode paths --path <file>
```

The receiving owner applies
[Quality Standards](../../governance/quality-standards.md) and
[Postflight](../../governance/postflight.md) to final-input evidence and
independent review, including affected checks or broader verification when
needed. Handoff alone does not request another aggregate.

Three questions have no command and stay with the reader: that every claim
carries a source and a verification state, that every option was compared
against the success criteria stated in step 1 rather than a generic grid, and
that the recommendation names its assumptions and residual risk. The middle one
is the one worth re-reading, because criteria written after the comparison
describe the winner instead of choosing it.

## Failure Behavior

- STOP before writing any file; the report is returned to its requesting owner.
- STOP when the answer already exists in current local authority; report the
  existing decision.
- Report conflicting evidence as a conflict, citing both sources and stating
  which is more authoritative and why.
- Label an unverified claim as unverified rather than omitting it, and label an
  opinion as an opinion rather than a fact.
- When a source is unreachable or the evidence base is too thin, record the
  limitation explicitly and mark the synthesis preliminary rather than
  presenting it as settled. If access remains unavailable or an actual resource
  limit ends an invocation, return collected sources and unanswered questions.
  Retry only the affected retrieval after a changed access condition and within
  any applicable externally enforced or explicitly authorized resource limit;
  do not broaden the search or install tools silently.

## Related Documents

- Template Forms (`docs/99.templates/templates/README.md`)
- Stage 90 References (`docs/90.references/README.md`)
- [Scoped Task Contract](../../prompts/scoped-task.md)
- [Memory and Context](../../governance/memory-and-context.md)
- [Researcher](../../roles/researcher.md)
- [Technical Writer](../../roles/technical-writer.md)
