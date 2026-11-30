"""Project authored Markdown to its visible body and read its policy residue."""

from __future__ import annotations

import re
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TypeVar

try:
    from .document_contract_types import DocumentProfile, DocumentRegistry
    from .document_path_binding import _posix_glob_match
    from .frontmatter_parsing import parse_profile_frontmatter
    from .lifecycle_types import ACCEPTANCE_ID
    from .registry_loading import resolve_profile
except ImportError:  # direct scripts/lib import mode
    from document_contract_types import DocumentProfile, DocumentRegistry
    from document_path_binding import _posix_glob_match
    from frontmatter_parsing import parse_profile_frontmatter
    from lifecycle_types import ACCEPTANCE_ID
    from registry_loading import resolve_profile


@dataclass(frozen=True)
class _Declared:
    """The profile a governed path resolves to and what it declares there."""

    profile: DocumentProfile
    status: str
    artifact_id: str | None
    initial_authorization: str | None = None


def _path_profiles(registry: DocumentRegistry, path: str) -> list[DocumentProfile]:
    return [
        profile
        for profile in registry.profiles
        if any(_posix_glob_match(target, path) for target in profile.targets)
    ]


def _read_declared(
    registry: DocumentRegistry,
    path: str,
    text: str,
    *,
    root: Path | None = None,
    revision: str | None = None,
) -> _Declared | str:
    """Read one generation-owned lifecycle declaration from its governed path."""

    if root is not None and re.fullmatch(
        r"docs/03\.specs/[0-9]{4}-[^/]+/(?:spec\.md|plan\.md|tasks/tsk-[0-9]{4}-[^/]+\.md)",
        path,
    ):
        try:
            from .spec_plan_authority import selected_package_registry
        except ImportError:
            from spec_plan_authority import selected_package_registry
        try:
            registry = selected_package_registry(root, root / path, revision)
        except ValueError:
            return "package contract generation is unavailable"

    matches = _path_profiles(registry, path)
    if (
        registry.schema_version == "3.0.0"
        and len(matches) == 1
        and matches[0].id == "governance:skill"
        and text.startswith("---\n")
    ):
        # Registry 3's native Skill envelope used governance.* keys. Translate
        # only the header; the strict native parser still checks every field.
        end = text.find("\n---\n", 4)
        if end >= 0:
            header = re.sub(
                r"(?m)^  governance\.(title|version|type|status|owner|updated):",
                r"  \1:",
                text[:end],
            )
            text = header + text[end:]
    parsed, errors = parse_profile_frontmatter(
        text, path=path, profile=matches[0] if len(matches) == 1 else None
    )
    if parsed is None or errors:
        return "Frontmatter could not be parsed"
    profile, resolve_errors = resolve_profile(registry, path=path, fields=parsed.fields)
    if profile is None or resolve_errors:
        return "path does not resolve to one profile"
    status = parsed.fields.get("status")
    if profile.id == "sdlc:task":
        try:
            from .task_effective import effective_task
        except ImportError:  # direct scripts/lib import mode
            from task_effective import effective_task
        generation = registry.schema_version
        if root is not None:
            try:
                from .spec_plan_authority import select_contract_generation
            except ImportError:
                from spec_plan_authority import select_contract_generation
            try:
                generation = select_contract_generation(root, root / path, revision)
            except ValueError:
                return "Task contract generation is unavailable"
        task = effective_task(
            text,
            generation=generation,
            root=root,
            path=root / path if root is not None else None,
            revision=revision,
            task_targets=profile.targets,
        )
        if not task.valid:
            return "effective Task state is unavailable"
        status_text = task.state
    elif status is None:
        return "Frontmatter has no status"
    else:
        status_text = status.value
    identity = parsed.fields.get("artifact_id")
    authorization_control = registry.lifecycle_controls.authorization
    authorization_key = (
        authorization_control["key"]
        if authorization_control
        else "initial_authorization"
    )
    authorization = parsed.fields.get(authorization_key)
    return _Declared(
        profile=profile,
        status=status_text,
        artifact_id=None if identity is None else identity.value,
        initial_authorization=None if authorization is None else authorization.value,
    )


