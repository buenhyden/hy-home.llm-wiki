#!/usr/bin/env python3
"""The CommonMark block phase: leaf and container block parsing into a projection."""

from __future__ import annotations

import re
from commonmark_state import (
    ATX_HEADING_START_RE,
    ContainerKey,
    REFERENCE_AFTER_DEFINITION,
    REFERENCE_DESTINATION,
    REFERENCE_FOLLOWING_TITLE,
    REFERENCE_MULTILINE_TITLE,
    REFERENCE_NONSEMANTIC_LINE,
    REFERENCE_PENDING_LABEL,
    SETEXT_HEADING_UNDERLINE_RE,
    THEMATIC_BREAK_RE,
    _BlockInlineLine,
    _BlockProjection,
    _CommonMarkInlineSegment,
    _FenceState,
    _HtmlBlockState,
    _ReferenceDefinitionState,
)
from commonmark_containers import (
    _ContainerCursor,
    _fence_open,
    _html_block_ends,
    _html_block_start,
    _is_fence_close,
    _leaf_candidate,
    _strip_indent_columns,
)
from commonmark_references import (
    _commonmark_lines,
    _normalize_reference_label,
    _parse_reference_destination,
    _reference_following_title,
    _reference_label_length,
    _reference_label_scan,
    _reference_multiline_title_line,
    _remember_reference_definition,
    _restore_reference_buffer,
    _start_reference_construct,
    _update_paragraph_state,
)


def _build_commonmark_inline_segments(
    source: str,
    projected: list[str],
    inline_lines: list[_BlockInlineLine | None],
) -> tuple[_CommonMarkInlineSegment, ...]:
    """Build inline segments from the authoritative block-pass decisions."""

    source_line_offsets = [0] if inline_lines else []
    for line_ending in re.finditer(r"\r\n|\r|\n", source):
        if line_ending.end() < len(source):
            source_line_offsets.append(line_ending.end())

    projected_line_offsets: list[int] = []
    projected_offset = 0
    for line in projected:
        projected_line_offsets.append(projected_offset)
        projected_offset += len(line) + 1

    def suffix_offsets(
        physical: str,
        inline: str,
        base: int,
    ) -> tuple[int | None, ...]:
        shared_suffix = 0
        limit = min(len(physical), len(inline))
        while (
            shared_suffix < limit
            and physical[-shared_suffix - 1] == inline[-shared_suffix - 1]
        ):
            shared_suffix += 1
        generated_prefix = len(inline) - shared_suffix
        physical_start = base + len(physical) - shared_suffix
        return (None,) * generated_prefix + tuple(
            range(physical_start, physical_start + shared_suffix)
        )

    segments: list[_CommonMarkInlineSegment] = []
    current_text: list[str] = []
    current_source_offsets: list[int | None] = []
    current_projected_offsets: list[int | None] = []
    current_first_line: int | None = None
    current_last_line: int | None = None
    current_key: ContainerKey | None = None

    def flush() -> None:
        nonlocal current_first_line, current_last_line, current_key
        if current_text:
            assert current_first_line is not None
            assert current_last_line is not None
            segments.append(
                _CommonMarkInlineSegment(
                    "\n".join(current_text),
                    current_first_line,
                    current_last_line,
                    tuple(current_source_offsets),
                    tuple(current_projected_offsets),
                )
            )
        current_text.clear()
        current_source_offsets.clear()
        current_projected_offsets.clear()
        current_first_line = None
        current_last_line = None
        current_key = None

    def append_line(record: _BlockInlineLine) -> None:
        nonlocal current_first_line, current_last_line, current_key
        if current_text:
            current_source_offsets.append(None)
            current_projected_offsets.append(None)
        else:
            current_first_line = record.line_number
            current_key = record.key
        current_last_line = record.line_number
        current_text.append(record.text)
        current_source_offsets.extend(
            suffix_offsets(
                record.original,
                record.text,
                source_line_offsets[record.line_number],
            )
        )
        projected_line = projected[record.line_number]
        current_projected_offsets.extend(
            suffix_offsets(
                projected_line,
                record.text,
                projected_line_offsets[record.line_number],
            )
        )

    for record in inline_lines:
        if record is None or not record.enabled:
            flush()
            continue
        if record.kind == "heading":
            flush()
            append_line(record)
            flush()
            continue
        if current_text and current_key != record.key:
            flush()
        append_line(record)
    flush()
    return tuple(segments)


