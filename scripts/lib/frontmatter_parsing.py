"""Strict dependency-free parsing for flat document Frontmatter."""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath

try:
    from .document_contract_types import (
        BLOCK_SCALAR_HEADER_PATTERN,
        FRONTMATTER_CONTRACT,
        KEY_PATTERN,
        Diagnostic,
        DocumentProfile,
        ParsedDocument,
        ScalarValue,
    )
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import (
        BLOCK_SCALAR_HEADER_PATTERN,
        FRONTMATTER_CONTRACT,
        KEY_PATTERN,
        Diagnostic,
        DocumentProfile,
        ParsedDocument,
        ScalarValue,
    )


def _error(
    code: str,
    *,
    path: str,
    actual: object | None,
    expected: object | None,
    message: str,
) -> tuple[None, list[Diagnostic]]:
    return None, [
        Diagnostic(
            code=code,
            path=path,
            profile=None,
            actual=actual,
            expected=expected,
            contract=FRONTMATTER_CONTRACT,
            template=None,
            fixable=False,
            message=message,
        )
    ]


def _line_text(line: str) -> str:
    return line.rstrip("\r\n")


def _single_quoted_value(raw: str) -> str | None:
    if len(raw) < 2 or not raw.endswith("'"):
        return None
    content = raw[1:-1]
    if "'" in content.replace("''", ""):
        return None
    return content.replace("''", "'")


def _scalar(raw: str) -> ScalarValue | None:
    if raw.startswith('"'):
        try:
            value = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(value, str):
            return None
        return ScalarValue(raw=raw, value=value, quoted=True)
    if raw.startswith("'"):
        value = _single_quoted_value(raw)
        if value is None:
            return None
        return ScalarValue(raw=raw, value=value, quoted=True)
    return ScalarValue(raw=raw, value=raw, quoted=False)


def _comment_index(raw: str) -> int | None:
    quote: str | None = None
    index = 0
    while index < len(raw):
        character = raw[index]
        if quote == '"':
            if character == "\\":
                index += 2
                continue
            if character == '"':
                quote = None
        elif quote == "'":
            if character == "'" and index + 1 < len(raw) and raw[index + 1] == "'":
                index += 2
                continue
            if character == "'":
                quote = None
        elif index == 0 and character in {"'", '"'}:
            quote = character
        elif character == "#" and (index == 0 or raw[index - 1].isspace()):
            return index
        index += 1
    return None


