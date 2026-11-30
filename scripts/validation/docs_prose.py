#!/usr/bin/env python3
"""Validate document language, table shape, and wording hygiene."""

from __future__ import annotations

from pathlib import Path
from pathlib import PurePosixPath
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from docs_scan import (  # noqa: E402
    DOCUMENT_CONTRACT_REGISTRY,
    ROOT,
    split_markdown_row,
    vendored_readmes,
)
from document_contracts import (  # noqa: E402
    _posix_glob_match,
    load_registry,
)

LOCALIZED_OVERVIEW_PATTERN = re.compile(
    r"^##\s+" + "Overview" + r"\s+\(" + "KR" + r"\)\s*$",
    re.MULTILINE,
)


STAGE00_METADATA_EXEMPTION_MARKER = (
    "Common governance documents are not project stage documents"
)


STAGE00_FRONTMATTER_LIKE = re.compile(
    r"(?m)^---\n(?=[\s\S]{0,300}(?:title|version|owner|layer|stage|status|updated):)"
)


def strip_fenced_code(text: str) -> str:
    visible: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if re.match(r"^[ \t]*```", line):
            in_fence = not in_fence
            continue
        if not in_fence:
            visible.append(line)
    return "\n".join(visible)


def is_markdown_table_separator(line: str) -> bool:
    if not line.strip().startswith("|"):
        return False
    cells = split_markdown_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells)


def validate_policy_markdown_tables() -> list[str]:
    errors: list[str] = []
    paths = [ROOT / ".agents/governance/documentation-protocol.md"]
    for path in paths:
        if not path.exists():
            continue
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        index = 0
        while index < len(lines) - 1:
            header = lines[index]
            separator = lines[index + 1]
            if not header.strip().startswith("|") or not is_markdown_table_separator(
                separator
            ):
                index += 1
                continue

            expected_columns = len(split_markdown_row(header))
            separator_columns = len(split_markdown_row(separator))
            rel = path.relative_to(ROOT)
            if separator_columns != expected_columns:
                errors.append(
                    f"{rel}:{index + 2}: Markdown table separator has "
                    f"{separator_columns} columns; expected {expected_columns}"
                )

            row_index = index + 2
            while row_index < len(lines) and lines[row_index].strip().startswith("|"):
                actual_columns = len(split_markdown_row(lines[row_index]))
                if actual_columns != expected_columns:
                    errors.append(
                        f"{rel}:{row_index + 1}: Markdown table row has "
                        f"{actual_columns} columns; expected {expected_columns}"
                    )
                row_index += 1
            index = row_index
    return errors


def validate_stage00_metadata_policy() -> list[str]:
    errors: list[str] = []
    protocol = ROOT / ".agents/governance/documentation-protocol.md"
    protocol_text = protocol.read_text(encoding="utf-8", errors="ignore")
    if STAGE00_METADATA_EXEMPTION_MARKER not in protocol_text:
        errors.append(
            f"{protocol.relative_to(ROOT)}: missing Stage 00 metadata exemption marker"
        )

    stage00 = ROOT / ".agents"
    for path in sorted(stage00.rglob("*.md")):
        if path.name == "README.md":
            continue
        text = strip_fenced_code(path.read_text(encoding="utf-8", errors="ignore"))
        match = STAGE00_FRONTMATTER_LIKE.search(text)
        if match and match.start() != 0:
            errors.append(
                f"{path.relative_to(ROOT)}: YAML frontmatter block must start at line 1 "
                "or be removed under the Stage 00 exemption policy"
            )

    return errors


ARCHIVE_PAYLOAD = re.compile(r"^docs/98\.archive/[^/]+/")
KOREAN_FIRST_PROSE_MIN_WORDS = 6
UNCHECKED_KOREAN_FIRST_SECTIONS = re.compile(
    r"^## (?:Documents|Retention Envelopes|Retention Assessments)\n.*?(?=^## |\Z)",
    re.M | re.S,
)


def profile_language(profile) -> str:
    """Return the Registry's prose policy, with a frozen-profile fallback."""

    if profile.prose_language is not None:
        return profile.prose_language
    if profile.exception_class == "native-format":
        return "native"

    live_targets = [
        target
        for target in profile.targets
        if not target.startswith("docs/98.archive/")
    ]
    if profile.readme.get("index") or any(
        target.startswith("docs/05.operations/") or target.endswith("README.md")
        for target in live_targets
    ):
        return "ko-first"
    return "owner-defined"


