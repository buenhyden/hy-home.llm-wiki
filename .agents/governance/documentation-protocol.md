---
title: "Documentation Protocol"
version: "11.4.0"
type: "governance/rule"
status: "active"
owner: "Governance Architect"
updated: "2026-10-14"
---
# Documentation Protocol

## Purpose

Define how governed documents acquire authority, where execution evidence
lives, how current content is retained, and how Stage 99 contracts are applied.

## Scope

Applies to tracked documentation, root documentation routers, document links,
runtime-generated output, and every human or agent that creates, changes,
completes, retires, or references a governed artifact.

## Rules

### 1. Authority and contract resolution

Stage 00 owns human-readable policy meaning, approval, responsibility, and
method boundaries. Stage 99 owns the executable Registry, schemas, profile
contracts, forms, and validation. Resolve every governed path through
`docs/99.templates/registry.json` before authoring it; unknown or ambiguous
profiles fail closed.

Authored documents expose one classifier, `type`, as `family/kind`. The
Registry may use `family:kind` internally only behind its tested bijection.
Current governed Markdown follows the Registry's canonical key order, uses a
single flat Frontmatter mapping, and double-quotes every scalar. Shared Markdown
forms use registered uppercase author tokens and the date token; native forms
use double-underscore uppercase tokens. Every instruction is an `Author prompt`
HTML comment removed during instantiation.

Do not repeat Registry field lists, lifecycle graphs, allowed-set selectors, or
form bodies in policy. Do not use a README, provider adapter, template comment,
fixture, generated artifact, or retained payload as a second document contract.

For each owner-ID family, the effective allocation floor is the maximum of
the committed `HEAD` Stage 99 `identity_controls.issued_high_water` value and
verified historically issued owner IDs in reachable Git history. An ID remains
issued when its former document is absent from the current tree. Historical
issuance establishes identity consumption only; it cannot adopt a recovered
policy, authenticate approval, or establish completion or retirement.

Evidence-backed restoration may raise the Registry map to that floor without
inventing a current owner document. New owner IDs allocate sequentially above
the floor, starting at `floor + 1`; each new owner document and the matching
Registry increase form one atomic logical change. Lower unused numbers and
gaps are never reusable. Unproved increases, gaps and decreases fail validation.
Plan, Task, evidence-member and other component IDs compose their owner and do
not advance this map.

Allocation and restoration require complete reachable Git history and verified
owner-document identity evidence, including reachable recovery history when it
contains issued records. Missing, unreadable or shallow required history is
unavailable; neither a recovery-ref name nor an unverified number proves
issuance. Do not create a parallel ID ledger or maintain branch-head and
recovery-commit inventories in governed packages. The owning Task records the
focused verification command, source observation and result, with the baseline
Git revision needed to identify the bytes inspected. Such evidence records an
observation and grants no current execution authority.

### 2. Stage boundaries

| Stage | Authority |
| --- | --- |
| 00 | Reusable agent governance, roles, providers, Skills, owner navigation, admitted reviewed facts without another owner, and delegation contracts |
| 01 | Current stakeholder requirements and acceptance outcomes |
| 02 | Current architecture descriptions and decisions |
| 03 | Approved execution intent and evidence in a Spec Package |
| 05 | Current operational policies, runbooks, guides, incidents, and postmortems |
| 90 | Reviewed Audit, Research, and Data evidence with a current consumer |
| 98 | Six non-current dispositions: completed, superseded, retired, resolved, Tombstone, and Migration |
| 99 | Document profiles, schemas, forms, and Registry authority |

The canonical Spec Package identity is `SPEC-####`: the Spec declares it in
`artifact_id`. A Plan has exactly one `parent_ids` entry naming that Spec; a
Task has exactly one naming its Plan. Resolve package identity through these
typed, path-bound relationships; current documents do not duplicate `spec_id`.
Under the authority-only contract, Spec and Plan status expresses authority
alone; Task owns actual execution. Draft and in-review describe preparation and
review; approved permits scoped execution; cancelled and superseded withdraw
that authority. Registry profiles own the allowed states and edges. Both parents
must be approved before starting, resuming or completing execution. Re-review retains actual Task states and evidence while stopping
active execution and completion until both parents are approved again. Approval
does not refresh stale proof. Completed execution leaves the parents approved.
Relationship arrays retain cardinality, including one reciprocal successor.

All consumers obtain package execution from the shared read-only
`package_execution_view`. It reports the selected contract generation, parent
authority, Task membership, execution state, completion and diagnostics. Task
facts remain observable when authority prevents execution. Blocked work blocks
the view; active work or started work with unfinished obligations remains
incomplete. Waiting work without a start does not imply execution; retained
actual start evidence distinguishes waiting after execution. Invalid or
unavailable inputs have no execution-state value, are not complete, and retain
diagnostics. A valid incomplete query is an observation, not a check failure.
For authority-only packages, no consumer writes the view back to Spec, Plan,
README, a cache or another progress store. A navigation index carries no
independent status/date/progress.

