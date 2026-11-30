"""Verify each Archive envelope row against its retained payload's pre-move source."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
import re
import subprocess

try:
    from .archive_invocation import (
        ArchiveInvocationContext,
        removed_root_profiles,
        resolved_archive_context,
    )
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from archive_invocation import (
        ArchiveInvocationContext,
        removed_root_profiles,
        resolved_archive_context,
    )

try:
    from .document_contract_types import *
    from .document_path_binding import *
    from .document_path_binding import execution_profiles_compatible
    from .document_projection import (
        ENVELOPE_SECTION,
        _EnvelopeRow,
        _parsed_envelope_row,
        _section_rows,
        _envelope_rows,
    )
    from .document_diagnostics import *
    from .archive_history import (
        _archive_current_entries,
        _archive_git_context,
        _archive_history_diagnostic,
        _current_archive_object,
        _first_retained_commit,
        _ls_tree_records,
        _retained_root_profiles,
        validate_frozen_archive_history,
        revision_regular_text,
        revision_promotion_valid,
    )
    from .task_effective import effective_package
    from .frozen_generation import frozen_registry_generations
    from .registry_parsing import _parse_registry_text
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *
    from document_path_binding import *
    from document_path_binding import execution_profiles_compatible
    from document_projection import (
        ENVELOPE_SECTION,
        _EnvelopeRow,
        _parsed_envelope_row,
        _section_rows,
        _envelope_rows,
    )
    from document_diagnostics import *
    from archive_history import (
        _archive_current_entries,
        _archive_git_context,
        _archive_history_diagnostic,
        _current_archive_object,
        _first_retained_commit,
        _ls_tree_records,
        _retained_root_profiles,
        validate_frozen_archive_history,
        revision_regular_text,
        revision_promotion_valid,
    )
    from task_effective import effective_package
    from frozen_generation import frozen_registry_generations
    from registry_parsing import _parse_registry_text


# The three dispositions whose move commit also edited the payload, before a
# disposition had to be byte-identical. ADR-0023 names them; the set is closed.
PRE_IDENTITY_MOVES = frozenset(
    {
        "docs/98.archive/superseded/02.architecture/decisions/"
        "0014-current-authority-and-archive-boundary.md",
        "docs/98.archive/completed/0075-agent-workspace-engineering-research-refresh",
        "docs/98.archive/completed/0076-unified-document-contract-model",
    }
)

_GitEntry = tuple[str, str, str]


class _GitUnavailable(Exception):
    """A Git query failed, so provenance cannot be judged either way."""


def _target_origin(
    archive_target: str, active_target: str, root_parts: tuple[str, ...]
) -> str | None:
    """Swap the prefix two targets do not share, when the root matches it."""

    archive_parts = archive_target.split("/")
    active_parts = active_target.split("/")
    shared = 0
    while (
        shared < min(len(archive_parts), len(active_parts))
        and archive_parts[-1 - shared] == active_parts[-1 - shared]
    ):
        shared += 1
    archive_prefix = archive_parts[: len(archive_parts) - shared]
    if not shared or len(root_parts) <= len(archive_prefix):
        return None
    if not _posix_glob_match(
        "/".join(archive_prefix), "/".join(root_parts[: len(archive_prefix)])
    ):
        return None
    active_prefix = active_parts[: len(active_parts) - shared]
    return "/".join((*active_prefix, *root_parts[len(archive_prefix) :]))


def _archive_origin(
    profiles: tuple[DocumentProfile, ...], retained_root: str
) -> str | None:
    """Map a retained root back through its profiles' active targets."""

    root_parts = PurePosixPath(retained_root).parts
    origins = {
        origin
        for profile in profiles
        for archive_target in profile.targets
        if archive_target.startswith("docs/98.archive/")
        for active_target in profile.targets
        if not active_target.startswith("docs/98.archive/")
        if (origin := _target_origin(archive_target, active_target, root_parts))
        is not None
    }
    return next(iter(origins)) if len(origins) == 1 else None


