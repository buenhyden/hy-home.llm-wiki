"""Share the section, date, and native-header primitives both validators use."""

from __future__ import annotations

from datetime import date
from functools import lru_cache
import json
from pathlib import Path
import re

import yaml

try:
    from .document_contract_types import *
    from .document_path_binding import _normalized_repo_path, _posix_glob_match
    from .frontmatter_parsing import parse_frontmatter
    from .registry_loading import resolve_profile
    from .repository_contracts import *
    from .document_diagnostics import *
    from .document_projection import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *
    from document_path_binding import _normalized_repo_path, _posix_glob_match
    from frontmatter_parsing import parse_frontmatter
    from registry_loading import resolve_profile
    from repository_contracts import *
    from document_diagnostics import *
    from document_projection import *


def _section_map(body: str) -> tuple[dict[str, str], list[str]]:
    body = _visible_markdown(body, preserve_fenced_content=True)
    sections: dict[str, str] = {}
    duplicates: list[str] = []
    matches = list(re.finditer(r"(?m)^##[ \t]+(.+?)[ \t]*#*[ \t]*$", body))
    for index, match in enumerate(matches):
        name = match.group(1).strip()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        content = body[match.end() : end].strip()
        if name in sections:
            duplicates.append(name)
        else:
            sections[name] = content
    return sections, duplicates


def _substantive_section(content: str) -> bool:
    """Find visible authored content beyond Markdown scaffolding.

    The section map has already removed non-rendered blocks. A heading, table
    header/separator, empty list item, or unresolved form token cannot satisfy
    a declared substantive-section rule by itself.
    """

    lines = content.splitlines()
    table_scaffolding: set[int] = set()
    for index, line in enumerate(lines):
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if (
            "|" in line
            and cells
            and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells)
        ):
            table_scaffolding.add(index)
            if index and "|" in lines[index - 1]:
                table_scaffolding.add(index - 1)
    for index, line in enumerate(lines):
        value = line.strip()
        if index in table_scaffolding or not value:
            continue
        if re.match(r"#{1,6}[ \t]+", value) or re.fullmatch(
            r"(?:`{3,}|~{3,})[^\n]*|[-*_]{3,}", value
        ):
            continue
        if re.match(r"\[[^]]+\]:[ \t]*\S+", value):
            continue
        value = re.sub(r"^(?:>[ \t]*)+", "", value)
        value = re.sub(r"^(?:[-*+]|[0-9]+[.)])[ \t]*", "", value)
        value = re.sub(r"^\[[ xX]\](?:[ \t]|$)", "", value)
        value = re.sub(r"\{\{[^}\n]+\}\}|__[A-Z][A-Z0-9_]*__", "", value)
        value = value.strip(" \t|*`_~-")
        if value:
            return True
    return False


@lru_cache(maxsize=1)
def _version_pattern() -> str:
    schema = (
        Path(__file__).resolve().parents[2]
        / "docs/99.templates/contracts/document-frontmatter.schema.json"
    )
    return json.loads(schema.read_text(encoding="utf-8"))["properties"]["version"][
        "pattern"
    ]


def _valid_version(value: str) -> bool:
    """Use the authored value schema as the sole SemVer grammar owner."""
    return re.fullmatch(_version_pattern(), value) is not None


def _valid_date(value: str) -> bool:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _native_diagnostic(
    registry: DocumentRegistry,
    code: str,
    *,
    path: str,
    actual: object | None,
    expected: object | None,
    message: str,
    profile: DocumentProfile | None = None,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        path=path,
        profile=profile.id if profile else None,
        actual=actual,
        expected=expected,
        contract=(
            registry.family_contracts.get(
                profile.document_type,
                registry.human_contract,
            )
            if profile
            else registry.human_contract
        ),
        template=profile.template if profile else None,
        fixable=False,
        message=message,
    )


def _native_header_obligations(profile: DocumentProfile) -> tuple[str, ...]:
    if profile.profile == "openapi":
        return ("openapi:", "info:", "paths:", "components:")
    if profile.profile == "graphql-schema":
        return ("GraphQL schema or type definition",)
    if profile.profile == "proto-service":
        return ('syntax = "proto3";', "package", "service", "message")
    if profile.profile == "claude-agent":
        return ("name:", "description:")
    if profile.profile == "codex-agent":
        return ('name = "', 'description = "')
    if profile.profile == "claude-skill":
        return ("name:", "description:", "disable-model-invocation: true")
    if profile.profile == "codex-skill":
        return ("policy.allow_implicit_invocation: false",)
    return ("registered native header",)


def _native_skill_headers(kind: str, text: str) -> list[str]:
    """Parse the narrow native skill adapter contract, without claiming loading."""

    if kind == "claude-skill":
        parts = re.split(r"(?m)^---[ \t]*$", text, maxsplit=2)
        if len(parts) != 3 or parts[0]:
            return ["opening YAML frontmatter"]
        header = parts[1]
    else:
        header = text
    try:
        value = yaml.safe_load(header)
        node = yaml.compose(header)
    except yaml.YAMLError:
        return ["valid YAML mapping"]
    if not isinstance(value, dict) or not isinstance(node, yaml.MappingNode):
        return ["YAML mapping"]
    keys = [key.value for key, _ in node.value]
    if len(keys) != len(set(keys)):
        return ["unique native keys"]
    if kind == "codex-skill":
        policy = value.get("policy")
        if set(value) != {"policy"} or not isinstance(policy, dict):
            return ["policy mapping only"]
        policy_node = node.value[0][1]
        if (
            not isinstance(policy_node, yaml.MappingNode)
            or len(policy_node.value) != 1
            or set(policy) != {"allow_implicit_invocation"}
            or policy["allow_implicit_invocation"] is not False
        ):
            return ["policy.allow_implicit_invocation: false"]
        return []
    if set(value) != {"name", "description", "disable-model-invocation"}:
        return ["name, description, disable-model-invocation only"]
    errors = []
    for key in ("name", "description"):
        if not isinstance(value[key], str) or not value[key].strip():
            errors.append(f"non-empty {key}")
    if value["disable-model-invocation"] is not True:
        errors.append("disable-model-invocation: true")
    return errors


