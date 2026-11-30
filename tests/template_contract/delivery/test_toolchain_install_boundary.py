#!/usr/bin/env python3
"""The toolchain installers refuse a non-CI host before changing it."""

from __future__ import annotations

import os
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

VALIDATION_INSTALLER = ROOT / ".github/checks/install-validation-toolchain.sh"
STACK_INSTALLER = ROOT / ".github/checks/install-stack-toolchain.sh"

INSTALLERS = (VALIDATION_INSTALLER, STACK_INSTALLER)

# Every command in these scripts that changes the host: a global npm package, a
# downloaded archive, an install into a system path, and a pip install. Each is
# replaced by a recorder, so the assertion is what the script tried to do
# rather than what it said.
MUTATORS = ("npm", "curl", "tar", "sudo", "pip", "pip3")

RECORDER = """#!/bin/sh
printf '%s %s\\n' "$(basename "$0")" "$*" >> "$INSTALL_TEST_CALLS"
exit 0
"""

# `python3 -m pip install` reaches pip through the interpreter, so the
# interpreter is recorded for that argument shape and otherwise delegates.
PYTHON_RECORDER = """#!/bin/sh
for argument in "$@"; do
  if [ "$argument" = "pip" ]; then
    printf 'python3 %s\\n' "$*" >> "$INSTALL_TEST_CALLS"
    exit 0
  fi
done
exec {real} "$@"
"""

INSTALL_RECORDER = """#!/bin/sh
printf 'install %s\\n' "$*" >> "$INSTALL_TEST_CALLS"
for destination do :; done
mkdir -p "$(dirname "$destination")"
printf '#!/bin/sh\\nexit 0\\n' > "$destination"
chmod 0755 "$destination"
"""


