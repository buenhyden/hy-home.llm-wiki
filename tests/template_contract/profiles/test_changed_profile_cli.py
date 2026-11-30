"""Regression tests for the changed validation profile entrypoint."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests.template_contract.support.profile_support import cli_owner


def _selected_plan() -> SimpleNamespace:
    """A valid selected plan independent of the runner's branch identity."""

    payload = {
        "base": "HEAD",
        "resolved_base": "fixture-revision",
        "input": "worktree",
        "changed_paths": ["docs/03.specs/0999-fixture/spec.md"],
        "members": ["document-contract-all"],
        "reasons": ["fixture document selected"],
        "fallback": False,
        "fallback_profile": None,
        "required_tools": [],
    }
    return SimpleNamespace(
        **payload,
        as_dict=lambda: payload,
    )


class ChangedProfileCliTests(unittest.TestCase):
    def test_phase_is_forwarded_and_unknown_phase_does_not_execute(self) -> None:
        cli = cli_owner()
        for stage in ("author", "commit", "pr"):
            with (
                self.subTest(stage=stage),
                patch.object(cli, "prepared_index") as prepared_index,
                patch.object(
                    cli, "select_impact", return_value=_selected_plan()
                ) as select,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                prepared_index.return_value.__enter__.return_value = (
                    "fixture-tree",
                    Path("/fixture/index"),
                )
                self.assertEqual(
                    0,
                    cli.main(
                        [
                            "--profile",
                            "changed",
                            "--base",
                            "HEAD",
                            "--stage",
                            stage,
                            "--plan",
                        ]
                    ),
                )
                select.assert_called_once()
                self.assertEqual(("HEAD",), select.call_args.args)
                self.assertEqual(stage, select.call_args.kwargs["stage"])
                if stage == "commit":
                    self.assertEqual(
                        ("fixture-tree", Path("/fixture/index")),
                        select.call_args.kwargs["prepared"],
                    )
                else:
                    self.assertNotIn("prepared", select.call_args.kwargs)

    def test_commit_plan_and_run_materialize_the_index_once_each(self) -> None:
        """One command invocation shares its actual staged snapshot end to end."""
        cli = cli_owner()
        impact = sys.modules[cli.prepared_index.__module__]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for command in (
                ("init", "-q"),
                ("add", "notes.txt"),
                (
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "-qm",
                    "baseline",
                ),
                ("add", "notes.txt"),
            ):
                if (
                    command == ("add", "notes.txt")
                    and not (root / "notes.txt").exists()
                ):
                    (root / "notes.txt").write_text("baseline\n")
                elif command == ("add", "notes.txt"):
                    (root / "notes.txt").write_text("staged\n")
                __import__("subprocess").run(
                    ["git", *command], cwd=root, check=True, capture_output=True
                )
            selection = _selected_plan()
            selection.input = "index"
            selection.members = ()
            selection.fallback_profile = None
            for extra in (("--plan",), ()):
                with (
                    self.subTest(extra=extra),
                    patch.object(cli.profiles, "ROOT", root),
                    patch.object(
                        impact, "_clone_index", wraps=impact._clone_index
                    ) as clone,
                    patch.object(
                        impact, "_raw_index_checkout", wraps=impact._raw_index_checkout
                    ) as checkout,
                    patch.object(
                        cli, "select_impact", return_value=selection
                    ) as select,
                    patch.object(
                        cli.profiles, "check_selected_prerequisites", return_value=0
                    ),
                    patch.object(cli.profiles, "run_selected_members", return_value=0),
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    status = cli.main(
                        [
                            "--profile",
                            "changed",
                            "--base",
                            "HEAD",
                            "--stage",
                            "commit",
                            *extra,
                        ]
                    )
                self.assertEqual(0, status)
                clone.assert_called_once()
                self.assertEqual(2 if not extra else 1, checkout.call_count)
                self.assertEqual({}, checkout.call_args_list[0].kwargs)
                if not extra:
                    self.assertEqual(
                        {"verify_only": True}, checkout.call_args_list[1].kwargs
                    )
                self.assertEqual(root, clone.call_args.args[0])
                self.assertEqual(
                    clone.call_args.args[1], select.call_args.kwargs["prepared"][1]
                )

        with (
            patch.object(cli, "select_impact") as select,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(
                2,
                cli.main(
                    [
                        "--profile",
                        "changed",
                        "--base",
                        "HEAD",
                        "--stage",
                        "publish",
                        "--plan",
                    ]
                ),
            )
            select.assert_not_called()

    def test_execution_waits_for_selected_prerequisites_and_propagates_failure(
        self,
    ) -> None:
        cli = cli_owner()
        selected = ("document-contract-all",)
        plan = SimpleNamespace(
            input="worktree",
            base="HEAD",
            resolved_base="fixture",
            fallback_profile=None,
            changed_paths=("docs/03.specs/0999-fixture/spec.md",),
            members=selected,
            reasons=("fixture",),
            required_tools=(),
        )
        events: list[str] = []

        def prerequisite(members: tuple[str, ...]) -> int:
            self.assertEqual(selected, members)
            events.append("prerequisite")
            return 1

        def runner(members: tuple[str, ...], **_kwargs: object) -> int:
            self.assertEqual(selected, members)
            events.append("member")
            return 7

        with (
            patch.object(cli, "select_impact", return_value=plan),
            patch.object(cli.profiles, "check_selected_prerequisites", prerequisite),
            patch.object(cli.profiles, "run_selected_members", runner),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            status = cli.main(["--profile", "changed", "--base", "HEAD"])
        self.assertEqual(1, status)
        self.assertEqual(["prerequisite"], events)

        def ready(_members: tuple[str, ...]) -> int:
            events.append("ready")
            return 0

        with (
            patch.object(cli, "select_impact", return_value=plan),
            patch.object(cli.profiles, "check_selected_prerequisites", ready),
            patch.object(cli.profiles, "run_selected_members", runner),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            status = cli.main(["--profile", "changed", "--base", "HEAD"])
        self.assertEqual(7, status)
        self.assertEqual(["prerequisite", "ready", "member"], events)

    def test_author_fallback_requires_optional_leaf_tools_and_full_schema(self) -> None:
        cli = cli_owner()
        plan = SimpleNamespace(
            input="worktree",
            base="HEAD",
            resolved_base="fixture",
            fallback_profile="full",
            changed_paths=("scripts/validation/new-check.py",),
            members=("yaml-lint", "contract-tests"),
            reasons=("implementation fallback",),
            required_tools=(),
        )
        with (
            patch.object(cli, "select_impact", return_value=plan),
            patch.object(cli.profiles, "check_prerequisites", return_value=0) as full,
            patch.object(
                cli.profiles, "check_selected_prerequisites", return_value=1
            ) as selected,
            patch.object(cli.profiles, "run_selected_members") as runner,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            status = cli.main(["--profile", "changed", "--base", "HEAD"])
        self.assertEqual(1, status)
        full.assert_called_once_with("full")
        selected.assert_called_once_with(plan.members)
        runner.assert_not_called()

    def test_missing_and_unresolvable_base_fail_without_execution(self) -> None:
        cli = cli_owner()
        for arguments, expected in (
            (["--profile", "changed", "--plan"], 2),
            (["--profile", "changed", "--base", "missing-ref", "--plan"], 1),
        ):
            with (
                self.subTest(arguments=arguments),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(expected, cli.main(arguments))

    def test_text_plan_and_repeated_format_boundary(self) -> None:
        cli = cli_owner()
        output = io.StringIO()
        errors = io.StringIO()
        with (
            patch.object(cli, "select_impact", return_value=_selected_plan()) as select,
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(errors),
        ):
            status = cli.main(
                ["--profile", "changed", "--base", "HEAD", "--plan", "--format", "text"]
            )
        self.assertEqual(0, status, errors.getvalue())
        select.assert_called_once_with("HEAD")
        self.assertIn("validation input: worktree", output.getvalue())
        self.assertIn("selected leaves:", output.getvalue())
        self.assertIn("document-contract-all", output.getvalue())

        output = io.StringIO()
        errors = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            status = cli.main(
                [
                    "--profile",
                    "changed",
                    "--base",
                    "HEAD",
                    "--plan",
                    "--format",
                    "text",
                    "--format",
                    "json",
                ]
            )
        self.assertEqual(2, status)
        self.assertEqual("", output.getvalue())
        self.assertIn("duplicate", errors.getvalue())

    def test_json_plan_does_not_execute_prerequisites_or_members(self) -> None:
        cli = cli_owner()
        calls: list[str] = []

        def check(_profile: str) -> int:
            calls.append("prerequisite")
            return 97

        def run(_profile: str, **_kwargs: object) -> int:
            calls.append("member")
            return 98

        stdout = io.StringIO()
        stderr = io.StringIO()

        def forbidden(*_args: object, **_kwargs: object) -> int:
            raise AssertionError("planning executed a prerequisite or member")

        with (
            patch.object(cli, "select_impact", return_value=_selected_plan()) as select,
            patch.object(cli.profiles, "check_prerequisites", forbidden),
            patch.object(cli.profiles, "check_selected_prerequisites", forbidden),
            patch.object(cli.profiles, "run_selected_members", forbidden),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            status = cli.main(
                [
                    "--profile",
                    "changed",
                    "--base",
                    "HEAD",
                    "--plan",
                    "--format",
                    "json",
                ],
                prerequisite_checker=check,
                profile_runner=run,
            )

        self.assertEqual(0, status, stderr.getvalue())
        select.assert_called_once_with("HEAD")
        self.assertEqual([], calls)
        plan = json.loads(stdout.getvalue())
        self.assertEqual("HEAD", plan["base"])
        self.assertEqual("worktree", plan["input"])
        self.assertEqual(["document-contract-all"], plan["members"])
        self.assertIsInstance(plan["changed_paths"], list)
        self.assertIsInstance(plan["members"], list)
        self.assertIsInstance(plan["fallback"], bool)
        self.assertIsInstance(plan["required_tools"], list)
        self.assertEqual("", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
