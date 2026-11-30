#!/usr/bin/env python3
"""Render provider-native adapters from common intent and native metadata."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parents[2]
COMMON_MANIFEST = Path(".agents/roles/role-projections.json")
COMMON_SCHEMA = (
    "../../docs/99.templates/contracts/provider-role-projections.schema.json"
)
PROVIDER_MANIFESTS = {
    "claude": Path(".claude/role-projections.json"),
    "codex": Path(".codex/role-projections.json"),
}
PROVIDER_SCHEMAS = {
    provider: f"../docs/99.templates/contracts/{provider}-role-projections.schema.json"
    for provider in PROVIDER_MANIFESTS
}
MODEL_CLASSES = frozenset({"reasoning", "operations", "implementation", "bounded"})
PROVIDER_DIRECTORIES = {
    "claude": Path(".claude/agents"),
    "codex": Path(".codex/agents"),
}
OUTPUT_SUFFIXES = {"claude": ".md", "codex": ".toml"}
ROLE_ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]*$")
NATIVE_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
TEMPLATE_TOKEN = re.compile(r"__[A-Z][A-Z0-9_]*__")


def _load_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} cannot be loaded: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must contain a JSON object")
    return value


def _closed_object(
    value: object,
    schema: dict[str, Any],
    location: str,
) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{location} must be an object")
    allowed = set(schema.get("properties", {}))
    required = set(schema.get("required", []))
    unknown = set(value) - allowed
    missing = required - set(value)
    if unknown:
        raise ValueError(f"{location} has unknown keys: {sorted(unknown)}")
    if missing:
        raise ValueError(f"{location} is missing required keys: {sorted(missing)}")
    return value


def _required_string(value: object, location: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{location} must be a non-empty string")
    return value


def _native_identifier(value: object, location: str) -> str:
    value = _required_string(value, location)
    if not NATIVE_IDENTIFIER.fullmatch(value):
        raise ValueError(f"{location} must be a single-line native identifier")
    return value


def _validate_const(value: object, schema: dict[str, Any], location: str) -> None:
    if "const" in schema and (
        type(value) is not type(schema["const"]) or value != schema["const"]
    ):
        raise ValueError(f"{location} must be {schema['const']!r}")


def _schema_definition(schema: dict[str, Any], name: str) -> dict[str, Any]:
    definitions = schema.get("$defs")
    if not isinstance(definitions, dict) or not isinstance(definitions.get(name), dict):
        raise ValueError(f"projection schema is missing closed definition {name}")
    definition = definitions[name]
    if definition.get("additionalProperties") is not False:
        raise ValueError(f"projection schema definition {name} must be closed")
    return definition


def _load_schema(root: Path, path: Path, reference: str, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file: {path}")
    _regular_path(root, path)
    schema_path = Path(os.path.normpath(path.parent / reference))
    if not schema_path.is_relative_to(root):
        raise ValueError(f"{label} schema escapes repository")
    _regular_path(root, schema_path)
    if not schema_path.is_file():
        raise ValueError(f"{label} schema is missing: {schema_path}")
    schema = _load_json_object(schema_path, f"{label} schema")
    if schema.get("additionalProperties") is not False:
        raise ValueError(f"{label} schema must be closed")
    return schema


def _validate_header(
    root: Path, path: Path, reference: str, label: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    _regular_path(root, path)
    if not path.is_file():
        raise ValueError(f"{label} must be a regular file: {path}")
    manifest = _load_json_object(path, label)
    if manifest.get("$schema") != reference:
        raise ValueError(f"{label} $schema must be {reference}")
    schema = _load_schema(root, path, reference, label)
    _closed_object(manifest, schema, label)
    for field in ("$schema", "schema_version"):
        _validate_const(
            manifest[field], schema["properties"][field], f"{label}.{field}"
        )
    return manifest, schema


def _validate_common(root: Path) -> dict[str, Any]:
    _regular_path(root, root / ".agents/roles")
    path = root / COMMON_MANIFEST
    manifest, schema = _validate_header(root, path, COMMON_SCHEMA, "common projection")
    roles = manifest["roles"]
    if not isinstance(roles, list) or not roles:
        raise ValueError("common roles must be a non-empty array")
    role_schema = _schema_definition(schema, "role")
    role_ids: list[str] = []
    for index, value in enumerate(roles):
        role = _closed_object(value, role_schema, f"roles[{index}]")
        role_id = _required_string(role["role_id"], f"roles[{index}].role_id")
        if not ROLE_ID_PATTERN.fullmatch(role_id):
            raise ValueError(f"invalid role ID: {role_id}")
        if role["canonical_role"] != f".agents/roles/{role_id}.md":
            raise ValueError(f"role {role_id} has mismatched canonical path")
        _required_string(role["description"], f"roles[{index}].description")
        if role["model_class"] not in MODEL_CLASSES:
            raise ValueError(f"role {role_id} has unknown model class")
        _regular_path(root, root / role["canonical_role"])
        role_ids.append(role_id)
    if role_ids != sorted(set(role_ids)):
        raise ValueError("common role IDs must be sorted and unique")
    canonical_ids = sorted(
        path.stem
        for path in (root / ".agents/roles").glob("*.md")
        if path.name != "README.md"
    )
    if role_ids != canonical_ids:
        raise ValueError("common role IDs must exactly match canonical role filenames")
    return manifest


def _validate_model_policy(value: object, label: str) -> None:
    policy = value if isinstance(value, dict) else None
    if policy is None or set(policy) != {
        "eligible_alternatives",
        "excluded_models",
        "usage_restrictions",
    }:
        raise ValueError(f"{label} has missing or unknown model policy fields")
    alternatives = policy["eligible_alternatives"]
    if not isinstance(alternatives, dict) or set(alternatives) != MODEL_CLASSES:
        raise ValueError(f"{label} alternatives must have four model classes")
    for class_name, entries in alternatives.items():
        _string_list(entries, f"{label}.{class_name}", allow_empty=True)
    _string_list(
        policy["excluded_models"], f"{label}.excluded_models", allow_empty=True
    )
    restrictions = policy["usage_restrictions"]
    if not isinstance(restrictions, dict):
        raise ValueError(f"{label}.usage_restrictions must be an object")
    for model, reason in restrictions.items():
        _required_string(model, f"{label}.usage_restrictions key")
        _required_string(reason, f"{label}.usage_restrictions.{model}")


def _string_list(value: object, label: str, *, allow_empty: bool = False) -> None:
    if not isinstance(value, list) or (not value and not allow_empty):
        raise ValueError(
            f"{label} must be a {'possibly empty ' if allow_empty else ''}array"
        )
    if any(not isinstance(item, str) or not item for item in value):
        raise ValueError(f"{label} items must be non-empty strings")
    if len(value) != len(set(value)):
        raise ValueError(f"{label} items must be unique")


def _validate_native(root: Path, provider: str, role_ids: set[str]) -> dict[str, Any]:
    path = root / PROVIDER_MANIFESTS[provider]
    manifest, schema = _validate_header(
        root, path, PROVIDER_SCHEMAS[provider], f"{provider} projection"
    )
    if manifest["provider"] != provider:
        raise ValueError(f"{provider} projection has mismatched provider")
    selection = manifest["model_selection"]
    if selection not in {"configured", "intake"}:
        raise ValueError(f"{provider} model_selection is invalid")
    templates_schema = _schema_definition(schema, "templates")
    templates = _closed_object(
        manifest["templates"], templates_schema, f"{provider}.templates"
    )
    for key in ("role", "skill"):
        _validate_const(
            templates[key],
            templates_schema["properties"][key],
            f"{provider}.templates.{key}",
        )
        target = _resolve_under(root, templates[key], f"{provider} template")
        if not target.is_file():
            raise ValueError(f"{provider} template is missing: {target}")
    classes = manifest["classes"]
    if not isinstance(classes, dict) or set(classes) != MODEL_CLASSES:
        raise ValueError(f"{provider} classes must have exactly four entries")
    class_schema = _schema_definition(schema, "class")
    for class_name, value in classes.items():
        entry = _closed_object(value, class_schema, f"{provider}.classes.{class_name}")
        if selection == "intake":
            if entry:
                raise ValueError(f"{provider} intake class {class_name} must be empty")
        else:
            _native_identifier(
                entry.get("model"), f"{provider}.classes.{class_name}.model"
            )
            if provider == "codex":
                _native_identifier(
                    entry.get("reasoning_effort"),
                    f"{provider}.classes.{class_name}.reasoning_effort",
                )
            elif "effort" in entry:
                _validate_const_or_enum(
                    entry["effort"],
                    class_schema["properties"]["effort"],
                    f"{provider}.classes.{class_name}.effort",
                )
    overrides = manifest["role_overrides"]
    if not isinstance(overrides, dict) or set(overrides) != role_ids:
        raise ValueError(f"{provider} role overrides must exactly match common roles")
    override_schema = _schema_definition(schema, "role_override")
    for role_id, value in overrides.items():
        entry = _closed_object(
            value, override_schema, f"{provider}.role_overrides.{role_id}"
        )
        if provider == "claude":
            tools = entry["tools"]
            _string_list(tools, f"{provider}.role_overrides.{role_id}.tools")
            pattern = re.compile(
                override_schema["properties"]["tools"]["items"]["pattern"]
            )
            if any(not pattern.fullmatch(tool) for tool in tools):
                raise ValueError(f"{provider} role {role_id} has invalid tool name")
        elif "sandbox_mode" in entry and entry["sandbox_mode"] != "read-only":
            raise ValueError(f"{provider} role {role_id} has invalid sandbox")
    skill_schema = _schema_definition(schema, "skill_policy")
    skill_policy = _closed_object(
        manifest["skill_policy"], skill_schema, f"{provider}.skill_policy"
    )
    for key in skill_schema["required"]:
        _validate_const(
            skill_policy[key],
            skill_schema["properties"][key],
            f"{provider}.skill_policy.{key}",
        )
    policy = manifest["model_policy"]
    if selection == "intake":
        if policy != {}:
            raise ValueError(f"{provider} intake model policy must be empty")
    else:
        _validate_model_policy(policy, f"{provider}.model_policy")
        defaults = {entry["model"] for entry in classes.values()}
        excluded = set(policy["excluded_models"])
        if defaults & excluded:
            raise ValueError(f"{provider} default models cannot be excluded")
    return manifest


def _validate_const_or_enum(value: object, schema: dict[str, Any], label: str) -> None:
    if "const" in schema:
        _validate_const(value, schema, label)
    elif value not in schema.get("enum", ()):
        raise ValueError(f"{label} must be one of {schema.get('enum', [])}")


def load_projection_manifests(
    root: Path,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Load the common role inventory and both closed native sources."""

    root = Path(root).resolve()
    common = _validate_common(root)
    role_ids = {role["role_id"] for role in common["roles"]}
    providers = {
        provider: _validate_native(root, provider, role_ids)
        for provider in PROVIDER_DIRECTORIES
    }
    return common, providers


