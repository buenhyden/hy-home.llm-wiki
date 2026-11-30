"""Retained execution-start history for legacy Task summaries."""

from __future__ import annotations

from pathlib import Path
import subprocess

try:
    from .frontmatter_parsing import parse_frontmatter
except ImportError:
    from frontmatter_parsing import parse_frontmatter


def retained_execution_start(
    root: Path, task: Path, revision: str | None = None
) -> bool | None:
    """Return a retained start, or None when required history is unavailable."""

    try:
        from .task_evidence import effective_task, historical_regular_blob
    except ImportError:
        from task_evidence import effective_task, historical_regular_blob
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if shallow.returncode or shallow.stdout.strip() != "false":
        return None
    relative = task.relative_to(root).as_posix()
    history = subprocess.run(
        ["git", "rev-list", revision or "HEAD", "--", relative],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if history.returncode:
        return None
    for revision in history.stdout.splitlines():
        if not historical_regular_blob(root, revision, relative):
            return None
        source = subprocess.run(
            ["git", "show", f"{revision}:{relative}"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        if source.returncode:
            return None
        parsed, errors = parse_frontmatter(source.stdout, path=relative)
        if parsed is None or errors:
            return None
        status = parsed.fields.get("status")
        state = (
            status.value if status is not None else effective_task(source.stdout).state
        )
        if state in {"in-progress", "blocked", "completed"}:
            return True
    return False


def had_retained_execution_start(root: Path, task: Path) -> bool:
    """Legacy boolean summary of retained execution history."""
    return retained_execution_start(root, task) is True
