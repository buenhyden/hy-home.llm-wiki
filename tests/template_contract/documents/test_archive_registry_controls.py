#!/usr/bin/env python3
"""Closed Registry declaration for Archive assessment and citation controls."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/lib"))

import document_contracts  # noqa: E402
import registry_validation  # noqa: E402


class ArchiveRegistryControlTests(unittest.TestCase):
    @staticmethod
    def load(data: dict) -> tuple[object, list[str]]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "docs/99.templates/registry.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(data), encoding="utf-8")
            registry, diagnostics = document_contracts.load_registry_structure(path)
            return registry, [item.code for item in diagnostics]

    def base(self) -> dict:
        return json.loads(
            (ROOT / "docs/99.templates/registry.json").read_text(encoding="utf-8")
        )

    def test_current_controls_load_as_one_closed_declaration(self) -> None:
        registry, codes = self.load(self.base())
        self.assertIsNotNone(registry)
        self.assertEqual([], codes)

    def test_generation_three_requires_controls(self) -> None:
        data = self.base()
        del data["archive_controls"]
        _registry, codes = self.load(data)
        self.assertIn("REG_INVALID_ARCHIVE_CONTROL", codes)

    def test_unknown_or_missing_archive_child_is_rejected(self) -> None:
        for change in ("missing", "extra"):
            with self.subTest(change=change):
                data = self.base()
                if change == "missing":
                    del data["archive_controls"]["source"]
                else:
                    data["archive_controls"]["unknown"] = {}
                _registry, codes = self.load(data)
                self.assertIn("REG_INVALID_ARCHIVE_CONTROL", codes)

    def test_malformed_field_and_unregistered_profile_are_rejected(self) -> None:
        data = self.base()
        data["archive_controls"]["citation"]["require_incident_context"] = "yes"
        _registry, malformed = self.load(data)
        self.assertIn("REG_INVALID_ARCHIVE_CONTROL", malformed)

        data = self.base()
        data["archive_controls"]["authorization"]["task_profile"] = "sdlc:missing"
        registry, codes = self.load(data)
        self.assertEqual([], codes)
        self.assertIsNotNone(registry)
        unregistered = registry_validation.validate_registry(registry, repo_root=ROOT)
        self.assertIn(
            "REG_INVALID_ARCHIVE_CONTROL", [item.code for item in unregistered]
        )

    def test_no_row_default_must_remain_outside_written_assessments(self) -> None:
        data = self.base()
        data["archive_controls"]["assessment"]["no_row"]["assessment"] = "usable"
        registry, codes = self.load(data)
        self.assertEqual([], codes)
        self.assertIsNotNone(registry)
        validated = registry_validation.validate_registry(registry, repo_root=ROOT)
        self.assertIn("REG_INVALID_ARCHIVE_CONTROL", [item.code for item in validated])

    def test_previous_generation_without_archive_controls_still_loads(self) -> None:
        historical = subprocess.run(
            [
                "git",
                "show",
                "4abb00d6ee96c84f0e1e0d6e7b3452fa646ba320:docs/99.templates/registry.json",
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        data = json.loads(historical)
        registry, codes = self.load(data)
        self.assertIsNotNone(registry)
        self.assertEqual([], codes)


if __name__ == "__main__":
    unittest.main()
