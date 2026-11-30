#!/usr/bin/env python3
"""Verify the Stage 00 route scanner and governance topology families."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest
from unittest.mock import patch

from tests.template_contract.support.governance_support import *  # noqa: F401,F403


class GovernanceTopologyTests(GovernanceRuntimeContractTestsBase):
    def test_current_authority_reader_rejects_invalid_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            policies = root / ".agents/governance"
            policies.mkdir(parents=True)
            (policies / "current-policy.md").write_bytes(b"# Current policy\n\xff\xfe")
            findings = (
                runtime_owner.root_router_contracts.validate_current_authority_files(
                    root
                )
            )
        self.assertEqual(
            {("ROUTER_AUTHORITY_ENCODING", ".agents/governance/current-policy.md")},
            {(finding.code, finding.path) for finding in findings},
        )

    def test_stage00_topology_has_only_approved_authority_families(self) -> None:
        stage = ROOT / ".agents"
        directories = {path.name for path in stage.iterdir() if path.is_dir()}
        files = {path.name for path in stage.iterdir() if path.is_file()}
        self.assertEqual(
            {"evaluations", "governance", "knowledge", "prompts", "roles", "skills"},
            directories,
        )
        self.assertEqual({"README.md"}, files)


class ReadmeIndexCoverageTests(unittest.TestCase):
    """SPEC-0055: every hand-authored stage index is validated, not just generated ones."""

    @staticmethod
    def _registry_indexed_readmes() -> set[str]:
        return {
            path
            for path, owns_index in docs_inventory.README_README_CONTRACTS.items()
            if owns_index
        }

    def test_every_registry_indexed_readme_is_inventory_validated(self) -> None:
        """Coverage derives from the Registry, not from a hand-maintained list.

        The Archive README is a direct-member index like every other one: its
        class directories are its rows and provenance stays in the envelopes.
        """
        self.assertEqual(
            self._registry_indexed_readmes(),
            set(docs_inventory.inventory_validated_readme_paths()),
        )

    def test_index_rejects_a_descendant_row(self) -> None:
        """A README lists its direct members; a child directory's own files are
        not its rows, even when every one of them is listed."""
        tracked = frozenset(
            {
                "docs/02.architecture/README.md",
                "docs/02.architecture/decisions/0001-alpha.md",
                "docs/02.architecture/descriptions/0001-view.md",
            }
        )
        body = (
            "## Documents\n\n"
            "| Path | Purpose |\n"
            "| --- | --- |\n"
            "| [0001-alpha.md](./decisions/0001-alpha.md) | a |\n"
            "| [0001-view.md](./descriptions/0001-view.md) | v |\n"
        )
        issues = " ".join(
            docs_inventory.readme_inventory_issues(
                "docs/02.architecture/README.md", body, tracked
            )
        )
        self.assertIn("missing=['./decisions/', './descriptions/']", issues)
        self.assertIn("./decisions/0001-alpha.md", issues.split("stale=")[1])

    def test_index_accepts_direct_directory_rows(self) -> None:
        tracked = frozenset(
            {
                "docs/02.architecture/README.md",
                "docs/02.architecture/decisions/0001-alpha.md",
                "docs/02.architecture/descriptions/0001-view.md",
            }
        )
        body = (
            "## Documents\n\n"
            "| Path | Purpose |\n"
            "| --- | --- |\n"
            "| [decisions](./decisions/) | decisions |\n"
            "| [descriptions](./descriptions/) | descriptions |\n"
        )
        self.assertEqual(
            [],
            docs_inventory.readme_inventory_issues(
                "docs/02.architecture/README.md", body, tracked
            ),
        )

    def test_package_row_is_checked_against_its_spec(self) -> None:
        """A package directory has no README, so its row reports its Spec, and
        the drift check reads the same file."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "docs/03.specs/0001-alpha"
            package.mkdir(parents=True)
            (package / "spec.md").write_text(
                '---\nstatus: "completed"\nupdated: "2026-09-25"\n---\n'
            )
            body = "| [0001-alpha](./0001-alpha/) | package | Alpha | active | 2026-09-25 |\n"
            with patch.object(docs_inventory, "ROOT", root):
                issues = docs_inventory.documents_table_row_drift(
                    "docs/03.specs/README.md", body
                )
        self.assertTrue(
            any("row status says `active`" in issue for issue in issues), issues
        )

    def test_index_rejects_an_unprefixed_descendant_row(self) -> None:
        tracked = frozenset(
            {
                "docs/02.architecture/README.md",
                "docs/02.architecture/decisions/0001-alpha.md",
            }
        )
        body = (
            "## Documents\n\n"
            "| Path | Purpose |\n"
            "| --- | --- |\n"
            "| [decisions](./decisions/) | d |\n"
            "| [0001-alpha.md](decisions/0001-alpha.md) | a |\n"
        )
        issues = " ".join(
            docs_inventory.readme_inventory_issues(
                "docs/02.architecture/README.md", body, tracked
            )
        )
        self.assertIn("decisions/0001-alpha.md", issues)

    def test_skill_row_is_checked_against_its_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / ".agents/skills/alpha"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(
                '---\nname: "alpha"\nmetadata:\n'
                '  governance.status: "active"\n'
                '  governance.updated: "2026-09-10"\n---\n'
            )
            body = "| [alpha](./alpha/) | package | Alpha | active | 2026-09-01 |\n"
            with patch.object(docs_inventory, "ROOT", root):
                issues = docs_inventory.documents_table_row_drift(
                    ".agents/skills/README.md", body
                )
        self.assertTrue(any("2026-09-10" in issue for issue in issues), issues)

    def test_unprefixed_row_is_drift_checked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "docs/03.specs/0001-alpha"
            package.mkdir(parents=True)
            (package / "spec.md").write_text(
                '---\nstatus: "completed"\nupdated: "2026-09-25"\n---\n'
            )
            body = "| [0001-alpha](0001-alpha/) | package | Alpha | active | 2026-09-25 |\n"
            with patch.object(docs_inventory, "ROOT", root):
                issues = docs_inventory.documents_table_row_drift(
                    "docs/03.specs/README.md", body
                )
        self.assertTrue(any("row status says `active`" in i for i in issues), issues)

    def test_an_indented_key_outside_frontmatter_is_not_a_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs/x").mkdir(parents=True)
            (root / "docs/x/note.md").write_text(
                "# Note\n\n```yaml\n  status: draft\n  updated: 2020-01-01\n```\n"
            )
            body = "| [note.md](./note.md) | md | Note | active | 2026-09-25 |\n"
            with patch.object(docs_inventory, "ROOT", root):
                issues = docs_inventory.documents_table_row_drift(
                    "docs/x/README.md", body
                )
        self.assertEqual([], issues)


if __name__ == "__main__":
    unittest.main()