def _git_status(
    history_root: Path, *arguments: str
) -> subprocess.CompletedProcess[str] | None:
    """Run one bounded, read-only Git query and keep its exit status."""

    try:
        return subprocess.run(
            ["git", *arguments],
            cwd=history_root,
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return None


def _git_output(
    history_root: Path, *arguments: str, missing_status: int | None = None
) -> str | None:
    """Return stdout, None for the stated not-found status, or raise on error."""

    result = _git_status(history_root, *arguments)
    if result is not None and result.returncode == 0:
        return result.stdout
    if result is not None and result.returncode == missing_status:
        return None
    raise _GitUnavailable(arguments[0])


def _tree_entry(history_root: Path, commit: str, path: str) -> _GitEntry | None:
    """Return the mode, type, and object one commit holds at one path."""

    records = _ls_tree_records(
        _git_output(history_root, "ls-tree", "-z", "--full-tree", commit, "--", path)
        or ""
    )
    if records is None:
        raise _GitUnavailable("ls-tree")
    return next(
        (record[:3] for record in records if record[3] == path),
        None,
    )


def _envelope_section_commit(history_root: Path) -> str | None:
    """Return the first commit whose catalog carried the envelope section."""

    log = _git_output(
        history_root,
        "log",
        "--reverse",
        "--format=%H",
        "-S",
        f"## {ENVELOPE_SECTION}",
        "HEAD",
        "--",
        README_ARCHIVE_INDEX,
    )
    return log.split()[0] if log and log.split() else None


def _is_proper_ancestor(history_root: Path, commit: str, descendant: str) -> bool:
    if commit == descendant:
        return False
    result = _git_status(
        history_root, "merge-base", "--is-ancestor", commit, descendant
    )
    if result is None or result.returncode not in (0, 1):
        raise _GitUnavailable("merge-base")
    return result.returncode == 0


def _source_entries(
    history_root: Path, first_commit: str, original: str
) -> list[_GitEntry]:
    """Return what the original path held just before the retaining commit."""

    return [
        entry
        for _revision, entry in _source_records(history_root, first_commit, original)
    ]


def _source_records(
    history_root: Path, first_commit: str, original: str
) -> list[tuple[str, _GitEntry]]:
    """Keep the exact source parent alongside its object identity."""

    if first_commit:
        listing = _git_output(
            history_root, "rev-list", "--parents", "-n", "1", first_commit
        )
        parents = (listing or "").split()[1:]
    else:
        parents = ["HEAD"]
    return [
        (parent, entry)
        for parent in parents
        if (entry := _tree_entry(history_root, parent, original)) is not None
    ]


def _source_objects_available(history_root: Path, sources: list[_GitEntry]) -> bool:
    """Verify source roots and every descendant object remain readable."""

    for _mode, kind, object_id in sources:
        if (
            _git_output(history_root, "cat-file", "-e", object_id, missing_status=1)
            is None
        ):
            return False
        if kind != "tree":
            continue
        listing = _git_output(history_root, "ls-tree", "-r", "-z", object_id)
        records = _ls_tree_records(listing or "")
        if records is None or any(
            _git_output(history_root, "cat-file", "-e", entry[2], missing_status=1)
            is None
            for entry in records
        ):
            return False
    return True


def _expected_entries(
    history_root: Path,
    retained_root: str,
    row: _EnvelopeRow,
    sources: list[_GitEntry],
) -> dict[str, _GitEntry] | None:
    """List the row object's entries under the retained root, if it exists."""

    if (
        _git_output(history_root, "cat-file", "-e", row.object_id, missing_status=1)
        is None
    ):
        return None
    if row.kind == "blob":
        return (
            {retained_root: (sources[0][0], "blob", row.object_id)} if sources else None
        )
    records = _ls_tree_records(
        _git_output(history_root, "ls-tree", "-r", "-z", row.object_id) or ""
    )
    if records is None:
        raise _GitUnavailable("ls-tree")
    return {
        f"{retained_root}/{path}": (mode, object_type, object_id)
        for mode, object_type, object_id, path in records
    }


def _move_is_identical(
    context: tuple[Path, Path, str],
    retained_root: str,
    row: _EnvelopeRow,
    sources: list[_GitEntry],
) -> bool:
    """Compare mode, type, and bytes of the retained payload with its source."""

    history_root, root, first_commit = context
    if first_commit:
        retained = _tree_entry(history_root, first_commit, retained_root)
        return (
            retained is not None
            and retained[2] == row.object_id
            and retained in sources
        )
    expected = _expected_entries(history_root, retained_root, row, sources)
    current, unsafe_component = _archive_current_entries(root, retained_root)
    if (
        expected is None
        or unsafe_component is not None
        or set(current) != set(expected)
    ):
        return False
    for path, (mode, object_type, object_id) in expected.items():
        actual = _current_archive_object(
            history_root, current[path], mode, object_type, object_id
        )
        if actual is None:
            raise _GitUnavailable("hash-object")
        if actual != (mode, object_id):
            return False
    return True


def _envelope_row_findings(
    registry: DocumentRegistry,
    context: tuple[Path, Path, str],
    retained: tuple[str, tuple[DocumentProfile, ...], str],
    row: _EnvelopeRow,
) -> list[Diagnostic]:
    """Check one row's original path, kind, source object, and move identity."""

    retained_root, profiles, kind = retained
    findings: list[Diagnostic] = []

    def report(code: str, actual: object, expected: object, message: str) -> None:
        findings.append(
            _archive_history_diagnostic(
                registry,
                code,
                path=retained_root,
                actual=actual,
                expected=expected,
                message=message,
            )
        )

    original = _archive_origin(profiles, retained_root)
    if original is None or row.original != original:
        report(
            "DOC_ARCHIVE_ENVELOPE_ORIGIN",
            row.original,
            original,
            "The envelope names a path other than the retained root's origin.",
        )
    if row.kind != kind or not row.shaped:
        report(
            "DOC_ARCHIVE_ENVELOPE_KIND",
            row.kind if row.shaped else f"{row.kind} with a mismatched trailing slash",
            kind,
            "The envelope names the wrong Git object kind or path shape for the root.",
        )
    if original is None:
        return findings
    sources = _source_entries(context[0], context[2], original)
    if row.object_id not in {object_id for _mode, _type, object_id in sources}:
        report(
            "DOC_ARCHIVE_ENVELOPE_SOURCE",
            row.object_id,
            sorted(entry[2] for entry in sources) or "an object at the original path",
            "The envelope object is not what the original path held before the move.",
        )
    if (
        row.kind == kind
        and retained_root not in PRE_IDENTITY_MOVES
        and not _move_is_identical(context, retained_root, row, sources)
    ):
        report(
            "DOC_ARCHIVE_MOVE_NOT_IDENTICAL",
            "retained payload differs from its source object",
            row.object_id,
            "A disposition changed the payload it moved.",
        )
    if retained_root.startswith("docs/98.archive/completed/") and row.kind == "tree":
        history_root, _root, first_commit = context
        registry_path = "docs/99.templates/registry.json"
        frozen_text = revision_regular_text(
            history_root, first_commit or "HEAD", registry_path
        )
        try:
            frozen_version = (
                json.loads(frozen_text)["schema_version"] if frozen_text else None
            )
        except (ValueError, KeyError, TypeError):
            frozen_version = None
        if frozen_version in {"4.0.0", "6.0.0"}:
            selected, generation_errors = frozen_registry_generations(
                registry, root=history_root, paths=(f"{retained_root}/spec.md",)
            )
            candidates = [
                parent
                for parent, entry in _source_records(
                    history_root, first_commit, original
                )
                if entry[2] == row.object_id
            ]
            if (
                generation_errors
                or retained_root not in selected
                or selected[retained_root].schema_version not in {"4.0.0", "6.0.0"}
                or len(candidates) != 1
            ):
                report(
                    "DOC_ARCHIVE_SOURCE_TASK_UNAVAILABLE",
                    "ambiguous source revision or Registry",
                    "one exact supported source generation",
                    "Archived Task completion has no unique source context.",
                )
            else:
                source_revision = candidates[0]
                try:
                    from .spec_plan_authority import selected_package_registry
                except ImportError:
                    from spec_plan_authority import selected_package_registry
                try:
                    source_contract = selected_package_registry(
                        history_root, history_root / original, source_revision
                    )
                    source_errors = ()
                except ValueError:
                    source_contract, source_errors = (
                        None,
                        ("source Registry unavailable",),
                    )
                frozen_contract = selected[retained_root]
                source_version = (
                    source_contract.schema_version
                    if (
                        source_contract
                        and not source_errors
                        and source_contract.schema_version
                        == frozen_contract.schema_version
                        and execution_profiles_compatible(
                            source_contract, frozen_contract
                        )
                    )
                    else None
                )
                plan = f"{original}/plan.md"
                promotion = (
                    revision_promotion_valid(history_root, source_revision, plan)
                    if source_version in {"4.0.0", "6.0.0"}
                    else False
                )
                complete, proof_issues = (
                    effective_package(
                        history_root,
                        history_root / original,
                        promotion_valid=promotion,
                        revision=source_revision,
                        require_materialized=source_version == "4.0.0",
                        generation=source_version,
                    )
                    if source_version in {"4.0.0", "6.0.0"}
                    else (
                        False,
                        ("source Registry or execution profile is unavailable",),
                    )
                )
                if not complete:
                    report(
                        "DOC_ARCHIVE_SOURCE_TASK_UNAVAILABLE",
                        proof_issues,
                        "completed source Tasks and Promotion at the retained source revision",
                        "Archived package lacks complete source execution proof.",
                    )
    return findings


def _envelope_section_declared(registry: DocumentRegistry) -> bool:
    return any(
        ENVELOPE_SECTION in (*profile.required_sections, *profile.optional_sections)
        for profile in registry.profiles
        if README_ARCHIVE_INDEX in profile.targets
    )


def _envelope_unavailable(registry: DocumentRegistry, path: str) -> Diagnostic:
    return _archive_history_diagnostic(
        registry,
        "DOC_FROZEN_HISTORY_UNAVAILABLE",
        path=path,
        actual="unavailable",
        expected="complete Git history and a regular catalog with a declared envelope section",
        message="Archive envelope provenance could not be verified.",
    )


def _catalog_text(root: Path) -> str | None:
    """Return the catalog text, empty when absent, or None when unreadable or linked."""

    catalog = root / README_ARCHIVE_INDEX
    if any(
        path.is_symlink()
        for path in (catalog, *catalog.parents)
        if path != root and path.is_relative_to(root)
    ):
        return None
    if not catalog.exists():
        return ""
    if not catalog.is_file():
        return None
    try:
        return catalog.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


def _capture_row_unchanged(
    history_root: Path,
    first_commit: str,
    retained_root: str,
    current_text: str,
) -> bool:
    """Require the complete envelope row to match its capture revision."""

    snapshot = _git_output(
        history_root,
        "show",
        f"{first_commit}:{README_ARCHIVE_INDEX}",
        missing_status=128,
    )
    indexed = _git_output(
        history_root, "show", f":{README_ARCHIVE_INDEX}", missing_status=128
    )
    if snapshot is None or indexed != current_text:
        return False

    def matching(text: str) -> list[str]:
        lines, malformed = _section_rows(text, ENVELOPE_SECTION, lambda line: line)
        if malformed:
            return []
        return [
            line
            for line in lines
            if (row := _parsed_envelope_row(line)) is not None
            and row.retained == retained_root
        ]

    captured, current = matching(snapshot), matching(current_text)
    return len(captured) == len(current) == 1 and captured == current


def _row_coverage(
    registry: DocumentRegistry,
    roots: dict[str, tuple[tuple[DocumentProfile, ...], str]],
    rows: list[_EnvelopeRow],
    malformed: list[str],
) -> tuple[dict[str, _EnvelopeRow], list[Diagnostic]]:
    """Pair rows with retained roots and report orphan and repeated rows."""

    diagnostics: list[Diagnostic] = []
    for orphan in [
        row.retained for row in rows if row.retained not in roots
    ] + malformed:
        diagnostics.append(
            _archive_history_diagnostic(
                registry,
                "DOC_ARCHIVE_ENVELOPE_ORPHAN",
                path=README_ARCHIVE_INDEX,
                actual=orphan,
                expected="a row naming one retained root",
                message="An envelope row names no retained root.",
            )
        )
    paired: dict[str, _EnvelopeRow] = {}
    for retained_root in sorted(
        {row.retained for row in rows if row.retained in roots}
    ):
        found = [row for row in rows if row.retained == retained_root]
        paired[retained_root] = found[0]
        if len(found) > 1:
            diagnostics.append(
                _archive_history_diagnostic(
                    registry,
                    "DOC_ARCHIVE_ENVELOPE_DUPLICATE",
                    path=retained_root,
                    actual=len(found),
                    expected=1,
                    message="A retained root has more than one envelope row.",
                )
            )
    return paired, diagnostics


def _root_findings(
    registry: DocumentRegistry,
    context: tuple[Path, Path, list[str | None]],
    retained: tuple[str, tuple[DocumentProfile, ...], str],
    row: _EnvelopeRow | None,
) -> list[Diagnostic]:
    """Judge one retained root by its row, or by legacy ancestry without one."""

    history_root, root, section_cache = context
    retained_root = retained[0]
    first_commit = _first_retained_commit(history_root, retained_root)
    if first_commit is None:
        raise _GitUnavailable("rev-list")
    if row is not None:
        return _envelope_row_findings(
            registry, (history_root, root, first_commit), retained, row
        )
    if first_commit:
        if not section_cache:
            section_cache.append(_envelope_section_commit(history_root))
        section_commit = section_cache[0]
        if section_commit and _is_proper_ancestor(
            history_root, first_commit, section_commit
        ):
            return []
    return [
        _archive_history_diagnostic(
            registry,
            "DOC_ARCHIVE_ENVELOPE_MISSING",
            path=retained_root,
            actual="no envelope row",
            expected="one Retention Envelopes row",
            message="A retained root added after the envelope section has no row.",
        )
    ]


def assess_archive_envelopes(
    registry: DocumentRegistry,
    *,
    paths: tuple[str, ...],
    root: Path,
    admitted_removals: frozenset[str] = frozenset(),
    admitted_capture: frozenset[str] | None = None,
    frozen_findings: tuple[Diagnostic, ...] | None = None,
    archive_context: ArchiveInvocationContext | None = None,
) -> tuple[tuple[Diagnostic, ...], tuple[Diagnostic, ...]]:
    """Require one envelope row naming each retained root's pre-move source.

    A root whose removal the assessments admit keeps its row, judged from the
    first snapshot history retained rather than from the working tree.
    """

    roots = _retained_root_profiles(registry, paths)
    if admitted_removals:
        removed = removed_root_profiles(
            registry,
            root,
            admitted_removals - set(roots),
            archive_context,
            _archive_git_context,
            _git_status,
        )
        if removed is None:
            return (_envelope_unavailable(registry, README_ARCHIVE_INDEX),), ()
        roots = {**roots, **removed}
    text = _catalog_text(root)
    if text is None:
        return (_envelope_unavailable(registry, README_ARCHIVE_INDEX),), ()
    rows, malformed = _envelope_rows(text)
    if not roots and not rows and not malformed:
        return (), ()
    paired, diagnostics = _row_coverage(registry, roots, rows, malformed)
    context = resolved_archive_context(root, archive_context, _archive_git_context)
    if context is None or not context[1] or not _envelope_section_declared(registry):
        diagnostics.append(_envelope_unavailable(registry, README_ARCHIVE_INDEX))
        return tuple(sorted(diagnostics, key=diagnostic_sort_key)), ()
    if admitted_capture is None:
        try:
            from .archive_assessments import validate_archive_assessments
        except ImportError:  # pragma: no cover - direct scripts/lib import mode
            from archive_assessments import validate_archive_assessments
        candidates_for_direct_call: set[str] = set()
        validate_archive_assessments(
            registry,
            paths=paths,
            root=root,
            capture_admissions=candidates_for_direct_call,
            archive_context=archive_context,
        )
        admitted_capture = frozenset(candidates_for_direct_call)
    candidates = admitted_capture
    if frozen_findings is None:
        frozen_findings = (
            validate_frozen_archive_history(
                registry,
                paths=paths,
                root=root,
                admitted_removals=admitted_removals,
                archive_context=archive_context,
            )
            if candidates
            else ()
        )
    acknowledged: list[Diagnostic] = []
    section_cache: list[str | None] = []
    for retained_root, (profiles, kind) in sorted(roots.items()):
        try:
            findings = _root_findings(
                registry,
                (context[0], root, section_cache),
                (retained_root, profiles, kind),
                paired.get(retained_root),
            )
            if retained_root in candidates and (row := paired.get(retained_root)):
                first = _first_retained_commit(context[0], retained_root)
                sources = (
                    _source_entries(context[0], first, row.original) if first else []
                )
                retained_entry = (
                    _tree_entry(context[0], first, retained_root) if first else None
                )
                captured = (
                    bool(first)
                    and _capture_row_unchanged(context[0], first, retained_root, text)
                    and retained_entry is not None
                    and retained_entry[1:] == (row.kind, row.object_id)
                    and bool(sources)
                    and _source_objects_available(context[0], sources)
                    and _git_output(
                        context[0],
                        "cat-file",
                        "-e",
                        row.object_id,
                        missing_status=1,
                    )
                    is not None
                    and not any(
                        item.path == retained_root
                        or item.path.startswith(retained_root + "/")
                        for item in frozen_findings
                    )
                    and all(
                        item.code
                        in {
                            "DOC_ARCHIVE_ENVELOPE_SOURCE",
                            "DOC_ARCHIVE_MOVE_NOT_IDENTICAL",
                        }
                        for item in findings
                    )
                )
                if captured:
                    for finding in findings:
                        if finding.code in {
                            "DOC_ARCHIVE_ENVELOPE_SOURCE",
                            "DOC_ARCHIVE_MOVE_NOT_IDENTICAL",
                        }:
                            acknowledged.append(finding)
                        else:
                            diagnostics.append(finding)
                    continue
            diagnostics.extend(findings)
        except _GitUnavailable:
            diagnostics.append(_envelope_unavailable(registry, retained_root))
    return (
        tuple(sorted(diagnostics, key=diagnostic_sort_key)),
        tuple(sorted(acknowledged, key=diagnostic_sort_key)),
    )


def validate_archive_envelopes(
    registry: DocumentRegistry,
    *,
    paths: tuple[str, ...],
    root: Path,
    admitted_removals: frozenset[str] = frozenset(),
    archive_context: ArchiveInvocationContext | None = None,
) -> tuple[Diagnostic, ...]:
    """Return blocking envelope findings; the CLI also reports acknowledgments."""

    return assess_archive_envelopes(
        registry,
        paths=paths,
        root=root,
        admitted_removals=admitted_removals,
        archive_context=archive_context,
    )[0]


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)
