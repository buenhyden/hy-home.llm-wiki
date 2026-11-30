#!/usr/bin/env python3
"""Share the runtime path, settings, and provider primitives the checks build on."""

from __future__ import annotations

from pathlib import Path
import re
import stat
import subprocess

ROOT = Path(__file__).resolve().parents[2]


# The one list of retired filesystem roots. A retired path below a root, a
# path another check already rejects, or a retired term belongs elsewhere.
RETIRED_GOVERNANCE_ROOT = "docs/00.agent-governance"
RETIRED_ROOTS = (
    RETIRED_GOVERNANCE_ROOT,
    ".agent",
    ".claude/personas",
    "GEMINI.md",
    ".gemini",
    "RTK.md",
)


def display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def filesystem_entry_exists(path: Path) -> bool:
    """Return whether a filesystem entry is present, failing closed on errors."""

    try:
        path.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return True


def markdown_fence_opener(line: str) -> tuple[str, int] | None:
    match = re.fullmatch(r" {0,3}(`{3,}|~{3,})([^\r\n]*)", line)
    if not match:
        return None
    marker, info = match.groups()
    if marker[0] == "`" and "`" in info:
        return None
    return marker[0], len(marker)


def is_markdown_fence_closer(
    line: str, fence_character: str, fence_length: int
) -> bool:
    match = re.fullmatch(r" {0,3}(`{3,}|~{3,})[ \t]*", line)
    return bool(
        match
        and match.group(1)[0] == fence_character
        and len(match.group(1)) >= fence_length
    )


def strip_nonsemantic_markdown(text: str) -> str:
    without_comments = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    without_comments = re.sub(r"<!--.*\Z", "", without_comments, flags=re.DOTALL)
    output: list[str] = []
    fence_character: str | None = None
    fence_length = 0
    for line in without_comments.splitlines():
        if fence_character is None:
            opener = markdown_fence_opener(line)
            if opener is not None:
                fence_character, fence_length = opener
                continue
            output.append(line)
            continue
        if is_markdown_fence_closer(line, fence_character, fence_length):
            fence_character = None
            fence_length = 0
    return "\n".join(output)


def tracked_paths_under(prefix: str, errors: list[str]) -> list[str]:
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--", prefix],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        errors.append(f"unable to inspect {prefix} with git ls-files: {exc}")
        return []
    if result.returncode != 0:
        errors.append(f"unable to inspect {prefix} with git ls-files")
        return []
    return [path for path in result.stdout.split("\0") if path]


def retired_governance_descendants(
    errors: list[str], *, root: Path | None = None
) -> list[str]:
    repository = ROOT if root is None else root
    relative = RETIRED_GOVERNANCE_ROOT
    surface = repository / relative
    try:
        parent_mode = surface.parent.lstat().st_mode
        if not stat.S_ISDIR(parent_mode) or surface.parent.is_mount():
            errors.append(
                "unable to inspect retired governance through unsafe docs ancestor"
            )
            return []
        mode = surface.lstat().st_mode
        if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode) or surface.is_mount():
            return [relative]
        return [relative] + [
            path.relative_to(repository).as_posix()
            for path in sorted(surface.iterdir(), key=lambda entry: entry.name)
        ]
    except FileNotFoundError:
        return []
    except OSError as exc:
        errors.append(f"unable to inspect retired governance filesystem surface: {exc}")
        return []


def validate_common_authority(errors: list[str], *, root: Path | None = None) -> None:
    """Require local regular authority and reject the retired physical root.

    Inspect types before descending; neither links nor mounts are read. Git's
    index can still contain intentionally removed source paths during a local
    uncommitted migration, so presence is a working-tree property here.
    """

    repository = ROOT if root is None else root
    for relative in retired_governance_descendants(errors, root=repository):
        errors.append(f"retired governance filesystem entry exists: {relative}")
    authority = repository / ".agents"
    required = {
        "README.md",
        "evaluations",
        "governance",
        "knowledge",
        "prompts",
        "roles",
        "skills",
    }
    pending = [authority]
    while pending:
        path = pending.pop()
        relative = path.relative_to(repository).as_posix()
        try:
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                errors.append(
                    f"common authority must not contain a symlink: {relative}"
                )
                continue
            if path.is_mount():
                errors.append(f"common authority must not contain a mount: {relative}")
                continue
            if not stat.S_ISDIR(mode):
                if not stat.S_ISREG(mode) or path == authority:
                    errors.append(
                        f"common authority has an invalid entry type: {relative}"
                    )
                continue
            children = sorted(path.iterdir(), key=lambda child: child.name)
            if path == authority:
                names = {child.name for child in children}
                for missing in sorted(required - names):
                    errors.append(
                        f"common authority required entry missing: .agents/{missing}"
                    )
                for extra in sorted(names - required):
                    errors.append(f"common authority unexpected entry: .agents/{extra}")
                for child in children:
                    child_mode = child.lstat().st_mode
                    expected = (
                        stat.S_ISREG if child.name == "README.md" else stat.S_ISDIR
                    )
                    if child.name in required and not expected(child_mode):
                        errors.append(
                            f"common authority required entry has wrong type: .agents/{child.name}"
                        )
            pending.extend(reversed(children))
        except OSError as exc:
            errors.append(f"unable to inspect common authority {relative}: {exc}")
