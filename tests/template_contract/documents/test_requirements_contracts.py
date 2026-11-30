#!/usr/bin/env python3
"""Stage 01 flat-package and requirement-identity contract coverage."""

from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib.document_contracts import parse_frontmatter
from scripts.lib.document_identity import resolve_document_identity
from scripts.lib.document_contracts import load_registry
from scripts.validation import docs_topology


PACKAGE_PATH = "docs/01.requirements/0001-agentic-sdlc-template-governance.md"
PACKAGE = ROOT / PACKAGE_PATH
REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"
FULL_ID = re.compile(r"REQ-0001-(?:FR|NFR|IF)-[0-9]{4}")
BARE_ID = re.compile(r"(?<![A-Z])(?<!REQ-0001-)(?:FR|NFR|IF)-[0-9]{4}")
FOREIGN_ID = re.compile(r"REQ-(?!0001-)(?:[0-9]{4})-(?:FR|NFR|IF)-[0-9]{4}")


def internal_id_violations(text: str) -> tuple[str, ...]:
    """Return deterministic failures for the public Stage 01 identity grammar."""
    violations: list[str] = []
    if BARE_ID.search(text):
        violations.append("bare internal requirement ID")
    if FOREIGN_ID.search(text):
        violations.append("foreign requirement package prefix")
    definitions = re.findall(
        r"^[-*] \*\*(REQ-0001-(?:FR|NFR|IF)-[0-9]{4})\*\*", text, re.MULTILINE
    )
    duplicates = sorted(
        {identifier for identifier in definitions if definitions.count(identifier) > 1}
    )
    if duplicates:
        violations.append(f"duplicate requirement definition: {', '.join(duplicates)}")
    return tuple(violations)


class RequirementPackageContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        self.assertIsNotNone(self.registry, diagnostics)
        self.assertEqual([], diagnostics)
        assert self.registry is not None

    def test_requirement_package_number_and_internal_ids_are_bound(self) -> None:
        self.assertTrue(PACKAGE.is_file())
        text = PACKAGE.read_text(encoding="utf-8")
        self.assertIn('artifact_id: "REQ-0001"', text)
        self.assertEqual("0001", PACKAGE.name.split("-", 1)[0])
        self.assertEqual(
            "0001", re.search(r'artifact_id: "REQ-([0-9]{4})"', text).group(1)
        )
        self.assertEqual((), internal_id_violations(text))
        self.assertTrue(FULL_ID.search(text))

    def test_provider_validation_archive_and_integration_contracts_are_current(
        self,
    ) -> None:
        text = PACKAGE.read_text(encoding="utf-8")
        for retired in (
            ".agents/" + "**",
            "bounded hook replay",
            "default MCP baseline",
        ):
            with self.subTest(retired=retired):
                self.assertNotIn(retired, text)
        for required in (
            "provider-native",
            "approval",
            "Repository-static evidence cannot establish",
        ):
            with self.subTest(required=required):
                self.assertIn(required, text)

    def test_completion_routes_disposition_to_the_policy_authority(self) -> None:
        text = PACKAGE.read_text(encoding="utf-8")
        for required in (
            "separately authorized disposition",
            "Completion alone does not authorize movement or deletion.",
            "declares each statement and the document carrying it",
            "must\n  leave Stages 01, 02, 03, 05, 90, and 99",
            "`completed`, `superseded`, `retired`, and `resolved` retain",
            "remain atomic with separately authorized package disposition",
            "../../.agents/governance/documentation-protocol.md",
        ):
            with self.subTest(required=required):
                self.assertIn(required, text)
        # The replaced model removed a package; this one relocates it. Both
        # phrases must stay absent: the first authorized deletion, the second
        # made Stage 03 the resting place a completed package never leaves.
        self.assertNotIn("permits removal of the package directory", text)
        self.assertNotIn("may remain in Stage 03 for review", text)
        self.assertNotIn("Completed Spec bodies on active Stage 03 paths | 0", text)

    def test_internal_id_contract_rejects_bare_foreign_and_duplicate_mutations(
        self,
    ) -> None:
        valid = "- **REQ-0001-FR-0001**: Observable behavior.\n"
        self.assertEqual((), internal_id_violations(valid))
        self.assertIn(
            "bare internal requirement ID",
            internal_id_violations("- **FR-0001**: invalid\n"),
        )
        self.assertIn(
            "foreign requirement package prefix",
            internal_id_violations("- **REQ-0002-FR-0001**: invalid\n"),
        )
        self.assertIn(
            "duplicate requirement definition: REQ-0001-FR-0001",
            internal_id_violations(valid + valid),
        )

    def test_registry_template_and_flat_path_resolve_as_one_contract(self) -> None:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        profile_data = next(
            item for item in data["profiles"] if item["id"] == "sdlc:requirement"
        )
        self.assertEqual(
            [
                "docs/01.requirements/[0-9][0-9][0-9][0-9]-*.md",
                "docs/98.archive/superseded/01.requirements/[0-9][0-9][0-9][0-9]-*.md",
                "docs/98.archive/retired/01.requirements/[0-9][0-9][0-9][0-9]-*.md",
            ],
            profile_data["targets"],
        )
        self.assertEqual(
            "filename",
            profile_data["stable_identity"]["path_number_source"],
        )
        self.assertTrue((ROOT / profile_data["template"]).is_file())
        parsed, diagnostics = parse_frontmatter(
            PACKAGE.read_text(encoding="utf-8"), path=PACKAGE_PATH
        )
        self.assertIsNotNone(parsed, diagnostics)
        self.assertEqual([], diagnostics)
        assert parsed is not None
        identity, diagnostics = resolve_document_identity(
            self.registry,
            path=PACKAGE_PATH,
            fields=parsed.fields,
        )
        self.assertEqual((), diagnostics)
        self.assertIsNotNone(identity)
        assert identity is not None
        self.assertEqual("sdlc:requirement", identity.profile_id)
        self.assertEqual("REQ-0001", identity.stable_value)

    def test_readiness_uses_registered_requirement_package_target(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture_root = Path(directory)
            requirements_dir = fixture_root / "docs/01.requirements"
            requirements_dir.mkdir(parents=True)
            valid_path = requirements_dir / "0001-project-intake.md"
            invalid_path = requirements_dir / "001-project-intake-prd.md"
            text = PACKAGE.read_text(encoding="utf-8")
            valid_path.write_text(text, encoding="utf-8")
            invalid_path.write_text(text, encoding="utf-8")

            with (
                mock.patch.object(docs_topology, "ROOT", fixture_root),
                mock.patch.object(
                    docs_topology, "load_registry", return_value=(self.registry, [])
                ),
            ):
                errors = docs_topology.validate_numbered_stage_targets()

        self.assertEqual(
            [
                "docs/01.requirements/001-project-intake-prd.md: Stage 01 "
                "Requirement Package filename must match the registered "
                "`sdlc:requirement` target "
                "['docs/01.requirements/[0-9][0-9][0-9][0-9]-*.md', "
                "'docs/98.archive/superseded/01.requirements/[0-9][0-9][0-9][0-9]-*.md', "
                "'docs/98.archive/retired/01.requirements/[0-9][0-9][0-9][0-9]-*.md']"
            ],
            errors,
        )


if __name__ == "__main__":
    unittest.main()
