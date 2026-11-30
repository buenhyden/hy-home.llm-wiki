"""Repository-aware invariants for parsed document Registries."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
import re

try:
    from .document_contract_types import *
    from .document_path_binding import *
    from .registry_parsing import _registry_diagnostic
    from .registry_profile_parsing import (
        _valid_identity_prefixes,
        _validate_lifecycle_extensions,
    )
    from .registry_archive_parsing import _validate_archive_controls
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *
    from document_path_binding import *
    from registry_parsing import _registry_diagnostic
    from registry_profile_parsing import (
        _valid_identity_prefixes,
        _validate_lifecycle_extensions,
    )
    from registry_archive_parsing import _validate_archive_controls


def _validate_registry(
    registry: DocumentRegistry,
    *,
    repo_root: Path,
    selected_paths: frozenset[str] | None = None,
) -> list[Diagnostic]:
    """Validate Registry invariants and repository-relative references."""

    diagnostics: list[Diagnostic] = []

    def contained(relative: PurePosixPath) -> bool:
        return _contained_without_symlinks(repo_root, relative)

    def is_file(relative: PurePosixPath) -> bool:
        return (repo_root / relative).is_file()

    def is_dir(relative: PurePosixPath) -> bool:
        return (repo_root / relative).is_dir()

    def add(
        code: str,
        *,
        actual: object | None,
        expected: object | None,
        message: str,
        profile: DocumentProfile | None = None,
    ) -> None:
        diagnostics.append(
            _registry_diagnostic(
                code,
                path="<registry>",
                actual=actual,
                expected=expected,
                message=message,
                profile=profile.id if profile else None,
                template=profile.template if profile else None,
            )
        )

    if registry.schema_version not in {"2.0.0", "3.0.0", "4.0.0", "6.0.0"}:
        add(
            "REG_INVALID_ENUM",
            actual=registry.schema_version,
            expected=["2.0.0", "3.0.0", "4.0.0", "6.0.0"],
            message="Unsupported registry schema version.",
        )
    if (registry.schema_version in {"3.0.0", "4.0.0", "6.0.0"}) != (
        registry.archive_controls is not None
    ):
        add(
            "REG_INVALID_ARCHIVE_CONTROL",
            actual=registry.archive_controls,
            expected="archive_controls exactly for Registry generations 3.0.0, 4.0.0 and 6.0.0",
            message="Archive controls and Registry generation do not match.",
        )
    if registry.archive_controls is not None:
        _validate_archive_controls(registry, repo_root, add)
    if registry.schema_version == "6.0.0":
        expected_edges = {
            "draft": ("in-review", "approved", "cancelled"),
            "in-review": ("approved", "cancelled", "superseded"),
            "approved": ("in-review", "cancelled", "superseded"),
            "cancelled": (),
            "superseded": (),
        }
        for owner in ("sdlc:spec", "sdlc:plan"):
            profile = next(
                (item for item in registry.profiles if item.id == owner), None
            )
            if (
                profile is None
                or tuple(profile.allowed_statuses) != tuple(expected_edges)
                or {key: tuple(value) for key, value in profile.transitions.items()}
                != expected_edges
            ):
                add(
                    "REG_INVALID_SPEC_PLAN_AUTHORITY",
                    actual=owner if profile is None else dict(profile.transitions),
                    expected=expected_edges,
                    message="Generation-6 Spec and Plan authority graph must be exact.",
                    profile=profile,
                )
    stable_controls = (
        registry.topology_controls,
        registry.identity_controls,
    )
    if any(control is not None for control in stable_controls) and not all(
        control is not None for control in stable_controls
    ):
        add(
            "REG_INVALID_TOPOLOGY_CONTROL",
            actual="partial stable identity controls",
            expected="all stable identity controls present together",
            message="Stable identity controls must be registered as one closed set.",
        )
    if all(control is not None for control in stable_controls):
        topology = registry.topology_controls
        identity = registry.identity_controls
        assert topology is not None and identity is not None
        if (
            topology.active_roots != STABLE_ACTIVE_ROOTS
            or topology.forbid_date_paths is not True
            or topology.date_path_exceptions != STABLE_DATE_PATH_EXCEPTIONS
        ):
            add(
                "REG_INVALID_TOPOLOGY_CONTROL",
                actual=topology,
                expected={
                    "active_roots": list(STABLE_ACTIVE_ROOTS),
                    "forbid_date_paths": True,
                    "date_path_exceptions": list(STABLE_DATE_PATH_EXCEPTIONS),
                },
                message="Topology controls must match the frozen Stage 99 contract.",
            )
        if (
            identity.declaration_key != "artifact_id"
            or identity.component_keys != STABLE_COMPONENT_KEYS
            or identity.excluded_roots != STABLE_EXCLUDED_ROOTS
            or identity.uniqueness_scope != "component-owner"
            or identity.path_identity_match is not True
        ):
            add(
                "REG_INVALID_IDENTITY_CONTROL",
                actual=identity,
                expected={
                    "declaration_key": "artifact_id",
                    "component_keys": list(STABLE_COMPONENT_KEYS),
                    "excluded_roots": list(STABLE_EXCLUDED_ROOTS),
                    "uniqueness_scope": "component-owner",
                    "path_identity_match": True,
                },
                message="Artifact identity controls must match the frozen Stage 99 contract.",
            )
        owner_prefixes = {
            prefix
            for profile in registry.profiles
            for key, prefix in profile.stable_identity.prefixes.items()
            if key == "artifact_id"
            and "artifact_id" not in profile.stable_identity.identity_forms
        }
        unknown_high_water = set(identity.issued_high_water) - owner_prefixes
        current_maxima: dict[str, int] = {}
        artifact_line = re.compile(
            r'^artifact_id:\s*"?(?P<prefix>[A-Z]+)-(?P<number>[0-9]{4})'
        )
        docs_root = repo_root / "docs"
        if docs_root.is_dir():
            for path in sorted(docs_root.rglob("*.md")):
                if path.is_symlink() or not path.is_file():
                    continue
                try:
                    lines = path.read_text(encoding="utf-8").splitlines()
                except (OSError, UnicodeError):
                    continue
                for line in lines[:40]:
                    match = artifact_line.match(line)
                    if match is None:
                        continue
                    prefix = match.group("prefix")
                    number = int(match.group("number"))
                    current_maxima[prefix] = max(current_maxima.get(prefix, 0), number)
                    break
        below_current = {
            prefix: maximum
            for prefix, maximum in current_maxima.items()
            if maximum > identity.issued_high_water.get(prefix, 0)
        }
        if unknown_high_water or below_current:
            add(
                "REG_INVALID_IDENTITY_HIGH_WATER",
                actual={
                    "unknown_prefixes": sorted(unknown_high_water),
                    "below_current": below_current,
                },
                expected=(
                    "registered owner prefixes with values at least as high as "
                    "every current issued artifact"
                ),
                message="Issued identity high-water does not cover current registered owners.",
            )
    if not _lexical_root_without_symlinks(repo_root):
        add(
            "REG_UNSAFE_PATH",
            actual=str(repo_root),
            expected="absolute lexical repository root without symlink components",
            message="Repository root or one of its lexical ancestors is a symlink.",
        )
    if set(registry.family_contracts) != set(registry.types):
        add(
            "REG_INVALID_FAMILY_CONTRACTS",
            actual=sorted(registry.family_contracts),
            expected=list(registry.types),
            message="Family-contract keys must exactly match registered document types.",
        )
    for authority in (
        registry.policy_authority,
        registry.human_contract,
        *registry.family_contracts.values(),
    ):
        authority_path = _normalized_repo_path(authority)
        if authority_path is None or not contained(authority_path):
            add(
                "REG_UNSAFE_PATH",
                actual=authority,
                expected="normalized repository-relative POSIX path without symlinks",
                message="Registry authority path is unsafe.",
            )
        elif not is_file(authority_path):
            add(
                "REG_MISSING_AUTHORITY",
                actual=authority,
                expected="existing regular repository file",
                message="Registry authority path does not exist.",
            )
    expected_canonical_keys = (
        LEGACY_CANONICAL_KEYS if registry.schema_version == "2.0.0" else CANONICAL_KEYS
    )
    if registry.canonical_key_order != expected_canonical_keys or len(
        set(registry.canonical_key_order)
    ) != len(registry.canonical_key_order):
        add(
            "REG_INVALID_KEY_ORDER",
            actual=list(registry.canonical_key_order),
            expected=list(expected_canonical_keys),
            message="Canonical Frontmatter key order is invalid.",
        )
    if (
        not registry.types
        or len(set(registry.types)) != len(registry.types)
        or not set(registry.types).issubset(DOCUMENT_TYPES)
    ):
        add(
            "REG_INVALID_ENUM",
            actual=list(registry.types),
            expected=sorted(DOCUMENT_TYPES),
            message="Registry document types contain an invalid enum value.",
        )

    ids: set[str] = set()
    identities: set[tuple[str, str]] = set()
    profiles_by_id = {profile.id: profile for profile in registry.profiles}
    for profile in registry.profiles:
        profile_is_selected = selected_paths is None or any(
            _posix_glob_match(target, path)
            for target in profile.targets
            for path in selected_paths
        )
        if profile.id in ids:
            add(
                "REG_DUPLICATE_PROFILE_ID",
                actual=profile.id,
                expected="unique profile ID",
                message="Registry profile IDs must be unique.",
                profile=profile,
            )
        ids.add(profile.id)
        identity = (profile.document_type, profile.profile)
        expected_id = f"{profile.document_type}:{profile.profile}"
        if profile.id != expected_id:
            add(
                "REG_INVALID_PROFILE_ID",
                actual=profile.id,
                expected=expected_id,
                message="Profile ID must equal its type/profile composite identity.",
                profile=profile,
            )
        if identity in identities:
            add(
                "REG_DUPLICATE_PROFILE_IDENTITY",
                actual=list(identity),
                expected="unique type/profile identity",
                message="Registry type/profile identities must be unique.",
                profile=profile,
            )
        identities.add(identity)
        if profile.document_type not in registry.types:
            add(
                "REG_INVALID_ENUM",
                actual=profile.document_type,
                expected=list(registry.types),
                message="Profile type is not registered.",
                profile=profile,
            )
        if profile.exception_class not in EXCEPTION_CLASSES:
            add(
                "REG_INVALID_ENUM",
                actual=profile.exception_class,
                expected=sorted(EXCEPTION_CLASSES),
                message="Profile exception class is invalid.",
                profile=profile,
            )
        if profile.retention_mode not in RETENTION_MODES:
            add(
                "REG_INVALID_ENUM",
                actual=profile.retention_mode,
                expected=sorted(RETENTION_MODES),
                message="Profile retention mode is invalid.",
                profile=profile,
            )
        if not profile.targets:
            add(
                "REG_INVALID_SHAPE",
                actual=[],
                expected="at least one target pattern",
                message="Profile must declare a target pattern.",
                profile=profile,
            )
        for index, target in enumerate(profile.targets):
            if target.endswith("/"):
                add(
                    "REG_INVALID_TARGET",
                    actual=target,
                    expected="normalized file-like path pattern, not a directory",
                    message="Target patterns must identify files.",
                    profile=profile,
                )
                continue
            target_path = _normalized_repo_path(target)
            if target_path is None:
                add(
                    "REG_UNSAFE_PATH",
                    actual=target,
                    expected="normalized repository-relative POSIX target pattern",
                    message="Target pattern path is unsafe.",
                    profile=profile,
                )
                continue
            if not _valid_double_star_segments(target):
                add(
                    "REG_INVALID_TARGET",
                    actual=target,
                    expected="** only as a complete path segment",
                    message="Recursive target wildcards must occupy a complete segment.",
                    profile=profile,
                )
                continue
            if (
                "*" not in target
                and "?" not in target
                and "[" not in target
                and is_dir(target_path)
            ) or "." not in target_path.name:
                add(
                    "REG_INVALID_TARGET",
                    actual=target,
                    expected="normalized file-like path pattern, not a directory",
                    message="Target patterns must identify files.",
                    profile=profile,
                )
                continue
            static_root = _target_static_root(target)
            static_prefix = _target_static_prefix(target)
            if not contained(static_prefix):
                add(
                    "REG_UNSAFE_PATH",
                    actual=target,
                    expected="contained static target prefix without symlinks",
                    message="Target static prefix is unsafe.",
                    profile=profile,
                )
                continue
            target_is_selected = selected_paths is None or any(
                _posix_glob_match(target, path) for path in selected_paths
            )
            has_glob = any(marker in target for marker in "*?[")
            if target_is_selected and not has_glob and not is_dir(static_root):
                add(
                    "REG_MISSING_TARGET",
                    actual=target,
                    expected="exact target with an existing parent directory",
                    message="Exact target parent directory does not exist.",
                    profile=profile,
                )
            for earlier in profile.targets[:index]:
                if _target_patterns_overlap(earlier, target):
                    add(
                        "REG_AMBIGUOUS_TARGET",
                        actual=[earlier, target],
                        expected="disjoint target patterns within one profile",
                        message="One profile contains overlapping target patterns.",
                        profile=profile,
                    )

        key_groups = (
            profile.required_keys,
            profile.optional_keys,
            profile.forbidden_keys,
        )
        all_keys = [key for group in key_groups for key in group]
        if len(all_keys) != len(set(all_keys)) or not set(all_keys).issubset(
            CANONICAL_KEYS
        ):
            add(
                "REG_INVALID_KEY_ORDER",
                actual=all_keys,
                expected=list(CANONICAL_KEYS),
                message="Profile key sets overlap or include unknown keys.",
                profile=profile,
            )
        stable_identity_keys = profile.stable_identity.keys
        profile_keys = set(profile.required_keys) | set(profile.optional_keys)
        if (
            not set(stable_identity_keys).issubset(profile_keys)
            or not _valid_identity_prefixes(
                stable_identity_keys,
                profile.stable_identity.prefixes,
                profile.stable_identity.identity_forms,
            )
            or (
                profile.stable_identity.kind in {"package", "artifact", "component"}
                and not stable_identity_keys
            )
            or (
                profile.stable_identity.kind in {"path", "native"}
                and stable_identity_keys
            )
            or (
                profile.stable_identity.path_number_source == "none"
                and profile.stable_identity.kind not in {"path", "native"}
            )
            or (
                profile.stable_identity.path_number_source != "none"
                and profile.stable_identity.kind in {"path", "native"}
            )
        ):
            add(
                "REG_INVALID_IDENTITY_CONTROL",
                actual={
                    "kind": profile.stable_identity.kind,
                    "keys": list(stable_identity_keys),
                    "path_number_source": profile.stable_identity.path_number_source,
                    "prefixes": profile.stable_identity.prefixes,
                },
                expected="profile-owned stable identity compatible with its Frontmatter keys",
                message="Profile stable identity is invalid.",
                profile=profile,
            )
        ordered_present = tuple(
            key
            for key in CANONICAL_KEYS
            if key in profile.required_keys + profile.optional_keys
        )
        task_conditional_status = (
            registry.schema_version in {"4.0.0", "6.0.0"}
            and profile.id == "sdlc:task"
            and "status" in profile.optional_keys
        )
        ordered_keys = (
            tuple(key for key in CANONICAL_KEYS if key in profile.required_keys)
            + tuple(key for key in CANONICAL_KEYS if key in profile.optional_keys)
            if task_conditional_status
            else ordered_present
        )
        if profile.required_keys + profile.optional_keys != ordered_keys:
            add(
                "REG_INVALID_KEY_ORDER",
                actual=list(profile.required_keys + profile.optional_keys),
                expected=list(ordered_keys),
                message="Profile required and optional keys are out of canonical order.",
                profile=profile,
            )
        conditional_statuses = tuple(profile.required_keys_by_status)
        expected_conditional_statuses = tuple(
            status
            for status in profile.allowed_statuses
            if status in profile.required_keys_by_status
        )
        invalid_conditional_keys = {
            status: list(keys)
            for status, keys in profile.required_keys_by_status.items()
            if (
                not keys
                or not set(keys).issubset(profile.optional_keys)
                or keys != tuple(key for key in CANONICAL_KEYS if key in keys)
            )
        }
        if (
            conditional_statuses != expected_conditional_statuses
            or invalid_conditional_keys
        ):
            add(
                "REG_INVALID_CONDITIONAL_KEYS",
                actual={
                    "statuses": list(conditional_statuses),
                    "keys": invalid_conditional_keys,
                },
                expected={
                    "statuses": list(expected_conditional_statuses),
                    "keys": "non-empty canonical-order subsets of optional_keys",
                },
                message="Status-conditional required keys are invalid.",
                profile=profile,
            )
        if not set(profile.scalar_formats).issubset(
            set(profile.required_keys) | set(profile.optional_keys)
        ) or not set(profile.scalar_formats.values()).issubset(SCALAR_FORMATS):
            add(
                "REG_INVALID_ENUM",
                actual=profile.scalar_formats,
                expected=sorted(SCALAR_FORMATS),
                message="Profile scalar formats are invalid.",
                profile=profile,
            )

        if (
            not profile.allowed_statuses
            or len(set(profile.allowed_statuses)) != len(profile.allowed_statuses)
            or not set(profile.allowed_statuses).issubset(STATUS_VALUES)
        ):
            add(
                "REG_INVALID_ENUM",
                actual=list(profile.allowed_statuses),
                expected=sorted(STATUS_VALUES),
                message="Profile status enum is invalid.",
                profile=profile,
            )
        if set(profile.transitions) != set(profile.allowed_statuses):
            add(
                "REG_INVALID_TRANSITION",
                actual=sorted(profile.transitions),
                expected=list(profile.allowed_statuses),
                message="Transition sources must equal allowed statuses.",
                profile=profile,
            )
        status_index = {
            status: index for index, status in enumerate(profile.allowed_statuses)
        }
        for source, destinations in profile.transitions.items():
            for destination in destinations:
                blocked_recovery = source == "blocked" and destination in {
                    "ready",
                    "in-progress",
                }
                review_return = (
                    registry.schema_version in {"4.0.0", "6.0.0"}
                    and profile.id in {"sdlc:spec", "sdlc:plan"}
                    and source == "approved"
                    and destination == "in-review"
                )
                # A recurrence reopens a resolved Incident; its closure stays.
                incident_reopen = (
                    profile.id == "operation:incident"
                    and source == "resolved"
                    and destination == "investigating"
                )
                if destination not in status_index or (
                    status_index.get(destination, -1) <= status_index.get(source, -1)
                    and not (blocked_recovery or review_return or incident_reopen)
                ):
                    add(
                        "REG_INVALID_TRANSITION",
                        actual=f"{source}->{destination}",
                        expected=(
                            "forward transition between allowed statuses or a "
                            "declared blocked, review or Incident reopen edge"
                        ),
                        message="Profile declares an illegal lifecycle transition.",
                        profile=profile,
                    )

        sections = (
            list(profile.required_sections)
            + list(profile.optional_sections)
            + list(profile.forbidden_sections)
        )
        if len(sections) != len(set(sections)):
            add(
                "REG_INVALID_SHAPE",
                actual=sections,
                expected="disjoint section sets",
                message="Profile section sets overlap.",
                profile=profile,
            )
        template_path = _normalized_repo_path(profile.template)
        if template_path is None or not contained(template_path):
            add(
                "REG_UNSAFE_PATH",
                actual=profile.template,
                expected="normalized repository-relative POSIX path without symlinks",
                message="Profile template path is unsafe.",
                profile=profile,
            )
        elif profile_is_selected and not is_file(template_path):
            add(
                "REG_MISSING_TEMPLATE",
                actual=profile.template,
                expected="existing regular repository file",
                message="Profile template path does not exist.",
                profile=profile,
            )
    controls = registry.lifecycle_controls
    authority = controls.authority

    def sorted_unique(values: tuple[str, ...], *, nonempty: bool = False) -> bool:
        return (not nonempty or bool(values)) and len(values) == len(set(values))

    def ordered_subset(values: tuple[str, ...], order: tuple[str, ...]) -> bool:
        positions = {value: index for index, value in enumerate(order)}
        return all(value in positions for value in values) and list(values) == sorted(
            values, key=positions.__getitem__
        )

    profiles_by_id = {profile.id: profile for profile in registry.profiles}
    registry_profile_order = tuple(profile.id for profile in registry.profiles)
    _validate_lifecycle_extensions(registry, add)
    if (
        not sorted_unique(authority.decision_profiles)
        or not sorted_unique(authority.decision_statuses)
        or not set(authority.decision_statuses).issubset(STATUS_VALUES)
        or bool(authority.decision_profiles) != bool(authority.decision_statuses)
    ):
        add(
            "REG_INVALID_LIFECYCLE_CONTROL",
            actual=authority,
            expected="unique decision profiles with valid ordered statuses",
            message="Lifecycle authority controls are invalid.",
        )

    if not ordered_subset(authority.decision_profiles, registry_profile_order):
        add(
            "REG_INVALID_LIFECYCLE_CONTROL",
            actual=authority,
            expected="decision profile references in Registry order",
            message="Lifecycle decision profiles are out of order.",
        )
    for profile_id in authority.decision_profiles:
        if profile_id not in profiles_by_id:
            add(
                "REG_INVALID_LIFECYCLE_CONTROL",
                actual=profile_id,
                expected="registered profile ID",
                message="Lifecycle authority references an unknown profile.",
            )
    for profile_id in authority.decision_profiles:
        profile = profiles_by_id.get(profile_id)
        if profile is not None and not set(authority.decision_statuses).issubset(
            profile.allowed_statuses
        ):
            add(
                "REG_INVALID_LIFECYCLE_CONTROL",
                actual=list(authority.decision_statuses),
                expected=list(profile.allowed_statuses),
                message="Lifecycle decision statuses are outside the decision profile.",
                profile=profile,
            )
        elif profile is not None and not ordered_subset(
            authority.decision_statuses, profile.allowed_statuses
        ):
            add(
                "REG_INVALID_LIFECYCLE_CONTROL",
                actual=list(authority.decision_statuses),
                expected=list(profile.allowed_statuses),
                message="Lifecycle decision statuses are out of profile order.",
                profile=profile,
            )
    control_ids = tuple(control.profile_id for control in controls.profiles)
    if not sorted_unique(control_ids) or not ordered_subset(
        control_ids, registry_profile_order
    ):
        add(
            "REG_INVALID_LIFECYCLE_CONTROL",
            actual=list(control_ids),
            expected="sorted unique lifecycle profile controls",
            message="Lifecycle profile controls must be sorted and unique.",
        )
    for control in controls.profiles:
        profile = profiles_by_id.get(control.profile_id)
        if profile is None:
            add(
                "REG_INVALID_LIFECYCLE_CONTROL",
                actual=control.profile_id,
                expected="registered profile ID",
                message="Lifecycle control references an unknown profile.",
            )
            continue
        if (
            not sorted_unique(control.wip_statuses, nonempty=True)
            or not set(control.wip_statuses).issubset(profile.allowed_statuses)
            or not ordered_subset(control.wip_statuses, profile.allowed_statuses)
            or control.limit < 1
        ):
            add(
                "REG_INVALID_LIFECYCLE_CONTROL",
                actual=control,
                expected="valid ordered WIP statuses and a positive limit",
                message="Lifecycle profile control is invalid.",
                profile=profile,
            )

    for index, profile in enumerate(registry.profiles):
        for other in registry.profiles[index + 1 :]:
            native_classes = {
                profile.exception_class == "native-format",
                other.exception_class == "native-format",
            }
            overlapping_targets = sorted(
                {
                    (target, other_target)
                    for target in profile.targets
                    for other_target in other.targets
                    if _target_patterns_overlap(target, other_target)
                    and (
                        target == other_target
                        or not all(
                            any(marker in candidate for marker in "*?[")
                            for candidate in (target, other_target)
                        )
                    )
                }
            )
            if overlapping_targets:
                code = (
                    "REG_AMBIGUOUS_NATIVE_TARGET"
                    if native_classes == {False, True}
                    else "REG_AMBIGUOUS_TARGET"
                )
                add(
                    code,
                    actual={
                        "profiles": sorted((profile.id, other.id)),
                        "targets": [list(pair) for pair in overlapping_targets],
                    },
                    expected="target patterns disjoint across profiles",
                    message="Profiles contain overlapping target patterns.",
                    profile=profile,
                )
    return diagnostics


def validate_registry(
    registry: DocumentRegistry, *, repo_root: Path
) -> list[Diagnostic]:
    """Validate registry invariants and repository-relative references."""

    return _validate_registry(registry, repo_root=repo_root)


def validate_registry_for_paths(
    registry: DocumentRegistry,
    *,
    repo_root: Path,
    paths: list[str],
) -> list[Diagnostic]:
    """Validate global logic plus filesystem dependencies for selected paths."""

    return _validate_registry(
        registry,
        repo_root=repo_root,
        selected_paths=frozenset(paths),
    )


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)
