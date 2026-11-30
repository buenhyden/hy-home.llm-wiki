"""Validate declared application versions without pinning CI tool versions."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

VALIDATION = Path(__file__).resolve().parents[3] / "scripts/validation"
sys.path.insert(0, str(VALIDATION))
import workspace_version_drift as drift


class WorkspaceVersionDriftTests(unittest.TestCase):
    def run_validator(self, root: Path, app: Path) -> tuple[int, str]:
        output = io.StringIO()
        with (
            mock.patch.object(drift, "ROOT", root),
            mock.patch.object(drift, "active_stack_roots", return_value=(app,)),
            contextlib.redirect_stdout(output),
        ):
            result = drift.main()
        return result, output.getvalue()

    def test_compatible_application_declarations_allow_newer_ci_tools(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / "app"
            app.mkdir()
            workflow = root / ".github/workflows/ci.yml"
            workflow.parent.mkdir(parents=True)
            workflow.write_text(
                "steps:\n"
                "  - uses: actions/setup-node@v4\n"
                "    with:\n"
                "      node-version: '22'\n"
                "  - uses: actions/setup-python@v5\n"
                "    with:\n"
                "      python-version: '3.11'\n",
                encoding="utf-8",
            )
            (app / "package.json").write_text(
                json.dumps({"version": "1.2.3", "engines": {"node": ">=20"}}),
                encoding="utf-8",
            )
            (app / "package-lock.json").write_text(
                json.dumps(
                    {"version": "1.2.3", "packages": {"": {"version": "1.2.3"}}}
                ),
                encoding="utf-8",
            )
            (app / "pyproject.toml").write_text(
                '[project]\nrequires-python = ">=3.10"\n', encoding="utf-8"
            )
            result, output = self.run_validator(root, app)
        self.assertEqual(0, result, output)

    def test_manifest_and_lock_versions_must_agree(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / "app"
            app.mkdir()
            (app / "package.json").write_text('{"version":"1.2.3"}', encoding="utf-8")
            lock = app / "package-lock.json"
            lock.write_text('{"version":"2.0.0"}', encoding="utf-8")
            result, output = self.run_validator(root, app)
            self.assertEqual(1, result)
            self.assertIn("package version `2.0.0` does not match", output)

            lock.write_text('{"version":"1.2.3"}', encoding="utf-8")
            result, output = self.run_validator(root, app)
            self.assertEqual(0, result, output)

            lock.unlink()
            result, output = self.run_validator(root, app)
            self.assertEqual(1, result)
            self.assertIn("requires package-lock.json", output)

    def test_malformed_manifest_and_unpinned_docker_base_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / "app"
            app.mkdir()
            manifest = app / "package.json"
            manifest.write_text("{", encoding="utf-8")
            result, output = self.run_validator(root, app)
            self.assertEqual(1, result)
            self.assertIn("JSON parse failed", output)

            manifest.unlink()
            docker = app / "Dockerfile"
            docker.write_text("FROM python:latest\n", encoding="utf-8")
            result, output = self.run_validator(root, app)
            self.assertEqual(1, result)
            self.assertIn("explicit non-latest tag", output)

            docker.write_text("FROM python:3.12-slim\n", encoding="utf-8")
            result, output = self.run_validator(root, app)
            self.assertEqual(0, result, output)


if __name__ == "__main__":
    unittest.main()
