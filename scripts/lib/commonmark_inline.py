#!/usr/bin/env python3
"""The CommonMark inline phase: code spans, links, autolinks, and protected spans."""

from __future__ import annotations

import html
import posixpath
import re
from commonmark_state import (
    INLINE_HTML_TAG_RE,
    REFERENCE_MULTILINE_TITLE,
    _InlineBracketFrame,
    _InlineContextIndex,
    _InlineProtectedSpan,
    _InlineTerminatorIndex,
)
from commonmark_containers import _blank_non_newlines
from commonmark_references import (
    _normalize_reference_label,
    _parse_reference_destination,
    _reference_definition_split,
    _reference_label_length,
)


def _is_escaped(text: str, index: int) -> bool:
    backslashes = 0
    cursor = index - 1
    while cursor >= 0 and text[cursor] == "\\":
        backslashes += 1
        cursor -= 1
    return backslashes % 2 == 1


def _inline_code_run_index(
    text: str,
) -> tuple[
    tuple[tuple[int, int, int, bool], ...],
    tuple[int | None, ...],
    dict[int, int],
]:
    """Index every backtick run and its next exact-width candidate."""

    runs: list[tuple[int, int, int, bool]] = []
    cursor = 0
    backslash_run = 0
    while cursor < len(text):
        if text[cursor] == "\\":
            backslash_run += 1
            cursor += 1
            continue
        if text[cursor] != "`":
            backslash_run = 0
            cursor += 1
            continue

        start = cursor
        while cursor < len(text) and text[cursor] == "`":
            cursor += 1
        runs.append((start, cursor, cursor - start, backslash_run % 2 == 1))
        backslash_run = 0

    next_candidate_width: list[int | None] = [None] * len(runs)
    latest_by_width: dict[int, int] = {}
    for index in range(len(runs) - 1, -1, -1):
        _, _, width, escaped = runs[index]
        opener_width = width - 1 if escaped else width
        next_candidate_width[index] = latest_by_width.get(opener_width)
        latest_by_width[width] = index

    return (
        tuple(runs),
        tuple(next_candidate_width),
        {start: index for index, (start, _, _, _) in enumerate(runs)},
    )


def _normalize_code_span_content(content: str) -> str:
    content = re.sub(r"\r\n|\r|\n", " ", content)
    if (
        content
        and any(character != " " for character in content)
        and content.startswith(" ")
        and content.endswith(" ")
    ):
        return content[1:-1]
    return content


COMMONMARK_ESCAPABLE = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
COMMONMARK_ESCAPE_RE = re.compile(rf"\\([{re.escape(COMMONMARK_ESCAPABLE)}])")
COMMONMARK_ENTITY_RE = re.compile(
    r"&(?:#[0-9]{1,7}|#[xX][0-9A-Fa-f]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});"
)
AUTOLINK_URI_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]{1,31}:[^<>\x00-\x20]*")
AUTOLINK_EMAIL_RE = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*"
)


def _decode_commonmark_destination(target: str) -> str:
    target = COMMONMARK_ESCAPE_RE.sub(r"\1", target)
    return COMMONMARK_ENTITY_RE.sub(
        lambda match: html.unescape(match.group(0)),
        target,
    )


def _normalize_link(source: str, raw_target: str) -> str | None:
    target = raw_target.strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    if not target:
        return None
    target = _decode_commonmark_destination(target)
    target = target.split("#", 1)[0]
    if not target or "://" in target or target.startswith(("mailto:", "#")):
        return None
    return posixpath.normpath(posixpath.join(posixpath.dirname(source), target))


def _reference_label_at(text: str, start: int) -> tuple[str, int] | None:
    """Consume one CommonMark reference label without unescaping its text."""

    if start >= len(text) or text[start] != "[":
        return None
    cursor = start + 1
    label_start = cursor
    while cursor < len(text):
        character = text[cursor]
        if character == "\\" and cursor + 1 < len(text):
            cursor += 2
            continue
        if character == "[":
            return None
        if character == "]":
            label = text[label_start:cursor]
            if _reference_label_length(label) > 999:
                return None
            return label, cursor + 1
        cursor += 1
    return None


