#!/usr/bin/env python3
"""Link reference definition scanning across the CommonMark block phase."""

from __future__ import annotations

import re
from commonmark_state import (
    COMMONMARK_JS_0_31_2_CASE_COMPAT,
    ContainerKey,
    ECMASCRIPT_WHITESPACE_SET,
    REFERENCE_AFTER_DEFINITION,
    REFERENCE_DESTINATION,
    REFERENCE_FOLLOWING_TITLE,
    REFERENCE_MULTILINE_TITLE,
    REFERENCE_NONSEMANTIC_LINE,
    REFERENCE_PENDING_LABEL,
    SETEXT_HEADING_UNDERLINE_RE,
    _BlockInlineLine,
    _CommonMarkInlineSegment,
    _ContainerLine,
    _ReferenceDefinitionState,
    _ReferenceDestination,
)
from commonmark_containers import (
    _container_relative_sentinel_offset,
    _projected_line_becomes_indented_code,
    _starts_leaf_block,
)


def _blank_mapped_inline_span(
    characters: list[str],
    segment: _CommonMarkInlineSegment,
    start: int,
    end: int,
    offsets: tuple[int | None, ...],
) -> None:
    """Blank an inline span without erasing containers or creating code."""

    for offset in offsets[start:end]:
        if offset is not None and characters[offset] not in "\r\n":
            characters[offset] = " "

    line_start = segment.text.rfind("\n", 0, start) + 1
    while line_start < end:
        line_end = segment.text.find("\n", line_start)
        if line_end < 0:
            line_end = len(segment.text)
        overlap_start = max(start, line_start)
        overlap_end = min(end, line_end)
        surviving_tail = any(
            character not in " \t" for character in segment.text[overlap_end:line_end]
        )
        if surviving_tail:
            first_mapped = next(
                (
                    offset
                    for offset in offsets[overlap_start:overlap_end]
                    if offset is not None
                ),
                None,
            )
            if first_mapped is not None:
                sentinel = (
                    _container_relative_sentinel_offset(
                        characters,
                        first_mapped,
                    )
                    if _projected_line_becomes_indented_code(
                        characters,
                        first_mapped,
                    )
                    else first_mapped
                )
                characters[sentinel] = REFERENCE_NONSEMANTIC_LINE
        line_start = line_end + 1


def _reference_definition_split(
    candidate: str,
) -> tuple[str, int, str] | None:
    """Return a definition label, destination offset, and remaining text."""

    if not candidate.startswith("["):
        return None

    cursor = 1
    label_end: int | None = None
    while cursor < len(candidate):
        character = candidate[cursor]
        if character == "\\" and cursor + 1 < len(candidate):
            cursor += 2
            continue
        if character == "[":
            return None
        if character == "]":
            label_end = cursor
            break
        cursor += 1
    if label_end is None:
        return None

    label = candidate[1:label_end]
    if not _trim_ecmascript_edges(label) or _reference_label_length(label) > 999:
        return None
    cursor = label_end + 1
    if cursor >= len(candidate) or candidate[cursor] != ":":
        return None
    cursor += 1
    while cursor < len(candidate) and candidate[cursor] in " \t":
        cursor += 1
    return label, cursor, candidate[cursor:]


def _consume_reference_destination(candidate: str) -> int | None:
    """Return the end of a CommonMark link destination at column zero."""

    if not candidate:
        return None

    cursor = 0
    if candidate[0] == "<":
        cursor = 1
        while cursor < len(candidate):
            character = candidate[cursor]
            if character == "\\" and cursor + 1 < len(candidate):
                cursor += 2
                continue
            if character == "<":
                return None
            if character == ">":
                return cursor + 1
            cursor += 1
        return None

    parentheses = 0
    while cursor < len(candidate) and not candidate[cursor].isspace():
        character = candidate[cursor]
        if character == "\\" and cursor + 1 < len(candidate):
            cursor += 2
            continue
        if ord(character) < 0x20:
            return None
        if character == "(":
            parentheses += 1
        elif character == ")":
            parentheses -= 1
            if parentheses < 0:
                return None
        cursor += 1
    if cursor == 0 or parentheses:
        return None
    return cursor