def without_acceptance_labels(text: str) -> str:
    """Strip only canonical AC labels when comparing retained criterion meaning."""

    return re.sub(
        r"\b(\S+):\s*",
        lambda match: "" if ACCEPTANCE_ID.fullmatch(match.group(1)) else match.group(),
        text,
    )


def lifecycle_text(value: object) -> str | None:
    """Project a parsed frontmatter scalar to nonempty text."""

    inner = getattr(value, "value", value)
    return inner if isinstance(inner, str) and inner else None


def lifecycle_relation(value: object) -> str | None:
    """Project one current typed relation, retaining legacy scalar identity."""

    raw = lifecycle_text(value)
    if raw is None or not raw.startswith("["):
        return raw
    try:
        typed = json.loads(raw)
    except ValueError:
        return raw
    return (
        typed[0]
        if isinstance(typed, list) and len(typed) == 1 and isinstance(typed[0], str)
        else raw
    )


def lifecycle_date(value: object) -> date | None:
    """Return the parsed `updated` date, or None when unusable."""

    if isinstance(value, date):
        return value
    text = lifecycle_text(value)
    if text is None:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _markdown_projection(
    body: str,
    *,
    preserve_fenced_content: bool = False,
    mask_inline_code: bool = False,
) -> tuple[str, bool]:
    """Project authored Markdown and report comments found outside fences."""

    visible: list[str] = []
    fence_character: str | None = None
    fence_length = 0
    fence_has_content = False
    in_comment = False
    found_comment = False
    for line in body.splitlines(keepends=True):
        line_text = line.rstrip("\r\n")
        ending = line[len(line_text) :]
        if fence_character is None and not in_comment:
            opening = re.match(r"^[ ]{0,3}(`{3,}|~{3,})", line_text)
            if opening:
                marker = opening.group(1)
                fence_character = marker[0]
                fence_length = len(marker)
                fence_has_content = False
                visible.append(ending)
                continue
        if fence_character is not None:
            closing = re.match(
                rf"^[ ]{{0,3}}{re.escape(fence_character)}{{{fence_length},}}[ \t]*$",
                line_text,
            )
            if closing:
                if preserve_fenced_content and fence_has_content:
                    visible.append("[fenced content]" + ending)
                else:
                    visible.append(ending)
                fence_character = None
                fence_length = 0
                fence_has_content = False
                continue
            if line_text.strip():
                fence_has_content = True
            visible.append(ending)
            continue

        projected: list[str] = []
        position = 0
        while position < len(line_text):
            if in_comment:
                closing_index = line_text.find("-->", position)
                if closing_index < 0:
                    position = len(line_text)
                    break
                in_comment = False
                position = closing_index + 3
                continue
            opening_index = line_text.find("<!--", position)
            if opening_index < 0:
                projected.append(line_text[position:])
                position = len(line_text)
                break
            projected.append(line_text[position:opening_index])
            found_comment = True
            in_comment = True
            position = opening_index + 4
        authored = "".join(projected)
        visible.append(authored + ending)
    if preserve_fenced_content and fence_character is not None and fence_has_content:
        visible.append("[fenced content]")
    projected_body = "".join(visible)
    if mask_inline_code:
        projected_body = _mask_inline_code_spans(projected_body)
    return projected_body, found_comment


