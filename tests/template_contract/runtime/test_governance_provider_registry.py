#!/usr/bin/env python3
"""Verify the provider registry, role catalog, and shared README inventory."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.governance_support import *  # noqa: F401,F403
from tests.template_contract.support.governance_support import _links  # noqa: F401


class ProviderRegistryTests(GovernanceRuntimeContractTestsBase):
    def test_supported_router_surface_is_exact(self) -> None:
        self.assertTrue((ROOT / "AGENTS.md").is_file())
        self.assertTrue((ROOT / "CLAUDE.md").is_file())

    def test_native_adapter_sets_follow_canonical_role_filenames(self) -> None:
        canonical = {
            path.stem
            for path in (ROOT / ".agents/roles").glob("*.md")
            if path.name != "README.md"
        }
        claude = {path.stem for path in (ROOT / ".claude/agents").glob("*.md")}
        codex = {path.stem for path in (ROOT / ".codex/agents").glob("*.toml")}
        self.assertEqual(canonical, claude)
        self.assertEqual(canonical, codex)

    def test_role_catalog_does_not_freeze_the_canonical_role_count(self) -> None:
        catalog = (ROOT / ".agents/roles/README.md").read_text(encoding="utf-8")
        self.assertIsNone(EXACT_ROLE_COUNT_CLAIM.search(catalog))
        for number in ("1", "23", "999"):
            with self.subTest(number=number):
                self.assertIsNotNone(
                    EXACT_ROLE_COUNT_CLAIM.search(
                        f"The exact {number} roles are current."
                    )
                )

    def test_role_catalog_names_provider_native_projections(self) -> None:
        catalog = (ROOT / ".agents/roles/README.md").read_text(encoding="utf-8")
        for required in (
            "current canonical role files",
            "provider-native projections",
            ".claude/agents/*.md",
            ".codex/agents/*.toml",
        ):
            with self.subTest(required=required):
                self.assertIn(required, catalog)

    def test_provider_registry_paths_and_shared_readme_inventory_agree(self) -> None:
        paths = set(registered_provider_paths(registry=self.registry))
        readme_path = PROVIDER_README_PATH.as_posix()
        readme_parent = Path(readme_path).parent
        tracked = docs_inventory.tracked_repository_paths()
        self.assertTrue(
            {f"./{Path(path).relative_to(readme_parent).as_posix()}" for path in paths}
            <= docs_inventory.expected_tracked_readme_links(readme_path, tracked)
        )
        self.assertEqual(
            [],
            docs_inventory.readme_inventory_issues(
                readme_path,
                (ROOT / readme_path).read_text(encoding="utf-8"),
                tracked,
            ),
        )

    def test_provider_registry_rejects_authority_and_catalog_drift(self) -> None:
        provider = next(
            profile
            for profile in self.registry.profiles
            if profile.id == "governance:provider"
        )
        for field, value in (
            ("document_type", "common"),
            ("lifecycle_class", "evidence"),
        ):
            with self.subTest(field=field):
                mutation = replace(provider, **{field: value})
                mutated_registry = replace(
                    self.registry,
                    profiles=tuple(
                        mutation if profile is provider else profile
                        for profile in self.registry.profiles
                    ),
                )
                with self.assertRaises(AssertionError):
                    registered_provider_paths(registry=mutated_registry)
        targets = (
            ".claude/README.md",
            "docs/elsewhere/claude.md",
        )
        mutation = replace(provider, targets=targets)
        mutated_registry = replace(
            self.registry,
            profiles=tuple(
                mutation if profile is provider else profile
                for profile in self.registry.profiles
            ),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for target in targets:
                path = root / target
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("provider\n", encoding="utf-8")
            with self.assertRaises(AssertionError):
                registered_provider_paths(root, registry=mutated_registry)

    def test_shared_provider_readme_inventory_rejects_table_drift(self) -> None:
        readme_path = PROVIDER_README_PATH.as_posix()
        text = (ROOT / readme_path).read_text(encoding="utf-8")
        provider = Path(sorted(registered_provider_paths(registry=self.registry))[0])
        link = f"./{provider.relative_to(Path(readme_path).parent).as_posix()}"
        row = next(line for line in text.splitlines() if f"]({link})" in line)
        mutations = {
            "missing": text.replace(f"{row}\n", "", 1),
            "stale": text.replace(row, f"{row}\n{row.replace(link, './ghost.md')}", 1),
            "duplicate": text.replace(row, f"{row}\n{row}", 1),
            "malformed": text.replace(row, row + " extra |", 1),
        }
        tracked = docs_inventory.tracked_repository_paths()
        for name, mutation in mutations.items():
            with self.subTest(name=name):
                self.assertTrue(
                    docs_inventory.readme_inventory_issues(
                        readme_path, mutation, tracked
                    )
                )

    def test_common_routing_summaries_have_only_the_required_routes(self) -> None:
        for path in (
            ROOT / "AGENTS.md",
            ROOT / ".agents/README.md",
        ):
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                text = path.read_text(encoding="utf-8")
                links = _links(path.relative_to(ROOT).as_posix(), text)
                self.assertTrue(COMMON_ROUTING_LINKS <= links)
                for route in COMMON_ROUTING_PATH_ROUTES:
                    self.assertIn(f"`{route}`", text)
                    self.assertNotIn(f"]({route})", text)
                self.assertNotIn("Provider Routes", text)

    def test_provider_names_outside_agent_authority_are_product_text(self) -> None:
        from scripts.validation import runtime_boundaries

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            authority = root / ".agents"
            authority.mkdir()
            (authority / "README.md").write_text("# Authority\n", encoding="utf-8")
            for name in (
                "evaluations",
                "governance",
                "knowledge",
                "prompts",
                "roles",
                "skills",
            ):
                (authority / name).mkdir()
            workflow = root / ".github/workflows/app.yml"
            workflow.parent.mkdir(parents=True)
            workflow.write_text(
                "env:\n  KEY: ${{ secrets.GEMINI_API_KEY }}\n", encoding="utf-8"
            )
            with mock.patch.object(runtime_boundaries.runtime_scan, "ROOT", root):
                self.assertEqual(0, runtime_boundaries.validate_harness_contract())


if __name__ == "__main__":
    unittest.main()
