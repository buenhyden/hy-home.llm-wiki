#!/usr/bin/env python3
"""Document-level Markdown projections built from the block and inline phases."""

from __future__ import annotations

import re
from commonmark_state import (
    HEADING_RE,
    RAW_SEMANTIC_HTML_OPEN_RE,
    REFERENCE_NONSEMANTIC_LINE,
    _BlockProjection,
    _CommonMarkInlineSegment,
)
from commonmark_containers import (
    _blank_non_newlines,
    _container_relative_sentinel_offset,
    _html_opener_end,
    _inline_leading_offsets,
    _leading_indent,
    _projected_line_becomes_indented_code,
)
from commonmark_references import _blank_mapped_inline_span
from commonmark_blocks import _parse_commonmark_blocks
from commonmark_inline import _inline_context_index


def _body_without_frontmatter(text: str) -> str:
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---\n", 4)
    if end < 0:
        return text
    return text[end + 5 :]


def _markdown_projection(text: str) -> str:
    """Project visible block content using the CommonMark block phase."""

    parsed = _parse_commonmark_blocks(_body_without_frontmatter(text))
    return _normalize_surviving_root_indentation(
        parsed.text,
        parsed.reference_lines,
    )


def _semantic_projection(text: str) -> str:
    """Remove Markdown blocks that cannot carry semantic prose or routes."""

    parsed = _parse_commonmark_blocks(_body_without_frontmatter(text))
    without_raw = _without_raw_html_code(
        parsed.text,
        parsed.inline_segments,
        dict(parsed.definitions),
    )
    without_inline = _without_inline_html_constructs(
        without_raw,
        parsed.inline_segments,
    )
    stabilized = _stabilize_projected_inline_indentation(
        without_inline,
        parsed.inline_segments,
    )
    return _normalize_surviving_root_indentation(
        stabilized,
        parsed.reference_lines,
    )


def _stabilize_projected_inline_indentation(
    text: str,
    segments: tuple[_CommonMarkInlineSegment, ...],
) -> str:
    """Keep projected paragraphs from becoming code without losing provenance."""

    characters = list(text)
    for segment in segments:
        paragraph_established = False
        prior_mapped: list[int] = []
        line_start = 0
        while line_start < len(segment.text):
            line_end = segment.text.find("\n", line_start)
            if line_end < 0:
                line_end = len(segment.text)
            cursor = line_start
            while cursor < line_end and segment.text[cursor] in " \t":
                cursor += 1
            mapped = segment.projected_offsets[cursor] if cursor < line_end else None
            if (
                mapped is not None
                and not paragraph_established
                and _projected_line_becomes_indented_code(characters, mapped)
            ):
                # A later physical line can look like root indented code while
                # still belonging to the paragraph established by an earlier
                # list/container line.  Preserve that authoritative ownership:
                # anchor a line that masking emptied, and never put a marker in
                # front of an already-live continuation such as a code span.
                sentinel = (
                    prior_mapped[0]
                    if prior_mapped
                    else _container_relative_sentinel_offset(characters, mapped)
                )
                characters[sentinel] = REFERENCE_NONSEMANTIC_LINE

            line_offsets = tuple(
                offset
                for offset in segment.projected_offsets[line_start:line_end]
                if offset is not None
            )
            paragraph_established = paragraph_established or any(
                characters[offset] not in " \t\r\n" for offset in line_offsets
            )
            prior_mapped.extend(line_offsets)
            line_start = line_end + 1
    return "".join(characters)


def _normalize_surviving_root_indentation(
    text: str,
    reference_lines: tuple[int, ...],
) -> str:
    """Keep semantic/reference lines from becoming orphaned root code."""

    lines = text.split("\n")
    for index in reference_lines:
        if index >= len(lines):
            continue
        line = lines[index]
        indent, content_start = _leading_indent(line)
        if indent >= 4 and line[content_start:].strip():
            lines[index] = f"   {line[content_start:]}"
    return "\n".join(lines)