def parse_frontmatter(
    text: str, *, path: str
) -> tuple[ParsedDocument | None, list[Diagnostic]]:
    """Parse a Markdown document whose Frontmatter is a flat scalar mapping."""

    if text.startswith("\ufeff"):
        return _error(
            "FM_UNSUPPORTED_BOM",
            path=path,
            actual="BOM",
            expected="---",
            message="UTF-8 byte-order marks are not allowed before Frontmatter.",
        )

    lines = text.splitlines(keepends=True)
    first_line = _line_text(lines[0]) if lines else ""
    if first_line != "---":
        delimiter_line = next(
            (
                number
                for number, line in enumerate(lines[1:], start=2)
                if _line_text(line) == "---"
            ),
            None,
        )
        if delimiter_line is not None:
            return _error(
                "FM_FRONTMATTER_NOT_FIRST_LINE",
                path=path,
                actual=delimiter_line,
                expected=1,
                message="Frontmatter opening delimiter must be the first line.",
            )
        return _error(
            "FM_MISSING_OPENING_DELIMITER",
            path=path,
            actual=first_line or None,
            expected="---",
            message="Document does not start with a Frontmatter delimiter.",
        )

    closing_index = next(
        (
            index
            for index, line in enumerate(lines[1:], start=1)
            if _line_text(line) == "---"
        ),
        None,
    )
    if closing_index is None:
        return _error(
            "FM_MISSING_CLOSING_DELIMITER",
            path=path,
            actual=None,
            expected="---",
            message="Frontmatter does not have a closing delimiter.",
        )

    parsed_fields: dict[str, ScalarValue] = {}
    key_order: list[str] = []
    frontmatter_lines = lines[1:closing_index]

    for offset, source_line in enumerate(frontmatter_lines):
        line_number = offset + 2
        line = _line_text(source_line)
        stripped = line.strip()

        if stripped.startswith("#"):
            return _error(
                "FM_UNSUPPORTED_COMMENT",
                path=path,
                actual=line_number,
                expected="flat key: scalar entry",
                message=f"Frontmatter comments are not supported (line {line_number}).",
            )
        if line[:1].isspace():
            code = (
                "FM_UNSUPPORTED_SEQUENCE"
                if stripped == "-" or stripped.startswith("- ")
                else "FM_UNSUPPORTED_NESTED_MAP"
            )
            return _error(
                code,
                path=path,
                actual=line_number,
                expected="unindented flat scalar entry",
                message=f"Nested Frontmatter is not supported (line {line_number}).",
            )
        if ":" not in line:
            return _error(
                "FM_INVALID_ENTRY",
                path=path,
                actual=line,
                expected="key: scalar",
                message=f"Frontmatter entry is malformed (line {line_number}).",
            )

        key_text, value_text = line.split(":", 1)
        key = key_text.strip()
        raw = value_text.strip()

        if not key:
            return _error(
                "FM_EMPTY_KEY",
                path=path,
                actual=line_number,
                expected="non-empty key",
                message=f"Frontmatter key is empty (line {line_number}).",
            )
        if key == "<<":
            return _error(
                "FM_UNSUPPORTED_MERGE_KEY",
                path=path,
                actual=key,
                expected="ordinary scalar key",
                message=f"YAML merge keys are not supported (line {line_number}).",
            )
        if not KEY_PATTERN.fullmatch(key):
            return _error(
                "FM_INVALID_KEY",
                path=path,
                actual=key,
                expected=KEY_PATTERN.pattern,
                message=f"Frontmatter key is malformed (line {line_number}).",
            )
        if key in parsed_fields:
            return _error(
                "FM_DUPLICATE_KEY",
                path=path,
                actual=key,
                expected="unique key",
                message=f"Frontmatter key {key!r} is duplicated (line {line_number}).",
            )

        if not raw:
            following_line = next(
                (
                    candidate
                    for candidate in map(
                        _line_text,
                        frontmatter_lines[offset + 1 :],
                    )
                    if candidate.strip()
                ),
                "",
            )
            following = following_line.strip()
            if following_line[:1].isspace() and (
                following == "-" or following.startswith("- ")
            ):
                code = "FM_UNSUPPORTED_SEQUENCE"
                message = (
                    f"Frontmatter sequences are not supported (line {line_number})."
                )
            elif following_line[:1].isspace() and following:
                code = "FM_UNSUPPORTED_NESTED_MAP"
                message = (
                    f"Nested Frontmatter maps are not supported (line {line_number})."
                )
            else:
                code = "FM_EMPTY_VALUE"
                message = f"Frontmatter scalar is empty (line {line_number})."
            return _error(
                code,
                path=path,
                actual=key,
                expected="non-empty scalar value",
                message=message,
            )
        if _comment_index(raw) is not None:
            return _error(
                "FM_UNSUPPORTED_COMMENT",
                path=path,
                actual=raw,
                expected="scalar value without comment",
                message=f"Frontmatter comments are not supported (line {line_number}).",
            )
        if raw.startswith(("'", '"')):
            scalar = _scalar(raw)
            if scalar is None:
                return _error(
                    "FM_INVALID_QUOTED_SCALAR",
                    path=path,
                    actual=raw,
                    expected="complete single- or double-quoted scalar",
                    message=(
                        f"Quoted Frontmatter scalar is malformed (line {line_number})."
                    ),
                )
            parsed_fields[key] = scalar
            key_order.append(key)
            continue
        if BLOCK_SCALAR_HEADER_PATTERN.fullmatch(raw):
            return _error(
                "FM_UNSUPPORTED_BLOCK_SCALAR",
                path=path,
                actual=raw,
                expected="single-line scalar",
                message=f"Block scalars are not supported (line {line_number}).",
            )
        if key == "cancellation" or (
            key in {"parent_ids", "supersedes", "superseded_by"} and raw.startswith("[")
        ):
            try:
                typed = json.loads(raw)
            except json.JSONDecodeError:
                typed = None
            valid = (
                isinstance(typed, list)
                and bool(typed)
                and all(isinstance(item, str) and item for item in typed)
                and len(typed) == len(set(typed))
                if key != "cancellation"
                else isinstance(typed, dict)
                and set(typed)
                == {"reason", "authorization_ref", "criteria_disposition"}
                and all(
                    isinstance(item, str) and item.strip() for item in typed.values()
                )
            )
            if not valid:
                return _error(
                    "FM_INVALID_TYPED_FIELD",
                    path=path,
                    actual=key,
                    expected="non-empty JSON relationship array or closed cancellation object",
                    message=f"Typed Frontmatter field {key!r} is malformed (line {line_number}).",
                )
            parsed_fields[key] = ScalarValue(raw=raw, value=raw, quoted=False)
            key_order.append(key)
            continue
        if raw.startswith("["):
            return _error(
                "FM_UNSUPPORTED_SEQUENCE",
                path=path,
                actual=raw,
                expected="scalar value",
                message=f"Frontmatter sequences are not supported (line {line_number}).",
            )
        if raw.startswith("{") or re.search(r":\s", raw):
            return _error(
                "FM_UNSUPPORTED_NESTED_MAP",
                path=path,
                actual=raw,
                expected="scalar value",
                message=f"Nested Frontmatter maps are not supported (line {line_number}).",
            )
        if re.search(r"(?:^|\s)&[A-Za-z0-9_-]+", raw):
            return _error(
                "FM_UNSUPPORTED_ANCHOR",
                path=path,
                actual=raw,
                expected="scalar value without anchor",
                message=f"YAML anchors are not supported (line {line_number}).",
            )
        if re.search(r"(?:^|\s)\*[A-Za-z0-9_-]+", raw):
            return _error(
                "FM_UNSUPPORTED_ALIAS",
                path=path,
                actual=raw,
                expected="scalar value without alias",
                message=f"YAML aliases are not supported (line {line_number}).",
            )
        if raw.startswith("!"):
            return _error(
                "FM_UNSUPPORTED_TAG",
                path=path,
                actual=raw,
                expected="untagged scalar value",
                message=f"YAML tags are not supported (line {line_number}).",
            )

        scalar = _scalar(raw)
        if scalar is None:
            return _error(
                "FM_INVALID_QUOTED_SCALAR",
                path=path,
                actual=raw,
                expected="complete single- or double-quoted scalar",
                message=f"Quoted Frontmatter scalar is malformed (line {line_number}).",
            )
        parsed_fields[key] = scalar
        key_order.append(key)

    return (
        ParsedDocument(
            fields=parsed_fields,
            key_order=tuple(key_order),
            body="".join(lines[closing_index + 1 :]),
            frontmatter_end_line=closing_index + 1,
            path=path,
        ),
        [],
    )


