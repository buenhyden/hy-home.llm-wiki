#!/usr/bin/env python3
"""Verify Skill catalog navigation against each native entry's current metadata."""

from __future__ import annotations

import re
import sys
import unittest
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
VALIDATION = ROOT / "scripts/validation"
if str(VALIDATION) not in sys.path:
    sys.path.insert(0, str(VALIDATION))

import skill_quality  # noqa: E402

GOVERNED_SKILLS = ROOT / ".agents/skills"
CATALOG = GOVERNED_SKILLS / "README.md"


def governed_skill_files() -> list[Path]:
    return sorted(GOVERNED_SKILLS.glob("*/SKILL.md"))


class SkillCatalogAgreementTests(unittest.TestCase):
    """Every catalog row states what the Skill it indexes declares."""

    def test_the_catalog_indexes_every_governed_skill(self) -> None:
        """Guard against vacuity: no rows would pass the agreement test."""

        self.assertTrue(governed_skill_files())
        self.assertEqual(
            [],
            skill_quality.governed_skill_catalog_findings(
                governed_skill_files(), CATALOG
            ),
        )

    def test_a_stale_row_is_reported(self) -> None:
        seeded = ROOT / "_workspace/seeded-catalog-README.md"
        seeded.parent.mkdir(parents=True, exist_ok=True)
        rows, count = re.subn(
            r"^\| \[ops-sop\]\(\./ops-sop/\) \|[^|\n]*\|$",
            "| [missing-procedure](./missing-procedure/) | Unavailable procedure |",
            CATALOG.read_text(encoding="utf-8"),
            flags=re.MULTILINE,
        )
        self.assertEqual(1, count, "the ops-sop row seed matched nothing")
        seeded.write_text(rows, encoding="utf-8")
        try:
            findings = skill_quality.governed_skill_catalog_findings(
                governed_skill_files(), seeded
            )
        finally:
            seeded.unlink()
        self.assertEqual(2, len(findings))
        self.assertTrue(
            any(
                "ops-sop" in finding and "no catalog row" in finding
                for finding in findings
            )
        )
        self.assertTrue(
            any(
                "missing-procedure" in finding and "no SKILL.md" in finding
                for finding in findings
            )
        )

    def test_a_skill_with_no_row_is_reported(self) -> None:
        """A Skill absent from the catalog cannot be selected from it."""

        seeded = ROOT / "_workspace/seeded-catalog-missing-README.md"
        seeded.parent.mkdir(parents=True, exist_ok=True)
        rows = "\n".join(
            line
            for line in CATALOG.read_text(encoding="utf-8").splitlines()
            if "[ops-sop](./ops-sop/)" not in line
        )
        seeded.write_text(rows + "\n", encoding="utf-8")
        try:
            findings = skill_quality.governed_skill_catalog_findings(
                governed_skill_files(), seeded
            )
        finally:
            seeded.unlink()
        self.assertEqual(1, len(findings))
        self.assertIn("no catalog row", findings[0])

    def test_duplicate_catalog_entry_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            seeded = Path(directory) / "README.md"
            catalog = CATALOG.read_text(encoding="utf-8")
            row = next(
                line for line in catalog.splitlines() if "[ops-sop](./ops-sop/)" in line
            )
            seeded.write_text(catalog.replace(row, row + "\n" + row), encoding="utf-8")
            findings = skill_quality.governed_skill_catalog_findings(
                governed_skill_files(), seeded
            )
        self.assertEqual(1, len(findings))
        self.assertIn("duplicate 'ops-sop'", findings[0])

    def test_catalog_cannot_offer_an_inactive_native_skill(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            entry = Path(directory) / "ops-sop/SKILL.md"
            entry.parent.mkdir()
            original = GOVERNED_SKILLS / "ops-sop/SKILL.md"
            text = original.read_text(encoding="utf-8")
            self.assertIn('  status: "active"', text)
            entry.write_text(
                text.replace('  status: "active"', '  status: "retired"'),
                encoding="utf-8",
            )
            paths = [
                entry if path == original else path for path in governed_skill_files()
            ]
            findings = skill_quality.governed_skill_catalog_findings(paths, CATALOG)
        self.assertEqual(1, len(findings))
        self.assertIn("retired", findings[0])

    def test_an_unreadable_catalog_is_reported_rather_than_passed(self) -> None:
        findings = skill_quality.governed_skill_catalog_findings(
            governed_skill_files(), GOVERNED_SKILLS / "does-not-exist.md"
        )
        self.assertEqual(1, len(findings))
        self.assertIn("is not a pass", findings[0])


if __name__ == "__main__":
    unittest.main()
