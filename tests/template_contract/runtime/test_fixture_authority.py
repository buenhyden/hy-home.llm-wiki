#!/usr/bin/env python3
"""Fixture authority boundaries for registry-derived document coverage."""

from __future__ import annotations

import ast
import json
import re
import tempfile
import unittest
from pathlib import Path
from typing import Any

from scripts.lib import document_contracts


ROOT = Path(__file__).resolve().parents[3]
REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"
PROFILE_SCHEMA_PATH = ROOT / "docs/99.templates/contracts/document-profile.schema.json"
FIXTURE_DIR = ROOT / "tests/template_contract/fixtures/document-contracts"
TEST_DIR = ROOT / "tests/template_contract"

FORBIDDEN_INVENTORY_KEYS = frozenset(
    {
        "base_commit",
        "expected_total",
        "expected_stage_counts",
        "body_sha256",
        "line_number",
    }
)
PROFILE_TABLE_MIN_ROWS = 4
PROFILE_ID_RE = re.compile(r"[a-z0-9-]+[:/][a-z0-9-]+")


def load_profile_contract_fields(schema_path: Path) -> frozenset[str]:
    """Load Registry-owned row fields from the profile schema authority."""

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    profile = schema.get("$defs", {}).get("profile", {})
    properties = profile.get("properties")
    if not isinstance(properties, dict) or "id" not in properties:
        raise AssertionError(
            "profile schema must declare $defs.profile properties including id"
        )
    return frozenset(set(properties) - {"id"})


PROFILE_CONTRACT_FIELDS = load_profile_contract_fields(PROFILE_SCHEMA_PATH) | {
    "sections",
    "status",
    "statuses",
}


def load_all_keys(value: Any) -> set[str]:
    """Return every object key from an arbitrarily nested JSON value."""

    if isinstance(value, dict):
        keys = set(value)
        for nested in value.values():
            keys.update(load_all_keys(nested))
        return keys
    if isinstance(value, list):
        keys: set[str] = set()
        for nested in value:
            keys.update(load_all_keys(nested))
        return keys
    return set()


def derive_profile_cases(registry: dict[str, Any]) -> list[tuple[str, str]]:
    """Derive positive profile/target cases from the Stage 99 registry."""

    return [
        (profile["id"], target)
        for profile in registry["profiles"]
        for target in profile["targets"]
    ]


def is_profile_contract_row(value: Any) -> bool:
    """Return whether a value is a Registry-shaped profile contract row."""

    return (
        isinstance(value, dict)
        and isinstance(value.get("id"), str)
        and PROFILE_ID_RE.fullmatch(value["id"]) is not None
        and not PROFILE_CONTRACT_FIELDS.isdisjoint(value)
    )


def is_complete_profile_table(value: Any) -> bool:
    """Return whether a nested value copies multi-profile Registry authority."""

    if isinstance(value, dict):
        profiles = value.get("profiles")
        if isinstance(profiles, dict) and profiles:
            return True
        if (
            isinstance(profiles, (list, tuple))
            and len(profiles) >= PROFILE_TABLE_MIN_ROWS
            and all(is_profile_contract_row(profile) for profile in profiles)
        ):
            return True
        profile_rows = [
            (key, nested)
            for key, nested in value.items()
            if isinstance(key, str) and PROFILE_ID_RE.fullmatch(key) is not None
        ]
        if len(profile_rows) >= PROFILE_TABLE_MIN_ROWS and all(
            isinstance(nested, (str, dict, list, tuple))
            for _key, nested in profile_rows
        ):
            return True
        return any(is_complete_profile_table(nested) for nested in value.values())
    if isinstance(value, (list, tuple)):
        profile_objects = [item for item in value if is_profile_contract_row(item)]
        if len(profile_objects) >= PROFILE_TABLE_MIN_ROWS:
            return True
        profile_rows = [
            item
            for item in value
            if isinstance(item, (list, tuple))
            and len(item) == 2
            and isinstance(item[0], str)
            and PROFILE_ID_RE.fullmatch(item[0]) is not None
            and isinstance(item[1], (str, dict, list, tuple))
        ]
        if len(profile_rows) >= PROFILE_TABLE_MIN_ROWS:
            return True
        return any(is_complete_profile_table(nested) for nested in value)
    return False