def _mask_inline_code_spans(text: str) -> str:
    """Replace complete CommonMark inline code spans, including multiline spans."""

    def is_escaped_backtick_run(start: int) -> bool:
        preceding = start
        while preceding > 0 and text[preceding - 1] == "\\":
            preceding -= 1
        return (start - preceding) % 2 == 1

    masked = list(text)
    position = 0
    while position < len(text):
        if text[position] != "`":
            position += 1
            continue
        opening_end = position
        while opening_end < len(text) and text[opening_end] == "`":
            opening_end += 1
        marker_length = opening_end - position
        if is_escaped_backtick_run(position):
            position = opening_end
            continue
        closing_start = opening_end
        while closing_start < len(text):
            if text[closing_start] != "`":
                closing_start += 1
                continue
            closing_end = closing_start
            while closing_end < len(text) and text[closing_end] == "`":
                closing_end += 1
            if closing_end - closing_start == marker_length:
                for index in range(position, closing_end):
                    masked[index] = " "
                position = closing_end
                break
            closing_start = closing_end
        else:
            position = opening_end
    return "".join(masked)


def _visible_markdown(
    body: str,
    *,
    preserve_fenced_content: bool = False,
) -> str:
    return _markdown_projection(
        body,
        preserve_fenced_content=preserve_fenced_content,
    )[0]


def documentation_policy_residue(text: str) -> dict[str, str]:
    """Find competing universal policy without flagging profile-scoped routing."""

    forbidden_authority_shapes = {
        "README contract ownership": (
            r"(?i)\bthis\s+README\s+"
            r"(?:defines|establishes|governs|mandates|owns)\b"
            r"[^.\n]*(?:contract|lifecycle|polic(?:y|ies)|rules?)\b"
        ),
        "universal README section shape": (
            r"(?is)(?:root and supporting )?README files must follow"
            r".{0,240}overview.{0,120}audience"
        ),
        "stage-to-template matrix": (
            r"(?ms)^\|\s*Stage\s*\|\s*Path\s*\|\s*Primary Template\b"
        ),
        "universal diagram threshold": (
            r"(?i)(?:3\+|≥3|three or more) component interactions?.{0,160}"
            r"sequence diagram"
        ),
        "universal stage evidence matrix": (
            r"(?i)every stage transition requires explicit evidence"
        ),
        "universal task TDD log": (
            r"(?is)(?:implementation|impl) tasks?.{0,160}"
            r"(?:must contain|non-empty|mandatory|required).{0,80}"
            r"(?:TDD|RED[- /]GREEN[- /]REFACTOR)"
        ),
        "authorized-subfolder registry": (
            r"(?ms)^#{3,4} Authorized Subfolders Registry\b.*?"
            r"^\|\s*`docs/[^\n]+\|"
        ),
    }
    residue = {
        label: pattern
        for label, pattern in forbidden_authority_shapes.items()
        if re.search(pattern, text)
    }
    universal_scope = re.compile(
        r"(?i)\b(?:every|all|any)\s+(?:governed\s+)?"
        r"(?:documents?|README files?|templates?)\b"
    )
    stop = re.compile(r"(?i)\b(?:HALT|BLOCKED|INCOMPLETE)\b")
    artifact = re.compile(
        r"(?i)\b(?:templates?|README|sequence diagram|upstream links?|subfolders?)\b"
    )
    clauses = re.split(
        r"\n\s*\n|(?<=[.!?;])\s+|"
        r"(?i:[,;]\s*(?:and|but|however|whereas|yet)\s+)|"
        r"(?i:\s+and\s+(?=(?:every|all|any)\s+))",
        text,
    )
    profile_term = (
        r"(?:(?:contract-selected|profile-selected)\s+profile|selected profile)"
    )

    def universal_is_profile_scoped(clause: str, universal: re.Match[str]) -> bool:
        prefix = clause[: universal.start()]
        subject = clause[universal.start() :]
        scoped_prefix = re.search(
            rf"(?i)^\s*(?:for|within|under)\s+(?:the\s+)?{profile_term}\s*,?\s*$",
            prefix,
        )
        scoped_subject = re.search(
            rf"(?i)\b(?:in|within|under|of|selected by|governed by)\s+"
            rf"(?:the\s+)?{profile_term}\b",
            subject,
        )
        return scoped_prefix is not None or scoped_subject is not None

    def is_unscoped_universal_stop(clause: str) -> bool:
        universal = universal_scope.search(clause)
        stopped = stop.search(clause)
        if universal is None or stopped is None or artifact.search(clause) is None:
            return False
        return not universal_is_profile_scoped(clause, universal)

    if any(is_unscoped_universal_stop(clause) for clause in clauses):
        residue["universal document stop"] = (
            "universal document scope plus stop state and document artifact"
        )
    normative = re.compile(
        r"(?i)\b(?:must|shall|(?:is|are)\s+required(?:\s+to)?|required\s+to)\b"
    )
    for clause in clauses:
        universal = universal_scope.search(clause)
        if (
            universal is not None
            and normative.search(clause) is not None
            and not universal_is_profile_scoped(clause, universal)
        ):
            residue["universal normative document clause"] = (
                "universal document scope plus must/shall/required policy language"
            )
            break
    return residue


