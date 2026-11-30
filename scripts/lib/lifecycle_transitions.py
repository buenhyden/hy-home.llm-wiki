"""Reject undeclared document lifecycle movement relative to actual HEAD.

Registry validates each profile graph; this consumer compares changed bytes
with the prior Git document and profile. Identity follows renames and a unique
deleted predecessor, so frozen package relocations preserve their lifecycle.
Ambiguous predecessors and cross-profile movements fail closed. New documents
use registered initial states and Task authorization receipts. Native profiles
without frontmatter declare no status; Skills retain their native metadata.
"""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

try:
    from .document_contract_types import Diagnostic, DocumentProfile, DocumentRegistry
    from .document_diagnostics import _document_diagnostic
    from .document_path_binding import _package_structure
    from .document_projection import _Declared, _path_profiles, _read_declared
    from .lifecycle_types import LifecycleDocument, lifecycle_diagnostic
    from .markdown_links import visible_markdown
    from .registry_parsing import _parse_registry_text
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import Diagnostic, DocumentProfile, DocumentRegistry
    from document_diagnostics import _document_diagnostic
    from document_path_binding import _package_structure
    from document_projection import _Declared, _path_profiles, _read_declared
    from lifecycle_types import LifecycleDocument, lifecycle_diagnostic
    from markdown_links import visible_markdown
    from registry_parsing import _parse_registry_text


_GIT_TIMEOUT_SECONDS = 30.0

# A profile in this Frontmatter mode carries no Frontmatter by contract.
_ABSENT_FRONTMATTER = "absent"


@dataclass(frozen=True)
class _GitChange:
    """One changed path relative to `HEAD`, as Git itself classifies it."""

    kind: str  # "added" | "modified" | "renamed" | "deleted"
    path: str
    old_path: str | None = None