Existing packages retain their actual contract generation and historical
Spec/Plan states. For the legacy materialized-summary contract only,
`sync-status --task <task-path>` retains its read-only preview and explicit
`--write` boundary. It resolves safe direct-parent identity/path bindings and
changes only the two parent status fields under the owning Task's exact receipt
and current operator instruction comparison. A completed Task may own that
bounded correction without reopening execution. The authority-only contract
rejects `sync-status --write`; execution is queried without metadata mutation.
Checks never write, and receipt structure never authenticates consent.

A Task has one execution source: frontmatter for a single work unit, or the
registered Execution Items section for multiple work units under the same
owner, scope and strongest change kind. The latter forbids a competing
frontmatter status. Item identity is local to its Task; issued identity cannot
be deleted, reused or changed into another mode. Registry owns the precise
shape and graph, and all consumers use the same effective-Task parser. Invalid
input is unavailable rather than guessed. A blocked item blocks the whole
Task's handoff; actual in-progress work is required to resume. Items grant no
additional approval, role or writing scope. A Changes table is a factual
inventory and cannot create a second execution-state source.

Completion is derived from a nonempty set of issued Tasks with completed work,
all mandatory acceptance and required verification satisfied, review resolved,
and the Plan's Promotion receipt. An empty or wholly cancelled set cannot be
complete. Declaring approval or a terminal item state does not establish this
result. Each Task's stable local acceptance IDs and criterion meanings bind to
uniquely named existing verification checks through its registered
acceptance-evidence table. Acceptance Criteria owns the single criterion
verdict; Acceptance Evidence and Execution Items reference its IDs and existing
checks. A Task owns only the verdict of its local criteria. A Spec criterion
listed by several Work Units is covered only when every listing Work Unit's
Task is valid, not cancelled and binds it locally, and at completion each
such Task is complete. Missing, failed, unavailable or unknown required evidence prevents
completion, and
selecting a passed row cannot hide an unresolved required failure for the same
relevant inputs. Quality Standards governs retained RED and historical results
and the independent review of evidence meaning. Validators verify structure,
not the truth of a claimed observation.

A retained evidence reference may change between a full 40-character Git commit
ID and its canonical GitHub Markdown commit link only when both identify the
same retained commit in complete, readable history of the repository identified
by this checkout's Git origin. The check,
command or review, result, remaining evidence text, and acceptance binding must
stay identical. This is reference equivalence, not arbitrary URL normalization;
query strings, fragments and different repositories do not qualify. It supplies
neither approval nor a substitute for proof integrity or actual observations.

A cancelled Task or item retains its reason, scoped approval and disposition of
every mandatory acceptance obligation: reassignment to a valid non-cancelled
Task or an actual approved scope change. Cancellation does not waive required
verification. Completed Tasks may coexist with unfinished Tasks; issued members
cannot disappear silently. A changed Spec acceptance contract, scope or relevant
input invalidates affected completion evidence. Under the authority-only
contract, changed criterion identity, meaning or Check mapping also invalidates
its bound proof. New work gets a new Task rather than reopening completed work.
현재 설명을 최종 재작성할 때는 당시 실행 허가를 반복 지시로 남기지 않는다.
원래 Task의 실패·승인·수용과 남은 의무는 그대로 보존하고, 현재 의미는 해당
Stage 00/01/02/05 owner에 인계한다. 변경된 Scope를 옛 완료 증거로 자동
수용하지 않는다. Generation 6의 검토된 설명 정정만 별도 현재 Task의
`Authority Rebase` receipt로 연결할 수 있다. Registry/form/reader가 정하는
닫힌 기록은 실제 도달 가능한 기준 commit과 정확한 양쪽 부모의 전후 bytes,
변경 section, 현재 지시 대조 및 독립 검토 대상을 묶는다. 같은 후보를 두
검토가 확인해야 하며 digest·배우 이름·PASS 행은 동의를 인증하지 않는다.
기존 Contracts·AC 의미/ID·Work Unit 배정·Check 연결과 완료 Task 원문은
그대로여야 한다. 실제 의무 변경은 이 경로로 면제하지 않고 새 Task 또는
승인된 범위 변경으로 처리한다. 기준 증거는 원래 엄격한 reader로 다시
확인하며 중첩 rebase, 얕거나 누락된 이력, 다른 후보의 검토는 허용하지 않는다.
검토 Task가 완료되어도 옛 증거의 유효성은 유지되지만 그 Task 자체의 완료는
일반 수용·검증·검토·Promotion 규칙을 모두 충족해야 한다. 부모 재검토는
여전히 실행·완료를 막으며 검사기는 기록이나 상태를 쓰지 않는다.

검토된 정정 이후의 새 실행은 원래 완료 기록을 다시 쓰지 않는다. 정정 receipt의
정확한 후보와 두 검토는 동일한 도달 가능한 역사 commit에서 계속 검증한다.
현행 검토 owner의 일반 완료·불변 입력 검사는 별도로 유지한다. 그 후보 이후
부모에 새 AC/Work Unit/새 Task를 추가할 때는 기존 prospective extension
규칙으로 양쪽 부모를 함께 대조한다. 원래 Contracts·AC 행·Work Unit 행·Global
Constraints와 후보 marker는 바뀌지 않아야 하며, 새 Task의 실제 지시와 새
ID 배정이 필요하다. 후보가 없어졌거나 이력이 불완전하거나 기존 의미가
변경되면 증거는 unavailable이다. 이 경로는 새로운 설명 정정, 중첩 rebase,
receipt 재발행, 과거 완료 증거의 새 의무 수용이나 PASS cache를 허용하지 않는다.

