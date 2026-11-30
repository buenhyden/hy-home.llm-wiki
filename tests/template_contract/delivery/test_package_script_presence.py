#!/usr/bin/env python3
"""One reader answers whether a package manifest declares a named script."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

DISCOVERY = ROOT / "scripts/lib/stack-discovery.sh"
PREPARE_COVERAGE = ROOT / ".github/checks/prepare-coverage.sh"
PRE_COMMIT = ROOT / ".pre-commit-config.yaml"
INSTALL_STACK = ROOT / ".github/checks/install-stack-toolchain.sh"

OWNER = "stack_discovery_package_script_presence"

# Every consumer that asks the question. Each one previously answered it its
# own way: the coverage step parsed the JSON a second time and the application
# verifier read the whole file as text.
CONSUMERS = (PREPARE_COVERAGE, PRE_COMMIT, INSTALL_STACK)


def _ask(manifest: Path, script: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "bash",
            "-c",
            f'source "$1"; {OWNER} "$2" "$3"',
            "_",
            str(DISCOVERY),
            str(manifest),
            script,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _manifest(directory: str, payload: object) -> Path:
    path = Path(directory) / "package.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class PackageScriptPresenceTests(unittest.TestCase):
    """Bind the question to the one reader that answers it."""

    def test_a_declared_script_is_present(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = _manifest(directory, {"scripts": {"lint": "eslint ."}})
            result = _ask(manifest, "lint")
            self.assertEqual(0, result.returncode)
            self.assertEqual("true", result.stdout.strip())

    def test_the_name_outside_scripts_is_absent(self) -> None:
        """The defect a whole-file text search cannot avoid.

        `verify-application` matched `"lint"` anywhere in the manifest, so a
        dependency of that name reported a script that does not exist and the
        verifier ran `npm run lint` against a package without one.
        """

        for payload in (
            {"devDependencies": {"lint": "^1.0.0"}, "scripts": {"build": "tsc"}},
            {"name": "lint", "scripts": {"build": "tsc"}},
            {"dependencies": {"lint": "^1.0.0"}},
        ):
            with (
                self.subTest(payload=payload),
                tempfile.TemporaryDirectory() as directory,
            ):
                manifest = _manifest(directory, payload)
                result = _ask(manifest, "lint")
                self.assertEqual(0, result.returncode)
                self.assertEqual("false", result.stdout.strip())

    def test_an_unreadable_manifest_fails_rather_than_reporting_absence(self) -> None:
        """A manifest that cannot be parsed is not a package without scripts."""

        with tempfile.TemporaryDirectory() as directory:
            broken = Path(directory) / "package.json"
            broken.write_text("{not json", encoding="utf-8")
            self.assertNotEqual(0, _ask(broken, "lint").returncode)

            wrong_shape = Path(directory) / "array.json"
            wrong_shape.write_text("[]", encoding="utf-8")
            self.assertNotEqual(0, _ask(wrong_shape, "lint").returncode)

            missing = Path(directory) / "absent.json"
            self.assertNotEqual(0, _ask(missing, "lint").returncode)

    def test_every_consumer_reads_through_the_shared_owner(self) -> None:
        """No consumer keeps a second reader for the same question."""

        for consumer in CONSUMERS:
            with self.subTest(consumer=consumer.name):
                self.assertTrue(consumer.is_file())
                self.assertIn(OWNER, consumer.read_text("utf-8"))

    def test_no_consumer_detects_a_script_by_searching_the_manifest_text(self) -> None:
        """A text search over the manifest cannot tell a script from a name."""

        pattern = re.compile(r'grep[^\n]*"\\?"(lint|typecheck|test|test:coverage)\\?"')
        for consumer in CONSUMERS:
            with self.subTest(consumer=consumer.name):
                self.assertIsNone(pattern.search(consumer.read_text("utf-8")))

    def test_the_coverage_step_defines_no_private_reader(self) -> None:
        """The second JSON parser this step carried is gone, not shadowed."""

        self.assertNotIn("has_package_script()", PREPARE_COVERAGE.read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
