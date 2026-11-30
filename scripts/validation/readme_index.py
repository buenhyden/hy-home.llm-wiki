#!/usr/bin/env python3
"""Select and render the direct-member rows of a README Documents table.

The index generator, the history reset, and the index check all read this
module, so a row is chosen and an empty table is written one way everywhere.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import PurePosixPath

DOCUMENTS_HEADER = (
    "| Path | Purpose |",
    "| --- | --- |",
)
# One sentence that stays true on every surface: it says nothing about a
# branch, a reset, or what used to be here.
EMPTY_DOCUMENTS_ROW = "| None | No direct child documents are indexed. |"
# Every suffix a registered Stage 99 form uses.
INDEXED_SUFFIXES = frozenset(
    {".md", ".yaml", ".yml", ".graphql", ".proto", ".json", ".toml"}
)


def direct_members(relative_dir: str, paths: Iterable[str]) -> list[str]:
    """Return the direct members of a directory: `name/` for a child directory."""

    root = PurePosixPath(relative_dir)
    members: set[str] = set()
    for path in paths:
        try:
            relative = (
                PurePosixPath(path)
                if root == PurePosixPath(".")
                else PurePosixPath(path).relative_to(root)
            )
        except ValueError:
            continue
        if not relative.parts or relative.parts[0].startswith("."):
            continue
        if len(relative.parts) > 1:
            members.add(f"{relative.parts[0]}/")
        elif (
            relative.name != "README.md" and relative.suffix.lower() in INDEXED_SUFFIXES
        ):
            members.add(relative.name)
    return sorted(members, key=lambda member: member.rstrip("/"))


def member_row(member: str, purpose: str, owner: str | None = None) -> str:
    cells = f"| [{member.rstrip('/')}](./{member}) | {purpose} |"
    return (
        cells
        if owner is None
        else f"| [{member.rstrip('/')}](./{member}) | {purpose} | {owner} |"
    )


def render_documents_section(rows: Sequence[str], *, with_owner: bool = False) -> str:
    header = (
        ("| Path | Purpose | Owner |", "| --- | --- | --- |")
        if with_owner
        else DOCUMENTS_HEADER
    )
    empty = (
        "| None | No direct child documents are indexed. | - |"
        if with_owner
        else EMPTY_DOCUMENTS_ROW
    )
    return "## Documents\n\n" + "\n".join([*header, *(rows or [empty])]) + "\n"