def _without_raw_html_code(
    text: str,
    inline_segments: tuple[_CommonMarkInlineSegment, ...] = (),
    definitions: dict[str, str] | None = None,
) -> str:
    """Blank CommonMark raw-text elements plus explicit HTML `code` regions."""

    characters = list(text)
    raw_openers: set[int] = set()
    definition_context = definitions or {}
    if inline_segments:
        for segment in inline_segments:
            for span in _inline_context_index(
                segment.text,
                definition_context,
            ).protected_spans:
                mapped = next(
                    (
                        offset
                        for offset in segment.projected_offsets[span.start : span.end]
                        if offset is not None
                    ),
                    None,
                )
                if mapped is not None:
                    raw_openers.add(mapped)
    else:
        raw_openers.update(
            span.start
            for span in _inline_context_index(
                text,
                definition_context,
            ).protected_spans
        )
    leading_offsets = _inline_leading_offsets(
        inline_segments,
        projected=True,
    )
    cursor = 0
    while match := RAW_SEMANTIC_HTML_OPEN_RE.search(text, cursor):
        if match.start() not in raw_openers:
            cursor = match.end()
            continue
        opener_end = _html_opener_end(text, match.end())
        if opener_end is None:
            _blank_non_newlines(characters, match.start(), len(text))
            if match.start() in leading_offsets:
                characters[match.start()] = REFERENCE_NONSEMANTIC_LINE
            break

        opener = text[match.start() : opener_end]
        if opener[:-1].rstrip().endswith("/"):
            _blank_non_newlines(characters, match.start(), opener_end)
            if match.start() in leading_offsets:
                characters[match.start()] = REFERENCE_NONSEMANTIC_LINE
            cursor = opener_end
            continue

        tag = match.group("tag")
        closing = re.compile(rf"</{re.escape(tag)}\s*>", re.IGNORECASE).search(
            text, opener_end
        )
        region_end = closing.end() if closing is not None else len(text)
        _blank_non_newlines(characters, match.start(), region_end)
        if match.start() in leading_offsets:
            characters[match.start()] = REFERENCE_NONSEMANTIC_LINE
        cursor = region_end
    return "".join(characters)


def _without_inline_html_constructs(
    text: str,
    inline_segments: tuple[_CommonMarkInlineSegment, ...],
) -> str:
    """Blank inline tokens through block-owned projected-source offsets."""

    characters = list(text)
    for segment in inline_segments:
        for span in _inline_context_index(segment.text, {}).protected_spans:
            _blank_mapped_inline_span(
                characters,
                segment,
                span.start,
                span.end,
                segment.projected_offsets,
            )
    return "".join(characters)


def _projection_inline_code_spans(
    parsed: _BlockProjection,
) -> tuple[tuple[int, int, str], ...]:
    """Return rendered code spans using one block-owned inline projection."""

    definitions = dict(parsed.definitions)
    spans: list[tuple[int, int, str]] = []
    for segment in parsed.inline_segments:
        context = _inline_context_index(
            _without_raw_html_code(segment.text, definitions=definitions),
            definitions,
        )
        for start, end, content in context.code_spans:
            physical = tuple(
                offset
                for offset in segment.source_offsets[start:end]
                if offset is not None
            )
            if physical:
                spans.append((physical[0], physical[-1] + 1, content))
    return tuple(spans)


def _inline_code_spans(text: str) -> tuple[tuple[int, int, str], ...]:
    """Return rendered CommonMark code spans at physical source offsets."""

    return _projection_inline_code_spans(_parse_commonmark_blocks(text))


def _without_inline_code(text: str) -> str:
    parsed = _parse_commonmark_blocks(text)
    characters = list(text)
    definitions = dict(parsed.definitions)
    for segment in parsed.inline_segments:
        context = _inline_context_index(
            _without_raw_html_code(segment.text, definitions=definitions),
            definitions,
        )
        for start, end, _ in context.code_spans:
            _blank_mapped_inline_span(
                characters,
                segment,
                start,
                end,
                segment.source_offsets,
            )
    return "".join(characters)


def _inline_code_tokens(text: str) -> tuple[str, ...]:
    parsed = _parse_commonmark_blocks(_body_without_frontmatter(text))
    definitions = dict(parsed.definitions)
    tokens: list[str] = []
    for segment in parsed.inline_segments:
        context = _inline_context_index(
            _without_raw_html_code(segment.text, definitions=definitions),
            definitions,
        )
        tokens.extend(content for _, _, content in context.code_spans)
    return tuple(tokens)


def _headings(text: str, level: int) -> tuple[str, ...]:
    return tuple(
        title.strip()
        for marks, title in HEADING_RE.findall(_semantic_projection(text))
        if len(marks) == level
    )


def _first_h1(text: str) -> str | None:
    headings = _headings(text, 1)
    return headings[0] if headings else None
