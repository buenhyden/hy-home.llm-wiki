#!/usr/bin/env python3
"""Validate the docs directory, stage, and package topology."""

from __future__ import annotations

from pathlib import Path
from pathlib import PurePosixPath
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from document_contracts import (  # noqa: E402
    _posix_glob_match,
    load_registry,
    resolve_profile,
)
from docs_scan import (  # noqa: E402
    DOCUMENT_CONTRACT_REGISTRY,
    ROOT,
    frontmatter_fields,
)

MACHINE_CONTRACT_DOC_DIRS = frozenset({"docs/99.templates/contracts"})


ALLOWED_DOC_DIRS = [
    "01.requirements",
    "02.architecture",
    "03.specs",
    "05.operations",
    "90.references",
    "98.archive",
    "99.templates",
]


STAGE03_NUMBERED_PACKAGE = re.compile(r"^[0-9]{4}-[a-z0-9][a-z0-9-]*$")


STAGE90_AUDIT_PACKAGE = re.compile(r"^[0-9]{4}-[a-z0-9][a-z0-9-]*$")


STAGE90_DATA_PACKAGE = re.compile(r"^[0-9]{4}-[a-z0-9][a-z0-9-]*$")


STAGE90_RESEARCH_PACKAGE = re.compile(r"^[0-9]{4}-[a-z0-9][a-z0-9-]*$")


FORBIDDEN_DESIGN_DOC_FRONTMATTER_KEYS = {
    "title",
    "owner",
    "layer",
    "status",
    "updated",
    "type",
    "profile",
}


def validate_top_level_docs_structure() -> list[str]:
    errors: list[str] = []
    docs_root = ROOT / "docs"
    actual = {
        child.name
        for child in docs_root.iterdir()
        if child.is_dir() and not child.name.startswith(".")
    }
    allowed = set(ALLOWED_DOC_DIRS)
    extra = actual - allowed
    missing = allowed - actual
    if extra:
        errors.append(f"docs/: unexpected top-level folders {sorted(extra)}")
    if missing:
        errors.append(f"docs/: missing required top-level folders {sorted(missing)}")
    for folder in ALLOWED_DOC_DIRS:
        readme = docs_root / folder / "README.md"
        if not readme.exists():
            errors.append(
                f"docs/{folder}/README.md: required top-level README is missing"
            )
    incidents_readme = docs_root / "05.operations/incidents/README.md"
    if not incidents_readme.is_file():
        errors.append(
            "docs/05.operations/incidents/README.md: required incident router is missing"
        )
    return errors


def validate_design_contract_exception() -> list[str]:
    """Validate root DESIGN.md uses design-token metadata, not document metadata."""
    errors: list[str] = []
    design_doc = ROOT / "DESIGN.md"
    if not design_doc.exists():
        return errors

    rel = design_doc.relative_to(ROOT).as_posix()
    text = design_doc.read_text(encoding="utf-8", errors="ignore")
    fields, frontmatter_error = frontmatter_fields(text)
    if frontmatter_error:
        errors.append(f"{rel}: {frontmatter_error}")
        return errors

    missing = sorted({"version", "name"} - set(fields))
    if missing:
        errors.append(f"{rel}: missing design-token frontmatter fields {missing}")
    forbidden = sorted(set(fields) & FORBIDDEN_DESIGN_DOC_FRONTMATTER_KEYS)
    if forbidden:
        errors.append(f"{rel}: forbidden document frontmatter fields {forbidden}")

    return errors


def validate_stage90_audit_research_package_naming() -> list[str]:
    errors: list[str] = []
    package_roots = (
        (ROOT / "docs/90.references/audits", STAGE90_AUDIT_PACKAGE, "<id>-<slug>"),
        (ROOT / "docs/90.references/data", STAGE90_DATA_PACKAGE, "<id>-<slug>"),
        (ROOT / "docs/90.references/research", STAGE90_RESEARCH_PACKAGE, "<id>-<slug>"),
    )
    for package_root, expected_pattern, example in package_roots:
        if not package_root.exists():
            continue
        for package_dir in sorted(
            path for path in package_root.iterdir() if path.is_dir()
        ):
            rel = package_dir.relative_to(ROOT).as_posix()
            if not expected_pattern.fullmatch(package_dir.name):
                errors.append(
                    f"{rel}/: Stage 90 audit/research package directory must match "
                    f"{example}"
                )
            for report in sorted(package_dir.glob("part-*.md")):
                errors.append(
                    f"{report.relative_to(ROOT)}: Stage 90 package report filenames "
                    "must use the report slug directly, not part-*.md"
                )
    return errors