def _consume_reference_title(candidate: str) -> int | None:
    if not candidate or candidate[0] not in "\"'(":
        return None
    opener = candidate[0]
    closer = {'"': '"', "'": "'", "(": ")"}[opener]
    cursor = 1
    while cursor < len(candidate):
        character = candidate[cursor]
        if character == "\\" and cursor + 1 < len(candidate):
            cursor += 2
            continue
        if character == closer:
            cursor += 1
            return cursor
        cursor += 1
    return None


def _parse_reference_destination(
    candidate: str,
) -> _ReferenceDestination | None:
    """Parse a destination and classify its optional title phase."""

    destination_end = _consume_reference_destination(candidate)
    if destination_end is None:
        return None
    cursor = destination_end
    had_separator = cursor < len(candidate) and candidate[cursor] in " \t"
    while cursor < len(candidate) and candidate[cursor] in " \t":
        cursor += 1
    if cursor == len(candidate):
        return _ReferenceDestination(
            destination_end,
            len(candidate),
            REFERENCE_FOLLOWING_TITLE,
        )
    if not had_separator or candidate[cursor] not in "\"'(":
        return None

    opener = candidate[cursor]
    title_end = _consume_reference_title(candidate[cursor:])
    if title_end is None:
        return _ReferenceDestination(
            destination_end,
            cursor,
            REFERENCE_MULTILINE_TITLE,
            opener,
        )
    if candidate[cursor + title_end :].strip(" \t"):
        return None
    return _ReferenceDestination(
        destination_end,
        cursor,
        REFERENCE_AFTER_DEFINITION,
        opener,
    )


def _reference_following_title(
    candidate: str,
) -> tuple[str, str] | None:
    """Classify a title that follows a completed destination."""

    if not candidate or candidate[0] not in "\"'(":
        return None
    opener = candidate[0]
    title_end = _consume_reference_title(candidate)
    if title_end is None:
        return REFERENCE_MULTILINE_TITLE, opener
    if candidate[title_end:].strip(" \t"):
        return None
    return REFERENCE_AFTER_DEFINITION, opener


def _reference_multiline_title_line(
    candidate: str,
    opener: str,
) -> str:
    """Return `continue`, `closed`, or `invalid` for title content."""

    closer = {'"': '"', "'": "'", "(": ")"}[opener]
    cursor = 0
    while cursor < len(candidate):
        character = candidate[cursor]
        if character == "\\" and cursor + 1 < len(candidate):
            cursor += 2
            continue
        if opener == "(" and character == "(":
            return "invalid"
        if character == closer:
            return "closed" if not candidate[cursor + 1 :].strip(" \t") else "invalid"
        cursor += 1
    return "continue"


def _start_reference_definition(
    candidate: str,
    original: str,
    key: ContainerKey,
    projected_index: int,
) -> tuple[str, _ReferenceDefinitionState] | None:
    """Start a phase-based CommonMark reference definition."""

    split = _reference_definition_split(candidate)
    if split is None:
        return None
    label, destination_offset, rest = split
    normalized_label = _normalize_reference_label(label)
    if not rest:
        return original, _ReferenceDefinitionState(
            key,
            REFERENCE_DESTINATION,
            projected_index,
            buffer=((projected_index, original),),
            label=normalized_label,
        )

    destination = _parse_reference_destination(rest)
    if destination is None:
        return None
    if destination.title_phase == REFERENCE_FOLLOWING_TITLE:
        projected_line = original
        buffer: tuple[tuple[int, str], ...] = ()
    else:
        projected_line = candidate[
            : destination_offset + destination.semantic_end
        ].rstrip()
        buffer = (
            ((projected_index, original),)
            if destination.title_phase == REFERENCE_MULTILINE_TITLE
            else ()
        )
    return projected_line, _ReferenceDefinitionState(
        key,
        destination.title_phase,
        projected_index,
        destination.opener,
        buffer,
        normalized_label,
        rest[: destination.destination_end],
    )


