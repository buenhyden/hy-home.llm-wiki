"""Parse one Registry profile object into a typed profile or a named rejection."""

from __future__ import annotations

from dataclasses import dataclass
import re

try:
    from .document_contract_types import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *


@dataclass(frozen=True)
class Rejection:
    """The Registry field path that failed and the contract it violated.

    A parser used to answer only `None`, so its caller could report a position
    and nothing else. An author then had to bisect the Registry by hand to find
    which of a profile's twenty-odd fields the parser had refused.
    """

    field: str
    expected: str


PROFILE_STRING_FIELDS = (
    "id",
    "type",
    "profile",
    "lifecycle_class",
    "retention_mode",
    "template",
    "exception_class",
)
PROFILE_ARRAY_FIELDS = (
    "targets",
    "required_keys",
    "optional_keys",
    "forbidden_keys",
    "allowed_statuses",
    "required_sections",
    "optional_sections",
    "forbidden_sections",
)
PROSE_LANGUAGES = frozenset({"ko-first", "ko-preferred", "owner-defined", "native"})
IDENTITY_FORM_TOKEN = re.compile(r"\{(?P<name>[a-z_]+)\}")
IDENTITY_FORM_TOKENS = frozenset(
    {
        "spec_id",
        "filename_number",
        "directory_number",
        "year_directory",
        "retired_prefix",
    }
)


def _valid_document_contract_cutover(registry: DocumentRegistry) -> bool:
    """Allow only the two recorded Registry 3 to 4 README status migrations."""

    cutover = registry.lifecycle_controls.document_contract_cutover
    if cutover is None:
        return False
    expected = {
        (
            "_workspace/README.md",
            "governance:readme-repository-surface",
            "draft",
            "active",
        ),
        (
            "docs/90.references/audits/README.md",
            "reference:readme-package",
            "draft",
            "active",
        ),
    }
    rows = [
        (row["path"], row["profile_id"], row["from"], row["to"])
        for row in cutover["transitions"]
    ]
    if len(rows) != len(expected) or set(rows) != expected:
        return False
    profiles = {profile.id: profile for profile in registry.profiles}
    return all(
        profile_id in profiles
        and path in profiles[profile_id].targets
        and after in profiles[profile_id].allowed_statuses
        for path, profile_id, _, after in rows
    )


def _string_tuple(value: object) -> tuple[str, ...] | None:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return None
    return tuple(value)


def _valid_identity_prefixes(
    keys: tuple[str, ...],
    prefixes: object,
    forms: dict[str, str],
) -> bool:
    """A key states either a literal prefix or a composed identity form.

    A composed form already carries its own leading text, so requiring a
    separate uppercase prefix for the same key would create two answers for
    one identity.
    """

    return (
        isinstance(prefixes, dict)
        and set(prefixes) == set(keys) - {"component"} - set(forms)
        and all(
            isinstance(prefix, str) and re.fullmatch(r"[A-Z]+", prefix)
            for prefix in prefixes.values()
        )
    )


def _valid_identity_field_set(present: set[str]) -> bool:
    """Accept the base identity fields with `identity_forms` as the one option.

    A family that states a literal prefix carries no form, so requiring the key
    everywhere would add an empty declaration to every profile that has nothing
    to compose.
    """

    return present in (
        STABLE_IDENTITY_FIELDS - {"identity_forms"},
        STABLE_IDENTITY_FIELDS,
    )


def _reject_identity_forms(keys: tuple[str, ...], forms: object) -> Rejection | None:
    """Accept only forms whose keys are declared and whose tokens are known."""

    field = "stable_identity.identity_forms"
    if not isinstance(forms, dict):
        return Rejection(field, "object")
    if not set(forms).issubset(set(keys) - {"component"}):
        return Rejection(field, "keys declared by stable_identity.keys")
    for form in forms.values():
        if not isinstance(form, str) or not form:
            return Rejection(field, "non-empty string form")
        if any(
            match.group("name") not in IDENTITY_FORM_TOKENS
            for match in IDENTITY_FORM_TOKEN.finditer(form)
        ):
            return Rejection(field, f"tokens drawn from {sorted(IDENTITY_FORM_TOKENS)}")
    return None


