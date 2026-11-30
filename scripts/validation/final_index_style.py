#!/usr/bin/env python3
"""Read-only lint and format verdict for the exact staged candidate."""

from __future__ import annotations

import os
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path

import profiles
from validation_impact import (
    ImpactError,
    _git,
    index_candidate,
    index_snapshot,
    verify_prepared_index,
)


ARCHIVE_PREFIXES = tuple(
    f"docs/98.archive/{status}/"
    for status in ("completed", "superseded", "retired", "resolved")
)
PRETTIER_SUFFIXES = {
    ".json",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".mts",
    ".cts",
}


def _paths(root: Path) -> list[str]:
    data = _git(
        root, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMRT", "--"
    )
    if data is None:
        raise ImpactError("staged path inventory unavailable")
    paths = [os.fsdecode(raw) for raw in data.split(b"\0") if raw]
    if any("\n" in path or "\r" in path for path in paths):
        raise ImpactError("staged path inventory contains unsupported names")
    return paths


def _all_paths(root: Path) -> list[str]:
    data = _git(root, "ls-files", "-z")
    if data is None:
        raise ImpactError("candidate file inventory unavailable")
    paths = [os.fsdecode(raw) for raw in data.split(b"\0") if raw]
    if any("\n" in path or "\r" in path for path in paths):
        raise ImpactError("candidate file inventory contains unsupported names")
    return paths


def _run(argv: tuple[str, ...], root: Path) -> bool:
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    environment["PROJECT_TEMPLATE_ROOT"] = os.fspath(root)
    try:
        result = subprocess.run(
            argv, cwd=root, env=environment, check=False, timeout=120
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def check(root: Path = profiles.ROOT) -> int:
    prepared = os.environ.get("PROJECT_TEMPLATE_PREPARED_TREE")
    if prepared:
        verify_prepared_index(root, prepared)
        candidate = prepared
        source_context = nullcontext(root)
    else:
        candidate = index_candidate(root)
        source_context = index_snapshot(root, candidate)
    paths = _paths(root)
    if _git(root, "diff", "--cached", "--check", "--") is None:
        print("ERROR: staged whitespace check failed", file=sys.stderr)
        return 1
    with source_context as snapshot:
        changed = set(paths)
        config = {
            ".pre-commit-config.yaml",
            ".ruff.toml",
            ".prettierrc.json",
            ".prettierignore",
            ".editorconfig",
            ".gitattributes",
        }
        all_paths = set(_all_paths(snapshot)) if changed & config else changed
        text_paths = (
            all_paths if changed & {".editorconfig", ".gitattributes"} else changed
        )
        python_scope = (
            all_paths
            if changed & {".pre-commit-config.yaml", ".ruff.toml", ".editorconfig"}
            else changed
        )
        prettier_scope = (
            all_paths
            if changed
            & {
                ".pre-commit-config.yaml",
                ".prettierrc.json",
                ".prettierignore",
                ".editorconfig",
            }
            else changed
        )
        python_paths: list[str] = []
        prettier_paths: list[str] = []
        for path in sorted(text_paths | python_scope | prettier_scope):
            if path.startswith(ARCHIVE_PREFIXES):
                continue
            source = snapshot / path
            if not source.exists():
                continue
            if source.is_symlink() or not source.is_file():
                raise ImpactError("staged candidate contains unsafe file type")
            content = source.read_bytes()
            if path in text_paths and b"\0" not in content:
                try:
                    content.decode("utf-8")
                except UnicodeError:
                    pass
                else:
                    if b"\r" in content or (
                        content
                        and not content.endswith(b"\n")
                        or content.endswith(b"\n\n")
                    ):
                        print(
                            f"ERROR: staged text line endings or EOF: {path}",
                            file=sys.stderr,
                        )
                        return 1
                    if any(
                        line.endswith((b" ", b"\t")) for line in content.split(b"\n")
                    ):
                        print(
                            f"ERROR: staged trailing whitespace: {path}",
                            file=sys.stderr,
                        )
                        return 1
            if path in python_scope and path.endswith(".py"):
                python_paths.append(path)
            if path in prettier_scope and source.suffix in PRETTIER_SUFFIXES:
                prettier_paths.append(path)
        if python_paths:
            pinned = profiles._pinned_ruff_version(snapshot)
            local = profiles._local_ruff_version()
            command = (
                profiles._pinned_ruff_command(pinned, local)
                if pinned is not None
                else None
            )
            if command is None:
                print(
                    "ERROR: pinned Ruff is required for staged Python format",
                    file=sys.stderr,
                )
                return 1
            if not _run((*command, "format", "--check", "--", *python_paths), snapshot):
                return 1
        if prettier_paths:
            binary = profiles.validation_prettier.pinned_binary(snapshot)
            if binary is None:
                print(
                    "ERROR: pinned Prettier is required for staged source format",
                    file=sys.stderr,
                )
                return 1
            if not _run((binary, "--check", "--", *prettier_paths), snapshot):
                return 1
    if prepared:
        verify_prepared_index(root, candidate)
    elif index_candidate(root) != candidate:
        raise ImpactError("Git index changed during final style validation")
    print(f"final-index-style: PASS ({len(paths)} staged paths, candidate {candidate})")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(check())
    except (ImpactError, OSError) as exc:
        print(f"ERROR: final index style unavailable: {exc}", file=sys.stderr)
        raise SystemExit(1)
