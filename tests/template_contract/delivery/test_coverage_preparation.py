#!/usr/bin/env python3
"""One producer measures a run, and one report answers for it."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

PREPARE = ROOT / ".github/checks/prepare-coverage.sh"
DISCOVERY = ROOT / "scripts/lib/stack-discovery.sh"

REPORT = "<coverage><lines/></coverage>\n"

# `npm ci` and `npm run test:coverage` are recorded rather than run. The
# assertion is how many times a producer was invoked, which a real install
# would make slow and network-dependent without making it more exact.
NPM_STUB = """#!/bin/sh
printf '%s\\n' "$*" >> "$COVERAGE_TEST_CALLS"
if [ "$1" = run ] && [ -n "$COVERAGE_TEST_WRITE" ]; then
  mkdir -p coverage && printf '%s' "$COVERAGE_TEST_WRITE" > coverage/coverage.xml
fi
exit 0
"""


class CoveragePreparationTests(unittest.TestCase):
    """Bind the preparation step to the producer and report it may accept."""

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

    def _package(self, root: Path, name: str) -> None:
        package = root / name
        package.mkdir(parents=True, exist_ok=True)
        (package / "package.json").write_text(
            json.dumps(
                {"name": name, "scripts": {"test:coverage": "vitest --coverage"}}
            ),
            encoding="utf-8",
        )
        (package / "package-lock.json").write_text("{}", encoding="utf-8")

    def _run(
        self, root: Path, stub_dir: Path, calls: Path, **extra: str
    ) -> subprocess.CompletedProcess[str]:
        environment = {
            **os.environ,
            "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
            "COVERAGE_TEST_CALLS": str(calls),
            "CI": "true",
            **extra,
        }
        environment.pop("COVERAGE_COMMAND", None)
        environment.update(
            {key: value for key, value in extra.items() if value is not None}
        )
        return subprocess.run(
            ["bash", str(PREPARE), "coverage/coverage.xml"],
            cwd=root,
            capture_output=True,
            text=True,
            env=environment,
            check=False,
        )

    def test_an_explicit_command_is_the_only_producer(self) -> None:
        """A declared command and automatic discovery ran the same tests twice.

        `COVERAGE_COMMAND` ran first and the JavaScript path then installed and
        re-ran `test:coverage` for every package that declares it.
        """

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            self._package(root, "app")
            result = self._run(
                root,
                stub_dir,
                calls,
                COVERAGE_COMMAND=(
                    "mkdir -p coverage && printf '%s' "
                    f"'{REPORT.strip()}' > coverage/coverage.xml"
                ),
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual("", calls.read_text("utf-8").strip())
            self.assertIn("COVERAGE_COMMAND owns this run", result.stdout)

    def test_without_an_explicit_command_the_package_producer_runs_once(self) -> None:
        """The automatic path is still the producer when nothing else claims it."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            self._package(root, "app")
            self._run(root, stub_dir, calls)
            invocations = [
                line for line in calls.read_text("utf-8").splitlines() if line.strip()
            ]
            self.assertEqual(["ci", "run test:coverage"], invocations)

    def test_several_generated_reports_are_refused_rather_than_ranked(self) -> None:
        """Traversal order is not a ranking.

        The step adopted whichever report `find` reached first, so with more
        than one package the artifact that represented the project depended on
        directory order.
        """

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            for name in ("alpha", "beta"):
                self._package(root, name)
            result = self._run(root, stub_dir, calls, COVERAGE_TEST_WRITE=REPORT)
            self.assertNotEqual(0, result.returncode)
            self.assertIn("2 generated reports", result.stderr)
            self.assertIn("alpha/coverage/coverage.xml", result.stderr)
            self.assertIn("beta/coverage/coverage.xml", result.stderr)
            self.assertFalse((root / "coverage/coverage.xml").exists())

    def test_a_single_generated_report_is_adopted(self) -> None:
        """The refusal above is the ambiguity, not the adoption path itself."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            self._package(root, "alpha")
            result = self._run(root, stub_dir, calls, COVERAGE_TEST_WRITE=REPORT)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(
                REPORT, (root / "coverage/coverage.xml").read_text("utf-8")
            )

    def test_a_report_left_by_an_earlier_run_is_not_adopted(self) -> None:
        """An ignored report from before this run is not this run's measurement."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            (root / "alpha/coverage").mkdir(parents=True)
            stale = root / "alpha/coverage/coverage.xml"
            stale.write_text(REPORT, encoding="utf-8")
            os.utime(stale, (1, 1))
            result = self._run(root, stub_dir, calls)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("No generated coverage artifact found", result.stdout)
            self.assertFalse((root / "coverage/coverage.xml").exists())

    def test_a_fresh_report_is_adopted_beside_a_stale_one(self) -> None:
        """Without the run filter, the stale report made this ambiguous."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            (root / "alpha/coverage").mkdir(parents=True)
            stale = root / "alpha/coverage/coverage.xml"
            stale.write_text("<coverage stale/>\n", encoding="utf-8")
            os.utime(stale, (1, 1))
            self._package(root, "beta")
            result = self._run(root, stub_dir, calls, COVERAGE_TEST_WRITE=REPORT)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("beta/coverage/coverage.xml", result.stdout)
            self.assertEqual(
                REPORT, (root / "coverage/coverage.xml").read_text("utf-8")
            )

    def test_no_report_reports_absence_without_failing_the_step(self) -> None:
        """Enforcement belongs to check-coverage.sh, which reads the contract."""

        with tempfile.TemporaryDirectory() as directory:
            root, stub_dir, calls = self._workspace(directory)
            result = self._run(root, stub_dir, calls)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("No generated coverage artifact found", result.stdout)


if __name__ == "__main__":
    unittest.main()
