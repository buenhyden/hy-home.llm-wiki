#!/usr/bin/env python3
"""Read-only, pinned Prettier validation of tracked source files."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import BinaryIO


ARG_BUDGET = 32 * 1024
TIMEOUT_SECONDS = 5.0
FORMATTABLE_PATTERNS = (
    "*.json",
    "*.js",
    "*.jsx",
    "*.ts",
    "*.tsx",
    "*.mjs",
    "*.cjs",
    "*.mts",
    "*.cts",
)
ARCHIVE_PREFIXES = tuple(
    f"docs/98.archive/{status}/"
    for status in ("completed", "superseded", "retired", "resolved")
)


def pinned_version(root: Path) -> str | None:
    """Read the enforcement version from the existing local hook authority."""
    try:
        text = (root / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    match = re.search(
        r"repo:\s*https://github\.com/rbubley/mirrors-prettier"
        r"(?:\.git)?\s*\n(?:\s*#.*\n)*\s*rev:\s*v([0-9][0-9A-Za-z.\-]*)",
        text,
    )
    return match.group(1) if match else None


def installed_version(binary: str) -> str | None:
    try:
        probe = subprocess.run(
            (binary, "--version"),
            capture_output=True,
            text=True,
            check=False,
            timeout=TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    version = probe.stdout.strip()
    return (
        version
        if probe.returncode == 0 and re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", version)
        else None
    )


def pinned_binary(root: Path) -> str | None:
    binary = shutil.which("prettier")
    expected = pinned_version(root)
    if binary is None or expected is None:
        return None
    return binary if installed_version(binary) == expected else None


def _tracked_paths(root: Path, stdin: BinaryIO) -> list[str] | None:
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("GIT_")
    }
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    try:
        inventory = subprocess.run(
            ("git", "ls-files", "-z", "--", *FORMATTABLE_PATTERNS),
            cwd=root,
            env=environment,
            stdin=stdin,
            capture_output=True,
            check=False,
            timeout=TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if inventory.returncode != 0:
        return None
    paths = [path for path in inventory.stdout.split(b"\0") if path]
    if any(b"\r" in path or b"\n" in path for path in paths):
        return None
    return [
        decoded
        for path in paths
        if not (decoded := os.fsdecode(path)).startswith(ARCHIVE_PREFIXES)
    ]


def _batches(paths: list[str]) -> list[tuple[str, ...]] | None:
    prefix = ("--check", "--")
    prefix_size = sum(len(os.fsencode(arg)) + 1 for arg in prefix)
    batches: list[tuple[str, ...]] = []
    current: list[str] = []
    size = prefix_size
    for path in paths:
        path_size = len(os.fsencode(path)) + 1
        if prefix_size + path_size > ARG_BUDGET:
            return None
        if current and size + path_size > ARG_BUDGET:
            batches.append((*prefix, *current))
            current = []
            size = prefix_size
        current.append(path)
        size += path_size
    if current:
        batches.append((*prefix, *current))
    return batches


def _applicable_paths(binary: str, root: Path, paths: list[str]) -> list[str] | None:
    """Ask the pinned formatter which tracked files its ignore rules admit."""
    applicable: list[str] = []
    for path in paths:
        safe_path = f"./{path}" if path.startswith("-") else path
        try:
            probe = subprocess.run(
                (binary, "--file-info", safe_path),
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
                timeout=TIMEOUT_SECONDS,
            )
            info = json.loads(probe.stdout) if probe.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired, ValueError):
            return None
        if not isinstance(info, dict) or type(info.get("ignored")) is not bool:
            return None
        if not info["ignored"]:
            if not isinstance(info.get("inferredParser"), str):
                return None
            applicable.append(path)
    return applicable


def run_check(*, root: Path, stdin: BinaryIO) -> int:
    """Check the tracked hook corpus without writing or fetching packages."""
    binary = pinned_binary(root)
    if binary is None:
        print("ERROR: pinned Prettier is unavailable.", file=sys.stderr)
        return 1
    paths = _tracked_paths(root, stdin)
    if paths is None:
        print("ERROR: tracked Prettier inventory is unavailable.", file=sys.stderr)
        return 1
    paths = _applicable_paths(binary, root, paths)
    if paths is None:
        print("ERROR: pinned Prettier applicability is unavailable.", file=sys.stderr)
        return 1
    batches = _batches(paths)
    if batches is None:
        print("ERROR: tracked Prettier path exceeds argument budget.", file=sys.stderr)
        return 1
    if not batches:
        print("prettier-format-check: not-applicable (no tracked source files)")
        return 0
    for batch in batches:
        try:
            status = subprocess.run(
                (binary, *batch),
                cwd=root,
                stdin=stdin,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            ).returncode
        except OSError:
            status = 1
        if status != 0:
            print("ERROR: pinned Prettier format check failed.", file=sys.stderr)
            return 1
    print(f"Prettier format check passed ({len(paths)} tracked candidates).")
    return 0