def _reference_key(label: str) -> str | None:
    """Return a normalized key only when text can be a reference label."""

    if _reference_label_length(label) > 999:
        return None
    cursor = 0
    while cursor < len(label):
        if (
            label[cursor] == "\\"
            and cursor + 1 < len(label)
            and label[cursor + 1] in COMMONMARK_ESCAPABLE
        ):
            cursor += 2
            continue
        if label[cursor] in "[]":
            return None
        cursor += 1
    normalized = _normalize_reference_label(label)
    return normalized or None


def _skip_spnl(text: str, cursor: int) -> int:
    """Consume spaces/tabs and at most one CommonMark line ending."""

    while cursor < len(text) and text[cursor] in " \t":
        cursor += 1
    if cursor < len(text) and text[cursor] == "\n":
        cursor += 1
        while cursor < len(text) and text[cursor] in " \t":
            cursor += 1
    return cursor


def _inline_link_at(text: str, opening: int) -> tuple[int, str] | None:
    """Return the end and raw destination of a valid CommonMark inline target."""

    cursor = _skip_spnl(text, opening + 1)
    if cursor >= len(text):
        return None
    if text[cursor] == ")":
        return cursor + 1, ""

    destination_start = cursor
    if text[cursor] == "<":
        cursor += 1
        while cursor < len(text):
            character = text[cursor]
            if (
                character == "\\"
                and cursor + 1 < len(text)
                and text[cursor + 1] in COMMONMARK_ESCAPABLE
            ):
                cursor += 2
                continue
            if character in "\r\n<":
                return None
            if character == ">":
                cursor += 1
                destination = text[destination_start:cursor]
                break
            cursor += 1
        else:
            return None
    else:
        parentheses = 0
        while cursor < len(text):
            character = text[cursor]
            if (
                character == "\\"
                and cursor + 1 < len(text)
                and text[cursor + 1] in COMMONMARK_ESCAPABLE
            ):
                cursor += 2
                continue
            if character in " \t\r\n":
                break
            if character == "<" or ord(character) < 0x20:
                return None
            if character == "(":
                parentheses += 1
                if parentheses > 32:
                    return None
            elif character == ")":
                if parentheses == 0:
                    return cursor + 1, text[destination_start:cursor]
                parentheses -= 1
            cursor += 1
        if cursor == destination_start or parentheses:
            return None
        destination = text[destination_start:cursor]

    if cursor < len(text) and text[cursor] == ")":
        return cursor + 1, destination
    if cursor >= len(text) or text[cursor] not in " \t\r\n":
        return None
    cursor = _skip_spnl(text, cursor)
    if cursor < len(text) and text[cursor] == ")":
        return cursor + 1, destination
    if cursor >= len(text) or text[cursor] not in "\"'(":
        return None

    opener = text[cursor]
    closer = {'"': '"', "'": "'", "(": ")"}[opener]
    cursor += 1
    while cursor < len(text):
        character = text[cursor]
        if (
            character == "\\"
            and cursor + 1 < len(text)
            and text[cursor + 1] in COMMONMARK_ESCAPABLE
        ):
            cursor += 2
            continue
        if character in "\r\n":
            next_line = cursor + 1
            if character == "\r" and next_line < len(text) and text[next_line] == "\n":
                next_line += 1
            while next_line < len(text) and text[next_line] in " \t":
                next_line += 1
            if next_line < len(text) and text[next_line] in "\r\n":
                return None
        if opener == "(" and character == "(":
            return None
        if character == closer:
            cursor = _skip_spnl(text, cursor + 1)
            return (
                (cursor + 1, destination)
                if cursor < len(text) and text[cursor] == ")"
                else None
            )
        cursor += 1
    return None