def _reference_label_scan(candidate: str) -> tuple[str, int | None]:
    """Classify a multiline-label fragment and locate an unescaped close."""

    cursor = 0
    while cursor < len(candidate):
        character = candidate[cursor]
        if character == "\\" and cursor + 1 < len(candidate):
            cursor += 2
            continue
        if character == "[":
            return "invalid", None
        if character == "]":
            return "closed", cursor
        cursor += 1
    return "open", None


def _trim_ecmascript_edges(label: str) -> str:
    """Apply the edge trim used by commonmark.js, not Python whitespace."""

    start = 0
    end = len(label)
    while start < end and label[start] in ECMASCRIPT_WHITESPACE_SET:
        start += 1
    while end > start and label[end - 1] in ECMASCRIPT_WHITESPACE_SET:
        end -= 1
    return label[start:end]


def _normalize_reference_label(label: str) -> str:
    trimmed = _trim_ecmascript_edges(label)
    collapsed = re.sub(r"[ \t\r\n]+", " ", trimmed)
    normalized = collapsed.lower().upper()
    return normalized.translate(COMMONMARK_JS_0_31_2_CASE_COMPAT)


def _reference_label_length(label: str) -> int:
    """Return the UTF-16 code-unit length used by commonmark.js 0.31.2."""

    return len(label.encode("utf-16-le")) // 2


def _start_multiline_reference_label(
    candidate: str,
    original: str,
    key: ContainerKey,
    projected_index: int,
) -> tuple[str, _ReferenceDefinitionState] | None:
    if not candidate.startswith("["):
        return None
    label = candidate[1:]
    status, _ = _reference_label_scan(label)
    if status != "open" or _reference_label_length(label) > 999:
        return None
    return REFERENCE_NONSEMANTIC_LINE, _ReferenceDefinitionState(
        key,
        REFERENCE_PENDING_LABEL,
        projected_index,
        buffer=((projected_index, original),),
        label=label,
    )


def _start_reference_construct(
    candidate: str,
    original: str,
    key: ContainerKey,
    projected_index: int,
) -> tuple[str, _ReferenceDefinitionState] | None:
    return _start_reference_definition(
        candidate,
        original,
        key,
        projected_index,
    ) or _start_multiline_reference_label(
        candidate,
        original,
        key,
        projected_index,
    )


def _restore_reference_buffer(
    projected: list[str],
    reference: _ReferenceDefinitionState,
    inline_lines: list[_BlockInlineLine | None],
) -> None:
    for index, original in reference.buffer:
        projected[index] = original
        inline_line = inline_lines[index]
        if inline_line is not None:
            inline_line.enabled = True


def _remember_reference_definition(
    definitions: dict[str, str],
    reference: _ReferenceDefinitionState,
    reference_lines: set[int],
) -> None:
    """Record the first completed definition for a normalized label."""

    if (
        reference.phase in (REFERENCE_FOLLOWING_TITLE, REFERENCE_AFTER_DEFINITION)
        and reference.label
        and reference.destination
    ):
        definitions.setdefault(reference.label, reference.destination)
        reference_lines.add(reference.definition_index)


def _update_paragraph_state(
    paragraph_open: dict[ContainerKey, bool],
    line: _ContainerLine,
    candidate: str | None,
) -> None:
    """Apply block precedence that controls whether type-7 HTML may interrupt."""

    if line.blank:
        paragraph_open.clear()
        return
    if candidate is None:
        paragraph_open[line.key] = True
        return
    if (
        paragraph_open.get(line.key, False)
        and not line.lazy_continuation
        and SETEXT_HEADING_UNDERLINE_RE.fullmatch(candidate)
    ):
        paragraph_open.pop(line.key, None)
        return
    if _starts_leaf_block(
        candidate,
        line.key,
        allow_type7_html=False,
    ):
        paragraph_open.pop(line.key, None)
        return
    paragraph_open[line.key] = True


def _commonmark_lines(text: str) -> list[str]:
    lines = re.split(r"\r\n|\r|\n", text)
    if lines and not lines[-1] and text.endswith(("\r", "\n")):
        lines.pop()
    return lines