def _reject_profile_scalars(data: dict[str, object]) -> Rejection | None:
    for field in PROFILE_STRING_FIELDS:
        if not isinstance(data.get(field), str):
            return Rejection(field, "string")
    if "authored_type" in data and (
        not isinstance(data["authored_type"], str)
        or not re.fullmatch(r"[a-z][a-z0-9-]*/[a-z][a-z0-9-]*", data["authored_type"])
    ):
        return Rejection("authored_type", "family/kind string")
    if data["lifecycle_class"] not in LIFECYCLE_CLASSES:
        return Rejection("lifecycle_class", f"one of {sorted(LIFECYCLE_CLASSES)}")
    if data["retention_mode"] not in RETENTION_MODES:
        return Rejection("retention_mode", f"one of {sorted(RETENTION_MODES)}")
    if "prose_language" in data and (
        not isinstance(data["prose_language"], str)
        or data["prose_language"] not in PROSE_LANGUAGES
    ):
        return Rejection("prose_language", f"one of {sorted(PROSE_LANGUAGES)}")
    return None


def _profile_section_rules(data: dict[str, object]) -> dict[str, bool] | Rejection:
    rules = data.get("section_rules", {})
    if not isinstance(rules, dict) or (
        "section_rules" in data and set(rules) != {"ordered", "substantive"}
    ):
        return Rejection("section_rules", "ordered and substantive boolean fields")
    if any(type(value) is not bool for value in rules.values()):
        return Rejection("section_rules", "ordered and substantive boolean fields")
    return dict(rules)


def _profile_arrays(
    data: dict[str, object],
) -> dict[str, tuple[str, ...]] | Rejection:
    values: dict[str, tuple[str, ...]] = {}
    for field in PROFILE_ARRAY_FIELDS:
        converted = _string_tuple(data.get(field))
        if converted is None:
            return Rejection(field, "array of strings")
        values[field] = converted
    return values


def _profile_scalar_formats(data: dict[str, object]) -> dict[str, str] | Rejection:
    formats = data.get("scalar_formats")
    if not isinstance(formats, dict) or not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in formats.items()
    ):
        return Rejection("scalar_formats", "object of string keys to string formats")
    return dict(formats)


def _profile_transitions(
    data: dict[str, object],
) -> dict[str, tuple[str, ...]] | Rejection:
    transitions = data.get("transitions")
    if not isinstance(transitions, dict):
        return Rejection("transitions", "object")
    values: dict[str, tuple[str, ...]] = {}
    for key, value in transitions.items():
        converted = _string_tuple(value)
        if not isinstance(key, str) or converted is None:
            return Rejection("transitions", "string status keys to arrays of statuses")
        values[key] = converted
    return values


def _profile_conditional_keys(
    data: dict[str, object],
) -> dict[str, tuple[str, ...]] | Rejection:
    conditional = data.get("required_keys_by_status", {})
    if not isinstance(conditional, dict):
        return Rejection("required_keys_by_status", "object")
    values: dict[str, tuple[str, ...]] = {}
    for status, value in conditional.items():
        converted = _string_tuple(value)
        if (
            not isinstance(status, str)
            or converted is None
            or not converted
            or len(converted) != len(set(converted))
        ):
            return Rejection(
                "required_keys_by_status",
                "string status keys to non-empty arrays of distinct keys",
            )
        values[status] = converted
    return values


def _profile_stable_identity(
    data: dict[str, object],
) -> StableIdentity | Rejection:
    identity = data.get("stable_identity")
    if not isinstance(identity, dict):
        return Rejection("stable_identity", "object")
    if not _valid_identity_field_set(set(identity)):
        return Rejection("stable_identity", f"fields {sorted(STABLE_IDENTITY_FIELDS)}")
    if not isinstance(identity.get("kind"), str):
        return Rejection("stable_identity.kind", "string")
    if not isinstance(identity.get("path_number_source"), str):
        return Rejection("stable_identity.path_number_source", "string")
    keys = _string_tuple(identity.get("keys"))
    if keys is None:
        return Rejection("stable_identity.keys", "array of strings")
    if len(keys) != len(set(keys)):
        return Rejection("stable_identity.keys", "distinct keys")
    if not set(keys).issubset(STABLE_IDENTITY_KEYS):
        return Rejection(
            "stable_identity.keys", f"subset of {sorted(STABLE_IDENTITY_KEYS)}"
        )
    forms = identity.get("identity_forms", {})
    form_rejection = _reject_identity_forms(keys, forms)
    if form_rejection is not None:
        return form_rejection
    prefixes = identity.get("prefixes")
    if not _valid_identity_prefixes(keys, prefixes, dict(forms)):
        return Rejection(
            "stable_identity.prefixes",
            "an uppercase prefix for every declared key without a form",
        )
    if identity["kind"] not in STABLE_IDENTITY_KINDS:
        return Rejection(
            "stable_identity.kind", f"one of {sorted(STABLE_IDENTITY_KINDS)}"
        )
    if identity["path_number_source"] not in PATH_NUMBER_SOURCES:
        return Rejection(
            "stable_identity.path_number_source",
            f"one of {sorted(PATH_NUMBER_SOURCES)}",
        )
    return StableIdentity(
        kind=identity["kind"],
        keys=keys,
        path_number_source=identity["path_number_source"],
        prefixes=dict(prefixes),
        identity_forms=dict(forms),
    )


