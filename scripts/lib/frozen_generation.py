"""Resolve the document contract in force when an Archive root was retained."""

from __future__ import annotations

import json
from pathlib import Path

try:
    from .archive_history import _first_retained_commit, _frozen_archive_roots
    from .document_contract_types import Diagnostic, DocumentRegistry
    from .document_path_binding import _posix_glob_match
    from .identity_history import _git_read, _REGISTRY_HISTORY_PATH
    from .registry_parsing import _parse_registry_text
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from archive_history import _first_retained_commit, _frozen_archive_roots
    from document_contract_types import Diagnostic, DocumentRegistry
    from document_path_binding import _posix_glob_match
    from identity_history import _git_read, _REGISTRY_HISTORY_PATH
    from registry_parsing import _parse_registry_text


def _unavailable(registry: DocumentRegistry, path: str) -> Diagnostic:
    return Diagnostic(
        code="DOC_FROZEN_HISTORY_UNAVAILABLE",
        path=path,
        profile=None,
        actual="historical Registry generation unavailable",
        expected="reachable complete Registry and retained-root history",
        contract=registry.human_contract,
        template=None,
        fixable=False,
        message="Frozen document contract generation could not be determined.",
    )


def is_frozen_archive_source(registry: DocumentRegistry, path: str) -> bool:
    """Return whether Registry classifies an Archive payload as frozen."""

    return path.startswith("docs/98.archive/") and any(
        profile.retention_mode == "move-frozen-body"
        and any(_posix_glob_match(target, path) for target in profile.targets)
        for profile in registry.profiles
    )


def _last_pre_cutover_registry(
    root: Path, head_registry: DocumentRegistry
) -> tuple[DocumentRegistry, str | None] | None:
    if head_registry.schema_version == "2.0.0":
        return head_registry, None
    history = _git_read(root, "rev-list", "HEAD", "--", _REGISTRY_HISTORY_PATH)
    if history is None:
        return None
    cutover: str | None = None
    for commit in history.stdout.split():
        blob = _git_read(root, "show", f"{commit}:{_REGISTRY_HISTORY_PATH}")
        if blob is None:
            return None
        try:
            generation = json.loads(blob.stdout)["schema_version"]
        except (json.JSONDecodeError, KeyError, TypeError):
            return None
        if generation in {"4.0.0", "6.0.0"}:
            continue
        if generation == "3.0.0":
            cutover = commit
            continue
        if generation == "2.0.0" and cutover is not None:
            previous, failures = _parse_registry_text(
                blob.stdout, source_path=_REGISTRY_HISTORY_PATH, historical=True
            )
            return (
                (previous, cutover) if previous is not None and not failures else None
            )
        return None
    return None


def frozen_registry_generations(
    registry: DocumentRegistry, *, root: Path, paths: tuple[str, ...]
) -> tuple[dict[str, DocumentRegistry], list[Diagnostic]]:
    """Use each root's first retained Registry; fail if history cannot prove it."""

    roots = _frozen_archive_roots(registry, paths)
    if not roots or registry.schema_version == "2.0.0":
        return {}, []
    shallow = _git_read(root, "rev-parse", "--is-shallow-repository")
    committed = _git_read(root, "show", f"HEAD:{_REGISTRY_HISTORY_PATH}")
    if shallow is None or shallow.stdout.strip() != "false" or committed is None:
        return {}, [_unavailable(registry, path) for path in roots]
    head_registry, errors = _parse_registry_text(
        committed.stdout, source_path=_REGISTRY_HISTORY_PATH, historical=True
    )
    if errors or head_registry is None:
        return {}, [_unavailable(registry, path) for path in roots]

    selected: dict[str, DocumentRegistry] = {}
    diagnostics: list[Diagnostic] = []
    pre_cutover: tuple[DocumentRegistry, str | None] | None = None
    by_commit: dict[str, DocumentRegistry | None] = {}
    before_registry: set[str] = set()
    for retained_root in roots:
        first = _first_retained_commit(root, retained_root)
        if first is None:
            diagnostics.append(_unavailable(registry, retained_root))
            continue
        if not first:
            if registry.schema_version == "6.0.0" and retained_root.startswith(
                "docs/98.archive/completed/"
            ):
                try:
                    from .spec_plan_authority import selected_package_registry
                except ImportError:
                    from spec_plan_authority import selected_package_registry
                try:
                    selected[retained_root] = selected_package_registry(
                        root, root / retained_root
                    )
                except ValueError:
                    diagnostics.append(_unavailable(registry, retained_root))
            else:
                selected[retained_root] = registry
            continue
        if first not in by_commit:
            historical = _git_read(root, "show", f"{first}:{_REGISTRY_HISTORY_PATH}")
            if historical is None:
                by_commit[first] = None
                entry = _git_read(root, "ls-tree", first, "--", _REGISTRY_HISTORY_PATH)
                if entry is not None and not entry.stdout:
                    before_registry.add(first)
            else:
                by_commit[first], failures = _parse_registry_text(
                    historical.stdout,
                    source_path=_REGISTRY_HISTORY_PATH,
                    historical=True,
                )
                if failures:
                    by_commit[first] = None
        historical_registry = by_commit[first]
        if historical_registry is None and first in before_registry:
            # A root may predate the Registry. Prove it precedes the cutover
            # before applying the last complete pre-cutover declaration.
            if pre_cutover is None:
                pre_cutover = _last_pre_cutover_registry(root, head_registry)
            if pre_cutover is not None:
                prior_registry, cutover = pre_cutover
                ancestor = (
                    _git_read(root, "merge-base", first, f"{cutover}^")
                    if cutover is not None
                    else None
                )
                if cutover is None or (
                    ancestor is not None and ancestor.stdout.strip() == first
                ):
                    historical_registry = prior_registry
        if (
            historical_registry is not None
            and historical_registry.schema_version == "6.0.0"
            and retained_root.startswith("docs/98.archive/completed/")
        ):
            try:
                from .spec_plan_authority import selected_package_registry
            except ImportError:
                from spec_plan_authority import selected_package_registry
            try:
                historical_registry = selected_package_registry(
                    root, root / retained_root, first
                )
            except ValueError:
                historical_registry = None
        if historical_registry is None:
            diagnostics.append(_unavailable(registry, retained_root))
        else:
            selected[retained_root] = historical_registry
    return selected, diagnostics
