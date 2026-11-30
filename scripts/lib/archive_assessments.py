"""Judge later Archive assessments and admit decision-bound history-only removal."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath
import re

try:
    from .archive_invocation import ArchiveInvocationContext, known_archive_roots
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from archive_invocation import ArchiveInvocationContext, known_archive_roots

try:
    from .document_contract_types import *
    from .document_path_binding import *
    from .document_diagnostics import *
    from .archive_history import (
        _archive_current_entries,
        _archive_git_context,
        _archive_history_diagnostic,
        _committed_archive_roots,
        _first_retained_commit,
        _frozen_archive_roots,
        _retained_index_entries,
        _retained_tree_entries,
    )
    from .archive_envelopes import _catalog_text, _section_rows
    from .identity_history import _git_read
    from .archive_reassessment import (
        _ARTIFACT_ID,
        _pending_capture_reassessment,
        _task_source,
    )
    from .archive_authorization import historical_authorization, historical_task_source
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *
    from document_path_binding import *
    from document_diagnostics import *
    from archive_history import (
        _archive_current_entries,
        _archive_git_context,
        _archive_history_diagnostic,
        _committed_archive_roots,
        _first_retained_commit,
        _frozen_archive_roots,
        _retained_index_entries,
        _retained_tree_entries,
    )
    from archive_envelopes import _catalog_text, _section_rows
    from identity_history import _git_read
    from archive_reassessment import (
        _ARTIFACT_ID,
        _pending_capture_reassessment,
        _task_source,
    )
    from archive_authorization import historical_authorization, historical_task_source


ASSESSMENT_SECTION = "Retention Assessments"

ASSESSMENTS = frozenset({"usable", "superseded", "withdrawn", "invalidated"})
AVAILABILITIES = frozenset({"retained", "git-history-only"})
HISTORY_ONLY = "git-history-only"
# Refused until a security-owned contract can verify what a purge removed.
PURGED = "purged"
NO_VALUE = "none"

_COLUMNS = 8
_RETAINED_CELL = re.compile(r"^`(?P<path>[^`]+)`$")
_DECISION = re.compile(r"^(?:SPEC-\d{4}-TSK-\d{4}|ADR-\d{4})$")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_UNAVAILABLE = object()


@dataclass(frozen=True)
class _AssessmentRow:
    retained: str
    assessment: str
    availability: str
    owner: str
    decision: str
    reason: str
    assessed: str
    hold: str


def _parsed_assessment_row(line: str) -> _AssessmentRow | None:
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    match = _RETAINED_CELL.match(cells[0]) if len(cells) == _COLUMNS else None
    if match is None:
        return None
    retained = match.group("path").rstrip("/")
    if (
        not retained
        or retained.startswith("/")
        or any(part in {"", ".", ".."} for part in retained.split("/"))
        or PurePosixPath(retained).as_posix() != retained
    ):
        return None
    return _AssessmentRow("docs/98.archive/" + retained, *cells[1:])


def assessment_for_unit(
    root: Path, retained_unit: str, registry: DocumentRegistry | None = None
) -> _AssessmentRow | None:
    """Read one current assessment; reject an ambiguous or malformed catalog."""

    text = _catalog_text(root)
    if text is None:
        raise ValueError("Archive assessment catalog is unreadable")
    controls = (
        registry.archive_controls["assessment"]
        if registry and registry.archive_controls
        else None
    )
    heading = controls["heading"] if controls else ASSESSMENT_SECTION
    rows, malformed = _section_rows(text, heading, _parsed_assessment_row)
    if malformed:
        raise ValueError("Archive assessment catalog contains malformed rows")
    matching = [row for row in rows if row.retained == retained_unit]
    if len(matching) > 1:
        raise ValueError("Archive assessment catalog contains duplicate units")
    if matching:
        row = matching[0]
        allowed_availability = (
            controls["availability_values"] if controls else AVAILABILITIES
        )
        # Removal validation retains its dedicated `purged` diagnostic. A
        # citation consumer must still reject that unsupported availability.
        if (
            _row_problem(row, controls) is not None
            or _DECISION.fullmatch(row.decision) is None
            or row.availability not in allowed_availability
        ):
            raise ValueError("Archive assessment row is invalid")
    return matching[0] if matching else None


def _historical_assessment_roots(
    history_root: Path, removal_availability: str = HISTORY_ONLY
) -> tuple[set[str], set[str]] | None:
    """Find assessed and history-only units, including deleted catalog rows."""

    commits = _git_read(
        history_root,
        "log",
        "--full-history",
        "--format=%H",
        "HEAD",
        "--",
        README_ARCHIVE_INDEX,
    )
    if commits is None:
        return None
    roots: set[str] = set()
    removed: set[str] = set()
    for commit in commits.stdout.split():
        entry = _git_read(history_root, "ls-tree", commit, "--", README_ARCHIVE_INDEX)
        if entry is None:
            return None
        if not entry.stdout:
            continue
        snapshot = _git_read(history_root, "show", f"{commit}:{README_ARCHIVE_INDEX}")
        if snapshot is None:
            return None
        rows, malformed = _section_rows(
            snapshot.stdout, ASSESSMENT_SECTION, _parsed_assessment_row
        )
        if malformed:
            return None
        roots.update(row.retained for row in rows)
        removed.update(
            row.retained for row in rows if row.availability == removal_availability
        )
    return roots, removed


def _artifact_counts(root: Path, paths: tuple[str, ...]) -> dict[str, int]:
    """Count the governed documents declaring each `artifact_id`."""

    counts: dict[str, int] = {}
    for path in paths:
        try:
            text = (root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        frontmatter = text.split("\n---", 1)[0] if text.startswith("---\n") else ""
        for match in _ARTIFACT_ID.finditer(frontmatter):
            counts[match.group("id")] = counts.get(match.group("id"), 0) + 1
    return counts


def _current_successor_exists(root: Path, paths: tuple[str, ...], owner: str) -> bool:
    if owner.startswith("docs/"):
        return owner in paths and not owner.startswith("docs/98.archive/")
    matches = 0
    for path in paths:
        if path.startswith("docs/98.archive/") or not path.endswith(".md"):
            continue
        try:
            text = (root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        frontmatter = text.split("\n---", 1)[0] if text.startswith("---\n") else ""
        matches += sum(
            match.group("id") == owner for match in _ARTIFACT_ID.finditer(frontmatter)
        )
        if matches > 1:
            return False
    return matches == 1


def _row_summary(row: _AssessmentRow) -> str:
    return (
        f"{row.assessment} / {row.availability} / decision {row.decision} "
        f"/ hold {row.hold}"
    )


def _state(row: _AssessmentRow | None, controls: dict | None = None) -> str:
    return (
        f"{row.assessment} / {row.availability} / {row.hold}"
        if row
        else (
            f"{controls['no_row']['assessment']} / {controls['no_row']['availability']} / "
            f"{controls['absence_token']}"
            if controls
            else "unreviewed / retained / none"
        )
    )


def _catalog_row_at(
    history_root: Path, revision: str, retained: str
) -> _AssessmentRow | None | object:
    entry = _git_read(history_root, "ls-tree", revision, "--", README_ARCHIVE_INDEX)
    if entry is None:
        return _UNAVAILABLE
    if not entry.stdout:
        return None
    content = _git_read(history_root, "show", f"{revision}:{README_ARCHIVE_INDEX}")
    if content is None:
        return _UNAVAILABLE
    rows, malformed = _section_rows(
        content.stdout, ASSESSMENT_SECTION, _parsed_assessment_row
    )
    if malformed:
        return _UNAVAILABLE
    matching = [row for row in rows if row.retained == retained]
    return _UNAVAILABLE if len(matching) > 1 else (matching[0] if matching else None)


def _assessment_change(
    history_root: Path, row: _AssessmentRow
) -> tuple[str | None, _AssessmentRow | None] | None:
    """Return action commit (None for pending) and its immediate before-state."""

    head = _git_read(history_root, "rev-parse", "HEAD")
    if head is None:
        return None
    head_row = _catalog_row_at(history_root, "HEAD", row.retained)
    if head_row is _UNAVAILABLE:
        return None
    if head_row != row:
        return None, head_row
    # Follow the same row through every parent, so importing it in a merge
    # cannot turn an earlier unapproved action into a newly approved one.
    pending = [head.stdout.strip()]
    seen: set[str] = set()
    origins: list[tuple[str, _AssessmentRow | None]] = []
    while pending:
        commit = pending.pop()
        if commit in seen:
            continue
        seen.add(commit)
        lineage = _git_read(history_root, "rev-list", "--parents", "-n", "1", commit)
        if lineage is None or not lineage.stdout.split():
            return None
        parents = lineage.stdout.split()[1:]
        previous = [
            _catalog_row_at(history_root, parent, row.retained) for parent in parents
        ]
        if any(item is _UNAVAILABLE for item in previous):
            return None
        inherited = [parent for parent, item in zip(parents, previous) if item == row]
        if inherited:
            pending.extend(inherited)
        else:
            if previous and any(item != previous[0] for item in previous[1:]):
                return None
            origins.append((commit, previous[0] if previous else None))
    return origins[0] if len(origins) == 1 else None


def _controls_cutover(history_root: Path) -> str | None:
    result = _git_read(
        history_root,
        "log",
        "--reverse",
        "--full-history",
        "--diff-merges=first-parent",
        "--format=%H",
        "-S",
        '"archive_controls"',
        "HEAD",
        "--",
        "docs/99.templates/registry.json",
    )
    return (
        result.stdout.split()[0]
        if result and result.stdout.split()
        else ("" if result else None)
    )


def _requires_scoped_decision(
    history_root: Path, action_commit: str | None
) -> bool | None:
    if action_commit is None:
        return True
    cutover = _controls_cutover(history_root)
    if cutover is None:
        return None
    if not cutover or not action_commit:
        return False
    if cutover == action_commit:
        return True
    ancestor = _git_read(
        history_root, "merge-base", "--is-ancestor", cutover, action_commit
    )
    if ancestor is not None:
        return True
    reverse = _git_read(
        history_root, "merge-base", "--is-ancestor", action_commit, cutover
    )
    return False if reverse is not None else None


def _removal_commit(history_root: Path, retained: str) -> str | None:
    """Identify the first commit leaving this retained root wholly absent."""

    head_entries = _retained_tree_entries(history_root, "HEAD", retained)
    if head_entries is None or head_entries:
        return None
    history = _git_read(history_root, "rev-list", "--reverse", "HEAD", "--", retained)
    if history is None:
        return ""
    seen = False
    for commit in history.stdout.split():
        entries = _retained_tree_entries(history_root, commit, retained)
        if entries is None:
            return ""
        if entries:
            seen = True
        elif seen:
            return commit
    return ""


def _authorize_action(
    row: _AssessmentRow,
    previous: _AssessmentRow | None,
    action: str,
    action_commit: str | None,
    *,
    registry: DocumentRegistry,
    root: Path,
    history_root: Path,
    paths: tuple[str, ...],
) -> str | None:
    """Check one event using its own decision record and immutable approval."""

    controls = registry.archive_controls
    if not controls or action not in controls["authorization"]["actions"]:
        return "the action is not declared by Archive authorization controls"
    if not row.decision.startswith("SPEC-") or "-TSK-" not in row.decision:
        return "new Archive actions require an owning Spec Task decision"
    if action_commit:
        task = historical_task_source(history_root, action_commit, row.decision)
    else:
        source = _task_source(registry, root, paths, row.decision)
        task = source[1] if source else None
    if task is None:
        return "the owning Task decision is missing or ambiguous at the action"
    authorization = controls["authorization"]
    return historical_authorization(
        history_root,
        task_id=row.decision,
        decision_text=task,
        unit=row.retained,
        action=action,
        before=_state(previous, controls["assessment"]),
        after=_state(row, controls["assessment"]),
        action_commit=action_commit,
        heading=authorization["heading"],
        approval_heading=authorization["approval_section"],
        approval_fields=tuple(authorization["approval_fields"]),
        task_profile=authorization["task_profile"],
    )


def _authorization_problem(
    row: _AssessmentRow,
    *,
    registry: DocumentRegistry,
    paths: tuple[str, ...],
    root: Path,
    history_root: Path,
) -> str | None:
    controls = (
        registry.archive_controls["assessment"] if registry.archive_controls else None
    )
    removal_value = controls["removal_availability"] if controls else HISTORY_ONLY
    change = _assessment_change(history_root, row)
    if change is None:
        return "the historical assessment state is unavailable"
    action_commit, previous = change
    current, unsafe = _archive_current_entries(root, row.retained)
    if unsafe:
        return "the retained unit path is unsafe"
    removal = row.availability == removal_value and not current
    removal_commit = _removal_commit(history_root, row.retained) if removal else None
    head_entries = _retained_tree_entries(history_root, "HEAD", row.retained)
    if head_entries is None or removal_commit == "":
        return "the retained unit's removal or inspected base state is unavailable"
    pending_removal = removal and bool(head_entries)
    required = _requires_scoped_decision(history_root, action_commit)
    removal_required = (
        _requires_scoped_decision(history_root, removal_commit) if removal else False
    )
    if required is None or removal_required is None:
        return "the Archive controls cutover or action ancestry is unavailable"

    # The removal is a distinct event. Later assessment edits must neither
    # replace its original approval nor have to pretend to authorize it again.
    if removal_required:
        removal_row = (
            row
            if pending_removal
            else _catalog_row_at(history_root, removal_commit, row.retained)
        )
        if pending_removal:
            before_removal = _catalog_row_at(history_root, "HEAD", row.retained)
        else:
            before_removal = _catalog_row_at(
                history_root, f"{removal_commit}^1", row.retained
            )
        if (
            not isinstance(removal_row, _AssessmentRow)
            or before_removal is _UNAVAILABLE
            or removal_row.availability != removal_value
            or removal_row.hold != NO_VALUE
        ):
            return "the original removal assessment and before-state are unavailable or invalid"
        problem = _authorize_action(
            removal_row,
            before_removal,
            "remove-body",
            removal_commit,
            registry=registry,
            root=root,
            history_root=history_root,
            paths=paths,
        )
        if problem:
            return problem
    if not required:
        return None
    actual_removal = pending_removal or (removal and action_commit == removal_commit)
    if previous and previous.hold != NO_VALUE and row.hold == NO_VALUE:
        if (
            actual_removal
            or previous.assessment != row.assessment
            or previous.availability != row.availability
        ):
            return "release the hold in a separate scoped action before changing assessment or availability"
        action = "release-hold"
    elif (
        previous
        and previous.assessment in {"withdrawn", "invalidated"}
        and row.assessment == "usable"
    ):
        if actual_removal:
            return "reinstate the assessment in a separate scoped action before body removal"
        reason = row.reason.casefold()
        if previous.reason.casefold() not in reason or not re.search(
            r"corrective evidence:\s*\S+", reason
        ):
            return "reinstatement must name the prior reason and corrective evidence"
        action = "reinstate-assessment"
    elif actual_removal:
        return None  # The distinct removal authorization above already passed.
    else:
        action = "assess"
    return _authorize_action(
        row,
        previous,
        action,
        action_commit,
        registry=registry,
        root=root,
        history_root=history_root,
        paths=paths,
    )


def _valid_date(value: str) -> bool:
    if _ISO_DATE.match(value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _row_problem(row: _AssessmentRow, controls: dict | None = None) -> str | None:
    """Name the first value a row states wrongly, or None when all are valid."""

    assessments = set(controls["assessed_values"]) if controls else ASSESSMENTS
    availabilities = (
        set(controls["availability_values"]) if controls else AVAILABILITIES
    )
    if row.assessment not in assessments:
        return f"assessment {row.assessment!r} is not one of {sorted(assessments)}"
    if row.availability not in availabilities | {PURGED}:
        return f"availability {row.availability!r} is not registered"
    if not all((row.owner, row.reason, row.hold)):
        return "a required cell is blank"
    if not _valid_date(row.assessed):
        return f"assessed date {row.assessed!r} is not a calendar date"
    successor_status = controls["successor_status"] if controls else "superseded"
    absence = controls["absence_token"] if controls else NO_VALUE
    if row.assessment == successor_status and row.owner == absence:
        return "a superseded unit names no current owner or replacement"
    return None


def _removal_blocker(row: _AssessmentRow, root: Path, history_root: Path) -> str | None:
    """Name why a removal row cannot be admitted, or None when it can."""

    if row.availability == PURGED:
        return "purged needs a security-owned contract"
    if row.hold != NO_VALUE:
        return f"retention hold {row.hold!r} is in force"
    current, unsafe_component = _archive_current_entries(root, row.retained)
    if current or unsafe_component is not None:
        return "the retained payload is still in the working tree"
    index = _retained_index_entries(history_root, row.retained)
    if index is None:
        return "the retained index state is unavailable"
    if index:
        return "the retained payload is still in the index"
    first_commit = _first_retained_commit(history_root, row.retained)
    baseline = (
        _retained_tree_entries(history_root, first_commit, row.retained)
        if first_commit
        else None
    )
    if not baseline:
        return "the first retained snapshot cannot be read from history"
    return None


def _invalid_row(
    registry: DocumentRegistry, path: str, actual: str, expected: str
) -> Diagnostic:
    return _archive_history_diagnostic(
        registry,
        "DOC_ARCHIVE_ASSESSMENT_INVALID",
        path=path,
        actual=actual,
        expected=expected,
        message="A Retention Assessments row is malformed or incomplete.",
    )


def _blocked_removal(
    registry: DocumentRegistry, path: str, actual: str, expected: str
) -> Diagnostic:
    return _archive_history_diagnostic(
        registry,
        "DOC_ARCHIVE_REMOVAL_BLOCKED",
        path=path,
        actual=actual,
        expected=expected,
        message="A removal row cannot be admitted.",
    )


def _row_judgement(
    registry: DocumentRegistry,
    row: _AssessmentRow,
    rows: list[_AssessmentRow],
    known: set[str],
    artifacts: dict[str, int],
    locations: tuple[Path, Path],
    paths: tuple[str, ...],
) -> tuple[bool, str] | None:
    """Return whether a refused row blocks a removal and why, or None if accepted."""

    controls = (
        registry.archive_controls["assessment"] if registry.archive_controls else None
    )
    removal = row.availability in (
        (controls["removal_availability"] if controls else HISTORY_ONLY),
        PURGED,
    )
    if sum(item.retained == row.retained for item in rows) > 1:
        return False, "at most one row per retained root"
    if row.retained not in known:
        return False, "a retained root in the tree or its history"
    problem = _row_problem(row, controls)
    if problem is not None:
        return False, problem
    if row.assessment == (
        controls["successor_status"] if controls else "superseded"
    ) and not _current_successor_exists(locations[0], paths, row.owner):
        return False, "the superseded unit has no unique current successor"
    if _DECISION.match(row.decision) is None or artifacts.get(row.decision) != 1:
        return (
            removal,
            f"decision {row.decision!r} resolves to no single governed document",
        )
    authorization = _authorization_problem(
        row,
        registry=registry,
        paths=paths,
        root=locations[0],
        history_root=locations[1],
    )
    if authorization is not None:
        return removal, authorization
    if removal:
        blocker = _removal_blocker(row, *locations)
        return None if blocker is None else (True, blocker)
    return None


def validate_archive_assessments(
    registry: DocumentRegistry,
    *,
    paths: tuple[str, ...],
    root: Path,
    capture_admissions: set[str] | None = None,
    archive_context: ArchiveInvocationContext | None = None,
) -> tuple[tuple[Diagnostic, ...], frozenset[str]]:
    """Judge every assessment row and return the removed roots it admits."""

    text = _catalog_text(root)
    controls = (
        registry.archive_controls["assessment"] if registry.archive_controls else None
    )
    heading = controls["heading"] if controls else ASSESSMENT_SECTION
    rows, malformed = _section_rows(text or "", heading, _parsed_assessment_row)
    diagnostics = [
        _invalid_row(registry, README_ARCHIVE_INDEX, line, "eight cells")
        for line in malformed
    ]
    known = known_archive_roots(
        registry, paths, root, archive_context, _archive_git_context
    )
    if (
        known is None
        and text is not None
        and not rows
        and not malformed
        and not _frozen_archive_roots(registry, paths)
    ):
        # Empty exports own no history; an owning checkout must still prove it.
        top_level = _git_read(root, "rev-parse", "--show-toplevel")
        git_marker = root / ".git"
        if (
            top_level is not None
            and Path(top_level.stdout.strip()).resolve() != root.resolve()
        ) or (
            top_level is None
            and not git_marker.exists()
            and not git_marker.is_symlink()
        ):
            return (), frozenset()
    previous = (
        _historical_assessment_roots(
            known[1], controls["removal_availability"] if controls else HISTORY_ONLY
        )
        if known
        else None
    )
    if text is None or known is None or previous is None:
        diagnostics.append(
            _archive_history_diagnostic(
                registry,
                "DOC_FROZEN_HISTORY_UNAVAILABLE",
                path=README_ARCHIVE_INDEX,
                actual="unavailable",
                message="Archive assessments could not be judged against history.",
            )
        )
        known = None
    admitted: set[str] = set()
    capture_candidates: set[str] = set()
    if previous is not None:
        current_units = {row.retained for row in rows}
        for retained in sorted(previous[0] - current_units):
            diagnostics.append(
                _invalid_row(
                    registry,
                    retained,
                    "assessment row deleted",
                    "the previous assessment retained or explicitly corrected",
                )
            )
        for row in rows:
            if row.retained in previous[1] and row.availability != HISTORY_ONLY:
                diagnostics.append(
                    _invalid_row(
                        registry,
                        row.retained,
                        _row_summary(row),
                        "a history-only unit cannot silently return to retained availability",
                    )
                )
    artifacts = _artifact_counts(root, paths) if known else {}
    for row in rows if known else ():
        judgement = _row_judgement(
            registry, row, rows, known[0], artifacts, (root, known[1]), paths
        )
        if judgement is None:
            if (
                capture_admissions is not None
                and row.assessment == "invalidated"
                and row.availability == "retained"
                and row.hold != (controls["absence_token"] if controls else NO_VALUE)
            ):
                change = _assessment_change(known[1], row)
                first = _first_retained_commit(known[1], row.retained)
                if change is not None and first:
                    action_commit, previous = change
                    if action_commit is None:
                        admitted_capture = _pending_capture_reassessment(
                            row,
                            registry=registry,
                            root=root,
                            history_root=known[1],
                            paths=paths,
                        )
                    else:
                        prior = _git_read(
                            known[1],
                            "merge-base",
                            "--is-ancestor",
                            first,
                            action_commit,
                        )
                        admitted_capture = (
                            first != action_commit
                            and prior is not None
                            and _authorize_action(
                                row,
                                previous,
                                "assess",
                                action_commit,
                                registry=registry,
                                root=root,
                                history_root=known[1],
                                paths=paths,
                            )
                            is None
                        )
                    if admitted_capture:
                        capture_candidates.add(row.retained)
            if row.availability == (
                controls["removal_availability"] if controls else HISTORY_ONLY
            ):
                admitted.add(row.retained)
            continue
        blocked, reason = judgement
        report = _blocked_removal if blocked else _invalid_row
        diagnostics.append(report(registry, row.retained, _row_summary(row), reason))
    if capture_admissions is not None and not diagnostics:
        capture_admissions.update(capture_candidates)
    return tuple(sorted(diagnostics, key=diagnostic_sort_key)), frozenset(admitted)


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)