Retain a coherent completed package for review until separately authorized
disposition; it grants no permission to resume or current policy authority.

Common governance documents are not project stage documents; they define the
reusable control plane and use only the metadata required by their registered
governance profiles.

Method vocabularies refine an owning artifact; they do not create parallel
families. PRD, SRS, and Interface Requirement are views of one Requirement
Package. Architecture Descriptions apply arc42 proportionally and use C4 as a
diagram-selection checklist. ADRs own one architecturally significant decision.
Stage 03 applies the Spec Kit sequence conceptually while retaining separate
Task records. Guides declare a primary Diátaxis reader intent; Stage 90
Reference remains a provenance-bearing evidence family, not that reader mode.
Incidents and Postmortems apply factual, blameless SRE practices.

An accepted decision is reachable authority. Current Stage 01 or Stage 02
authority names it, beyond its own body and the stage index that lists it. A
decision no current document reaches is indistinguishable from one that was never
adopted, whatever its own status declares, so an amendment and the decision that
authorized it are recorded in both places rather than in either one alone.

The repository uses `external-release-evidence` mode. The Release Runbook owns
the repeatable procedure. The owning Spec/Task, reviewed pull request, CI run,
changelog when applicable, Git tag, and hosted release evidence own a specific
release event. A Release Record profile requires a new Requirement and accepted
ADR proving a distinct owner, lifecycle, audience, and audit need.

### 3. Spec Package disposition

Completion and disposition are separate actions. After explicit disposition
approval, move the coherent package into the `completed` class of Stage 98,
update its catalog envelope, and repair the Stage 03 index and current links
together. Before that approval, retain the completed body for review in Stage
03; do not automatically move or reopen it. Do not delete it.

Completion requires that every durable contract the package implemented is
already stated by current Stage 00 governance, Requirement, Architecture, or Operations
authority, and that the Plan declares each statement and the document carrying
it. A package that promoted nothing declares that in one explicit statement, so
an unwritten declaration and an empty one stay distinguishable.

Promotion does not choose a stage; the kind of contract does. The receiving
stage is the one that already owns that kind of rule under rule 2, so a reusable
agent-governance rule is stated in Stage 00, a stakeholder need in Stage 01, and
a structural decision in Stage 02, and a stable operating procedure in Stage 05.
A Registry-realized contract is stated by the
Stage 00, 01, or 02 rule that delegates it to Stage 99, never by a restatement
of the mechanic, which rule 1 forbids. Stage 00 is an authority a package may
promote into; it does not thereby become an SDLC stage, and it carries none of
the stage metadata rule 2 reserves for project documents.

Eligibility is a computed and reported fact rather than an authorization, and it
never derives from package age, package count, completion date, commit identity,
branch, or merge.

### 4. Authoring and language

The initial document version is the Registry template seed. First stable
approval advances a new document to `1.0.0`; status and version are independent.
Use a patch for corrections and metadata alignment without a meaning change,
a minor version for compatible additions, and a major version for incompatible
responsibility or contract changes. Template revision history belongs to the
Registry contract and Git, not the copied document's version field.

`updated` states the date of the revision that the version records, so a
governed edit moves both, including a patch-level correction that changes no
meaning. A document whose date sits behind a change to its own body asserts
something false about itself. The date is an authored statement rather than a
value derived from history: Git remains the record of when bytes changed, a
date found running behind is corrected by the next edit to that document, and
no sweep recomputes dates that nothing asserted.

The retained legacy status-synchronization operation is narrowly status-only:
it preserves version, date and body bytes under that generation's existing
contract. This is not a general authoring exception. Authority-only packages
have no persisted execution summary to synchronize; ordinary authority or body
edits follow the version/date rule above.

Copy forms contain required metadata only. Add optional metadata only when an
actual value exists. Relationship values are arrays with profile-declared
cardinality; single-successor reciprocal supersession remains singular. Plan
and Task direct-parent arrays each contain one appropriately typed identity.
Cancellation is an object with reason, authorization_ref and
criteria_disposition; references preserve the actual approving source and do
not authenticate consent. Scalars are double-quoted strings, dates are ISO
dates, timestamps include a timezone, and booleans remain booleans.
Shared forms resolve their type and layer from the selected Registry profile;
instantiate only that profile's applicable sections and metadata before validation.

Markdown value tokens use uppercase snake case inside double braces. Common
values use TITLE, OWNER, UPDATED, ARTIFACT_ID and PARENT_ID consistently; the
same title in metadata and H1 uses the same TITLE token. Registry
template_defaults declares these bindings. Native name/description and other
provider-specific values retain their native tokens and never receive an
inapplicable governed Markdown envelope. The Plan owns the sole promotion
receipt; Spec states acceptance and Tasks link verification evidence to it.

