"""Registry loading, validation composition, and profile resolution."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

try:
    from .document_contract_types import (
        Diagnostic,
        DocumentProfile,
        DocumentRegistry,
        ScalarValue,
    )
    from .document_path_binding import _posix_glob_match
    from .registry_parsing import (
        _registry_diagnostic,
        _registry_source_diagnostics,
        load_registry_structure,
    )
    from .registry_validation import validate_registry, validate_registry_for_paths
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import (
        Diagnostic,
        DocumentProfile,
        DocumentRegistry,
        ScalarValue,
    )
    from document_path_binding import _posix_glob_match
    from registry_parsing import (
        _registry_diagnostic,
        _registry_source_diagnostics,
        load_registry_structure,
    )
    from registry_validation import validate_registry, validate_registry_for_paths


def load_registry(
    path: Path, *, repo_root: Path
) -> tuple[DocumentRegistry | None, list[Diagnostic]]:
    """Load and fully self-validate a document-contract registry."""

    registry, diagnostics = load_registry_structure(path)
    if registry is None:
        return None, diagnostics
    diagnostics = validate_registry(registry, repo_root=repo_root)
    if diagnostics:
        return None, _registry_source_diagnostics(
            diagnostics,
            source_path=str(path),
        )
    return registry, []


def load_registry_for_paths(
    path: Path,
    *,
    repo_root: Path,
    paths: list[str],
) -> tuple[DocumentRegistry | None, list[Diagnostic]]:
    """Load global registry logic and selected-path filesystem dependencies."""

    registry, diagnostics = load_registry_structure(path)
    if registry is None:
        return None, diagnostics
    diagnostics = validate_registry_for_paths(
        registry,
        repo_root=repo_root,
        paths=paths,
    )
    if diagnostics:
        return None, _registry_source_diagnostics(
            diagnostics,
            source_path=str(path),
        )
    return registry, []


def resolve_profile(
    registry: DocumentRegistry,
    *,
    path: str,
    fields: Mapping[str, ScalarValue | str],
) -> tuple[DocumentProfile | None, list[Diagnostic]]:
    """Resolve a profile from path plus the composite `family/kind` classifier."""

    document_type = fields.get("type")
    if document_type is None:
        return None, [
            _registry_diagnostic(
                "REG_MISSING_PROFILE_IDENTITY",
                path=path,
                actual=sorted(fields),
                expected=["type"],
                message="Profile resolution requires the composite type classifier.",
            )
        ]
    document_type_value = (
        document_type if isinstance(document_type, str) else document_type.value
    )
    family, separator, kind = document_type_value.partition("/")
    candidates = (
        [
            profile
            for profile in registry.profiles
            if (profile.authored_type or f"{profile.document_type}/{profile.profile}")
            == document_type_value
        ]
        if separator
        else []
    )
    if not candidates:
        return None, [
            _registry_diagnostic(
                "REG_UNKNOWN_PROFILE",
                path=path,
                actual=document_type_value,
                expected="registered family/kind classifier",
                message="Document type classifier is not a registered family/kind pair.",
            )
        ]
    matches = [
        profile
        for profile in candidates
        if any(_posix_glob_match(target, path) for target in profile.targets)
    ]
    if not matches:
        return None, [
            _registry_diagnostic(
                "REG_PROFILE_PATH_MISMATCH",
                path=path,
                actual=document_type_value,
                expected=[target for item in candidates for target in item.targets],
                message="Document path is not allowed for the selected profile.",
            )
        ]
    if len(matches) > 1:
        return None, [
            _registry_diagnostic(
                "REG_AMBIGUOUS_PROFILE",
                path=path,
                actual=[item.id for item in matches],
                expected="one matching profile",
                message="Document path and metadata resolve to multiple profiles.",
            )
        ]
    return matches[0], []


__all__ = ("load_registry", "load_registry_for_paths", "resolve_profile")
