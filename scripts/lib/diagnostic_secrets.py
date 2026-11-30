#!/usr/bin/env python3
"""Canonical credential matchers shared by diagnostic writers and validators."""

from __future__ import annotations

import re


GITHUB_TOKEN_PATTERN = (
    r"(?:gh[opusr]_[A-Za-z0-9_]{20,}|"
    r"github_pat_[A-Za-z0-9_]{20,})"
)
GITHUB_TOKEN_RE = re.compile(GITHUB_TOKEN_PATTERN)

SECRET_KEY_PATTERN = (
    r"(?:api[_-]?key|token|secret|password|passwd|pwd|"
    r"database_url|db_url|access[_-]?key|private[_-]?key)"
)
CREDENTIAL_KEY_PATTERN = rf"(?:authorization|{SECRET_KEY_PATTERN})"
QUOTED_CREDENTIAL_RE = re.compile(
    rf"(?P<prefix>(?P<key_quote>[\"']?){CREDENTIAL_KEY_PATTERN}"
    rf"(?P=key_quote)\s*[:=]\s*)(?P<quote>[\"'])"
    r"(?P<value>(?:\\[^\r\n]|(?!(?P=quote))[^\r\n])*)(?P=quote)",
    re.IGNORECASE,
)
AUTHORIZATION_UNQUOTED_RE = re.compile(
    r"(?P<prefix>authorization\s*[:=](?!\s*[\"'])\s*)"
    r"(?P<value>[^\r\n]*?)(?P<suffix>[),;]*)(?=\r?$)",
    re.IGNORECASE | re.MULTILINE,
)
EXPANSION_PATTERN = (
    r"(?:\$\{\{[^}]*\}\}|\$\{[^{}]*\}|"
    r"\$[A-Za-z_][A-Za-z0-9_]*|%[A-Za-z_][A-Za-z0-9_]*%)"
)
UNQUOTED_CREDENTIAL_RE = re.compile(
    rf"(?P<prefix>{SECRET_KEY_PATTERN}\s*[:=]\s*)"
    rf"(?P<value>\[REDACTED(?: PRIVATE KEY)?\]|{EXPANSION_PATTERN}(?![A-Za-z0-9_])"
    r"|[^\s\"'`]+)",
    re.IGNORECASE,
)
SAFE_CREDENTIAL_SCHEMA_VALUES = frozenset(
    {
        "array",
        "boolean",
        "integer",
        "null",
        "number",
        "object",
        "string",
    }
)
SAFE_CREDENTIAL_PLACEHOLDER_RE = re.compile(
    r"(?:\[REDACTED(?: PRIVATE KEY)?\]|"
    r"\$\{[A-Z][A-Z0-9_]*\}|"
    r"\$[A-Z][A-Z0-9_]*|"
    r"<[A-Z][A-Z0-9_-]*>)",
    re.IGNORECASE,
)
VALUE_DELIMITERS = frozenset(",;()[]{}")
SAFE_LANGUAGE_LITERALS = frozenset(
    {
        "!0",
        "!1",
        "await",
        "class",
        "false",
        "function",
        "new",
        "nil",
        "none",
        "null",
        "return",
        "true",
        "typeof",
        "undefined",
        "void",
    }
)
EXPANSION_RE = re.compile(EXPANSION_PATTERN)
IDENTIFIER_CHAIN_RE = re.compile(
    r"[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*"
)
PATH_CREDENTIAL_RE = re.compile(
    rf"(?:{GITHUB_TOKEN_PATTERN}|"
    rf"{SECRET_KEY_PATTERN}(?:[._:=+-]|%3[dD])[^/\\]{{6,}})",
    re.IGNORECASE,
)


def _leading_value_token(value: str) -> tuple[str, str]:
    """Split a value into the token the syntax assigns and what follows it."""

    expansion = EXPANSION_RE.match(value)
    if expansion is not None:
        remainder = value[expansion.end() :]
        # A word character directly after the expansion means the value
        # continues into a literal, which the expansion must not shield.
        if not remainder[:1].isalnum() and not remainder.startswith("_"):
            return expansion.group(0), remainder
    for index, character in enumerate(value):
        if character.isspace() or character in VALUE_DELIMITERS:
            return value[:index], value[index:]
    return value, ""


def credential_value_is_safe(value: str) -> bool:
    """Return whether an assignment value is a placeholder or program text."""

    normalized = value.strip()
    if normalized.lower() in SAFE_CREDENTIAL_SCHEMA_VALUES:
        return True
    if SAFE_CREDENTIAL_PLACEHOLDER_RE.fullmatch(normalized) is not None:
        return True

    token, remainder = _leading_value_token(normalized)
    if not token:
        return False
    if EXPANSION_RE.fullmatch(token) is not None:
        return True
    if token.lower() in SAFE_LANGUAGE_LITERALS:
        return True
    return (
        remainder.startswith("(") and IDENTIFIER_CHAIN_RE.fullmatch(token) is not None
    )


def _is_inside_expansion(text: str, start: int) -> bool:
    """Return whether a match begins inside an unclosed expansion on its line."""

    line_start = text.rfind("\n", 0, start) + 1
    depth = 0
    index = line_start
    while index < start:
        if text.startswith("${", index):
            depth += 1
            index += 2
            continue
        if text[index] == "}" and depth:
            depth -= 1
        index += 1
    return depth > 0


def contains_unredacted_credential(text: str) -> bool:
    """Detect secret-key assignments without exposing their captured values."""

    return any(
        not _is_inside_expansion(text, match.start())
        and not credential_value_is_safe(match.group("value"))
        for pattern in (
            QUOTED_CREDENTIAL_RE,
            AUTHORIZATION_UNQUOTED_RE,
            UNQUOTED_CREDENTIAL_RE,
        )
        for match in pattern.finditer(text)
    )


def redact_credential_assignments(text: str) -> str:
    """Redact only assigned values while retaining keys, quotes, and punctuation."""

    def replace_quoted(match: re.Match[str]) -> str:
        if _is_inside_expansion(match.string, match.start()):
            return match.group(0)
        if credential_value_is_safe(match.group("value")):
            return match.group(0)
        return (
            f"{match.group('prefix')}{match.group('quote')}"
            f"[REDACTED]{match.group('quote')}"
        )

    def replace_unquoted(match: re.Match[str]) -> str:
        if _is_inside_expansion(match.string, match.start()):
            return match.group(0)
        if credential_value_is_safe(match.group("value")):
            return match.group(0)
        return f"{match.group('prefix')}[REDACTED]"

    def replace_authorization(match: re.Match[str]) -> str:
        if _is_inside_expansion(match.string, match.start()):
            return match.group(0)
        if credential_value_is_safe(match.group("value")):
            return match.group(0)
        return f"{match.group('prefix')}[REDACTED]{match.group('suffix')}"

    text = QUOTED_CREDENTIAL_RE.sub(replace_quoted, text)
    text = AUTHORIZATION_UNQUOTED_RE.sub(replace_authorization, text)
    return UNQUOTED_CREDENTIAL_RE.sub(replace_unquoted, text)


def redact_repository_path(path: str) -> str:
    """Return a non-correlatable label when a path itself contains credentials."""
    if PATH_CREDENTIAL_RE.search(path) is None:
        return path
    return "[REDACTED-PATH]"