def _reject_layer(layer: object, required_keys: tuple[str, ...]) -> Rejection | None:
    # `layer` used to be free text every profile repeated in prose. A profile
    # now either pins one exact value (a document can no longer invent a
    # second name for the same area) or requires the key without pinning it
    # (D4: a profile spanning stages that name different areas, such as
    # sdlc:readme-docs-stage, needs the key present but cannot pin one value
    # across all of them). A pin without the key declared is still refused.
    if not isinstance(layer, str):
        return Rejection("layer", "string")
    if layer and "layer" not in required_keys:
        return Rejection("layer", "a value only when required_keys declares `layer`")
    return None


def _reject_readme(readme: object) -> Rejection | None:
    if not isinstance(readme, dict):
        return Rejection("readme", "object")
    if set(readme) != README_FIELDS:
        return Rejection("readme", f"fields {sorted(README_FIELDS)}")
    if not isinstance(readme.get("documents_table"), bool):
        return Rejection("readme.documents_table", "boolean")
    if not isinstance(readme.get("index"), bool):
        return Rejection("readme.index", "boolean")
    if not isinstance(readme.get("related_section"), str):
        return Rejection("readme.related_section", "string")
    return None


def _reject_placeholders(placeholders: object) -> Rejection | None:
    if not isinstance(placeholders, dict):
        return Rejection("placeholders", "object")
    if set(placeholders) != PLACEHOLDER_FIELDS:
        return Rejection("placeholders", f"fields {sorted(PLACEHOLDER_FIELDS)}")
    if not isinstance(placeholders.get("tokens"), list) or not all(
        isinstance(item, str) for item in placeholders["tokens"]
    ):
        return Rejection("placeholders.tokens", "array of strings")
    if not isinstance(placeholders.get("reject_authoring_comments"), bool):
        return Rejection("placeholders.reject_authoring_comments", "boolean")
    return None


def _reject_conditional_relations(
    conditional: dict[str, tuple[str, ...]],
    allowed_statuses: tuple[str, ...],
    optional_keys: tuple[str, ...],
) -> Rejection | None:
    field = "required_keys_by_status"
    if not set(conditional).issubset(allowed_statuses):
        return Rejection(field, "statuses drawn from allowed_statuses")
    if tuple(conditional) != tuple(
        status for status in allowed_statuses if status in conditional
    ):
        return Rejection(field, "statuses in allowed_statuses order")
    for keys in conditional.values():
        if not set(keys).issubset(optional_keys):
            return Rejection(field, "keys drawn from optional_keys")
        if keys != tuple(key for key in CANONICAL_KEYS if key in keys):
            return Rejection(field, "keys in canonical order")
    return None


def _reject_supersession_shape(data: object) -> Rejection | None:
    if not isinstance(data, dict):
        return Rejection("supersession", "object")
    if set(data) != SUPERSESSION_FIELDS:
        return Rejection("supersession", f"fields {sorted(SUPERSESSION_FIELDS)}")
    for field in sorted(SUPERSESSION_FIELDS - {"bidirectional"}):
        if not isinstance(data.get(field), str):
            return Rejection(f"supersession.{field}", "string")
    if data.get("bidirectional") is not True:
        return Rejection("supersession.bidirectional", "true")
    return None