- 본문 언어는 선택한 Registry profile의 `prose_language`가 정한다. 현재
  README router와 운영 문서는 한국어 우선이다. 사람이 읽는 공통 Stage 00과
  Stage 99 설명은 한국어를 기본으로 새로 쓰거나 고친다. 기존 영어 설명을
  일괄 번역하거나 한국어 사용을 금지하지 않는다. Requirement, Architecture,
  Spec/Plan/Task와 Reference의 프로젝트 본문은 실제 독자와 파생 프로젝트
  owner가 언어를 정한다. 이 저장소의 owner는 Stage 01·02·03의 README가 아닌
  현재 문서를 영어로 정했다. 인용, 실제 로그와 완료 기록은 원문 언어를
  유지한다. 공통 의미는 번역 때문에 달라져서는 안 된다.
- 이 규칙은 설명에 적용한다. 코드·명령·경로·stable ID·native key·상태명과
  기계가 읽는 heading/marker는 원래 문법을 유지한다. native 문서는 native
  format과 실제 독자를 따르며 공통 Markdown 봉투를 덧붙이지 않는다. frozen
  Archive와 완료 기록은 당시 언어와 계약을 유지한다.
- 양식의 설명과 `Author prompt` 주석은 그 양식이 만드는 문서의 언어를
  따른다. 같은 양식을 쓰는 profile은 호환되는 언어 정책을 선택한다. 한국어
  우선 router/운영 본문의 기존 산문 검사는 유지하며, 한국어 기본 공통
  설명과 owner-selected 본문의 적합성은 의미 검토로 확인한다. 언어 정책은
  lifecycle 상태나 새 승인 gate가 아니다.
- 두 언어의 설명이 필요하면 실제 독자 목적을 명시하고 하나의 의미 소유자를
  유지한다. 동일 정책의 이중 작성본이나 보관 원문의 일괄 번역을 만들지 않는다.
- 운영 Guide는 독자 목적과 정상 사용 설명을, Policy는 적용 범위·통제와
  예외를, Runbook은 실행 조건·조치·기대 신호·실패·복구를 소유한다. Guide의
  Reader Intent와 Policy의 기존 controls는 새 역할 양식의 해당 항목에
  이관한다. 형식·순서와 generic 내용 경계는 Registry/form/reader에서 한
  계약으로 검증한다. 제목·주석·빈 목록·자리표시자만 있는 항목을 실질
  내용으로 세지 않는다. 비적용 항목은 사유와 실제 owner를 설명한다.
  서비스별 상세 명령이나 언제나 세 역할 문서를 만들 의무는 공통 양식에
  고정하지 않는다. 기술 형식 검사는 절차의 현재성이나 실제 실행을 입증하지
  않으므로 변경된 문서의 의미 검토와 실제 관측을 분리해 기록한다.
- Use repository-relative links in tracked files. When a governed document is
  added, relocated, or retired, update the README that indexes its directory;
  a directory without a README is indexed by its parent's row for that
  directory.
- Current navigation README uses `common/readme`, constant `active`, and the
  ordered Overview, Scope, Structure, Usage and Related Documents cores. Common
  optional Audience, Documents, Getting Started, Local Constraints and Verification
  modules follow the registered common order. A profile may also register bounded
  role-specific modules as required or optional, preserving the common cores and
  navigation lifecycle. Documents uses Path, Purpose and optional Owner; manual
  status, date and completion columns are excluded.
  Existing stable reference package anchors retain identity and publication
  lifecycle while projecting these cores; current archive catalog remains its
  own active navigation role. Move README-owned rules to their actual policy
  owner before replacing them with navigation.
- A folder README indexes the direct members of its directory and links a
  child directory as its folder or its existing README. No block anywhere in
  it, whether a table, a list, an HTML block, the reference definitions, or a
  code tree, names two entries, files or folders, inside one descendant
  directory, and a README link counts as its folder; a prose
  paragraph may cite files as evidence. `readiness.py doc-readiness` rejects
  such a block as `DOC_README_DESCENDANT_LISTING`, and a folder-shaped link
  label must match its target.
- A path the project marks `linguist-vendored` in its `.gitattributes` is
  third-party content kept as received. The descendant-listing, Korean-first,
  and README identifier checks skip a vendored README; the path-label and
  cross-link checks do not. A README a Registry target governs is never
  vendored, whatever its marking. The project owns and reviews the marking and
  never marks a document it authors.
- Outside `docs/`, numbered-stage directories and README links may explain
  folder purpose and provide navigation. Individual numbered-stage documents
  must not become current runtime authority through a reference. Apply this
  boundary to root, provider and GitHub surfaces, Skill resources, templates,
  and generated output, including Markdown, reference, HTML, wiki and YAML
  links, code fences and same-repository forge URLs. Normalize encoded targets,
  case, separators, anchors and slash-containing refs before checking. A fence
  is not an exemption; invalid fixtures must have a bounded test purpose.
  Review plain paths, identifiers and historical decisions semantically too:
  replacing a forbidden link with an ID does not remove its authority claim.
  Issue forms may collect optional coordination IDs and acceptance context,
  without treating them as policy. Internal document traceability and reading
  the current Spec to perform approved work remain valid.
