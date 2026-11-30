#!/usr/bin/env python3
"""Verify bootstrap identity transition, rollback, and commit boundaries."""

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


class BootstrapTransitionTests(unittest.TestCase):
    def test_bootstrap_dry_run_rejects_retired_namespace_without_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_release_workspace(root)
            (root / "docs/00.agent-governance").mkdir()
            before = tree_fingerprint(root)
            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    "--dry-run",
                    *BOOTSTRAP_ARGS,
                ],
                cwd=root,
            )
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("docs/00.agent-governance", result.stdout + result.stderr)
            self.assertEqual(before, tree_fingerprint(root))

    def test_internal_bootstrap_modules_are_source_only(self) -> None:
        main = (ROOT / "scripts/setup/bootstrap-project.sh").read_text(encoding="utf-8")
        modules = sorted((ROOT / "scripts/setup/lib").glob("bootstrap-*.sh"))

        self.assertEqual(4, len(modules))
        for module in modules:
            with self.subTest(module=module.name):
                result = run(["bash", str(module)], cwd=ROOT)
                self.assertEqual(2, result.returncode, result.stdout + result.stderr)
                self.assertIn("source-only", result.stderr)
                relative = module.relative_to(ROOT).as_posix()
                self.assertEqual(1, main.count(relative))
                self.assertNotIn("scripts/ws.sh", module.read_text(encoding="utf-8"))

    def test_identity_library_is_import_only_and_setup_cli_preserves_arguments(
        self,
    ) -> None:
        self.assertFalse(hasattr(identity, "main"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_identity(root)
            mode = run(
                [sys.executable, str(IDENTITY_CLI), "mode", str(root)],
                cwd=ROOT,
            )
            valid_name = run(
                [sys.executable, str(IDENTITY_CLI), "validate-name", "--", "-Name"],
                cwd=ROOT,
            )

        self.assertEqual(0, mode.returncode, mode.stdout + mode.stderr)
        self.assertEqual("template\n", mode.stdout)
        self.assertEqual(
            0, valid_name.returncode, valid_name.stdout + valid_name.stderr
        )

    def test_bootstrap_refuses_symlinked_mutation_target_without_external_write(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            outside = container / "outside-design.md"
            outside_content = b"version: <string>\nname: <string>\n"
            outside.write_bytes(outside_content)
            design = root / "DESIGN.md"
            design.unlink()
            design.symlink_to(outside)
            before = tree_fingerprint(root)

            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    *BOOTSTRAP_ARGS,
                ],
                cwd=root,
            )

            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("symlink", result.stdout + result.stderr)
            self.assertEqual(outside_content, outside.read_bytes())
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual("template", identity.load_identity(root).workspace_mode)

    def test_bootstrap_reports_rollback_cleanup_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "${1:-}" == "validate-derived" ]]; then exit 41; fi\n'
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            blocker = root / "rollback-blocker"
            blocker.write_text("retained cleanup sentinel\n", encoding="utf-8")
            fake_bin = container / "fake-bin"
            fake_bin.mkdir()
            real_rm = shutil.which("rm")
            self.assertIsNotNone(real_rm)
            fake_rm = fake_bin / "rm"
            fake_rm.write_text(
                "#!/usr/bin/env bash\n"
                f'if [[ "${{@: -1}}" == "{blocker}" ]]; then exit 73; fi\n'
                f'exec "{real_rm}" "$@"\n',
                encoding="utf-8",
            )
            fake_rm.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
            environment["TMPDIR"] = str(transaction_root)
            before = tree_fingerprint(root)

            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
            )

            self.assertEqual(70, result.returncode, result.stdout + result.stderr)
            self.assertIn("bootstrap rollback failed", result.stderr.lower())
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual("template", identity.load_identity(root).workspace_mode)
            residue = list(transaction_root.glob("project-template-bootstrap.*"))
            self.assertEqual(1, len(residue))
            archive = residue[0] / "repository.tar"
            self.assertTrue(archive.is_file())
            self.assertIn(str(archive), result.stderr)

    def test_bootstrap_reports_restore_archive_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "${1:-}" == "validate-derived" ]]; then exit 41; fi\n'
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            fake_bin = container / "fake-bin"
            fake_bin.mkdir()
            real_tar = shutil.which("tar")
            self.assertIsNotNone(real_tar)
            fake_tar = fake_bin / "tar"
            fake_tar.write_text(
                "#!/usr/bin/env bash\n"
                'for argument in "$@"; do\n'
                '  if [[ "$argument" == "-xf" ]]; then\n'
                '    printf "forced restore failure\\n" >&2\n'
                "    exit 73\n"
                "  fi\n"
                "done\n"
                f'exec "{real_tar}" "$@"\n',
                encoding="utf-8",
            )
            fake_tar.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
            environment["TMPDIR"] = str(transaction_root)

            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
            )

            self.assertEqual(70, result.returncode, result.stdout + result.stderr)
            self.assertIn("bootstrap rollback failed", result.stderr.lower())
            residue = list(transaction_root.glob("project-template-bootstrap.*"))
            self.assertEqual(1, len(residue))
            self.assertTrue((residue[0] / "repository.tar").is_file())
            rollback_log = residue[0] / "rollback-stderr.log"
            self.assertTrue(rollback_log.is_file())
            self.assertIn("forced restore failure", rollback_log.read_text())

    def test_non_dry_bootstrap_transitions_identity_after_success(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            validation_marker = container / "validate-derived.marker"
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "${1:-}" == "validate-derived" ]]; then\n'
                '  printf "validate-derived\\n" > "${VALIDATION_MARKER:?}"\n'
                "fi\n"
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            environment = os.environ.copy()
            environment["VALIDATION_MARKER"] = str(validation_marker)
            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    *BOOTSTRAP_ARGS,
                ],
                cwd=root,
                env=environment,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertNotIn("command not found", result.stderr.lower())
            self.assertNotIn("permission denied", result.stderr.lower())
            self.assertEqual("validate-derived\n", validation_marker.read_text())
            loaded = load_module(
                root / "scripts/lib/project_template_identity.py",
                "project_template_identity_success_fixture",
            ).load_identity(root)
            self.assertEqual("derived", loaded.workspace_mode)
            self.assertEqual("SampleProject", loaded.project_name)
            registry = json.loads(
                (root / "docs/99.templates/registry.json").read_text(encoding="utf-8")
            )
            prd = next(
                item
                for item in registry["profiles"]
                if item["id"] == "sdlc:requirement"
            )
            seed_path = root / "docs/01.requirements/0001-project-intake.md"
            seed = seed_path.read_text(encoding="utf-8")
            sections = re.findall(r"^##\s+(.+?)\s*$", seed, re.MULTILINE)
            self.assertEqual(prd["required_sections"], sections)
            self.assertNotIn("<!--", seed)
            self.assertNotIn("AI Execution Checklist", seed)
            self.assertNotIn("Hard Stop", seed)
            self.assertIn('layer: "requirements"', seed)
            self.assertIn('type: "sdlc/requirement"', seed)
            self.assertIn('artifact_id: "REQ-0001"', seed)
            self.assertIn('layer: "requirements"', seed)
            self.assertIn('version: "1.0.0"', seed)
            self.assertRegex(seed, r'updated: "[0-9]{4}-[0-9]{2}-[0-9]{2}"')
            related_targets = re.findall(r"\[[^]]+\]\(([^)]+)\)", seed)
            self.assertEqual(
                [
                    "README.md",
                    "../../.agents/governance/project-initialization-intake.md",
                    "../../.agents/governance/template-document-lifecycle.md",
                    "../99.templates/templates/requirements/requirement-package.template.md",
                ],
                related_targets,
            )
            for target in related_targets:
                self.assertTrue(
                    (seed_path.parent / target).resolve().is_relative_to(root),
                    f"generated Requirement Package link escapes its workspace: {target}",
                )
                self.assertTrue(
                    (seed_path.parent / target).is_file(),
                    f"generated Requirement Package link does not resolve: {target}",
                )

    def test_shared_name_contract_accepts_a_leading_hyphen(self) -> None:
        arguments = list(BOOTSTRAP_ARGS)
        arguments[arguments.index("--name") + 1] = "-SampleProject"
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            dry_run = run(
                ["bash", "scripts/setup/bootstrap-project.sh", "--dry-run", *arguments],
                cwd=root,
            )
            self.assertEqual(0, dry_run.returncode, dry_run.stdout + dry_run.stderr)
            validation_marker = container / "validate-derived.marker"
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "${1:-}" == "validate-derived" ]]; then\n'
                '  printf "validate-derived\\n" > "${VALIDATION_MARKER:?}"\n'
                "fi\n"
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            environment = os.environ.copy()
            environment["VALIDATION_MARKER"] = str(validation_marker)
            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *arguments],
                cwd=root,
                env=environment,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual("validate-derived\n", validation_marker.read_text())
            loaded = load_module(
                root / "scripts/lib/project_template_identity.py",
                "project_template_identity_leading_hyphen_fixture",
            ).load_identity(root)
            self.assertEqual(
                ("derived", "-SampleProject"),
                (loaded.workspace_mode, loaded.project_name),
            )

    def test_success_cleanup_failure_is_post_commit_residue_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            control = container / "control"
            copy_release_workspace(root)
            copy_release_workspace(control)
            control_validation = container / "control-validate-derived.marker"
            cleanup_validation = container / "cleanup-validate-derived.marker"
            validator = (
                "#!/usr/bin/env bash\n"
                'if [[ "${1:-}" == "validate-derived" ]]; then\n'
                '  printf "validate-derived\\n" > "${VALIDATION_MARKER:?}"\n'
                "fi\n"
                "exit 0\n"
            )
            for fixture in (root, control):
                ws = fixture / "scripts/ws.sh"
                ws.write_text(validator, encoding="utf-8")
                ws.chmod(0o755)

            control_environment = os.environ.copy()
            control_environment["VALIDATION_MARKER"] = str(control_validation)
            control_result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=control,
                env=control_environment,
            )
            self.assertEqual(
                0,
                control_result.returncode,
                control_result.stdout + control_result.stderr,
            )
            self.assertEqual("validate-derived\n", control_validation.read_text())

            transaction_root = container / "transactions"
            transaction_root.mkdir()
            cleanup_attempts = container / "cleanup-attempts"
            fake_bin = container / "fake-bin"
            fake_bin.mkdir()
            real_rm = shutil.which("rm")
            self.assertIsNotNone(real_rm)
            fake_rm = fake_bin / "rm"
            fake_rm.write_text(
                "#!/usr/bin/env bash\n"
                'last="${@: -1}"\n'
                'case "$last" in\n'
                '  "$TRANSACTION_TMP"/project-template-bootstrap.*)\n'
                '    printf "attempt\\n" >> "${CLEANUP_ATTEMPTS:?}"\n'
                "    exit 73\n"
                "    ;;\n"
                "esac\n"
                f'exec "{real_rm}" "$@"\n',
                encoding="utf-8",
            )
            fake_rm.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
            environment["TMPDIR"] = str(transaction_root)
            environment["TRANSACTION_TMP"] = str(transaction_root)
            environment["CLEANUP_ATTEMPTS"] = str(cleanup_attempts)
            environment["VALIDATION_MARKER"] = str(cleanup_validation)

            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual("validate-derived\n", cleanup_validation.read_text())
            self.assertIn("committed", (result.stdout + result.stderr).lower())
            self.assertEqual(tree_fingerprint(control), tree_fingerprint(root))
            loaded = load_module(
                root / "scripts/lib/project_template_identity.py",
                "project_template_identity_cleanup_fixture",
            ).load_identity(root)
            self.assertEqual(
                ("derived", "SampleProject"),
                (loaded.workspace_mode, loaded.project_name),
            )
            residue = list(transaction_root.glob("project-template-bootstrap.*"))
            self.assertEqual(1, len(residue))
            self.assertTrue((residue[0] / "repository.tar").is_file())
            self.assertEqual(["attempt"], cleanup_attempts.read_text().splitlines())

    def test_committed_cleanup_warning_survives_closed_stderr(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            entered = container / "validation-entered"
            release = container / "validation-release"
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "${1:-}" == "validate-derived" ]]; then\n'
                '  : > "${VALIDATION_ENTERED:?}"\n'
                '  while [[ ! -e "${VALIDATION_RELEASE:?}" ]]; do sleep 0.02; done\n'
                "fi\n"
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            fake_bin = container / "fake-bin"
            fake_bin.mkdir()
            real_rm = shutil.which("rm")
            self.assertIsNotNone(real_rm)
            fake_rm = fake_bin / "rm"
            fake_rm.write_text(
                "#!/usr/bin/env bash\n"
                'last="${@: -1}"\n'
                'case "$last" in\n'
                '  "$TRANSACTION_TMP"/project-template-bootstrap.*) exit 73 ;;\n'
                "esac\n"
                f'exec "{real_rm}" "$@"\n',
                encoding="utf-8",
            )
            fake_rm.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
            environment["TMPDIR"] = str(transaction_root)
            environment["TRANSACTION_TMP"] = str(transaction_root)
            environment["VALIDATION_ENTERED"] = str(entered)
            environment["VALIDATION_RELEASE"] = str(release)
            process = subprocess.Popen(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            communicated = False
            try:
                assert process.stdout is not None
                saw_validation_announcement = False
                while line := process.stdout.readline():
                    if "Running strict derived-project activation validation" in line:
                        saw_validation_announcement = True
                        break
                self.assertTrue(saw_validation_announcement)
                self.assertTrue(wait_until(entered.exists), "validation did not start")
                assert process.stderr is not None
                process.stderr.close()
                process.stderr = None
                release.touch()
                process.communicate(timeout=20)
                communicated = True
            finally:
                release.touch()
                if process.stderr is not None:
                    process.stderr.close()
                    process.stderr = None
                if not communicated:
                    if process.poll() is None:
                        process.terminate()
                    try:
                        process.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.communicate()

            self.assertEqual(0, process.returncode)
            loaded = load_module(
                root / "scripts/lib/project_template_identity.py",
                "project_template_identity_closed_stderr_cleanup_fixture",
            ).load_identity(root)
            self.assertEqual(
                ("derived", "SampleProject"),
                (loaded.workspace_mode, loaded.project_name),
            )
            residue = list(transaction_root.glob("project-template-bootstrap.*"))
            self.assertEqual(1, len(residue))
            self.assertTrue((residue[0] / "repository.tar").is_file())

    def test_post_validation_output_failure_rolls_back_before_commit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            entered = container / "validation-entered"
            release = container / "validation-release"
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "${1:-}" == "validate-derived" ]]; then\n'
                '  : > "${VALIDATION_ENTERED:?}"\n'
                '  while [[ ! -e "${VALIDATION_RELEASE:?}" ]]; do sleep 0.02; done\n'
                "fi\n"
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            environment = os.environ.copy()
            environment["VALIDATION_ENTERED"] = str(entered)
            environment["VALIDATION_RELEASE"] = str(release)
            before = tree_fingerprint(root)
            process = subprocess.Popen(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            stderr: str | None = None
            try:
                assert process.stdout is not None
                saw_validation_announcement = False
                while line := process.stdout.readline():
                    if "Running strict derived-project activation validation" in line:
                        saw_validation_announcement = True
                        break
                self.assertTrue(saw_validation_announcement)
                self.assertTrue(wait_until(entered.exists), "validation did not start")
                process.stdout.close()
                process.stdout = None
                release.touch()
                _, stderr = process.communicate(timeout=20)
            finally:
                release.touch()
                if process.stdout is not None:
                    process.stdout.close()
                    process.stdout = None
                if stderr is None:
                    if process.poll() is None:
                        process.terminate()
                    try:
                        _, stderr = process.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        _, stderr = process.communicate()

            self.assertNotEqual(0, process.returncode)
            assert stderr is not None
            self.assertIn("restoring", stderr.lower())
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual("template", identity.load_identity(root).workspace_mode)

    def test_closed_stderr_cannot_interrupt_active_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            entered = container / "validation-entered"
            release = container / "validation-release"
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "${1:-}" == "validate-derived" ]]; then\n'
                '  : > "${VALIDATION_ENTERED:?}"\n'
                '  while [[ ! -e "${VALIDATION_RELEASE:?}" ]]; do sleep 0.02; done\n'
                "  exit 41\n"
                "fi\n"
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            fake_bin = container / "fake-bin"
            fake_bin.mkdir()
            real_tar = shutil.which("tar")
            self.assertIsNotNone(real_tar)
            fake_tar = fake_bin / "tar"
            fake_tar.write_text(
                "#!/usr/bin/env bash\n"
                "set -e\n"
                "restore=false\n"
                'for argument in "$@"; do\n'
                '  if [[ "$argument" == "-xf" ]]; then restore=true; fi\n'
                "done\n"
                f'"{real_tar}" "$@"\n'
                'if [[ "$restore" == "true" ]]; then\n'
                '  printf "restore diagnostic after extraction\\n" >&2\n'
                "fi\n",
                encoding="utf-8",
            )
            fake_tar.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
            environment["VALIDATION_ENTERED"] = str(entered)
            environment["VALIDATION_RELEASE"] = str(release)
            before = tree_fingerprint(root)
            process = subprocess.Popen(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            communicated = False
            try:
                assert process.stdout is not None
                saw_validation_announcement = False
                while line := process.stdout.readline():
                    if "Running strict derived-project activation validation" in line:
                        saw_validation_announcement = True
                        break
                self.assertTrue(saw_validation_announcement)
                self.assertTrue(wait_until(entered.exists), "validation did not start")
                assert process.stderr is not None
                process.stderr.close()
                process.stderr = None
                release.touch()
                process.communicate(timeout=20)
                communicated = True
            finally:
                release.touch()
                if process.stderr is not None:
                    process.stderr.close()
                    process.stderr = None
                if not communicated:
                    if process.poll() is None:
                        process.terminate()
                    try:
                        process.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.communicate()

            self.assertEqual(41, process.returncode)
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual("template", identity.load_identity(root).workspace_mode)

    def test_concurrent_bootstrap_is_serialized_through_finalization(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            entered = container / "validation-entered"
            release = container / "validation-release"
            attempts = container / "lock-attempts"
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "${1:-}" == "validate-derived" ]]; then\n'
                '  : > "${VALIDATION_ENTERED:?}"\n'
                '  while [[ ! -e "${VALIDATION_RELEASE:?}" ]]; do sleep 0.02; done\n'
                "fi\n"
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            fake_bin = container / "fake-bin"
            fake_bin.mkdir()
            real_flock = shutil.which("flock")
            self.assertIsNotNone(real_flock)
            fake_flock = fake_bin / "flock"
            fake_flock.write_text(
                "#!/usr/bin/env bash\n"
                'printf "attempt\\n" >> "${BOOTSTRAP_LOCK_ATTEMPTS:?}"\n'
                f'exec "{real_flock}" "$@"\n',
                encoding="utf-8",
            )
            fake_flock.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
            environment["VALIDATION_ENTERED"] = str(entered)
            environment["VALIDATION_RELEASE"] = str(release)
            environment["BOOTSTRAP_LOCK_ATTEMPTS"] = str(attempts)

            first = subprocess.Popen(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            second: subprocess.Popen[str] | None = None
            first_output: tuple[str, str] | None = None
            second_output: tuple[str, str] | None = None
            both_attempted = False
            second_blocked = False
            tree_unchanged = False
            try:
                self.assertTrue(
                    wait_until(entered.exists, timeout=30.0),
                    "first validation did not start",
                )
                paused_tree = tree_fingerprint(root)
                second_args = list(BOOTSTRAP_ARGS)
                second_args[second_args.index("--name") + 1] = "SecondProject"
                second = subprocess.Popen(
                    ["bash", "scripts/setup/bootstrap-project.sh", *second_args],
                    cwd=root,
                    env=environment,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                both_attempted = wait_until(
                    lambda: (
                        attempts.exists()
                        and len(attempts.read_text().splitlines()) >= 2
                    ),
                    timeout=5.0,
                )
                second_blocked = second.poll() is None
                tree_unchanged = paused_tree == tree_fingerprint(root)
                release.touch()
                first_output = first.communicate(timeout=20)
                second_output = second.communicate(timeout=20)
            finally:
                release.touch()
                for child, output in (
                    (first, first_output),
                    (second, second_output),
                ):
                    if child is None or output is not None:
                        continue
                    if child.poll() is None:
                        child.terminate()
                    try:
                        child.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.communicate()
            assert first_output is not None
            first_stdout, first_stderr = first_output
            self.assertEqual(0, first.returncode, first_stdout + first_stderr)
            assert second is not None
            assert second_output is not None
            second_stdout, second_stderr = second_output
            self.assertTrue(
                both_attempted,
                "both bootstrap callers did not attempt the cooperative lock",
            )
            self.assertTrue(second_blocked, "second bootstrap bypassed the lock")
            self.assertTrue(tree_unchanged, "second bootstrap mutated the paused tree")
            self.assertNotEqual(0, second.returncode, second_stdout + second_stderr)
            loaded = load_module(
                root / "scripts/lib/project_template_identity.py",
                "project_template_identity_concurrent_fixture",
            ).load_identity(root)
            self.assertEqual(
                ("derived", "SampleProject"),
                (loaded.workspace_mode, loaded.project_name),
            )

    def test_external_updater_path_swap_cannot_write_outside_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            outside = container / "outside-intake.md"
            outside_content = b"external sentinel\n"
            outside.write_bytes(outside_content)
            swap_marker = container / "swap-complete"
            updater = root / "scripts/docs/update-doc-readme-index.sh"
            updater.write_text(
                "#!/usr/bin/env bash\n"
                'if [[ ! -e "${SWAP_MARKER:?}" ]]; then\n'
                '  target="$(git rev-parse --show-toplevel)/docs/01.requirements/0001-project-intake.md"\n'
                '  mkdir -p "$(dirname "$target")"\n  ln -s "${EXTERNAL_SENTINEL:?}" "$target"\n'
                '  : > "$SWAP_MARKER"\n'
                "fi\n"
                "exit 0\n",
                encoding="utf-8",
            )
            updater.chmod(0o755)
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                '[[ "${1:-}" != "validate-derived" ]] || exit 41\n'
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            environment = os.environ.copy()
            environment["EXTERNAL_SENTINEL"] = str(outside)
            environment["SWAP_MARKER"] = str(swap_marker)
            before = tree_fingerprint(root)

            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
            )

            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("symlink", (result.stdout + result.stderr).lower())
            self.assertEqual(outside_content, outside.read_bytes())
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual("template", identity.load_identity(root).workspace_mode)

    def test_failed_post_transition_validation_restores_entire_tree(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_release_workspace(root)
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "${1:-}" == "validate-derived" ]]; then exit 41; fi\n'
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            before = tree_fingerprint(root)
            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
            )
            self.assertEqual(41, result.returncode, result.stdout + result.stderr)
            after = tree_fingerprint(root)
            print(f"rollback tree sha256 before={before} after={after}")
            self.assertEqual(before, after)
            self.assertEqual("template", identity.load_identity(root).workspace_mode)

    def test_bootstrap_refuses_a_derived_workspace_without_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            write_identity(root, mode="derived", project_name="Existing")
            before = tree_fingerprint(root)
            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    *BOOTSTRAP_ARGS,
                ],
                cwd=root,
            )
            self.assertNotEqual(0, result.returncode)
            self.assertEqual(before, tree_fingerprint(root))


