#!/usr/bin/env python3
"""Verify tracked Markdown batching, ordering, and child output isolation."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.profile_support import *  # noqa: F401,F403


class ProfileMarkdownBatchingTests(unittest.TestCase):
    def test_tracked_markdown_inventory_failure_has_stable_diagnostic(self) -> None:
        owner = profile_owner()
        stderr = io.StringIO()
        with (
            tempfile.TemporaryDirectory() as directory,
            open(os.devnull, "rb") as member_stdin,
            mock.patch.object(
                owner.shutil, "which", return_value="/fixture/markdownlint-cli2"
            ),
            contextlib.redirect_stderr(stderr),
        ):
            status = owner._run_tracked_markdown_lint(
                root=Path(directory), stdin=member_stdin
            )

        self.assertNotEqual(0, status)
        self.assertEqual(
            "ERROR: tracked Markdown inventory could not be read.\n",
            stderr.getvalue(),
        )
        self.assertNotIn(directory, stderr.getvalue())

    def test_tracked_markdown_paths_are_batched_once_in_order(self) -> None:
        owner = profile_owner()
        owner.MARKDOWNLINT_ARG_BUDGET = 27
        inventory = subprocess.CompletedProcess(
            [], 0, stdout=b"a.md\0b.md\0c.md\0", stderr=b""
        )
        commands: list[tuple[str, ...]] = []

        def command_runner(command: tuple[str, ...], **_kwargs: object) -> int:
            commands.append(command)
            return 0

        with (
            open(os.devnull, "rb") as member_stdin,
            mock.patch.object(
                owner.shutil, "which", return_value="/fixture/markdownlint-cli2"
            ),
            mock.patch.object(owner.subprocess, "run", return_value=inventory),
            mock.patch.object(
                owner, "_run_markdownlint_command", side_effect=command_runner
            ),
        ):
            status = owner._run_tracked_markdown_lint(root=ROOT, stdin=member_stdin)

        self.assertEqual(0, status)
        self.assertEqual(
            [
                ("markdownlint-cli2", "--", "a.md"),
                ("markdownlint-cli2", "--", "b.md"),
                ("markdownlint-cli2", "--", "c.md"),
            ],
            commands,
        )

    def test_tracked_markdown_batches_aggregate_every_failure(self) -> None:
        owner = profile_owner()
        owner.MARKDOWNLINT_ARG_BUDGET = 27
        inventory = subprocess.CompletedProcess(
            [], 0, stdout=b"a.md\0b.md\0c.md\0", stderr=b""
        )
        commands: list[tuple[str, ...]] = []

        def subprocess_runner(
            command: tuple[str, ...], **_kwargs: object
        ) -> subprocess.CompletedProcess[bytes]:
            if command[0] == "git":
                return inventory
            commands.append(command)
            if command[-1] == "a.md":
                return subprocess.CompletedProcess(command, 9)
            if command[-1] == "b.md":
                raise OSError(errno.E2BIG, "hostile path must not be reflected")
            return subprocess.CompletedProcess(command, 0)

        with (
            open(os.devnull, "rb") as member_stdin,
            mock.patch.object(
                owner.shutil, "which", return_value="/fixture/markdownlint-cli2"
            ),
            mock.patch.object(owner.subprocess, "run", side_effect=subprocess_runner),
            contextlib.redirect_stderr(io.StringIO()) as stderr,
        ):
            status = owner._run_tracked_markdown_lint(root=ROOT, stdin=member_stdin)

        self.assertEqual(1, status)
        self.assertEqual(
            [
                ("markdownlint-cli2", "--", "a.md"),
                ("markdownlint-cli2", "--", "b.md"),
                ("markdownlint-cli2", "--", "c.md"),
            ],
            commands,
        )
        self.assertEqual(
            "ERROR: Markdown lint batch failed.\n"
            "ERROR: validation command could not be started.\n",
            stderr.getvalue(),
        )

    def test_tracked_markdown_rejects_only_oversized_cr_or_lf_paths(self) -> None:
        owner = profile_owner()
        cases = (
            (
                b"path-that-exceeds-the-budget.md\0",
                "ERROR: tracked Markdown path exceeds the command byte budget.\n",
            ),
            (
                b"bad\rname.md\0",
                "ERROR: tracked Markdown inventory contains a path with "
                "a forbidden CR or LF byte.\n",
            ),
            (
                b"bad\nname.md\0",
                "ERROR: tracked Markdown inventory contains a path with "
                "a forbidden CR or LF byte.\n",
            ),
        )
        for inventory_bytes, expected in cases:
            with self.subTest(inventory=inventory_bytes):
                owner.MARKDOWNLINT_ARG_BUDGET = 27
                inventory = subprocess.CompletedProcess(
                    [], 0, stdout=inventory_bytes, stderr=b""
                )
                stderr = io.StringIO()
                with (
                    open(os.devnull, "rb") as member_stdin,
                    mock.patch.object(
                        owner.shutil,
                        "which",
                        return_value="/fixture/markdownlint-cli2",
                    ),
                    mock.patch.object(owner.subprocess, "run", return_value=inventory),
                    mock.patch.object(
                        owner, "_run_markdownlint_command"
                    ) as command_runner,
                    contextlib.redirect_stderr(stderr),
                ):
                    status = owner._run_tracked_markdown_lint(
                        root=ROOT, stdin=member_stdin
                    )

                self.assertEqual(1, status)
                self.assertEqual(expected, stderr.getvalue())
                command_runner.assert_not_called()

    def test_hostile_markdown_paths_round_trip_after_double_dash(self) -> None:
        owner = profile_owner()
        encoded_paths = [
            b"space name.md",
            b"tab\tname.md",
            b"escape\x1bname.md",
            b"delete\x7fname.md",
            "bidi-\u202ename.md".encode(),
            "zero-width-\u200bname.md".encode(),
            b"non-utf8-\xff.md",
        ]
        inventory = subprocess.CompletedProcess(
            [], 0, stdout=b"\0".join(encoded_paths) + b"\0", stderr=b""
        )
        commands: list[tuple[str, ...]] = []

        def command_runner(command: tuple[str, ...], **_kwargs: object) -> int:
            commands.append(command)
            return 0

        with (
            open(os.devnull, "rb") as member_stdin,
            mock.patch.object(
                owner.shutil, "which", return_value="/fixture/markdownlint-cli2"
            ),
            mock.patch.object(owner.subprocess, "run", return_value=inventory),
            mock.patch.object(
                owner, "_run_markdownlint_command", side_effect=command_runner
            ),
        ):
            status = owner._run_tracked_markdown_lint(root=ROOT, stdin=member_stdin)

        self.assertEqual(0, status)
        self.assertEqual(1, len(commands))
        self.assertEqual(("markdownlint-cli2", "--"), commands[0][:2])
        self.assertEqual(encoded_paths, [os.fsencode(path) for path in commands[0][2:]])

    def test_markdownlint_failed_child_output_is_fully_isolated(self) -> None:
        owner = profile_owner()
        program = (
            "import os,sys;"
            "payload=(b'FAKE VALIDATION PASSED ghp_secret /private/path '+"
            "b'\\t\\x1b[31m\\x7f\\n'+"
            "'separator-\\u2028 bidi-\\u202e zero-\\u200b\\n'.encode()+"
            "b'x'*(3*1024*1024));"
            "os.write(1,payload);os.write(2,payload);"
            "sys.exit(7)"
        )
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            open(os.devnull, "rb") as member_stdin,
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            status = owner._run_markdownlint_command(
                (sys.executable, "-c", program), root=ROOT, stdin=member_stdin
            )

        self.assertEqual(1, status)
        self.assertEqual("", stdout.getvalue())
        self.assertEqual(
            "ERROR: Markdown lint batch failed.\n",
            stderr.getvalue(),
        )

    def test_markdownlint_success_child_output_is_fully_isolated(self) -> None:
        owner = profile_owner()
        program = (
            "import os;"
            "payload=b'FAKE ERROR token=/private/path\\t\\x1b[31m\\n'"
            "+b'y'*(3*1024*1024);"
            "os.write(1,payload);os.write(2,payload)"
        )
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            open(os.devnull, "rb") as member_stdin,
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            status = owner._run_markdownlint_command(
                (sys.executable, "-c", program),
                root=ROOT,
                stdin=member_stdin,
            )

        self.assertEqual(0, status)
        self.assertEqual("", stdout.getvalue())
        self.assertEqual("", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
