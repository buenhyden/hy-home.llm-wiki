"""Bounded pre-commit continuity for an already admitted Archive capture."""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path
import re
import subprocess
import tempfile
import sys
from typing import TYPE_CHECKING

try:
    from .archive_envelopes import _catalog_text, assess_archive_envelopes
    from .archive_history import validate_frozen_archive_history
    from .document_contract_types import DocumentRegistry, README_ARCHIVE_INDEX
    from .document_path_binding import _posix_glob_match
    from .identity_history import _git_read
    from .registry_parsing import _parse_registry_text
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from archive_envelopes import _catalog_text, assess_archive_envelopes
    from archive_history import validate_frozen_archive_history
    from document_contract_types import DocumentRegistry, README_ARCHIVE_INDEX
    from document_path_binding import _posix_glob_match
    from identity_history import _git_read
    from registry_parsing import _parse_registry_text


_ARTIFACT_ID = re.compile(r'^artifact_id: "(?P<id>[^"]+)"$', re.MULTILINE)

if TYPE_CHECKING:
    try:
        from .archive_assessments import _AssessmentRow
    except ImportError:
        from archive_assessments import _AssessmentRow


def _task_source(
    registry: DocumentRegistry, root: Path, paths: tuple[str, ...], decision: str
) -> tuple[str, str] | None:
    matches = []
    task_profile = next(
        (profile for profile in registry.profiles if profile.id == "sdlc:task"), None
    )
    if task_profile is None:
        return None
    for path in paths:
        if not any(
            fnmatch.fnmatchcase(path, target) for target in task_profile.targets
        ):
            continue
        try:
            text = (root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        if any(
            match.group("id") == decision
            for match in _ARTIFACT_ID.finditer(text.split("\n---", 1)[0])
        ):
            matches.append((path, text))
    return matches[0] if len(matches) == 1 else None


def _indexed_text_matches(history_root: Path, path: str, text: str) -> bool:
    indexed = _git_read(history_root, "show", f":{path}")
    return indexed is not None and indexed.stdout == text


def _isolated_git_env() -> dict[str, str]:
    """Keep hook Git state out of the independent HEAD checkout."""

    return {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }


def _clean_git(root: Path, env: dict[str, str], *arguments: str) -> str | None:
    result = subprocess.run(
        ["git", *arguments],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result.stdout if result.returncode == 0 else None


def _materialize_head(history_root: Path, snapshot: Path, env: dict[str, str]) -> bool:
    """Create an isolated checkout of the exact source HEAD without hooks."""

    inspected_head = _git_read(history_root, "rev-parse", "--verify", "HEAD")
    head = _clean_git(history_root, env, "rev-parse", "--verify", "HEAD")
    if inspected_head is None or head is None or inspected_head.stdout != head:
        return False
    clone = subprocess.run(
        [
            "git",
            "clone",
            "--local",
            "--shared",
            "--no-checkout",
            "--quiet",
            str(history_root),
            str(snapshot),
        ],
        env=env,
        capture_output=True,
        timeout=30,
    )
    if clone.returncode != 0 or _clean_git(snapshot, env, "rev-parse", "HEAD") != head:
        return False
    for command in (("read-tree", head.strip()), ("checkout-index", "--all")):
        result = subprocess.run(
            ["git", *command], cwd=snapshot, env=env, capture_output=True, timeout=30
        )
        if result.returncode != 0:
            return False
    return True


def _governed_snapshot_paths(
    snapshot: Path, registry: DocumentRegistry
) -> tuple[str, ...] | None:
    listed = _git_read(snapshot, "ls-tree", "-r", "-z", "--name-only", "HEAD")
    if listed is None:
        return None
    return tuple(
        path
        for path in listed.stdout.removesuffix("\0").split("\0")
        if path
        and (snapshot / path).is_file()
        and not (snapshot / path).is_symlink()
        and any(
            _posix_glob_match(target, path)
            for profile in registry.profiles
            for target in profile.targets
        )
    )


def _check_snapshot(snapshot: Path, retained: str) -> bool:
    """Run the existing full admission in a process with clean Git context."""

    try:
        from .archive_assessments import validate_archive_assessments
        from .registry_parsing import load_registry_structure
    except ImportError:
        from archive_assessments import validate_archive_assessments
        from registry_parsing import load_registry_structure
    registry, errors = load_registry_structure(
        snapshot / "docs/99.templates/registry.json"
    )
    if registry is None or errors:
        return False
    paths = _governed_snapshot_paths(snapshot, registry)
    if paths is None:
        return False
    admissions: set[str] = set()
    assessments, removals = validate_archive_assessments(
        registry, paths=paths, root=snapshot, capture_admissions=admissions
    )
    if assessments or retained not in admissions:
        return False
    frozen = validate_frozen_archive_history(
        registry, paths=paths, root=snapshot, admitted_removals=removals
    )
    if frozen:
        return False
    envelopes, _ = assess_archive_envelopes(
        registry,
        paths=paths,
        root=snapshot,
        admitted_removals=removals,
        admitted_capture=frozenset(admissions),
        frozen_findings=frozen,
    )
    return not envelopes


def _committed_capture_admitted(history_root: Path, retained: str) -> bool:
    """Judge immutable HEAD through the ordinary Archive admission path."""

    env = _isolated_git_env()
    try:
        with tempfile.TemporaryDirectory(prefix="archive-head-") as directory:
            snapshot = Path(directory) / "repository"
            if not _materialize_head(history_root, snapshot, env):
                return False
            result = subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--snapshot-check",
                    retained,
                ],
                cwd=snapshot,
                env=env,
                capture_output=True,
                timeout=120,
            )
            return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _merge_parent_row(history_root: Path, retained: str) -> _AssessmentRow | None:
    git_path = _git_read(history_root, "rev-parse", "--git-path", "MERGE_HEAD")
    if git_path is None:
        return None
    path = Path(git_path.stdout.strip())
    try:
        heads = (
            (path if path.is_absolute() else history_root / path)
            .read_text(encoding="ascii")
            .splitlines()
        )
    except (OSError, UnicodeError):
        return None
    if len(heads) != 1 or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", heads[0]) is None:
        return None
    commit = _git_read(history_root, "rev-parse", "--verify", f"{heads[0]}^{{commit}}")
    if commit is None or commit.stdout.strip() != heads[0]:
        return None
    try:
        from .archive_assessments import _AssessmentRow, _catalog_row_at
    except ImportError:
        from archive_assessments import _AssessmentRow, _catalog_row_at

    parent_row = _catalog_row_at(history_root, heads[0], retained)
    return parent_row if isinstance(parent_row, _AssessmentRow) else None