def _resolve_under(root: Path, relative: str, label: str) -> Path:
    root = root.resolve()
    lexical = _regular_path(root, root / relative)
    target = lexical.resolve()
    if not target.is_relative_to(root):
        raise ValueError(f"{label} must remain inside the repository: {relative}")
    return target


def _replace_tokens(template: str, values: dict[str, str], label: str) -> str:
    known = re.compile(
        "|".join(re.escape(token) for token in sorted(values, key=len, reverse=True))
    )
    unknown = sorted(set(TEMPLATE_TOKEN.findall(known.sub("", template))))
    if unknown:
        raise ValueError(f"{label} has unknown template tokens: {unknown}")
    rendered = known.sub(lambda match: values[match.group()], template)
    remaining = sorted(set(TEMPLATE_TOKEN.findall(rendered)))
    if remaining:
        raise ValueError(f"{label} retains unresolved tokens: {remaining}")
    return rendered


def _toml_escape(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)[1:-1].replace("\x7f", "\\u007f")


def _yaml_scalar(value: str) -> str:
    """Keep ordinary descriptions stable and quote unsafe YAML scalars."""

    if (
        value == value.strip()
        and re.fullmatch(r"[A-Za-z0-9][^\r\n\t]*", value)
        and not any(separator in value for separator in "\u0085\u2028\u2029")
    ):
        try:
            parsed = yaml.safe_load(value)
        except yaml.YAMLError:
            parsed = None
        if isinstance(parsed, str) and parsed == value:
            return value
    return _yaml_quoted_scalar(value)


