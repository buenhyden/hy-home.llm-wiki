#!/usr/bin/env python3
"""The formatter and linter declarations answer to one another."""

from __future__ import annotations

import re
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

PRE_COMMIT = ROOT / ".pre-commit-config.yaml"
PRETTIER_IGNORE = ROOT / ".prettierignore"
FORMAT_SCRIPT = ROOT / "scripts/qa/format-code-style.sh"
CODE_STYLE_SCRIPT = ROOT / "scripts/validation/validate-code-style.sh"
MARKDOWNLINT = ROOT / ".markdownlint-cli2.yaml"
YAMLLINT = ROOT / ".yamllint"

# Extensions the Prettier hook's `types_or` accepts. Prettier supports far more,
# and every other one it supports must be refused; see `_unclaimed_extensions`.
CLAIMED_EXTENSIONS = frozenset(
    {
        ".json",
        ".jsonc",
        ".json5",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".ts",
        ".tsx",
        ".mts",
        ".cts",
    }
)

# Prettier extensions that can appear here. The tracked tree decides which of
# these are actually present; the set only bounds what the check looks for, so
# an entry that never appears costs nothing and a missing entry is caught by
# `test_every_present_unclaimed_extension_is_refused` reading the tree itself.
PRETTIER_EXTENSIONS = frozenset(
    {
        ".css",
        ".graphql",
        ".gql",
        ".handlebars",
        ".hbs",
        ".htm",
        ".html",
        ".less",
        ".markdown",
        ".md",
        ".mdx",
        ".scss",
        ".vue",
        ".yaml",
        ".yml",
    }
    | CLAIMED_EXTENSIONS
)

# Generated and provider-local trees no linter should read. Each tool spells its
# exclusions differently, so the contract is a shared minimum rather than one
# canonical list: a tool may exclude more, never less.
SHARED_EXCLUSIONS = ("node_modules", "dist", "coverage", ".history", ".mypy_cache")


def _tracked_paths() -> tuple[str, ...]:
    result = subprocess.run(
        ("git", "ls-files"), cwd=ROOT, capture_output=True, text=True, check=True
    )
    return tuple(line for line in result.stdout.splitlines() if line)


def _hook_ids() -> frozenset[str]:
    return frozenset(
        re.findall(r"^\s+- id: ([\w.-]+)", PRE_COMMIT.read_text("utf-8"), re.M)
    )


def _style_hooks() -> tuple[str, ...]:
    """Return the hook ids `ws format` runs, read from the script itself."""

    body = FORMAT_SCRIPT.read_text("utf-8")
    block = re.search(r"^STYLE_HOOKS=\(\n(.*?)^\)", body, re.M | re.S)
    if block is None:
        return ()
    return tuple(line.strip() for line in block.group(1).splitlines() if line.strip())


def _refused_patterns() -> frozenset[str]:
    return frozenset(
        line.strip()
        for line in PRETTIER_IGNORE.read_text("utf-8").splitlines()
        if line.strip().startswith("*.")
    )


def _unclaimed_extensions() -> frozenset[str]:
    return frozenset(PRETTIER_EXTENSIONS) - CLAIMED_EXTENSIONS


