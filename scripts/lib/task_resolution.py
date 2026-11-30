"""Closed, reviewed same-Task resolution for retained generation-six observations."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Callable


HistoryRows = tuple[list[tuple[str, ...]], dict[tuple[str, ...], int]]
HistoryReader = Callable[[Path | None, Path | None, str | None], HistoryRows | None]


def historical_regular_blob(root: Path, revision: str, relative: str) -> bool:
    """Only a regular file in the exact retained tree can supply authority."""

    listing = subprocess.run(
        ["git", "ls-tree", "-z", "--full-tree", revision, "--", relative],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if listing.returncode:
        return False
    rows = [row for row in listing.stdout.split(b"\0") if row]
    if len(rows) != 1:
        return False
    try:
        metadata, actual = rows[0].split(b"\t", 1)
        mode, kind, _object = metadata.split(b" ", 2)
    except ValueError:
        return False
    return (
        actual.decode("utf-8", errors="replace") == relative
        and mode in {b"100644", b"100755"}
        and kind == b"blob"
    )


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate resolution key")
    return result


def _scope(value: str) -> dict[str, str] | None:
    try:
        parsed = json.loads(value, object_pairs_hook=_unique_pairs)
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, dict) or set(parsed) != {
        "acceptance",
        "reason",
        "review_check",
    }:
        return None
    if any(type(part) is not str or not part.strip() for part in parsed.values()):
        return None
    return parsed


def _git(root: Path, *args: str) -> bytes | None:
    """Read only the selected worktree without ambient Git redirects or replacements."""

    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", *args],
            cwd=root,
            env=environment,
            capture_output=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (
        result.stdout
        if result.returncode == 0 and len(result.stdout) <= 1_000_000
        else None
    )


def _history_rows(
    root: Path | None, path: Path | None, revision: str | None
) -> HistoryRows | None:
    if root is None or path is None or not path.is_relative_to(root):
        return None
    try:
        base = root.resolve(strict=True)
        relative = path.relative_to(root).as_posix()
        if root.absolute() != base or any(
            parent.is_symlink() for parent in (path, *path.parents) if parent != root
        ):
            return None
    except (OSError, ValueError):
        return None
    top = _git(base, "rev-parse", "--show-toplevel")
    shallow = _git(base, "rev-parse", "--is-shallow-repository")
    horizon = _git(
        base,
        "rev-parse",
        "--verify",
        "--end-of-options",
        f"{revision or 'HEAD'}^{{commit}}",
    )
    if (
        top is None
        or top.strip() != str(base).encode()
        or shallow is None
        or shallow.strip() != b"false"
        or horizon is None
        or re.fullmatch(rb"[0-9a-f]{40}", horizon.strip()) is None
    ):
        return None
    history = _git(
        base,
        "rev-list",
        "--reverse",
        "--max-count=513",
        horizon.strip().decode(),
        "--",
        relative,
    )
    if history is None:
        return None
    commits = history.splitlines()
    if (
        not commits
        or len(commits) > 512
        or any(re.fullmatch(rb"[0-9a-f]{40}", oid) is None for oid in commits)
    ):
        return None
    try:
        from .document_projection import _visible_markdown
        from .frontmatter_parsing import parse_frontmatter
        from .task_evidence import _rows, _section
    except ImportError:  # direct scripts/lib import mode
        from document_projection import _visible_markdown
        from frontmatter_parsing import parse_frontmatter
        from task_evidence import _rows, _section
    retained: list[tuple[str, ...]] = []
    first_seen: dict[tuple[str, ...], int] = {}
    for commit_index, oid in enumerate(commits):
        commit = oid.decode()
        tree = _git(base, "ls-tree", "-z", "--full-tree", commit, "--", relative)
        if tree is None:
            return None
        entries = [entry for entry in tree.split(b"\0") if entry]
        if len(entries) != 1:
            return None
        try:
            metadata, actual = entries[0].split(b"\t", 1)
            mode, kind, _ = metadata.split(b" ", 2)
        except ValueError:
            return None
        if (
            mode not in {b"100644", b"100755"}
            or kind != b"blob"
            or actual != relative.encode()
        ):
            return None
        source = _git(base, "show", f"{commit}:{relative}")
        if source is None:
            return None
        try:
            parsed, errors = parse_frontmatter(source.decode("utf-8"), path=relative)
        except UnicodeError:
            return None
        if parsed is None or errors:
            return None
        rows, valid = _rows(
            _section(_visible_markdown(parsed.body), "Verification Evidence"),
            ("Check", "Command or review", "Result", "Evidence"),
        )
        if not valid:
            return None
        observations = [tuple(row) for row in rows]
        current = iter(observations)
        if not all(any(row == prior for row in current) for prior in retained):
            return None
        for observation in observations:
            first_seen.setdefault(observation, commit_index)
        retained = observations
    return retained, first_seen


def _history_state(
    root: Path | None, path: Path | None, revision: str | None
) -> tuple[Path, str, bytes, bytes] | None:
    """Bind one read to a regular path, full history, HEAD, and its horizon."""

    if root is None or path is None or not path.is_relative_to(root):
        return None
    try:
        base = root.resolve(strict=True)
        relative = path.relative_to(root).as_posix()
        if root.absolute() != base or any(
            parent.is_symlink() for parent in (path, *path.parents) if parent != root
        ):
            return None
    except (OSError, ValueError):
        return None
    context = _git(
        base, "rev-parse", "--show-toplevel", "--is-shallow-repository", "HEAD"
    )
    horizon = _git(
        base,
        "rev-parse",
        "--verify",
        "--end-of-options",
        f"{revision or 'HEAD'}^{{commit}}",
    )
    if context is None or horizon is None:
        return None
    lines = context.splitlines()
    if (
        len(lines) != 3
        or lines[0] != str(base).encode()
        or lines[1] != b"false"
        or re.fullmatch(rb"[0-9a-f]{40}", lines[2]) is None
        or re.fullmatch(rb"[0-9a-f]{40}", horizon.strip()) is None
    ):
        return None
    return base, relative, lines[2], horizon.strip()


def invocation_history_reader() -> HistoryReader:
    """Share parsed history only within one Task evaluation while Git stays fixed."""

    first_state: tuple[Path, str, bytes, bytes] | None = None
    retained: HistoryRows | None = None

    def read(
        root: Path | None, path: Path | None, revision: str | None
    ) -> HistoryRows | None:
        nonlocal first_state, retained
        state = _history_state(root, path, revision)
        if state is None or (first_state is not None and state != first_state):
            return None
        if first_state is None:
            history = _history_rows(root, path, revision)
            if history is None or _history_state(root, path, revision) != state:
                return None
            first_state = state
            retained = history
        return retained

    return read


def reviewed_supersession(
    value: str,
    original: str,
    resolution: str,
    expected_acceptance: str | None,
    evidence: dict[str, tuple[str, ...]],
    observations: dict[str, tuple[int, str]],
    mapped: dict[str, list[str]],
    accepted: set[str],
    root: Path | None,
    path: Path | None,
    revision: str | None,
    *,
    history_reader: HistoryReader | None = None,
) -> bool:
    """Verify an explicit later PASS and review without inferring approval from prose."""

    scope = _scope(value)
    if scope is None:
        return False
    acceptance = scope["acceptance"]
    review = scope["review_check"]
    checks = mapped.get(acceptance, ())
    if (
        acceptance not in accepted
        or (expected_acceptance is not None and acceptance != expected_acceptance)
        or len({original, resolution, review}) != 3
        or any(check not in checks for check in (original, resolution, review))
        or any(check not in evidence for check in (original, resolution, review))
    ):
        return False
    old, passed, reviewed = (
        evidence[check] for check in (original, resolution, review)
    )
    if (
        old[2] not in {"FAIL", "DEFER", "NOT_RUN"}
        or passed[2] != "PASS"
        or reviewed[2] != "PASS"
        or not passed[3].strip()
        or not reviewed[3].strip()
        or not (
            observations[original][0]
            < observations[resolution][0]
            < observations[review][0]
        )
    ):
        return False
    history = (history_reader or _history_rows)(root, path, revision)
    if history is None:
        return False
    retained, first_seen = history
    if old not in retained:
        return False
    new_observation = max(first_seen.values(), default=-1) + 1
    if not (
        first_seen[old]
        <= first_seen.get(passed, new_observation)
        <= first_seen.get(reviewed, new_observation)
    ):
        return False
    current = iter(evidence.values())
    return all(any(row == observed for observed in current) for row in retained)