- Machine access is a separate consumer relationship, not a Markdown citation
  exception. Admission names the target or validated selector, actual consumer,
  necessity and validity boundary; a claimed consumer alone supplies no proof.
  The existing admitted relationships are:
  - `docs/99.templates/registry.json` to Registry loading, document validation
    and governed authoring, including bootstrap: shape, identity and lifecycle
    resolution. Historical authorization consumers read the Registry at their
    approval revision to interpret that generation's contract, never to
    authenticate consent or create runtime policy.
  - `docs/99.templates/contracts/document-frontmatter.schema.json` to
    `scripts/lib/document_content.py`'s `_version_pattern()`: the version
    grammar only, with no admission for sibling schemas.
  - Registry-selected `profile.template` values to form validation and
    authoring, and `human_contract` / `family_contracts` values to Registry
    integrity checks and diagnostic routes: only the selected current fields.
  - The validated `$schema` in `.agents/roles/role-projections.json` and
    each native `.claude/role-projections.json` / `.codex/role-projections.json`,
    plus the native `templates.role` and `templates.skill` fields, to
    `scripts/harness/render-provider-projections.py`: only the corresponding
    closed schemas and selected provider role/Skill forms. Native source paths
    are fixed by the renderer; no sibling schema or arbitrary template is admitted.
  - Tracked contract JSON files actually selected by
    `scripts/docs/build-docs.sh` for documentation publication: publication
    inputs only, not runtime instruction authority or citation permission.
  Other relationships require review at this owner before use. No Stage 99
  wildcard, matching extension, sibling file or arbitrary Markdown reference
  inherits admission. Removing a consumer invalidates its admission; the
  owning Task records the concrete inventory and verification at cutover.
- Current Archive citations follow the ordered assessment and source contract
  adopted by ADR-0025 and declared in Stage 99. The index is discovery. A
  withdrawn, invalidated, or history-only unit is unavailable for direct body
  citation before any source exception is considered. Tombstone and Migration
  records are routes, never evidence bodies. Ordinary historical citations name
  the current owner; incident and postmortem accounts may cite other retained
  body classes with explicit historical context, subject to the same assessment
  restrictions. An ordinary consumer of superseded evidence cites its current
  successor. Catalog management references follow their registered table role
  and still require link integrity. Frozen outbound links are examined in the
  original source revision and path context, never repaired inside the payload.

### 5. Current-only retention and Archive boundary

The active stages carry current authority, not narrative history. A governed
document that is no longer current leaves Stages 01, 02, 03, 05, 90, and 99 and
uses the disposition that matches what happened. Disposition requires its own
authorization and is atomic with inbound-link reconciliation and any required
replacement or current-owner record.

The six dispositions are two kinds, and the kind decides what a record holds and
whether a current document may cite it. A retention class (`completed`,
`superseded`, `retired`, `resolved`) holds a whole body that was once current,
under the profile that governed it then. A route disposition (`tombstones`,
`migrations`) holds no body; it names a route or a moved scope for a consumer
outside this repository.

| Disposition | Payload | Required meaning | Active-stage citation |
| --- | --- | --- | --- |
| `completed/` | Frozen completed Spec Package or finite execution evidence | What it promoted | Historical evidence with current owner |
| `superseded/` | Frozen body replaced by an explicit successor | The document that replaced it | Closed to citation; cite the successor |
| `retired/` | Frozen body withdrawn without a successor | Why it was withdrawn | Closed to citation |
| `resolved/` | Frozen closed Incident bundle, including its Postmortem when one exists | Closure evidence and current corrective-work owner | Historical evidence with current owner |
| `tombstones/` | Metadata-only stable external-route disposition | Retired route, successor or absence, reason | Closed to citation; cite the current route |
| `migrations/` | Metadata-only controlled-move disposition | Moved scope and current owner, as `MIG-####` | Closed to citation; cite the current owner |

Citability follows from what a record names rather than being stipulated beside
it. A retention class may be cited exactly when its own body still leads a
reader to current authority: `completed` through its Promotion declaration and
`resolved` through its corrective-work owner. A `superseded` body names its
replacement, so the citation belongs on that successor, and `retired` carries no
pointer, so citing it would strand a reader on a withdrawn rule. A route
disposition holds no body to cite.

The published documentation site carries current documentation. A retained body
is retained for review in the repository, not republished as if it still
governed, so the site selects the Archive's own current records and not the
bodies they catalog. A current document may still cite a retained path as
historical evidence under the table above; the citation resolves in the
repository, and the site is not where that evidence is read.

A profile's lifecycle state and its Archive disposition are separate contracts.
A Postmortem can be `published` in a `resolved/` bundle; a cancelled subordinate
record can move with its owning package. A `rejected` Requirement or ADR never
became current authority; when disposed of, it moves to `retired/` with the
rejection as its reason. An Incident reopened before its bundle moves keeps its
earlier closure fields, so a published Postmortem stays valid. The profile declares only its domain
states and transitions. The path declares disposition.