def parse_profile_frontmatter(
    text: str, *, path: str, profile: DocumentProfile | None, template: bool = False
) -> tuple[ParsedDocument | None, list[Diagnostic]]:
    """Select native Skill serialization only through a resolved Registry profile."""
    if profile is None or profile.frontmatter_mode != "agent-skill":
        return parse_frontmatter(text, path=path)
    if profile.id != "governance:skill":
        return _error(
            "FM_SKILL_PROFILE",
            path=path,
            actual=profile.id,
            expected="governance:skill",
            message="Native Skill serialization is profile-bound.",
        )
    lines = text.splitlines(keepends=True)
    end = next(
        (i for i, line in enumerate(lines[1:], 1) if _line_text(line) == "---"), None
    )
    if not lines or _line_text(lines[0]) != "---" or end is None:
        return parse_frontmatter(text, path=path)
    header = [_line_text(line) for line in lines[1:end]]
    top = [line.split(":", 1)[0] for line in header if not line.startswith(" ")]
    if top != ["name", "description", "metadata"] or "metadata:" not in header:
        return _error(
            "FM_SKILL_ENVELOPE",
            path=path,
            actual=top,
            expected=["name", "description", "metadata"],
            message="Skill headers require ordered name, description, and metadata entries only.",
        )
    metadata_index = header.index("metadata:")
    if metadata_index != 2:
        return _error(
            "FM_SKILL_ENVELOPE",
            path=path,
            actual=metadata_index,
            expected=2,
            message="Skill metadata must follow its two native scalar entries.",
        )
    flat = header[:2]
    permitted = {"title", "version", "type", "status", "owner", "updated"}
    for line in header[3:]:
        match = re.fullmatch(r"  ([a-z_]+): (.+)", line)
        if match is None or match[1] not in permitted:
            return _error(
                "FM_SKILL_METADATA",
                path=path,
                actual=line.split(":", 1)[0],
                expected="two-space registered envelope key: string",
                message="Skill metadata accepts only the bounded governance string map.",
            )
        flat.append(f"{match[1]}: {match[2]}")
    parsed, diagnostics = parse_frontmatter(
        "---\n" + "\n".join(flat) + "\n---\n", path=path
    )
    if parsed is None:
        return None, diagnostics
    for key, scalar in parsed.fields.items():
        if not scalar.raw.startswith('"'):
            return _error(
                "FM_SKILL_STRING",
                path=path,
                actual=key,
                expected="double-quoted string",
                message="Native Skill values must remain strings.",
            )
    name = parsed.fields["name"].value
    description = parsed.fields["description"].value
    valid_name = (
        template and bool(re.fullmatch(r"\{\{[A-Z][A-Z0-9_]*\}\}", name))
    ) or (len(name) <= 64 and bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)))
    if not valid_name or (not template and name != PurePosixPath(path).parent.name):
        return _error(
            "FM_SKILL_NAME",
            path=path,
            actual=name,
            expected="lowercase hyphenated name matching its parent directory (1..64 characters)",
            message="Skill names must be valid and agree with their package directory.",
        )
    if not description.strip() or len(description) > 1024:
        return _error(
            "FM_SKILL_DESCRIPTION",
            path=path,
            actual=len(description),
            expected="nonblank description of 1..1024 characters",
            message="Skill descriptions must support bounded native discovery.",
        )
    return ParsedDocument(
        fields=parsed.fields,
        key_order=parsed.key_order,
        body="".join(lines[end + 1 :]),
        frontmatter_end_line=end + 1,
        path=path,
    ), []


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)
