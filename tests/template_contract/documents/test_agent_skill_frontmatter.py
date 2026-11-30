"""Keep native Skill metadata bounded by the registered document profile."""

from copy import deepcopy
import json
from pathlib import Path
import unittest

from scripts.lib import document_contracts as contracts
from scripts.lib.frontmatter_parsing import parse_frontmatter
from scripts.lib.registry_profile_parsing import Rejection, profile_from_data

ROOT = Path(__file__).resolve().parents[3]


class AgentSkillProfileTests(unittest.TestCase):
    def skill_profile(self):
        data = json.loads((ROOT / "docs/99.templates/registry.json").read_text())
        return deepcopy(
            next(p for p in data["profiles"] if p["id"] == "governance:skill")
        )

    def test_registered_skill_accepts_native_serialization_mode(self):
        profile = self.skill_profile()
        profile["frontmatter"] = {"mode": "agent-skill"}
        self.assertNotIsInstance(profile_from_data(profile), Rejection)

    def test_other_profile_cannot_opt_into_skill_serialization(self):
        profile = self.skill_profile()
        profile.update(id="governance:policy", profile="policy")
        profile["frontmatter"] = {"mode": "agent-skill"}
        self.assertIsInstance(profile_from_data(profile), Rejection)

    def test_generic_parser_rejects_nested_skill_metadata(self):
        parsed, diagnostics = parse_frontmatter(
            '---\nname: "audit"\nmetadata:\n  title: "Audit"\n---\n',
            path="docs/example.md",
        )
        self.assertIsNone(parsed)
        self.assertTrue(diagnostics)


