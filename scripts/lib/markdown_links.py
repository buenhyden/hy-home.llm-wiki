"""Shared Markdown link extraction for Archive lifecycle enforcement."""

from __future__ import annotations

import re
import string
from html import unescape
from urllib.parse import unquote_to_bytes

# Link parsing has no independent path/profile inference. Re-exporting the
# shared adapter keeps link consumers on the same registry identity boundary.


REFERENCE_DEFINITION_RE = re.compile(
    r"^[ \t]{0,3}\[(?P<label>[^\]\n]+)\]:[ \t]*"
    r"(?P<destination><[^>\n]+>|[^\s\n]+)(?:[ \t]+.*)?$",
    re.M,
)
REFERENCE_LINK_RE = re.compile(r"\[(?P<text>[^\]\n]+)\]\[(?P<label>[^\]\n]*)\]")
SHORTCUT_REFERENCE_RE = re.compile(r"\[(?P<label>[^\]\n]+)\]")
FENCE_MARKER_RE = re.compile(r"^ {0,3}(?P<run>`{3,}|~{3,})(?P<rest>.*)$")
HTML_LINK_RE = re.compile(
    r"<a\b[^>]*?\bhref\s*=\s*(?:\"(?P<double>[^\"]*)\"|'(?P<single>[^']*)'|(?P<bare>[^\s>]+))[^>]*>",
    re.I,
)
WIKI_LINK_RE = re.compile(r"(?<!\\)\[\[(?P<destination>[^\]|\n]+)(?:\|[^\]\n]*)?\]\]")

ASCII_PUNCTUATION = frozenset(string.punctuation)
EXTERNAL_DESTINATION_PREFIXES = (
    "http://",
    "https://",
    "mailto:",
    "tel:",
    "app://",
)


def visible_markdown(text: str, *, preserve_inline_code: bool = False) -> str:
    """Hide examples/comments, optionally retaining rendered heading code text."""
    visible: list[str] = []
    fence: tuple[str, int] | None = None
    in_comment = False
    for line in text.splitlines(keepends=True):
        content = line.rstrip("\r\n")
        line_ending = line[len(content) :]
        result = list(content)

        if fence is not None:
            marker = FENCE_MARKER_RE.match(content)
            if marker:
                run = marker.group("run")
                rest = marker.group("rest")
                if (
                    run[0] == fence[0]
                    and len(run) >= fence[1]
                    and not rest.strip(" \t")
                ):
                    fence = None
            _blank(result, 0, len(result))
            visible.append("".join(result) + line_ending)
            continue

        cursor = 0
        if in_comment:
            comment_end = content.find("-->")
            if comment_end < 0:
                _blank(result, 0, len(result))
                visible.append("".join(result) + line_ending)
                continue
            cursor = comment_end + 3
            _blank(result, 0, cursor)
            in_comment = False

        if cursor == 0:
            marker = FENCE_MARKER_RE.match(content)
            if marker:
                run = marker.group("run")
                rest = marker.group("rest")
                if run[0] == "~" or "`" not in rest:
                    fence = (run[0], len(run))
                    _blank(result, 0, len(result))
                    visible.append("".join(result) + line_ending)
                    continue

        while cursor < len(content):
            comment_start = content.find("<!--", cursor)
            if comment_start < 0:
                break
            comment_end = content.find("-->", comment_start + 4)
            if comment_end < 0:
                _blank(result, comment_start, len(result))
                in_comment = True
                break
            cursor = comment_end + 3
            _blank(result, comment_start, cursor)

        visible.append("".join(result) + line_ending)
    text = "".join(visible)
    return text if preserve_inline_code else _without_inline_code_spans(text)


def _blank(result: list[str], start: int, end: int) -> None:
    """Blank a visible-text range without changing line offsets."""
    result[start:end] = [" "] * (end - start)


