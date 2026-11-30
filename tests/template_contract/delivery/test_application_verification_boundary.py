#!/usr/bin/env python3
"""One site measures coverage, and the application verifier is not that site."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]

PRE_COMMIT = ROOT / ".pre-commit-config.yaml"
PREPARE_COVERAGE = ROOT / ".github/checks/prepare-coverage.sh"
DISCOVERY = ROOT / "scripts/lib/stack-discovery.sh"
WORKFLOW = ROOT / ".github/workflows/ci-global.yml"

HOOK_ID = "verify-application"
COVERAGE_SCRIPT = "test:coverage"

# The verifier and the coverage step are reached by the same push and
# pull_request events, so a producer in each one measures the same commit
# twice. Invocations are recorded rather than run: the assertion is how many
# times a producer was called, which a real install would make slow and
# network-dependent without making it more exact.
NPM_STUB = """#!/bin/sh
printf '%s\\n' "$*" >> "$APPLICATION_TEST_CALLS"
exit 0
"""


def _hook_entry() -> str:
    """Read the verifier the enforcement point actually declares."""

    config = yaml.safe_load(PRE_COMMIT.read_text("utf-8"))
    for repository in config["repos"]:
        for hook in repository.get("hooks", []):
            if hook.get("id") == HOOK_ID:
                return hook["entry"]
    raise AssertionError(f"{HOOK_ID} is not declared in {PRE_COMMIT.name}")


class ApplicationVerificationBoundaryTests(unittest.TestCase):
    def test_manual_verifier_fails_when_active_local_prerequisite_is_missing(
        self,
    ) -> None:
        """A local manual application check cannot report PASS after skipping work."""
        for lockfile, missing in (
            ("package-lock.json", "npm"),
            ("pnpm-lock.yaml", "corepack"),
            ("yarn.lock", "corepack"),
        ):
            with (
                self.subTest(lockfile=lockfile),
                tempfile.TemporaryDirectory() as directory,
            ):
                root, stub_dir, calls = self._workspace(directory)
                (stub_dir / "npm").unlink()
                for binary in ("bash", "find", "python3"):
                    target = shutil.which(binary)
                    assert target is not None
                    (stub_dir / binary).symlink_to(target)
                package = root / "service"
                package.mkdir()
                (package / "package.json").write_text(
                    json.dumps({"scripts": {"test": "true"}}), encoding="utf-8"
                )
                (package / lockfile).write_text("{}\n", encoding="utf-8")
                environment = {
                    **os.environ,
                    "PATH": str(stub_dir),
                    "APPLICATION_TEST_CALLS": str(calls),
                    "CI": "false",
                }
                result = subprocess.run(
                    ["/bin/bash", "-c", _hook_entry()],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    env=environment,
                    check=False,
                )
                self.assertEqual(1, result.returncode, result.stdout + result.stderr)
                self.assertIn(missing, result.stdout + result.stderr)
                self.assertEqual([], self._invocations(calls))

    def test_manual_verifier_fails_without_local_dependencies_but_empty_stack_passes(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            environment = {
                **os.environ,
                "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
                "APPLICATION_TEST_CALLS": str(calls),
                "CI": "false",
            }
            command = ["bash", "-c", _hook_entry()]
            absent = subprocess.run(
                command,
                cwd=root,
                capture_output=True,
                text=True,
                env=environment,
                check=False,
            )
            self.assertEqual(0, absent.returncode, absent.stdout + absent.stderr)
            self._package(root, "service", {"test": "true"})
            active = subprocess.run(
                command,
                cwd=root,
                capture_output=True,
                text=True,
                env=environment,
                check=False,
            )
            self.assertEqual(1, active.returncode, active.stdout + active.stderr)
            self.assertIn("node_modules", active.stdout + active.stderr)
            self.assertEqual([], self._invocations(calls))

    """Bind each observation in CI to the single job that owns it."""

    def test_application_verifier_is_manually_invoked_by_pr_quality_job(self) -> None:
        config = yaml.safe_load(PRE_COMMIT.read_text("utf-8"))
        hooks = [
            hook
            for repository in config["repos"]
            for hook in repository.get("hooks", [])
            if hook.get("id") == HOOK_ID
        ]
        self.assertEqual(1, len(hooks))
        self.assertEqual(["manual"], hooks[0]["stages"])
        workflow = yaml.safe_load(WORKFLOW.read_text("utf-8"))
        events = workflow.get("on", workflow.get(True))
        self.assertEqual(["pull_request"], list(events))
        callers = [
            (job_id, step.get("run", ""))
            for job_id, job in workflow["jobs"].items()
            for step in job["steps"]
            if "pre-commit run verify-application" in step.get("run", "")
        ]
        self.assertEqual(
            [
                (
                    "pre-commit",
                    "pre-commit run verify-application --hook-stage manual --all-files",
                )
            ],
            callers,
        )

    def _workspace(self, directory: str) -> tuple[Path, Path, Path]:
        root = Path(directory)
        (root / "scripts/lib").mkdir(parents=True)
        (root / "scripts/lib/stack-discovery.sh").write_text(
            DISCOVERY.read_text("utf-8"), encoding="utf-8"
        )
        stub_dir = root / "stub"
        stub_dir.mkdir()
        npm = stub_dir / "npm"
        npm.write_text(NPM_STUB, encoding="utf-8")
        npm.chmod(0o755)
        calls = root / "calls.txt"
        calls.touch()
        return root, stub_dir, calls

    def _package(self, root: Path, name: str, scripts: dict[str, str]) -> None:
        package = root / name
        package.mkdir(parents=True, exist_ok=True)
        (package / "package.json").write_text(
            json.dumps({"name": name, "scripts": scripts}), encoding="utf-8"
        )
        (package / "package-lock.json").write_text("{}", encoding="utf-8")

    def _verify(
        self, root: Path, stub_dir: Path, calls: Path
    ) -> subprocess.CompletedProcess[str]:
        environment = {
            **os.environ,
            "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
            "APPLICATION_TEST_CALLS": str(calls),
            "CI": "true",
        }
        return subprocess.run(
            ["bash", "-c", _hook_entry()],
            cwd=root,
            capture_output=True,
            text=True,
            env=environment,
            check=False,
        )

    def _invocations(self, calls: Path) -> list[str]:
        return [line for line in calls.read_text("utf-8").splitlines() if line.strip()]

    def test_the_verifier_runs_the_tests_without_measuring_them(self) -> None:
        """The measurement the coverage job enforces was produced twice.

        The verifier ran `test:coverage` for every package declaring it, and
        the `test-coverage` job installed and ran the same script again on the
        same commit. Only the second report is enforced, so the first full test
        run was discarded.
        """

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            self._package(
                root,
                "app",
                {
                    "lint": "eslint .",
                    "test": "vitest run",
                    COVERAGE_SCRIPT: "vitest --coverage",
                },
            )
            result = self._verify(root, stub_dir, calls)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(["ci", "run lint", "run test"], self._invocations(calls))

    def test_a_package_measured_elsewhere_needs_no_verification_here(self) -> None:
        """Nothing this hook owns is declared, so it installs nothing."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            self._package(root, "app", {COVERAGE_SCRIPT: "vitest --coverage"})
            result = self._verify(root, stub_dir, calls)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual([], self._invocations(calls))

    def test_the_verifier_still_runs_what_it_owns(self) -> None:
        """Removing the producer must not remove lint, typecheck, or test."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            self._package(
                root,
                "app",
                {"lint": "eslint .", "typecheck": "tsc --noEmit", "test": "vitest run"},
            )
            result = self._verify(root, stub_dir, calls)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(
                ["ci", "run lint", "run typecheck", "run test"],
                self._invocations(calls),
            )

    def test_the_coverage_step_remains_the_producer(self) -> None:
        """The measurement is moved to one owner, not removed from both."""

        self.assertIn(COVERAGE_SCRIPT, PREPARE_COVERAGE.read_text("utf-8"))
        # The contract is that the verifier does not run the script, not that
        # it never names it: the entry documents the owner it defers to.
        executable = "\n".join(
            line
            for line in _hook_entry().splitlines()
            if not line.lstrip().startswith("#")
        )
        self.assertNotIn(COVERAGE_SCRIPT, executable)

    def test_both_owners_are_reached_by_the_same_events(self) -> None:
        """A single owner is only sufficient while that owner still runs."""

        workflow = yaml.safe_load(WORKFLOW.read_text("utf-8"))
        jobs = workflow["jobs"]
        self.assertIn("test-coverage", jobs)
        self.assertEqual("${{ always() }}", jobs["test-coverage"]["if"])
        steps = jobs["test-coverage"]["steps"]
        self.assertTrue(
            any("prepare-coverage.sh" in step.get("run", "") for step in steps),
            "the coverage job must still invoke the producer",
        )


if __name__ == "__main__":
    unittest.main()
