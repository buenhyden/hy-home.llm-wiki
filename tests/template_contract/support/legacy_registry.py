"""Resolve a real retained generation-four Registry for synthetic histories."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import subprocess


@lru_cache(maxsize=8)
def generation_four_registry(root: Path) -> str:
    """Use the newest reachable regular Registry4 blob, even after adoption."""

    path = "docs/99.templates/registry.json"
    revisions = subprocess.run(
        ["git", "rev-list", "HEAD", "--", path],
        cwd=root,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.splitlines()
    for revision in revisions:
        kind = subprocess.run(
            ["git", "cat-file", "-t", f"{revision}:{path}"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        if kind.returncode or kind.stdout.strip() != "blob":
            continue
        source = subprocess.run(
            ["git", "show", f"{revision}:{path}"],
            cwd=root,
            check=True,
            text=True,
            capture_output=True,
        ).stdout
        try:
            if json.loads(source).get("schema_version") == "4.0.0":
                return source
        except (ValueError, AttributeError):
            continue
    raise AssertionError("reachable generation-four Registry is unavailable")
