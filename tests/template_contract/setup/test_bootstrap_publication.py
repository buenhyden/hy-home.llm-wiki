#!/usr/bin/env python3
"""Verify bootstrap dry-run output, transform publication, and stage history."""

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


class BootstrapDryRunTests(unittest.TestCase):
    def test_dry_run_preserves_manifest_bytes_and_repository_status(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_release_workspace(root)
            manifest = root / ".project-template.json"
            before_bytes = manifest.read_bytes()
            before_tree = tree_fingerprint(root)
            before_status = run(
                ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
                cwd=root,
            ).stdout
            result = run(
                [
                    "bash",
                    str(root / "scripts/setup/bootstrap-project.sh"),
                    "--dry-run",
                    *BOOTSTRAP_ARGS,
                ],
                cwd=root,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(before_bytes, manifest.read_bytes())
            print(f"dry-run manifest sha256={hashlib.sha256(before_bytes).hexdigest()}")
            self.assertEqual(before_tree, tree_fingerprint(root))
            after_status = run(
                ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
                cwd=root,
            ).stdout
            self.assertEqual(before_status, after_status)

    def test_dry_run_rejects_invalid_project_names(self) -> None:
        for project_name in (" SampleProject", "Sample\u0085Project"):
            with self.subTest(project_name=project_name):
                arguments = list(BOOTSTRAP_ARGS)
                arguments[arguments.index("--name") + 1] = project_name
                result = run(
                    ["bash", str(BOOTSTRAP), "--dry-run", *arguments],
                    cwd=ROOT,
                )
                self.assertNotEqual(
                    0,
                    result.returncode,
                    result.stdout + result.stderr,
                )

    def test_skip_derived_validation_option_is_rejected(self) -> None:
        result = run(
            [
                "bash",
                str(BOOTSTRAP),
                "--dry-run",
                "--skip-derived-validation",
                *BOOTSTRAP_ARGS,
            ],
            cwd=ROOT,
        )
        self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("Unknown option", result.stdout + result.stderr)


class BootstrapTransformPublicationTests(unittest.TestCase):
    @staticmethod
    def stub_derived_validation(root: Path) -> None:
        ws = root / "scripts/ws.sh"
        ws.write_text(
            "#!/usr/bin/env bash\n"
            '[[ "${1:-}" != "validate-derived" ]] || exit 0\n'
            "exit 0\n",
            encoding="utf-8",
        )
        ws.chmod(0o755)

    @staticmethod
    def install_targeted_python_wrapper(
        container: Path,
        *,
        target: Path,
        sitecustomize: str | None = None,
    ) -> tuple[Path, dict[str, str]]:
        fake_bin = container / "fake-bin"
        fake_bin.mkdir()
        real_python = shutil.which("python3")
        if real_python is None:
            raise AssertionError("python3 test prerequisite unavailable")
        environment = os.environ.copy()
        if sitecustomize is not None:
            unsafe_site = container / "targeted-site"
            unsafe_site.mkdir()
            (unsafe_site / "sitecustomize.py").write_text(
                sitecustomize,
                encoding="utf-8",
            )
            environment["BOOTSTRAP_TARGETED_SITE"] = str(unsafe_site)
        fake_python = fake_bin / "python3"
        fake_python.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            'for argument in "$@"; do\n'
            '  if [[ "$argument" == "${BOOTSTRAP_TRANSFORM_TARGET:?}" ]]; then\n'
            + (
                '    export PYTHONPATH="${BOOTSTRAP_TARGETED_SITE:?}"\n'
                if sitecustomize is not None
                else ""
            )
            + '    : > "${BOOTSTRAP_TRANSFORM_ENTERED:?}"\n'
            '    if [[ -n "${BOOTSTRAP_TRANSFORM_RELEASE:-}" ]]; then\n'
            '      while [[ ! -e "$BOOTSTRAP_TRANSFORM_RELEASE" ]]; do sleep 0.02; done\n'
            "    fi\n"
            "    break\n"
            "  fi\n"
            "done\n"
            f'exec "{real_python}" "$@"\n',
            encoding="utf-8",
        )
        fake_python.chmod(0o755)
        environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
        environment["BOOTSTRAP_TRANSFORM_TARGET"] = str(target)
        environment["BOOTSTRAP_TRANSFORM_ENTERED"] = str(
            container / "transform-entered"
        )
        return Path(environment["BOOTSTRAP_TRANSFORM_ENTERED"]), environment

    def test_changed_literal_and_exact_line_transforms_preserve_bytes_and_modes(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            self.stub_derived_validation(root)
            readme = root / "README.md"
            readme.write_bytes(b"# Project-Template\r\nliteral tail")
            readme.chmod(0o640)
            design = root / "DESIGN.md"
            design.write_bytes(
                b"version: <string>\r\nname: <string>\ndescription: <string>"
            )
            design.chmod(0o600)

            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    *BOOTSTRAP_ARGS,
                    "--desc",
                    "Derived description",
                ],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(b"# SampleProject\r\nliteral tail", readme.read_bytes())
            self.assertEqual(0o640, stat.S_IMODE(readme.stat().st_mode))
            self.assertEqual(
                b'version: "alpha"\r\n'
                b'name: "SampleProject"\n'
                b'description: "Derived description"',
                design.read_bytes(),
            )
            self.assertEqual(0o600, stat.S_IMODE(design.stat().st_mode))
            derived = load_module(
                root / "scripts/lib/project_template_identity.py",
                "project_template_identity_transform_output_fixture",
            ).load_identity(root)
            self.assertEqual(
                ("derived", "SampleProject"),
                (derived.workspace_mode, derived.project_name),
            )
            self.assertEqual([], list(root.rglob(".*.bootstrap-*.tmp")))

    def test_unchanged_transform_calls_preserve_inode_bytes_mode_and_mtime(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_release_workspace(root)
            self.stub_derived_validation(root)
            design = root / "DESIGN.md"
            design.write_bytes(b"custom: value\r\nno-final-newline")
            design.chmod(0o640)
            github_fixture = root / ".github/unchanged-transform.txt"
            github_fixture.write_bytes(b"security@example.com\r\nunchanged")
            github_fixture.chmod(0o600)
            before = {
                path: (
                    path.read_bytes(),
                    path.stat().st_ino,
                    stat.S_IMODE(path.stat().st_mode),
                    path.stat().st_mtime_ns,
                )
                for path in (design, github_fixture)
            }

            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    *BOOTSTRAP_ARGS,
                    "--security-email",
                    "security@example.com",
                ],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            after = {
                path: (
                    path.read_bytes(),
                    path.stat().st_ino,
                    stat.S_IMODE(path.stat().st_mode),
                    path.stat().st_mtime_ns,
                )
                for path in (design, github_fixture)
            }
            self.assertEqual(before, after)
            self.assertEqual([], list(root.rglob(".*.bootstrap-*.tmp")))

    def test_literal_transform_rejects_parent_replacement_without_external_write(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            self.stub_derived_validation(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            target_parent = root / ".github"
            target = target_parent / "CODEOWNERS"
            displaced_parent = container / "displaced-github"
            outside_parent = container / "outside-github"
            outside_parent.mkdir()
            outside_target = outside_parent / target.name
            outside_content = b"# Project-Template external sentinel\n"
            outside_target.write_bytes(outside_content)
            entered, environment = self.install_targeted_python_wrapper(
                container,
                target=target,
            )
            release = container / "transform-release"
            environment["BOOTSTRAP_TRANSFORM_RELEASE"] = str(release)
            environment["TMPDIR"] = str(transaction_root)
            before = tree_fingerprint(root)

            process = subprocess.Popen(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                self.assertTrue(
                    wait_until(entered.exists, timeout=90.0),
                    "bootstrap never reached the literal transform barrier",
                )
                target_parent.rename(displaced_parent)
                target_parent.symlink_to(outside_parent, target_is_directory=True)
                release.touch()
                stdout, stderr = process.communicate(timeout=60)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()

            self.assertNotEqual(0, process.returncode, stdout + stderr)
            self.assertEqual(outside_content, outside_target.read_bytes())
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual(
                [], list(transaction_root.glob("project-template-bootstrap.*"))
            )

    def test_exact_line_transform_rejects_final_hardlink_replacement(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            self.stub_derived_validation(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            target = root / "DESIGN.md"
            target.write_bytes(b"version: <string>\n")
            outside = container / "outside-design.md"
            outside_content = b"version: <string>\n"
            outside.write_bytes(outside_content)
            entered, environment = self.install_targeted_python_wrapper(
                container,
                target=target,
            )
            release = container / "transform-release"
            environment["BOOTSTRAP_TRANSFORM_RELEASE"] = str(release)
            environment["TMPDIR"] = str(transaction_root)
            before = tree_fingerprint(root)

            process = subprocess.Popen(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                self.assertTrue(
                    wait_until(entered.exists, timeout=90.0),
                    "bootstrap never reached the exact-line transform barrier",
                )
                target.unlink()
                os.link(outside, target)
                release.touch()
                stdout, stderr = process.communicate(timeout=60)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()

            self.assertNotEqual(0, process.returncode, stdout + stderr)
            self.assertEqual(outside_content, outside.read_bytes())
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual(
                [], list(transaction_root.glob("project-template-bootstrap.*"))
            )

    def test_transform_rejects_a_fifo_source_without_blocking(self) -> None:
        import signal

        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            self.stub_derived_validation(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            target = root / "DESIGN.md"
            target.write_bytes(b"version: <string>\n")
            entered, environment = self.install_targeted_python_wrapper(
                container,
                target=target,
            )
            release = container / "transform-release"
            environment["BOOTSTRAP_TRANSFORM_RELEASE"] = str(release)
            environment["TMPDIR"] = str(transaction_root)
            before = tree_fingerprint(root)

            process = subprocess.Popen(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
            blocked = False
            try:
                self.assertTrue(
                    wait_until(entered.exists, timeout=90.0),
                    "bootstrap never reached the FIFO transform barrier",
                )
                target.unlink()
                os.mkfifo(target, 0o600)
                release.touch()
                try:
                    stdout, stderr = process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    blocked = True
                    os.killpg(process.pid, signal.SIGKILL)
                    stdout, stderr = process.communicate()
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.communicate()

            self.assertFalse(
                blocked,
                "transform source open blocked before regular-file validation",
            )
            self.assertNotEqual(0, process.returncode, stdout + stderr)
            self.assertIn(
                "single-link regular file",
                (stdout + stderr).lower(),
            )
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual(
                [], list(transaction_root.glob("project-template-bootstrap.*"))
            )

    def test_transform_fails_closed_without_required_capability_and_rolls_back(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            self.stub_derived_validation(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            target = root / "DESIGN.md"
            target.write_bytes(b"version: <string>\n")
            entered, environment = self.install_targeted_python_wrapper(
                container,
                target=target,
                sitecustomize="import os\ndel os.O_NOFOLLOW\n",
            )
            environment["TMPDIR"] = str(transaction_root)
            before = tree_fingerprint(root)

            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
            )

            self.assertTrue(entered.exists())
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn(
                "safe filesystem",
                (result.stdout + result.stderr).lower(),
            )
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual(
                [], list(transaction_root.glob("project-template-bootstrap.*"))
            )

    def test_transform_publish_failure_cleans_temp_and_rolls_back(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            self.stub_derived_validation(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            target = root / "DESIGN.md"
            target.write_bytes(b"version: <string>\n")
            rename_marker = container / "rename-attempted"
            cleanup_marker = container / "temp-cleaned"
            sitecustomize = textwrap.dedent(
                """\
                import os
                from pathlib import Path

                real_rename = os.rename
                real_unlink = os.unlink

                def fail_publication(source, destination, *args, **kwargs):
                    if ".bootstrap-" in os.fsdecode(source):
                        Path(os.environ["BOOTSTRAP_RENAME_MARKER"]).write_text(
                            os.fsdecode(source), encoding="utf-8"
                        )
                        raise OSError("injected descriptor-relative rename failure")
                    return real_rename(source, destination, *args, **kwargs)

                def record_cleanup(path, *args, **kwargs):
                    if ".bootstrap-" in os.fsdecode(path):
                        Path(os.environ["BOOTSTRAP_CLEANUP_MARKER"]).write_text(
                            os.fsdecode(path), encoding="utf-8"
                        )
                    return real_unlink(path, *args, **kwargs)

                os.rename = fail_publication
                os.unlink = record_cleanup
                os.supports_dir_fd.discard(real_rename)
                os.supports_dir_fd.add(fail_publication)
                os.supports_dir_fd.discard(real_unlink)
                os.supports_dir_fd.add(record_cleanup)
                """
            )
            entered, environment = self.install_targeted_python_wrapper(
                container,
                target=target,
                sitecustomize=sitecustomize,
            )
            environment["TMPDIR"] = str(transaction_root)
            environment["BOOTSTRAP_RENAME_MARKER"] = str(rename_marker)
            environment["BOOTSTRAP_CLEANUP_MARKER"] = str(cleanup_marker)
            before = tree_fingerprint(root)

            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
            )

            self.assertTrue(entered.exists())
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertTrue(rename_marker.is_file(), result.stdout + result.stderr)
            self.assertTrue(cleanup_marker.is_file(), result.stdout + result.stderr)
            self.assertEqual(rename_marker.read_text(), cleanup_marker.read_text())
            self.assertEqual([], list(root.rglob(".*.bootstrap-*.tmp")))
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual(
                [], list(transaction_root.glob("project-template-bootstrap.*"))
            )


class BootstrapStageHistoryTests(unittest.TestCase):
    @staticmethod
    def bootstrap_fixture(directory: str) -> tuple[Path, Path]:
        root = Path(directory) / "fixture"
        copy_release_workspace(root)
        ws = root / "scripts/ws.sh"
        ws.write_text(
            "#!/usr/bin/env bash\n"
            '[[ "${1:-}" != "validate-derived" ]] || exit 0\n'
            "exit 0\n",
            encoding="utf-8",
        )
        ws.chmod(0o755)
        history = root / "docs/03.specs/9999-template-history/history.txt"
        history.parent.mkdir(parents=True)
        history.write_text("template Stage 03 history\n", encoding="utf-8")
        return root, history

    def test_bootstrap_stage03_root_matches_the_registered_active_topology(
        self,
    ) -> None:
        from scripts.validation import workspace_distribution

        script_stage03 = {
            stage.removeprefix("docs/")
            for stage in workspace_distribution.DISTRIBUTION_CONTENT_DIRS
            if stage.startswith("docs/03.")
        }
        registry = json.loads(
            (ROOT / "docs/99.templates/registry.json").read_text(encoding="utf-8")
        )
        registered_stage03 = {
            root.removeprefix("docs/")
            for root in registry["topology_controls"]["active_roots"]
            if root.startswith("docs/03.")
        }
        self.assertEqual(registered_stage03, script_stage03)

    def test_default_bootstrap_resets_current_stage03_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, history = self.bootstrap_fixture(directory)

            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    *BOOTSTRAP_ARGS,
                    "--codeowners-prefix",
                    "@sample",
                ],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertFalse(history.exists())
            metadata = run(
                [
                    "python3",
                    "scripts/validation/delivery.py",
                    "metadata",
                    "--strict-derived",
                ],
                cwd=root,
            )
            self.assertEqual(0, metadata.returncode, metadata.stdout + metadata.stderr)
            self.assertIn(
                "(./0001-project-intake.md)",
                (root / "docs/01.requirements/README.md").read_text(),
            )
            self.assertEqual(
                [Path("README.md")],
                sorted(
                    path.relative_to(root / "docs/03.specs")
                    for path in (root / "docs/03.specs").rglob("*")
                    if path.is_file()
                ),
            )

    def test_keep_template_history_is_rejected_without_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, history = self.bootstrap_fixture(directory)
            before = tree_fingerprint(root)

            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    "--keep-template-history",
                    *BOOTSTRAP_ARGS,
                ],
                cwd=root,
            )

            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("Unknown option", result.stdout + result.stderr)
            self.assertEqual(before, tree_fingerprint(root))

    def test_dry_run_reports_the_registry_rewrite(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_release_workspace(root)

            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    "--dry-run",
                    *BOOTSTRAP_ARGS,
                ],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("[DRY] docs/99.templates/registry.json", result.stdout)

    def test_exclusions_hold_under_a_glob_character_in_the_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _ = self.bootstrap_fixture(str(Path(directory) / "glob[x]"))
            before = {
                surface: tree_fingerprint(root / surface)
                for surface in (".agents", "scripts")
            }

            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(
                before,
                {surface: tree_fingerprint(root / surface) for surface in before},
            )

    def test_name_replacement_leaves_policy_and_scripts_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root, _ = self.bootstrap_fixture(directory)
            before = {
                surface: tree_fingerprint(root / surface)
                for surface in (".agents", "scripts")
            }

            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(
                before,
                {surface: tree_fingerprint(root / surface) for surface in before},
            )


if __name__ == "__main__":
    unittest.main()
