#!/usr/bin/env python3
"""Validate active Dockerfiles and compose files when a stack declares them."""

from __future__ import annotations

from pathlib import Path
import os
import shutil
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/validation"))

from workspace_constants import ROOT, active_stack_manifests  # noqa: E402


def _active_dockerfiles(root: Path) -> list[Path]:
    dockerfiles: list[Path] = []
    for path in active_stack_manifests(root):
        if path.name != "Dockerfile" and path.suffix != ".Dockerfile":
            continue
        try:
            mode = path.lstat().st_mode
        except OSError:
            continue
        if stat.S_ISREG(mode):
            dockerfiles.append(path)
    return dockerfiles


def _command_available(command: str) -> bool:
    return shutil.which(command) is not None


def _containers() -> int:
    failures = 0
    print("=== Container Security Validation ===")
    trivy_available = _command_available("trivy")
    dockerfiles = _active_dockerfiles(ROOT)
    for dockerfile in dockerfiles:
        relative = dockerfile.relative_to(ROOT).as_posix()
        if trivy_available:
            print(f"[ Config ] Checking {relative}...")
            try:
                result = subprocess.run(
                    [
                        "trivy",
                        "config",
                        "--severity",
                        "HIGH,CRITICAL",
                        "--exit-code",
                        "1",
                        str(dockerfile),
                    ],
                    check=False,
                )
            except OSError:
                result = None
            if result is not None and result.returncode == 0:
                print(f"  ✅ {relative}: Dockerfile config OK")
            else:
                print(
                    "  ❌ FAIL: High-severity Dockerfile misconfiguration "
                    f"found in {relative}."
                )
                failures += 1
        else:
            print(
                "  ❌ FAIL: Trivy is required for Dockerfile config scan "
                f"for {relative}."
            )
            failures += 1
    if not dockerfiles:
        print("  ✅ Container config scan: not required; no active Dockerfiles.")
    else:
        print(f"  ℹ️ Scanned or checked {len(dockerfiles)} Dockerfile(s).")

    images = os.environ.get("CONTAINER_IMAGES", "").split()
    if not images:
        print(
            "  ✅ Image vulnerability scan: not required; set CONTAINER_IMAGES "
            "with explicit non-latest tags to scan built images."
        )
    for image in images:
        if image.endswith(":latest") or ":" not in image:
            print(
                f"  ❌ FAIL: Container image '{image}' must use an explicit "
                "non-latest tag."
            )
            failures += 1
            continue
        print(f"[ Scan ] Checking {image}...")
        if trivy_available:
            try:
                result = subprocess.run(
                    [
                        "trivy",
                        "image",
                        "--severity",
                        "HIGH,CRITICAL",
                        "--exit-code",
                        "1",
                        image,
                    ],
                    check=False,
                )
            except OSError:
                result = None
            if result is not None and result.returncode == 0:
                print(f"  ✅ {image}: OK")
            else:
                print(f"  ❌ FAIL: High-severity vulnerabilities found in {image}.")
                failures += 1
        else:
            print(f"  ❌ FAIL: Trivy is required to scan {image}.")
            failures += 1
    print()
    if failures:
        print(f"❌ Container validation FAILED with {failures} issues.")
        return 1
    print("✅ All applicable container validations passed.")
    return 0
