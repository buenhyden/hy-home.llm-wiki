"""Repository-aware Registry validation rejects malformed parsed contracts."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import unittest

from scripts.lib.document_contracts import load_registry_structure
from scripts.lib.registry_validation import validate_registry


ROOT = Path(__file__).resolve().parents[3]


class RegistryValidationBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = load_registry_structure(
            ROOT / "docs/99.templates/registry.json"
        )
        if cls.registry is None or diagnostics:
            raise AssertionError(diagnostics)

    def test_structural_guards_reject_malformed_parsed_registry(self) -> None:
        registry = self.registry
        variants = (
            (
                "unsupported generation",
                replace(registry, schema_version="5.0.0"),
                "REG_INVALID_ENUM",
            ),
            (
                "missing Archive controls",
                replace(registry, archive_controls=None),
                "REG_INVALID_ARCHIVE_CONTROL",
            ),
            (
                "partial stable controls",
                replace(registry, topology_controls=None),
                "REG_INVALID_TOPOLOGY_CONTROL",
            ),
            (
                "wrong key order",
                replace(registry, canonical_key_order=("type",)),
                "REG_INVALID_KEY_ORDER",
            ),
            (
                "unknown document type",
                replace(registry, types=("unsupported",)),
                "REG_INVALID_ENUM",
            ),
        )
        for name, candidate, expected in variants:
            with self.subTest(name=name):
                self.assertIn(
                    expected,
                    {
                        finding.code
                        for finding in validate_registry(candidate, repo_root=ROOT)
                    },
                )

    def test_profile_guards_reject_invalid_identity_status_and_paths(self) -> None:
        registry = self.registry
        original = registry.profiles[0]
        variants = (
            (
                "wrong composite ID",
                replace(original, id="wrong:id"),
                "REG_INVALID_PROFILE_ID",
            ),
            (
                "unsupported retention",
                replace(original, retention_mode="unsafe"),
                "REG_INVALID_ENUM",
            ),
            ("missing target", replace(original, targets=()), "REG_INVALID_SHAPE"),
            (
                "duplicate statuses",
                replace(original, allowed_statuses=("draft", "draft")),
                "REG_INVALID_ENUM",
            ),
            (
                "missing transition",
                replace(original, transitions={}),
                "REG_INVALID_TRANSITION",
            ),
            (
                "missing template",
                replace(original, template="docs/99.templates/missing.md"),
                "REG_MISSING_TEMPLATE",
            ),
        )
        for name, profile, expected in variants:
            with self.subTest(name=name):
                candidate = replace(
                    registry, profiles=(profile, *registry.profiles[1:])
                )
                self.assertIn(
                    expected,
                    {
                        finding.code
                        for finding in validate_registry(candidate, repo_root=ROOT)
                    },
                )

    def test_only_declared_return_edges_pass_and_s04_edges_exist(self) -> None:
        profiles = {profile.id: profile for profile in self.registry.profiles}
        self.assertEqual(
            ("approved", "rejected"),
            tuple(profiles["sdlc:requirement"].transitions["in-review"]),
        )
        self.assertEqual(
            (), tuple(profiles["sdlc:requirement"].transitions["rejected"])
        )
        self.assertEqual(
            ("investigating",),
            tuple(profiles["operation:incident"].transitions["resolved"]),
        )
        self.assertNotIn(
            "REG_INVALID_TRANSITION",
            {item.code for item in validate_registry(self.registry, repo_root=ROOT)},
        )
        for profile_id, source, destination in (
            ("operation:incident", "resolved", "open"),
            ("operation:postmortem", "published", "draft"),
            ("sdlc:requirement", "rejected", "in-review"),
        ):
            with self.subTest(edge=f"{profile_id} {source}->{destination}"):
                profile = profiles[profile_id]
                changed = replace(
                    profile,
                    transitions={**profile.transitions, source: (destination,)},
                )
                candidate = replace(
                    self.registry,
                    profiles=tuple(
                        changed if item.id == profile_id else item
                        for item in self.registry.profiles
                    ),
                )
                self.assertIn(
                    "REG_INVALID_TRANSITION",
                    {
                        finding.code
                        for finding in validate_registry(candidate, repo_root=ROOT)
                    },
                )


if __name__ == "__main__":
    unittest.main()
