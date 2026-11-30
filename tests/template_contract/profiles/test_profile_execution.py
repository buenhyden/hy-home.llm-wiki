#!/usr/bin/env python3
"""Verify the profile runner's failure aggregation and process boundaries."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest
import os
import subprocess
import tempfile

from tests.template_contract.support.profile_support import *  # noqa: F401,F403


class ProfileExecutionTests(unittest.TestCase):
    def test_actions_public_documents_selector_propagates_link_scan_failure(
        self,
    ) -> None:
        from scripts.validation import documents

        output = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}),
            mock.patch.object(
                documents, "_validate_cross_links", return_value=7
            ) as scan,
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
        ):
            status = documents.main(["cross-links"])
        self.assertEqual(7, status)
        scan.assert_called_once_with()

    def test_actions_direct_document_link_command_runs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            (root / "README.md").write_text("# synthetic confined source\n")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            registry.write_text("{}\n")
            result = subprocess.run(
                [
                    _sys.executable,
                    "-c",
                    "from types import SimpleNamespace; "
                    "import documents; "
                    "documents.load_registry = lambda *_a, **_k: "
                    "(SimpleNamespace(profiles=()), []); "
                    "raise SystemExit(documents.main(['cross-links']))",
                ],
                cwd=root,
                env={
                    **os.environ,
                    "GITHUB_ACTIONS": "true",
                    "PROJECT_TEMPLATE_ROOT": str(root),
                    "PYTHONPATH": str(ROOT / "scripts/validation"),
                },
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("Cross-Link Validation", result.stdout)

    def test_actions_profiles_include_cross_links(self) -> None:
        owner = profile_owner()
        with (
            mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}),
            mock.patch.object(owner, "_run_command", return_value=0) as execute,
            open(os.devnull, "rb") as stdin,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(0, owner.run_member("cross-links", root=ROOT, stdin=stdin))
            execute.assert_called_once()
            self.assertFalse(
                any(
                    name == "cross-links"
                    for name, _outcome, _reason in owner._unexecuted_members(
                        owner.PROFILES["full"], root=ROOT
                    )
                )
            )
            for profile in ("full", "release", "task"):
                seen = []
                status = owner.run_profile(
                    profile,
                    member_runner=lambda member, **_kwargs: seen.append(member) or 0,
                )
                self.assertEqual(0, status)
                self.assertIn("cross-links", seen)

    def test_template_test_members_require_valid_template_identity(self) -> None:
        import json

        owner = profile_owner()
        for member in (
            "contract-tests",
            "document-lifecycle-tests",
            "template-distribution",
        ):
            for mode in ("template", "derived", "invalid", "missing"):
                with (
                    self.subTest(member=member, mode=mode),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    root = Path(directory)
                    if mode != "missing":
                        (root / ".project-template.json").write_text(
                            json.dumps(
                                {
                                    "schema_version": 1,
                                    "workspace_mode": mode,
                                    "project_name": "Project-Template"
                                    if mode == "template"
                                    else "Sample",
                                }
                            ),
                            encoding="utf-8",
                        )
                    with (
                        open(os.devnull, "rb") as stdin,
                        mock.patch.object(
                            owner, "_run_command", return_value=7
                        ) as execute,
                        # The runner names a skipped member on stdout and an
                        # unusable identity on stderr. This suite runs inside
                        # the aggregate validation, where an uncaptured report
                        # reads as a finding about this workspace.
                        contextlib.redirect_stdout(io.StringIO()),
                        contextlib.redirect_stderr(io.StringIO()),
                    ):
                        status = owner.run_member(member, root=root, stdin=stdin)
                    if mode == "template":
                        self.assertEqual(7, status)
                        execute.assert_called_once()
                    elif mode == "derived":
                        self.assertEqual(0, status)
                        execute.assert_not_called()
                        self.assertIn(
                            (
                                member,
                                "not-applicable",
                                "template-maintenance check in a derived workspace",
                            ),
                            owner._unexecuted_members((member,), root=root),
                        )
                    else:
                        self.assertEqual(1, status)
                        execute.assert_not_called()
                        self.assertEqual(
                            (), owner._unexecuted_members((member,), root=root)
                        )

    def test_profile_stops_before_a_duplicate_normalized_leaf_execution(self) -> None:
        owner = profile_owner()
        duplicate = owner.ValidationLeaf(argv=("python3", "fixture.py", "check"))
        executed: list[str] = []
        with (
            mock.patch.dict(
                owner.LEAVES,
                {"first": duplicate, "alias": duplicate},
                clear=True,
            ),
            mock.patch.dict(
                owner.PROFILES,
                {"task": ("first", "alias")},
                clear=True,
            ),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            status = owner.run_profile(
                "task",
                member_runner=lambda member, **_kwargs: executed.append(member) or 0,
            )

        self.assertEqual(1, status)
        self.assertEqual(["first"], executed)

    def test_unknown_profile_fails_before_executing_members(self) -> None:
        executed: list[str] = []
        status = profile_owner().run_profile(
            "unknown",
            member_runner=lambda member, **_kwargs: executed.append(member) or 0,
        )
        self.assertEqual(2, status)
        self.assertEqual([], executed)

    def test_full_profile_aggregates_member_failures(self) -> None:
        """A handoff needs the whole picture, not the earliest symptom."""
        executed: list[str] = []

        def member_runner(member: str, **_kwargs: object) -> int:
            executed.append(member)
            return int(member == "document-contract-all")

        with contextlib.redirect_stdout(io.StringIO()):
            status = profile_owner().run_profile("full", member_runner=member_runner)
        self.assertEqual(1, status)
        self.assertEqual(profile_members("full"), executed)

    def test_full_profile_aggregates_a_real_process_launch_failure(self) -> None:
        """An executable disappearing at launch is a governed member failure."""
        owner = profile_owner()
        executed: list[str] = []
        stderr = io.StringIO()

        def member_runner(member: str, *, root: Path, stdin: object) -> int:
            executed.append(member)
            if member == "document-contract-all":
                return owner._run_command(
                    ("project-template-command-that-does-not-exist",),
                    root=root,
                    stdin=stdin,
                )
            return 0

        with (
            contextlib.redirect_stderr(stderr),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            status = owner.run_profile("full", member_runner=member_runner)

        self.assertEqual(1, status)
        self.assertEqual(profile_members("full"), executed)
        self.assertIn("secret-scan", executed)
        self.assertIn("dependency-audit", executed)
        self.assertEqual(
            "ERROR: validation command could not be started.\n",
            stderr.getvalue(),
        )

    def test_process_argument_overflow_is_a_non_reflective_failure(self) -> None:
        owner = profile_owner()
        stderr = io.StringIO()
        error = OSError(errno.E2BIG, "credential=ghp_do-not-reflect")
        with (
            open(os.devnull, "rb") as member_stdin,
            mock.patch.object(owner.subprocess, "run", side_effect=error),
            contextlib.redirect_stderr(stderr),
        ):
            status = owner._run_command(
                ("markdownlint-cli2", "--", "fixture.md"),
                root=ROOT,
                stdin=member_stdin,
            )

        self.assertEqual(1, status)
        self.assertEqual(
            "ERROR: validation command could not be started.\n",
            stderr.getvalue(),
        )
        self.assertNotIn("ghp_", stderr.getvalue())

    def test_a_member_is_dispatched_directly_not_through_a_profile(self) -> None:
        owner = profile_owner()
        self.assertEqual(
            "tracked-markdown-lint",
            owner.LEAVES["tracked-markdown-lint"].adapter,
        )
        self.assertNotIn("full", owner.LEAVES)

    def test_fast_and_task_profiles_fail_fast(self) -> None:
        cases = {
            "fast": "workspace-paths",
            "task": "cross-links",
        }
        for profile, failing_member in cases.items():
            with self.subTest(profile=profile):
                executed: list[str] = []

                def member_runner(member: str, **_kwargs: object) -> int:
                    executed.append(member)
                    return int(member == failing_member)

                status = profile_owner().run_profile(
                    profile, member_runner=member_runner
                )
                self.assertEqual(1, status)
                members = profile_members(profile)
                stop = members.index(failing_member) + 1
                self.assertEqual(members[:stop], executed)

    def test_profile_runner_uses_root_and_devnull_for_every_member(self) -> None:
        owner = profile_owner()
        observations: list[tuple[str, Path, bytes, str | None]] = []

        def member_runner(member: str, *, root: Path, stdin: object) -> int:
            observations.append((member, root, stdin.read(1), os.environ.get("TMPDIR")))
            return 0

        caller_temp = "/fixture/caller-temp"
        expected_member_temp = (
            "/tmp" if os.name == "posix" and Path("/tmp").is_dir() else caller_temp
        )
        with mock.patch.dict(os.environ, {"TMPDIR": caller_temp}):
            status = owner.run_profile("task", member_runner=member_runner)
            self.assertEqual(caller_temp, os.environ["TMPDIR"])

        self.assertEqual(0, status)
        self.assertEqual(
            [
                (member, ROOT, b"", expected_member_temp)
                for member in profile_members("task")
            ],
            observations,
        )

    def test_member_subprocess_is_root_anchored_from_non_repository_cwd(self) -> None:
        owner = profile_owner()
        completed = subprocess.CompletedProcess([], 0)
        with tempfile.TemporaryDirectory() as directory:
            previous_cwd = Path.cwd()
            try:
                os.chdir(directory)
                with (
                    open(os.devnull, "rb") as member_stdin,
                    mock.patch.object(
                        owner.subprocess, "run", return_value=completed
                    ) as run,
                ):
                    status = owner.run_member(
                        "document-contract-all", root=ROOT, stdin=member_stdin
                    )
            finally:
                os.chdir(previous_cwd)

        self.assertEqual(0, status)
        run.assert_called_once_with(
            (
                "python3",
                "scripts/validation/documents.py",
                "contracts",
                "--mode",
                "all",
            ),
            cwd=ROOT,
            stdin=mock.ANY,
            check=False,
        )


if __name__ == "__main__":
    unittest.main()