class ToolchainInstallBoundaryTests(unittest.TestCase):
    def test_pr_plan_with_no_selected_tools_installs_nothing(self) -> None:
        """A document-only PR cannot trigger the whole validation installer."""
        with tempfile.TemporaryDirectory() as directory:
            stub_dir, calls = self._sandbox(directory)
            plan = Path(directory) / "plan.json"
            plan.write_text(
                json.dumps({"required_tools": [], "application_required": False}),
                encoding="utf-8",
            )
            runner_temp = Path(directory) / "runner"
            runner_temp.mkdir()
            github_path = Path(directory) / "github-path"
            github_path.touch()
            result = subprocess.run(
                ["bash", str(VALIDATION_INSTALLER), "--plan", str(plan)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "CI": "true",
                    "RUNNER_TEMP": str(runner_temp),
                    "GITHUB_PATH": str(github_path),
                    "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
                    "INSTALL_TEST_CALLS": str(calls),
                },
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual("", calls.read_text(encoding="utf-8"))

    def test_pr_plan_installs_only_selected_pins_and_rejects_invalid_tools(
        self,
    ) -> None:
        """A plan cannot turn unknown or changed versions into host mutations."""
        with tempfile.TemporaryDirectory() as directory:
            stub_dir, calls = self._sandbox(directory)
            plan = Path(directory) / "plan.json"
            runner_temp = Path(directory) / "runner"
            runner_temp.mkdir()
            github_path = Path(directory) / "github-path"
            github_path.touch()
            environment = {
                **os.environ,
                "CI": "true",
                "RUNNER_TEMP": str(runner_temp),
                "GITHUB_PATH": str(github_path),
                "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
                "INSTALL_TEST_CALLS": str(calls),
            }

            def install(payload: dict[str, object], *options: str):
                plan.write_text(json.dumps(payload), encoding="utf-8")
                calls.write_text("", encoding="utf-8")
                return subprocess.run(
                    ["bash", str(VALIDATION_INSTALLER), "--plan", str(plan), *options],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                    env=environment,
                )

            selected = {
                "application_required": False,
                "required_tools": [
                    {"name": "PyYAML", "class": "required", "version": "6.0.1"},
                    {
                        "name": "markdownlint-cli2",
                        "class": "required",
                        "version": "0.23.0",
                    },
                ],
            }
            result = install(selected)
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(
                [
                    "npm install -g markdownlint-cli2@0.23.0",
                    "python3 -m pip install PyYAML==6.0.1",
                ],
                calls.read_text(encoding="utf-8").splitlines(),
            )
            for invalid, options in (
                (
                    {
                        **selected,
                        "required_tools": [{"name": "unknown", "class": "required"}],
                    },
                    (),
                ),
                (
                    {
                        **selected,
                        "required_tools": [
                            {"name": "PyYAML", "class": "required", "version": "999"}
                        ],
                    },
                    (),
                ),
                (selected, ("--application",)),
            ):
                with self.subTest(invalid=invalid, options=options):
                    rejected = install(invalid, *options)
                    self.assertNotEqual(0, rejected.returncode)
                    self.assertEqual("", calls.read_text(encoding="utf-8"))

            for tool, expected in (
                (
                    {"name": "pip-audit", "class": "required", "version": "2.9.0"},
                    "python3 -m pip install pip-audit==2.9.0",
                ),
                (
                    {"name": "corepack", "class": "required", "version": "0.34.6"},
                    "npm install -g corepack@0.34.6",
                ),
            ):
                with self.subTest(tool=tool):
                    result = install(
                        {"application_required": False, "required_tools": [tool]}
                    )
                    self.assertEqual(0, result.returncode, result.stderr)
                    self.assertEqual(
                        [expected], calls.read_text(encoding="utf-8").splitlines()
                    )

            trivy = {
                "application_required": False,
                "required_tools": [{"name": "trivy", "class": "required"}],
            }
            missing = install(trivy)
            self.assertNotEqual(0, missing.returncode)
            self.assertEqual("", calls.read_text(encoding="utf-8"))
            (stub_dir / "trivy").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            (stub_dir / "trivy").chmod(0o755)
            available = install(trivy)
            self.assertEqual(0, available.returncode, available.stderr)
            self.assertEqual("", calls.read_text(encoding="utf-8"))

    """Bind each installer's refusal to the host it has not yet changed."""

    def _sandbox(self, directory: str) -> tuple[Path, Path]:
        stub_dir = Path(directory) / "bin"
        stub_dir.mkdir()
        for name in MUTATORS:
            stub = stub_dir / name
            stub.write_text(RECORDER, encoding="utf-8")
            stub.chmod(0o755)
        install_stub = stub_dir / "install"
        install_stub.write_text(INSTALL_RECORDER, encoding="utf-8")
        install_stub.chmod(0o755)
        real_python = subprocess.run(
            ["bash", "-c", "command -v python3"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        python_stub = stub_dir / "python3"
        python_stub.write_text(
            PYTHON_RECORDER.format(real=real_python), encoding="utf-8"
        )
        python_stub.chmod(0o755)
        calls = Path(directory) / "calls.txt"
        calls.touch()
        return stub_dir, calls

    def _run(
        self, installer: Path, stub_dir: Path, calls: Path, ci: str | None
    ) -> subprocess.CompletedProcess[str]:
        environment = {
            **os.environ,
            "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
            "INSTALL_TEST_CALLS": str(calls),
        }
        environment.pop("CI", None)
        if ci is not None:
            environment["CI"] = ci
        if ci == "true":
            runner_temp = stub_dir.parent / "runner"
            runner_temp.mkdir()
            github_path = stub_dir.parent / "github-path"
            github_path.touch()
            environment["RUNNER_TEMP"] = str(runner_temp)
            environment["GITHUB_PATH"] = str(github_path)
        arguments = ["bash", str(installer)]
        if installer == STACK_INSTALLER:
            arguments.append("validation")
        return subprocess.run(
            arguments,
            cwd=ROOT,
            capture_output=True,
            text=True,
            env=environment,
            check=False,
        )

    def test_no_installer_changes_a_non_ci_host(self) -> None:
        """The refusal has to precede the first mutation to be a boundary.

        `install-validation-toolchain.sh` kept its only CI check inside the
        helper it calls last, so a local run installed a global npm package,
        downloaded an archive, and wrote a binary into a system path with sudo
        before anything refused.
        """

        for installer in INSTALLERS:
            for ci in (None, "false", ""):
                with (
                    self.subTest(installer=installer.name, ci=ci),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    stub_dir, calls = self._sandbox(directory)
                    result = self._run(installer, stub_dir, calls, ci)
                    self.assertNotEqual(0, result.returncode)
                    self.assertEqual("", calls.read_text("utf-8").strip())

    def test_the_refusal_names_the_restriction(self) -> None:
        """A refusal a reader cannot act on sends them to the wrong fix."""

        for installer in INSTALLERS:
            with (
                self.subTest(installer=installer.name),
                tempfile.TemporaryDirectory() as directory,
            ):
                stub_dir, calls = self._sandbox(directory)
                result = self._run(installer, stub_dir, calls, None)
                self.assertIn("CI", result.stderr)

    def test_the_recorder_observes_a_permitted_run(self) -> None:
        """Refuse to pass on stubs that never record.

        Every case above asserts an empty recording, which also holds when the
        stubs are never reached because PATH was wrong. The validation
        installer is the subject because its pinned linters are installed
        unconditionally; the stack installer only acts on a declared stack, and
        this template declares none.
        """

        with tempfile.TemporaryDirectory() as directory:
            stub_dir, calls = self._sandbox(directory)
            self._run(VALIDATION_INSTALLER, stub_dir, calls, "true")
            recorded = calls.read_text("utf-8")
            self.assertIn("npm install -g markdownlint-cli2", recorded)

    def test_ci_installs_the_hook_pinned_ruff(self) -> None:
        hook_config = (ROOT / ".pre-commit-config.yaml").read_text("utf-8")
        match = re.search(
            r"repo: https://github\.com/astral-sh/ruff-pre-commit\s+rev: v([0-9.]+)",
            hook_config,
        )
        self.assertIsNotNone(match, "ruff-format hook pin is missing")

        with tempfile.TemporaryDirectory() as directory:
            stub_dir, calls = self._sandbox(directory)
            result = self._run(VALIDATION_INSTALLER, stub_dir, calls, "true")
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn(f"ruff=={match.group(1)}", calls.read_text("utf-8"))

    def test_ci_shellcheck_is_user_local_and_available_in_current_and_later_steps(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            stub_dir, calls = self._sandbox(directory)
            runner_temp = Path(directory) / "runner"
            runner_temp.mkdir()
            github_path = Path(directory) / "github-path"
            github_path.touch()
            environment = {
                **os.environ,
                "CI": "true",
                "RUNNER_TEMP": str(runner_temp),
                "GITHUB_PATH": str(github_path),
                "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
                "INSTALL_TEST_CALLS": str(calls),
            }
            current = subprocess.run(
                [
                    "bash",
                    "-c",
                    'source "$1"; command -v shellcheck',
                    "_",
                    str(VALIDATION_INSTALLER),
                ],
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            expected = runner_temp / "bin/shellcheck"
            self.assertEqual(0, current.returncode, current.stderr)
            self.assertEqual(str(expected), current.stdout.strip())
            self.assertEqual(f"{expected.parent}\n", github_path.read_text())
            recorded = calls.read_text()
            self.assertNotIn("sudo ", recorded)
            self.assertIn(f"install -m 0755", recorded)
            self.assertIn(str(expected), recorded)
            self.assertIn("shellcheck-v0.11.0.linux.x86_64.tar.xz", recorded)
            later = subprocess.run(
                [
                    "bash",
                    "-c",
                    'PATH="$1:$PATH"; command -v shellcheck',
                    "_",
                    github_path.read_text().strip(),
                ],
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(str(expected), later.stdout.strip())

    def test_ci_path_prerequisites_fail_before_any_install_command(self) -> None:
        for missing in ("GITHUB_PATH", "RUNNER_TEMP"):
            with (
                self.subTest(missing=missing),
                tempfile.TemporaryDirectory() as directory,
            ):
                stub_dir, calls = self._sandbox(directory)
                runner_temp = Path(directory) / "runner"
                runner_temp.mkdir()
                github_path = Path(directory) / "github-path"
                github_path.touch()
                environment = {
                    **os.environ,
                    "CI": "true",
                    "RUNNER_TEMP": str(runner_temp),
                    "GITHUB_PATH": str(github_path),
                    "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
                    "INSTALL_TEST_CALLS": str(calls),
                }
                environment.pop(missing)
                result = subprocess.run(
                    ["bash", str(VALIDATION_INSTALLER)],
                    cwd=ROOT,
                    env=environment,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(0, result.returncode)
                self.assertEqual("", calls.read_text().strip())

        with tempfile.TemporaryDirectory() as directory:
            stub_dir, calls = self._sandbox(directory)
            runner_temp = Path(directory) / "runner"
            runner_temp.mkdir()
            github_path = Path(directory) / "github-path-dir"
            github_path.mkdir()
            environment = {
                **os.environ,
                "CI": "true",
                "RUNNER_TEMP": str(runner_temp),
                "GITHUB_PATH": str(github_path),
                "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
                "INSTALL_TEST_CALLS": str(calls),
            }
            result = subprocess.run(
                ["bash", str(VALIDATION_INSTALLER)],
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(0, result.returncode)
            self.assertEqual("", calls.read_text().strip())


if __name__ == "__main__":
    unittest.main()
