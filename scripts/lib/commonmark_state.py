#!/usr/bin/env python3
"""Grammar constants and parser state records shared by the CommonMark phases."""

from __future__ import annotations

import re
from dataclasses import dataclass


COMMONMARK_RAW_TEXT_TAGS = ("pre", "script", "style", "textarea")
ADDITIONAL_CODE_TAGS = ("code",)
RAW_SEMANTIC_HTML_TAGS = (*COMMONMARK_RAW_TEXT_TAGS, *ADDITIONAL_CODE_TAGS)
RAW_SEMANTIC_HTML_OPEN_RE = re.compile(
    rf"<(?P<tag>{'|'.join(RAW_SEMANTIC_HTML_TAGS)})(?=[ \t\n\f\r/>])",
    re.IGNORECASE,
)
LIST_MARKER_RE = re.compile(r"(?:[-+*]|[0-9]{1,9}[.)])(?P<space>[ \t]+|$)")
FENCE_OPEN_RE = re.compile(r"(?P<fence>`{3,}|~{3,})(?P<info>.*)")
COMMONMARK_HTML_BLOCK_TAGS = (
    "address",
    "article",
    "aside",
    "base",
    "basefont",
    "blockquote",
    "body",
    "caption",
    "center",
    "col",
    "colgroup",
    "dd",
    "details",
    "dialog",
    "dir",
    "div",
    "dl",
    "dt",
    "fieldset",
    "figcaption",
    "figure",
    "footer",
    "form",
    "frame",
    "frameset",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "head",
    "header",
    "hr",
    "html",
    "iframe",
    "legend",
    "li",
    "link",
    "main",
    "menu",
    "menuitem",
    "nav",
    "noframes",
    "ol",
    "optgroup",
    "option",
    "p",
    "param",
    "search",
    "section",
    "summary",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "title",
    "tr",
    "track",
    "ul",
    "xmp",
)
HTML_TYPE1_START_RE = re.compile(
    r"^<(?:pre|script|style|textarea)(?=[ \t>]|$)", re.IGNORECASE
)
HTML_TYPE1_END_RE = re.compile(r"</(?:pre|script|style|textarea)>", re.IGNORECASE)
HTML_TYPE6_START_RE = re.compile(
    rf"^</?(?:{'|'.join(COMMONMARK_HTML_BLOCK_TAGS)})(?=[ \t]|/?>|$)",
    re.IGNORECASE,
)
HTML_TAG_NAME_PATTERN = r"[A-Za-z][A-Za-z0-9-]*"
HTML_ATTRIBUTE_NAME_PATTERN = r"[A-Za-z_:][A-Za-z0-9_.:-]*"
HTML_ATTRIBUTE_VALUE_PATTERN = r"""(?:[^ \t\n"'=<>`]+|'[^']*'|"[^"]*")"""
HTML_ATTRIBUTE_PATTERN = (
    rf"[ \t]+{HTML_ATTRIBUTE_NAME_PATTERN}"
    rf"(?:[ \t]*=[ \t]*{HTML_ATTRIBUTE_VALUE_PATTERN})?"
)
HTML_TYPE7_OPEN_RE = re.compile(
    rf"<(?P<tag>{HTML_TAG_NAME_PATTERN})(?:{HTML_ATTRIBUTE_PATTERN})*[ \t]*/?>[ \t]*$"
)
HTML_TYPE7_CLOSE_RE = re.compile(rf"</{HTML_TAG_NAME_PATTERN}[ \t]*>[ \t]*$")
HTML_BLOCK_END_MARKERS: dict[int, str | re.Pattern[str] | None] = {
    1: HTML_TYPE1_END_RE,
    2: "-->",
    3: "?>",
    4: ">",
    5: "]]>",
    6: None,
    7: None,
}

# ECMAScript String.prototype.trim and RegExp ``\s`` use this exact set in
# the commonmark.js 0.31.2 reference implementation.  Python ``str.strip``
# is broader (for example, it also removes U+0085 and U+001C..U+001F).
ECMASCRIPT_WHITESPACE = (
    "\u0009\u000b\u000c\u0020\u00a0\u1680"
    "\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff\u000a\u000d"
)
ECMASCRIPT_WHITESPACE_SET = frozenset(ECMASCRIPT_WHITESPACE)
INLINE_HTML_SPACE_PATTERN = f"[{re.escape(ECMASCRIPT_WHITESPACE)}]"
INLINE_HTML_UNQUOTED_VALUE_PATTERN = r"""[^"'=<>`\x00-\x20]+"""
INLINE_HTML_ATTRIBUTE_VALUE_PATTERN = (
    rf"""(?:{INLINE_HTML_UNQUOTED_VALUE_PATTERN}|'[^']*'|"[^"]*")"""
)
INLINE_HTML_ATTRIBUTE_PATTERN = (
    rf"(?:{INLINE_HTML_SPACE_PATTERN}+{HTML_ATTRIBUTE_NAME_PATTERN}"
    rf"(?:{INLINE_HTML_SPACE_PATTERN}*={INLINE_HTML_SPACE_PATTERN}*"
    rf"{INLINE_HTML_ATTRIBUTE_VALUE_PATTERN})?)"
)
INLINE_HTML_OPEN_TAG_PATTERN = (
    rf"<{HTML_TAG_NAME_PATTERN}(?:{INLINE_HTML_ATTRIBUTE_PATTERN})*"
    rf"{INLINE_HTML_SPACE_PATTERN}*/?>"
)
INLINE_HTML_CLOSE_TAG_PATTERN = (
    rf"</{HTML_TAG_NAME_PATTERN}{INLINE_HTML_SPACE_PATTERN}*>"
)
INLINE_HTML_TAG_RE = re.compile(
    rf"(?:{INLINE_HTML_OPEN_TAG_PATTERN}|{INLINE_HTML_CLOSE_TAG_PATTERN})"
)