def _yaml_quoted_scalar(value: str) -> str:
    """Serialize a string as one quoted YAML scalar, including Unicode breaks."""

    quoted = yaml.safe_dump(
        value, default_style='"', allow_unicode=False, width=2**31 - 1
    ).rstrip("\n")
    if "\n" in quoted:
        raise ValueError("description could not be serialized as one YAML scalar")
    return quoted


def _optional_line(rendered: str) -> str:
    """Render an optional adapter line, or nothing when the role omits it.

    An omitted permission field is not the same as an empty one: Claude grants
    every subagent tool when `tools` is absent, and Codex inherits the parent
    sandbox when `sandbox_mode` is absent. Only a role that declares the field
    receives a line.
    """

    return f"{rendered}\n" if rendered else ""


def render_all(
    root: Path, common: dict[str, Any], providers: dict[str, dict[str, Any]]
) -> dict[Path, str]:
    """Render every registered Claude and Codex adapter deterministically."""

    root = Path(root).resolve()
    templates = {
        provider: _resolve_under(
            root, native["templates"]["role"], "template"
        ).read_text(encoding="utf-8")
        for provider, native in providers.items()
    }
    rendered: dict[Path, str] = {}
    for role in common["roles"]:
        role_id = role["role_id"]
        claude = providers["claude"]
        codex = providers["codex"]
        claude_class = claude["classes"][role["model_class"]]
        codex_class = codex["classes"][role["model_class"]]
        claude_path = root / PROVIDER_DIRECTORIES["claude"] / f"{role_id}.md"
        claude_tools = claude["role_overrides"][role_id]["tools"]
        claude_text = _replace_tokens(
            templates["claude"],
            {
                "__ROLE_ID__": role_id,
                "__ROLE_SUMMARY__": _yaml_scalar(role["description"]),
                "__CLAUDE_MODEL_LINE__": _optional_line(
                    f"model: {_yaml_scalar(claude_class['model'])}"
                    if claude_class
                    else ""
                ),
                "__CLAUDE_OPTIONAL_LINES__": _optional_line(
                    f"effort: {claude_class['effort']}"
                    if claude_class.get("effort")
                    else ""
                )
                + _optional_line(f"tools: {', '.join(claude_tools)}"),
            },
            claude_path.relative_to(root).as_posix(),
        )
        route_marker = f"Canonical role: {role['canonical_role']}"
        if claude_text.count(route_marker) != 1:
            raise ValueError(
                f"{claude_path.relative_to(root).as_posix()} must contain one "
                "canonical role marker"
            )
        rendered[claude_path] = claude_text.replace(
            route_marker,
            f"Canonical role: [{role_id}](../../{role['canonical_role']})",
        )
        codex_path = root / PROVIDER_DIRECTORIES["codex"] / f"{role_id}.toml"
        codex_sandbox = codex["role_overrides"][role_id].get("sandbox_mode")
        rendered[codex_path] = _replace_tokens(
            templates["codex"],
            {
                "__ROLE_ID__": role_id,
                "__ROLE_SUMMARY__": _toml_escape(role["description"]),
                "__CODEX_MODEL_LINES__": (
                    f'model = "{_toml_escape(codex_class["model"])}"\n'
                    f'model_reasoning_effort = "{_toml_escape(codex_class["reasoning_effort"])}"\n'
                    if codex_class
                    else ""
                ),
                "__CODEX_SANDBOX_LINE__": _optional_line(
                    f'sandbox_mode = "{_toml_escape(codex_sandbox)}"'
                    if codex_sandbox
                    else ""
                ),
            },
            codex_path.relative_to(root).as_posix(),
        )
    rendered.update(render_skills(root, providers))
    return rendered