def _parse_commonmark_blocks(text: str) -> _BlockProjection:
    """Project block content and collect contextual CommonMark definitions."""

    projected: list[str] = []
    inline_lines: list[_BlockInlineLine | None] = []
    cursor = _ContainerCursor()
    fence: _FenceState | None = None
    html: _HtmlBlockState | None = None
    reference: _ReferenceDefinitionState | None = None
    definitions: dict[str, str] = {}
    reference_lines: set[int] = set()
    paragraph_open: dict[ContainerKey, bool] = {}

    def append_projected(
        value: str,
        *,
        original: str,
        line_number: int,
        key: ContainerKey,
        inline_text: str | None = None,
        kind: str = "paragraph",
        enabled: bool = True,
    ) -> None:
        projected.append(value)
        inline_lines.append(
            _BlockInlineLine(
                inline_text,
                original,
                line_number,
                key,
                kind,
                enabled,
            )
            if inline_text is not None
            else None
        )

    lines = _commonmark_lines(text)
    for line_number, original in enumerate(lines):
        line = cursor.parse(
            original,
            allow_new_list=fence is None and html is None,
            paragraph_open=paragraph_open,
        )

        active_key = fence.key if fence is not None else html.key if html else None
        if active_key is not None and line.key != active_key:
            fence = None
            html = None
            line = cursor.parse(
                original,
                allow_new_list=True,
                paragraph_open=paragraph_open,
            )

        if fence is not None:
            candidate = _leaf_candidate(line.content)
            append_projected(
                "",
                original=original,
                line_number=line_number,
                key=line.key,
            )
            if _is_fence_close(candidate, fence):
                fence = None
            continue

        if html is not None:
            append_projected(
                "",
                original=original,
                line_number=line_number,
                key=line.key,
            )
            if html.block_type in (6, 7) and line.blank:
                paragraph_open.pop(line.key, None)
                html = None
            elif _html_block_ends(line.content, html):
                html = None
            continue

        candidate = _leaf_candidate(line.content)
        if reference is not None:
            same_container = line.key == reference.key
            reference_candidate = candidate
            candidate_from_indented_code = False
            if reference_candidate is None and reference.phase in (
                REFERENCE_PENDING_LABEL,
                REFERENCE_DESTINATION,
                REFERENCE_FOLLOWING_TITLE,
                REFERENCE_MULTILINE_TITLE,
            ):
                container_relative = (
                    _strip_indent_columns(
                        line.content,
                        cursor.content_indent(),
                    )
                    if line.indented_code
                    else line.content
                )
                reference_candidate = _strip_indent_columns(
                    container_relative,
                    4,
                )
                candidate_from_indented_code = True
            if reference.phase == REFERENCE_PENDING_LABEL:
                if not same_container or line.blank or reference_candidate is None:
                    _restore_reference_buffer(projected, reference, inline_lines)
                    paragraph_open[reference.key] = True
                    reference = None
                else:
                    label_status, label_close = _reference_label_scan(
                        reference_candidate
                    )
                    label_piece = (
                        reference_candidate
                        if label_close is None
                        else reference_candidate[:label_close]
                    )
                    label = f"{reference.label}\n{label_piece}"
                    valid_label = (
                        label_status != "invalid"
                        and _reference_label_length(label) <= 999
                    )
                    if label_status == "open" and valid_label:
                        projected_index = len(projected)
                        append_projected(
                            REFERENCE_NONSEMANTIC_LINE,
                            original=original,
                            line_number=line_number,
                            key=line.key,
                            inline_text=reference_candidate,
                            enabled=False,
                        )
                        reference = _ReferenceDefinitionState(
                            reference.key,
                            REFERENCE_PENDING_LABEL,
                            reference.definition_index,
                            buffer=reference.buffer + ((projected_index, original),),
                            label=label,
                        )
                        continue

                    trailing = (
                        reference_candidate[(label_close or 0) + 1 :]
                        if label_status == "closed" and label_close is not None
                        else ""
                    )
                    normalized_label = _normalize_reference_label(label)
                    if (
                        not valid_label
                        or label_status != "closed"
                        or not trailing.startswith(":")
                        or not normalized_label
                    ):
                        _restore_reference_buffer(projected, reference, inline_lines)
                        paragraph_open[reference.key] = True
                        reference = None
                    else:
                        rest = trailing[1:].lstrip(" \t")
                        destination = (
                            _parse_reference_destination(rest) if rest else None
                        )
                        if rest and destination is None:
                            _restore_reference_buffer(
                                projected,
                                reference,
                                inline_lines,
                            )
                            paragraph_open[reference.key] = True
                            reference = None
                        else:
                            projected_index = len(projected)
                            append_projected(
                                REFERENCE_NONSEMANTIC_LINE,
                                original=original,
                                line_number=line_number,
                                key=line.key,
                                inline_text=reference_candidate,
                                enabled=False,
                            )
                            buffer = reference.buffer + ((projected_index, original),)
                            definition = f"[{normalized_label}]:"
                            if destination is not None:
                                definition = (
                                    f"{definition} "
                                    f"{rest[: destination.destination_end]}"
                                )
                            projected[reference.definition_index] = definition
                            phase = (
                                REFERENCE_DESTINATION
                                if destination is None
                                else destination.title_phase
                            )
                            reference = _ReferenceDefinitionState(
                                reference.key,
                                phase,
                                reference.definition_index,
                                (
                                    destination.opener
                                    if destination is not None
                                    else None
                                ),
                                (
                                    buffer
                                    if phase
                                    in (
                                        REFERENCE_DESTINATION,
                                        REFERENCE_MULTILINE_TITLE,
                                    )
                                    else ()
                                ),
                                normalized_label,
                                (
                                    rest[: destination.destination_end]
                                    if destination is not None
                                    else ""
                                ),
                            )
                            _remember_reference_definition(
                                definitions,
                                reference,
                                reference_lines,
                            )
                            continue
            elif reference.phase == REFERENCE_MULTILINE_TITLE:
                if not same_container or line.blank or reference_candidate is None:
                    _restore_reference_buffer(projected, reference, inline_lines)
                    paragraph_open[reference.key] = True
                    reference = None
                elif not candidate_from_indented_code and ATX_HEADING_START_RE.match(
                    reference_candidate
                ):
                    _restore_reference_buffer(projected, reference, inline_lines)
                    paragraph_open[reference.key] = True
                    reference = None
                else:
                    title_status = _reference_multiline_title_line(
                        reference_candidate,
                        reference.opener or '"',
                    )
                    if title_status == "invalid":
                        _restore_reference_buffer(
                            projected,
                            reference,
                            inline_lines,
                        )
                        paragraph_open[reference.key] = True
                        reference = None
                    else:
                        projected_index = len(projected)
                        append_projected(
                            REFERENCE_NONSEMANTIC_LINE,
                            original=original,
                            line_number=line_number,
                            key=line.key,
                            inline_text=reference_candidate,
                            enabled=False,
                        )
                        buffer = reference.buffer + ((projected_index, original),)
                        reference = _ReferenceDefinitionState(
                            reference.key,
                            (
                                REFERENCE_AFTER_DEFINITION
                                if title_status == "closed"
                                else REFERENCE_MULTILINE_TITLE
                            ),
                            reference.definition_index,
                            (None if title_status == "closed" else reference.opener),
                            () if title_status == "closed" else buffer,
                            reference.label,
                            reference.destination,
                        )
                        _remember_reference_definition(
                            definitions,
                            reference,
                            reference_lines,
                        )
                        continue
            elif not same_container or line.blank:
                if reference.phase == REFERENCE_DESTINATION and reference.buffer:
                    _restore_reference_buffer(projected, reference, inline_lines)
                    paragraph_open[reference.key] = True
                reference = None
            elif reference.phase == REFERENCE_DESTINATION:
                destination = (
                    _parse_reference_destination(reference_candidate)
                    if reference_candidate is not None
                    else None
                )
                if destination is None:
                    _restore_reference_buffer(projected, reference, inline_lines)
                    paragraph_open[reference.key] = True
                    reference = None
                else:
                    definition_original = projected[reference.definition_index]
                    projected[reference.definition_index] = (
                        f"{definition_original.rstrip()} "
                        f"{reference_candidate[: destination.destination_end]}"
                    )
                    projected_index = len(projected)
                    append_projected(
                        REFERENCE_NONSEMANTIC_LINE,
                        original=original,
                        line_number=line_number,
                        key=line.key,
                        inline_text=reference_candidate,
                        enabled=False,
                    )
                    buffer = (
                        reference.buffer
                        or (
                            (
                                reference.definition_index,
                                definition_original,
                            ),
                        )
                    ) + ((projected_index, original),)
                    reference = _ReferenceDefinitionState(
                        reference.key,
                        destination.title_phase,
                        reference.definition_index,
                        destination.opener,
                        (
                            buffer
                            if destination.title_phase == REFERENCE_MULTILINE_TITLE
                            else ()
                        ),
                        reference.label,
                        reference_candidate[: destination.destination_end],
                    )
                    _remember_reference_definition(
                        definitions,
                        reference,
                        reference_lines,
                    )
                    continue
            else:
                if reference.phase == REFERENCE_FOLLOWING_TITLE:
                    following_title = (
                        _reference_following_title(reference_candidate)
                        if reference_candidate is not None
                        else None
                    )
                    if following_title is not None:
                        title_phase, opener = following_title
                        projected_index = len(projected)
                        append_projected(
                            REFERENCE_NONSEMANTIC_LINE,
                            original=original,
                            line_number=line_number,
                            key=line.key,
                            inline_text=reference_candidate,
                            enabled=False,
                        )
                        reference = _ReferenceDefinitionState(
                            reference.key,
                            title_phase,
                            reference.definition_index,
                            opener,
                            (
                                ((projected_index, original),)
                                if title_phase == REFERENCE_MULTILINE_TITLE
                                else ()
                            ),
                            reference.label,
                            reference.destination,
                        )
                        _remember_reference_definition(
                            definitions,
                            reference,
                            reference_lines,
                        )
                        continue

                started_reference = (
                    _start_reference_construct(
                        candidate,
                        original,
                        line.key,
                        len(projected),
                    )
                    if candidate is not None
                    else None
                )
                if started_reference is not None:
                    projected_line, reference = started_reference
                    append_projected(
                        projected_line,
                        original=original,
                        line_number=line_number,
                        key=line.key,
                        inline_text=candidate,
                        enabled=False,
                    )
                    _remember_reference_definition(
                        definitions,
                        reference,
                        reference_lines,
                    )
                    continue
                paragraph_open[reference.key] = True
                reference = None

        if line.indented_code:
            paragraph_continuation = paragraph_open.get(line.key, False)
            inline_text = None
            if paragraph_continuation:
                container_relative = _strip_indent_columns(
                    line.content,
                    cursor.content_indent(),
                )
                inline_text = _strip_indent_columns(container_relative, 4)
            append_projected(
                original if paragraph_continuation else "",
                original=original,
                line_number=line_number,
                key=line.key,
                inline_text=inline_text,
            )
            continue

        if candidate is not None:
            opened_fence = _fence_open(candidate, line.key)
            if opened_fence is not None:
                append_projected(
                    "",
                    original=original,
                    line_number=line_number,
                    key=line.key,
                )
                fence = opened_fence
                paragraph_open.pop(line.key, None)
                continue

            opened_html = _html_block_start(
                candidate,
                line.key,
                allow_type7=not paragraph_open.get(line.key, False),
            )
            if opened_html is not None:
                append_projected(
                    "",
                    original=original,
                    line_number=line_number,
                    key=line.key,
                )
                paragraph_open.pop(line.key, None)
                if not _html_block_ends(candidate, opened_html):
                    html = opened_html
                continue

            if not paragraph_open.get(line.key, False):
                started_reference = _start_reference_construct(
                    candidate,
                    original,
                    line.key,
                    len(projected),
                )
                if started_reference is not None:
                    projected_line, reference = started_reference
                    append_projected(
                        projected_line,
                        original=original,
                        line_number=line_number,
                        key=line.key,
                        inline_text=candidate,
                        enabled=False,
                    )
                    paragraph_open.pop(line.key, None)
                    _remember_reference_definition(
                        definitions,
                        reference,
                        reference_lines,
                    )
                    continue

        inline_text = candidate
        kind = "paragraph"
        if (
            line.blank
            or candidate is None
            or SETEXT_HEADING_UNDERLINE_RE.fullmatch(candidate)
            or THEMATIC_BREAK_RE.fullmatch(candidate)
        ):
            inline_text = None
        elif ATX_HEADING_START_RE.match(candidate):
            kind = "heading"
        append_projected(
            original,
            original=original,
            line_number=line_number,
            key=line.key,
            inline_text=inline_text,
            kind=kind,
        )
        _update_paragraph_state(paragraph_open, line, candidate)

    if reference is not None and reference.phase in (
        REFERENCE_PENDING_LABEL,
        REFERENCE_DESTINATION,
        REFERENCE_MULTILINE_TITLE,
    ):
        _restore_reference_buffer(projected, reference, inline_lines)

    return _BlockProjection(
        "\n".join(projected),
        tuple(definitions.items()),
        _build_commonmark_inline_segments(text, projected, inline_lines),
        tuple(sorted(reference_lines)),
    )


def _project_commonmark_blocks(text: str) -> str:
    """Blank non-semantic CommonMark block leaves while preserving line shape."""

    return _parse_commonmark_blocks(text).text


def _commonmark_inline_segment_records(
    text: str,
) -> tuple[_CommonMarkInlineSegment, ...]:
    """Return inline records established by the authoritative block pass."""

    return _parse_commonmark_blocks(text).inline_segments


def _commonmark_inline_segments(text: str) -> tuple[str, ...]:
    """Project container-stripped inline content one paragraph at a time."""

    return tuple(segment.text for segment in _commonmark_inline_segment_records(text))
