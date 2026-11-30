#!/usr/bin/env python3
"""Verify the validation surface layout the profiles depend on."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import ast
import unittest

from tests.template_contract.support.profile_support import *  # noqa: F401,F403


class ValidationSurfaceTests(unittest.TestCase):
    def _run_ws_with_dispatch_spy(
        self, arguments: list[str]
    ) -> subprocess.CompletedProcess:
        # Intercept mutating children, while executing the real public dispatcher.
        spy = """
bash() { printf '%s\\n' bash "$@"; return 17; }
python3() { printf '%s\\n' python3 "$@"; return 17; }
export -f bash python3
/bin/bash "$@"
"""
        return subprocess.run(
            ["/bin/bash", "-c", spy, "probe", str(WS), *arguments],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_ws_rejects_invalid_arguments_before_dispatch(self) -> None:
        cases = [
            (["not-a-command"], "unknown workspace command"),
            ([""], "unknown workspace command"),
            (["unknown\nargument"], "unknown workspace command"),
            (["format", "--check"], "unexpected workspace argument"),
            (["format", "--help"], "unexpected workspace argument"),
            (["docs", "build", "extra"], "unexpected workspace argument"),
            (["docs", "unknown"], "docs accepts only build or serve"),
            (["docs", ""], "docs accepts only build or serve"),
        ]
        for command in (
            "setup",
            "format",
            "validate-derived",
            "intelligence",
            "sbom",
            "help",
            "-h",
            "--help",
        ):
            cases.append(([command, "extra"], "unexpected workspace argument"))
        for arguments, diagnostic in cases:
            with self.subTest(arguments=arguments):
                result = self._run_ws_with_dispatch_spy(arguments)
                self.assertEqual(2, result.returncode, result.stdout + result.stderr)
                self.assertEqual("", result.stdout)
                self.assertEqual(f"ERROR: {diagnostic}\n", result.stderr)

    def test_ws_help_never_dispatches(self) -> None:
        for arguments in ([], ["help"], ["-h"], ["--help"]):
            with self.subTest(arguments=arguments):
                result = self._run_ws_with_dispatch_spy(arguments)
                self.assertEqual(0, result.returncode)
                self.assertTrue(
                    result.stdout.startswith("Usage: ws <command> [args]\n")
                )
                self.assertNotIn(str(ROOT), result.stdout)
                self.assertEqual("", result.stderr)

    def test_ws_preserves_accepted_arguments_and_child_failure(self) -> None:
        cases = (
            (
                ["validate", "--profile", "task"],
                "python3",
                "validation/cli.py",
                ["--profile", "task"],
            ),
            (
                ["validate-distribution", "--strict"],
                "python3",
                "validation/workspace.py",
                ["template-distribution", "--strict"],
            ),
            (
                ["release-prep", "--output-dir", "directory with spaces"],
                "bash",
                "setup/prepare-release-template.sh",
                ["--output-dir", "directory with spaces"],
            ),
            (
                ["bootstrap", "--name", "quoted value"],
                "bash",
                "setup/bootstrap-project.sh",
                ["--name", "quoted value"],
            ),
            (
                ["dispatch", "--role", "qa-inspector"],
                "bash",
                "harness/dispatch-subagent.sh",
                ["--role", "qa-inspector"],
            ),
            (["docs"], "bash", "docs/build-docs.sh", ["build"]),
            (["docs", "build"], "bash", "docs/build-docs.sh", ["build"]),
            (["docs", "serve"], "bash", "docs/build-docs.sh", ["serve"]),
        )
        for arguments, executable, target, forwarded in cases:
            with self.subTest(arguments=arguments):
                result = self._run_ws_with_dispatch_spy(arguments)
                self.assertEqual(17, result.returncode, result.stdout + result.stderr)
                self.assertEqual(
                    [executable, str(ROOT / "scripts" / target), *forwarded],
                    result.stdout.splitlines(),
                )
                self.assertEqual("", result.stderr)

    def test_cli_default_and_named_profiles_render_exact_headers(self) -> None:
        cli = cli_owner()
        cases = (([], "full"), (["--profile", "fast"], "fast"))
        for arguments, expected_profile in cases:
            with self.subTest(arguments=arguments):
                observed: list[str] = []
                checked: list[str] = []
                stdout = io.StringIO()
                stderr = io.StringIO()

                def runner(
                    profile: str, *, before_member: Callable[[str], None]
                ) -> int:
                    observed.append(profile)
                    before_member("fixture-member")
                    return 0

                def checker(profile: str) -> int:
                    checked.append(profile)
                    return 0

                with (
                    contextlib.redirect_stdout(stdout),
                    contextlib.redirect_stderr(stderr),
                ):
                    status = cli.main(
                        arguments,
                        profile_runner=runner,
                        prerequisite_checker=checker,
                    )

                self.assertEqual(0, status)
                self.assertEqual([expected_profile], checked)
                self.assertEqual([expected_profile], observed)
                self.assertEqual(
                    f"=== validation profile: {expected_profile} / fixture-member ===\n",
                    stdout.getvalue(),
                )
                self.assertEqual("", stderr.getvalue())

    def test_cli_usage_errors_return_two_without_member_execution(self) -> None:
        cli = cli_owner()
        cases = (
            (["--profile"], "ERROR: --profile requires a profile name\n"),
            (["--profile", "unknown"], "ERROR: unknown validation profile\n"),
            (["unexpected"], "ERROR: unknown validate argument\n"),
            (["--profile", "fast", "extra"], "ERROR: unknown validate argument\n"),
        )
        for arguments, expected_error in cases:
            with self.subTest(arguments=arguments):
                executed: list[str] = []
                checked: list[str] = []
                stdout = io.StringIO()
                stderr = io.StringIO()

                def runner(profile: str, **_kwargs: object) -> int:
                    executed.append(profile)
                    return 0

                def checker(profile: str) -> int:
                    checked.append(profile)
                    return 1

                with (
                    contextlib.redirect_stdout(stdout),
                    contextlib.redirect_stderr(stderr),
                ):
                    status = cli.main(
                        arguments,
                        profile_runner=runner,
                        prerequisite_checker=checker,
                    )

                self.assertEqual(2, status)
                self.assertEqual([], checked)
                self.assertEqual([], executed)
                self.assertEqual("", stdout.getvalue())
                self.assertEqual(expected_error, stderr.getvalue())

    def test_cli_usage_errors_do_not_reflect_hostile_tokens(self) -> None:
        cli = cli_owner()
        hostile = "ghp_0123456789abcdef\n\x1b[31m\x00"
        cases = (
            ([hostile], "ERROR: unknown validate argument\n"),
            (["--profile", hostile], "ERROR: unknown validation profile\n"),
            (["--profile", "fast", hostile], "ERROR: unknown validate argument\n"),
        )
        for arguments, expected in cases:
            with self.subTest(arguments=arguments):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    status = cli.main(arguments)
                self.assertEqual(2, status)
                self.assertEqual(expected, stderr.getvalue())
                self.assertNotIn("ghp_", stderr.getvalue())
                self.assertNotIn("\x1b", stderr.getvalue())

    def test_ws_basename_invocation_works_without_external_dirname(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fake_bin = Path(directory)
            for name, target in (
                ("git", shutil.which("git")),
                ("python3", sys.executable),
            ):
                self.assertIsNotNone(target)
                (fake_bin / name).symlink_to(str(target))
            result = subprocess.run(
                ["/bin/bash", "ws.sh", "validate", "--profile", "unknown"],
                cwd=WS.parent,
                env={**os.environ, "PATH": str(fake_bin)},
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertEqual(2, result.returncode, result.stdout + result.stderr)
        self.assertEqual("ERROR: unknown validation profile\n", result.stderr)
        self.assertNotIn("Not a directory", result.stderr)

    def test_failed_prerequisite_stops_before_member_headers_or_execution(self) -> None:
        cli = cli_owner()
        events: list[tuple[str, str]] = []
        stdout = io.StringIO()

        def checker(profile: str) -> int:
            events.append(("check", profile))
            return 1

        def runner(profile: str, **_kwargs: object) -> int:
            events.append(("run", profile))
            return 0

        with contextlib.redirect_stdout(stdout):
            status = cli.main(
                ["--profile", "fast"],
                profile_runner=runner,
                prerequisite_checker=checker,
            )

        self.assertEqual(1, status)
        self.assertEqual([("check", "fast")], events)
        self.assertNotIn("validation profile:", stdout.getvalue())

    def test_contract_tests_live_only_in_semantic_families(self) -> None:
        test_files = sorted(TEST_ROOT.glob("*/test_*.py"))
        family_directories = {
            path
            for path in TEST_ROOT.iterdir()
            if path.is_dir()
            and path != SUPPORT_DIR
            and (path / "__init__.py").is_file()
        }

        self.assertTrue(test_files)
        self.assertEqual(
            family_directories,
            {path.parent for path in test_files},
        )
        self.assertEqual(
            [],
            sorted(TEST_ROOT.glob("test_*.py")),
        )
        self.assertTrue((TEST_ROOT / "__init__.py").is_file())
        self.assertTrue(
            all(
                (directory / "__init__.py").is_file()
                for directory in family_directories
            )
        )

    def test_support_modules_hold_no_test_class(self) -> None:
        """A test class in a support module stops running without failing.

        Discovery collects `test_*.py` only, so a class that lands in a
        `*_support.py` module is silently dropped from every profile.
        """

        stranded: list[str] = []
        for path in sorted(SUPPORT_DIR.glob("*_support.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:
                if not isinstance(node, ast.ClassDef):
                    continue
                if any(
                    isinstance(item, ast.FunctionDef) and item.name.startswith("test_")
                    for item in node.body
                ):
                    stranded.append(f"{path.name}::{node.name}")
        self.assertEqual([], stranded)


if __name__ == "__main__":
    unittest.main()
