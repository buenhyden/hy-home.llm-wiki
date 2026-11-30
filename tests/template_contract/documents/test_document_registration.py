#!/usr/bin/env python3
"""Every governed document is reachable from the authority that governs it."""

from __future__ import annotations

import fnmatch
import json
import subprocess
import unittest
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[3]

REGISTRY = ROOT / "docs/99.templates/registry.json"
COMMON_AUTHORITY = ROOT / ".agents"

# Each Stage 00 directory whose README carries the index of its members, and how
# a member is named there. `skills` holds one directory per Skill; the others
# hold one file per member.
INDEXED_DIRECTORIES = ("governance", "knowledge", "prompts", "roles", "skills")

# Tracked Markdown the Registry deliberately does not govern, mapped to the
# contract that governs it instead. A path earns a row by naming its owner, and
# the case below reads that owner, so this cannot decay into an allowlist of
# files nobody checks.
UNGOVERNED_BY_CONTRACT: dict[str, str] = {
    "AGENTS.md": "scripts/validation/root_router_contracts.py",
    "CLAUDE.md": "scripts/validation/root_router_contracts.py",
    "CONTRIBUTING.md": "scripts/validation/repo_metadata.py",
    "DESIGN.md": "scripts/validation/repo_metadata.py",
    ".github/PULL_REQUEST_TEMPLATE.md": "scripts/validation/repo_metadata.py",
    ".github/SECURITY.md": "scripts/validation/repo_metadata.py",
}


def _registry() -> dict:
    return json.loads(REGISTRY.read_text("utf-8"))


def _tracked_documents() -> tuple[str, ...]:
    """Return present tracked and untracked nonignored Markdown, including hidden roots.

    Reading `docs/` alone is how the repository-surface class stayed invisible:
    twenty-two registered README targets, every one of them inside `docs/` or at
    the root, and a reader that could not see the directories with none.
    """

    result = subprocess.run(
        ("git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return tuple(
        sorted(
            {
                path
                for path in result.stdout.split("\0")
                if path.endswith(".md") and (ROOT / path).is_file()
            }
        )
    )


def _bound_paths() -> tuple[frozenset[str], tuple[str, ...]]:
    """Return the forms a profile names and the globs a profile governs.

    A document is bound one of two ways. A `targets` glob governs documents an
    author writes; a `template` names the form that seeds them. Reading only the
    first reports all thirty-seven forms as unbound, which is how this check
    would have argued for deleting them.
    """

    registry = _registry()
    forms = frozenset(
        profile["template"]
        for profile in registry["profiles"]
        if profile.get("template")
    )
    globs = tuple(
        target
        for profile in registry["profiles"]
        for target in profile.get("targets", ())
    )
    return forms, globs


def _members(directory: str) -> tuple[str, ...]:
    path = COMMON_AUTHORITY / directory
    if directory == "skills":
        return tuple(sorted(item.parent.name for item in path.glob("*/SKILL.md")))
    return tuple(
        sorted(item.name for item in path.glob("*.md") if item.name != "README.md")
    )


class DocumentRegistrationTests(unittest.TestCase):
    """Bind each document to the authority that is supposed to know it."""

    def test_the_reader_found_documents_and_bindings(self) -> None:
        """Refuse to pass on an empty read.

        Both cases below quantify over sets this reader produces. A `git
        ls-files` that returns nothing, or a Registry whose shape changed, would
        otherwise make every case hold against no evidence at all.
        """

        forms, globs = _bound_paths()
        self.assertTrue(_tracked_documents(), "no tracked documents were read")
        self.assertTrue(forms, "no template forms were read")
        self.assertTrue(globs, "no target globs were read")
        for directory in INDEXED_DIRECTORIES:
            with self.subTest(directory=directory):
                self.assertTrue(
                    _members(directory), f"no members read from {directory}"
                )

    def test_evaluation_readme_has_one_live_registered_root(self) -> None:
        targets = [
            target
            for profile in _registry()["profiles"]
            for target in profile["targets"]
            if target.endswith("evaluations/README.md") or target == "evals/README.md"
        ]
        self.assertEqual(targets, [".agents/evaluations/README.md"])
        self.assertTrue((ROOT / targets[0]).is_file())
        self.assertFalse((ROOT / "evals").exists() or (ROOT / "evals").is_symlink())

    def test_every_tracked_document_is_governed_by_a_profile(self) -> None:
        """No tracked document sits outside every profile's reach.

        An unbound document validates against nothing. It is not reported as
        wrong, because no contract claims it: the corpus count simply omits it,
        and a policy that governs the workspace can be added, believed, and never
        checked. The corpus carries no such document today, which is exactly why
        the absence of this case was invisible.
        """

        forms, globs = _bound_paths()
        unbound = [
            path
            for path in _tracked_documents()
            if path not in forms
            and path not in UNGOVERNED_BY_CONTRACT
            and not any(fnmatch.fnmatch(path, glob) for glob in globs)
        ]
        self.assertEqual([], unbound)

    def test_every_declared_exemption_names_a_contract_that_reads_it(self) -> None:
        """An exemption is a routing claim, and a routing claim can go stale.

        Without this the map above would be an allowlist: a path could keep its
        row after its owner stopped reading it, and the document would be
        governed by nothing while this file said otherwise.
        """

        self.assertTrue(UNGOVERNED_BY_CONTRACT, "no exemption was declared")
        for path, owner in UNGOVERNED_BY_CONTRACT.items():
            with self.subTest(path=path):
                self.assertTrue(
                    (ROOT / path).is_file(), f"{path} no longer exists to exempt"
                )
                owner_path = ROOT / owner
                self.assertTrue(owner_path.is_file(), f"{owner} does not exist")
                self.assertIn(
                    PurePosixPath(path).name,
                    owner_path.read_text("utf-8"),
                    f"{owner} does not name {path}",
                )

    def test_every_stage_00_member_appears_in_its_index(self) -> None:
        """A member the directory's README does not list is unreachable by name.

        The index is how a reader and an agent find what governs a task. A file
        missing from it is present on disk and absent from the workspace.
        """

        for directory in INDEXED_DIRECTORIES:
            body = (COMMON_AUTHORITY / directory / "README.md").read_text("utf-8")
            for member in _members(directory):
                with self.subTest(directory=directory, member=member):
                    self.assertIn(member, body)


if __name__ == "__main__":
    unittest.main()
