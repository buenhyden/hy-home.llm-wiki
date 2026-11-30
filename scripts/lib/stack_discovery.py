#!/usr/bin/env python3
"""Shared active-stack discovery helpers for Python validation checks."""

from __future__ import annotations

from pathlib import Path

EXCLUDED_PARTS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "examples",
    "_workspace",
    "coverage",
    "dist",
    "build",
}

STACK_MARKER_NAMES = {
    "package.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "package-lock.json",
    "pyproject.toml",
    "requirements.txt",
    "poetry.lock",
    "Pipfile",
    "go.mod",
    "Cargo.toml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "Gemfile",
    "composer.json",
    "mix.exs",
}


def is_excluded(path: Path, root: Path) -> bool:
    rel = path.relative_to(root)
    if rel.parts and rel.parts[0] in EXCLUDED_PARTS:
        return True
    return path.is_relative_to(root / "docs/99.templates")


def is_dockerfile(path: Path) -> bool:
    return path.name == "Dockerfile" or path.suffix == ".Dockerfile"


def active_stack_manifests(root: Path) -> list[Path]:
    manifests: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file() or is_excluded(path, root):
            continue
        if path.name in STACK_MARKER_NAMES or is_dockerfile(path):
            manifests.append(path)
    return sorted(manifests)


def active_application_manifests(root: Path) -> list[Path]:
    """Return application markers, excluding standalone container definitions."""
    return [
        path for path in active_stack_manifests(root) if path.name in STACK_MARKER_NAMES
    ]


def active_stack_roots(root: Path) -> list[Path]:
    return sorted({path.parent for path in active_stack_manifests(root)})