def _regular_path(root: Path, path: Path) -> Path:
    """Reject symlink and mount components before accessing owned assets."""

    relative = path.relative_to(root)
    current = root
    for part in relative.parts:
        if part in {".", ".."}:
            raise ValueError(f"projection path must remain inside repository: {path}")
        current = current / part
        if current.is_symlink():
            raise ValueError(f"projection path must not contain a symlink: {current}")
        if current.is_mount():
            raise ValueError(f"projection path must not cross a mount: {current}")
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            continue
        if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
            raise ValueError(
                f"projection path must be a regular file or directory: {current}"
            )
    return path


def render_skills(root: Path, providers: dict[str, dict[str, Any]]) -> dict[Path, str]:
    """Expose filesystem-derived skills without copying their common body."""

    root = Path(root).resolve()
    source = _regular_path(root, root / ".agents/skills")
    if not source.is_dir():
        raise ValueError("canonical skills directory is missing")
    forms = {
        provider: _regular_path(root, root / native["templates"]["skill"]).read_text(
            encoding="utf-8"
        )
        for provider, native in providers.items()
    }
    rendered: dict[Path, str] = {}
    for directory in sorted(source.iterdir()):
        _regular_path(root, directory)
        if directory.name == "README.md" and directory.is_file():
            continue
        if not directory.is_dir() or not ROLE_ID_PATTERN.fullmatch(directory.name):
            raise ValueError(f"unexpected canonical skill entry: {directory.name}")
        path = _regular_path(root, directory / "SKILL.md")
        text = path.read_text(encoding="utf-8")
        parts = re.split(r"(?m)^---[ \t]*$", text, maxsplit=2)
        if len(parts) != 3 or parts[0] != "":
            raise ValueError(f"skill requires opening frontmatter: {path}")
        try:
            header = yaml.safe_load(parts[1])
        except yaml.YAMLError as exc:
            raise ValueError(f"invalid skill frontmatter: {path}") from exc
        if not isinstance(header, dict) or header.get("name") != directory.name:
            raise ValueError(f"skill name must match its directory: {path}")
        description = _required_string(
            header.get("description"), f"{path}: description"
        )
        if (
            len(description) > 1024
            or len(directory.name) > 64
            or "--" in directory.name
            or directory.name.endswith("-")
        ):
            raise ValueError(f"invalid native skill name or description: {path}")
        values = {
            "__SKILL_NAME__": directory.name,
            "__SKILL_DESCRIPTION_JSON__": _yaml_quoted_scalar(description),
        }
        outputs = {
            "claude": root / ".claude/skills" / directory.name / "SKILL.md",
            "codex": directory / "agents/openai.yaml",
        }
        for provider, output in outputs.items():
            _regular_path(root, output)
            provider_values = {
                **values,
                "__CLAUDE_SKILL_INVOCATION__": str(
                    providers["claude"]["skill_policy"]["disable_model_invocation"]
                ).lower(),
                "__CODEX_SKILL_INVOCATION__": str(
                    providers["codex"]["skill_policy"]["allow_implicit_invocation"]
                ).lower(),
            }
            rendered[output] = _replace_tokens(
                forms[provider], provider_values, str(output)
            )
    if not rendered:
        raise ValueError("canonical skills directory must contain skills")
    return rendered