Every profile declares one `retention_mode`: `move-frozen-body`,
`sealed-record`, `git-history-only`, or `retain-in-place`, and retention follows
it. A `move-frozen-body` payload's bytes are immutable after the move. A
`git-history-only` document leaves its active stage with no Stage 98 body, and
Git history retains its recoverable provenance without a compatibility copy.
Before a moved payload is treated as frozen, the Stage 98 root-catalog envelope
records retained path, original path, the source Git object (a blob for a file,
a tree for a package), archive date, disposition, and replacement or current
owner. The source object is what the original path held just before the commit
that first retains the payload. A disposition is byte-identical: status,
promotion, and notice edits land at the original path before the move, so the
retained mode, type, and bytes equal that object. ADR-0023's three named legacy
comparison exceptions remain closed; the later erratum rule below neither
expands that set nor certifies another move as byte-identical. Each retained
payload has exactly one envelope row, and the envelope names its object once.
No Stage 98 record, in any family,
carries a second recovery ledger: no redirect, path ledger, self-designed body
digest, branch SHA, or recovery commit. Corrections use an erratum or successor,
never an in-place payload edit. A payload retained before the catalog carried
its envelope section is `legacy-pre-envelope` and remains unchanged; Git
ancestry, not catalog prose, establishes that status.

What the repository later judges about a retained unit is recorded apart from
what was captured. The catalog's Retention Assessments section holds a row only
for a unit whose judgement changed, and a unit without one is unreviewed and
retained. A row never edits the payload, its envelope row, or its capture
disposition. A whole unit leaves the tree only with a
scoped, historically verifiable removal decision and separate actual human
approval, no effective hold, reconciled current consumers, and recoverable
source and first-retained snapshots. The envelope and current assessment remain
and guide readers without dead payload links. Working tree, index, and committed
state are distinct inspection targets. Removing any part without valid admission
is a frozen-body mutation. A local structural check cannot authenticate consent;
the human/provider approval boundary remains required. ADR-0025 amends ADR-0024
and delegates values, table bindings, and conditional rules to the Registry.

A previous assessment cannot be erased to restore the unreviewed default.
Reinstating withdrawn or invalidated evidence requires scoped review of the prior
defect and corrected evidence. A hold requires its own authorized release.
Historical authority is evaluated using both the Task and Registry at the
approval revision, before the action, not a later document's status or current
state vocabulary. Frozen bodies preserve their original contract generation
and bytes. The shared generation selector resolves the package through its
original identity, direct-parent chain and source revision, including the
first-retained Registry
context. A later Archive move cannot adopt a newer generation. Historical
generation readers fail closed when history is missing, shallow, mismatched or
unreadable; they do not reinterpret an old Task through the current generation.
A removed unit cannot silently reappear at its frozen path; recovery is isolated
or enters a new current-document lifecycle.
Missing history or approval provenance is unavailable, never approval.

For a pending action, the current decision Task must retain an Archive
Authorization record identical in all required fields to the immutable prior
approval it cites. Missing or changed actor, instruction, scope, unit, action,
states, or authority blocks the pending action. This comparison is record
consistency, not authentication: the executing owner follows
[Approval Boundaries](./approval-boundaries.md) to compare the current user
instruction, including withdrawal, actor, operation, subject and revision,
immediately before execution. Worktree, index, and committed observations
remain distinct, and input changes require fresh affected evidence. Later
edits to a current Task do not rewrite consent or facts of an already committed
historical event; that event is checked in its action-time snapshot. A
historical approval never grants a new action.

Under accepted ADR-0028, a later capture erratum may acknowledge only
`DOC_ARCHIVE_ENVELOPE_SOURCE` and `DOC_ARCHIVE_MOVE_NOT_IDENTICAL` as
non-blocking capture findings for the exact unit with a valid, historically
authorized `invalidated` assessment, `retained` availability, and an effective
hold. Initial admission requires a committed assessment action strictly after
the first retained commit; a first pending or staged invalidation cannot activate
quarantine. An already admitted quarantine may continue through a distinct,
independently pre-authorized pending reassessment only when the immutable `HEAD`
row still passes full committed admission, and the new row remains
`invalidated / retained` under the same effective hold. The new action must pass ADR-0025's
exact unit, action, decision-reference, and prospective historical authorization
checks. Its catalog and decision-Task index bytes must each equal the worktree.
For a merge, inspect the single actual `MERGE_HEAD`: each parent's old row must
equal the admitted `HEAD` row, and the new row must differ from each parent;
missing, ambiguous, or multiple merge heads reject admission. This pending
continuity never authorizes payload or envelope mutation, relaxes the two-finding
limit or citation rule, or replaces the unique action-origin check after commit.
Working-tree and index envelope rows must match the original capture. For
ordinary committed admission, their assessment rows must match the committed
assessment; the pending continuity case instead requires the separately
authorized new row and index/worktree equality above. Each action's scoped approval
must precede that action and remain reachable under ADR-0025's
historical authorization contract. Policy adoption alone authorizes no unit
assessment. Missing, malformed, ambiguous, or unavailable assessment or
authorization evidence leaves both findings blocking.

