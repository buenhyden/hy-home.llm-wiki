"""Closed structural parser for the Registry's Archive declarations."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from pathlib import PurePosixPath

try:
    from .registry_profile_parsing import Rejection
    from .document_path_binding import _contained_without_symlinks
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from registry_profile_parsing import Rejection
    from document_path_binding import _contained_without_symlinks


_ARRAYS = {
    "assessment": {
        "columns",
        "assessed_values",
        "availability_values",
        "required_row_fields",
    },
    "authorization": {"columns", "actions", "approval_fields"},
    "citation": {
        "route_profiles",
        "incident_source_profiles",
        "blocked_assessments",
        "blocked_availability",
        "ordinary_target_classes",
        "incident_target_classes",
    },
    "source": {"exception_paths"},
}
_STRINGS = {
    "assessment": {
        "catalog_profile",
        "heading",
        "absence_token",
        "unique_key",
        "date_format",
        "successor_status",
        "removal_availability",
    },
    "authorization": {
        "task_profile",
        "heading",
        "reference_format",
        "approval_section",
    },
    "citation": {"root_index"},
    "source": {"current", "legacy", "capture_heading"},
}
_BOOLS = {"citation": {"require_current_owner", "require_incident_context"}}
_CHILDREN = frozenset(("assessment", "authorization", "citation", "source"))


def archive_controls_from_data(
    data: object,
) -> Mapping[str, Mapping[str, object]] | Rejection:
    """Reject missing, extra, or ill-typed fields with their exact key path."""

    if not isinstance(data, dict) or set(data) != _CHILDREN:
        return Rejection("", f"fields {sorted(_CHILDREN)}")
    result: dict[str, Mapping[str, object]] = {}
    for child in _CHILDREN:
        value = data[child]
        expected = (
            _STRINGS.get(child, set())
            | _ARRAYS.get(child, set())
            | _BOOLS.get(child, set())
        )
        if child == "assessment":
            expected |= {"no_row"}
        if not isinstance(value, dict) or set(value) != expected:
            return Rejection(child, f"fields {sorted(expected)}")
        converted: dict[str, object] = {}
        for key in _STRINGS.get(child, set()):
            item = value[key]
            if not isinstance(item, str) or not item:
                return Rejection(f"{child}.{key}", "non-empty string")
            converted[key] = item
        for key in _ARRAYS.get(child, set()):
            item = value[key]
            if (
                not isinstance(item, list)
                or not item
                or not all(isinstance(entry, str) and entry for entry in item)
                or len(item) != len(set(item))
            ):
                return Rejection(f"{child}.{key}", "non-empty unique array of strings")
            converted[key] = tuple(item)
        for key in _BOOLS.get(child, set()):
            item = value[key]
            if not isinstance(item, bool):
                return Rejection(f"{child}.{key}", "boolean")
            converted[key] = item
        if child == "assessment":
            no_row = value["no_row"]
            if (
                not isinstance(no_row, dict)
                or set(no_row) != {"assessment", "availability"}
                or not all(isinstance(item, str) and item for item in no_row.values())
            ):
                return Rejection(
                    "assessment.no_row", "assessment and availability strings"
                )
            converted["no_row"] = MappingProxyType(dict(no_row))
        result[child] = MappingProxyType(converted)
    return MappingProxyType(result)


def _validate_archive_controls(registry, repo_root, add) -> None:
    """Check cross-field Archive declarations against registered profiles."""

    controls = registry.archive_controls
    assert controls is not None
    assessment = controls["assessment"]
    authorization = controls["authorization"]
    citation = controls["citation"]
    source = controls["source"]
    profiles = {profile.id: profile for profile in registry.profiles}

    def invalid(actual: object, expected: object, message: str) -> None:
        add(
            "REG_INVALID_ARCHIVE_CONTROL",
            actual=actual,
            expected=expected,
            message=message,
        )

    for field, profile_id, kind in (
        ("assessment.catalog_profile", assessment["catalog_profile"], "archive"),
        ("authorization.task_profile", authorization["task_profile"], "sdlc"),
    ):
        profile = profiles.get(profile_id)
        if profile is None or profile.document_type != kind:
            invalid(
                field,
                f"registered {kind} profile",
                "Archive profile binding is invalid.",
            )
    catalog = profiles.get(assessment["catalog_profile"])
    if catalog is not None:
        sections = set(catalog.required_sections) | set(catalog.optional_sections)
        for field, heading in (
            ("assessment.heading", assessment["heading"]),
            ("source.capture_heading", source["capture_heading"]),
        ):
            if heading not in sections:
                invalid(
                    field,
                    "section declared by catalog profile",
                    "Archive catalog section binding is invalid.",
                )
    task = profiles.get(authorization["task_profile"])
    if task is not None:
        sections = set(task.required_sections) | set(task.optional_sections)
        for field, heading in (
            ("authorization.heading", authorization["heading"]),
            ("authorization.approval_section", authorization["approval_section"]),
        ):
            if heading not in sections:
                invalid(
                    field,
                    "section declared by Task profile",
                    "Archive Task section binding is invalid.",
                )
    for field in ("route_profiles", "incident_source_profiles"):
        kind = "archive" if field == "route_profiles" else "operation"
        for profile_id in citation[field]:
            profile = profiles.get(profile_id)
            if profile is None or profile.document_type != kind:
                invalid(
                    f"citation.{field}: {profile_id}",
                    f"registered {kind} profile",
                    "Archive citation profile reference is invalid.",
                )

    assessed = set(assessment["assessed_values"])
    availability = set(assessment["availability_values"])
    no_row = assessment["no_row"]
    if no_row["assessment"] in assessed or no_row["availability"] not in availability:
        invalid(
            "assessment.no_row",
            "derived assessment and declared availability",
            "Archive no-row defaults conflict with row values.",
        )
    if assessment["successor_status"] not in assessed:
        invalid(
            "assessment.successor_status",
            "declared assessed value",
            "Archive successor status is invalid.",
        )
    if assessment["removal_availability"] not in availability:
        invalid(
            "assessment.removal_availability",
            "declared availability value",
            "Archive removal availability is invalid.",
        )
    if not set(citation["blocked_assessments"]).issubset(assessed):
        invalid(
            "citation.blocked_assessments",
            "declared assessed values",
            "Archive blocked assessments are invalid.",
        )
    if not set(citation["blocked_availability"]).issubset(availability):
        invalid(
            "citation.blocked_availability",
            "declared availability values",
            "Archive blocked availability values are invalid.",
        )
    if assessment["removal_availability"] not in citation["blocked_availability"]:
        invalid(
            "citation.blocked_availability",
            "includes removal availability",
            "Removed Archive bodies must be blocked as citation targets.",
        )
    if (
        citation["require_current_owner"] is not True
        or citation["require_incident_context"] is not True
    ):
        invalid(
            "citation context requirements",
            "both requirements enabled",
            "Archive citations require current ownership or incident context.",
        )

    for field, value in (
        ("citation.root_index", citation["root_index"]),
        *[("source.exception_paths", path) for path in source["exception_paths"]],
    ):
        relative = PurePosixPath(value)
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or value not in {relative.as_posix(), f"{relative.as_posix()}/"}
            or not value.startswith("docs/98.archive/")
            or not _contained_without_symlinks(repo_root, relative)
        ):
            invalid(
                field,
                "safe path beneath docs/98.archive",
                "Archive path declaration is invalid.",
            )