class AgentSkillParsingTests(unittest.TestCase):
    skill_profile = AgentSkillProfileTests.skill_profile

    def setUp(self):
        from scripts.lib.frontmatter_parsing import parse_profile_frontmatter

        self.parse = parse_profile_frontmatter
        data = self.skill_profile()
        data["frontmatter"] = {"mode": "agent-skill"}
        self.profile = profile_from_data(data)
        self.assertNotIsInstance(self.profile, Rejection)
        self.path = ".agents/skills/audit/SKILL.md"
        self.text = (
            '---\nname: "audit"\ndescription: "Audit governed changes."\nmetadata:\n'
            '  title: "Audit"\n  version: "1.0.0"\n'
            '  type: "governance/skill"\n  status: "active"\n'
            '  owner: "Governance Architect"\n'
            '  updated: "2026-09-06"\n---\n\n# Audit\n\nBody.\n'
        )

    def test_registered_skill_projects_metadata_and_preserves_original_body(self):
        text = self.text.replace("\n", "\r\n")
        parsed, diagnostics = self.parse(text, path=self.path, profile=self.profile)
        self.assertEqual(diagnostics, [])
        self.assertEqual(parsed.fields["type"].value, "governance/skill")
        self.assertEqual(parsed.fields["name"].value, "audit")
        self.assertEqual(
            parsed.key_order,
            (
                "name",
                "description",
                "title",
                "version",
                "type",
                "status",
                "owner",
                "updated",
            ),
        )
        self.assertEqual(parsed.frontmatter_end_line, 11)
        self.assertEqual(parsed.body, "\r\n# Audit\r\n\r\nBody.\r\n")

    def test_native_envelope_without_skill_profile_remains_invalid(self):
        from dataclasses import replace

        for profile in (None, replace(self.profile, frontmatter_mode="flat")):
            with self.subTest(profile=profile):
                parsed, diagnostics = self.parse(
                    self.text, path="docs/readme.md", profile=profile
                )
                self.assertIsNone(parsed)
                self.assertTrue(diagnostics)

    def test_rejects_independent_native_boundary_violations(self):
        mutations = {
            "duplicate metadata key": (
                '  title: "Audit"',
                '  title: "Audit"\n  title: "Again"',
                "FM_DUPLICATE_KEY",
            ),
            "unknown governance key": (
                "title:",
                "secret:",
                "FM_SKILL_METADATA",
            ),
            "nested metadata map": (
                '  title: "Audit"',
                '  governance:\n    title: "Audit"',
                "FM_SKILL_METADATA",
            ),
            "native tool grant": (
                "metadata:\n",
                'allowed-tools: "Bash"\nmetadata:\n',
                "FM_SKILL_ENVELOPE",
            ),
            "duplicate native name": (
                "description:",
                'name: "audit"\ndescription:',
                "FM_SKILL_ENVELOPE",
            ),
            "invalid name": ('name: "audit"', 'name: "wrong--name"', "FM_SKILL_NAME"),
            "directory mismatch": ('name: "audit"', 'name: "other"', "FM_SKILL_NAME"),
            "empty description": (
                'description: "Audit governed changes."',
                'description: "   "',
                "FM_SKILL_DESCRIPTION",
            ),
            "non-string metadata": (
                'title: "Audit"',
                "title: true",
                "FM_SKILL_STRING",
            ),
            "unbounded description": (
                'description: "Audit governed changes."',
                'description: "' + "a" * 1025 + '"',
                "FM_SKILL_DESCRIPTION",
            ),
        }
        for name, (old, new, expected) in mutations.items():
            with self.subTest(name=name):
                parsed, diagnostics = self.parse(
                    self.text.replace(old, new), path=self.path, profile=self.profile
                )
                self.assertIsNone(parsed)
                self.assertIn(expected, {item.code for item in diagnostics})

    def test_template_mode_accepts_native_copy_placeholders_only_when_requested(self):
        text = self.text.replace('name: "audit"', 'name: "{{SKILL_NAME}}"').replace(
            'description: "Audit governed changes."',
            'description: "{{SKILL_DESCRIPTION}}"',
        )
        parsed, diagnostics = self.parse(
            text,
            path="docs/99.templates/templates/governance/skill.template.md",
            profile=self.profile,
            template=True,
        )
        self.assertIsNotNone(parsed)
        self.assertEqual(diagnostics, [])
        parsed, diagnostics = self.parse(text, path=self.path, profile=self.profile)
        self.assertIsNone(parsed)
        self.assertIn("FM_SKILL_NAME", {item.code for item in diagnostics})

    def test_document_dispatch_requires_registered_skill_path(self):
        from dataclasses import replace
        from scripts.lib.document_contract_types import CANONICAL_KEYS

        validate_document = contracts.validate_document
        from scripts.lib.registry_parsing import load_registry_structure

        registry, diagnostics = load_registry_structure(
            ROOT / "docs/99.templates/registry.json"
        )
        self.assertEqual(diagnostics, [])
        skill = replace(
            self.profile,
            targets=(".agents/skills/*/SKILL.md",),
            required_keys=(
                "name",
                "description",
                "title",
                "version",
                "type",
                "status",
                "owner",
                "updated",
            ),
            required_sections=(),
        )
        registry = replace(
            registry, profiles=(skill,), canonical_key_order=CANONICAL_KEYS
        )
        self.assertEqual(
            validate_document(registry, path=self.path, text=self.text), []
        )
        rejected = validate_document(
            registry, path="docs/audit/SKILL.md", text=self.text
        )
        self.assertTrue(any(item.code.startswith("FM_") for item in rejected))

    def test_template_dispatch_keeps_native_name_and_description_as_placeholders(self):
        from dataclasses import replace
        from scripts.lib.document_contract_types import CANONICAL_KEYS
        from scripts.lib.registry_parsing import load_registry_structure
        from scripts.lib.template_assets import validate_template_asset

        registry, diagnostics = load_registry_structure(
            ROOT / "docs/99.templates/registry.json"
        )
        self.assertEqual(diagnostics, [])
        text = (
            self.text.replace('name: "audit"', 'name: "{{SKILL_NAME}}"')
            .replace(
                'description: "Audit governed changes."',
                'description: "{{SKILL_DESCRIPTION}}"',
            )
            .replace('title: "Audit"', 'title: "{{TITLE}}"')
            .replace('version: "1.0.0"', 'version: "0.1.0"')
            .replace('status: "active"', 'status: "draft"')
        )
        text = text.replace(
            'owner: "Governance Architect"', 'owner: "{{OWNER}}"'
        ).replace('updated: "2026-09-06"', 'updated: "{{UPDATED}}"')
        text = text[: text.index("# Audit")] + "# {{TITLE}}\n"
        skill = replace(
            self.profile,
            required_keys=(
                "name",
                "description",
                "title",
                "version",
                "type",
                "status",
                "owner",
                "updated",
            ),
            required_sections=(),
            placeholders={
                "tokens": [
                    "{{SKILL_NAME}}",
                    "{{SKILL_DESCRIPTION}}",
                    "{{TITLE}}",
                    "{{OWNER}}",
                    "{{UPDATED}}",
                ],
                "reject_authoring_comments": True,
            },
        )
        registry = replace(
            registry, profiles=(skill,), canonical_key_order=CANONICAL_KEYS
        )
        self.assertEqual(
            validate_template_asset(registry, path=skill.template, text=text), []
        )
        invalid = text.replace("{{SKILL_NAME}}", "audit")
        diagnostics = validate_template_asset(
            registry, path=skill.template, text=invalid
        )
        self.assertIn("DOC_TEMPLATE_SCALAR_FORMAT", {item.code for item in diagnostics})