The erratum preserves an observable account of those findings and the original
frozen body, envelope, and history. All other checks remain binding, including
origin and object kind, available source and first-retained snapshots, catalog
row integrity, later payload or envelope mutation, and unrelated units. Inspect
working tree, index, and requested committed states separately. For an admitted
capture erratum, check outbound links in both the pre-retention source and the
immutable first-retained body against the original source revision and path
context; neither skip links nor edit the payload to satisfy the check. The invalidated
body remains unavailable for direct citation by every current consumer,
including Incident and Postmortem; readers use the current erratum or catalog.
This rule changes neither ADR-0025's assessment, hold, and removal authorization
nor the Git, hook, hosted-check, or human-review boundaries.

The object-ID envelope adapter and ancestry-based legacy reader remain in use;
new controls do not rewrite frozen generations or capture facts. Git's canonical
object/index bytes, modes, and member sets are verified separately from checkout
representation. Unsupported external content or transforms are reported without
running filters, renormalizing files, or inventing recovery facts. The original
Task Commit Ledger is part of its frozen evidence; the prohibition on duplicate
recovery ledgers does not remove it. Resource limits diagnose inability to check;
they never authorize deletion.

A retained body remains historical evidence, never current Requirement,
Architecture, Spec, or Operations authority. The current citation rules in rule 4
apply across retained generations; the Registry controls the adopted declaration
and historical adapters. Research and Audit receive no blanket citation exception.

Stage 98 contains its catalog and only directories drawn from the six
registered dispositions. A disposition directory is created by the change that
first uses it, so an absent directory means no record currently holds that
disposition, never that the class is unavailable. Tombstones and Migrations
contain no original body, redirect, or compatibility copy. Git history remains
ordinary recovery. Secret-bearing history follows security
policy before retention policy, and neither count nor age determines
disposition.

The owning Task may record multiple Archive unit actions under one execution
owner and scope. Stage 99's Task form and reader pair each exact unit decision
with its own complete authorization record in a reachable prior approval
commit. Unit-headed records extend the historical single-record encoding;
ambiguous, mixed, duplicate, incomplete or mismatched records are unavailable.
The selected current authorization must match that immutable prior record.
Each unit still requires its actual scoped approval, applicable authority,
history, state and hold checks. The reader verifies structure and integrity,
not human consent. Multiple records do not create additional execution Tasks
or relax the registered owner WIP limit.

### 6. Conditional lifecycle evidence

Registry profiles declare fields only when their lifecycle needs the meaning.
A resolved Incident records an actual timezone-qualified resolution timestamp and
observed closure evidence. The current operations policy determines whether a
Postmortem is needed from incident risk and actual follow-up consumers; record
the decision, rationale and owner in Incident Follow-up. A resolved Incident
may stand without a Postmortem. An existing Postmortem retains its package
identity and requires a resolved Incident before publication. Published
Postmortems retain substantive analysis and corrective actions with accountable
owner, observable review/resume trigger, current tracking owner and verification.
A voluntarily chosen date is an action detail, not a work-permission deadline. Resolving an incident, publishing its analysis,
completing corrective work, and approving disposition are separate events.
Optional fields with no value are omitted; placeholders, empty values, impossible
dates, and fake transitions do not supply evidence. Native and frozen documents
keep their applicable form and historical generation.

New documents may pass through review, approval and execution before their first
Git commit. For only the profiles and destinations explicitly registered for
this case, an owning Task records the target identity, valid lifecycle path,
actual prospective approving instruction, applicable authority and observed
evidence. The document references that record through the Registry's conditional
authorization field. A new accepted ADR additionally has an adoption reference
from current authority; a new completed package meets all ordinary completion
checks. This records authoring transitions, not invented intermediate commits or
permission to skip states. A bare terminal status, version, actor name or empty
evidence does not qualify. The provider/human boundary authenticates approval;
local checks verify its declared scope and structure. No actual unit action
inherits authorization from this authoring mechanism.

Lifecycle migrations use Registry-owned contracts and history-derived adoption.
Generation 4's existing cutover retains Task-derived saved Spec/Plan summaries,
direct parent relationships and canonical evidence results. The authority-only
adoption applies to new packages under generation 6; it does not rewrite legacy
completed parents into approved ones or reopen their Tasks. Existing bodies,
authorization, acceptance, raw evidence and timing retain their actual meaning.
Generation 5 was not adopted and supplies no current or historical contract.
The first generation-6 adoption commit has exactly one parent governed by
generation 4. Existing packages remain under their historical contract; adoption
does not rejudge their recorded acceptance, execution or completion.

One shared selector serves current documents, historical approvals, retained
revisions and original Archive sources under generations 2, 3, 4 and 6. It
proves adoption from maintained ancestry and the Registry contract, then
resolves exact package identity and direct-parent relationships; package numbers, path allowlists, side references
or current values cannot substitute for this proof. The existing generation-2
fallback remains bounded by its generation-3 cutover. Missing or ambiguous
adoption provenance is unavailable. Derived and release contexts use their
existing distribution boundary, not an inferred reset of maintained history.
No new history ledger or manually selected package exception supplies missing
provenance.