def _without_inline_code_spans(text: str) -> str:
    """Blank CommonMark-style code spans while preserving offsets and lines."""
    result = list(text)
    cursor = 0
    while cursor < len(text):
        if text[cursor] != "`" or _is_escaped(text, cursor):
            cursor += 1
            continue

        opening_end = cursor
        while opening_end < len(text) and text[opening_end] == "`":
            opening_end += 1
        delimiter_length = opening_end - cursor

        search = opening_end
        closing_end: int | None = None
        while search < len(text):
            next_tick = text.find("`", search)
            if next_tick < 0:
                break
            if _is_escaped(text, next_tick):
                search = next_tick + 1
                continue
            run_end = next_tick
            while run_end < len(text) and text[run_end] == "`":
                run_end += 1
            if run_end - next_tick == delimiter_length:
                closing_end = run_end
                break
            search = run_end

        if closing_end is None:
            cursor = opening_end
            continue
        for index in range(cursor, closing_end):
            if result[index] not in "\r\n":
                result[index] = " "
        cursor = closing_end
    return "".join(result)


def normalized_reference_label(label: str) -> str:
    return " ".join(label.split()).casefold()


def decoded_destination(destination: str) -> str:
    """Decode CommonMark backslash escapes for ASCII punctuation only."""
    decoded: list[str] = []
    cursor = 0
    while cursor < len(destination):
        if (
            destination[cursor] == "\\"
            and cursor + 1 < len(destination)
            and destination[cursor + 1] in ASCII_PUNCTUATION
        ):
            decoded.append(destination[cursor + 1])
            cursor += 2
            continue
        decoded.append(destination[cursor])
        cursor += 1
    return "".join(decoded)


def _is_escaped(text: str, index: int) -> bool:
    backslashes = 0
    cursor = index - 1
    while cursor >= 0 and text[cursor] == "\\":
        backslashes += 1
        cursor -= 1
    return backslashes % 2 == 1


def _is_image_label(text: str, opening_bracket: int) -> bool:
    exclamation = opening_bracket - 1
    return (
        exclamation >= 0
        and text[exclamation] == "!"
        and not _is_escaped(text, exclamation)
    )


def _label_end(text: str, start: int) -> int | None:
    depth = 1
    cursor = start + 1
    while cursor < len(text):
        char = text[cursor]
        if char == "\n":
            return None
        if _is_escaped(text, cursor):
            cursor += 1
            continue
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return cursor
        cursor += 1
    return None


def _closing_parenthesis(text: str, start: int, depth: int = 1) -> int | None:
    cursor = start
    while cursor < len(text):
        char = text[cursor]
        if char == "\n":
            return None
        if char == "\\" and cursor + 1 < len(text):
            cursor += 2
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return cursor
        cursor += 1
    return None


def _inline_destination(text: str, opening_parenthesis: int) -> tuple[str, int] | None:
    cursor = opening_parenthesis + 1
    while cursor < len(text) and text[cursor] in " \t":
        cursor += 1
    if cursor >= len(text) or text[cursor] == "\n":
        return None

    if text[cursor] == "<":
        destination_start = cursor
        cursor += 1
        while cursor < len(text):
            if text[cursor] == "\n":
                return None
            if text[cursor] == ">" and not _is_escaped(text, cursor):
                destination = text[destination_start : cursor + 1]
                closing = _closing_parenthesis(text, cursor + 1)
                return (destination, closing + 1) if closing is not None else None
            cursor += 1
        return None

    destination_start = cursor
    depth = 1
    while cursor < len(text):
        char = text[cursor]
        if char == "\n":
            return None
        if char == "\\" and cursor + 1 < len(text):
            cursor += 2
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                destination = text[destination_start:cursor]
                return (destination, cursor + 1) if destination else None
        elif char in " \t" and depth == 1:
            destination = text[destination_start:cursor]
            closing = _closing_parenthesis(text, cursor, depth)
            return (
                (destination, closing + 1)
                if destination and closing is not None
                else None
            )
        cursor += 1
    return None


def _inline_links(text: str) -> list[tuple[int, int, str]]:
    links: list[tuple[int, int, str]] = []
    cursor = 0
    while cursor < len(text):
        if (
            text[cursor] != "["
            or _is_escaped(text, cursor)
            or _is_image_label(text, cursor)
        ):
            cursor += 1
            continue
        label_end = _label_end(text, cursor)
        if label_end is None or label_end + 1 >= len(text):
            cursor += 1
            continue
        if text[label_end + 1] != "(":
            cursor += 1
            continue
        parsed = _inline_destination(text, label_end + 1)
        if parsed is None:
            cursor += 1
            continue
        destination, end = parsed
        links.append((cursor, end, destination))
        cursor = end
    return links


