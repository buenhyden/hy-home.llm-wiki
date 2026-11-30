"""Hosted PR plan consumers use the canonical candidate selection."""

from __future__ import annotations

import json
import os
import signal
import time
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests.template_contract.profiles.test_changed_profile_selection import SPEC_TEXT


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/validation"))
from validation_impact import select_impact  # noqa: E402
import plan_contract  # noqa: E402

CHECK = ROOT / "scripts/validation/plan_contract.py"


class PrPlanContractTests(unittest.TestCase):
    def test_installer_timeout_terminates_its_child_process_group(self) -> None:
        """A timed-out installer cannot leave selected-tool children running."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            installer = root / "installer.sh"
            child_pid = root / "child.pid"
            installer.write_text(
                '#!/bin/bash\nsleep 30 &\necho "$!" > "$CHILD_PID_FILE"\nwait\n'
            )
            plan = root / "plan.json"
            output = root / "github-output"
            sha = "a" * 40
            payload = {
                "base": sha,
                "resolved_base": sha,
                "candidate": sha,
                "stage": "pr",
                "input": "worktree",
                "application_required": False,
                "changed_paths": [],
                "members": [],
                "reasons": [],
                "fallback": False,
                "fallback_profile": None,
                "ordinary_document_only": False,
                "required_tools": [],
            }
            selected = SimpleNamespace(
                as_dict=lambda: payload,
                application_required=False,
                members=(),
                resolved_base=sha,
            )
            arguments = [
                "--execute",
                "--plan",
                str(plan),
                "--base",
                sha,
                "--stage",
                "pr",
                "--candidate",
                sha,
                "--github-output",
                str(output),
                "--root",
                str(root),
                "--installer",
                str(installer),
            ]
            real_run = subprocess.run

            def short_installer_run(*args: object, **kwargs: object):
                if args and isinstance(args[0], tuple) and args[0][0] == "bash":
                    kwargs["timeout"] = 0.2
                return real_run(*args, **kwargs)

            try:
                with (
                    patch.dict(os.environ, {"CHILD_PID_FILE": str(child_pid)}),
                    patch.object(
                        plan_contract, "INSTALL_TIMEOUT_SECONDS", 0.2, create=True
                    ),
                    patch.object(plan_contract, "_clean_candidate", return_value=True),
                    patch.object(plan_contract, "select_impact", return_value=selected),
                    patch.object(
                        plan_contract.subprocess, "run", side_effect=short_installer_run
                    ),
                ):
                    status = plan_contract.main(arguments)
                self.assertEqual(1, status)
                self.assertTrue(child_pid.exists(), "installer did not spawn its child")
                pid = int(child_pid.read_text())
                self.assertFalse(
                    self._process_running(pid), f"orphan child {pid} remains"
                )
            finally:
                if child_pid.exists():
                    pid = int(child_pid.read_text())
                    if self._process_running(pid):
                        os.kill(pid, signal.SIGKILL)

    def _process_running(self, pid: int) -> bool:
        stat = Path(f"/proc/{pid}/stat")
        return stat.exists() and stat.read_text().split()[2] != "Z"

    def test_controller_sigterm_cleans_installer_descendants(self) -> None:
        """A cancellation signal leaves no background selected-tool process."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            installer = root / "installer.sh"
            child_pid = root / "child.pid"
            installer.write_text(
                '#!/bin/bash\nsleep 30 &\necho "$!" > "$CHILD_PID_FILE"\nwait\n'
            )
            driver = root / "drive.py"
            driver.write_text(
                "import plan_contract, sys\n"
                "from pathlib import Path\n"
                "plan_contract._run_installer(('bash', sys.argv[1]), Path(sys.argv[2]))\n"
            )
            process = subprocess.Popen(
                [sys.executable, str(driver), str(installer), str(root)],
                cwd=root,
                env={
                    **os.environ,
                    "CHILD_PID_FILE": str(child_pid),
                    "PYTHONPATH": str(ROOT / "scripts/validation"),
                },
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                deadline = time.monotonic() + 3
                while not child_pid.exists() and time.monotonic() < deadline:
                    if process.poll() is not None:
                        break
                    time.sleep(0.02)
                self.assertTrue(child_pid.exists(), "installer did not start child")
                pid = int(child_pid.read_text())
                os.kill(process.pid, signal.SIGTERM)
                self.assertNotEqual(0, process.wait(timeout=5))
                self.assertFalse(
                    self._process_running(pid), f"orphan child {pid} remains"
                )
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)
                if child_pid.exists():
                    pid = int(child_pid.read_text())
                    if self._process_running(pid):
                        os.kill(pid, signal.SIGKILL)

    def test_execute_selects_once_and_propagates_installer_or_check_failure(
        self,
    ) -> None:
        """One selected candidate drives installation and validation in one process."""
        with (
            tempfile.TemporaryDirectory() as directory,
            tempfile.TemporaryDirectory() as output_directory,
        ):
            root = Path(directory)
            self.git(root, "init", "-q")
            self.git(root, "branch", "-M", "dev")
            (root / ".project-template.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "workspace_mode": "template",
                        "project_name": "Project-Template",
                    }
                ),
                encoding="utf-8",
            )
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / "docs/99.templates/registry.json", registry)
            self.git(root, "add", ".")
            self.git(
                root,
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "-qm",
                "fixture",
            )
            base = self.git(root, "rev-parse", "HEAD")
            selected = select_impact(base, root=root, stage="pr")
            plan = Path(output_directory) / "plan.json"
            output = Path(output_directory) / "github-output"
            installer = Path(output_directory) / "installer.sh"
            github_path = Path(output_directory) / "github-path"
            github_path.touch()
            installer.write_text(
                "#!/bin/sh\n"
                'mkdir -p "$RUNNER_TEMP/bin"\n'
                "printf '#!/bin/sh\\nexit 0\\n' > \"$RUNNER_TEMP/bin/shellcheck\"\n"
                'chmod +x "$RUNNER_TEMP/bin/shellcheck"\n'
                'printf \'%s\\n\' "$RUNNER_TEMP/bin" >> "$GITHUB_PATH"\n',
                encoding="utf-8",
            )
            calls: list[tuple[str, ...]] = []

            def counted(*args: object, **kwargs: object):
                calls.append(tuple(str(value) for value in args))
                return selected

            arguments = [
                "--execute",
                "--plan",
                str(plan),
                "--base",
                base,
                "--stage",
                "pr",
                "--candidate",
                base,
                "--github-output",
                str(output),
                "--root",
                str(root),
                "--installer",
                str(installer),
            ]
            expected_bin = str(Path(output_directory) / "bin")

            def installed_tool_is_visible(*_args: object, **_kwargs: object) -> int:
                return (
                    0
                    if os.environ.get("PATH", "").split(os.pathsep)[0] == expected_bin
                    else 1
                )

            with (
                patch.dict(
                    os.environ,
                    {"RUNNER_TEMP": output_directory, "GITHUB_PATH": str(github_path)},
                ),
                patch.object(plan_contract, "select_impact", side_effect=counted),
                patch.object(
                    plan_contract.profiles,
                    "check_selected_prerequisites",
                    side_effect=installed_tool_is_visible,
                ),
                patch.object(
                    plan_contract.profiles, "run_selected_members", return_value=7
                ) as run,
            ):
                status = plan_contract.main(arguments)
            self.assertEqual(7, status)
            self.assertEqual(1, len(calls))
            run.assert_called_once()
            self.assertEqual(selected.members, run.call_args.args[0])
            self.assertEqual(
                selected.as_dict(), json.loads(plan.read_text(encoding="utf-8"))
            )

            installer.write_text("#!/bin/sh\nexit 9\n", encoding="utf-8")
            calls.clear()
            with (
                patch.object(plan_contract, "select_impact", side_effect=counted),
                patch.object(
                    plan_contract.profiles,
                    "check_selected_prerequisites",
                    return_value=0,
                ),
                patch.object(plan_contract.profiles, "run_selected_members") as run,
            ):
                status = plan_contract.main(arguments)
            self.assertNotEqual(0, status)
            self.assertEqual(1, len(calls))
            run.assert_not_called()

            identity = root / ".project-template.json"
            original_identity = identity.read_bytes()
            for dirty_path in (identity, root / "untracked.py"):
                with self.subTest(dirty_path=dirty_path.name):
                    dirty_path.write_text("dirty candidate\n", encoding="utf-8")
                    output.write_text("", encoding="utf-8")
                    with (
                        patch.object(plan_contract, "select_impact") as select,
                        patch.object(
                            plan_contract.profiles, "run_selected_members"
                        ) as run,
                    ):
                        status = plan_contract.main(arguments)
                    self.assertNotEqual(0, status)
                    select.assert_not_called()
                    run.assert_not_called()
                    self.assertEqual("", output.read_text(encoding="utf-8"))
                    if dirty_path == identity:
                        identity.write_bytes(original_identity)
                    else:
                        dirty_path.unlink()

    def git(self, root: Path, *args: str) -> str:
        result = subprocess.run(
            ["git", *args], cwd=root, check=True, capture_output=True, text=True
        )
        return result.stdout.strip()

    def test_candidate_and_application_scope_must_match_canonical_plan(self) -> None:
        """Tampering with one planner field cannot change hosted check scope."""
        with (
            tempfile.TemporaryDirectory() as directory,
            tempfile.TemporaryDirectory() as output_directory,
        ):
            root = Path(directory)
            self.git(root, "init", "-q")
            self.git(root, "branch", "-M", "dev")
            (root / ".project-template.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "workspace_mode": "template",
                        "project_name": "Project-Template",
                    }
                ),
                encoding="utf-8",
            )
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / "docs/99.templates/registry.json", registry)
            document = root / "docs/03.specs/0999-fixture/spec.md"
            document.parent.mkdir(parents=True)
            document.write_text(SPEC_TEXT, encoding="utf-8")
            self.git(root, "add", ".")
            self.git(
                root,
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "-qm",
                "fixture",
            )
            base = self.git(root, "rev-parse", "HEAD")
            document.write_text(SPEC_TEXT + "changed prose\n", encoding="utf-8")
            candidate = self.git(root, "rev-parse", "HEAD")
            canonical = select_impact(base, root=root, stage="pr").as_dict()
            self.assertFalse(canonical["application_required"])
            plan = Path(output_directory) / "plan.json"
            output = Path(output_directory) / "github-output"

            def check(
                payload: dict[str, object], *, expected_candidate: str = candidate
            ):
                plan.write_text(json.dumps(payload), encoding="utf-8")
                output.write_text("", encoding="utf-8")
                result = subprocess.run(
                    [
                        sys.executable,
                        str(CHECK),
                        "--plan",
                        str(plan),
                        "--base",
                        base,
                        "--stage",
                        "pr",
                        "--candidate",
                        expected_candidate,
                        "--github-output",
                        str(output),
                        "--root",
                        str(root),
                    ],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                return result, output.read_text(encoding="utf-8")

            valid, receipt = check(canonical)
            self.assertEqual(0, valid.returncode, valid.stderr)
            self.assertIn("application_required=false\n", receipt)
            for changed in (
                {**canonical, "application_required": True},
                {**canonical, "candidate": "0" * 40},
                {**canonical, "required_tools": []},
                {**canonical, "changed_paths": []},
            ):
                with self.subTest(changed=changed):
                    rejected, receipt = check(changed)
                    self.assertNotEqual(0, rejected.returncode)
                    self.assertEqual("", receipt)
            rejected, receipt = check(canonical, expected_candidate="0" * 40)
            self.assertNotEqual(0, rejected.returncode)
            self.assertEqual("", receipt)
            for extra_path in (
                "scripts/validation/untracked.py",
                ".github/workflows/new.yml",
                "CHANGELOG.md",
            ):
                with self.subTest(extra_path=extra_path):
                    extra = root / extra_path
                    extra.parent.mkdir(parents=True, exist_ok=True)
                    extra.write_text("synthetic change\n", encoding="utf-8")
                    rejected, receipt = check(canonical)
                    self.assertNotEqual(0, rejected.returncode)
                    self.assertEqual("", receipt)
                    extra.unlink()


if __name__ == "__main__":
    unittest.main()
