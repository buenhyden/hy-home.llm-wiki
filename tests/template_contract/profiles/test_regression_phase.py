"""Keep live-surface validation distinct from explicit regression execution."""

from __future__ import annotations

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.validation import runtime_boundaries
from tests.template_contract.support.profile_support import cli_owner, profile_owner


class RegressionPhaseTests(unittest.TestCase):
    def test_default_full_is_current_surface_and_regression_is_explicit(self) -> None:
        owner = profile_owner()
        self.assertNotIn("contract-tests", owner.PROFILES["full"])
        self.assertEqual(("contract-tests",), owner.PROFILES["regression"])
        self.assertIn("document-contract-all", owner.PROFILES["full"])
        self.assertIn("doc-readiness", owner.PROFILES["full"])

    def test_task_has_one_tdd_evidence_owner(self) -> None:
        members = profile_owner().PROFILES["task"]
        self.assertIn("doc-readiness", members)
        self.assertNotIn("tdd-coverage", members)

    def test_regression_requires_explicit_cli_selection(self) -> None:
        seen: list[str] = []

        def run(profile: str, **_: object) -> int:
            seen.append(profile)
            return 0

        cli = cli_owner()
        self.assertEqual(
            0,
            cli.main([], profile_runner=run, prerequisite_checker=lambda _: 0),
        )
        self.assertEqual(
            0,
            cli.main(
                ["--profile", "regression"],
                profile_runner=run,
                prerequisite_checker=lambda _: 0,
            ),
        )
        self.assertEqual(["full", "regression"], seen)

    def test_task_and_full_keep_common_authority_harness_owner(self) -> None:
        owner = profile_owner()
        for profile in ("task", "full"):
            with self.subTest(profile=profile):
                self.assertIn("harness-contract", owner.PROFILES[profile])

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            authority = root / ".agents"
            authority.mkdir()
            for name in (
                "evaluations",
                "governance",
                "knowledge",
                "prompts",
                "roles",
                "skills",
            ):
                (authority / name).mkdir()
            output = io.StringIO()
            with (
                mock.patch.object(runtime_boundaries.runtime_scan, "ROOT", root),
                contextlib.redirect_stdout(output),
            ):
                status = runtime_boundaries.validate_harness_contract()
        self.assertEqual(1, status)
        self.assertIn(
            "common authority required entry missing: .agents/README.md",
            output.getvalue(),
        )

    def test_regression_requires_pinned_yaml_before_execution(self) -> None:
        owner = profile_owner()
        for observed in (None, "0.0.0"):
            with self.subTest(observed=observed):
                error = io.StringIO()
                with (
                    mock.patch.object(owner, "required_binaries", return_value=()),
                    mock.patch.object(
                        owner,
                        "load_identity",
                        return_value=SimpleNamespace(workspace_mode="template"),
                    ),
                    mock.patch.object(
                        owner,
                        "_jsonschema_version",
                        return_value=owner.JSONSCHEMA_VERSION,
                    ),
                    mock.patch.object(owner, "_pyyaml_version", return_value=observed),
                    contextlib.redirect_stderr(error),
                ):
                    status = owner.check_prerequisites("regression")
                self.assertEqual(1, status)
                self.assertIn("PyYAML", error.getvalue())
        with (
            mock.patch.object(owner, "required_binaries", return_value=()),
            mock.patch.object(
                owner,
                "load_identity",
                return_value=SimpleNamespace(workspace_mode="template"),
            ),
            mock.patch.object(
                owner,
                "_jsonschema_version",
                return_value=owner.JSONSCHEMA_VERSION,
            ),
            mock.patch.object(
                owner, "_pyyaml_version", return_value=owner.PYYAML_VERSION
            ),
        ):
            self.assertEqual(0, owner.check_prerequisites("regression"))


if __name__ == "__main__":
    unittest.main()