def markdown_link_occurrences(
    text: str, *, include_code: bool = False
) -> list[tuple[int, str]]:
    """Extract active destinations with positions in the original source."""
    text = text if include_code else visible_markdown(text)
    definitions: dict[str, str] = {}
    occupied: list[tuple[int, int]] = []
    for match in REFERENCE_DEFINITION_RE.finditer(text):
        definitions.setdefault(
            normalized_reference_label(match.group("label")),
            match.group("destination"),
        )
        occupied.append(match.span())

    links: list[tuple[int, str]] = []
    for start, end, destination in _inline_links(text):
        links.append((start, destination))
        occupied.append((start, end))

    for match in REFERENCE_LINK_RE.finditer(text):
        occupied.append(match.span())
        second_opening = match.start("label") - 1
        if (
            _is_escaped(text, match.start())
            or _is_escaped(text, second_opening)
            or _is_image_label(text, match.start())
        ):
            continue
        label = match.group("label") or match.group("text")
        destination = definitions.get(normalized_reference_label(label))
        if destination is not None:
            links.append((match.start(), destination))

    def overlaps_occupied(start: int, end: int) -> bool:
        return any(
            start < occupied_end and end > occupied_start
            for occupied_start, occupied_end in occupied
        )

    for match in SHORTCUT_REFERENCE_RE.finditer(text):
        if (
            _is_escaped(text, match.start())
            or _is_image_label(text, match.start())
            or overlaps_occupied(*match.span())
        ):
            continue
        destination = definitions.get(normalized_reference_label(match.group("label")))
        if destination is not None:
            links.append((match.start(), destination))

    for match in HTML_LINK_RE.finditer(text):
        links.append(
            (
                match.start(),
                unescape(
                    next(
                        value
                        for value in match.groupdict().values()
                        if value is not None
                    )
                ),
            )
        )
    for match in WIKI_LINK_RE.finditer(text):
        if not overlaps_occupied(*match.span()):
            links.append((match.start(), match.group("destination")))

    return [
        (start, decoded_destination(destination))
        for start, destination in sorted(links)
    ]


def markdown_link_destinations(text: str, *, include_code: bool = False) -> list[str]:
    """Extract active inline and reference-style Markdown link destinations."""
    return [
        destination
        for _start, destination in markdown_link_occurrences(
            text, include_code=include_code
        )
    ]


def local_markdown_link_paths(text: str) -> list[str]:
    """Return strict decoded local paths in CommonMark processing order."""

    return [path for path, _fragment in local_markdown_links(text) if path]


def local_markdown_links(text: str) -> list[tuple[str, str]]:
    """Return strict local path and decoded anchor pairs."""
    return [
        (path, fragment)
        for _start, path, fragment in local_markdown_link_occurrences(text)
    ]


def local_markdown_link_occurrences(text: str) -> list[tuple[int, str, str]]:
    """Return local path and anchor pairs with source positions."""
    paths: list[tuple[int, str, str]] = []
    for start, destination in markdown_link_occurrences(text):
        if destination.startswith("<") and destination.endswith(">"):
            destination = destination[1:-1]
        if destination.casefold().startswith(EXTERNAL_DESTINATION_PREFIXES):
            continue

        path, separator, fragment = destination.partition("#")
        path = path.split("?", 1)[0]
        try:
            decoded = unquote_to_bytes(path).decode("utf-8", errors="strict")
            decoded_fragment = (
                unquote_to_bytes(fragment).decode("utf-8", errors="strict")
                if separator
                else ""
            )
        except UnicodeDecodeError as error:
            raise ValueError(
                "link path contains invalid percent-encoded UTF-8"
            ) from error
        if any(
            ord(character) < 0x20 or ord(character) == 0x7F
            for character in decoded + decoded_fragment
        ):
            raise ValueError("link path contains a percent-encoded control character")
        paths.append((start, decoded, decoded_fragment))
    return paths
