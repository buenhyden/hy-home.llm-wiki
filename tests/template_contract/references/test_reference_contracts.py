#!/usr/bin/env python3
"""Branch-aware Stage 90 evidence-boundary contract coverage."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STAGE90 = ROOT / "docs/90.references"
REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"
RELEASE_PREP = ROOT / "scripts/setup/prepare-release-template.sh"


class ReferenceContractTests(unittest.TestCase):
    def test_audits_and_data_packages_keep_registered_indexes(self) -> None:
        for family in ("audits", "data"):
            with self.subTest(family=family):
                readme = STAGE90 / family / "README.md"
                self.assertTrue(readme.is_file(), readme)
                for child in (STAGE90 / family).iterdir():
                    if not child.is_dir():
                        continue
                    self.assertRegex(child.name, r"^\d{4}-[a-z0-9]+(?:-[a-z0-9]+)*$")
                    self.assertTrue((child / "README.md").is_file(), child)

    def test_main_stage90_skeleton_is_built_as_a_projection(self) -> None:
        release_prep = RELEASE_PREP.read_text(encoding="utf-8")

        from scripts.validation.workspace_distribution import (
            DISTRIBUTION_CONTENT_DIRS,
        )

        self.assertIn("docs/90.references", DISTRIBUTION_CONTENT_DIRS)
        self.assertIn('"$DISTRIBUTION_INVENTORY" content-dirs', release_prep)
        self.assertIn('"$DISTRIBUTION_INVENTORY" allowed-files', release_prep)
        self.assertIn('collect_cleanup_targets "$OUTPUT_DIR"', release_prep)
        self.assertIn('rm -f "$target"', release_prep)
        self.assertNotIn('rm -rf "$REPO_ROOT/docs/90.references"', release_prep)
        self.assertNotIn('rm -f "$REPO_ROOT/docs/90.references', release_prep)

    def test_stage90_is_evidence_not_operating_authority(self) -> None:
        stage_router = (STAGE90 / "README.md").read_text(encoding="utf-8")
        root_router = (ROOT / "AGENTS.md").read_text(encoding="utf-8")

        self.assertIn("Stage 90", stage_router)
        self.assertIn("cannot authorize implementation", stage_router)
        self.assertNotIn("LLM-WIKI", root_router)
        self.assertNotIn("Operating summary", root_router)

    def test_every_reference_family_has_an_index_readme(self) -> None:
        for family in ("audits", "data", "research"):
            with self.subTest(family=family):
                readme = STAGE90 / family / "README.md"
                self.assertTrue(readme.is_file(), readme)
                text = readme.read_text(encoding="utf-8")
                self.assertRegex(text, r'(?m)^type: "common/readme"$')
                self.assertNotRegex(text, r"(?m)^artifact_id:")

    def test_the_family_index_profile_owns_exactly_the_three_families(self) -> None:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        profile = next(
            p for p in registry["profiles"] if p["id"] == "reference:readme-package"
        )
        self.assertEqual(
            sorted(profile["targets"]),
            [
                "docs/90.references/audits/README.md",
                "docs/90.references/data/README.md",
                "docs/90.references/research/README.md",
            ],
        )
        self.assertEqual(
            profile["template"],
            "docs/99.templates/templates/common/readme-package.template.md",
        )
        self.assertNotIn("artifact_id", profile["required_keys"])
        self.assertEqual(profile["stable_identity"]["path_number_source"], "none")

    def test_pack_and_member_forms_keep_their_package_scoped_binding(self) -> None:
        """The two lower levels were already correct; prove Task 11 left them alone."""
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        by_id = {p["id"]: p for p in registry["profiles"]}
        for family, pack_id, member_id in (
            ("audits", "reference:audit-pack", "reference:audit"),
            ("data", "reference:data-pack", "reference:data"),
            ("research", "reference:research-pack", "reference:research"),
        ):
            with self.subTest(family=family):
                self.assertEqual(
                    by_id[pack_id]["targets"],
                    [f"docs/90.references/{family}/[0-9][0-9][0-9][0-9]-*/README.md"],
                )
                self.assertEqual(
                    by_id[pack_id]["stable_identity"]["path_number_source"], "directory"
                )
                self.assertEqual(
                    by_id[member_id]["targets"],
                    [
                        f"docs/90.references/{family}/[0-9][0-9][0-9][0-9]-*/"
                        "m[0-9][0-9][0-9][0-9]-*.md"
                    ],
                )

    def test_release_projection_preserves_required_empty_family_routers(self) -> None:
        from scripts.validation.workspace_distribution import (
            _DISTRIBUTION_ALLOWED_FILES,
        )

        for family in ("audits", "data", "research"):
            self.assertIn(
                f"docs/90.references/{family}/README.md", _DISTRIBUTION_ALLOWED_FILES
            )
        self.assertIn("docs/98.archive/README.md", _DISTRIBUTION_ALLOWED_FILES)
        self.assertTrue(
            all(path.endswith("/README.md") for path in _DISTRIBUTION_ALLOWED_FILES)
        )
        source = RELEASE_PREP.read_text(encoding="utf-8")
        self.assertIn('"$DISTRIBUTION_INVENTORY" allowed-files', source)
        self.assertIn("--reset-history", source)


if __name__ == "__main__":
    unittest.main()
