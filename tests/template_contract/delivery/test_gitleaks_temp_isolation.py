"""Gitleaks action receives a fresh Node temp directory per CI job."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github/workflows/ci-security.yml"


class GitleaksTempIsolationTests(unittest.TestCase):
    def steps(self) -> tuple[dict, dict]:
        steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["security-audit"]["steps"]
        prepare = next(step for step in steps if step.get("id") == "gitleaks_temp")
        action = next(
            step
            for step in steps
            if step.get("uses", "").startswith("gitleaks/gitleaks-action@")
        )
        self.assertLess(steps.index(prepare), steps.index(action))
        self.assertEqual(
            "${{ steps.gitleaks_temp.outputs.dir }}", action["env"]["TMPDIR"]
        )
        return prepare, action

    def run_prepare(
        self, script: str, runner_temp: Path | None, output: Path
    ) -> subprocess.CompletedProcess[str]:
        environment = dict(os.environ)
        environment.pop("RUNNER_TEMP", None)
        if runner_temp is not None:
            environment["RUNNER_TEMP"] = str(runner_temp)
        environment["GITHUB_OUTPUT"] = str(output)
        return subprocess.run(
            ["bash", "-e", "-c", script],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_two_jobs_get_distinct_node_temp_dirs_without_touching_stale_file(
        self,
    ) -> None:
        prepare, action = self.steps()
        self.assertTrue(action["uses"].startswith("gitleaks/gitleaks-action@"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner_temp = root / "runner"
            runner_temp.mkdir()
            legacy = root / "shared/gitleaks.tmp"
            legacy.parent.mkdir()
            legacy.write_text("stale contents\n")
            destinations = []
            for job in (1, 2):
                output = root / f"job-{job}.output"
                output.touch()
                result = self.run_prepare(prepare["run"], runner_temp, output)
                self.assertEqual(0, result.returncode, result.stderr)
                lines = output.read_text().splitlines()
                self.assertEqual(1, len(lines))
                self.assertTrue(lines[0].startswith("dir="))
                destination = Path(lines[0][4:])
                self.assertTrue(destination.is_dir())
                self.assertEqual(runner_temp, destination.parent)
                node = subprocess.run(
                    ["node", "-e", "process.stdout.write(require('os').tmpdir())"],
                    env={**os.environ, "TMPDIR": str(destination)},
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertEqual(str(destination), node.stdout)
                destinations.append(destination)
            self.assertNotEqual(destinations[0], destinations[1])
            self.assertEqual("stale contents\n", legacy.read_text())

    def test_missing_runner_temp_fails_before_output_or_directory_mutation(
        self,
    ) -> None:
        prepare, _ = self.steps()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "github-output"
            output.touch()
            before = set(Path(directory).iterdir())
            result = self.run_prepare(prepare["run"], None, output)
            self.assertNotEqual(0, result.returncode)
            self.assertEqual("", output.read_text())
            self.assertEqual(before, set(Path(directory).iterdir()))