def _run_git(root: Path, *arguments: str) -> subprocess.CompletedProcess[str] | None:
    """Run one bounded, read-only Git query and return `None` on any failure."""

    try:
        result = subprocess.run(
            ["git", *arguments],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return None
    return result if result.returncode == 0 else None


def _parse_diff_name_status(output: str) -> list[_GitChange] | None:
    """Read one `-z`-separated `diff --name-status -M` stream into changes.

    A deletion carries no status of its own, but it is kept: an unstaged move
    appears to Git as a deletion plus an untracked file, and the deleted path
    is the only place the moved document's previous status can be read. A
    copy leaves its source path untouched; the destination is an ordinary new
    document and needs no special case.
    """

    tokens = output.split("\0")
    if tokens and tokens[-1] == "":
        tokens = tokens[:-1]
    changes: list[_GitChange] = []
    index = 0
    while index < len(tokens):
        status = tokens[index]
        index += 1
        letter = status[:1]
        if letter in ("R", "C"):
            if index + 1 >= len(tokens):
                return None
            old_path, new_path = tokens[index], tokens[index + 1]
            index += 2
            if letter == "R":
                changes.append(
                    _GitChange(kind="renamed", path=new_path, old_path=old_path)
                )
            else:
                changes.append(_GitChange(kind="added", path=new_path))
            continue
        if index >= len(tokens):
            return None
        path = tokens[index]
        index += 1
        if letter == "A":
            changes.append(_GitChange(kind="added", path=path))
        elif letter == "M":
            changes.append(_GitChange(kind="modified", path=path))
        elif letter == "D":
            changes.append(_GitChange(kind="deleted", path=path))
        else:
            return None
    return changes


def has_comparable_history(root: Path) -> bool:
    """Report whether a previous state exists to compare the tree against.

    A tree that is not a repository, or a repository whose first commit has
    not been made, has no previous status for any document. There is no
    movement to police there, only an initial import, so the caller reports
    the run as not applicable instead of failing. Failing that case would
    block the first commit of every project derived from this template, and
    it would do so while enforcing nothing.

    A repository that does have a commit and still cannot answer a query is a
    different case: that failure stays blocking, in `_git_changes`.
    """

    inside = _run_git(root, "rev-parse", "--is-inside-work-tree")
    if inside is None or inside.stdout.strip() != "true":
        return False
    return _run_git(root, "rev-parse", "--verify", "--quiet", "HEAD") is not None


def _git_changes(root: Path) -> list[_GitChange] | None:
    """Return every path the working tree changes relative to `HEAD`.

    `git diff` never names a wholly untracked file, so a brand-new document a
    caller has not yet staged is invisible to it; `git ls-files --others` is
    read separately to still catch it as an added path.
    """

    tracked = _run_git(root, "diff", "--name-status", "-M", "-z", "HEAD")
    if tracked is None:
        return None
    changes = _parse_diff_name_status(tracked.stdout)
    if changes is None:
        return None
    untracked = _run_git(root, "ls-files", "--others", "--exclude-standard", "-z")
    if untracked is None:
        return None
    changes.extend(
        _GitChange(kind="added", path=path)
        for path in untracked.stdout.split("\0")
        if path
    )
    return changes


def _matches_any_target(registry: DocumentRegistry, path: str) -> bool:
    """Report whether a path looks governed at all, independent of resolution.

    This is the scope boundary: a changed path that matches no profile target
    at all -- a script, a test, anything this Spec does not own -- is not a
    governed document and is never reported. A path that matches a target but
    still cannot resolve to exactly one profile is a different, narrower
    case, handled by `resolve_profile` further down.
    """

    return bool(_path_profiles(registry, path))


def _carries_status(registry: DocumentRegistry, path: str) -> bool:
    """Report whether a changed path is a governed document that declares a status.

    A provider projection or an interface contract matches a governed target,
    but its profile carries no Frontmatter by contract and forbids governed
    keys in the file. The contract validator never reads a status there, and
    neither does this check: there is no lifecycle to move at that path.
    """

    matches = _path_profiles(registry, path)
    if not matches:
        return False
    return not (
        len(matches) == 1 and matches[0].frontmatter_mode == _ABSENT_FRONTMATTER
    )


def _working_tree_text(root: Path, path: str) -> str | None:
    try:
        return (root / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _head_text(root: Path, path: str) -> str | None:
    result = _run_git(root, "show", f"HEAD:{path}")
    return None if result is None else result.stdout


def _worktree_text(root: Path, path: str) -> str | None:
    try:
        return (root / path).read_text(encoding="utf-8")
    except OSError:
        return None


def _unresolved_diagnostic(
    registry: DocumentRegistry, path: str, *, reason: str
) -> Diagnostic:
    return Diagnostic(
        code="LIFECYCLE_TRANSITION_UNRESOLVED",
        path=path,
        profile=None,
        actual=reason,
        expected="one resolved profile with a readable status on both sides",
        contract=registry.human_contract,
        template=None,
        fixable=False,
        message=(
            f"Changed governed path could not be checked for a status "
            f"movement: {reason}."
        ),
    )


def _initial_statuses(profile: DocumentProfile) -> frozenset[str]:
    """Return the statuses no declared edge points to.

    These are the only statuses a document may start at when it has no
    previous status to compare against.
    """

    reached = {
        destination
        for destinations in profile.transitions.values()
        for destination in destinations
    }
    return frozenset(profile.allowed_statuses) - reached


def _authorized_initial_evidence(
    registry: DocumentRegistry,
    root: Path,
    profile: DocumentProfile,
    path: str,
    artifact_id: str | None,
    target_status: str,
    task_id: str | None,
) -> str | None:
    """Check one authored transition receipt; human approval stays external."""

    if (
        not artifact_id
        or not task_id
        or target_status not in profile.authorized_initial_statuses
    ):
        return "no registered authorized initial status and owning Task"
    control = registry.lifecycle_controls.authorization
    if not control:
        return "Registry has no lifecycle authorization binding"
    task_profile = next(
        (item for item in registry.profiles if item.id == control["task_profile"]), None
    )
    if task_profile is None:
        return "Registry lifecycle authorization Task profile does not resolve"
    candidates: list[tuple[_Declared, str]] = []
    for target in task_profile.targets:
        if not target.startswith("docs/03.specs/"):
            continue
        for task in root.glob(target):
            relative = task.relative_to(root).as_posix()
            text = _working_tree_text(root, relative)
            declared = (
                _read_declared(registry, relative, text, root=root) if text else None
            )
            if isinstance(declared, _Declared) and declared.artifact_id == task_id:
                candidates.append((declared, text))
    if len(candidates) != 1:
        return "owning Task identity is absent or ambiguous"
    declared, text = candidates[0]
    if declared.status == "cancelled":
        return "cancelled Task cannot authorize an initial status"
    section = re.search(
        rf"(?ms)^## {re.escape(control['heading'])}\s*\n(.*?)(?=^## |\Z)",
        visible_markdown(text, preserve_inline_code=True),
    )
    if section is None:
        return "owning Task has no Lifecycle Authorizations section"
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in section.group(1).splitlines()
        if line.lstrip().startswith("|")
    ]
    if not rows or rows[0] != list(control["columns"]):
        return "authorization table columns differ from Registry binding"
    if "Artifact" not in control["columns"]:
        return "authorization table lacks an Artifact column"
    artifact_column = control["columns"].index("Artifact")
    matching = [
        row
        for row in rows[2:]
        if len(row) == len(control["columns"]) and row[artifact_column] == artifact_id
    ]
    if len(matching) != 1:
        return "authorization row for artifact is absent or ambiguous"
    row = dict(zip(control["columns"], matching[0]))
    required = {"Artifact", "Path", "Approving instruction", "Authority", "Evidence"}
    if not required.issubset(row):
        return "authorization table lacks required semantic columns"
    movement = row["Path"]
    instruction = row["Approving instruction"]
    authority = row["Authority"]
    evidence = row["Evidence"]
    statuses = [part.strip() for part in movement.split("->")]
    if (
        len(statuses) < 2
        or statuses[0] not in _initial_statuses(profile)
        or statuses[-1] != target_status
        or any(
            after not in profile.transitions.get(before, ())
            for before, after in pairwise(statuses)
        )
    ):
        return "authorization path does not follow the registered transition graph"
    instruction = re.sub(r"(?s)<!--.*?-->", "", instruction).strip()
    evidence = re.sub(r"(?s)<!--.*?-->", "", evidence).strip()
    if (
        not instruction
        or "{{" in instruction
        or re.search(r"\b(?:TODO|TBD)\b", instruction)
    ):
        return "approving instruction is blank or a placeholder"
    if ".agents/governance/approval-boundaries.md" not in authority:
        return "authorization has no current approval authority"
    if not (root / ".agents/governance/approval-boundaries.md").is_file():
        return "approval authority is unavailable"
    if "{{" in evidence or re.search(r"\b(?:TODO|TBD)\b", evidence):
        return "authorization evidence is blank or a placeholder"
    evidence_path = re.search(r"docs/[^\s)]+\.md", evidence)
    if evidence_path is None or not (root / evidence_path.group()).is_file():
        return "authorization evidence path does not resolve"
    if profile.id == "sdlc:architecture-decision":
        adopted = False
        for stage in ("docs/01.requirements", "docs/02.architecture/descriptions"):
            for candidate in (root / stage).glob("*.md"):
                relative = candidate.relative_to(root).as_posix()
                source = candidate.read_text(encoding="utf-8")
                declared = _read_declared(registry, relative, source, root=root)
                if not isinstance(declared, _Declared):
                    continue
                if declared.status not in declared.profile.current_allowed_statuses:
                    continue
                for href in re.findall(r"\[[^]]*\]\(([^)]+)\)", source):
                    target = (candidate.parent / href.split("#", 1)[0]).resolve()
                    if target == (root / path).resolve():
                        adopted = True
                        break
        if not adopted:
            return "accepted ADR has no current Requirement or Architecture adoption"
    return None


def _evaluate_new_document(
    registry: DocumentRegistry,
    profile: DocumentProfile,
    path: str,
    status: str,
    *,
    root: Path | None = None,
    artifact_id: str | None = None,
    initial_authorization: str | None = None,
) -> Diagnostic | None:
    initial = _initial_statuses(profile)
    if status in initial:
        return None
    evidence_error = (
        _authorized_initial_evidence(
            registry, root, profile, path, artifact_id, status, initial_authorization
        )
        if root is not None
        else "no working-tree authorization evidence"
    )
    if evidence_error is None:
        return None
    return _document_diagnostic(
        registry,
        profile,
        "LIFECYCLE_TRANSITION_UNDECLARED_START",
        path=path,
        actual=status,
        expected=sorted(initial),
        fixable=False,
        message=(
            f"New document starts at status {status!r}, which is reached "
            f"only by a declared transition; authorization evidence: {evidence_error}."
        ),
    )


def _evaluate_movement(
    registry: DocumentRegistry,
    root: Path,
    profile: DocumentProfile,
    path: str,
    previous_status: str,
    current_status: str,
) -> Diagnostic | None:
    if previous_status == current_status:
        return None
    allowed = profile.transitions.get(previous_status, ())
    closure = profile.required_keys_by_status.get(previous_status, ())
    if current_status in allowed and closure:
        # Leaving a closed status (an Incident reopen) keeps its closure record
        # unchanged; the recurrence reason and scope belong in the Timeline.
        lines = [
            None
            if text is None
            else re.findall(
                rf"(?m)^(?:{'|'.join(closure)}):.*$", (text.split("---", 2) + [""])[1]
            )
            for text in (_head_text(root, path), _worktree_text(root, path))
        ]
        if lines[0] is None or len(lines[0]) != len(closure) or lines[0] != lines[1]:
            return _unresolved_diagnostic(
                registry,
                path,
                reason="a reopened Incident must keep its resolution fields unchanged",
            )
        return None
    if current_status in allowed:
        return None
    return _document_diagnostic(
        registry,
        profile,
        "LIFECYCLE_TRANSITION_UNDECLARED",
        path=path,
        actual={"from": previous_status, "to": current_status},
        expected=sorted(allowed),
        fixable=False,
        message=(
            f"Status moved from {previous_status!r} to {current_status!r}, "
            "an edge no profile transition declares."
        ),
    )


def _deleted_identities(
    registry: DocumentRegistry, root: Path, changes: list[_GitChange]
) -> dict[str, list[str]]:
    """Index each deleted governed path by the `artifact_id` `HEAD` declares."""

    identities: dict[str, list[str]] = {}
    for change in changes:
        if change.kind != "deleted" or not _carries_status(registry, change.path):
            continue
        text = _head_text(root, change.path)
        declared = (
            None
            if text is None
            else _read_declared(registry, change.path, text, root=root, revision="HEAD")
        )
        if isinstance(declared, _Declared) and declared.artifact_id is not None:
            identities.setdefault(declared.artifact_id, []).append(change.path)
    return identities


def _evaluate_against_previous(
    registry: DocumentRegistry,
    root: Path,
    path: str,
    declared: _Declared,
    previous_path: str,
) -> Diagnostic | None:
    """Compare a path with the version of the document it replaced in `HEAD`."""

    previous_registry = registry
    if previous_path != path or registry.schema_version in {"4.0.0", "6.0.0"}:
        history = _run_git(root, "show", "HEAD:docs/99.templates/registry.json")
        if history is None:
            return _unresolved_diagnostic(
                registry, path, reason="HEAD Registry could not be read"
            )
        previous_registry, errors = _parse_registry_text(
            history.stdout,
            source_path="docs/99.templates/registry.json",
            historical=True,
        )
        if previous_registry is None or errors:
            return _unresolved_diagnostic(
                registry, path, reason="HEAD Registry could not be parsed"
            )
        if not _matches_any_target(previous_registry, previous_path):
            # A formerly ungoverned import has no lifecycle to inherit.
            return _evaluate_new_document(
                registry,
                declared.profile,
                path,
                declared.status,
                root=root,
                artifact_id=declared.artifact_id,
                initial_authorization=declared.initial_authorization,
            )
    text = _head_text(root, previous_path)
    previous = (
        None
        if text is None
        else _read_declared(
            previous_registry, previous_path, text, root=root, revision="HEAD"
        )
    )
    if not isinstance(previous, _Declared):
        return _unresolved_diagnostic(
            registry,
            path,
            reason=f"HEAD status of {previous_path!r} could not be read",
        )
    previous_type = previous.profile.authored_type or (
        f"{previous.profile.document_type}/{previous.profile.profile}"
    )
    current_type = declared.profile.authored_type or (
        f"{declared.profile.document_type}/{declared.profile.profile}"
    )
    if previous.profile.id != declared.profile.id or previous_type != current_type:
        return _unresolved_diagnostic(
            registry,
            path,
            reason=(
                f"relocated from {previous_path!r}, which resolves to profile "
                f"{previous.profile.id!r} and type {previous_type!r} rather than "
                f"{declared.profile.id!r} and type {current_type!r}"
            ),
        )
    if declared.profile.id == "sdlc:task" and previous_registry.schema_version in {
        "4.0.0",
        "6.0.0",
    }:
        try:
            from .task_effective import effective_task
        except ImportError:  # pragma: no cover - direct scripts/lib import mode
            from task_effective import effective_task
        try:
            from .spec_plan_authority import select_contract_generation
        except ImportError:
            from spec_plan_authority import select_contract_generation
        try:
            before_generation = select_contract_generation(
                root, root / previous_path, "HEAD"
            )
            after_generation = select_contract_generation(root, root / path)
        except ValueError as error:
            return _unresolved_diagnostic(registry, path, reason=str(error))
        before = effective_task(
            text,
            generation=before_generation,
            root=root,
            path=root / previous_path,
            revision="HEAD",
            task_targets=previous.profile.targets,
        )
        current_text = _working_tree_text(root, path)
        after = effective_task(
            current_text or "",
            generation=after_generation,
            root=root,
            path=root / path,
            task_targets=declared.profile.targets,
        )
        if (
            not before.valid
            or not after.valid
            or (
                bool(before.item_ids) != bool(after.item_ids)
                or not set(before.item_ids).issubset(after.item_ids)
            )
        ):
            return _unresolved_diagnostic(
                registry, path, reason="issued Execution Item mode or IDs changed"
            )
        if before.state in {"completed", "cancelled"} and (
            set(after.item_ids) != set(before.item_ids) or after.state != before.state
        ):
            return _unresolved_diagnostic(
                registry, path, reason="terminal Task cannot issue new Items or reopen"
            )
        old_items = dict(before.item_states)

        def acceptance_section(source: str) -> str:
            match = re.search(
                r"(?ms)^## Acceptance Criteria\s*\n(.*?)(?=^## |\Z)",
                visible_markdown(source, preserve_inline_code=True),
            )
            return match.group(1).strip() if match else ""

        if previous.status == "completed" and acceptance_section(
            text
        ) != acceptance_section(current_text or ""):
            return _unresolved_diagnostic(
                registry,
                path,
                reason="completed Task Acceptance Criteria changed; issue a new Task",
            )
        for item_id, item_state in after.item_states:
            previous_item_state = old_items.get(item_id)
            if (
                previous_item_state is not None
                and item_state != previous_item_state
                and item_state
                not in declared.profile.transitions.get(previous_item_state, ())
            ):
                return _unresolved_diagnostic(
                    registry,
                    path,
                    reason=f"{item_id} has undeclared {previous_item_state}->{item_state} movement",
                )
            if previous_item_state is None and item_state not in _initial_statuses(
                declared.profile
            ):
                return _unresolved_diagnostic(
                    registry,
                    path,
                    reason=f"{item_id} has no authorized initial {item_state} state",
                )
        if after.item_ids:
            return None  # Each issued Item, not the aggregate, follows the Task graph.
    return _evaluate_movement(
        registry, root, declared.profile, path, previous.status, declared.status
    )


def changed_transition_diagnostics(
    registry: DocumentRegistry, root: Path
) -> list[Diagnostic]:
    """Check every governed path the working tree changes relative to `HEAD`."""

    if not has_comparable_history(root):
        return []

    changes = _git_changes(root)
    if changes is None:
        return [
            _unresolved_diagnostic(
                registry,
                ".",
                reason="the changed paths could not be read from Git",
            )
        ]

    diagnostics: list[Diagnostic] = []
    current: list[tuple[_GitChange, _Declared]] = []
    for change in changes:
        if change.kind == "deleted" or not _carries_status(registry, change.path):
            continue
        text = _working_tree_text(root, change.path)
        declared = (
            "content could not be read"
            if text is None
            else _read_declared(registry, change.path, text, root=root)
        )
        if isinstance(declared, str):
            diagnostics.append(
                _unresolved_diagnostic(
                    registry, change.path, reason=f"working tree {declared}"
                )
            )
            continue
        current.append((change, declared))

    deleted = _deleted_identities(registry, root, changes)
    claims = Counter(
        declared.artifact_id
        for change, declared in current
        if change.kind == "added" and declared.artifact_id is not None
    )

    for change, declared in current:
        if change.kind == "modified":
            previous_path = change.path
        elif change.kind == "renamed" and change.old_path is not None:
            previous_path = change.old_path
        else:
            identity = declared.artifact_id
            if identity is None or identity not in deleted:
                result = _evaluate_new_document(
                    registry,
                    declared.profile,
                    change.path,
                    declared.status,
                    root=root,
                    artifact_id=declared.artifact_id,
                    initial_authorization=declared.initial_authorization,
                )
                if result is not None:
                    diagnostics.append(result)
                continue
            holders = deleted[identity]
            if len(holders) > 1 or claims[identity] > 1:
                diagnostics.append(
                    _unresolved_diagnostic(
                        registry,
                        change.path,
                        reason=(
                            f"identity {identity!r} is held by {len(holders)} "
                            f"deleted and claimed by {claims[identity]} new paths"
                        ),
                    )
                )
                continue
            previous_path = holders[0]
        result = _evaluate_against_previous(
            registry, root, change.path, declared, previous_path
        )
        if result is not None:
            diagnostics.append(result)

    return sorted(diagnostics, key=lambda item: (item.path, item.code))


def _issued_task_findings(
    root: Path, documents: tuple[LifecycleDocument, ...]
) -> list[Diagnostic]:
    """Project the shared issued-member check into lifecycle diagnostics."""

    findings: list[Diagnostic] = []
    for document in documents:
        if document.profile_id != "sdlc:spec" or not re.fullmatch(
            r"docs/03\.specs/[0-9]{4}-[^/]+/spec\.md", document.path
        ):
            continue
        _, issues = _package_structure(
            root, root / document.path.removesuffix("/spec.md")
        )
        for issue in issues:
            code = (
                "LIFECYCLE_TASK_HISTORY_UNAVAILABLE"
                if "history is unavailable" in issue
                else "LIFECYCLE_ISSUED_TASK_MISSING"
                if "issued Task was removed" in issue
                else "LIFECYCLE_ISSUED_TASK_INVALID"
            )
            findings.append(
                lifecycle_diagnostic(
                    code,
                    path=document.path,
                    actual=issue,
                    expected="safe, present issued Task and direct parent chain",
                    message=issue,
                )
            )
    return findings


__all__ = ("changed_transition_diagnostics", "has_comparable_history")
