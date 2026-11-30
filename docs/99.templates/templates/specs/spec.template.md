---
title: "{{TITLE}}"
version: "0.1.0"
type: "sdlc/spec"
status: "draft"
owner: "{{OWNER}}"
updated: "{{UPDATED}}"
layer: "specs"
artifact_id: "{{ARTIFACT_ID}}"
---

# {{TITLE}}

<!-- In generation 6, Spec status records contract authority, not execution.
An explicitly authorized initial approved state names its owning Task in
initial_authorization with a Lifecycle Authorizations record. Re-review uses
approved -> in-review and blocks new execution until approval. Changes to Scope,
Contracts, or acceptance require new Task proof; keep existing Task facts. -->

## Purpose

<!-- Author prompt: State the observable behavior and engineering boundary this specification stabilizes. -->

## Scope

<!-- Author prompt: Define included behavior, non-goals, dependencies, and optional implementation artifacts. -->

## Contracts

<!-- Author prompt: Define contract obligations for behavior, configuration, permissions, and compatibility. -->

## Technical Approach

<!-- Author prompt: Describe the change-local design, boundaries, and dependencies. Promote only durable structure or decisions to Stage 02. -->

## Acceptance Contract

<!-- Author prompt: Map each observable acceptance result to its full Requirement ID and Stage 02 Architecture link. -->

## Data and Interfaces

<!-- Author prompt: Define data or interface, state transitions, persistence, and native contract links. -->

## Failure Modes

| Failure mode | Detection | Safe response | Owner |
| --- | --- | --- | --- |
| {{FAILURE_MODE}} | {{DETECTION_SIGNAL}} | {{SAFE_RESPONSE}} | {{OWNER}} |

## Acceptance Criteria

| ID | Observable result | Requirement ID |
| --- | --- | --- |
| {{ACCEPTANCE_ID}} | {{OBSERVABLE_RESULT}} | {{REQUIREMENT_ID}} |

## Verification

| Verification ID | Acceptance ID | Observable evidence | Method | Test or evidence location |
| --- | --- | --- | --- | --- |
| {{VERIFICATION_ID}} | {{ACCEPTANCE_ID}} | {{NAMED_COMMAND_OR_REVIEW}} | {{VERIFICATION_METHOD}} | {{TEST_LOCATION_OR_EVIDENCE_PATH}} |

<!-- Author prompt: Use behavior-test, contract-test, schema-check, or manual-review as the verification method. -->

## Traceability

| Requirement ID | Architecture ID | Acceptance ID | Verification ID |
| --- | --- | --- | --- |
| {{REQUIREMENT_ID}} | {{ARCHITECTURE_ID}} | {{ACCEPTANCE_ID}} | {{VERIFICATION_ID}} |

<!-- Author prompt: For a reviewed generation-6 current-authority correction
only, add the optional H2 Authority Rebase section before Related Documents.
Use exactly one Task | Receipt table row with the current review-owning Task ID
and its relative link to #authorization-and-inputs. Both affected Spec and Plan
route to the same exact receipt. Ordinary new documents omit this section.
Documentation Protocol and ADR-0034 own the meaning; the reader requires exact
baseline/candidate bytes, unchanged obligations and actual independent review.
The marker is a route, not approval or Task execution state. -->

## Related Documents

<!-- Author prompt: Link Requirements, Architecture Description or ADR, the Plan, and applicable Operations records. -->
