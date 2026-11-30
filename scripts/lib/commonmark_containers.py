#!/usr/bin/env python3
"""Container block scanning: list items, block quotes, fences, and HTML blocks."""

from __future__ import annotations

import re
from commonmark_state import (
    ATX_HEADING_START_RE,
    COMMONMARK_RAW_TEXT_TAGS,
    ContainerKey,
    FENCE_OPEN_RE,
    HTML_BLOCK_END_MARKERS,
    HTML_TYPE1_START_RE,
    HTML_TYPE6_START_RE,
    HTML_TYPE7_CLOSE_RE,
    HTML_TYPE7_OPEN_RE,
    LIST_MARKER_RE,
    THEMATIC_BREAK_RE,
    _CommonMarkInlineSegment,
    _ContainerLine,
    _FenceState,
    _HtmlBlockState,
    _ListContainer,
    _ListItemLayout,
)


def _blank_non_newlines(characters: list[str], start: int, end: int) -> None:
    for index in range(start, end):
        if characters[index] != "\n":
            characters[index] = " "


def _html_opener_end(text: str, start: int) -> int | None:
    """Find an HTML opener end without treating `>` inside quotes as syntax."""

    quote: str | None = None
    for index in range(start, len(text)):
        character = text[index]
        if quote is not None:
            if character == quote:
                quote = None
            continue
        if character in "\"'":
            quote = character
        elif character == ">":
            return index + 1
    return None


def _inline_leading_offsets(
    segments: tuple[_CommonMarkInlineSegment, ...],
    *,
    projected: bool,
) -> frozenset[int]:
    """Return mapped offsets of first non-whitespace inline text per line."""

    leading: set[int] = set()
    for segment in segments:
        offsets = segment.projected_offsets if projected else segment.source_offsets
        line_start = 0
        while line_start < len(segment.text):
            line_end = segment.text.find("\n", line_start)
            if line_end < 0:
                line_end = len(segment.text)
            cursor = line_start
            while cursor < line_end and segment.text[cursor] in " \t":
                cursor += 1
            if cursor < line_end and offsets[cursor] is not None:
                leading.add(offsets[cursor])
            line_start = line_end + 1
    return frozenset(leading)


def _leading_indent(line: str) -> tuple[int, int]:
    """Return CommonMark indentation columns and the first content index."""

    columns = 0
    index = 0
    while index < len(line) and line[index] in " \t":
        if line[index] == "\t":
            columns += 4 - (columns % 4)
        else:
            columns += 1
        index += 1
    return columns, index


def _columns_after(text: str, start: int) -> int:
    columns = start
    for character in text:
        if character == "\t":
            columns += 4 - (columns % 4)
        else:
            columns += 1
    return columns


def _blockquote_content(line: str) -> tuple[str, int]:
    """Return content after explicit CommonMark blockquote container prefixes."""

    def container_relative_content(
        content: str,
        start_column: int,
        generated_spaces: int,
    ) -> str:
        """Expand leading tabs at their physical, not stripped, column."""

        expanded = [" " * generated_spaces]
        content_cursor = 0
        column = start_column
        while content_cursor < len(content) and content[content_cursor] in " \t":
            if content[content_cursor] == "\t":
                width = 4 - (column % 4)
                expanded.append(" " * width)
                column += width
            else:
                expanded.append(" ")
                column += 1
            content_cursor += 1
        expanded.append(content[content_cursor:])
        return "".join(expanded)

    cursor = 0
    column = 0
    depth = 0
    virtual_spaces = 0
    while True:
        content_start = cursor
        content_column = column
        content_virtual_spaces = virtual_spaces
        indent = virtual_spaces
        virtual_spaces = 0
        while cursor < len(line) and line[cursor] == " " and indent < 4:
            cursor += 1
            column += 1
            indent += 1
        if indent > 3 or cursor >= len(line) or line[cursor] != ">":
            return (
                (
                    container_relative_content(
                        line[content_start:],
                        content_column,
                        content_virtual_spaces,
                    )
                    if depth
                    else line[content_start:]
                ),
                depth,
            )
        cursor += 1
        column += 1
        depth += 1
        if cursor >= len(line):
            break
        if line[cursor] == " ":
            cursor += 1
            column += 1
        elif line[cursor] == "\t":
            tab_width = 4 - (column % 4)
            cursor += 1
            column += tab_width
            virtual_spaces = tab_width - 1
    return " " * virtual_spaces, depth