class MainOnlyDerivationTests(unittest.TestCase):
    def test_maintenance_history_is_refused_before_any_write(self) -> None:
        for mode in (("--dry-run",), ()):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / "fixture"
                copy_workspace(root)
                before = tree_fingerprint(root)

                result = run(
                    [
                        "bash",
                        "scripts/setup/bootstrap-project.sh",
                        *mode,
                        *BOOTSTRAP_ARGS,
                    ],
                    cwd=root,
                )

                output = result.stdout + result.stderr
                self.assertNotEqual(0, result.returncode, output)
                self.assertIn("derive a project only from main", output)
                self.assertIn("--single-branch --branch main", output)
                self.assertEqual(before, tree_fingerprint(root))
                self.assertEqual(
                    "template", identity.load_identity(root).workspace_mode
                )

    def test_a_maintenance_ref_beside_main_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "project"
            copy_release_workspace(root)
            maintenance = Path(directory) / "maintenance"
            copy_workspace(maintenance)
            fetched = run(
                [
                    "git",
                    "fetch",
                    "-q",
                    str(maintenance),
                    "HEAD:refs/remotes/origin/dev",
                ],
                cwd=root,
            )
            self.assertEqual(0, fetched.returncode, fetched.stderr)

            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    "--dry-run",
                    *BOOTSTRAP_ARGS,
                ],
                cwd=root,
            )

            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("derive a project only from main", result.stderr)


