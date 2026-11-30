"""Retained P02 declaration for historical and release boundary tests."""

from __future__ import annotations

import json
import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REGISTRY_PATH = "docs/99.templates/registry.json"


def _git(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return None
    return result.stdout if result.returncode == 0 else None


@lru_cache(maxsize=8)
def _retained_registry_text(root: Path, head: str) -> str:
    history = _git(root, "rev-list", head, "--", REGISTRY_PATH)
    if history is None:
        raise RuntimeError("retained Registry history is unavailable")
    for revision in history.splitlines():
        listing = _git(root, "ls-tree", "--full-tree", revision, "--", REGISTRY_PATH)
        if listing is None:
            continue
        fields = listing.rstrip("\n").split("\t", 1)
        if len(fields) != 2 or fields[1] != REGISTRY_PATH:
            continue
        metadata = fields[0].split()
        if len(metadata) != 3 or metadata[:2] not in (
            ["100644", "blob"],
            ["100755", "blob"],
        ):
            continue
        source = _git(root, "show", f"{revision}:{REGISTRY_PATH}")
        if source is None:
            continue
        try:
            registry = json.loads(source)
        except json.JSONDecodeError:
            continue
        if not isinstance(registry, dict):
            continue
        controls = registry.get("lifecycle_controls")
        if isinstance(controls, dict) and "profile_migrations" in controls:
            return source
    raise RuntimeError(
        "no retained profile migration Registry blob is reachable from HEAD"
    )


def retained_registry(root: Path = ROOT) -> dict:
    head = _git(root, "rev-parse", "HEAD")
    if head is None:
        raise RuntimeError("Registry HEAD is unavailable")
    return json.loads(_retained_registry_text(root, head.strip()))


def retained_migration_row(root: Path = ROOT) -> dict:
    return retained_registry(root)["lifecycle_controls"]["profile_migrations"][0]