def _reject_supersession_bindings(
    data: dict[str, object],
    *,
    profile_id: str,
    identity_keys: tuple[str, ...],
    arrays: dict[str, tuple[str, ...]],
    transitions: dict[str, tuple[str, ...]],
    scalar_formats: dict[str, str],
) -> Rejection | None:
    relation_keys = {data["superseded_by_key"], data["supersedes_key"]}
    if data["identity_key"] not in identity_keys:
        return Rejection(
            "supersession.identity_key", "a key declared by stable_identity.keys"
        )
    if data["superseded_status"] not in arrays["allowed_statuses"]:
        return Rejection(
            "supersession.superseded_status", "a status in allowed_statuses"
        )
    if transitions.get(data["superseded_status"]) != ():
        return Rejection(
            "supersession.superseded_status", "a terminal status in transitions"
        )
    if data["superseded_by_key"] == data["supersedes_key"]:
        return Rejection(
            "supersession.supersedes_key", "a key distinct from superseded_by_key"
        )
    if relation_keys - set(arrays["optional_keys"]):
        return Rejection("supersession", "relation keys declared by optional_keys")
    if relation_keys & set(arrays["forbidden_keys"]):
        return Rejection("supersession", "relation keys absent from forbidden_keys")
    if any(
        scalar_formats.get(key) not in {None, "stable-artifact-id"}
        for key in relation_keys
    ):
        return Rejection(
            "supersession", "typed relation arrays or stable-artifact-id scalar format"
        )
    if data["target_profile"] != profile_id:
        return Rejection("supersession.target_profile", "this profile's own id")
    if relation_keys != SUPERSESSION_METADATA_KEYS:
        return Rejection(
            "supersession", f"relation keys {sorted(SUPERSESSION_METADATA_KEYS)}"
        )
    # Only `required_keys` is checked here. The matching `optional_keys`,
    # `forbidden_keys`, and `scalar_formats` comparisons could not fire: the
    # earlier declaration, exclusion, and format checks already force each of
    # those intersections to equal the relation keys.
    if set(arrays["required_keys"]) & SUPERSESSION_METADATA_KEYS:
        return Rejection("required_keys", "no supersession relation key")
    return None


def _profile_supersession(
    data: dict[str, object],
    *,
    identity_keys: tuple[str, ...],
    arrays: dict[str, tuple[str, ...]],
    transitions: dict[str, tuple[str, ...]],
    scalar_formats: dict[str, str],
) -> Supersession | Rejection | None:
    declared = data.get("supersession")
    if declared is None:
        if SUPERSESSION_METADATA_KEYS & (
            set(arrays["required_keys"])
            | set(arrays["optional_keys"])
            | set(arrays["forbidden_keys"])
            | set(scalar_formats)
        ):
            return Rejection(
                "supersession",
                "a declaration whenever a supersession relation key is used",
            )
        return None
    shape = _reject_supersession_shape(declared)
    if shape is not None:
        return shape
    assert isinstance(declared, dict)
    bindings = _reject_supersession_bindings(
        declared,
        profile_id=str(data["id"]),
        identity_keys=identity_keys,
        arrays=arrays,
        transitions=transitions,
        scalar_formats=scalar_formats,
    )
    if bindings is not None:
        return bindings
    return Supersession(
        identity_key=declared["identity_key"],
        superseded_status=declared["superseded_status"],
        superseded_by_key=declared["superseded_by_key"],
        supersedes_key=declared["supersedes_key"],
        target_profile=declared["target_profile"],
        bidirectional=True,
    )


