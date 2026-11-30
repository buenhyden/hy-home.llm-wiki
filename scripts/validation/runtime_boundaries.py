#!/usr/bin/env python3
"""Validate forbidden provider surfaces and thin root-router routing."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime_scan  # noqa: E402
from runtime_scan import (  # noqa: E402
    RETIRED_GOVERNANCE_ROOT,
    RETIRED_ROOTS,
    filesystem_entry_exists,
    validate_common_authority,
)


def validate_forbidden_surfaces(errors: list[str]) -> None:
    """Collect retired harness and provider-surface violations."""

    for rel_path in RETIRED_ROOTS:
        if rel_path == RETIRED_GOVERNANCE_ROOT:
            continue  # validate_common_authority owns its descendant handling.
        if filesystem_entry_exists(runtime_scan.ROOT / rel_path):
            errors.append(f"forbidden harness surface exists: {rel_path}")
    validate_common_authority(errors)


def validate_harness_contract() -> int:
    errors: list[str] = []
    validate_forbidden_surfaces(errors)

    tracked = subprocess.run(
        ["git", "-C", str(runtime_scan.ROOT), "ls-files", "-z"],
        capture_output=True,
        text=True,
        check=False,
    )
    if tracked.returncode != 0:
        errors.append("could not inspect tracked files with git ls-files")
    else:
        for rel_path in tracked.stdout.split("\0"):
            if not (runtime_scan.ROOT / rel_path).exists():
                continue
            path = Path(rel_path)
            if rel_path.startswith(".agents/") and path.name in {
                "progress.md",
                "methodology.md",
            }:
                errors.append(
                    "Stage 00 must not track work-state or methodology instances; "
                    f"found {rel_path}"
                )

    if errors:
        print("Harness contract validation failed:")
        for error in errors:
            print(f"[HARNESS_CONTRACT] {error}")
        return 1
    print("Harness contract validation passed.")
    return 0
