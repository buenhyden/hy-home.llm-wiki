#!/usr/bin/env python3
"""Bounded P02 profile migration and closed lifecycle schema regressions."""

from __future__ import annotations
import copy
import json
import unittest
import subprocess
import tempfile
from unittest.mock import patch
from pathlib import Path
from jsonschema import Draft202012Validator, RefResolver
from scripts.lib import document_contracts as contracts
from tests.template_contract.support.profile_migration_support import (
    retained_migration_row,
    retained_registry,
)

ROOT = Path(__file__).resolve().parents[3]
PROFILE_ID = "governance:readme-github-surface"
PATH = ".github/repository-surface.md"


class ProfileContractTests(unittest.TestCase):
    def test_current_registry_rejects_retired_migration_declaration(self):
        from scripts.lib.registry_parsing import _parse_registry_text

        data = json.loads((ROOT / "docs/99.templates/registry.json").read_text())
        row = retained_migration_row()
        schemas = [
            json.loads(path.read_text())
            for path in (ROOT / "docs/99.templates/contracts").glob("*.schema.json")
        ]
        schema = next(
            item
            for item in schemas
            if item["$id"].endswith("document-profile.schema.json")
        )
        resolver = RefResolver.from_schema(
            schema, store={item["$id"]: item for item in schemas}
        )
        validator = Draft202012Validator(schema, resolver=resolver)
        for name, declaration in (("retained", [row]), ("empty", []), ("null", None)):
            with self.subTest(name=name):
                changed = copy.deepcopy(data)
                changed["lifecycle_controls"]["profile_migrations"] = declaration
                self.assertTrue(list(validator.iter_errors(changed)))
                parsed, errors = _parse_registry_text(
                    json.dumps(changed), source_path="docs/99.templates/registry.json"
                )
                self.assertTrue(parsed is None, errors)
                self.assertIn(
                    "REG_INVALID_LIFECYCLE_CONTROL", [error.code for error in errors]
                )

    def test_historical_registry_reads_retired_migration_without_task_lookup(self):
        from scripts.lib.registry_parsing import _parse_registry_text

        source = json.dumps(retained_registry())
        with patch.object(Path, "read_text", side_effect=AssertionError("task lookup")):
            parsed, errors = _parse_registry_text(
                source, source_path="docs/99.templates/registry.json", historical=True
            )
        self.assertIsNotNone(parsed, errors)
        self.assertFalse(errors)
        self.assertEqual(1, len(parsed.lifecycle_controls.profile_migrations))

    def test_github_navigation_uses_common_core_and_active_only(self):
        registry, diagnostics = contracts.load_registry(
            ROOT / "docs/99.templates/registry.json", repo_root=ROOT
        )
        self.assertFalse(diagnostics)
        profile = next(p for p in registry.profiles if p.id == PROFILE_ID)
        self.assertEqual("common/readme", profile.authored_type)
        self.assertEqual(("active",), profile.allowed_statuses)
        core = ["Overview", "Scope", "Structure", "Usage", "Related Documents"]
        self.assertEqual(core, [s for s in profile.required_sections if s in core])
        self.assertIn("Workflow Inventory", profile.required_sections)
        self.assertEqual(
            (),
            tuple(
                contracts.validate_document(
                    registry, path=PATH, text=(ROOT / PATH).read_text()
                )
            ),
        )

    def test_schema_and_loader_reject_unknown_lifecycle_fields(self):
        data = json.loads((ROOT / "docs/99.templates/registry.json").read_text())
        schemas = [
            json.loads(p.read_text())
            for p in (ROOT / "docs/99.templates/contracts").glob("*.schema.json")
        ]
        schema = next(
            s for s in schemas if s["$id"].endswith("document-profile.schema.json")
        )
        resolver = RefResolver.from_schema(schema, store={s["$id"]: s for s in schemas})
        validator = Draft202012Validator(schema, resolver=resolver)
        self.assertEqual([], list(validator.iter_errors(data)))
        for key, value in (
            ("unsupported_field", True),
            ("document_contract_cutover", 42),
        ):
            changed = copy.deepcopy(data)
            changed["lifecycle_controls"][key] = value
            with self.subTest(key=key):
                self.assertTrue(list(validator.iter_errors(changed)))

    def test_profile_migration_parser_rejects_unknown_fields(self):
        from scripts.lib.historical_profile_migrations import parse_profile_migrations
        from scripts.lib.registry_profile_parsing import Rejection

        self.assertIsInstance(parse_profile_migrations([{"unknown": True}]), Rejection)


if __name__ == "__main__":
    unittest.main()