def authorized_docs_subfolder_patterns() -> list[str]:
    """Derive approved document directories from registered artifact paths."""

    registry_root = DOCUMENT_CONTRACT_REGISTRY.parents[2]
    registry, diagnostics = load_registry(
        DOCUMENT_CONTRACT_REGISTRY,
        repo_root=registry_root,
    )
    if registry is None or diagnostics or registry.topology_controls is None:
        return []

    active_roots = frozenset(registry.topology_controls.active_roots)
    patterns: set[str] = set()
    if "docs/99.templates" in active_roots:
        patterns.update(MACHINE_CONTRACT_DOC_DIRS)

    for profile in registry.profiles:
        artifact_paths = list(profile.targets)
        if profile.template is not None:
            artifact_paths.append(profile.template)
        for artifact_path in artifact_paths:
            active_root = next(
                (
                    root
                    for root in active_roots
                    if artifact_path == root or artifact_path.startswith(f"{root}/")
                ),
                None,
            )
            if active_root is None:
                continue
            parent = PurePosixPath(artifact_path).parent
            while parent.as_posix() != active_root:
                patterns.add(parent.as_posix())
                parent = parent.parent
    return sorted(patterns)


def path_matches_authorized_subfolder(pattern: str, rel_path: str) -> bool:
    return _posix_glob_match(pattern.rstrip("/"), rel_path.rstrip("/"))


def git_tracks_path(rel_path: str) -> bool:
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "--", rel_path],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return False
    return bool(result.stdout.strip())


def directory_state(path: Path) -> str:
    rel = path.relative_to(ROOT).as_posix()
    tracked = git_tracks_path(rel)
    non_empty = any(path.iterdir())
    if tracked and non_empty:
        return "tracked and non-empty"
    if tracked:
        return "tracked"
    if non_empty:
        return "non-empty local-only"
    return "empty local-only"


def validate_numbered_stage_targets() -> list[str]:
    errors: list[str] = []
    requirements_dir = ROOT / "docs/01.requirements"
    if requirements_dir.exists():
        registry_root = DOCUMENT_CONTRACT_REGISTRY.parents[2]
        registry, diagnostics = load_registry(
            DOCUMENT_CONTRACT_REGISTRY,
            repo_root=registry_root,
        )
        if registry is None or diagnostics:
            return [
                "Stage 01 Requirement Package path validation requires a valid "
                "document contract registry"
            ]
        requirement_profile = next(
            (
                profile
                for profile in registry.profiles
                if profile.id == "sdlc:requirement"
            ),
            None,
        )
        if requirement_profile is None:
            return [
                "Stage 01 Requirement Package path validation requires the "
                "registered `sdlc:requirement` profile"
            ]
        for path in sorted(requirements_dir.glob("*.md")):
            if path.name == "README.md":
                continue
            relative_path = path.relative_to(ROOT).as_posix()
            profile, path_diagnostics = resolve_profile(
                registry,
                path=relative_path,
                fields={
                    "type": (
                        f"{requirement_profile.document_type}"
                        f"/{requirement_profile.profile}"
                    )
                },
            )
            if profile is None or path_diagnostics:
                errors.append(
                    f"{relative_path}: Stage 01 Requirement Package filename must "
                    "match the registered `sdlc:requirement` target "
                    f"{list(requirement_profile.targets)}"
                )

    specs_dir = ROOT / "docs/03.specs"
    if specs_dir.exists():
        for path in sorted(specs_dir.iterdir()):
            if not path.is_dir():
                continue
            if not any(path.iterdir()):
                continue
            if not STAGE03_NUMBERED_PACKAGE.fullmatch(path.name):
                errors.append(
                    f"{path.relative_to(ROOT)}: Stage 03 spec package directory "
                    "must match ####-<slug>, for example 0001-user-auth"
                )
    return errors


def validate_docs_subfolder_registry() -> list[str]:
    errors: list[str] = []
    patterns = authorized_docs_subfolder_patterns()
    if not patterns:
        return [
            "scripts/validation/readiness.py: missing document topology configuration"
        ]

    docs_root = ROOT / "docs"
    for path in sorted(
        (child for child in docs_root.rglob("*") if child.is_dir()),
        key=lambda p: p.as_posix(),
    ):
        if path.parent == docs_root:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if any(path_matches_authorized_subfolder(pattern, rel) for pattern in patterns):
            continue
        errors.append(
            f"{rel}/: unauthorized docs subfolder ({directory_state(path)}); "
            "remove it or update the owning document topology contract and adapter"
        )
    return errors