def fixture_authority_violations(fixture_dir: Path) -> list[Path]:
    """Return nested JSON fixtures that own forbidden repository facts."""

    violations: list[Path] = []
    for path in sorted(fixture_dir.rglob("*.json")):
        fixture = json.loads(path.read_text(encoding="utf-8"))
        historical = False
        if isinstance(fixture, dict) and fixture.get("schema_version") in {
            "2.0.0",
            "3.0.0",
        }:
            parsed, diagnostics = document_contracts.load_registry_structure(path)
            historical = parsed is not None and not diagnostics
        if not FORBIDDEN_INVENTORY_KEYS.isdisjoint(load_all_keys(fixture)) or (
            is_complete_profile_table(fixture) and not historical
        ):
            violations.append(path)
    return violations


def test_authority_violations(test_dir: Path) -> list[Path]:
    """Return Python tests that embed a complete profile contract table."""

    violations: list[Path] = []
    for path in sorted(test_dir.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Dict, ast.List, ast.Tuple)):
                continue
            try:
                value = ast.literal_eval(node)
            except (TypeError, ValueError):
                continue
            if is_complete_profile_table(value):
                violations.append(path)
                break
    return violations


class FixtureAuthorityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))

    def test_fixtures_do_not_copy_the_complete_valid_registry(self) -> None:
        self.assertFalse((FIXTURE_DIR / "registry-valid.json").exists())

    def test_fixture_cannot_own_repository_inventory(self) -> None:
        self.assertEqual([], fixture_authority_violations(FIXTURE_DIR))

    def test_relabelled_current_registry_is_still_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture_dir = Path(directory)
            fixture = fixture_dir / "spoofed-history.json"
            registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
            registry["schema_version"] = "3.0.0"
            fixture.write_text(json.dumps(registry), encoding="utf-8")
            self.assertEqual([fixture], fixture_authority_violations(fixture_dir))

    def test_test_source_cannot_own_complete_profile_tables(self) -> None:
        self.assertEqual([], test_authority_violations(TEST_DIR))

    def test_nested_fixture_cannot_escape_the_authority_guard(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture_dir = Path(directory)
            nested = fixture_dir / "nested/cases.json"
            nested.parent.mkdir()
            nested.write_text('{"line_number": 12}\n', encoding="utf-8")

            self.assertEqual(
                [nested],
                fixture_authority_violations(fixture_dir),
            )

    def test_nested_profile_table_cannot_escape_the_authority_guard(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture_dir = Path(directory)
            nested = fixture_dir / "nested/cases.json"
            nested.parent.mkdir()
            nested.write_text(
                (
                    '{"mutation":{"profiles":{"sdlc:plan":'
                    '{"statuses":["draft","approved"],'
                    '"sections":["Purpose","Scope"]}}}}'
                ),
                encoding="utf-8",
            )

            self.assertEqual(
                [nested],
                fixture_authority_violations(fixture_dir),
            )

    def test_bounded_single_case_fields_remain_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture_dir = Path(directory)
            case = fixture_dir / "case.json"
            case.write_text(
                json.dumps(
                    {
                        "id": "missing-plan-link",
                        "profile_id": "sdlc:task",
                        "status": "completed",
                        "target": "related_paths",
                        "section": "Authorization and Inputs",
                        "expected_code": "FLOW_MISSING_AUTHORITY",
                    }
                ),
                encoding="utf-8",
            )
            registry_case = fixture_dir / "registry-case.json"
            registry_case.write_text(
                json.dumps(
                    {
                        "profiles": [
                            {
                                "id": "sdlc:task",
                                "targets": [
                                    "docs/03.specs/0001-example/"
                                    "tasks/tsk-0001-example.md"
                                ],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            arbitrary_objects = fixture_dir / "arbitrary-objects.json"
            arbitrary_objects.write_text(
                json.dumps(
                    [
                        {
                            "id": f"case-{number}",
                            "template": f"examples/{number}.md",
                        }
                        for number in range(4)
                    ]
                ),
                encoding="utf-8",
            )

            self.assertEqual([], fixture_authority_violations(fixture_dir))

    def test_registry_shaped_fixture_table_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture_dir = Path(directory)
            fixture = fixture_dir / "registry-copy.json"
            fixture.write_text(
                json.dumps(
                    {
                        "profiles": [
                            {
                                "id": f"example:profile-{number}",
                                "targets": [f"docs/{number}.md"],
                            }
                            for number in range(4)
                        ]
                    }
                ),
                encoding="utf-8",
            )

            self.assertEqual([fixture], fixture_authority_violations(fixture_dir))

    def test_registry_shaped_python_literal_is_rejected(self) -> None:
        rows = [
            {
                "id": f"example:profile-{number}",
                "targets": [f"docs/{number}.md"],
            }
            for number in range(4)
        ]
        with tempfile.TemporaryDirectory() as directory:
            test_dir = Path(directory)
            test_path = test_dir / "test_registry_copy.py"
            test_path.write_text(
                f"PROFILE_TABLE = {{'profiles': {rows!r}}}\n",
                encoding="utf-8",
            )

            self.assertEqual([test_path], test_authority_violations(test_dir))

    def test_registry_shaped_template_table_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture_dir = Path(directory)
            fixture = fixture_dir / "template-copy.json"
            fixture.write_text(
                json.dumps(
                    {
                        "profiles": [
                            {
                                "id": f"example:profile-{number}",
                                "template": f"docs/templates/{number}.md",
                            }
                            for number in range(4)
                        ]
                    }
                ),
                encoding="utf-8",
            )

            self.assertEqual([fixture], fixture_authority_violations(fixture_dir))

    def test_scalar_profile_target_map_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture_dir = Path(directory)
            fixture = fixture_dir / "targets.json"
            fixture.write_text(
                json.dumps(
                    {
                        f"example:profile-{number}": f"docs/{number}.md"
                        for number in range(4)
                    }
                ),
                encoding="utf-8",
            )

            self.assertEqual([fixture], fixture_authority_violations(fixture_dir))

    def test_scalar_tuple_profile_target_table_is_rejected(self) -> None:
        rows = tuple(
            (f"example:profile-{number}", f"docs/{number}.md") for number in range(4)
        )
        with tempfile.TemporaryDirectory() as directory:
            test_dir = Path(directory)
            test_path = test_dir / "test_scalar_targets.py"
            test_path.write_text(
                f"PROFILE_TARGETS = {rows!r}\n",
                encoding="utf-8",
            )

            self.assertEqual([test_path], test_authority_violations(test_dir))

    def test_coordinated_registry_and_test_table_edit_is_rejected(self) -> None:
        registry = {
            "profiles": [
                {"id": f"example:profile-{number}", "targets": [f"docs/{number}.md"]}
                for number in range(4)
            ]
        }
        coordinated = tuple(
            (profile["id"], tuple(profile["targets"]))
            for profile in registry["profiles"]
        )
        self.assertEqual(
            derive_profile_cases(registry),
            [
                (profile_id, target)
                for profile_id, targets in coordinated
                for target in targets
            ],
        )

        with tempfile.TemporaryDirectory() as directory:
            test_dir = Path(directory)
            test_path = test_dir / "test_coordinated.py"
            test_path.write_text(
                "PROFILE_MATRIX = (\n"
                + "".join(
                    f"    ({profile_id!r}, {targets!r}),\n"
                    for profile_id, targets in coordinated
                )
                + ")\n",
                encoding="utf-8",
            )

            self.assertEqual([test_path], test_authority_violations(test_dir))

    def test_lcov_diagnostics_are_not_profile_authority(self) -> None:
        cases = {
            f"LF:{number}\nLH:0\n": "invalid measured input" for number in range(4)
        }
        self.assertFalse(is_complete_profile_table(cases))

    def test_canonical_profile_target_map_is_rejected(self) -> None:
        cases = {
            f"example/profile-{number}": f"docs/{number}.md" for number in range(4)
        }
        self.assertTrue(is_complete_profile_table(cases))

    def test_schema_valid_numeric_profile_map_is_rejected(self) -> None:
        cases = {
            f"1example:profile-{number}": f"docs/{number}.md" for number in range(4)
        }
        self.assertTrue(is_complete_profile_table(cases))

    def test_profile_cases_are_derived_from_the_registry(self) -> None:
        cases = derive_profile_cases(self.registry)
        self.assertTrue(cases)
        self.assertEqual(
            {profile["id"] for profile in self.registry["profiles"]},
            {profile_id for profile_id, _target in cases},
        )


if __name__ == "__main__":
    unittest.main()