Under ADR-0032, current authoring no longer admits the same-generation profile
exception. Stage 99 rejects reintroduction of its maintenance declaration;
ordinary profile, type and lifecycle checks govern later changes. A minimal
historical reader accepts the old closed declaration only to interpret committed
or retained Registry input. It neither reads a completed Task as current approval
nor authorizes a new movement. Historical cutover metadata and frozen provenance
remain intact. Release and bootstrap keep source-only maintenance declarations
out of projected output, and strict distribution rejects leakage. This boundary
adopts no new lifecycle generation. Retention follows the existing authority in
section 3.

### 7. Runtime output and context

Spec execution approvals, blockers, methodology decisions, progress and
verification evidence belong in the owning Task. The Spec owns intent and the
Plan owns the Promotion receipt. Applicable Stage 05 records retain their own
operational evidence. Stage 00 must not carry work-in-progress state. Reviewed reusable facts are separate from
execution state: Memory and Context admits one current common-knowledge record
only when no existing implementation or policy owner holds that fact. Its
source evidence may live in Stage 90; this does not duplicate the current fact,
copy policy or import provider memory. Correction, expiry, source change and
erasure invalidate dependent summaries before they can be used again.

`_workspace/**`, `.agent-work/**`, and provider-native memory are transient and
non-authoritative. The single exception is the index at the root of
`_workspace/**`: a document stating that a tree is transient is not itself
transient content, so it is tracked, governed by its registered profile, and
carries no output. Everything beside it is ignored, and the repository enforces
that rather than only asserting it. `.agent-work/**` carries its own ignore
entry, so its transience is enforced the same way and does not rest on the
agent that writes there. Generated previews, diagnostics,
dispatch packets, and audit output may support review but cannot become final
policy or replace source inspection. Never place credentials, private keys,
auth stores, shell history, unredacted logs, or unapproved personal data there.

Context precedence is:

```text
owning current authority > reviewed Stage 90 evidence > reviewed project fact > task-local context > transient runtime context
```

A lower tier that conflicts with a higher tier must be corrected, superseded,
or explicitly dispositioned before it is used.

### 7. Approvals and change behavior

Read-only discovery does not authorize mutation. Creation, destructive
normalization, status promotion, and retirement require the approval declared
by `approval-boundaries.md`, the applicable Scope Gate, Authorization Gate, or
Integration Gate, and the owning Spec scope. Approval is prospective and
cannot retroactively legitimize an earlier protected action.

Do not create ad hoc final-output buckets, compatibility routes, or parallel
document families. If a new path class is genuinely needed, amend the Registry,
form, validator, and owning policy in the same approved Spec.

## Exceptions

A registered profile may define a narrower language, lifecycle, or evidence
rule for its artifact family. Stage 98 Tombstones remain exceptional and must
satisfy their Registry profile; they do not create general Archive, redirect,
or active-stage link behavior.

## Verification

Run `python3 scripts/validation/documents.py contracts --mode all`,
`python3 scripts/validation/documents.py cross-links`, and
`python3 scripts/validation/readiness.py doc-readiness`. Confirm each governed
path resolves once, active links target current authority or the Archive index
or cite `completed` historical evidence, or a resolved incident record or
postmortem, with its current owner, only an incident record or postmortem cites
any other Archive path, and no redirect,
compatibility copy, or unregistered output
surface remains. Also confirm that no replaced or withdrawn document remains
current authority, that completed Stage 03 packages awaiting disposition are
coherent review evidence, and that every retained document follows its profile.
The contract run also reports a retained payload without exactly one envelope
row, a row whose original path, kind, or source object is wrong, a move that is
not byte-identical outside ADR-0023's named set, and history it cannot read.
It also reports a retained unit that left the tree without an admitted
assessment, a removal a hold, remaining payload, unresolved decision, or
unreadable history blocks, and a malformed or incomplete assessment row.
Whether a citation names the current owner remains a review judgement.

`python3 scripts/validation/transitions.py` checks lifecycle movement for every
governed path the working tree changes against `HEAD`. A changed status moves
only along an edge its profile declares, and a new document starts at a status
no declared edge reaches. A relocated document keeps the lifecycle of its
previous path, found through Git's rename source or the single deleted path
declaring the same `artifact_id`, and is compared under the same rule. A path
that cannot be paired with exactly one previous path, or resolved to one
profile, is reported rather than passed. A native-format path declares no
status, so an edit to it is not a lifecycle movement.

### Native Skill Envelope

Only the Registry-selected common Skill profile serializes governed metadata
inside the Agent Skills string-map `metadata` namespace. Native `name` and
`description` support discovery; governed title, version, type, status, owner and
updated retain their meanings under unprefixed `metadata` keys. Current Skills
use one shape, not duplicate `governance.*` aliases. Registry and schema own the
closed metadata, relationship and cancellation object shapes; this is not a
general nested-YAML interface. Native permissions and model fields remain owned
by the provider schema, and metadata cannot authenticate approval.

## Related Documents

- [Agent Governance](../README.md)
- [SDLC](./sdlc.md)
- [Approval Boundaries](./approval-boundaries.md)
- [Template Document Lifecycle](./template-document-lifecycle.md)
- Project Architecture (`docs/02.architecture/README.md`)
- [Memory and Context](./memory-and-context.md)
- Stage 99 Templates (`docs/99.templates/README.md`)