def _validate_output_set(root: Path, rendered: dict[Path, str]) -> dict[Path, str]:
    root = root.resolve()
    relative_paths = {
        path: _regular_path(root, path).relative_to(root).as_posix()
        for path in rendered
    }
    common, providers = load_projection_manifests(root)
    expected_rendered = render_all(root, common, providers)
    if set(rendered) != set(expected_rendered):
        raise ValueError("projection output set must exactly match canonical inputs")
    if rendered != expected_rendered:
        raise ValueError("projection output bytes must match current manifest inputs")
    # Unknown output files are reported rather than overwritten or deleted.
    observed: set[Path] = set()
    directories = {
        *(root / directory for directory in PROVIDER_DIRECTORIES.values()),
        root / ".claude/skills",
        *(path.parent for path in expected_rendered if path.name == "openai.yaml"),
    }
    for directory in sorted(directories):
        location = _regular_path(root, directory)
        if not location.exists():
            continue
        for candidate in location.rglob("*"):
            _regular_path(root, candidate)
            if candidate.is_file():
                observed.add(candidate)
    unexpected = observed - set(expected_rendered)
    if unexpected:
        raise ValueError(
            "unexpected provider output files: "
            + str(sorted(path.relative_to(root).as_posix() for path in unexpected))
        )
    return relative_paths