class FormatterScopeTests(unittest.TestCase):
    """Bind each declaration to the one it restates."""

    def test_the_reader_found_a_repository_to_read(self) -> None:
        """Refuse to pass on an empty read.

        Every case below is an "each of these agrees" assertion, and each one
        holds vacuously when its input is empty. Without this the whole file
        would pass against a checkout with no tracked files.
        """

        self.assertTrue(_tracked_paths(), "no tracked paths were read")
        self.assertTrue(_hook_ids(), "no hook ids were read")
        self.assertTrue(_style_hooks(), "no style hooks were read")
        self.assertTrue(
            _unclaimed_extensions(), "the claimed set covers every extension"
        )

    def test_every_style_hook_exists(self) -> None:
        """`ws format` names hooks the enforcement point still declares.

        The script's list is hand-kept. It cannot learn that a hook was renamed
        or dropped, and a name that no longer resolves makes `pre-commit run`
        fail with a message about an unknown hook rather than about the file it
        was meant to format.
        """

        declared = _hook_ids()
        for hook in _style_hooks():
            with self.subTest(hook=hook):
                self.assertIn(hook, declared)

    def test_repository_file_exclusions_resolve_to_current_files(self) -> None:
        entries = {
            line.strip()
            for line in PRETTIER_IGNORE.read_text("utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        }
        fixtures = (
            "tests/template_contract/fixtures/document-contracts/registry-hardening-cases.json",
            "tests/template_contract/fixtures/document-contracts/registry-duplicate-json-key.invalid.json",
        )
        for fixture in fixtures:
            with self.subTest(fixture=fixture):
                self.assertTrue((ROOT / fixture).is_file())
                self.assertIn(fixture, entries)
        for entry in entries:
            if (
                "/" in entry
                and not entry.endswith("/")
                and not any(character in entry for character in "*?[")
            ):
                with self.subTest(entry=entry):
                    self.assertTrue((ROOT / entry).is_file(), "stale file exclusion")

    def test_formatter_attempts_every_hook_and_preserves_failures(self) -> None:
        hooks = _style_hooks()
        self.assertTrue(hooks)
        for failed_hook in (None, hooks[0], hooks[-1]):
            with (
                self.subTest(failed_hook=failed_hook),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                runner = root / "pre-commit"
                calls = root / "calls"
                runner.write_text(
                    "#!/bin/sh\n"
                    'printf "%s\\n" "$2" >> "$FORMAT_TEST_CALLS"\n'
                    'if [ "$2" = "$FORMAT_TEST_FAILURE" ]; then exit 1; fi\n',
                    encoding="utf-8",
                )
                runner.chmod(0o700)
                result = subprocess.run(
                    ["bash", str(FORMAT_SCRIPT)],
                    cwd=ROOT,
                    env={
                        **os.environ,
                        "PATH": f"{root}{os.pathsep}{os.environ['PATH']}",
                        "FORMAT_TEST_CALLS": str(calls),
                        "FORMAT_TEST_FAILURE": failed_hook or "",
                    },
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(list(hooks), calls.read_text("utf-8").splitlines())
                self.assertEqual(int(failed_hook is not None), result.returncode)
                if failed_hook:
                    self.assertIn(
                        "Code style formatting reported failures", result.stdout
                    )
                    self.assertNotIn("Code style formatting completed", result.stdout)
                else:
                    self.assertIn("Code style formatting completed", result.stdout)

    def test_every_present_unclaimed_extension_is_refused(self) -> None:
        """A type Prettier would format and the hook does not claim is refused.

        The subject is read from the tracked tree, so a newly added type of an
        unclaimed kind fails here until `.prettierignore` names it. Refusing by
        the complement rather than by a chosen list is what surfaced `.graphql`.
        """

        unclaimed = _unclaimed_extensions()
        present = {
            suffix
            for path in _tracked_paths()
            for suffix in unclaimed
            if path.endswith(suffix)
        }
        refused = _refused_patterns()
        for suffix in sorted(present):
            with self.subTest(extension=suffix):
                self.assertIn(f"*{suffix}", refused)

    def test_no_claimed_extension_is_refused(self) -> None:
        """The refusal never covers a type the enforcement point formats."""

        refused = _refused_patterns()
        for suffix in sorted(CLAIMED_EXTENSIONS):
            with self.subTest(extension=suffix):
                self.assertNotIn(f"*{suffix}", refused)

    def test_every_tool_excludes_the_shared_generated_trees(self) -> None:
        """Each linter refuses the generated trees the others refuse.

        The five exclusion lists were written separately and disagree about
        `.pytest_cache`, `.vscode`, `.agent`, and `graphify-out`. Asserting each
        list in full would freeze today's divergence as the contract, so the
        shared minimum is asserted instead: a tool may exclude more, never less.
        """

        sources = {
            ".pre-commit-config.yaml": PRE_COMMIT,
            ".markdownlint-cli2.yaml": MARKDOWNLINT,
            ".yamllint": YAMLLINT,
            ".prettierignore": PRETTIER_IGNORE,
        }
        for name, path in sources.items():
            body = path.read_text("utf-8")
            for entry in SHARED_EXCLUSIONS:
                with self.subTest(tool=name, entry=entry):
                    self.assertIn(entry, body)

    def test_read_only_style_check_observes_staged_and_unstaged_whitespace(
        self,
    ) -> None:
        for view, expected_status in (("clean", 0), ("unstaged", 1), ("staged", 1)):
            with self.subTest(view=view), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                subject = root / "subject.txt"
                subprocess.run(("git", "init", "-q"), cwd=root, check=True)
                subject.write_text("clean\n", encoding="utf-8")
                subprocess.run(("git", "add", "subject.txt"), cwd=root, check=True)
                subprocess.run(
                    (
                        "git",
                        "-c",
                        "user.name=Contract Test",
                        "-c",
                        "user.email=contract@example.invalid",
                        "commit",
                        "-qm",
                        "test: seed fixture",
                    ),
                    cwd=root,
                    check=True,
                )
                if view != "clean":
                    subject.write_text("trailing space   \n", encoding="utf-8")
                if view == "staged":
                    subprocess.run(("git", "add", "subject.txt"), cwd=root, check=True)

                before_bytes = subject.read_bytes()
                before_status = subprocess.run(
                    ("git", "status", "--porcelain=v1"),
                    cwd=root,
                    capture_output=True,
                    check=True,
                ).stdout
                before_index = subprocess.run(
                    ("git", "diff", "--cached", "--binary"),
                    cwd=root,
                    capture_output=True,
                    check=True,
                ).stdout

                result = subprocess.run(
                    ("bash", str(CODE_STYLE_SCRIPT)),
                    cwd=root,
                    capture_output=True,
                    text=True,
                    check=False,
                )

                self.assertEqual(expected_status, result.returncode, result.stdout)
                self.assertEqual(before_bytes, subject.read_bytes())
                self.assertEqual(
                    before_status,
                    subprocess.run(
                        ("git", "status", "--porcelain=v1"),
                        cwd=root,
                        capture_output=True,
                        check=True,
                    ).stdout,
                )
                self.assertEqual(
                    before_index,
                    subprocess.run(
                        ("git", "diff", "--cached", "--binary"),
                        cwd=root,
                        capture_output=True,
                        check=True,
                    ).stdout,
                )


if __name__ == "__main__":
    unittest.main()