def profile_from_data(
    data: dict[str, object],
    *,
    family_contract: str = REGISTRY_CONTRACT,
) -> DocumentProfile | Rejection:
    """Build one profile, or name the first field that violates its contract."""

    scalars = _reject_profile_scalars(data)
    if scalars is not None:
        return scalars
    native_skill = data["id"] == "governance:skill" and data.get("frontmatter") == {
        "mode": "agent-skill"
    }
    expected_frontmatter = (
        {"mode": "absent"} if data["exception_class"] == "native-format" else None
    )
    if not native_skill and data.get("frontmatter") != expected_frontmatter:
        return Rejection(
            "frontmatter",
            "absent for native-format; agent-skill only for governance:skill",
        )
    if native_skill and data["exception_class"] != "none":
        return Rejection(
            "frontmatter", "agent-skill retains the governed document contract"
        )
    arrays = _profile_arrays(data)
    if isinstance(arrays, Rejection):
        return arrays
    section_rules = _profile_section_rules(data)
    if isinstance(section_rules, Rejection):
        return section_rules
    scalar_formats = _profile_scalar_formats(data)
    if isinstance(scalar_formats, Rejection):
        return scalar_formats
    transitions = _profile_transitions(data)
    if isinstance(transitions, Rejection):
        return transitions
    conditional = _profile_conditional_keys(data)
    if isinstance(conditional, Rejection):
        return conditional
    identity = _profile_stable_identity(data)
    if isinstance(identity, Rejection):
        return identity
    layer = data.get("layer", "")
    for rejection in (
        _reject_layer(layer, arrays["required_keys"]),
        _reject_readme(data.get("readme")),
        _reject_placeholders(data.get("placeholders")),
        _reject_conditional_relations(
            conditional, arrays["allowed_statuses"], arrays["optional_keys"]
        ),
    ):
        if rejection is not None:
            return rejection
    supersession = _profile_supersession(
        data,
        identity_keys=identity.keys,
        arrays=arrays,
        transitions=transitions,
        scalar_formats=scalar_formats,
    )
    if isinstance(supersession, Rejection):
        return supersession
    lifecycle_statuses: dict[str, tuple[str, ...]] = {}
    for field in ("authorized_initial_statuses", "current_allowed_statuses"):
        converted = _string_tuple(data.get(field, []))
        if (
            converted is None
            or len(converted) != len(set(converted))
            or not set(converted).issubset(arrays["allowed_statuses"])
        ):
            return Rejection(field, "unique statuses declared in allowed_statuses")
        lifecycle_statuses[field] = converted
    if lifecycle_statuses["current_allowed_statuses"] and supersession is None:
        return Rejection("current_allowed_statuses", "supersession profile declaration")
    return DocumentProfile(
        id=data["id"],
        document_type=data["type"],
        profile=data["profile"],
        lifecycle_class=data["lifecycle_class"],
        retention_mode=data["retention_mode"],
        layer=layer,
        stable_identity=identity,
        targets=arrays["targets"],
        required_keys=arrays["required_keys"],
        required_keys_by_status=conditional,
        optional_keys=arrays["optional_keys"],
        forbidden_keys=arrays["forbidden_keys"],
        scalar_formats=scalar_formats,
        allowed_statuses=arrays["allowed_statuses"],
        transitions=transitions,
        required_sections=arrays["required_sections"],
        optional_sections=arrays["optional_sections"],
        forbidden_sections=arrays["forbidden_sections"],
        template=data["template"],
        readme=dict(data["readme"]),
        placeholders=dict(data["placeholders"]),
        exception_class=data["exception_class"],
        family_contract=family_contract,
        supersession=supersession,
        frontmatter_mode=(data.get("frontmatter") or {}).get("mode", "flat"),
        section_rules=section_rules,
        prose_language=data.get("prose_language"),
        authorized_initial_statuses=lifecycle_statuses["authorized_initial_statuses"],
        current_allowed_statuses=lifecycle_statuses["current_allowed_statuses"],
        authored_type=data.get("authored_type"),
    )


def _validate_lifecycle_extensions(registry: DocumentRegistry, add) -> None:
    """Validate finite generation aliases and the Task receipt binding."""

    controls = registry.lifecycle_controls
    profiles_by_id = {item.id: item for item in registry.profiles}
    if registry.schema_version in {"3.0.0", "4.0.0", "6.0.0"}:
        previous = controls.previous_generation
        authorization = controls.authorization
        if registry.schema_version in {
            "4.0.0",
            "6.0.0",
        } and not _valid_document_contract_cutover(registry):
            add(
                "REG_INVALID_LIFECYCLE_CONTROL",
                actual=controls.document_contract_cutover,
                expected="the two recorded Registry 3 to 4 README migrations",
                message="Registry 3 to 4 cutover must declare only the two exact README migrations.",
            )
        if previous is None or authorization is None:
            add(
                "REG_INVALID_LIFECYCLE_CONTROL",
                actual="missing lifecycle extension",
                expected="previous_generation and authorization",
                message="Current Registry generation requires lifecycle extension controls.",
            )
        else:
            alias_keys: set[tuple[str, str]] = set()
            for alias in previous["aliases"]:
                key = (alias["profile_id"], alias["from"])
                profile = profiles_by_id.get(alias["profile_id"])
                if (
                    key in alias_keys
                    or profile is None
                    or (
                        alias["to"] not in profile.allowed_statuses
                        and not (
                            registry.schema_version in {"4.0.0", "6.0.0"}
                            and (alias["profile_id"], alias["from"], alias["to"])
                            in {
                                ("sdlc:spec", "active", "in-progress"),
                                ("sdlc:plan", "approved", "ready"),
                                ("sdlc:plan", "active", "in-progress"),
                            }
                        )
                    )
                ):
                    add(
                        "REG_INVALID_LIFECYCLE_CONTROL",
                        actual=dict(alias),
                        expected="unique historical alias to a current profile status",
                        message="Historical lifecycle status alias is invalid.",
                    )
                alias_keys.add(key)
            task_profile = profiles_by_id.get(authorization["task_profile"])
            if (
                task_profile is None
                or task_profile.document_type != "sdlc"
                or authorization["key"] not in task_profile.optional_keys
                or authorization["heading"]
                not in (
                    set(task_profile.required_sections)
                    | set(task_profile.optional_sections)
                )
            ):
                add(
                    "REG_INVALID_LIFECYCLE_CONTROL",
                    actual=dict(authorization),
                    expected="registered Task profile and optional authorization key",
                    message="Lifecycle authorization binding is invalid.",
                )
