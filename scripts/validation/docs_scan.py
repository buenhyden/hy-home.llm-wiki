#!/usr/bin/env python3
"""Share the repository scan primitives the readiness checks build on."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from pathlib import PurePosixPath
import fnmatch
import functools
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]


DOCUMENT_CONTRACT_REGISTRY = ROOT / "docs/99.templates/registry.json"


@functools.lru_cache(maxsize=1)
def git_ignored_paths() -> frozenset[Path]:
    """Paths this repository deliberately ignores are not repository content.

    The scan roots include `.claude`, where a developer's local-only files sit
    beside tracked ones. Reading those as repository content makes the local
    check fail for reasons CI cannot reproduce, and diagnostics that name real
    tracked defects get lost in the noise. Untracked-but-not-ignored files are
    kept: those are new documents an author has not staged yet, and they are
    exactly what this check should still see.
    """
    result = subprocess.run(
        [
            "git",
            "-C",
            str(ROOT),
            "ls-files",
            "-z",
            "--others",
            "--ignored",
            "--exclude-standard",
        ],
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        return frozenset()
    return frozenset(
        ROOT / entry
        for entry in result.stdout.decode("utf-8", errors="replace").split("\0")
        if entry
    )


def vendored_readmes(
    root: Path, paths: frozenset[str], governed: Iterable[str]
) -> frozenset[str]:
    """Return the READMEs the project marks `linguist-vendored` in Git.

    A vendored README is third-party content kept as received, so the checks
    for the project's own READMEs skip it. A README a Registry target governs is
    never vendored, whatever its marking. Any assigned value but `false` marks
    a path, and a failed query raises for the calling check to report.
    """

    patterns = tuple(governed)
    candidates = sorted(
        path
        for path in paths
        if PurePosixPath(path).name == "README.md"
        # ponytail: fnmatch lets `*` cross `/`, so a glob target protects a
        # little more than it binds; that errs toward checking.
        and not any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)
    )
    if not candidates:
        return frozenset()
    result = subprocess.run(
        ["git", "-C", str(root), "check-attr", "-z", "--stdin", "linguist-vendored"],
        input="".join(f"{path}\0" for path in candidates).encode("utf-8"),
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git check-attr failed: {detail}")
    fields = result.stdout.decode("utf-8", errors="replace").split("\0")
    return frozenset(
        path
        for path, value in zip(fields[0::3], fields[2::3])
        if value not in {"unset", "unspecified", "false"}
    )


def iter_text_files(path: Path, *, any_suffix: bool = False):
    """Yield the text files under `path`; `any_suffix` also yields files whose
    suffix is not a known text type, such as `CODEOWNERS` or a Skill resource."""

    ignored = git_ignored_paths()
    if path.is_file():
        if path not in ignored:
            yield path
        return
    if not path.exists():
        return
    for child in path.rglob("*"):
        if child in ignored:
            continue
        if child.is_file() and any_suffix:
            yield child
        elif child.is_file() and child.suffix.lower() in {
            ".md",
            ".toml",
            ".json",
            ".yaml",
            ".yml",
            ".sh",
            ".py",
        }:
            yield child


def frontmatter_fields(text: str) -> tuple[dict[str, str], str | None]:
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        return {}, "missing YAML frontmatter"
    try:
        end = lines[1:].index("---") + 1
    except ValueError:
        return {}, "unterminated YAML frontmatter"
    fields: dict[str, str] = {}
    for line in lines[1:end]:
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*?)\s*$", line)
        if match:
            fields[match.group(1)] = match.group(2).strip().strip("'\"")
    return fields, None


def split_markdown_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]
