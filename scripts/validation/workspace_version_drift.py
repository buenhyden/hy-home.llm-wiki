#!/usr/bin/env python3
"""Check active manifest/lock consistency and explicit container image tags."""

from __future__ import annotations

from pathlib import Path
import json
import sys
from workspace_constants import active_stack_roots


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/lib"))


def _read_json(path: Path) -> tuple[dict, str | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return ({}, f"{path.relative_to(ROOT)}: JSON parse failed: {exc}")
    if not isinstance(data, dict):
        return ({}, f"{path.relative_to(ROOT)}: JSON root must be an object")
    return (data, None)


def _validate_node(root: Path) -> list[str]:
    errors: list[str] = []
    package_json = root / "package.json"
    if not package_json.exists():
        return errors
    package, parse_error = _read_json(package_json)
    if parse_error:
        return [parse_error]
    lock_path = root / "package-lock.json"
    if not lock_path.exists():
        errors.append(
            f"{package_json.relative_to(ROOT)}: active Node manifest requires package-lock.json"
        )
    else:
        lock, lock_error = _read_json(lock_path)
        if lock_error:
            errors.append(lock_error)
        else:
            manifest_version = package.get("version")
            lock_version = None
            packages = lock.get("packages")
            if isinstance(packages, dict) and isinstance(packages.get(""), dict):
                lock_version = packages[""].get("version")
            lock_version = lock_version or lock.get("version")
            if manifest_version and lock_version and (manifest_version != lock_version):
                errors.append(
                    f"{lock_path.relative_to(ROOT)}: package version `{lock_version}` does not match package.json `{manifest_version}`"
                )
    return errors


def _validate_docker(root: Path) -> list[str]:
    errors: list[str] = []
    dockerfiles = [
        path
        for path in root.rglob("*")
        if path.name == "Dockerfile" or path.suffix == ".Dockerfile"
    ]
    for path in dockerfiles:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for line_number, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped.upper().startswith("FROM "):
                continue
            image = stripped.split()[1]
            if image in {"scratch"} or image.startswith("$"):
                continue
            if ":" not in image or image.endswith(":latest"):
                errors.append(
                    f"{path.relative_to(ROOT)}:{line_number}: Docker base image must use an explicit non-latest tag"
                )
    return errors


def main() -> int:
    errors: list[str] = []
    roots = active_stack_roots(ROOT)
    if not roots:
        print("Version drift validation passed: no active stack manifests.")
        return 0
    for root in roots:
        errors.extend(_validate_node(root))
        errors.extend(_validate_docker(root))
    if errors:
        print("Version drift validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    names = ", ".join((path.name for path in roots))
    print(f"Version drift validation passed for active roots: {names}")
    return 0