def _next_terminator_positions(text: str, marker: str) -> tuple[int, ...]:
    """Index the next marker start at or after every segment offset."""

    positions = [-1] * (len(text) + 1)
    next_position = -1
    for index in range(len(text) - 1, -1, -1):
        if text.startswith(marker, index):
            next_position = index
        positions[index] = next_position
    return tuple(positions)


def _inline_terminator_index(text: str) -> _InlineTerminatorIndex:
    """Build all unambiguous raw-inline terminator indexes in one pass each."""

    return _InlineTerminatorIndex(
        _next_terminator_positions(text, ">"),
        _next_terminator_positions(text, "?>"),
        _next_terminator_positions(text, "-->"),
        _next_terminator_positions(text, "]]>"),
    )


def _inline_comment_span_at(
    text: str,
    start: int,
    terminators: _InlineTerminatorIndex,
    *,
    ignore_escape: bool = False,
) -> _InlineProtectedSpan | None:
    """Return one bounded lexical HTML comment at ``start``."""

    if not text.startswith("<!--", start) or (
        not ignore_escape and _is_escaped(text, start)
    ):
        return None
    if text.startswith("<!-->", start):
        return _InlineProtectedSpan(start, start + 5)
    if text.startswith("<!--->", start):
        return _InlineProtectedSpan(start, start + 6)
    terminator = terminators.comment[start + 4]
    return _InlineProtectedSpan(start, terminator + 3) if terminator >= 0 else None


def _inline_protected_span_at(
    text: str,
    start: int,
    terminators: _InlineTerminatorIndex,
) -> _InlineProtectedSpan | None:
    """Return one bounded autolink or raw-inline token at ``start``."""

    if text[start] != "<" or _is_escaped(text, start):
        return None

    greater_than = terminators.greater_than[start + 1]
    if greater_than >= 0:
        if AUTOLINK_URI_RE.fullmatch(
            text, start + 1, greater_than
        ) or AUTOLINK_EMAIL_RE.fullmatch(text, start + 1, greater_than):
            return _InlineProtectedSpan(start, greater_than + 1)

    comment = _inline_comment_span_at(
        text,
        start,
        terminators,
        ignore_escape=True,
    )
    if comment is not None:
        return comment
    if text.startswith("<?", start):
        terminator = terminators.processing_instruction[start + 2]
        return (
            _InlineProtectedSpan(
                start,
                terminator + 2,
            )
            if terminator >= 0
            else None
        )
    if text.startswith("<![CDATA[", start):
        terminator = terminators.cdata[start + 9]
        return _InlineProtectedSpan(start, terminator + 3) if terminator >= 0 else None
    if (
        text.startswith("<!", start)
        and start + 2 < len(text)
        and text[start + 2].isascii()
        and text[start + 2].isalpha()
    ):
        return (
            _InlineProtectedSpan(start, greater_than + 1) if greater_than >= 0 else None
        )

    token = INLINE_HTML_TAG_RE.match(text, start)
    return _InlineProtectedSpan(start, token.end()) if token is not None else None


def _without_inline_protected_constructs(text: str) -> str:
    characters = list(text)
    for span in _inline_context_index(text, {}).protected_spans:
        _blank_non_newlines(characters, span.start, span.end)
    return "".join(characters)


def _reference_definition_line_end(
    text: str,
    start: int,
    definitions: dict[str, str],
) -> int | None:
    """Return a projected definition-line end so its syntax cannot form code."""

    if not definitions or (start > 0 and text[start - 1] != "\n"):
        return None
    end = text.find("\n", start)
    if end < 0:
        end = len(text)
    split = _reference_definition_split(text[start:end])
    if split is None:
        return None
    label, _, rest = split
    if _normalize_reference_label(label) not in definitions:
        return None
    destination = _parse_reference_destination(rest)
    return (
        end
        if destination is not None
        and destination.title_phase != REFERENCE_MULTILINE_TITLE
        else None
    )


