#!/usr/bin/env python3
"""Static contract tests for Registry routing inside governed Skills.

A Skill that spells out where a Registry profile's documents live has copied
the mapping the Stage 99 Registry owns, and the copy is reliably the lossy one.
The Registry's targets carry the numbering and archive patterns that decide
whether a new document resolves to a profile at all; a sentence written to read
well drops exactly those, and a document authored to the sentence resolves to
nothing. The Skill's own verification command then reports the failure the
Skill caused.

The existing authority-boundary checks cannot see this. One reads fenced blocks
whose info string names a document dialect, the other reads table headers whose
column name matches an owned inventory. Republication written as ordinary prose
sits outside both.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
VALIDATION = ROOT / "scripts/validation"
if str(VALIDATION) not in sys.path:
    sys.path.insert(0, str(VALIDATION))

import skill_quality  # noqa: E402

GOVERNED_SKILLS = ROOT / ".agents/skills"
REGISTRY = ROOT / "docs/99.templates/registry.json"


def governed_skill_files() -> list[Path]:
    return sorted(GOVERNED_SKILLS.glob("*/SKILL.md"))


class RegistryProfileIdentifierTests(unittest.TestCase):
    """The profile names come from the Registry, never from a copy here."""

    def test_the_identifiers_are_read_from_the_registry(self) -> None:
        identifiers = skill_quality.registry_profile_ids(REGISTRY)
        self.assertIn("operation:runbook", identifiers)
        self.assertIn("sdlc:spec", identifiers)

    def test_an_unreadable_registry_is_reported_rather_than_passed(self) -> None:
        """A check that cannot read its authority must not report success."""

        findings = skill_quality.governed_skill_registry_mapping_findings(
            governed_skill_files(),
            registry_path=ROOT / "docs/99.templates/does-not-exist.json",
        )
        self.assertEqual(1, len(findings))
        self.assertIn("is not a pass", findings[0])


class GovernedSkillRegistryMappingTests(unittest.TestCase):
    """No governed Skill states a profile beside a document path."""

    def test_the_corpus_is_clean(self) -> None:
        self.assertEqual(
            [],
            skill_quality.governed_skill_registry_mapping_findings(
                governed_skill_files(), registry_path=REGISTRY
            ),
        )

    def test_a_restated_mapping_is_reported(self) -> None:
        """Guard against a check that reports nothing whatever it is given."""

        seeded = ROOT / "_workspace/seeded-registry-mapping-SKILL.md"
        seeded.parent.mkdir(parents=True, exist_ok=True)
        seeded.write_text(
            "# Seeded\n\n"
            "`operation:runbook` owns runbooks under `docs/05.operations/runbooks/`.\n",
            encoding="utf-8",
        )
        try:
            findings = skill_quality.governed_skill_registry_mapping_findings(
                [seeded], registry_path=REGISTRY
            )
        finally:
            seeded.unlink()
        self.assertEqual(1, len(findings))
        self.assertIn("operation:runbook", findings[0])
        self.assertIn("docs/05.operations/runbooks/", findings[0])

    def test_naming_a_profile_without_a_path_is_allowed(self) -> None:
        """Routing is the repair, so routing must not be reported as the defect."""

        seeded = ROOT / "_workspace/seeded-registry-route-SKILL.md"
        seeded.parent.mkdir(parents=True, exist_ok=True)
        seeded.write_text(
            "# Seeded\n\n"
            "The operations profiles are `operation:runbook` and `operation:guide`;\n"
            "read each one's targets from the Registry.\n",
            encoding="utf-8",
        )
        try:
            findings = skill_quality.governed_skill_registry_mapping_findings(
                [seeded], registry_path=REGISTRY
            )
        finally:
            seeded.unlink()
        self.assertEqual([], findings)


if __name__ == "__main__":
    unittest.main()
