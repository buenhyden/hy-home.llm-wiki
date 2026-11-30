#!/usr/bin/env python3
"""Verify bootstrap requirement package write safety."""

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
from scripts.lib import document_contracts


class BootstrapPrdWriteSafetyTests(unittest.TestCase):
    def test_bootstrap_prd_write_rejects_hardlink_swap_after_precheck(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            outside = container / "outside-hardlinked-prd.md"
            outside_content = b"external hardlink sentinel must remain unchanged\n"
            outside.write_bytes(outside_content)
            target = root / "docs/01.requirements/0001-project-intake.md"
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                '[[ "${1:-}" != "validate-derived" ]] || exit 0\n'
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            entered = container / "prd-hardlink-write-entered"
            release = container / "prd-hardlink-write-release"
            fake_bin = container / "fake-bin"
            fake_bin.mkdir()
            real_python = shutil.which("python3")
            self.assertIsNotNone(real_python)
            fake_python = fake_bin / "python3"
            fake_python.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                'for argument in "$@"; do\n'
                '  if [[ "$argument" == "${BOOTSTRAP_RACE_TARGET:?}" ]]; then\n'
                '    : > "${BOOTSTRAP_RACE_ENTERED:?}"\n'
                '    while [[ ! -e "${BOOTSTRAP_RACE_RELEASE:?}" ]]; do sleep 0.02; done\n'
                "    break\n"
                "  fi\n"
                "done\n"
                f'exec "{real_python}" "$@"\n',
                encoding="utf-8",
            )
            fake_python.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
            environment["TMPDIR"] = str(transaction_root)
            environment["BOOTSTRAP_RACE_TARGET"] = str(target)
            environment["BOOTSTRAP_RACE_ENTERED"] = str(entered)
            environment["BOOTSTRAP_RACE_RELEASE"] = str(release)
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
                    "bootstrap never reached the hardlink write barrier",
                )
                self.assertFalse(target.exists())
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
            self.assertEqual("template", identity.load_identity(root).workspace_mode)
            self.assertEqual(
                [], list(transaction_root.glob("project-template-bootstrap.*"))
            )

    def test_bootstrap_prd_write_rejects_symlink_swap_after_precheck(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            outside = container / "outside-prd.md"
            outside_content = b"external sentinel must remain unchanged\n"
            outside.write_bytes(outside_content)
            target = root / "docs/01.requirements/0001-project-intake.md"
            entered = container / "prd-write-entered"
            release = container / "prd-write-release"
            fake_bin = container / "fake-bin"
            fake_bin.mkdir()
            real_python = shutil.which("python3")
            self.assertIsNotNone(real_python)
            fake_python = fake_bin / "python3"
            fake_python.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                'for argument in "$@"; do\n'
                '  if [[ "$argument" == "${BOOTSTRAP_RACE_TARGET:?}" ]]; then\n'
                '    : > "${BOOTSTRAP_RACE_ENTERED:?}"\n'
                '    while [[ ! -e "${BOOTSTRAP_RACE_RELEASE:?}" ]]; do sleep 0.02; done\n'
                "    break\n"
                "  fi\n"
                "done\n"
                f'exec "{real_python}" "$@"\n',
                encoding="utf-8",
            )
            fake_python.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
            environment["TMPDIR"] = str(transaction_root)
            environment["BOOTSTRAP_RACE_TARGET"] = str(target)
            environment["BOOTSTRAP_RACE_ENTERED"] = str(entered)
            environment["BOOTSTRAP_RACE_RELEASE"] = str(release)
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
                    "bootstrap never reached the PRD write barrier",
                )
                self.assertFalse(target.exists())
                target.symlink_to(outside)
                release.touch()
                stdout, stderr = process.communicate(timeout=60)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()

            self.assertNotEqual(0, process.returncode, stdout + stderr)
            self.assertEqual(outside_content, outside.read_bytes())
            self.assertEqual(before, tree_fingerprint(root))
            self.assertEqual("template", identity.load_identity(root).workspace_mode)
            self.assertEqual(
                [], list(transaction_root.glob("project-template-bootstrap.*"))
            )

    def test_bootstrap_prd_write_rejects_parent_swap_after_precheck(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            target_parent = root / "docs/01.requirements"
            displaced_parent = container / "displaced-requirements"
            outside_parent = container / "outside-requirements"
            outside_parent.mkdir()
            outside_target = outside_parent / "0001-project-intake.md"
            outside_content = b"external parent sentinel must remain unchanged\n"
            outside_target.write_bytes(outside_content)
            target = target_parent / outside_target.name
            entered = container / "prd-parent-write-entered"
            release = container / "prd-parent-write-release"
            fake_bin = container / "fake-bin"
            fake_bin.mkdir()
            real_python = shutil.which("python3")
            self.assertIsNotNone(real_python)
            fake_python = fake_bin / "python3"
            fake_python.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                'for argument in "$@"; do\n'
                '  if [[ "$argument" == "${BOOTSTRAP_RACE_TARGET:?}" ]]; then\n'
                '    : > "${BOOTSTRAP_RACE_ENTERED:?}"\n'
                '    while [[ ! -e "${BOOTSTRAP_RACE_RELEASE:?}" ]]; do sleep 0.02; done\n'
                "    break\n"
                "  fi\n"
                "done\n"
                f'exec "{real_python}" "$@"\n',
                encoding="utf-8",
            )
            fake_python.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
            environment["TMPDIR"] = str(transaction_root)
            environment["BOOTSTRAP_RACE_TARGET"] = str(target)
            environment["BOOTSTRAP_RACE_ENTERED"] = str(entered)
            environment["BOOTSTRAP_RACE_RELEASE"] = str(release)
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
                    "bootstrap never reached the parent write barrier",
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
            self.assertEqual("template", identity.load_identity(root).workspace_mode)
            self.assertEqual(
                [], list(transaction_root.glob("project-template-bootstrap.*"))
            )
            self.assertEqual([outside_target], sorted(outside_parent.iterdir()))

    def test_bootstrap_prd_write_fails_closed_without_safe_primitives(self) -> None:
        mutations = {
            "nofollow": "del os.O_NOFOLLOW\n",
            "directory": "del os.O_DIRECTORY\n",
            "dir-fd": "os.supports_dir_fd.discard(os.open)\n",
            "rename-dir-fd": "os.supports_dir_fd.discard(os.rename)\n",
        }
        for primitive, mutation in mutations.items():
            with (
                self.subTest(primitive=primitive),
                tempfile.TemporaryDirectory() as directory,
            ):
                container = Path(directory)
                root = container / "fixture"
                copy_release_workspace(root)
                transaction_root = container / "transactions"
                transaction_root.mkdir()
                target = root / "docs/01.requirements/0001-project-intake.md"
                ws = root / "scripts/ws.sh"
                ws.write_text(
                    "#!/usr/bin/env bash\n"
                    '[[ "${1:-}" != "validate-derived" ]] || exit 0\n'
                    "exit 0\n",
                    encoding="utf-8",
                )
                ws.chmod(0o755)
                unsafe_site = container / "unsafe-site"
                unsafe_site.mkdir()
                (unsafe_site / "sitecustomize.py").write_text(
                    "import os\n" + mutation,
                    encoding="utf-8",
                )
                fake_bin = container / "fake-bin"
                fake_bin.mkdir()
                real_python = shutil.which("python3")
                self.assertIsNotNone(real_python)
                fake_python = fake_bin / "python3"
                fake_python.write_text(
                    "#!/usr/bin/env bash\n"
                    "set -euo pipefail\n"
                    'for argument in "$@"; do\n'
                    '  if [[ "$argument" == "${BOOTSTRAP_UNSAFE_TARGET:?}" ]]; then\n'
                    '    export PYTHONPATH="${BOOTSTRAP_UNSAFE_SITE:?}"\n'
                    "    break\n"
                    "  fi\n"
                    "done\n"
                    f'exec "{real_python}" "$@"\n',
                    encoding="utf-8",
                )
                fake_python.chmod(0o755)
                environment = os.environ.copy()
                environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
                environment["TMPDIR"] = str(transaction_root)
                environment["BOOTSTRAP_UNSAFE_TARGET"] = str(target)
                environment["BOOTSTRAP_UNSAFE_SITE"] = str(unsafe_site)
                before = tree_fingerprint(root)

                result = run(
                    ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                    cwd=root,
                    env=environment,
                )

                self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertIn(
                    "safe filesystem", (result.stdout + result.stderr).lower()
                )
                self.assertEqual(before, tree_fingerprint(root))
                self.assertEqual(
                    "template", identity.load_identity(root).workspace_mode
                )
                self.assertEqual(
                    [], list(transaction_root.glob("project-template-bootstrap.*"))
                )

    def test_bootstrap_prd_write_preserves_generator_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            container = Path(directory)
            root = container / "fixture"
            copy_release_workspace(root)
            transaction_root = container / "transactions"
            transaction_root.mkdir()
            capture = container / "generated-prd.bin"
            target = root / "docs/01.requirements/0001-project-intake.md"
            ws = root / "scripts/ws.sh"
            ws.write_text(
                "#!/usr/bin/env bash\n"
                '[[ "${1:-}" != "validate-derived" ]] || exit 0\n'
                "exit 0\n",
                encoding="utf-8",
            )
            ws.chmod(0o755)
            fake_bin = container / "fake-bin"
            fake_bin.mkdir()
            real_python = shutil.which("python3")
            self.assertIsNotNone(real_python)
            fake_python = fake_bin / "python3"
            fake_python.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                'for argument in "$@"; do\n'
                '  if [[ "$argument" == "docs/01.requirements/0001-project-intake.md" ]]; then\n'
                f'    "{real_python}" "$@" | tee "${{BOOTSTRAP_GENERATOR_CAPTURE:?}}"\n'
                '    printf "\\n" | tee -a "${BOOTSTRAP_GENERATOR_CAPTURE:?}"\n'
                "    exit 0\n"
                "  fi\n"
                "done\n"
                f'exec "{real_python}" "$@"\n',
                encoding="utf-8",
            )
            fake_python.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
            environment["TMPDIR"] = str(transaction_root)
            environment["BOOTSTRAP_GENERATOR_CAPTURE"] = str(capture)

            result = run(
                ["bash", "scripts/setup/bootstrap-project.sh", *BOOTSTRAP_ARGS],
                cwd=root,
                env=environment,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            generated = capture.read_bytes()
            self.assertTrue(generated.endswith(b"\n\n"), generated[-32:])
            self.assertEqual(generated, target.read_bytes())
            registry, registry_errors = document_contracts.load_registry(
                root / "docs/99.templates/registry.json", repo_root=root
            )
            self.assertEqual([], registry_errors)
            self.assertIsNotNone(registry)
            assert registry is not None
            self.assertEqual(
                [],
                document_contracts.validate_document(
                    registry,
                    path=target.relative_to(root).as_posix(),
                    text=target.read_text(encoding="utf-8"),
                    root=root,
                ),
            )
            self.assertEqual("derived", identity.load_identity(root).workspace_mode)
            self.assertEqual(
                [], list(transaction_root.glob("project-template-bootstrap.*"))
            )


if __name__ == "__main__":
    unittest.main()