class HistoricalMigrationDeclarationTests(unittest.TestCase):
    def test_retained_declaration_is_valid_only_for_historical_parse(self):
        from scripts.lib.registry_parsing import _parse_registry_text
        from tests.template_contract.support.profile_migration_support import (
            retained_registry,
        )

        old = retained_registry()
        text = json.dumps(old)
        parsed, errors = _parse_registry_text(
            text, source_path="docs/99.templates/registry.json", historical=True
        )
        self.assertIsNotNone(parsed, errors)
        self.assertFalse(errors)
        self.assertEqual(1, len(parsed.lifecycle_controls.profile_migrations))
        current, errors = _parse_registry_text(
            text, source_path="docs/99.templates/registry.json"
        )
        self.assertIsNone(current)
        self.assertIn("REG_INVALID_LIFECYCLE_CONTROL", [error.code for error in errors])

    def test_historical_declaration_rejects_malformed_rows(self):
        from scripts.lib.registry_parsing import _parse_registry_text
        from tests.template_contract.support.profile_migration_support import (
            retained_registry,
        )

        old = retained_registry()
        row = old["lifecycle_controls"]["profile_migrations"][0]
        malformed_rows = (
            ("null declaration", None),
            ("object declaration", row),
            ("empty declaration", []),
            ("two rows", [row, row]),
            ("non-object row", [None]),
            ("extra field", [{**row, "extra": True}]),
            (
                "missing field",
                [{key: value for key, value in row.items() if key != "path"}],
            ),
            ("source revision format", [{**row, "source_revision": "wrong"}]),
            ("source revision type", [{**row, "source_revision": None}]),
            ("source hash format", [{**row, "source_profile_hash": "wrong"}]),
            ("source hash type", [{**row, "source_profile_hash": None}]),
            *(
                (key, [{**row, key: "wrong"}])
                for key in (
                    "path",
                    "profile_id",
                    "from_type",
                    "to_type",
                    "from_status",
                    "to_status",
                    "owning_task",
                    "approval_ref",
                )
            ),
        )
        for name, malformed in malformed_rows:
            with self.subTest(name=name):
                changed = copy.deepcopy(old)
                changed["lifecycle_controls"]["profile_migrations"] = malformed
                parsed, errors = _parse_registry_text(
                    json.dumps(changed),
                    source_path="historical-registry.json",
                    historical=True,
                )
                self.assertIsNone(parsed)
                self.assertIn(
                    "REG_INVALID_LIFECYCLE_CONTROL", [error.code for error in errors]
                )


class RetainedHistoryFixtureTests(unittest.TestCase):
    def test_history_lookup_uses_reachable_regular_registry_blob(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "docs/99.templates/registry.json"
            target.parent.mkdir(parents=True)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            target.write_text(json.dumps(retained_registry()))
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            commit = [
                "git",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "commit",
                "-qm",
            ]
            subprocess.run([*commit, "retained declaration"], cwd=root, check=True)
            target.write_bytes((ROOT / "docs/99.templates/registry.json").read_bytes())
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run([*commit, "current declaration"], cwd=root, check=True)

            first = retained_registry(root)
            self.assertEqual(
                retained_migration_row(),
                first["lifecycle_controls"]["profile_migrations"][0],
            )
            first["lifecycle_controls"]["profile_migrations"] = []
            self.assertEqual(
                1,
                len(
                    retained_registry(root)["lifecycle_controls"]["profile_migrations"]
                ),
            )

    def test_history_lookup_reports_absent_retained_declaration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "docs/99.templates/registry.json"
            target.parent.mkdir(parents=True)
            target.write_bytes((ROOT / "docs/99.templates/registry.json").read_bytes())
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.test",
                    "commit",
                    "-qm",
                    "current only",
                ],
                cwd=root,
                check=True,
            )
            with self.assertRaisesRegex(RuntimeError, "no retained profile migration"):
                retained_registry(root)


class DistributionMigrationTests(unittest.TestCase):
    def test_strict_distribution_key_presence_and_malformed_registry(self):
        import contextlib
        import io
        from scripts.validation import workspace_distribution as distribution

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".project-template.json").write_text(
                '{"schema_version":1,"workspace_mode":"template","project_name":"Project-Template"}'
            )
            for relative in distribution._DISTRIBUTION_ALLOWED_FILES:
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("Navigation.\n")
            target = root / "docs/99.templates/registry.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            with (
                patch.dict(distribution.os.environ, PROJECT_TEMPLATE_ROOT=str(root)),
                # This fixture isolates Registry/migration admission; the
                # real common-authority boundary is exercised separately.
                patch.object(distribution, "validate_common_authority"),
                patch.object(distribution, "examples_main", return_value=0),
                patch("docs_inventory.validate_readme_identifiers", return_value=[]),
                patch.object(
                    distribution.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess([], 0, stdout="main\n"),
                ),
                contextlib.redirect_stdout(io.StringIO()) as captured,
            ):
                target.write_text('{"lifecycle_controls":{}}')
                self.assertEqual(
                    0,
                    distribution._template_distribution("strict"),
                    captured.getvalue(),
                )
                self.assertEqual(0, distribution._template_distribution("warn-only"))
                self.assertEqual(0, distribution._template_distribution("auto"))
                for content in (
                    '{"lifecycle_controls":{"profile_migrations":[]}}',
                    "not json",
                    "[]",
                    '{"lifecycle_controls":42}',
                    "{}",
                ):
                    target.write_text(content)
                    self.assertEqual(1, distribution._template_distribution("strict"))
                target.unlink()
                self.assertEqual(1, distribution._template_distribution("strict"))
                target.write_text('{"lifecycle_controls":{}}')
                extra = root / "docs/03.specs/extra.md"
                extra.write_text("forbidden")
                self.assertEqual(1, distribution._template_distribution("strict"))
                self.assertEqual(0, distribution._template_distribution("warn-only"))
                (root / distribution._DISTRIBUTION_ALLOWED_FILES[0]).unlink()
                self.assertEqual(1, distribution._template_distribution("strict"))
                (root / ".project-template.json").write_text(
                    '{"schema_version":1,"workspace_mode":"derived","project_name":"fixture"}'
                )
                self.assertEqual(1, distribution._template_distribution("strict"))
