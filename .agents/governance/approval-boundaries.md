---
title: "Approval Boundaries"
version: "3.2.0"
type: "governance/control"
status: "active"
owner: "Governance Architect"
updated: "2026-10-08"
---

# Approval Boundaries

## Purpose

Define the protected actions that need human authorization before mutation and
the single exception record used when a permitted check must be deferred.

## Control

| Surface or action | Default | Approval required before |
| --- | --- | --- |
| Stage 00 policy, roles, provider routes, or Stage 99 contracts | inspect and propose | changing authority, lifecycle, form, runtime route, permission, hook, or model selection |
| Git and remote collaboration | inspect and draft | staging, committing, pushing, opening/merging a PR, publishing, tagging, or changing remote settings |
| External systems or paid resources | inspect | creating, updating, deleting, dispatching, messaging, or spending |
| Dependencies and executable AI components | inspect | adding, enabling, upgrading, or repointing a dependency, model, MCP server, Skill, or agent runtime |
| Destructive local action | diagnose | deleting, overwriting, or irreversibly transforming material data |
| Secrets, credentials, and private data | do not access or expose | any read, write, copy, transmission, or commit unless the user explicitly authorizes a necessary secure workflow |

Approval for a Spec or Plan authorizes only its stated scope. It does not
authorize later scope expansion, a new protected action, or an external side
effect that was not named.

Apply approval to the actual operation, not words in its content. Scoped,
reversible authoring of ordinary documents, redacted examples, synthetic input,
and secret-free metadata may proceed under the existing user instruction and
the assigned writing role. Describing a secret read, live command, remote write,
or destructive step does not authorize performing it. Real protected values
remain subject to [Data Handling](./data-handling.md), including scanning.

An explicit request to amend a policy authorizes the bounded corrective edit;
the policy being repaired must not permanently veto that edit. Update its
affected consumers under the same scope. This creates no general permission
to change policy later and cannot override a provider sandbox or native refusal.
Historical approvals, quotations, review verdicts, and authored metadata grant
no current execution authority. Route document corrections from a read-only
reviewer to an assigned writer; routine review follows
[Quality Standards](./quality-standards.md) without duplicate human approval.

## Enforcement

Before a protected action, record the exact target, reason, risk,
recoverability, approving instruction, and smallest safe action. Stop and seek
new authorization when target or risk expands. Provider adapters and Skills
cannot weaken this control.

Immediately before a protected operation, the executing owner compares the
authenticated current user instruction with the actor, operation, exact
subject, relevant revision or candidate state, and scope recorded in the owning
Task. Confirm that approval has not been withdrawn and that no input or risk
has expanded. A prior instruction still covering these inputs needs no repeat
approval; a missing, mismatched, or withdrawn instruction blocks that operation
while independent safe work continues. User/provider authentication is the
approval source. Task tables, Git ancestry, hashes, and local validators check
record structure and integrity; they cannot authenticate consent. If no
automated authenticated route exists, retain this operator comparison and its
named attestor instead of generating an approval from a passing check.

## Evidence

The owning Spec Task records authorization, before-state reference, command or
mutation, validation result, rollback route, and post-action outcome. A PR body
may carry the record when no Spec exists for a trivial approved Git action.
That exception does not authorize archive disposition or replace its Task and
historical-source contract under
[Documentation Protocol](./documentation-protocol.md).

## Exceptions

Only a permitted check or an actual technical/resource requirement may be deferred.
Work deadlines, session time budgets and verification-reserve approvals are not
requirements and need no exception. Before use, its
record identifies the governing rule, accountable owner, approver, rationale,
compensating control, expiry, and return condition. There is no retroactive
approval and no exception for secret exposure, protected-branch bypass,
unscoped destructive action, or falsified evidence. An incident may start
without a Spec only to contain immediate harm; create the corrective Spec as
soon as containment permits.

## Verification

Review the action against this table and confirm that authorization predates
the mutation, target and scope match, required evidence exists, and rollback
remains executable.

## Related Documents

- [SDLC](./sdlc.md)
- [Role Activation](./role-activation.md)
- [Data Handling](./data-handling.md)
- [Git Workflow](./git-workflow.md)
- Operations procedures (`docs/05.operations/README.md`)