def check_projections(root: Path, rendered: dict[Path, str]) -> tuple[str, ...]:
    """Return registered adapters whose current bytes differ without writing."""

    drift: list[str] = []
    relative_paths = _validate_output_set(Path(root), rendered)
    for path, text in rendered.items():
        relative = relative_paths[path]
        try:
            current = path.read_bytes()
        except OSError:
            current = None
        if current != text.encode("utf-8"):
            drift.append(relative)
    return tuple(sorted(drift))


def write_projections(root: Path, rendered: dict[Path, str]) -> tuple[str, ...]:
    """Write only drifted adapters already registered by the manifest."""

    changed: list[str] = []
    relative_paths = _validate_output_set(Path(root), rendered)
    for path, text in rendered.items():
        relative = relative_paths[path]
        content = text.encode("utf-8")
        try:
            current = path.read_bytes()
        except OSError:
            current = None
        if current != content:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            changed.append(relative)
    return tuple(sorted(changed))


def derive_intake(root: Path) -> None:
    """Remove source-workspace model choices in a release preview only."""

    root = Path(root).resolve()
    preview_parts = Path("_workspace/repo-support/previews").parts
    if (
        not any(
            root.parts[index : index + len(preview_parts)] == preview_parts
            for index in range(len(root.parts) - len(preview_parts))
        )
        or (root / ".git").exists()
    ):
        raise ValueError("intake derivation is limited to a release preview")
    _common, providers = load_projection_manifests(root)
    for provider, native in providers.items():
        if native["model_selection"] == "intake":
            continue
        path = _regular_path(root, root / PROVIDER_MANIFESTS[provider])
        projected = {
            **native,
            "model_selection": "intake",
            "classes": {class_name: {} for class_name in native["classes"]},
            "model_policy": {},
        }
        path.write_text(_prettier_json(projected), encoding="utf-8")
    load_projection_manifests(root)


_SCALAR_ARRAY = re.compile(
    r'^(?P<head>[^\n]*)\[\n(?P<body>(?: +(?:"(?:[^"\\]|\\.)*"|[-0-9.eE+]+|true|false|null),?\n)+) *\](?P<tail>,?)$',
    re.MULTILINE,
)


def _prettier_json(value: object) -> str:
    """Serialize JSON the way the pinned Prettier lays it out (printWidth 100).

    ponytail: only arrays of ASCII scalars match Prettier; nested arrays,
    numeric fills and wide characters do not. The derived projections hold
    only schema-bound ASCII `tools` arrays.
    """

    def collapse(match: re.Match[str]) -> str:
        items = [line.strip().rstrip(",") for line in match["body"].splitlines()]
        line = f"{match['head']}[{', '.join(items)}]{match['tail']}"
        return line if len(line) <= 100 else match[0]

    text = json.dumps(value, indent=2, ensure_ascii=False)
    return _SCALAR_ARRAY.sub(collapse, text) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render or check provider-native role and skill adapters.",
        epilog=(
            "--derive-intake writes only inside "
            "_workspace/repo-support/previews/** after release-prep "
            "copies the tracked template."
        ),
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--derive-intake", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.derive_intake:
            derive_intake(ROOT)
        common, providers = load_projection_manifests(ROOT)
        rendered = render_all(ROOT, common, providers)
        changed = (
            check_projections(ROOT, rendered)
            if args.check
            else write_projections(ROOT, rendered)
        )
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"Provider projection rendering failed: {exc}", file=sys.stderr)
        return 1

    if args.check and changed:
        print("Provider projection drift detected:")
        for path in changed:
            print(f"- {path}")
        return 1
    if args.check:
        print("Provider projections are current.")
    elif changed:
        print("Updated provider projections:")
        for path in changed:
            print(f"- {path}")
    else:
        print("Provider projections were already current.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
