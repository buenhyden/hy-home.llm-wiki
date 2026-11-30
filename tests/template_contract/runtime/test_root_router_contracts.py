#!/usr/bin/env python3
"""Focused regression tests for the two supported root routers."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/validation"))

from root_router_contracts import ROUTER_SPECS, validate_root_router_contracts  # noqa: E402


class RootRouterContractTests(unittest.TestCase):
    def fixture_root(self) -> tempfile.TemporaryDirectory[str]:
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        for rel_path in ROUTER_SPECS:
            shutil.copy2(ROOT / rel_path, root / rel_path)
        return temp

    def codes(self, root: Path) -> set[str]:
        return {item.code for item in validate_root_router_contracts(root)}

    def test_claude_requires_common_entry_import(self) -> None:
        with self.fixture_root() as directory:
            root = Path(directory)
            path = root / "CLAUDE.md"
            path.write_text(
                path.read_text(encoding="utf-8").replace("@AGENTS.md\n", ""),
                encoding="utf-8",
            )
            self.assertIn("ROUTER_IMPORTS", self.codes(root))

    def test_common_entry_rejects_codex_only_syntax(self) -> None:
        for token in ("spawn_agent", "fork_turns", "agent_type", ".codex/agents/"):
            with self.subTest(token=token), self.fixture_root() as directory:
                root = Path(directory)
                path = root / "AGENTS.md"
                path.write_text(
                    path.read_text(encoding="utf-8") + f"\nUse `{token}`.\n",
                    encoding="utf-8",
                )
                self.assertIn("ROUTER_PROVIDER_SYNTAX", self.codes(root))

    def test_authority_directory_symlink_is_rejected_without_reading_target(
        self,
    ) -> None:
        with (
            self.fixture_root() as directory,
            tempfile.TemporaryDirectory() as external,
        ):
            root = Path(directory)
            target = Path(external)
            (target / "unsafe.md").write_bytes(b"\xff")
            (root / ".agents").symlink_to(target, target_is_directory=True)
            codes = self.codes(root)
            self.assertIn("ROUTER_SYMLINK", codes)

    def test_rejects_missing_bootstrap_route(self) -> None:
        with self.fixture_root() as temp_dir:
            root = Path(temp_dir)
            path = root / "AGENTS.md"
            path.write_text(
                path.read_text(encoding="utf-8").replace(
                    ".agents/governance/bootstrap.md",
                    ".agents/governance/missing.md",
                ),
                encoding="utf-8",
            )
            self.assertTrue(self.codes(root) & {"ROUTER_LINK", "ROUTER_SECTION_LINK"})

    def test_rejects_missing_registry_path_route(self) -> None:
        """The Registry route survives losing its link, as a path route.

        The Documentation Protocol forbids a link from a root router into a
        numbered `docs/` stage, so the Registry is required as a code-span
        path instead. Dropping that path must still be caught, or the rule
        change would have quietly removed the route requirement.
        """
        for router in ("AGENTS.md", "CLAUDE.md"):
            with self.subTest(router=router), self.fixture_root() as temp_dir:
                root = Path(temp_dir)
                path = root / router
                path.write_text(
                    path.read_text(encoding="utf-8").replace(
                        "`docs/99.templates/registry.json`",
                        "the document registry",
                    ),
                    encoding="utf-8",
                )
                self.assertIn("ROUTER_SECTION_PATH_ROUTE", self.codes(root))

    def test_registry_route_as_a_link_is_rejected(self) -> None:
        """A restored link would violate the outbound direction rule."""
        with self.fixture_root() as temp_dir:
            root = Path(temp_dir)
            path = root / "AGENTS.md"
            path.write_text(
                path.read_text(encoding="utf-8").replace(
                    "Stage 99 registry (`docs/99.templates/registry.json`)",
                    "[Stage 99 registry](docs/99.templates/registry.json)",
                ),
                encoding="utf-8",
            )
            codes = self.codes(root)
            self.assertTrue(
                codes & {"ROUTER_LINK_UNEXPECTED", "ROUTER_SECTION_PATH_ROUTE"}, codes
            )

    def test_rejects_extra_provider_route(self) -> None:
        with self.fixture_root() as temp_dir:
            root = Path(temp_dir)
            path = root / "AGENTS.md"
            path.write_text(
                path.read_text(encoding="utf-8")
                + "\n[provider note](.gemini/README.md)\n",
                encoding="utf-8",
            )
            self.assertIn("ROUTER_LINK_UNEXPECTED", self.codes(root))

    def test_rejects_missing_common_skill_catalog_route(self) -> None:
        with self.fixture_root() as temp_dir:
            root = Path(temp_dir)
            path = root / "AGENTS.md"
            path.write_text(
                path.read_text(encoding="utf-8").replace(
                    ".agents/skills/README.md",
                    ".agents/skills/missing.md",
                ),
                encoding="utf-8",
            )
            self.assertTrue(self.codes(root) & {"ROUTER_LINK", "ROUTER_SECTION_LINK"})

    def test_postflight_route_is_required_in_each_router(self) -> None:
        for router in ("AGENTS.md", "CLAUDE.md"):
            with self.subTest(router=router), self.fixture_root() as temp_dir:
                root = Path(temp_dir)
                path = root / router
                path.write_text(
                    path.read_text(encoding="utf-8").replace(
                        ".agents/governance/postflight.md",
                        ".agents/governance/unknown.md",
                    ),
                    encoding="utf-8",
                )
                self.assertIn("ROUTER_SECTION_LINK", self.codes(root))

    def test_rejects_copied_policy_section(self) -> None:
        with self.fixture_root() as temp_dir:
            root = Path(temp_dir)
            path = root / "CLAUDE.md"
            path.write_text(
                path.read_text(encoding="utf-8")
                + "\n## Rules\n\nAgents MUST copy this provider policy.\n",
                encoding="utf-8",
            )
            self.assertIn("ROUTER_SECTIONS", self.codes(root))

    def test_rejects_duplicate_native_role_marker(self) -> None:
        with self.fixture_root() as temp_dir:
            root = Path(temp_dir)
            (root / "EXTRA.md").write_text(
                "# Extra\n\n> Thin Claude runtime shim.\n",
                encoding="utf-8",
            )
            self.assertIn("ROUTER_ROLE_DUPLICATE", self.codes(root))


if __name__ == "__main__":
    unittest.main()
