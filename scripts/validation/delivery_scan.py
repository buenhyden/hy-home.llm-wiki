#!/usr/bin/env python3
"""Share the workflow file and path primitives the delivery checks build on."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import re

ROOT = Path(__file__).resolve().parents[2]


GITHUB_DIR = ROOT / ".github"


WORKFLOW_DIR = Path(".github/workflows")


METADATA_WORKFLOW_DIR = GITHUB_DIR / "workflows"


SCRIPT_REF_RE = re.compile(r"\b(?:bash|python3?)\s+(scripts/[A-Za-z0-9_./-]+)")


HEREDOC_START_RE = re.compile(
    r"<<-?\s*(?P<quote>['\"]?)(?P<delimiter>[A-Za-z_][A-Za-z0-9_]*)"
    r"(?P=quote)"
)


def repository_path(path: str | Path) -> Path:
    """Resolve a repository-relative delivery resource without changing CWD."""
    return ROOT / path


def iter_runs(job: dict[str, Any]) -> str:
    chunks: list[str] = []
    for step in job.get("steps", []) or []:
        if isinstance(step, dict) and isinstance(step.get("run"), str):
            chunks.append(step["run"])
    return "\n".join(chunks)


def executable_shell_lines(run_text: str) -> list[str]:
    lines: list[str] = []
    heredoc_delimiter: str | None = None
    for raw_line in run_text.splitlines():
        if heredoc_delimiter is not None:
            if raw_line.strip() == heredoc_delimiter:
                heredoc_delimiter = None
            continue
        lines.append(raw_line)
        match = HEREDOC_START_RE.search(raw_line)
        if match is not None:
            heredoc_delimiter = match.group("delimiter")
    return lines