def _inline_context_index(
    text: str,
    definitions: dict[str, str],
) -> _InlineContextIndex:
    """Index rendered code, protected tokens, and anchors in one forward pass."""

    if "`" in text:
        runs, next_candidate, run_at = _inline_code_run_index(text)
    else:
        runs, next_candidate, run_at = (), (), {}
    terminators = _inline_terminator_index(text) if "<" in text else None
    code_spans: list[tuple[int, int, str]] = []
    protected_spans: list[_InlineProtectedSpan] = []
    targets: list[str] = []
    brackets: list[_InlineBracketFrame] = []
    cursor = 0
    definition_prefix = bool(definitions)

    def propagate_nested_link(value: bool) -> None:
        if value and brackets:
            brackets[-1].nested_link = True

    def complete_link(
        frame: _InlineBracketFrame,
        target: str,
        end: int,
    ) -> int:
        if frame.is_image:
            del targets[frame.target_checkpoint :]
            del code_spans[frame.code_checkpoint :]
            propagate_nested_link(frame.nested_link)
        else:
            targets.append(target)
            propagate_nested_link(True)
        return end

    while cursor < len(text):
        if definition_prefix:
            definition_end = _reference_definition_line_end(
                text,
                cursor,
                definitions,
            )
            if definition_end is not None:
                cursor = definition_end
                continue
            if text[cursor] in "\r\n":
                cursor += 1
                continue
            definition_prefix = False

        if text[cursor] == "<" and terminators is not None:
            protected = _inline_protected_span_at(
                text,
                cursor,
                terminators,
            )
            if protected is not None:
                protected_spans.append(protected)
                cursor = protected.end
                continue

        run_index = run_at.get(cursor)
        if run_index is not None:
            opener_start, opener_end, opener_width, escaped = runs[run_index]
            if escaped:
                opener_start += 1
                opener_width -= 1
            closer_index = next_candidate[run_index] if opener_width > 0 else None
            if closer_index is not None:
                closer_start, closer_end, _, _ = runs[closer_index]
                code_spans.append(
                    (
                        opener_start,
                        closer_end,
                        _normalize_code_span_content(text[opener_end:closer_start]),
                    )
                )
                cursor = closer_end
                continue
            cursor = runs[run_index][1]
            continue

        character = text[cursor]
        if character == "[" and not _is_escaped(text, cursor):
            if brackets:
                brackets[-1].nested_bracket = True
            brackets.append(
                _InlineBracketFrame(
                    cursor,
                    cursor > 0
                    and text[cursor - 1] == "!"
                    and not _is_escaped(text, cursor - 1),
                    len(targets),
                    len(code_spans),
                )
            )
            cursor += 1
            continue

        if character != "]" or _is_escaped(text, cursor) or not brackets:
            cursor += 1
            continue

        frame = brackets.pop()
        first_end = cursor + 1
        inline = (
            _inline_link_at(text, first_end)
            if first_end < len(text) and text[first_end] == "("
            else None
        )
        if inline is not None:
            inline_end, target = inline
            if frame.nested_link and not frame.is_image:
                propagate_nested_link(True)
                cursor = first_end
            else:
                cursor = complete_link(frame, target, inline_end)
            continue

        reference_key: str | None = None
        usage_end = first_end
        has_second_label = first_end < len(text) and text[first_end] == "["
        if has_second_label:
            second = _reference_label_at(text, first_end)
            if second is not None:
                second_label, usage_end = second
                reference_key = (
                    _reference_key(text[frame.start + 1 : cursor])
                    if not second_label
                    else _normalize_reference_label(second_label)
                )
            elif not frame.nested_bracket:
                reference_key = _reference_key(text[frame.start + 1 : cursor])
        elif not frame.nested_bracket:
            reference_key = _reference_key(text[frame.start + 1 : cursor])

        target = definitions.get(reference_key) if reference_key else None
        if target is not None:
            cursor = complete_link(frame, target, usage_end)
            continue

        propagate_nested_link(frame.nested_link)
        cursor = first_end

    return _InlineContextIndex(
        tuple(code_spans),
        tuple(protected_spans),
        tuple(targets),
    )
