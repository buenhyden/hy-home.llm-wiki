---
title: "{{TITLE}}"
version: "0.1.0"
type: "sdlc/requirement"
status: "draft"
owner: "{{OWNER}}"
updated: "{{UPDATED}}"
layer: "requirements"
artifact_id: "{{ARTIFACT_ID}}"
---

# {{TITLE}}

## Overview

<!-- Author prompt: Summarize the product outcome and why this Requirement Package exists. PRD, SRS, and Interface Requirement are views of this one artifact, not separate profiles. -->

## Problem and Goals

<!-- Author prompt: State the observed problem, evidence, desired outcomes, and measurable goals without choosing an implementation. -->

## Stakeholders / Personas / Use Cases

<!-- Author prompt: Identify affected stakeholders or personas and the use cases or decisions they own. -->

## Scope and Non-goals

| Kind | Statement |
| --- | --- |
| Scope | {{SCOPE}} |
| Non-goal | {{NON_GOAL}} |

## Functional Requirements

| ID | Observable product behavior | Priority | Evidence |
| --- | --- | --- | --- |
| REQ-####-FR-#### | {{OBSERVABLE_PRODUCT_BEHAVIOR}} | Must | {{PROBLEM_EVIDENCE}} |

## Non-functional Requirements

<!-- Author prompt: Name the quality attribute and usage scenario in the constraint. Give the metric, unit and approved target, or record that the baseline is not measured; name the measuring environment, method and owner under Verification. A static check never establishes a live target. -->

| ID | Quality constraint | Observable threshold | Verification |
| --- | --- | --- | --- |
| REQ-####-NFR-#### | {{QUALITY_CONSTRAINT}} | {{APPROVED_TARGET}} | {{INSTRUMENT_OR_REVIEW}} |

## Interface Requirements

| ID | Boundary and obligation | Consumer | Verification |
| --- | --- | --- | --- |
| REQ-####-IF-#### | {{INTERFACE_REQUIREMENT}} | {{CONSUMER}} | {{INSTRUMENT_OR_REVIEW}} |

## Constraints and Assumptions

<!-- Author prompt: Record binding constraints and assumptions that materially affect acceptance. Omit empty classifications. -->

## Acceptance Criteria

| ID | Given | When | Then | Requirement |
| --- | --- | --- | --- | --- |
| AC-001 | {{PRECONDITION}} | {{ACTION}} | {{OBSERVABLE_RESULT}} | REQ-####-FR-#### |

## Success Metrics

<!-- Author prompt: Optional. Define outcome metrics only when they add evidence beyond the acceptance criteria. -->

## Risks

<!-- Author prompt: Optional. Record material product or adoption risks and their owners. -->

## Traceability

| Requirement | Covered by |
| --- | --- |
| `REQ-####-FR-####` | {{CURRENT_ARCHITECTURE_OR_SPEC_OWNER}} |

## Related Documents

<!-- Author prompt: Link approved evidence, the Architecture Description or ADR, and the owning Spec Package. -->
