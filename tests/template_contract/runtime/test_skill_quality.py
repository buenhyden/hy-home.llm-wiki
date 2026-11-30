#!/usr/bin/env python3
"""Verify governed Skill quality boundaries and Skill authority routing."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest
from pathlib import Path
import tempfile

from tests.template_contract.support.runtime_support import *  # noqa: F401,F403
from tests.template_contract.support.runtime_support import SKILL_QUALITY


class SkillQualityBoundaryTests(unittest.TestCase):
    def native_skill(self, name: str) -> str:
        return (
            f'---\nname: "{name}"\ndescription: "Inspect scoped inputs."\n'
            "metadata:\n"
            '  title: "Scoped inspection"\n'
            '  version: "1.0.0"\n'
            '  type: "governance/skill"\n'
            '  status: "active"\n'
            '  owner: "QA Inspector"\n'
            '  updated: "2026-09-06"\n'
            "---\n# Scoped inspection\n\n## Purpose\n\nInspect inputs.\n"
        )

    def test_native_metadata_and_case_boundaries(self) -> None:
        cases = (
            ("SKILL.md", self.native_skill("probe"), None),
            ("skill.md", self.native_skill("probe"), "exactly SKILL.md"),
            ("SKILL.md", self.native_skill("other"), "FM_SKILL"),
            (
                "SKILL.md",
                self.native_skill("probe").replace(
                    'description: "Inspect scoped inputs."\n', ""
                ),
                "FM_SKILL",
            ),
        )
        for filename, text, diagnostic in cases:
            with (
                self.subTest(filename=filename, diagnostic=diagnostic),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory) / "skills"
                entry = root / "probe" / filename
                entry.parent.mkdir(parents=True)
                entry.write_text(text, encoding="utf-8")
                errors: list[str] = []
                SKILL_QUALITY.validate_skill_metadata(
                    root, errors.append, errors.append, root=root.parent
                )
                if diagnostic is None:
                    self.assertEqual([], errors)
                else:
                    self.assertTrue(
                        any(diagnostic in error for error in errors), errors
                    )

    def test_duplicate_nested_name_and_external_resource_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "skills"
            for relative in ("probe/SKILL.md", "other/probe/SKILL.md"):
                entry = root / relative
                entry.parent.mkdir(parents=True)
                entry.write_text(self.native_skill("probe"), encoding="utf-8")
            (root / "probe/external.md").symlink_to("/tmp/missing-private-resource")
            errors: list[str] = []
            SKILL_QUALITY.validate_skill_metadata(
                root, errors.append, errors.append, root=root.parent
            )
            for message in ("duplicate Skill name", "symlinks", "direct Skill package"):
                self.assertTrue(any(message in error for error in errors), errors)

    def test_existing_external_reference_is_not_a_valid_repository_resource(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repository"
            root.mkdir()
            outside = Path(directory) / "outside.md"
            outside.write_text("External content must not be read.\n", encoding="utf-8")
            skill = root / "SKILL.md"
            skill.write_text(
                "## Related Documents\n\n- [External](../outside.md)\n",
                encoding="utf-8",
            )
            findings = SKILL_QUALITY.governed_skill_reference_findings(
                [skill], root=root
            )
            self.assertEqual(1, len(findings))
            self.assertIn("escapes repository root", findings[0])

    def test_non_link_stage_reference_is_accepted_and_still_resolved(self) -> None:
        """A Stage path may not be a link here, so it is read as a path.

        The direction rule in `docs_links` forbids a clickable link from a
        Skill into a numbered `docs/` stage. Requiring a Markdown link for
        every Related Documents entry contradicted that, so a code-span Stage
        path is accepted — and still checked for existence, because dropping
        the link must not drop rot detection with it.
        """
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repository"
            (root / "docs/05.operations").mkdir(parents=True)
            (root / "docs/05.operations/README.md").write_text("x\n", encoding="utf-8")
            skill = root / "SKILL.md"
            skill.write_text(
                "## Related Documents\n\n"
                "- Stage 05 Operations (`docs/05.operations/README.md`)\n"
                "- `docs/05.operations/README.md`\n",
                encoding="utf-8",
            )
            findings = SKILL_QUALITY.governed_skill_reference_findings(
                [skill], root=root
            )
            self.assertEqual(1, len(findings), findings)
            self.assertIn("listed more than once", findings[0])

    def test_non_link_stage_reference_that_does_not_resolve_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repository"
            root.mkdir()
            skill = root / "SKILL.md"
            skill.write_text(
                "## Related Documents\n\n"
                "- Stage 05 Operations (`docs/05.operations/README.md`)\n",
                encoding="utf-8",
            )
            findings = SKILL_QUALITY.governed_skill_reference_findings(
                [skill], root=root
            )
            self.assertEqual(1, len(findings), findings)
            self.assertIn("does not resolve", findings[0])

    def test_non_stage_path_still_requires_a_markdown_link(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repository"
            root.mkdir()
            skill = root / "SKILL.md"
            skill.write_text(
                "## Related Documents\n\n- Governance (`../governance/sdlc.md`)\n",
                encoding="utf-8",
            )
            findings = SKILL_QUALITY.governed_skill_reference_findings(
                [skill], root=root
            )
            self.assertEqual(1, len(findings), findings)
            self.assertIn("must be a Markdown link", findings[0])

    def test_public_skill_checks_refuse_unsafe_authority_ancestor_before_read(
        self,
    ) -> None:
        for kind in ("symlink", "mount"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / "repository"
                root.mkdir()
                authority = root / ".agents"
                physical = (
                    Path(directory) / "external" if kind == "symlink" else authority
                )
                entry = physical / "skills/probe/SKILL.md"
                entry.parent.mkdir(parents=True)
                entry.write_text(self.native_skill("probe"), encoding="utf-8")
                if kind == "symlink":
                    authority.symlink_to(physical, target_is_directory=True)
                original_mount = Path.is_mount
                reads: list[Path] = []
                original_read = Path.read_text

                def read(path: Path, *args, **kwargs):
                    if path.name == "SKILL.md":
                        reads.append(path)
                    return original_read(path, *args, **kwargs)

                with (
                    mock.patch.object(RUNTIME_SCAN, "ROOT", root),
                    mock.patch.object(
                        Path, "read_text", autospec=True, side_effect=read
                    ),
                    mock.patch.object(
                        Path,
                        "is_mount",
                        autospec=True,
                        side_effect=lambda path: (
                            (kind == "mount" and path == authority)
                            or original_mount(path)
                        ),
                    ),
                    mock.patch("sys.stdout", io.StringIO()),
                ):
                    status = RUNTIME.main(["skill-quality"])
                self.assertEqual(2, status)
                self.assertEqual([], reads)

    def test_nested_skill_documents_receive_quality_checks_but_not_inventory(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            skill_dir = Path(temp_dir) / "skills"
            top_level_skill = skill_dir / "top-level/SKILL.md"
            nested_skill = skill_dir / "top-level/deeper/SKILL.md"
            top_level_skill.parent.mkdir(parents=True)
            nested_skill.parent.mkdir(parents=True)
            top_level_skill.write_text(
                "---\n"
                "title: Top Level\n"
                "type: governance/skill\n"
                "---\n"
                "# Top Level\n\n"
                "## Purpose\n\n"
                "Exercise the fixture.\n",
                encoding="utf-8",
            )
            nested_skill.write_text(
                "# Missing frontmatter\n\n## Purpose\n\nMutation.\n",
                encoding="utf-8",
            )
            errors: list[str] = []
            warnings: list[str] = []

            documents = SKILL_QUALITY.validate_skill_metadata(
                skill_dir,
                errors.append,
                warnings.append,
                root=skill_dir.parent,
            )

            self.assertEqual(2, len(documents))
            self.assertEqual({top_level_skill, nested_skill}, set(documents))
            self.assertTrue(any("deeper/SKILL.md" in error for error in errors))
            self.assertEqual([], warnings)
            self.assertEqual(
                ["top-level"],
                SKILL_QUALITY.top_level_governed_skill_names(skill_dir),
            )
            self.assertGreaterEqual(
                len(
                    SKILL_QUALITY.top_level_governed_skill_names(
                        RUNTIME_SCAN.ROOT / ".agents/skills"
                    )
                ),
                3,
            )

    def test_quality_helpers_and_exit_boundaries(self) -> None:
        for helper_name in (
            "validate_skill_metadata",
            "governed_skill_form_findings",
            "governed_skill_inventory_findings",
            "governed_skill_reference_findings",
            "unreadable_skill_content_findings",
        ):
            with self.subTest(helper_name=helper_name):
                self.assertTrue(callable(getattr(SKILL_QUALITY, helper_name, None)))

        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(0, RUNTIME.main(["skill-quality"]))

        long_skill = RUNTIME_SCAN.ROOT / ".agents/skills/spec-driven-sdlc/SKILL.md"
        original_read_text = Path.read_text

        def read_text(path: Path, *args: object, **kwargs: object) -> str:
            text = original_read_text(path, *args, **kwargs)
            if path == long_skill:
                return text + ("quality warning line\n" * 501)
            return text

        with (
            mock.patch.object(
                Path,
                "read_text",
                autospec=True,
                side_effect=read_text,
            ),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            self.assertEqual(1, RUNTIME.main(["skill-quality"]))


class GovernedSkillAuthorityTests(unittest.TestCase):
    """A governed Skill routes to current authority instead of republishing it."""

    skill_dir = RUNTIME_SCAN.ROOT / ".agents/skills"

    def governed_skills(self) -> list[Path]:
        return sorted(
            path for path in self.skill_dir.rglob("SKILL.md") if path.is_file()
        )

    def test_governed_skill_publishes_no_document_form(self) -> None:
        findings = SKILL_QUALITY.governed_skill_form_findings(self.governed_skills())

        self.assertEqual([], findings)

    def test_form_finding_names_the_registry_as_the_form_owner(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            skill = Path(temp_dir) / "rival-form/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "## Procedure\n\n```markdown\n# <Runbook Title>\n\n## Trigger\n```\n",
                encoding="utf-8",
            )

            findings = SKILL_QUALITY.governed_skill_form_findings([skill])

        self.assertEqual(1, len(findings))
        self.assertIn("rival-form/SKILL.md", findings[0])
        self.assertIn("docs/99.templates/registry.json", findings[0])

    def test_form_contract_allows_non_document_examples(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            skill = Path(temp_dir) / "clean/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "## Verification\n\n```bash\nbash scripts/ws.sh validate\n```\n"
                "\n```\nplain evidence block\n```\n",
                encoding="utf-8",
            )

            self.assertEqual([], SKILL_QUALITY.governed_skill_form_findings([skill]))

    def test_governed_skill_publishes_no_runtime_inventory(self) -> None:
        findings = SKILL_QUALITY.governed_skill_inventory_findings(
            self.governed_skills()
        )

        self.assertEqual([], findings)

    def test_inventory_finding_names_the_current_owner(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            skill = Path(temp_dir) / "rival-inventory/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "## Procedure\n\n"
                "| Job | Blocks Merge |\n| --- | --- |\n| pre-commit | Yes |\n",
                encoding="utf-8",
            )

            findings = SKILL_QUALITY.governed_skill_inventory_findings([skill])

        self.assertEqual(1, len(findings))
        self.assertIn("rival-inventory/SKILL.md", findings[0])
        self.assertIn(".github/workflows", findings[0])

    def test_inventory_contract_ignores_fenced_and_procedural_tables(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            skill = Path(temp_dir) / "clean/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "## Procedure\n\n"
                "| Scenario | Response |\n| --- | --- |\n| Missing input | Stop |\n"
                "\n```markdown-example-guard\n```\n"
                "\n```text\n| Job | Blocks Merge |\n```\n",
                encoding="utf-8",
            )

            self.assertEqual(
                [], SKILL_QUALITY.governed_skill_inventory_findings([skill])
            )

    def test_governed_skill_references_resolve_and_stay_distinct(self) -> None:
        findings = SKILL_QUALITY.governed_skill_reference_findings(
            self.governed_skills()
        )

        self.assertEqual([], findings)

    def test_reference_contract_rejects_bare_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            skill = Path(temp_dir) / "bare/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "## Related Documents\n\n- ../../policies/standards.md\n",
                encoding="utf-8",
            )

            findings = SKILL_QUALITY.governed_skill_reference_findings([skill])

        self.assertEqual(1, len(findings))
        self.assertIn("bare/SKILL.md", findings[0])
        self.assertIn("Markdown link", findings[0])

    def test_reference_contract_rejects_unresolvable_and_duplicate_targets(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "policies").mkdir(parents=True)
            (root / "policies/standards.md").write_text("ok\n", encoding="utf-8")
            skill = root / "skills/broken/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "## Related Documents\n\n"
                "- [Standards](../../policies/standards.md)\n"
                "- [Standards Again](../../policies/standards.md)\n"
                "- [Missing](../../policies/absent.md)\n",
                encoding="utf-8",
            )

            findings = SKILL_QUALITY.governed_skill_reference_findings([skill])

        self.assertEqual(2, len(findings))
        self.assertTrue(any("does not resolve" in item for item in findings))
        self.assertTrue(any("listed more than once" in item for item in findings))

    def test_reference_contract_rejects_a_nested_heading(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            skill = Path(temp_dir) / "nested/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "## Related Documents\n\n### Related\n\n- [Self](./SKILL.md)\n",
                encoding="utf-8",
            )

            findings = SKILL_QUALITY.governed_skill_reference_findings([skill])

        self.assertTrue(any("nested heading" in item for item in findings))

    def test_skill_quality_composes_the_authority_contracts(self) -> None:
        output = io.StringIO()
        with mock.patch("sys.stdout", output):
            result = RUNTIME.main(["skill-quality"])
        rendered = output.getvalue()

        self.assertIn("Skill authority boundary", rendered)
        self.assertEqual(0, result)


if __name__ == "__main__":
    unittest.main()
