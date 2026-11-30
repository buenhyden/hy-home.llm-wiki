---
title: "Memory and Context"
version: "4.3.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-14"
---

# Memory and Context

## Purpose

Keep provider context useful without allowing it to become policy, current
authority, or a parallel progress system.

## Scope

Applies to provider-native memory, the shared memory store, conversation
context, `_workspace/**`, local diagnostics, handoff summaries, project facts,
and Stage 90 evidence.

## Rules

1. Authority precedence is current governed authority, current reviewed Stage
   90 evidence, reviewed project fact, task-local context, then transient
   provider context.
2. Provider memory, the shared memory store, local coordination, generated
   summaries, and `_workspace/**` are suggestion-only and non-authoritative.
3. Current scope, status, blockers, approvals, and verification evidence live
   in the owning Task under [Documentation Protocol](./documentation-protocol.md).
   Stage 00 stores no progress instance.
4. Keep a reusable fact at its existing implementation or policy owner. Only a
   reviewed fact with no such owner and a named current consumer may live in
   common knowledge, within an existing registered knowledge document's Entries.
   Owner maps remain maps; no new fact store or specimen dataset is required.
   Stage 90 holds source evidence where needed, not a second current fact body.
   Promotion requires the claim, owner, scope, source and source digest,
   observation and verification dates, expiry, invalidation condition and state,
   review state, sensitivity/access boundary, consumer, and correction and
   erasure routes. Dates place observation no later than verification and neither
   in the future; expiry ends reuse eligibility, not retention. Only the named owner may
   promote, correct or erase the fact. Correction, erasure or source change also
   invalidates dependent summaries and indexes. An expired, unreviewed,
   source-changed or externally invalidated fact is excluded from current use
   until its owner re-verifies it, and its record is kept; refreshing a date
   alone is not verification. Only erasure removes content.
   A selected fact may expose one optional `current_fact` JSON record for the
   handoff consumer. The closed record keys are `fact`, `owner`, `scope`, `source`,
   `source_sha256`, `observed_at`, `verified_at`, `expires_at`, `invalidated_by`,
   `invalidation_status`, `review_status`, `erased`, `sensitivity`,
   `current_consumer`, `correction_route` and `erasure_route`. Source and consumer
   name actual repository files; dates use ISO dates. No record is created without
   an actual selected fact. That record is data,
   never policy, Task state, a raw conversation, provider memory or credentials.
5. Conflict with higher authority fails closed until the lower context is
   corrected, reviewed and promoted, or superseded.
6. Secrets, credentials, private keys, unredacted sensitive logs, and personal
   data without an approved purpose must not be persisted.
7. Copying normative text into memory does not promote it and must not create a
   second policy owner.
8. A handoff derives its bounded assignment from the owning Task and public
   working state, using the [handoff contract](../prompts/agent-handoff.md).
   It carries no private provider store or authentication state. Unknown
   required inputs or an absent sender redaction attestation block persistence.
   A hash or scanner cannot prove human authorization or secret-free content;
   the receiver compares the approval receipt with the current human instruction
   before resuming a protected action.
9. Recheck repository/worktree identity, branch, baseline, current HEAD, Task
   assignment and changed-path/fact hashes before resuming. Reconcile completed
   Task evidence and reachable commits instead of replaying completed work.
   One file has one writer at a time. A conflicting named local assignment or
   stale packet returns to the integrator without overwriting a partial result.
   The local checker observes supplied assignments only; it provides no global
   lock or discovery of other machines' writers.
10. Both providers share one memory store,
   `scripts/harness/memory-store.py`, at `.workspace-memory/memory.sqlite3` in
   the main worktree; every linked worktree resolves the same file and no
   second store is created. It keeps decision context, failure causes,
   resolutions and reuse conditions in short-term, long-term and domain tiers
   with one schema per tier. Revisions and conflicts are append-only; reuse
   eligibility (candidate, current, needs-review, superseded, withdrawn) and a
   changed source decide only what a default read returns. Task completion,
   session end, promotion, age or low use never delete a body. A full quota
   rejects the new write only. The store holds no Task status, result,
   approval, secret or raw transcript, and never imports or syncs native
   provider memory, which stays off. A history read marks each revision and
   conflict `current`, `changed` or `unavailable` against its sources. A memory
   ID, body, summary or copied text is never Task execution, acceptance,
   approval or QA evidence; retrieve the original record it points at or rerun
   the check on current inputs. Tool output from testing the store itself is
   evidence only for that store.

Knowledge navigation names existing owners concisely and only when it avoids a
reader searching for them. Remove stale entries when their target or useful
distinction disappears. Rules belong at the linked owner rather than in an
index; reading the index does not satisfy bootstrap's required policy reads.
The handoff consumer checks declared digests, dates and validity states; factual
truth, external invalidation, sensitivity and absence of another owner remain
review obligations.

## Exceptions

There is no exception to authority precedence or sensitive-data protection.
Bounded task context may be retained only in the owning Spec Task or the
shared memory store under rule 10.

## Verification

Confirm Stage 00 contains no Task state or raw provider memory, adapters claim
no policy authority, and each common fact has one owner and a current consumer.
The handoff checker rejects selected facts with incomplete provenance, bad
dates, changed source digests, unreviewed/invalidated state or erasure. It does
not scan every reader: fact truth, external invalidation, sensitivity, absence
of another owner, and correction of dependent prose remain owner review.

Run the focused handoff, knowledge-consumption and shared memory store tests. Inspect negative
fixtures for stale Task/Git state and conflicting assignments, and verify that
missing redaction or receiver authorization confirmation prevents acceptance.
A passing local check proves neither consent, secret freedom nor a global
single-writer guarantee.

## Related Documents

- [Budget and Context Control](./budget-and-context.md)
- [Documentation Protocol](./documentation-protocol.md)
- [Data Handling](./data-handling.md)
- Spec Packages (`docs/03.specs/README.md`)
- Stage 90 References (`docs/90.references/README.md`)
