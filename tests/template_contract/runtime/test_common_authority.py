"""Exercise the common authority root without following external entries."""

from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tests.template_contract.support.runtime_support import RUNTIME_SCAN


class CommonAuthorityTests(unittest.TestCase):
    def make_root(self, root: Path) -> Path:
        authority = root / ".agents"
        authority.mkdir()
        (authority / "README.md").write_text("# Common authority\n")
        for name in (
            "evaluations",
            "governance",
            "knowledge",
            "prompts",
            "roles",
            "skills",
        ):
            (authority / name).mkdir()
        return authority

    def findings(self, root: Path) -> list[str]:
        errors: list[str] = []
        RUNTIME_SCAN.validate_common_authority(errors, root=root)
        return errors

    def test_regular_common_root_is_admitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_root(root)
            self.assertEqual([], self.findings(root))

    def test_evaluations_is_required(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            authority = self.make_root(root)
            (authority / "evaluations").rmdir()
            self.assertTrue(
                any(".agents/evaluations" in item for item in self.findings(root))
            )

    def test_missing_required_child_and_unexpected_local_state_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            authority = self.make_root(root)
            (authority / "roles").rmdir()
            (authority / "memory").mkdir()
            errors = self.findings(root)
            self.assertTrue(any("roles" in item for item in errors), errors)
            self.assertTrue(any("memory" in item for item in errors), errors)

    def test_external_and_broken_links_are_not_followed(self) -> None:
        for target in ("missing", "/tmp"):
            with (
                self.subTest(target=target),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                authority = self.make_root(root)
                (authority / "skills" / "linked").symlink_to(target)
                errors = self.findings(root)
                self.assertTrue(any("symlink" in item for item in errors), errors)

    def test_root_symlink_is_not_a_common_authority(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".agents").symlink_to("missing")
            self.assertTrue(self.findings(root))

    def test_nested_mount_and_inspection_failure_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            authority = self.make_root(root)
            original_is_mount = Path.is_mount
            with mock.patch.object(
                Path,
                "is_mount",
                autospec=True,
                side_effect=lambda path: (
                    path == authority / "skills" or original_is_mount(path)
                ),
            ):
                errors = self.findings(root)
            self.assertTrue(any("mount" in item for item in errors), errors)
            with mock.patch.object(
                Path, "iterdir", side_effect=PermissionError("locked")
            ):
                self.assertTrue(self.findings(root))

    def test_old_root_directory_or_broken_link_is_rejected(self) -> None:
        for entry_kind in ("directory", "symlink"):
            with (
                self.subTest(entry_kind=entry_kind),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self.make_root(root)
                old_root = root / "docs/00.agent-governance"
                old_root.parent.mkdir()
                if entry_kind == "directory":
                    old_root.mkdir()
                else:
                    old_root.symlink_to("missing")
                self.assertTrue(self.findings(root))