# commonmark.js 0.31.2 normalizes reference labels with the host runtime's
# `toLowerCase().toUpperCase()`.  Node v24.16.0 has 55 lowercase mappings that
# Python 3.12.3's Unicode tables do not yet know.  The two ranges plus eight
# singletons are the exhaustive HtmlRenderer-verified delta for that runtime;
# production remains deterministic and does not call Node or an external
# oracle.
COMMONMARK_JS_0_31_2_CASE_COMPAT = {
    0x019B: 0xA7DC,
    0x0264: 0xA7CB,
    0x1C8A: 0x1C89,
    0xA7CD: 0xA7CC,
    0xA7CF: 0xA7CE,
    0xA7D3: 0xA7D2,
    0xA7D5: 0xA7D4,
    0xA7DB: 0xA7DA,
    **{codepoint: codepoint - 0x20 for codepoint in range(0x10D70, 0x10D86)},
    **{codepoint: codepoint - 0x1B for codepoint in range(0x16EBB, 0x16ED4)},
}

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$", re.MULTILINE)
ATX_HEADING_START_RE = re.compile(r"^#{1,6}(?:[ \t]+|$)")
SETEXT_HEADING_UNDERLINE_RE = re.compile(r"^(?:=+|-+)[ \t]*$")
THEMATIC_BREAK_RE = re.compile(
    r"^(?:(?:\*[ \t]*){3,}|(?:_[ \t]*){3,}|(?:-[ \t]*){3,})$"
)

ContainerKey = tuple[tuple[int, ...], tuple[int, ...]]


@dataclass(frozen=True)
class _ListContainer:
    content_indent: int
    identity: int


@dataclass(frozen=True)
class _ListItemLayout:
    content_indent: int
    content_index: int
    first_content_is_code: bool
    ordered_start: int | None
    empty: bool


@dataclass(frozen=True)
class _ContainerLine:
    content: str
    key: ContainerKey
    blank: bool
    indented_code: bool
    lazy_continuation: bool


@dataclass(frozen=True)
class _FenceState:
    key: ContainerKey
    character: str
    width: int


@dataclass(frozen=True)
class _HtmlBlockState:
    key: ContainerKey
    block_type: int


@dataclass(frozen=True)
class _ReferenceDefinitionState:
    key: ContainerKey
    phase: str
    definition_index: int
    opener: str | None = None
    buffer: tuple[tuple[int, str], ...] = ()
    label: str = ""
    destination: str = ""


@dataclass(frozen=True)
class _BlockProjection:
    text: str
    definitions: tuple[tuple[str, str], ...]
    inline_segments: tuple[_CommonMarkInlineSegment, ...]
    reference_lines: tuple[int, ...] = ()


@dataclass
class _BlockInlineLine:
    text: str
    original: str
    line_number: int
    key: ContainerKey
    kind: str
    enabled: bool = True


@dataclass(frozen=True)
class _ReferenceDestination:
    destination_end: int
    semantic_end: int
    title_phase: str
    opener: str | None = None


@dataclass(frozen=True)
class _CommonMarkInlineSegment:
    text: str
    first_line: int
    last_line: int
    source_offsets: tuple[int | None, ...]
    projected_offsets: tuple[int | None, ...]


@dataclass(frozen=True)
class _InlineProtectedSpan:
    start: int
    end: int


@dataclass(frozen=True)
class _InlineContextIndex:
    code_spans: tuple[tuple[int, int, str], ...]
    protected_spans: tuple[_InlineProtectedSpan, ...]
    targets: tuple[str, ...]


@dataclass
class _InlineBracketFrame:
    start: int
    is_image: bool
    target_checkpoint: int
    code_checkpoint: int
    nested_link: bool = False
    nested_bracket: bool = False


@dataclass(frozen=True)
class _InlineTerminatorIndex:
    greater_than: tuple[int, ...]
    processing_instruction: tuple[int, ...]
    comment: tuple[int, ...]
    cdata: tuple[int, ...]


REFERENCE_PENDING_LABEL = "pending-label"
REFERENCE_DESTINATION = "destination"
REFERENCE_FOLLOWING_TITLE = "following-title"
REFERENCE_MULTILINE_TITLE = "multiline-title"
REFERENCE_AFTER_DEFINITION = "after-definition"
REFERENCE_NONSEMANTIC_LINE = ")"