class UnsupportedRepositoryTests(unittest.TestCase):
    @staticmethod
    def dry_run(root: Path) -> subprocess.CompletedProcess[str]:
        return run(
            [
                "bash",
                "scripts/setup/bootstrap-project.sh",
                "--dry-run",
                *BOOTSTRAP_ARGS,
            ],
            cwd=root,
        )

    def test_a_shallow_clone_is_refused_before_any_write(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            copy_release_workspace(source)
            root = Path(directory) / "shallow"
            cloned = run(
                ["git", "clone", "-q", "--depth", "1", source.as_uri(), str(root)],
                cwd=Path(directory),
            )
            self.assertEqual(0, cloned.returncode, cloned.stderr)
            before = tree_fingerprint(root)

            result = self.dry_run(root)

            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("git fetch --unshallow", result.stderr)
            self.assertEqual(before, tree_fingerprint(root))

    def test_a_tree_outside_its_own_repository_is_refused(self) -> None:
        for nested in (False, True):
            with (
                self.subTest(nested=nested),
                tempfile.TemporaryDirectory() as directory,
            ):
                container = Path(directory)
                source = container / "source"
                copy_release_workspace(source)
                if nested:
                    run(["git", "init", "-q"], cwd=container)
                root = container / "tree"
                shutil.copytree(source, root, ignore=shutil.ignore_patterns(".git"))
                before = tree_fingerprint(root)

                result = self.dry_run(root)

                self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertIn("top level of its own Git repository", result.stderr)
                self.assertEqual(before, tree_fingerprint(root))


class BootstrapEndToEndTests(unittest.TestCase):
    def test_release_copy_bootstraps_under_real_activation_validation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "project"
            copy_release_workspace(root)
            registry_path = root / "docs/99.templates/registry.json"
            source_registry = json.loads(registry_path.read_text())
            cutover = source_registry["lifecycle_controls"]["document_contract_cutover"]
            self.assertNotIn(
                "profile_migrations", source_registry["lifecycle_controls"]
            )
            source_registry["lifecycle_controls"]["spec_plan_authority_adoption"] = {
                "from_schema_version": "4.0.0",
                "cutover": "first-spec-plan-authority-only-commit",
            }
            registry_path.write_text(json.dumps(source_registry))

            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("Bootstrapping complete", result.stdout)
            self.assertEqual("derived", identity.load_identity(root).workspace_mode)
            registry = json.loads(
                (root / "docs/99.templates/registry.json").read_text(encoding="utf-8")
            )
            self.assertNotIn("profile_migrations", registry["lifecycle_controls"])
            self.assertNotIn(
                "spec_plan_authority_adoption", registry["lifecycle_controls"]
            )
            self.assertEqual(
                cutover, registry["lifecycle_controls"]["document_contract_cutover"]
            )
            self.assertEqual(
                {"REQ": 1}, registry["identity_controls"]["issued_high_water"]
            )
            self.assertIn(
                'artifact_id: "REQ-0001"',
                (root / "docs/01.requirements/0001-project-intake.md").read_text(
                    encoding="utf-8"
                ),
            )


if __name__ == "__main__":
    unittest.main()
