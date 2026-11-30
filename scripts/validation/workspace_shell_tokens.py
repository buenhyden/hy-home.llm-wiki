#!/usr/bin/env python3
"""Parse shell and text lines into the workspace path tokens the validator checks."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import io
import json
import re
import sys
import tokenize

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/validation"))

from workspace_constants import (  # noqa: E402
    GENERIC_BOUNDARIES,
    OWNERLESS_WORKSPACE_TOKENS,
    PATH_LITERAL_QUOTES,
    REGISTERED_DIAGNOSTICS,
    REGISTERED_SUPPORT,
    SHELL_SUFFIXES,
    UNQUOTED_PATH_DELIMITERS,
    UNQUOTED_TRAILING_PUNCTUATION,
    WORKSPACE_PREFIX,
    WORKSPACE_START_RE,
    WORKSPACE_TOKEN_RE,
)

_ROOT_WORKSPACE_IGNORE_FILES = frozenset({".gitignore", ".graphifyignore"})


@dataclass(frozen=True, slots=True)
class WorkspaceTokenOccurrence:
    """One governed token value anchored to its exact prefix span."""

    value: str
    start: int
    end: int


def display_workspace_path(workspace_root: Path, path: Path) -> str:
    try:
        relative = path.relative_to(workspace_root)
    except ValueError:
        return WORKSPACE_PREFIX
    return (
        WORKSPACE_PREFIX
        if not relative.parts
        else f"{WORKSPACE_PREFIX}/{relative.as_posix()}"
    )


def is_escaped(text: str, index: int) -> bool:
    backslashes = 0
    index -= 1
    while index >= 0 and text[index] == "\\":
        backslashes += 1
        index -= 1
    return backslashes % 2 == 1


def closing_quote_index(text: str, start: int, quote: str) -> int:
    for index in range(start, len(text)):
        if text[index] == quote and not is_escaped(text, index):
            return index
    return len(text)


def enclosing_quote_at(text: str, index: int) -> tuple[str, int] | None:
    active: str | None = None
    opener = -1
    for position, character in enumerate(text[:index]):
        if character not in PATH_LITERAL_QUOTES or is_escaped(text, position):
            continue
        if active is None:
            active = character
            opener = position
        elif active == character:
            active = None
            opener = -1
    if active is None:
        return None
    return active, opener


def complete_word_at(text: str, index: int) -> str:
    """Reconstruct a shell/YAML word across adjacent quoted segments."""

    word_start = 0
    active_quote: str | None = None
    for position, character in enumerate(text[:index]):
        if character in PATH_LITERAL_QUOTES and not is_escaped(text, position):
            if active_quote is None:
                active_quote = character
            elif active_quote == character:
                active_quote = None
            continue
        if active_quote is None and (character.isspace() or character in "=;|&()<>"):
            word_start = position + 1

    word_end = len(text)
    for position in range(index, len(text)):
        character = text[position]
        if character in PATH_LITERAL_QUOTES and not is_escaped(text, position):
            if active_quote is None:
                active_quote = character
            elif active_quote == character:
                active_quote = None
            continue
        if active_quote is None and (character.isspace() or character in ";|&()<>"):
            word_end = position
            break

    raw_word = text[word_start:word_end]
    reconstructed: list[str] = []
    quoted: list[bool] = []
    active_quote = None
    for position, character in enumerate(raw_word):
        if character in PATH_LITERAL_QUOTES and not is_escaped(raw_word, position):
            if active_quote is None:
                active_quote = character
            elif active_quote == character:
                active_quote = None
            continue
        reconstructed.append(character)
        quoted.append(active_quote is not None)
    while (
        reconstructed
        and reconstructed[-1] in UNQUOTED_TRAILING_PUNCTUATION
        and not quoted[-1]
        and not "".join(reconstructed).endswith(("/.", "/.."))
    ):
        reconstructed.pop()
        quoted.pop()
    return "".join(reconstructed)


def extract_workspace_tokens(
    line: str,
    *,
    complete_quoted_literals: bool = False,
    allowed_quoted_prefixes: tuple[str, ...] = (),
) -> list[WorkspaceTokenOccurrence]:
    """Extract complete governed path literals without truncating suffixes."""

    tokens: list[WorkspaceTokenOccurrence] = []
    for start_match in WORKSPACE_START_RE.finditer(line):
        start = start_match.start()

        def occurrence(value: str) -> WorkspaceTokenOccurrence:
            return WorkspaceTokenOccurrence(value, start, start_match.end())

        if complete_quoted_literals:
            enclosing = enclosing_quote_at(line, start)
            if enclosing is not None:
                quote, opener = enclosing
                end = closing_quote_index(line, start, quote)
                literal_prefix = line[opener + 1 : start]
                root_variable_prefix = re.fullmatch(
                    r"\$(?:\{[A-Za-z_][A-Za-z0-9_]*\}|[A-Za-z_][A-Za-z0-9_]*)/",
                    literal_prefix,
                )
                if (
                    root_variable_prefix is not None
                    and line[start:end] == WORKSPACE_PREFIX
                ):
                    tokens.append(occurrence(literal_prefix + WORKSPACE_PREFIX))
                    continue
            word = complete_word_at(line, start)
            literal_prefix, separator, literal_suffix = word.partition(WORKSPACE_PREFIX)
            if not separator:
                continue
            token = WORKSPACE_PREFIX + literal_suffix
            if literal_prefix in {"", "./", *allowed_quoted_prefixes}:
                tokens.append(
                    occurrence(
                        f"{WORKSPACE_PREFIX}/**" if literal_prefix == "#" else token
                    )
                )
            else:
                tokens.append(occurrence(literal_prefix + token))
            continue
        quote = None
        enclosing = enclosing_quote_at(line, start)
        if enclosing is not None:
            candidate, opener = enclosing
            outside_prefix = line[:opener].rstrip()
            literal_prefix = line[opener + 1 : start]
            if complete_quoted_literals or (
                (
                    (candidate == "`" and not literal_prefix)
                    or outside_prefix.endswith(("=", ":"))
                )
                and not any(character.isspace() for character in literal_prefix)
            ):
                quote = candidate
        if quote is not None:
            end = closing_quote_index(line, start, quote)
            token = line[start:end]
            literal_prefix = line[opener + 1 : start]
            if literal_prefix in {"", "./", *allowed_quoted_prefixes}:
                tokens.append(
                    occurrence(
                        f"{WORKSPACE_PREFIX}/**" if literal_prefix == "#" else token
                    )
                )
            else:
                tokens.append(occurrence(literal_prefix + token))
            continue

        token_match = WORKSPACE_TOKEN_RE.match(line, start)
        end = token_match.end() if token_match is not None else start_match.end()
        while end < len(line) and line[end] not in UNQUOTED_PATH_DELIMITERS:
            if (
                line[end] == "\\"
                and end + 1 < len(line)
                and line[end + 1] in PATH_LITERAL_QUOTES
            ):
                break
            end += 1
        tokens.append(occurrence(line[start:end].rstrip(UNQUOTED_TRAILING_PUNCTUATION)))
    return tokens


def shell_quote_state_after(line: str, initial: str | None = None) -> str | None:
    """Return the shell quote state after one physical source line."""

    active = initial
    position = 0
    while position < len(line):
        character = line[position]
        if active == "'":
            if character == "'":
                active = None
            position += 1
            continue
        if character == "\\":
            position += 2
            continue
        if active is None and character in {'"', "'", "`"}:
            active = character
        elif active == character:
            active = None
        position += 1
    return active


def has_odd_trailing_backslash(line: str) -> bool:
    return (len(line) - len(line.rstrip("\\"))) % 2 == 1


def shell_logical_lines(
    lines: list[str], skipped_line_numbers: set[int]
) -> list[tuple[int, str]]:
    """Join Bash backslash-newline words without broadening line exceptions."""

    logical_lines: list[tuple[int, str]] = []
    index = 0
    while index < len(lines):
        line_number = index + 1
        if line_number in skipped_line_numbers:
            index += 1
            continue
        start_line = line_number
        logical = lines[index]
        quote_state: str | None = None
        current = lines[index]
        while True:
            trailing_continuation = has_odd_trailing_backslash(current)
            quote_state = shell_quote_state_after(current, quote_state)
            if not trailing_continuation and quote_state is None:
                break
            next_index = index + 1
            if next_index >= len(lines) or next_index + 1 in skipped_line_numbers:
                break
            next_line = lines[next_index]
            if trailing_continuation and quote_state != "'":
                logical = logical[:-1] + next_line
            else:
                logical = logical + "\n" + next_line
            index = next_index
            current = next_line
        logical_lines.append((start_line, logical))
        index += 1
    return logical_lines


def normalize_token(token: str) -> str:
    return token


def safe_workspace_parts(token: str) -> tuple[str, ...] | None:
    normalized = normalize_token(token).rstrip("/")
    parts = tuple(normalized.split("/"))
    if not parts or any(part in {"", ".", ".."} for part in parts):
        return None
    return parts


def registered_token(token: str) -> bool:
    token = normalize_token(token)
    if token in OWNERLESS_WORKSPACE_TOKENS:
        return True
    parts = safe_workspace_parts(token)
    if parts is None:
        return False
    if len(parts) < 3 or parts[0] != WORKSPACE_PREFIX:
        return False
    if parts[1] == "repo-support":
        return parts[2] in REGISTERED_SUPPORT
    if parts[1] == "diagnostics":
        return parts[2] in REGISTERED_DIAGNOSTICS
    return False


def token_matches_allowed_prefix(token: str, prefixes: tuple[str, ...]) -> bool:
    token_parts = safe_workspace_parts(token)
    if token_parts is None:
        return False
    for prefix in prefixes:
        prefix_parts = safe_workspace_parts(prefix)
        if prefix_parts is None:
            continue
        if token_parts[: len(prefix_parts)] == prefix_parts:
            return True
    return False


def _shell_code_before_comment(line: str) -> str:
    """Return source before the first unquoted shell comment marker."""

    quote = ""
    escaped = False
    for index, character in enumerate(line):
        if escaped:
            escaped = False
            continue
        if character == "\\" and quote != "'":
            escaped = True
            continue
        if quote:
            if character == quote:
                quote = ""
            continue
        if character in {"'", '"', "`"}:
            quote = character
        elif character == "#":
            return line[:index]
    return line


def _unquoted_shell_mask(line: str) -> str:
    """Preserve shell syntax positions while blanking quotes and comments."""

    masked = list(line)
    quote = ""
    escaped = False
    for index, character in enumerate(line):
        if escaped:
            masked[index] = " "
            escaped = False
            continue
        if character == "\\" and quote != "'":
            masked[index] = " "
            escaped = True
            continue
        if quote:
            masked[index] = " "
            if character == quote:
                quote = ""
            continue
        if character in {"'", '"', "`"}:
            masked[index] = " "
            quote = character
        elif character == "#":
            masked[index:] = " " * (len(line) - index)
            break
    return "".join(masked)


def _case_pattern_workspace_spans(segment: str, offset: int) -> set[tuple[int, int]]:
    spans: set[tuple[int, int]] = set()
    pattern = re.compile(
        rf"(?:^|\|)\s*(?P<workspace>{re.escape(WORKSPACE_PREFIX)})\s*(?=\||$)"
    )
    for match in pattern.finditer(segment):
        spans.add(
            (
                offset + match.start("workspace"),
                offset + match.end("workspace"),
            )
        )
    return spans


def shell_case_pattern_workspace_spans(
    lines: list[tuple[int, str]],
) -> set[tuple[int, int, int]]:
    """Locate case patterns only before the first conservative heredoc boundary.

    The original source is inspected before quote/comment masking. A ``<<``
    lookalike inside a quote, comment, command substitution, or arithmetic
    expression therefore closes structural case allowances through EOF. This
    deliberate false rejection keeps the boundary monotonic and fail closed.
    """

    allowed: set[tuple[int, int, int]] = set()
    heredoc_boundary = re.compile(r"(?<!<)<<-?(?!<)")
    in_case = False
    awaiting_pattern = False
    for line_number, line in lines:
        boundary = heredoc_boundary.search(line)
        source = line[: boundary.start()] if boundary is not None else line
        masked = _unquoted_shell_mask(source)
        position = 0
        while position < len(masked):
            if not in_case:
                case_match = re.search(r"(?:^|[;&|({])\s*case\b", masked[position:])
                if case_match is None:
                    break
                case_start = position + case_match.end()
                in_match = re.search(r"\bin\b", masked[case_start:])
                if in_match is None:
                    break
                position = case_start + in_match.end()
                in_case = True
                awaiting_pattern = True
                continue

            if awaiting_pattern:
                esac_match = re.search(r"\besac\b", masked[position:])
                close = masked.find(")", position)
                if esac_match is not None and (
                    close < 0 or position + esac_match.start() < close
                ):
                    position += esac_match.end()
                    in_case = False
                    awaiting_pattern = False
                    continue
                if close < 0:
                    segment = masked[position:]
                    spans = _case_pattern_workspace_spans(segment, position)
                    allowed.update((line_number, start, end) for start, end in spans)
                    break
                segment = masked[position:close]
                spans = _case_pattern_workspace_spans(segment, position)
                allowed.update((line_number, start, end) for start, end in spans)
                position = close + 1
                awaiting_pattern = False
                continue

            terminator = re.search(r";;&|;;|;&|\besac\b", masked[position:])
            if terminator is None:
                break
            position += terminator.end()
            if terminator.group() == "esac":
                in_case = False
            else:
                awaiting_pattern = True
        if boundary is not None:
            break
    return allowed


def structural_shell_workspace_token(
    relative: str,
    line: str,
    occurrence: WorkspaceTokenOccurrence,
    *,
    case_pattern_spans: set[tuple[int, int]] | frozenset[tuple[int, int]] = frozenset(),
) -> bool:
    """Recognize exact shell or ignore syntax that names only the workspace root."""

    token = occurrence.value
    if (
        token == f"{WORKSPACE_PREFIX}/"
        and relative in _ROOT_WORKSPACE_IGNORE_FILES
        and line == token
    ):
        return True

    if Path(relative).suffix.lower() not in SHELL_SUFFIXES:
        return False
    code = _shell_code_before_comment(line)
    root_variable = r"\$(?:\{[A-Za-z_][A-Za-z0-9_]*\}|[A-Za-z_][A-Za-z0-9_]*)"
    find_prune = re.compile(
        rf'(?<!\S)-path "(?P<token>{root_variable}/'
        rf'(?P<workspace>{WORKSPACE_PREFIX}))" '
        r"-prune -o(?=\s|$)"
    )
    if any(
        (
            match.group("token") == token
            or (token.count(WORKSPACE_PREFIX) == 1 and match.group("token") in token)
        )
        and (match.start("workspace"), match.end("workspace"))
        == (occurrence.start, occurrence.end)
        for match in find_prune.finditer(code)
    ):
        return True
    exclude_dir = re.compile(
        rf'(?<!\S)--exclude-dir="(?P<workspace>{WORKSPACE_PREFIX})"(?=\s|$)'
    )
    if token == WORKSPACE_PREFIX and any(
        (match.start("workspace"), match.end("workspace"))
        == (occurrence.start, occurrence.end)
        for match in exclude_dir.finditer(code)
    ):
        return True
    return (
        token == WORKSPACE_PREFIX
        and (
            occurrence.start,
            occurrence.end,
        )
        in case_pattern_spans
    )


def effective_marker_text(relative: str, text: str) -> str:
    suffix = Path(relative).suffix.lower()
    if suffix == ".py":
        try:
            tokens = tokenize.generate_tokens(io.StringIO(text).readline)
            return tokenize.untokenize(
                token for token in tokens if token.type != tokenize.COMMENT
            )
        except (IndentationError, tokenize.TokenError):
            return ""
    if suffix not in {".sh", ".yaml", ".yml"}:
        return text

    def strip_unquoted_comment(line: str) -> str:
        quote = ""
        escaped = False
        for index, character in enumerate(line):
            if escaped:
                escaped = False
                continue
            if character == "\\" and quote != "'":
                escaped = True
                continue
            if quote:
                if character == quote:
                    quote = ""
                continue
            if character in {"'", '"'}:
                quote = character
            elif character == "#":
                return line[:index]
        return line

    return "\n".join(strip_unquoted_comment(line) for line in text.splitlines())


def _load_json_without_duplicate_keys(path: Path) -> object:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate key: {key}")
            result[key] = value
        return result

    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=reject_duplicates,
    )
