"""Cross-link source discovery stays inside a controlled repository tree."""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/validation"))
import documents  # noqa: E402


class CrossLinkSourceConfinementTests(unittest.TestCase):
    def test_registry_symlink_is_rejected_before_external_read(self) -> None:
        """Registry loading cannot follow a link outside the repository."""
        for linked_ancestor in (False, True):
            with (
                self.subTest(linked_ancestor=linked_ancestor),
                tempfile.TemporaryDirectory() as directory,
            ):
                parent = Path(directory)
                repository = parent / "repository"
                repository.mkdir()
                outside = parent / "outside-registry.json"
                outside.write_text("{}\n", encoding="utf-8")
                if linked_ancestor:
                    external_dir = parent / "outside-directory"
                    external_dir.mkdir()
                    (external_dir / "registry.json").write_text(
                        "{}\n", encoding="utf-8"
                    )
                    protected = external_dir / "registry.json"
                    (repository / "docs").mkdir()
                    (repository / "docs/99.templates").symlink_to(
                        external_dir, target_is_directory=True
                    )
                else:
                    protected = outside
                    target = repository / "docs/99.templates/registry.json"
                    target.parent.mkdir(parents=True)
                    target.symlink_to(outside)
                reads: list[Path] = []
                original = Path.read_bytes

                def audited(path: Path, *args: object, **kwargs: object) -> bytes:
                    if path.resolve() == protected:
                        reads.append(path)
                    return original(path, *args, **kwargs)

                output = io.StringIO()
                with (
                    patch.dict(os.environ, {"PROJECT_TEMPLATE_ROOT": str(repository)}),
                    patch.object(Path, "read_bytes", audited),
                    contextlib.redirect_stdout(output),
                ):
                    status = documents._validate_cross_links()
                self.assertEqual(1, status)
                self.assertEqual([], reads)

    def test_actions_context_scans_a_confined_local_fixture(self) -> None:
        """The public selector must execute the confined scanner in Actions context."""
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            (repository / "README.md").write_text(
                "# safe synthetic source\n", encoding="utf-8"
            )
            registry = repository / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            registry.write_text("{}\n", encoding="utf-8")
            output = io.StringIO()
            with (
                patch.dict(
                    os.environ,
                    {
                        "PROJECT_TEMPLATE_ROOT": str(repository),
                        "GITHUB_ACTIONS": "true",
                    },
                ),
                patch.object(
                    documents,
                    "load_registry",
                    return_value=(SimpleNamespace(profiles=()), []),
                ),
                contextlib.redirect_stdout(output),
                contextlib.redirect_stderr(output),
            ):
                status = documents.main(["cross-links"])
            self.assertEqual(0, status, output.getvalue())

    def test_linked_markdown_sources_are_rejected_before_external_read(self) -> None:
        """An attacker-controlled link cannot make the scanner read an outside file."""
        for source in ("README.md", "docs/source.md", ".claude"):
            with (
                self.subTest(source=source),
                tempfile.TemporaryDirectory() as directory,
            ):
                parent = Path(directory)
                repository = parent / "repository"
                repository.mkdir()
                registry = repository / "docs/99.templates/registry.json"
                registry.parent.mkdir(parents=True)
                registry.write_text("{}\n", encoding="utf-8")
                outside = parent / "outside.md"
                outside.write_text("# synthetic outside marker\n", encoding="utf-8")
                linked = repository / source
                linked.parent.mkdir(parents=True, exist_ok=True)
                if source == ".claude":
                    external_directory = parent / "outside-directory"
                    external_directory.mkdir()
                    (external_directory / "source.md").write_text(
                        "# synthetic outside marker\n", encoding="utf-8"
                    )
                    linked.symlink_to(external_directory, target_is_directory=True)
                    protected = external_directory / "source.md"
                else:
                    linked.symlink_to(outside)
                    protected = outside

                reads: list[Path] = []
                original = Path.read_text

                def audited_read(path: Path, *args: object, **kwargs: object) -> str:
                    if path.resolve() == protected:
                        reads.append(path)
                    return original(path, *args, **kwargs)

                output = io.StringIO()
                with (
                    patch.dict(
                        os.environ,
                        {
                            "PROJECT_TEMPLATE_ROOT": str(repository),
                            "GITHUB_ACTIONS": "true",
                        },
                    ),
                    patch.object(
                        documents,
                        "load_registry",
                        return_value=(SimpleNamespace(profiles=()), []),
                    ),
                    patch.object(Path, "read_text", audited_read),
                    contextlib.redirect_stdout(output),
                ):
                    status = documents._validate_cross_links()
                self.assertEqual(1, status)
                self.assertIn("SOURCE", output.getvalue())
                self.assertEqual([], reads)


if __name__ == "__main__":
    unittest.main()