def _pending_inputs_match(
    row: _AssessmentRow,
    registry: DocumentRegistry,
    root: Path,
    history_root: Path,
    paths: tuple[str, ...],
) -> bool:
    task = _task_source(registry, root, paths, row.decision)
    catalog = _catalog_text(root)
    try:
        current_registry = (root / "docs/99.templates/registry.json").read_text(
            encoding="utf-8"
        )
    except (OSError, UnicodeError):
        return False
    head_registry = _git_read(
        history_root, "show", "HEAD:docs/99.templates/registry.json"
    )
    loaded_registry, registry_errors = _parse_registry_text(
        current_registry, source_path="docs/99.templates/registry.json"
    )
    return (
        task is not None
        and catalog is not None
        and _indexed_text_matches(history_root, task[0], task[1])
        and _indexed_text_matches(history_root, README_ARCHIVE_INDEX, catalog)
        and _indexed_text_matches(
            history_root, "docs/99.templates/registry.json", current_registry
        )
        and head_registry is not None
        and head_registry.stdout == current_registry
        and not registry_errors
        and loaded_registry == registry
    )


def _pending_capture_reassessment(
    row: _AssessmentRow,
    *,
    registry: DocumentRegistry,
    root: Path,
    history_root: Path,
    paths: tuple[str, ...],
) -> bool:
    """Keep a committed capture admission during one authorized pending merge."""

    try:
        from .archive_assessments import (
            _AssessmentRow,
            _authorize_action,
            _catalog_row_at,
            _row_problem,
        )
    except ImportError:
        from archive_assessments import (
            _AssessmentRow,
            _authorize_action,
            _catalog_row_at,
            _row_problem,
        )

    previous = _catalog_row_at(history_root, "HEAD", row.retained)
    if (
        not isinstance(previous, _AssessmentRow)
        or previous == row
        or previous.assessment != "invalidated"
        or previous.availability != "retained"
        or previous.hold != row.hold
        or _row_problem(previous, registry.archive_controls["assessment"])
        or _merge_parent_row(history_root, row.retained) != previous
    ):
        return False
    if (
        _authorize_action(
            row,
            previous,
            "assess",
            None,
            registry=registry,
            root=root,
            history_root=history_root,
            paths=paths,
        )
        is not None
    ):
        return False
    return _pending_inputs_match(
        row, registry, root, history_root, paths
    ) and _committed_capture_admitted(history_root, row.retained)


if __name__ == "__main__":
    sys.exit(
        0
        if len(sys.argv) == 3
        and sys.argv[1] == "--snapshot-check"
        and _check_snapshot(Path.cwd(), sys.argv[2])
        else 1
    )
