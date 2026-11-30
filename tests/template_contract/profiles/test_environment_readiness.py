#!/usr/bin/env python3
"""Verify environment prerequisite reporting and fixture inventory build."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import (  # noqa: F401
    WorkspacePathTestCase,
    _build_workspace,
    _fixture_inventory,
)


class EnvironmentReadinessTests(unittest.TestCase):
    def test_setup_validate_and_documentation_share_profile_prerequisites(
        self,
    ) -> None:
        setup = SETUP_ENVIRONMENT.read_text(encoding="utf-8")
        workspace_cli = WORKSPACE_CLI.read_text(encoding="utf-8")
        readiness = (ROOT / ".agents/governance/environment-readiness.md").read_text(
            encoding="utf-8"
        )
        scripts_readme = (ROOT / "scripts/README.md").read_text(encoding="utf-8")

        self.assertIn(
            'check_tool_version "pre-commit" "workflow" "4.6.2"',
            setup,
        )
        self.assertIn(
            'check_tool_version "detect-secrets-hook" "profile" "1.5.0"',
            setup,
        )
        validate_case = workspace_cli.index("  validate)\n")
        profile_dispatch = workspace_cli.index(
            '    python3 "$REPO_ROOT/scripts/validation/cli.py" "${@:2}"',
            validate_case,
        )
        self.assertNotIn(
            "check-prerequisites", workspace_cli[validate_case:profile_dispatch]
        )
        # `full` is one flat list now, so the document checks lead it directly
        # rather than through a nested `docs` profile.
        self.assertEqual("document-contract-all", validation_profile_members("full")[0])
        self.assertNotIn("contract-tests", validation_profile_members("full"))
        self.assertIn("workspace-paths", validation_profile_members("full"))
        self.assertIn(
            ("| Selected-profile validation runtime | `detect-secrets-hook` 1.5.0 |"),
            readiness,
        )
        self.assertIn("selected-profile prerequisite", scripts_readme)

    def test_setup_reports_missing_pre_commit_as_required_without_installing(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            isolated_bin = Path(directory)
            environment = {
                **os.environ,
                "PATH": path_without_pre_commit(isolated_bin),
            }

            result = run(
                [str(isolated_bin / "bash"), str(SETUP_ENVIRONMENT)],
                cwd=ROOT,
                env=environment,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn(
                "[MISSING] pre-commit: required for explicit pre-commit workflows",
                result.stdout,
            )
            self.assertIn(
                "[MISSING] detect-secrets-hook: required by task/full/release validation profiles",
                result.stdout,
            )
            self.assertNotIn("installing pre-commit", result.stdout.lower())

    def test_setup_reports_env_keys_missing_from_the_example(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run(["git", "init", "-q"], cwd=root)
            (root / "scripts/lib").mkdir(parents=True)
            shutil.copy(
                ROOT / "scripts/lib/stack-discovery.sh",
                root / "scripts/lib/stack-discovery.sh",
            )
            shutil.copy(
                ROOT / ".pre-commit-config.yaml", root / ".pre-commit-config.yaml"
            )
            (root / ".env.example").write_text(
                "# comment\nAPI_URL=\nTOKEN_NAME=\nexport REGION=\n", encoding="utf-8"
            )
            (root / ".env").write_text("API_URL=local-value\n", encoding="utf-8")
            before = (root / ".env").read_bytes()

            result = run(["bash", str(SETUP_ENVIRONMENT)], cwd=root)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("[MISSING] .env key: TOKEN_NAME", result.stdout)
            self.assertIn("[MISSING] .env key: REGION", result.stdout)
            self.assertNotIn(".env key: API_URL", result.stdout)
            self.assertNotIn("local-value", result.stdout)
            self.assertEqual(before, (root / ".env").read_bytes())

    def test_commit_path_profile_requires_no_extra_validation_binary(
        self,
    ) -> None:
        """The commit path must run on a bare toolchain.

        `fast` reads `.pre-commit-config.yaml` to learn the pinned Ruff build,
        and it no longer carries the repository-wide secret read. Neither fact
        may turn into a prerequisite: a commit that cannot run its own checks
        because an optional tool is absent pushes the work to a later point
        instead of reporting it.
        """

        with tempfile.TemporaryDirectory() as directory:
            isolated_bin = Path(directory)
            environment = {
                **os.environ,
                "PATH": path_without_pre_commit(isolated_bin),
            }

            result = run(
                [
                    str(isolated_bin / "python3"),
                    str(ROOT / "scripts/validation/profiles.py"),
                    "check-prerequisites",
                    "fast",
                ],
                cwd=ROOT,
                env=environment,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            output = result.stdout + result.stderr
            self.assertNotIn("pre-commit", output)
            self.assertNotIn(str(Path.home()), output)

    def test_task_prerequisite_names_the_scanner_and_not_pre_commit(
        self,
    ) -> None:
        """Reading a config file is not the same as requiring its tool."""

        with tempfile.TemporaryDirectory() as directory:
            isolated_bin = Path(directory)
            environment = {
                **os.environ,
                "PATH": path_without_pre_commit(isolated_bin),
            }

            result = run(
                [
                    str(isolated_bin / "python3"),
                    str(ROOT / "scripts/validation/profiles.py"),
                    "check-prerequisites",
                    "task",
                ],
                cwd=ROOT,
                env=environment,
            )

            self.assertNotEqual(0, result.returncode)
            output = result.stdout + result.stderr
            self.assertIn("detect-secrets-hook", output)
            self.assertNotIn("pre-commit is required", output)
            self.assertNotIn(str(Path.home()), output)

    def test_validate_fails_fast_when_clean_ci_path_omits_detect_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            isolated_bin = Path(directory)
            environment = {
                **os.environ,
                "PATH": path_without_detect_secrets(isolated_bin),
            }

            result = run(
                [
                    str(isolated_bin / "bash"),
                    str(WORKSPACE_CLI),
                    "validate",
                    "--profile",
                    "task",
                ],
                cwd=ROOT,
                env=environment,
            )

            self.assertNotEqual(0, result.returncode)
            output = result.stdout + result.stderr
            self.assertIn(
                "detect-secrets-hook is required by validation profile 'task'",
                output,
            )
            self.assertNotIn("mode=all validated=", output)

    def test_required_tool_versions_are_reported_without_installing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            isolated_bin = Path(directory)
            path_without_pre_commit(isolated_bin)
            stubs = {
                "detect-secrets-hook": "1.5.0\n",
                # Deliberately not the pinned version: this case proves a host
                # version that differs from the pin is reported as a mismatch.
                "pre-commit": "pre-commit 4.5.1\n",
            }
            for name, version in stubs.items():
                executable = isolated_bin / name
                executable.write_text(
                    f"#!/bin/sh\nprintf '%s' '{version}'\n", encoding="utf-8"
                )
                executable.chmod(0o755)

            result = run(
                [str(isolated_bin / "bash"), str(SETUP_ENVIRONMENT)],
                cwd=ROOT,
                env={**os.environ, "PATH": str(isolated_bin)},
            )

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("[OK] detect-secrets-hook", result.stdout)
        self.assertIn("[MISMATCH] pre-commit: expected version 4.6.2", result.stdout)
        # A mismatching host version is never also reported as satisfied. The
        # version line is matched specifically: `[OK] pre-commit hook:` in the
        # hook-activation section is a different subject.
        self.assertNotIn("[OK] pre-commit 4", result.stdout)

    def test_selected_profile_rejects_wrong_detect_secrets_version(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            isolated_bin = Path(directory)
            path_without_detect_secrets(isolated_bin)
            detector = isolated_bin / "detect-secrets-hook"
            detector.write_text("#!/bin/sh\nprintf '%s\\n' '1.6.0'\n", encoding="utf-8")
            detector.chmod(0o755)

            result = run(
                [
                    str(isolated_bin / "python3"),
                    str(ROOT / "scripts/validation/profiles.py"),
                    "check-prerequisites",
                    "task",
                ],
                cwd=ROOT,
                env={**os.environ, "PATH": str(isolated_bin)},
            )

        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertIn("detect-secrets-hook 1.5.0 is required", result.stderr)
        self.assertNotIn("1.6.0", result.stdout + result.stderr)


class WorkspaceFixtureTests(unittest.TestCase):
    def test_fixture_inventory_excludes_untracked_files_from_the_build(
        self,
    ) -> None:
        sentinel = ROOT / ".workspace-contract-untracked-sentinel"
        self.assertFalse(sentinel.exists())
        sentinel.write_text("must not enter fixture\n", encoding="utf-8")
        try:
            # The process-wide snapshot is built once and almost always predates
            # this sentinel, so copying from it would pass whatever the inventory
            # does. Re-derive against the working tree as it stands right now.
            _fixture_inventory.cache_clear()
            with tempfile.TemporaryDirectory() as directory:
                fixture = Path(directory) / "fixture"
                fixture.mkdir(parents=True, exist_ok=True)
                _build_workspace(fixture)
                self.assertTrue(
                    (fixture / "scripts/setup/bootstrap-project.sh").is_file()
                )
                self.assertFalse((fixture / sentinel.name).exists())
        finally:
            _fixture_inventory.cache_clear()
            sentinel.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