def template_languages(registry) -> tuple[dict[str, str], list[str]]:
    """Map each form to the one language every profile that uses it writes."""

    languages: dict[str, set[str]] = {}
    for profile in registry.profiles:
        languages.setdefault(profile.template, set()).add(profile_language(profile))
    errors = [
        f"{template}: one form serves profiles of different languages"
        for template, found in sorted(languages.items())
        if len(found) > 1
    ]
    return {template: min(found) for template, found in languages.items()}, errors


def _registry():
    registry, diagnostics = load_registry(DOCUMENT_CONTRACT_REGISTRY, repo_root=ROOT)
    return None if diagnostics else registry


def korean_first_paths(tracked_paths: frozenset[str], root: Path = ROOT) -> list[str]:
    """Return every tracked Korean-first Markdown document outside frozen payloads.

    A vendored README is third-party content kept as received and is skipped.
    """

    registry = _registry()
    korean_targets = [
        target
        for profile in (registry.profiles if registry else ())
        if profile_language(profile) == "ko-first"
        for target in profile.targets
    ]
    selected = frozenset(
        path
        for path in tracked_paths
        if path.endswith(".md")
        and not ARCHIVE_PAYLOAD.match(path)
        and any(_posix_glob_match(target, path) for target in korean_targets)
    )
    return sorted(selected - vendored_readmes(root, selected, korean_targets))


def korean_first_prose_issues(rel_path: str, text: str) -> list[str]:
    """Report English-only prose in a Korean-first document.

    A paragraph, a list item, or a table cell of six or more Latin words with no
    Hangul is English prose. Code, links, tokens, and the index and ledger
    tables are not prose. A short English fragment passes; review owns it.
    """

    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"^ {0,3}(```|~~~).*?^ {0,3}\1[^\n]*$", "", text, flags=re.M | re.S)
    text = UNCHECKED_KOREAN_FIRST_SECTIONS.sub("", text)
    units: list[str] = []
    for block in re.split(r"\n\s*\n", text):
        # A code span closes inside its paragraph; a stray backtick hides nothing.
        block = re.sub(r"`[^`]*`", "", block)
        block = re.sub(r"\]\([^)]*\)|\{\{[A-Z0-9_]+\}\}", "]", block)
        current: int | None = None
        for line in block.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                current = None
            elif stripped.startswith("|"):
                units.extend(split_markdown_row(stripped))
                current = None
            elif current is None or re.match(r"(?:[-*+]|\d+[.)])\s", stripped):
                current = len(units)
                units.append(stripped)
            else:
                units[current] += " " + stripped
    issues = []
    for unit in units:
        if re.search("[가-힣]", unit):
            continue
        if len(re.findall(r"[A-Za-z]{2,}", unit)) >= KOREAN_FIRST_PROSE_MIN_WORDS:
            issues.append(
                f"{rel_path}: DOC_KOREAN_FIRST_PROSE English-only prose in a "
                f"Korean-first document: {unit[:80]}"
            )
    return issues


def validate_korean_first_prose() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=False, capture_output=True
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        return [f"Korean-first prose check needs git ls-files: {detail}"]
    tracked = frozenset(
        path for path in result.stdout.decode("utf-8").split("\0") if path
    )
    try:
        documents = korean_first_paths(tracked)
    except RuntimeError as exc:
        return [str(exc)]
    issues: list[str] = []
    for rel_path in documents:
        path = ROOT / rel_path
        if path.is_file():
            issues.extend(
                korean_first_prose_issues(
                    rel_path, path.read_text(encoding="utf-8", errors="ignore")
                )
            )
    return issues


def validate_form_languages(registry=None) -> list[str]:
    """Report a form that serves profiles of two languages."""

    registry = registry if registry is not None else _registry()
    if registry is None:
        return ["form language check requires a valid Registry"]
    return template_languages(registry)[1]


def is_active_overview_heading_scan_path(rel: str) -> bool:
    """Select active Markdown while preserving protected Archive history."""

    return PurePosixPath(rel).suffix.lower() == ".md" and not rel.startswith(
        "docs/98.archive/"
    )


def validate_overview_heading_language_suffixes() -> list[str]:
    errors: list[str] = []
    try:
        tracked = subprocess.run(
            ["git", "ls-files"],
            cwd=ROOT,
            check=True,
            text=True,
            capture_output=True,
        ).stdout.splitlines()
    except subprocess.CalledProcessError as exc:
        return [f"git ls-files failed while checking overview headings: {exc}"]

    for rel in tracked:
        path = ROOT / rel
        if not is_active_overview_heading_scan_path(rel) or not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        match = LOCALIZED_OVERVIEW_PATTERN.search(text)
        if match:
            line_number = text[: match.start()].count("\n") + 1
            errors.append(
                f"{rel}:{line_number}: overview headings must not include "
                "language suffixes"
            )
    return errors