def _list_item_layout(line: str, indent: int, index: int) -> _ListItemLayout | None:
    """Return CommonMark list-marker layout and interruption metadata."""

    match = LIST_MARKER_RE.match(line, index)
    if match is None:
        return None
    marker = line[index : match.start("space")]
    marker_end = indent + len(marker)
    whitespace = match.group("space")
    ordered_start = int(marker[:-1]) if marker[0].isdigit() else None
    empty = not line[match.end() :].strip()
    if not whitespace:
        return _ListItemLayout(
            marker_end + 1,
            match.end(),
            False,
            ordered_start,
            True,
        )
    whitespace_end = _columns_after(whitespace, marker_end)
    width = whitespace_end - marker_end
    if width <= 4:
        return _ListItemLayout(
            marker_end + width,
            match.end(),
            False,
            ordered_start,
            empty,
        )
    return _ListItemLayout(
        marker_end + 1,
        match.end(),
        not empty,
        ordered_start,
        empty,
    )


def _list_item_interrupts_paragraph(layout: _ListItemLayout) -> bool:
    """Return whether a list marker may interrupt an open paragraph."""

    return not layout.empty and (
        layout.ordered_start is None or layout.ordered_start == 1
    )


def _strip_indent_columns(text: str, width: int) -> str:
    """Strip indentation columns, retaining a partial tab as spaces."""

    columns = 0
    index = 0
    while index < len(text) and columns < width and text[index] in " \t":
        next_columns = (
            columns + 4 - (columns % 4) if text[index] == "\t" else columns + 1
        )
        index += 1
        if next_columns > width:
            return " " * (next_columns - width) + text[index:]
        columns = next_columns
    return text[index:] if columns >= width else text


class _ContainerCursor:
    """Track explicit blockquote and list containers for one block pass."""

    def __init__(self) -> None:
        self.list_containers: list[_ListContainer] = []
        self.quote_identities: list[int] = []
        self.next_identity = 1

    def parse(
        self,
        line: str,
        *,
        allow_new_list: bool,
        paragraph_open: dict[ContainerKey, bool],
    ) -> _ContainerLine:
        content, quote_depth = _blockquote_content(line)
        current_key = self._key()
        lazy_continuation = False
        if (
            quote_depth < len(self.quote_identities)
            and paragraph_open.get(current_key, False)
            and _is_quote_lazy_continuation(content, current_key)
        ):
            quote_depth = len(self.quote_identities)
            lazy_continuation = True
        if quote_depth != len(self.quote_identities):
            paragraph_open.pop(self._key(), None)
            self.list_containers.clear()
            if quote_depth < len(self.quote_identities):
                del self.quote_identities[quote_depth:]
            else:
                while len(self.quote_identities) < quote_depth:
                    self.quote_identities.append(self._new_identity())

        if not content.strip():
            return self._line(
                content,
                blank=True,
                lazy_continuation=lazy_continuation,
            )

        indent, _ = _leading_indent(content)
        while self.list_containers and indent < self.list_containers[-1].content_indent:
            paragraph_open.pop(self._key(), None)
            self.list_containers.pop()
        container_indent = (
            self.list_containers[-1].content_indent if self.list_containers else 0
        )
        if indent - container_indent >= 4:
            return self._line(
                content,
                indented_code=True,
                lazy_continuation=lazy_continuation,
            )

        remaining = _strip_indent_columns(content, container_indent)
        if not allow_new_list:
            return self._line(
                remaining,
                lazy_continuation=lazy_continuation,
            )

        current_indent = container_indent
        while remaining:
            candidate = _leaf_candidate(remaining)
            if candidate is not None and THEMATIC_BREAK_RE.fullmatch(candidate):
                break

            local_indent, marker_index = _leading_indent(remaining)
            layout = _list_item_layout(
                remaining,
                current_indent + local_indent,
                marker_index,
            )
            if layout is None:
                break

            current_key = self._key()
            paragraph_is_open = paragraph_open.get(current_key, False)
            if paragraph_is_open and not _list_item_interrupts_paragraph(layout):
                break
            if paragraph_is_open:
                paragraph_open.pop(current_key, None)

            self.list_containers.append(
                _ListContainer(layout.content_indent, self._new_identity())
            )
            remaining = remaining[layout.content_index :]
            current_indent = layout.content_indent
            if layout.first_content_is_code:
                return self._line(
                    remaining,
                    indented_code=True,
                    lazy_continuation=lazy_continuation,
                )

        return self._line(
            remaining,
            lazy_continuation=lazy_continuation,
        )

    def _new_identity(self) -> int:
        identity = self.next_identity
        self.next_identity += 1
        return identity

    def content_indent(self) -> int:
        return self.list_containers[-1].content_indent if self.list_containers else 0

    def _key(self) -> ContainerKey:
        return (
            tuple(self.quote_identities),
            tuple(container.identity for container in self.list_containers),
        )

    def _line(
        self,
        content: str,
        *,
        blank: bool = False,
        indented_code: bool = False,
        lazy_continuation: bool = False,
    ) -> _ContainerLine:
        return _ContainerLine(
            content=content,
            key=self._key(),
            blank=blank,
            indented_code=indented_code,
            lazy_continuation=lazy_continuation,
        )


