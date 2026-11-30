#!/usr/bin/env python3
"""Verify the script inventory and owner parity contracts."""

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


class WorkspaceOwnerParityTests(unittest.TestCase):
    def test_script_inventory_has_no_manual_ws_command_inventory(self) -> None:
        source = (ROOT / "scripts/validation/workspace_inventory.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("EXPECTED_WS_COMMANDS", source)

    def test_script_inventory_detects_help_case_drift_from_derived_sets(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            ws = root / "scripts/ws.sh"
            mutated, replacements = re.subn(
                r'(?m)^\s*echo "  [a-z][a-z0-9-]*\s+-[^\n]*\n',
                "",
                ws.read_text(encoding="utf-8"),
                count=1,
            )
            self.assertEqual(1, replacements)
            ws.write_text(mutated, encoding="utf-8")

            result = run(
                [
                    sys.executable,
                    "scripts/validation/workspace.py",
                    "script-inventory",
                ],
                cwd=root,
            )

            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("scripts/ws.sh help/case command drift", result.stdout)

    def test_container_discovery_excludes_a_dockerfile_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            root.mkdir()
            outside = Path(directory) / "outside.Dockerfile"
            outside.write_text("FROM external.invalid/image:1\n", encoding="utf-8")
            (root / "Dockerfile").symlink_to(outside)

            self.assertEqual([], workspace_containers._active_dockerfiles(root))

    def test_distribution_excludes_a_symlinked_top_level_search_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            root.mkdir()
            outside = Path(directory) / "outside-requirements"
            outside.mkdir()
            (outside / "external-secret-name.md").write_text(
                "external content must not be scanned\n",
                encoding="utf-8",
            )
            docs = root / "docs"
            docs.mkdir()
            (docs / "01.requirements").symlink_to(
                outside,
                target_is_directory=True,
            )

            self.assertEqual([], workspace_distribution._distribution_files(root))

    def test_active_image_requires_trivy_before_any_docker_fallback(self) -> None:
        output = io.StringIO()
        missing = FileNotFoundError(2, "No such file or directory", "docker")
        with (
            mock.patch.dict(
                os.environ,
                {"CONTAINER_IMAGES": "missing-image:v1"},
                clear=False,
            ),
            mock.patch("shutil.which", return_value=None) as which,
            mock.patch.object(
                workspace_containers,
                "_active_dockerfiles",
                return_value=[],
            ),
            mock.patch.object(
                workspace_containers.subprocess, "run", side_effect=missing
            ),
            mock.patch("sys.stdout", output),
        ):
            result = workspace_containers._containers()

        self.assertEqual(1, result)
        which.assert_called_once_with("trivy")
        self.assertIn("Trivy", output.getvalue())
        self.assertIn("FAILED", output.getvalue())

    def test_active_dockerfile_requires_trivy(self) -> None:
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dockerfile = root / "Dockerfile"
            dockerfile.write_text("FROM scratch\n", encoding="utf-8")
            with (
                mock.patch.dict(os.environ, {"CONTAINER_IMAGES": ""}, clear=False),
                mock.patch.object(workspace_containers, "ROOT", root),
                mock.patch.object(
                    workspace_containers, "_command_available", return_value=False
                ),
                mock.patch.object(workspace_containers.subprocess, "run") as execute,
                mock.patch("sys.stdout", output),
            ):
                result = workspace_containers._containers()
        self.assertEqual(1, result)
        execute.assert_not_called()
        self.assertIn("Trivy", output.getvalue())

    def test_container_config_aggregates_a_trivy_execution_race(self) -> None:
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            root.mkdir()
            dockerfile = root / "Dockerfile"
            dockerfile.write_text("FROM example.invalid/image:1\n", encoding="utf-8")
            missing = FileNotFoundError(2, "No such file or directory", "trivy")
            with (
                mock.patch.dict(
                    os.environ,
                    {"CONTAINER_IMAGES": ""},
                    clear=False,
                ),
                mock.patch.object(workspace_containers, "ROOT", root),
                mock.patch.object(
                    workspace_containers,
                    "_command_available",
                    return_value=True,
                ),
                mock.patch.object(
                    workspace_containers,
                    "_active_dockerfiles",
                    return_value=[dockerfile],
                ),
                mock.patch.object(
                    workspace_containers.subprocess,
                    "run",
                    side_effect=missing,
                ),
                mock.patch("sys.stdout", output),
            ):
                result = workspace_containers._containers()

        self.assertEqual(1, result)
        self.assertIn(
            "High-severity Dockerfile misconfiguration found in Dockerfile.",
            output.getvalue(),
        )
        self.assertIn("FAILED with 1 issues", output.getvalue())

    def test_container_image_aggregates_a_trivy_execution_race(self) -> None:
        output = io.StringIO()
        denied = PermissionError(13, "Permission denied", "trivy")
        with (
            mock.patch.dict(
                os.environ,
                {"CONTAINER_IMAGES": "race-image:v1"},
                clear=False,
            ),
            mock.patch.object(
                workspace_containers,
                "_command_available",
                return_value=True,
            ),
            mock.patch.object(
                workspace_containers,
                "_active_dockerfiles",
                return_value=[],
            ),
            mock.patch.object(
                workspace_containers.subprocess,
                "run",
                side_effect=denied,
            ),
            mock.patch("sys.stdout", output),
        ):
            result = workspace_containers._containers()

        self.assertEqual(1, result)
        self.assertIn(
            "High-severity vulnerabilities found in race-image:v1.",
            output.getvalue(),
        )
        self.assertIn("FAILED with 1 issues", output.getvalue())

    def test_stale_reference_scan_reports_a_removed_script_in_a_validator(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            owner = root / "scripts/validation/workspace.py"
            forbidden_reference = "project" + "_architect.py"
            owner.write_text(
                owner.read_text(encoding="utf-8")
                + f"\n# planted non-detector reference: {forbidden_reference}\n",
                encoding="utf-8",
            )

            result = run(
                [
                    sys.executable,
                    "scripts/validation/readiness.py",
                    "doc-readiness",
                ],
                cwd=root,
            )

            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("scripts/validation/workspace.py", result.stdout)
            self.assertIn(forbidden_reference, result.stdout)


if __name__ == "__main__":
    unittest.main()
