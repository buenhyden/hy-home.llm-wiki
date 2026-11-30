"""Closed JSON parsing and structure loading for the document Registry."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import MappingProxyType

try:
    from .document_contract_types import *
    from .historical_profile_migrations import parse_profile_migrations
    from .registry_archive_parsing import archive_controls_from_data
    from .registry_profile_parsing import Rejection, _string_tuple, profile_from_data
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *
    from historical_profile_migrations import parse_profile_migrations
    from registry_archive_parsing import archive_controls_from_data
    from registry_profile_parsing import Rejection, _string_tuple, profile_from_data


def _registry_diagnostic(
    code: str,
    *,
    path: str,
    actual: object | None,
    expected: object | None,
    message: str,
    profile: str | None = None,
    template: str | None = None,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        path=path,
        profile=profile,
        actual=actual,
        expected=expected,
        contract=REGISTRY_CONTRACT,
        template=template,
        fixable=False,
        message=message,
    )


def _control_field(prefix: str, rejection: Rejection) -> str:
    """Name the Registry key path a control rejection refers to."""

    return f"{prefix}.{rejection.field}" if rejection.field else prefix


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateJsonKey(key)
        result[key] = value
    return result


def _lifecycle_control_profile(
    item: object,
    *,
    field: str,
) -> LifecycleProfileControl | Rejection:
    if not isinstance(item, dict) or set(item) != LIFECYCLE_PROFILE_CONTROL_FIELDS:
        return Rejection(field, f"fields {sorted(LIFECYCLE_PROFILE_CONTROL_FIELDS)}")
    profile_id = item.get("profile_id")
    wip_statuses = _string_tuple(item.get("wip_statuses"))
    identity = item.get("identity")
    limit = item.get("limit")
    if not isinstance(profile_id, str):
        return Rejection(f"{field}.profile_id", "string")
    if wip_statuses is None:
        return Rejection(f"{field}.wip_statuses", "array of strings")
    if identity not in LIFECYCLE_CONTROL_IDENTITIES:
        return Rejection(
            f"{field}.identity", f"one of {sorted(LIFECYCLE_CONTROL_IDENTITIES)}"
        )
    if not isinstance(limit, int) or isinstance(limit, bool):
        return Rejection(f"{field}.limit", "integer")
    return LifecycleProfileControl(
        profile_id=profile_id,
        wip_statuses=wip_statuses,
        identity=identity,
        limit=limit,
    )


def _lifecycle_controls_from_data(
    data: object, *, schema_version: str = "2.0.0", historical: bool = False
) -> LifecycleControls | Rejection:
    """Build the lifecycle controls, or name the field that violates them."""

    expected_fields = (
        LIFECYCLE_CONTROL_FIELDS
        | (
            {"previous_generation", "authorization"}
            if schema_version in {"3.0.0", "4.0.0", "6.0.0"}
            else set()
        )
        | (
            {"document_contract_cutover"}
            if schema_version in {"4.0.0", "6.0.0"}
            else set()
        )
    )
    optional_fields = (
        {"profile_migrations"} if historical and schema_version == "4.0.0" else set()
    )
    if schema_version == "6.0.0":
        optional_fields.add("spec_plan_authority_adoption")
    if (
        not isinstance(data, dict)
        or not expected_fields.issubset(data)
        or not set(data).issubset(expected_fields | optional_fields)
    ):
        return Rejection("", f"fields {sorted(expected_fields)}")
    authority_data = data.get("authority")
    profiles_data = data.get("profiles")
    if (
        not isinstance(authority_data, dict)
        or set(authority_data) != AUTHORITY_CONTROL_FIELDS
    ):
        return Rejection("authority", f"fields {sorted(AUTHORITY_CONTROL_FIELDS)}")
    if not isinstance(profiles_data, list):
        return Rejection("profiles", "array")

    authority_arrays: dict[str, tuple[str, ...]] = {}
    for field in ("decision_profiles", "decision_statuses"):
        converted = _string_tuple(authority_data.get(field))
        if converted is None:
            return Rejection(f"authority.{field}", "array of strings")
        authority_arrays[field] = converted
    controls: list[LifecycleProfileControl] = []
    for index, item in enumerate(profiles_data):
        control = _lifecycle_control_profile(item, field=f"profiles[{index}]")
        if isinstance(control, Rejection):
            return control
        controls.append(control)

    previous_generation = None
    authorization = None
    document_contract_cutover = None
    profile_migrations: tuple[ProfileMigration, ...] = ()
    if schema_version in {"3.0.0", "4.0.0", "6.0.0"}:
        previous = data["previous_generation"]
        if not isinstance(previous, dict) or set(previous) != {
            "schema_version",
            "cutover",
            "aliases",
        }:
            return Rejection("previous_generation", "schema_version, cutover, aliases")
        if (
            previous["schema_version"] != "2.0.0"
            or previous["cutover"] != "first-archive-controls-commit"
        ):
            return Rejection(
                "previous_generation",
                "supported historical generation and Git-derived cutover",
            )
        aliases = previous["aliases"]
        if not isinstance(aliases, list) or not all(
            isinstance(item, dict)
            and set(item) == {"profile_id", "from", "to"}
            and all(isinstance(value, str) and value for value in item.values())
            for item in aliases
        ):
            return Rejection(
                "previous_generation.aliases", "array of profile_id/from/to strings"
            )
        previous_generation = MappingProxyType(
            {
                "schema_version": previous["schema_version"],
                "cutover": previous["cutover"],
                "aliases": tuple(MappingProxyType(dict(item)) for item in aliases),
            }
        )
        declared = data["authorization"]
        if not isinstance(declared, dict) or set(declared) != {
            "task_profile",
            "heading",
            "columns",
            "key",
        }:
            return Rejection("authorization", "task_profile, heading, columns, key")
        if not all(
            isinstance(declared[key], str) and declared[key]
            for key in ("task_profile", "heading", "key")
        ):
            return Rejection("authorization", "non-empty task_profile, heading, key")
        columns = _string_tuple(declared["columns"])
        if columns is None or not columns or len(columns) != len(set(columns)):
            return Rejection("authorization.columns", "non-empty unique string array")
        authorization = MappingProxyType({**declared, "columns": columns})
    if schema_version in {"4.0.0", "6.0.0"}:
        if historical and schema_version == "4.0.0" and "profile_migrations" in data:
            parsed_migrations = parse_profile_migrations(data["profile_migrations"])
            if isinstance(parsed_migrations, Rejection):
                return parsed_migrations
            profile_migrations = parsed_migrations
        cutover = data["document_contract_cutover"]
        if (
            not isinstance(cutover, dict)
            or set(cutover)
            != {
                "schema_version",
                "cutover",
                "transitions",
            }
            or cutover["schema_version"] != "3.0.0"
            or cutover["cutover"] != "first-common-document-contract-commit"
        ):
            return Rejection(
                "document_contract_cutover", "Registry 3 to 4 Git-derived cutover"
            )
        transitions = cutover["transitions"]
        if not isinstance(transitions, list) or not all(
            isinstance(item, dict)
            and set(item) == {"path", "profile_id", "from", "to"}
            and all(isinstance(value, str) and value for value in item.values())
            for item in transitions
        ):
            return Rejection(
                "document_contract_cutover.transitions",
                "array of path/profile_id/from/to strings",
            )
        document_contract_cutover = MappingProxyType(
            {
                "schema_version": cutover["schema_version"],
                "cutover": cutover["cutover"],
                "transitions": tuple(
                    MappingProxyType(dict(item)) for item in transitions
                ),
            }
        )
    adoption = None
    if schema_version == "6.0.0" and "spec_plan_authority_adoption" in data:
        adoption = data["spec_plan_authority_adoption"]
        if adoption != {
            "from_schema_version": "4.0.0",
            "cutover": "first-spec-plan-authority-only-commit",
        }:
            return Rejection(
                "spec_plan_authority_adoption",
                "exact generation-4 to generation-6 Git-derived marker",
            )
        adoption = MappingProxyType(dict(adoption))
    return LifecycleControls(
        authority=AuthorityControls(
            decision_profiles=authority_arrays["decision_profiles"],
            decision_statuses=authority_arrays["decision_statuses"],
        ),
        profiles=tuple(controls),
        previous_generation=previous_generation,
        authorization=authorization,
        document_approval_cutover=None,
        document_contract_cutover=document_contract_cutover,
        spec_plan_authority_adoption=adoption,
        profile_migrations=profile_migrations,
    )


def _stable_identity_controls_from_data(
    data: dict[str, object],
    *,
    historical: bool = False,
) -> tuple[
    TopologyControls | None,
    IdentityControls | None,
    str | None,
]:
    """Parse the all-or-nothing closed repository identity controls."""

    present = STABLE_IDENTITY_CONTROL_FIELDS & set(data)
    if not present:
        return None, None, None
    if present != STABLE_IDENTITY_CONTROL_FIELDS:
        return None, None, "REG_INVALID_TOPOLOGY_CONTROL"

    topology_data = data["topology_controls"]
    if (
        not isinstance(topology_data, dict)
        or set(topology_data) != TOPOLOGY_CONTROL_FIELDS
    ):
        return None, None, "REG_INVALID_TOPOLOGY_CONTROL"
    active_roots = _string_tuple(topology_data.get("active_roots"))
    forbid_date_paths = topology_data.get("forbid_date_paths")
    date_path_exceptions = _string_tuple(topology_data.get("date_path_exceptions"))
    if (
        active_roots is None
        or not isinstance(forbid_date_paths, bool)
        or date_path_exceptions is None
    ):
        return None, None, "REG_INVALID_TOPOLOGY_CONTROL"

    identity_data = data["identity_controls"]
    if (
        not isinstance(identity_data, dict)
        or set(identity_data) != IDENTITY_CONTROL_FIELDS
    ):
        return None, None, "REG_INVALID_IDENTITY_CONTROL"
    declaration_key = identity_data.get("declaration_key")
    component_keys = _string_tuple(identity_data.get("component_keys"))
    excluded_roots = _string_tuple(identity_data.get("excluded_roots"))
    uniqueness_scope = identity_data.get("uniqueness_scope")
    path_identity_match = identity_data.get("path_identity_match")
    issued_high_water = identity_data.get("issued_high_water")
    if (
        not isinstance(declaration_key, str)
        or component_keys is None
        or excluded_roots is None
        or uniqueness_scope != "component-owner"
        or not isinstance(path_identity_match, bool)
    ):
        return None, None, "REG_INVALID_IDENTITY_CONTROL"
    if (
        not isinstance(issued_high_water, dict)
        or (not issued_high_water and not historical)
        or not all(
            isinstance(prefix, str)
            and re.fullmatch(r"[A-Z]+", prefix) is not None
            and isinstance(value, int)
            and not isinstance(value, bool)
            and value > 0
            for prefix, value in issued_high_water.items()
        )
    ):
        return None, None, "REG_INVALID_IDENTITY_HIGH_WATER"

    return (
        TopologyControls(active_roots, forbid_date_paths, date_path_exceptions),
        IdentityControls(
            declaration_key,
            component_keys,
            excluded_roots,
            uniqueness_scope,
            path_identity_match,
            MappingProxyType(dict(sorted(issued_high_water.items()))),
        ),
        None,
    )


def _parse_registry_text(
    text: str, *, source_path: str, historical: bool = False
) -> tuple[DocumentRegistry | None, list[Diagnostic]]:
    """Parse registry text without consulting repository paths."""

    try:
        data = json.loads(text, object_pairs_hook=_unique_object)
    except _DuplicateJsonKey as error:
        return None, [
            _registry_diagnostic(
                "REG_DUPLICATE_JSON_KEY",
                path=source_path,
                actual=str(error),
                expected="unique JSON object keys",
                message=f"Registry JSON key {str(error)!r} is duplicated.",
            )
        ]
    except json.JSONDecodeError as error:
        return None, [
            _registry_diagnostic(
                "REG_INVALID_JSON",
                path=source_path,
                actual=f"line {error.lineno}, column {error.colno}",
                expected="valid JSON",
                message="Registry is not valid JSON.",
            )
        ]

    if not isinstance(data, dict):
        return None, [
            _registry_diagnostic(
                "REG_INVALID_SHAPE",
                path=source_path,
                actual=type(data).__name__,
                expected="JSON object",
                message="Registry top level must be an object.",
            )
        ]
    if "family_contracts" not in data:
        return None, [
            _registry_diagnostic(
                "REG_INVALID_FAMILY_CONTRACTS",
                path=source_path,
                actual="missing family_contracts",
                expected="closed type-to-authority mapping",
                message="Registry family_contracts is required.",
            )
        ]
    schema_version = data.get("schema_version")
    if schema_version == "6.0.0":
        expected_graph = {
            "draft": ["in-review", "approved", "cancelled"],
            "in-review": ["approved", "cancelled", "superseded"],
            "approved": ["in-review", "cancelled", "superseded"],
            "cancelled": [],
            "superseded": [],
        }
        profiles = data.get("profiles")
        authorities = (
            {item.get("id"): item for item in profiles if isinstance(item, dict)}
            if isinstance(profiles, list)
            else {}
        )
        for owner in ("sdlc:spec", "sdlc:plan"):
            profile = authorities.get(owner)
            if (
                not isinstance(profile, dict)
                or profile.get("allowed_statuses") != list(expected_graph)
                or profile.get("transitions") != expected_graph
            ):
                return None, [
                    _registry_diagnostic(
                        "REG_INVALID_SPEC_PLAN_AUTHORITY",
                        path=source_path,
                        actual=owner,
                        expected=expected_graph,
                        message="Generation-6 Spec/Plan authority graph must be exact.",
                    )
                ]
    if historical and schema_version == "2.0.0":
        # These fields were introduced after some frozen roots were retained.
        # Supply parser-only defaults; the historical profile's actual status,
        # keys, sections, and target patterns remain the validation contract.
        identity = data.get("identity_controls")
        if isinstance(identity, dict) and "issued_high_water" not in identity:
            identity["issued_high_water"] = {}
        profiles = data.get("profiles")
        if isinstance(profiles, list):
            for profile in profiles:
                if not isinstance(profile, dict):
                    continue
                targets = profile.get("targets")
                frozen_target = isinstance(targets, list) and any(
                    isinstance(target, str)
                    and target.startswith(
                        (
                            "docs/98.archive/completed/",
                            "docs/98.archive/superseded/",
                            "docs/98.archive/retired/",
                            "docs/98.archive/resolved/",
                        )
                    )
                    for target in targets
                )
                profile.setdefault(
                    "retention_mode",
                    "move-frozen-body" if frozen_target else "retain-in-place",
                )
                if profile.get("exception_class") == "native-format":
                    profile.setdefault("frontmatter", {"mode": "absent"})
    if schema_version in {"3.0.0", "4.0.0", "6.0.0"} and "archive_controls" not in data:
        return None, [
            _registry_diagnostic(
                "REG_INVALID_ARCHIVE_CONTROL",
                path=source_path,
                actual="missing archive_controls",
                expected="closed archive_controls declaration",
                message="Current Registry generation requires Archive controls.",
            )
        ]
    expected_top_level_fields = REGISTRY_TOP_LEVEL_FIELDS
    if schema_version in {"3.0.0", "4.0.0", "6.0.0"}:
        expected_top_level_fields = expected_top_level_fields | ARCHIVE_CONTROL_FIELDS
    if STABLE_IDENTITY_CONTROL_FIELDS & set(data):
        expected_top_level_fields = (
            expected_top_level_fields | STABLE_IDENTITY_CONTROL_FIELDS
        )
    if set(data) != expected_top_level_fields:
        return None, [
            _registry_diagnostic(
                "REG_UNKNOWN_FIELD",
                path=source_path,
                actual=sorted(set(data) - expected_top_level_fields),
                expected=sorted(expected_top_level_fields),
                message="Registry top-level fields must match the closed contract.",
            )
        ]
    expected_tail = (
        ("topology_controls", "identity_controls")
        if STABLE_IDENTITY_CONTROL_FIELDS & set(data)
        else ()
    ) + (("archive_controls",) if schema_version in {"3.0.0", "4.0.0", "6.0.0"} else ())
    if expected_tail and tuple(data)[-len(expected_tail) :] != expected_tail:
        return None, [
            _registry_diagnostic(
                "REG_INVALID_ARCHIVE_CONTROL"
                if schema_version in {"3.0.0", "4.0.0", "6.0.0"}
                else "REG_INVALID_TOPOLOGY_CONTROL",
                path=source_path,
                actual=list(data),
                expected=[*REGISTRY_TOP_LEVEL_FIELDS, *expected_tail],
                message="Registry extension controls must occupy the final top-level fields.",
            )
        ]
    string_fields = ("schema_version", "policy_authority", "human_contract")
    if not all(isinstance(data[field], str) for field in string_fields):
        return None, [
            _registry_diagnostic(
                "REG_INVALID_SHAPE",
                path=source_path,
                actual="non-string authority field",
                expected="string",
                message="Registry version and authority fields must be strings.",
            )
        ]
    family_contracts = data["family_contracts"]
    canonical_key_order = _string_tuple(data["canonical_key_order"])
    types = _string_tuple(data["types"])
    forbidden_keys = data["forbidden_keys"]
    template_defaults = data["template_defaults"]
    profiles_data = data["profiles"]
    lifecycle_controls = _lifecycle_controls_from_data(
        data["lifecycle_controls"],
        schema_version=schema_version,
        historical=historical,
    )
    archive_controls = (
        archive_controls_from_data(data["archive_controls"])
        if schema_version in {"3.0.0", "4.0.0", "6.0.0"}
        else None
    )
    if isinstance(archive_controls, Rejection):
        return None, [
            _registry_diagnostic(
                "REG_INVALID_ARCHIVE_CONTROL",
                path=source_path,
                actual=_control_field("archive_controls", archive_controls),
                expected=archive_controls.expected,
                message="Registry Archive controls do not match the closed contract.",
            )
        ]
    (
        topology_controls,
        identity_controls,
        stable_identity_diagnostic,
    ) = _stable_identity_controls_from_data(data, historical=historical)
    if stable_identity_diagnostic is not None:
        return None, [
            _registry_diagnostic(
                stable_identity_diagnostic,
                path=source_path,
                actual="invalid stable identity control object",
                expected="closed stable identity control schema",
                message="Registry stable identity controls do not match the closed contract.",
            )
        ]
    invalid_family_contracts = not isinstance(family_contracts, dict) or not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in family_contracts.items()
    )
    if (
        invalid_family_contracts
        or canonical_key_order is None
        or types is None
        or not isinstance(forbidden_keys, dict)
        or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in forbidden_keys.items()
        )
        or not isinstance(template_defaults, dict)
        or not all(
            isinstance(key, str)
            and key in (canonical_key_order or ())
            and isinstance(value, str)
            and value
            for key, value in template_defaults.items()
        )
        or not isinstance(profiles_data, list)
        or isinstance(lifecycle_controls, Rejection)
    ):
        if not invalid_family_contracts and isinstance(lifecycle_controls, Rejection):
            return None, [
                _registry_diagnostic(
                    "REG_INVALID_LIFECYCLE_CONTROL",
                    path=source_path,
                    actual=_control_field("lifecycle_controls", lifecycle_controls),
                    expected=lifecycle_controls.expected,
                    message="Registry lifecycle control field does not match its contract.",
                )
            ]
        return None, [
            _registry_diagnostic(
                (
                    "REG_INVALID_FAMILY_CONTRACTS"
                    if invalid_family_contracts
                    else "REG_INVALID_SHAPE"
                ),
                path=source_path,
                actual="invalid registry collection",
                expected="closed string collections",
                message="Registry collections do not match the contract.",
            )
        ]

    profiles: list[DocumentProfile] = []
    for index, item in enumerate(profiles_data):
        if not isinstance(item, dict):
            return None, [
                _registry_diagnostic(
                    "REG_INVALID_SHAPE",
                    path=source_path,
                    actual=index,
                    expected="profile object",
                    message="Every registry profile must be an object.",
                )
            ]
        optional_profile_fields = {
            "frontmatter",
            "layer",
            "required_keys_by_status",
            "supersession",
            "authorized_initial_statuses",
            "current_allowed_statuses",
            "authored_type",
            "section_rules",
            "prose_language",
        }
        item_fields = set(item)
        if (
            not item_fields.issubset(PROFILE_FIELDS)
            or not PROFILE_FIELDS - optional_profile_fields <= item_fields
        ):
            return None, [
                _registry_diagnostic(
                    "REG_UNKNOWN_FIELD",
                    path=source_path,
                    actual=sorted(item_fields - PROFILE_FIELDS),
                    expected=sorted(PROFILE_FIELDS),
                    message=f"Profile {index} fields must match the closed contract.",
                )
            ]
        document_type = item.get("type")
        family_contract = (
            family_contracts.get(document_type, REGISTRY_CONTRACT)
            if isinstance(document_type, str)
            else REGISTRY_CONTRACT
        )
        profile = profile_from_data(item, family_contract=family_contract)
        if isinstance(profile, Rejection):
            identifier = item["id"] if isinstance(item.get("id"), str) else index
            return None, [
                _registry_diagnostic(
                    "REG_INVALID_SHAPE",
                    path=source_path,
                    actual={"profile": identifier, "field": profile.field},
                    expected=profile.expected,
                    message="Registry profile field does not match its contract.",
                    profile=identifier if isinstance(identifier, str) else None,
                )
            ]
        profiles.append(profile)

    registry = DocumentRegistry(
        schema_version=data["schema_version"],
        policy_authority=data["policy_authority"],
        human_contract=data["human_contract"],
        family_contracts=dict(family_contracts),
        canonical_key_order=canonical_key_order,
        forbidden_keys=dict(forbidden_keys),
        template_defaults=dict(template_defaults),
        types=types,
        profiles=tuple(profiles),
        lifecycle_controls=lifecycle_controls,
        topology_controls=topology_controls,
        identity_controls=identity_controls,
        archive_controls=archive_controls,
    )
    return registry, []


def _parse_registry_bytes(
    data: bytes, *, source_path: str
) -> tuple[DocumentRegistry | None, list[Diagnostic]]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        return None, [
            _registry_diagnostic(
                "REG_READ_ERROR",
                path=source_path,
                actual=f"byte {error.start}: {error.reason}",
                expected="valid UTF-8 JSON registry",
                message="Document-contract registry is not valid UTF-8 text.",
            )
        ]
    return _parse_registry_text(text, source_path=source_path)


def load_registry_structure(
    path: Path,
) -> tuple[DocumentRegistry | None, list[Diagnostic]]:
    """Load and validate the closed registry data model without filesystem policy."""

    source_path = str(path)
    try:
        data = path.read_bytes()
    except OSError as error:
        return None, [
            _registry_diagnostic(
                "REG_MISSING_REGISTRY",
                path=source_path,
                actual=str(error),
                expected="existing readable JSON registry",
                message="Document-contract registry could not be read.",
            )
        ]
    return _parse_registry_bytes(data, source_path=source_path)


def _registry_source_diagnostics(
    diagnostics: list[Diagnostic], *, source_path: str
) -> list[Diagnostic]:
    return [
        Diagnostic(
            code=item.code,
            path=source_path,
            profile=item.profile,
            actual=item.actual,
            expected=item.expected,
            contract=item.contract,
            template=item.template,
            fixable=item.fixable,
            message=item.message,
        )
        for item in diagnostics
    ]


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)