def _leaf_candidate(content: str) -> str | None:
    """Return block-leaf content when indentation permits a leaf opener."""

    indent, _ = _leading_indent(content)
    if indent > 3:
        return None
    return _strip_indent_columns(content, indent)


def _fence_open(candidate: str, key: ContainerKey) -> _FenceState | None:
    match = FENCE_OPEN_RE.fullmatch(candidate)
    if match is None:
        return None
    fence = match.group("fence")
    if fence[0] == "`" and "`" in match.group("info"):
        return None
    return _FenceState(key=key, character=fence[0], width=len(fence))


def _is_fence_close(candidate: str | None, state: _FenceState) -> bool:
    if candidate is None or not candidate.startswith(state.character):
        return False
    width = 0
    while width < len(candidate) and candidate[width] == state.character:
        width += 1
    return width >= state.width and not candidate[width:].strip(" \t")


def _html_block_start(
    candidate: str,
    key: ContainerKey,
    *,
    allow_type7: bool,
) -> _HtmlBlockState | None:
    if HTML_TYPE1_START_RE.match(candidate):
        block_type = 1
    elif candidate.startswith("<!--"):
        block_type = 2
    elif candidate.startswith("<?"):
        block_type = 3
    elif candidate.startswith("<![CDATA["):
        block_type = 5
    elif re.match(r"^<![A-Za-z]", candidate):
        block_type = 4
    elif HTML_TYPE6_START_RE.match(candidate):
        block_type = 6
    else:
        type7_open = HTML_TYPE7_OPEN_RE.fullmatch(candidate)
        type7_close = HTML_TYPE7_CLOSE_RE.fullmatch(candidate)
        if not allow_type7 or (type7_open is None and type7_close is None):
            return None
        if (
            type7_open is not None
            and type7_open.group("tag").casefold() in COMMONMARK_RAW_TEXT_TAGS
        ):
            return None
        block_type = 7
    return _HtmlBlockState(key=key, block_type=block_type)


def _starts_leaf_block(
    candidate: str,
    key: ContainerKey,
    *,
    allow_type7_html: bool,
) -> bool:
    """Recognize leaf openers that end a paragraph or lazy container."""

    return (
        ATX_HEADING_START_RE.match(candidate) is not None
        or THEMATIC_BREAK_RE.fullmatch(candidate) is not None
        or _fence_open(candidate, key) is not None
        or _html_block_start(
            candidate,
            key,
            allow_type7=allow_type7_html,
        )
        is not None
    )


def _html_block_ends(candidate: str, state: _HtmlBlockState) -> bool:
    marker = HTML_BLOCK_END_MARKERS[state.block_type]
    if isinstance(marker, re.Pattern):
        return marker.search(candidate) is not None
    return marker is not None and marker in candidate


def _projected_line_becomes_indented_code(
    characters: list[str],
    mapped: int,
) -> bool:
    """Detect a projected inline line that lost its paragraph predecessor."""

    line_start = mapped
    while line_start > 0 and characters[line_start - 1] not in "\r\n":
        line_start -= 1
    line_end = mapped
    while line_end < len(characters) and characters[line_end] not in "\r\n":
        line_end += 1
    line = "".join(characters[line_start:line_end])
    projected = _ContainerCursor().parse(
        line,
        allow_new_list=True,
        paragraph_open={},
    )
    return projected.indented_code


def _container_relative_sentinel_offset(
    characters: list[str],
    mapped: int,
) -> int:
    """Place a stability marker inside indentation, preserving list syntax."""

    line_start = mapped
    while line_start > 0 and characters[line_start - 1] not in "\r\n":
        line_start -= 1
    whitespace_start = mapped
    while whitespace_start > line_start and characters[whitespace_start - 1] in " \t":
        whitespace_start -= 1
    if whitespace_start == mapped:
        return mapped

    prefix = "".join(characters[line_start:whitespace_start])
    list_marker = re.search(r"(?:^|[> \t])(?:[-+*]|[0-9]{1,9}[.)])$", prefix)
    if list_marker is not None:
        return whitespace_start + 1 if whitespace_start + 1 < mapped else mapped
    return whitespace_start


def _is_quote_lazy_continuation(
    content: str,
    key: ContainerKey,
) -> bool:
    """Return whether omitted quote markers continue the deepest paragraph."""

    candidate = _leaf_candidate(content)
    if not content.strip():
        return False
    if candidate is None:
        return True
    if _starts_leaf_block(candidate, key, allow_type7_html=False):
        return False

    indent, marker_index = _leading_indent(candidate)
    if _list_item_layout(candidate, indent, marker_index) is not None:
        return False
    return True
