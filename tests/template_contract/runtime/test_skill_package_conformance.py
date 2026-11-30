"""Check bounded Skill resource graphs and prepared package copies."""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.template_contract.support.runtime_support import SKILL_QUALITY


class SkillPackageGraphTests(unittest.TestCase):
    def test_missing_transitive_target_and_orphan_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / "probe"
            (package / "references").mkdir(parents=True)
            entry = package / "SKILL.md"
            entry.write_text("[Index](./references/index.md)\n", encoding="utf-8")
            (package / "references/index.md").write_text(
                "[Missing](./missing.md)\n", encoding="utf-8"
            )
            (package / "references/orphan.md").write_text("Orphan\n", encoding="utf-8")
            findings = SKILL_QUALITY.governed_skill_bundle_findings([entry])
            self.assertTrue(any("missing.md" in item for item in findings), findings)
            self.assertTrue(any("orphan.md" in item for item in findings), findings)

    def test_reachable_cycle_is_finite_and_not_orphaned(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / "probe"
            (package / "references").mkdir(parents=True)
            entry = package / "SKILL.md"
            entry.write_text("[A](./references/a.md)\n", encoding="utf-8")
            (package / "references/a.md").write_text("[B](./b.md)\n", encoding="utf-8")
            (package / "references/b.md").write_text("[A](./a.md)\n", encoding="utf-8")
            self.assertEqual([], SKILL_QUALITY.governed_skill_bundle_findings([entry]))

    def test_escape_symlink_and_unreadable_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            package = root / ".agents/skills/probe"
            (package / "references").mkdir(parents=True)
            entry = package / "SKILL.md"
            entry.write_text(
                "[Escape](../../../../outside.md)\n[Link](./references/link.md)\n"
                "[Unreadable](./references/bad.md)\n",
                encoding="utf-8",
            )
            (package / "references/link.md").symlink_to("/tmp/missing-private-resource")
            (package / "references/bad.md").write_bytes(b"\xff")
            invalid, incomplete, _ = SKILL_QUALITY.skill_package_graph(entry, root=root)
            self.assertTrue(
                any("escapes repository" in item for item in invalid), invalid
            )
            self.assertTrue(any("symlink" in item for item in invalid), invalid)
            self.assertTrue(
                any("unable to inspect" in item for item in incomplete), incomplete
            )

    def test_explicit_repository_root_rejects_an_external_skill(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "repo"
            root.mkdir()
            package = base / "outside"
            package.mkdir()
            entry = package / "SKILL.md"
            entry.write_text("# External\n", encoding="utf-8")
            invalid, incomplete, reachable = SKILL_QUALITY.skill_package_graph(
                entry, root=root
            )
            self.assertTrue(
                any("repository" in finding for finding in invalid), invalid
            )
            self.assertEqual(incomplete, [])
            self.assertEqual(reachable, set())

    def test_symlinked_skill_entry_is_rejected_before_read(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repo"
            package = root / ".agents/skills/probe"
            package.mkdir(parents=True)
            external = Path(directory) / "outside.md"
            external.write_text("# Outside\n", encoding="utf-8")
            entry = package / "SKILL.md"
            entry.symlink_to(external)
            invalid, incomplete, reachable = SKILL_QUALITY.skill_package_graph(
                entry, root=root
            )
            self.assertTrue(any("symlink" in item for item in invalid), invalid)
            self.assertEqual(incomplete, [])
            self.assertEqual(reachable, set())

    def test_static_relative_import_reaches_resource_and_dynamic_is_incomplete(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / "probe"
            (package / "scripts").mkdir(parents=True)
            entry = package / "SKILL.md"
            entry.write_text("[Tool](./scripts/tool.py)\n", encoding="utf-8")
            (package / "scripts/tool.py").write_text(
                "from . import helper\nimport importlib\nimportlib.import_module(name)\n",
                encoding="utf-8",
            )
            (package / "scripts/helper.py").write_text("VALUE = 1\n", encoding="utf-8")
            invalid, incomplete, reachable = SKILL_QUALITY.skill_package_graph(entry)
            self.assertFalse(any("helper.py" in item for item in invalid), invalid)
            self.assertIn(package / "scripts/helper.py", reachable)
            self.assertTrue(
                any("dynamic import" in item for item in incomplete), incomplete
            )

    def test_missing_static_and_literal_imports_cannot_silently_pass(self) -> None:
        cases = {
            "relative_from": "from . import missing\n",
            "relative_module": "from .missing import helper\n",
            "literal_importlib": "import importlib\nimportlib.import_module('missing')\n",
            "literal_builtin": "__import__('missing')\n",
        }
        for name, body in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                package = Path(directory) / "probe"
                (package / "scripts").mkdir(parents=True)
                entry = package / "SKILL.md"
                entry.write_text("[Tool](./scripts/tool.py)\n", encoding="utf-8")
                (package / "scripts/tool.py").write_text(body, encoding="utf-8")
                invalid, incomplete, _ = SKILL_QUALITY.skill_package_graph(entry)
                self.assertTrue(invalid or incomplete, name)
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / "probe"
            (package / "scripts").mkdir(parents=True)
            entry = package / "SKILL.md"
            entry.write_text("[Tool](./scripts/tool.py)\n", encoding="utf-8")
            (package / "scripts/tool.py").write_text(
                "import json\nfrom pathlib import Path\n", encoding="utf-8"
            )
            invalid, incomplete, _ = SKILL_QUALITY.skill_package_graph(entry)
            self.assertEqual((invalid, incomplete), ([], []))

    def test_caller_supplied_root_cannot_execute_its_renderer(self) -> None:
        trusted = Path(__file__).resolve().parents[3] / (
            ".agents/skills/skill-package-conformance/scripts/check-package.py"
        )
        spec = importlib.util.spec_from_file_location(
            "skill_package_untrusted_root", trusted
        )
        assert spec is not None and spec.loader is not None
        checker = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(checker)
        with tempfile.TemporaryDirectory() as directory:
            root, prepared = Path(directory) / "source", Path(directory) / "prepared"
            package = root / ".agents/skills/probe"
            output = prepared / ".agents/skills/probe"
            for location in (package, output):
                (location / "agents").mkdir(parents=True)
                (location / "SKILL.md").write_text("# Probe\n", encoding="utf-8")
                (location / "agents/openai.yaml").write_text(
                    "interface: probe\n", encoding="utf-8"
                )
                adapter = location.parents[2] / ".claude/skills/probe/SKILL.md"
                adapter.parent.mkdir(parents=True)
                adapter.write_text("route: probe\n", encoding="utf-8")
            marker_path = root / "EXECUTED"
            renderer = root / "scripts/harness/render-provider-projections.py"
            renderer.parent.mkdir(parents=True)
            renderer.write_text(
                "from pathlib import Path\n"
                + f"Path({str(marker_path)!r}).write_text('executed')\n"
                + "def load_projection_manifest(path): return {'templates': {}}\n"
                + "def render_skills(root, templates):\n"
                + "    return {root / '.agents/skills/probe/agents/openai.yaml': 'interface: probe\\n', "
                + "root / '.claude/skills/probe/SKILL.md': 'route: probe\\n'}\n",
                encoding="utf-8",
            )
            with mock.patch.object(checker.skill_quality, "validate_skill_metadata"):
                report = checker.check_package(
                    root, package / "SKILL.md", mode="release", prepared_root=prepared
                )
            self.assertFalse(marker_path.exists(), "untrusted renderer executed")
            self.assertNotEqual("PASS", report["stages"]["prepared"]["status"])

    def test_prepared_copy_preserves_shared_graph_dependencies(self) -> None:
        trusted = Path(__file__).resolve().parents[3] / (
            ".agents/skills/skill-package-conformance/scripts/check-package.py"
        )
        spec = importlib.util.spec_from_file_location(
            "skill_package_shared_graph", trusted
        )
        assert spec is not None and spec.loader is not None
        checker = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(checker)
        with tempfile.TemporaryDirectory() as directory:
            root, prepared = Path(directory) / "source", Path(directory) / "prepared"
            package = root / ".agents/skills/probe"
            output = prepared / ".agents/skills/probe"
            for location in (package, output):
                (location / "agents").mkdir(parents=True)
                (location / "SKILL.md").write_text(
                    "[Shared](../../../SHARED.md)\n", encoding="utf-8"
                )
                (location / "agents/openai.yaml").write_text(
                    "interface: probe\n", encoding="utf-8"
                )
                adapter = location.parents[2] / ".claude/skills/probe/SKILL.md"
                adapter.parent.mkdir(parents=True)
                adapter.write_text("route: probe\n", encoding="utf-8")
            (root / "SHARED.md").write_text("# Shared\n", encoding="utf-8")
            rendered = {
                package / "agents/openai.yaml": b"interface: probe\n",
                root / ".claude/skills/probe/SKILL.md": b"route: probe\n",
            }
            with (
                mock.patch.object(
                    checker, "_rendered_skill_outputs", return_value=rendered
                ),
                mock.patch.object(checker.skill_quality, "validate_skill_metadata"),
            ):
                missing = checker.check_package(
                    root, package / "SKILL.md", mode="release", prepared_root=prepared
                )
                self.assertNotEqual("PASS", missing["stages"]["prepared"]["status"])
                (prepared / "SHARED.md").write_text("# Shared\n", encoding="utf-8")
                complete = checker.check_package(
                    root, package / "SKILL.md", mode="release", prepared_root=prepared
                )
                self.assertEqual(
                    "PASS",
                    complete["stages"]["prepared"]["status"],
                    complete["stages"]["prepared"],
                )
                (output / "SKILL.md").write_text(
                    "[Shared](../../../SHARED.md) changed\n", encoding="utf-8"
                )
                changed = checker.check_package(
                    root, package / "SKILL.md", mode="release", prepared_root=prepared
                )
                self.assertEqual("FAIL", changed["stages"]["prepared"]["status"])
                self_copy = checker.check_package(
                    root, package / "SKILL.md", mode="release", prepared_root=root
                )
                self.assertEqual(
                    "INCOMPLETE", self_copy["stages"]["prepared"]["status"]
                )

    def test_prepared_copy_cannot_share_source_inodes(self) -> None:
        helper = Path(__file__).resolve().parents[3] / (
            ".agents/skills/skill-package-conformance/scripts/check-package.py"
        )
        spec = importlib.util.spec_from_file_location(
            "skill_package_inode_test", helper
        )
        assert spec is not None and spec.loader is not None
        checker = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(checker)
        with tempfile.TemporaryDirectory() as directory:
            root, prepared = Path(directory) / "source", Path(directory) / "prepared"
            package = root / ".agents/skills/probe"
            output = prepared / ".agents/skills/probe"
            (package / "agents").mkdir(parents=True)
            (output / "agents").mkdir(parents=True)
            (package / "SKILL.md").write_text("# Probe\n", encoding="utf-8")
            (package / "agents/openai.yaml").write_text(
                "interface: probe\n", encoding="utf-8"
            )
            for name in ("SKILL.md", "agents/openai.yaml"):
                os.link(package / name, output / name)
            canonical_adapter = root / ".claude/skills/probe/SKILL.md"
            prepared_adapter = prepared / ".claude/skills/probe/SKILL.md"
            canonical_adapter.parent.mkdir(parents=True)
            prepared_adapter.parent.mkdir(parents=True)
            canonical_adapter.write_text("route: probe\n", encoding="utf-8")
            os.link(canonical_adapter, prepared_adapter)
            rendered = {
                package / "agents/openai.yaml": b"interface: probe\n",
                canonical_adapter: b"route: probe\n",
            }
            with (
                mock.patch.object(
                    checker, "_rendered_skill_outputs", return_value=rendered
                ),
                mock.patch.object(checker.skill_quality, "validate_skill_metadata"),
            ):
                report = checker.check_package(
                    root, package / "SKILL.md", mode="release", prepared_root=prepared
                )
            self.assertNotEqual("PASS", report["stages"]["prepared"]["status"])

    def test_invalid_cli_scope_rejects_before_graph_or_renderer(self) -> None:
        helper = Path(__file__).resolve().parents[3] / (
            ".agents/skills/skill-package-conformance/scripts/check-package.py"
        )
        spec = importlib.util.spec_from_file_location(
            "skill_package_scope_test", helper
        )
        assert spec is not None and spec.loader is not None
        checker = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(checker)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            external = root / "other/SKILL.md"
            with (
                mock.patch.object(
                    checker.skill_quality, "skill_package_graph"
                ) as graph,
                mock.patch.object(checker, "_rendered_skill_outputs") as renderer,
            ):
                with self.assertRaises(ValueError):
                    checker.check_package(
                        root, external, mode="release", prepared_root=root / "prepared"
                    )
                graph.assert_not_called()
                renderer.assert_not_called()

    def test_prepared_file_set_bytes_and_metadata_mixing(self) -> None:
        helper = Path(__file__).resolve().parents[3] / (
            ".agents/skills/skill-package-conformance/scripts/check-package.py"
        )
        spec = importlib.util.spec_from_file_location(
            "skill_package_check_test", helper
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        checker = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(checker)
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root, prepared = base / "source", base / "prepared"
            package = root / ".agents/skills/probe"
            output = prepared / ".agents/skills/probe"
            for location in (package, output):
                (location / "references").mkdir(parents=True)
                (location / "agents").mkdir()
                (location / "SKILL.md").write_text(
                    "[Guide](./references/guide.md)\n", encoding="utf-8"
                )
                (location / "references/guide.md").write_text(
                    "Guide\n", encoding="utf-8"
                )
                (location / "agents/openai.yaml").write_text(
                    "interface: probe\n", encoding="utf-8"
                )
            for location in (root, prepared):
                adapter = location / ".claude/skills/probe/SKILL.md"
                adapter.parent.mkdir(parents=True)
                adapter.write_text("route: probe\n", encoding="utf-8")
            rendered = {
                root / ".agents/skills/probe/agents/openai.yaml": b"interface: probe\n",
                root / ".claude/skills/probe/SKILL.md": b"route: probe\n",
            }
            with (
                mock.patch.object(
                    checker, "_rendered_skill_outputs", return_value=rendered
                ),
                mock.patch.object(checker.skill_quality, "validate_skill_metadata"),
            ):
                report = checker.check_package(
                    root, package / "SKILL.md", mode="release", prepared_root=prepared
                )
                self.assertEqual("PASS", report["stages"]["prepared"]["status"])
                (output / "references/guide.md").unlink()
                report = checker.check_package(
                    root, package / "SKILL.md", mode="release", prepared_root=prepared
                )
                self.assertEqual("FAIL", report["stages"]["prepared"]["status"])
                self.assertTrue(
                    any(
                        "file-set differs" in item
                        for item in report["stages"]["prepared"]["findings"]
                    )
                )
                (output / "references/guide.md").write_text("Guide\n", encoding="utf-8")
                (package / "agents/openai.yaml").write_text(
                    "mixed metadata\n", encoding="utf-8"
                )
                report = checker.check_package(
                    root, package / "SKILL.md", mode="derived", prepared_root=prepared
                )
                self.assertEqual("FAIL", report["stages"]["prepared"]["status"])
                self.assertTrue(
                    any(
                        "differs from renderer" in item
                        for item in report["stages"]["prepared"]["findings"]
                    )
                )


if __name__ == "__main__":
    unittest.main()
