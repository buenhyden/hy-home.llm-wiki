"""Validate one registered template asset against its profile contract."""

from __future__ import annotations

from datetime import date
import re

try:
    from .document_contract_types import *
    from .document_path_binding import _normalized_repo_path, _posix_glob_match
    from .frontmatter_parsing import parse_profile_frontmatter
    from .registry_loading import resolve_profile
    from .registry_parsing import _registry_diagnostic
    from .repository_contracts import *
    from .document_diagnostics import *
    from .document_validation import _valid_iso8601_offset_datetime
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *
    from document_path_binding import _normalized_repo_path, _posix_glob_match
    from frontmatter_parsing import parse_profile_frontmatter
    from registry_loading import resolve_profile
    from registry_parsing import _registry_diagnostic
    from repository_contracts import *
    from document_diagnostics import *
    from document_validation import _valid_iso8601_offset_datetime

try:
    from .document_content import (
        _native_diagnostic,
        _section_map,
        _valid_date,
        _valid_version,
        _validate_native_content,
    )
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_content import (
        _native_diagnostic,
        _section_map,
        _valid_date,
        _valid_version,
        _validate_native_content,
    )


def _instructional_template_lines(body: str) -> list[str]:
    """Return template body lines that are neither structure nor placeholder.

    A template states its instructions in an `Author prompt` HTML comment and
    its authored positions as `{{UPPER_SNAKE_CASE}}` tokens, so generated
    documents cannot inherit either. Any other visible line is prose to copy.
    """

    def blank(match: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", match.group(0))

    masked = re.sub(r"<!--.*?-->", blank, body, flags=re.S)
    spans = [match.span() for match in re.finditer(r"\{\{[A-Z][A-Z0-9_]*\}\}", masked)]
    found: list[str] = []
    offset = 0
    fenced = False
    for line in masked.splitlines(keepends=True):
        start, end = offset, offset + len(line)
        offset = end
        stripped = line.strip()
        if stripped.startswith("```"):
            fenced = not fenced
            continue
        if fenced or not stripped:
            continue
        if stripped.startswith("#") or stripped.startswith("|"):
            continue
        if any(begin < end and start < finish for begin, finish in spans):
            continue
        found.append(stripped)
    return found


def validate_template_asset(
    registry: DocumentRegistry,
    *,
    path: str,
    text: str,
) -> list[Diagnostic]:
    """Validate a registered template as an asset, not as generated output."""

    profiles = [profile for profile in registry.profiles if profile.template == path]
    if not profiles:
        return [
            _registry_diagnostic(
                "DOC_UNREGISTERED_TEMPLATE",
                path=path,
                actual=path,
                expected="registered template reference",
                message="Template asset is not referenced by any registry profile.",
            )
        ]
    native_profiles = [
        profile for profile in profiles if profile.exception_class == "native-format"
    ]
    if native_profiles:
        if len(native_profiles) != 1 or len(profiles) != 1:
            return [
                _native_diagnostic(
                    registry,
                    "DOC_NATIVE_AMBIGUOUS_TEMPLATE",
                    path=path,
                    actual=sorted(profile.id for profile in profiles),
                    expected="exactly one native-format template profile",
                    message="Native-format template maps to multiple registry profiles.",
                )
            ]
        return _validate_native_content(
            registry,
            native_profiles[0],
            path=path,
            text=text,
            template=True,
        )
    parsed, parse_diagnostics = parse_profile_frontmatter(
        text, path=path, profile=profiles[0], template=True
    )
    if parsed is None:
        return sorted(parse_diagnostics, key=_document_sort_key)

    primary = profiles[0]
    result: list[Diagnostic] = []

    def add(code: str, actual: object, expected: object, message: str) -> None:
        result.append(
            _document_diagnostic(
                registry,
                primary,
                code,
                path=path,
                actual=actual,
                expected=expected,
                fixable=False,
                message=message,
            )
        )

    template_status = parsed.fields.get("status")
    expected_key_sets: list[set[str]] = []
    for profile in profiles:
        status_required = (
            set(profile.required_keys_by_status.get(template_status.value, ()))
            if template_status is not None
            else set()
        )
        task_single_status = (
            {"status"}
            if registry.schema_version in {"4.0.0", "6.0.0"}
            and profile.id == "sdlc:task"
            else set()
        )
        expected_key_sets.append(
            set(profile.required_keys) | status_required | task_single_status
        )
    expected_keys = tuple(
        key
        for key in registry.canonical_key_order
        if any(key in keys for keys in expected_key_sets)
    )
    if parsed.key_order != expected_keys:
        add(
            "DOC_TEMPLATE_KEY_SET",
            list(parsed.key_order),
            list(expected_keys),
            "Template Frontmatter keys must match the profiles served by the asset.",
        )

    # A template that serves several profiles enumerates the exact registered
    # pairs. Declaring family and kind separately implied every cross product,
    # including pairs the Registry never registered.
    pairs = sorted(
        {
            profile.authored_type or f"{profile.document_type}/{profile.profile}"
            for profile in profiles
        }
    )
    expected_type = pairs[0] if len(pairs) == 1 else "{{TYPE}}"
    actual_type = parsed.fields.get("type")
    if actual_type is None or actual_type.value != expected_type:
        add(
            "DOC_TEMPLATE_TYPE_SET",
            actual_type.value if actual_type else None,
            expected_type,
            "Template type must represent the exact registered profile set.",
        )

    # A template used to be checked for its key set and classifier only, so the
    # value beside a shared key drifted freely: eight `updated` dates, three
    # `version` seeds, and two ways to name one owner.
    layers = sorted({profile.layer for profile in profiles if profile.layer})
    if layers:
        expected_layer = layers[0] if len(layers) == 1 else "{{LAYER}}"
        actual_layer = parsed.fields.get("layer")
        if actual_layer is None or actual_layer.value != expected_layer:
            add(
                "DOC_TEMPLATE_LAYER_SET",
                actual_layer.value if actual_layer else None,
                expected_layer,
                "Template layer must represent the exact registered profile set.",
            )

    for key, expected_value in sorted(registry.template_defaults.items()):
        scalar = parsed.fields.get(key)
        if scalar is not None and scalar.value != expected_value:
            add(
                "DOC_TEMPLATE_SHARED_VALUE",
                scalar.value,
                expected_value,
                f"Template key {key!r} must carry the shared template value.",
            )

    for key, scalar in parsed.fields.items():
        if key in {
            "parent_ids",
            "supersedes",
            "superseded_by",
            "cancellation",
        } and scalar.raw.startswith(("[", "{")):
            continue
        if not scalar.raw.startswith('"'):
            add(
                "DOC_TEMPLATE_SCALAR_QUOTE",
                scalar.raw,
                "double-quoted string scalar",
                f"Template key {key!r} must use canonical double quotes.",
            )

    # Check all bytes, including table cells, headings and fenced examples.
    # A visible-prose check alone cannot detect malformed copy tokens there.
    for token in re.findall(r"\{\{.*?\}\}", text, flags=re.S):
        if not re.fullmatch(r"\{\{[A-Z][A-Z0-9_]*\}\}", token):
            add(
                "DOC_TEMPLATE_SCALAR_FORMAT",
                token,
                "{{UPPER_SNAKE_CASE}}",
                "Template copy tokens must use the canonical grammar.",
            )
    visible = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    tokens = set(re.findall(r"\{\{[A-Z][A-Z0-9_]*\}\}", visible))
    for profile in profiles:
        if tokens != set(profile.placeholders["tokens"]) and not any(
            item.code == "DOC_TEMPLATE_SHARED_VALUE" for item in result
        ):
            add(
                "DOC_TEMPLATE_SCALAR_FORMAT",
                sorted(tokens),
                sorted(profile.placeholders["tokens"]),
                "Template tokens must match the selected Registry declaration.",
            )
    for key in ("name", "description", "title", "artifact_id", "spec_id"):
        scalar = parsed.fields.get(key)
        if scalar is not None and not re.fullmatch(
            r"\{\{[A-Z][A-Z0-9_]*\}\}", scalar.value
        ):
            add(
                "DOC_TEMPLATE_SCALAR_FORMAT",
                scalar.value,
                "explicit placeholder",
                f"Template {key} must not seed an actual document fact.",
            )

    allowed_statuses = {
        status for profile in profiles for status in profile.allowed_statuses
    }
    template_status_scalar = parsed.fields.get("status")
    if (
        allowed_statuses
        and template_status_scalar is not None
        and template_status_scalar.value not in allowed_statuses
    ):
        add(
            "DOC_TEMPLATE_STATUS",
            template_status_scalar.value,
            sorted(allowed_statuses),
            "Template status must be a status a served profile allows.",
        )

    for key, scalar_format in sorted(
        {
            key: value
            for profile in profiles
            for key, value in profile.scalar_formats.items()
        }.items()
    ):
        scalar = parsed.fields.get(key)
        if scalar is None:
            continue
        if re.fullmatch(r"\{\{[A-Z][A-Z0-9_]*\}\}", scalar.value):
            valid = scalar.quoted
        elif scalar_format == "semver":
            valid = _valid_version(scalar.value) and scalar.quoted
        elif scalar_format == "quoted-date":
            valid = _valid_date(scalar.value) and scalar.quoted
        elif scalar_format == "iso8601-offset-datetime":
            valid = _valid_iso8601_offset_datetime(scalar.value) and scalar.quoted
        elif scalar_format == "quoted-string":
            valid = scalar.quoted
        elif scalar_format == "stable-task-id":
            valid = (
                scalar.quoted
                and re.fullmatch(r"SPEC-[0-9]{4}-TSK-[0-9]{4}", scalar.value)
                is not None
            )
        else:
            valid = True
        if not valid:
            add(
                "DOC_TEMPLATE_SCALAR_FORMAT",
                scalar.raw,
                scalar_format,
                f"Template key {key!r} must satisfy its registered scalar format.",
            )

    sections, _ = _section_map(parsed.body)
    required_sections = sorted(
        {section for profile in profiles for section in profile.required_sections}
    )
    for section in required_sections:
        if section not in sections:
            add(
                "DOC_TEMPLATE_MISSING_SECTION",
                sorted(sections),
                section,
                "Template is missing a section required by a served profile.",
            )
    for section in sorted(sections):
        rejecting = sorted(
            profile.id
            for profile in profiles
            if section not in profile.required_sections
            and section not in profile.optional_sections
        )
        if len(rejecting) == len(profiles):
            add(
                "DOC_TEMPLATE_UNADMITTED_SECTION",
                section,
                rejecting,
                "Template generates a section no served profile admits.",
            )

    instructional = _instructional_template_lines(parsed.body)
    if instructional:
        add(
            "DOC_TEMPLATE_VISIBLE_INSTRUCTION",
            instructional,
            "structure and placeholders only",
            "Template body must keep instructions in an HTML comment.",
        )

    return sorted(result, key=_document_sort_key)