def _normalized_task_cell(value: str) -> str:
    return " ".join(
        value.strip().strip("`").strip().casefold().replace("_", " ").split()
    )


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)


ENVELOPE_SECTION = "Retention Envelopes"
_OBJECT_ID = r"[0-9a-f]{40}(?:[0-9a-f]{24})?"
_ENVELOPE_ROW = re.compile(
    r"^\| `(?P<retained>[^`]+)` \| `(?P<original>[^`]+)` \| "
    rf"Git (?P<kind>blob|tree) `(?P<object_id>{_OBJECT_ID})` \|"
)
_TABLE_SEPARATOR = re.compile(r"^\|(?:\s*:?-{3,}:?\s*\|)+\s*$")
_Row = TypeVar("_Row")


@dataclass(frozen=True)
class _EnvelopeRow:
    retained: str
    original: str
    kind: str
    object_id: str
    # A tree row ends both paths with `/` and a blob row ends neither.
    shaped: bool


def _parsed_envelope_row(line: str) -> _EnvelopeRow | None:
    """Parse one row and record whether its path shape agrees with its kind."""

    match = _ENVELOPE_ROW.match(line)
    if match is None:
        return None
    kind = match.group("kind")
    retained, original = match.group("retained"), match.group("original")
    directory = kind == "tree"
    return _EnvelopeRow(
        retained="docs/98.archive/" + retained.rstrip("/"),
        original=original.rstrip("/"),
        kind=kind,
        object_id=match.group("object_id"),
        shaped=retained.endswith("/") == directory
        and original.endswith("/") == directory,
    )


def _section_rows(
    text: str, section: str, parse: Callable[[str], _Row | None]
) -> tuple[list[_Row], list[str]]:
    """Return one catalog section's parsed table rows and every row that does not parse."""

    lines = text.splitlines()
    if lines.count(f"## {section}") > 1:
        return [], [f"duplicate ## {section}"]
    try:
        start = lines.index(f"## {section}") + 1
    except ValueError:
        return [], []
    table: list[str] = []
    for line in lines[start:]:
        if line.startswith("## "):
            break
        if line.startswith("|"):
            table.append(line)
    separator = next(
        (index for index, line in enumerate(table) if _TABLE_SEPARATOR.match(line)),
        None,
    )
    if separator is None:
        return [], table
    parsed = [(line, parse(line)) for line in table[separator + 1 :]]
    return (
        [row for _line, row in parsed if row is not None],
        [line for line, row in parsed if row is None],
    )


def _envelope_rows(text: str) -> tuple[list[_EnvelopeRow], list[str]]:
    """Return parsed Retention Envelopes rows and every row that does not parse."""

    return _section_rows(text, ENVELOPE_SECTION, _parsed_envelope_row)


def _markdown_section(text: str, heading: str) -> str:
    """Return the body of one level-two section, or an empty string."""

    match = re.search(
        rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    return match.group(1) if match else ""