def _missing_native_headers(
    profile: DocumentProfile,
    text: str,
    *,
    path: str,
    template: bool,
) -> list[str]:
    if profile.profile in {"claude-skill", "codex-skill"}:
        native_tokens = {
            "claude-skill": (
                "docs/99.templates/templates/runtime/claude-skill.template.md",
                "__CLAUDE_SKILL_INVOCATION__",
                "true",
            ),
            "codex-skill": (
                "docs/99.templates/templates/runtime/codex-skill.template.yaml",
                "__CODEX_SKILL_INVOCATION__",
                "false",
            ),
        }
        source, token, value = native_tokens[profile.profile]
        if template and path == source:
            if text.count(token) != 1:
                return [f"one registered {token} placeholder"]
            text = text.replace(token, value)
        return _native_skill_headers(profile.profile, text)
    if profile.profile == "openapi":
        checks = (
            ("openapi:", r"(?m)^openapi:\s*\S+"),
            ("info:", r"(?m)^info:\s*(?:$|\{)"),
            ("paths:", r"(?m)^paths:\s*(?:$|\{)"),
            ("components:", r"(?m)^components:\s*(?:$|\{)"),
        )
    elif profile.profile == "graphql-schema":
        checks = (
            (
                "GraphQL schema or type definition",
                r"(?m)^(?:"
                r"schema\s*\{|"
                r"(?:type|interface|enum|input)\s+[_A-Za-z][_0-9A-Za-z]*[^\n{]*\{|"
                r"scalar\s+[_A-Za-z][_0-9A-Za-z]*\b|"
                r"directive\s+@[_A-Za-z][_0-9A-Za-z]*\b|"
                r"union\s+[_A-Za-z][_0-9A-Za-z]*\s*="
                r")",
            ),
        )
    elif profile.profile == "proto-service":
        checks = (
            ('syntax = "proto3";', r'(?m)^syntax\s*=\s*["\']proto3["\'];'),
            ("package", r"(?m)^package\s+[A-Za-z_][\w.]*\s*;"),
            ("service", r"(?m)^service\s+[A-Za-z_]\w*\s*\{"),
            ("message", r"(?m)^message\s+[A-Za-z_]\w*\s*\{"),
        )
    elif profile.profile == "claude-agent":
        checks = (
            ("name:", r"(?m)^name:\s*\S"),
            ("description:", r"(?m)^description:\s*\S"),
        )
    elif profile.profile == "codex-agent":
        checks = (
            ('name = "', r'(?m)^name\s*=\s*"[^"]'),
            ('description = "', r'(?m)^description\s*=\s*"[^"]'),
        )
    else:
        checks = (("registered native header", r"\S"),)
    return [label for label, pattern in checks if re.search(pattern, text) is None]


def _native_forbidden_keys(profile: DocumentProfile, text: str) -> list[str]:
    """Report governed keys a native-format file declares in its own header.

    A native-format profile is exempt from the governed Frontmatter contract,
    so its forbidden keys used to be a declaration nothing read. A provider
    projection carries a real metadata header, and the workspace must be able
    to prove the guided keys stay out of it.
    """

    if not profile.forbidden_keys:
        return []
    header = text
    if text.startswith("---\n"):
        end = text.find("\n---", 3)
        header = text[4:end] if end != -1 else text
    found = [
        key
        for key in profile.forbidden_keys
        if re.search(rf"(?m)^{re.escape(key)}\s*[:=]", header) is not None
    ]
    return sorted(found)


def _validate_native_content(
    registry: DocumentRegistry,
    profile: DocumentProfile,
    *,
    path: str,
    text: str,
    template: bool,
) -> list[Diagnostic]:
    if not text.strip():
        return [
            _native_diagnostic(
                registry,
                "DOC_NATIVE_EMPTY",
                path=path,
                actual="empty content",
                expected="non-empty native contract",
                message="Native-format contract content must not be empty.",
                profile=profile,
            )
        ]
    diagnostics: list[Diagnostic] = []
    forbidden = _native_forbidden_keys(profile, text)
    if forbidden:
        diagnostics.append(
            _native_diagnostic(
                registry,
                "DOC_NATIVE_FORBIDDEN_KEY",
                path=path,
                actual=forbidden,
                expected="provider-owned metadata only",
                message=(
                    "Native-format content declares governed metadata keys the "
                    "profile forbids."
                ),
                profile=profile,
            )
        )
    missing_headers = _missing_native_headers(
        profile, text, path=path, template=template
    )
    if missing_headers:
        diagnostics.append(
            _native_diagnostic(
                registry,
                "DOC_NATIVE_HEADER",
                path=path,
                actual=missing_headers,
                expected=list(_native_header_obligations(profile)),
                message="Native-format contract is missing parser-safe header obligations.",
                profile=profile,
            )
        )
    return sorted(diagnostics, key=_document_sort_key)
