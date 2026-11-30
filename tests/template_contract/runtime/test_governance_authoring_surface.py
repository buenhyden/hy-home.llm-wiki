#!/usr/bin/env python3
"""Verify the active authoring surface inventory and its registry topology."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest
from pathlib import Path
import tempfile
from unittest import mock

from tests.template_contract.support import governance_support  # noqa: E402
from tests.template_contract.support.governance_support import *  # noqa: F401,F403
from tests.template_contract.support.governance_support import current_authority_files


class AuthoringSurfaceTests(GovernanceRuntimeContractTestsBase):
    def test_current_authority_inventory_includes_untracked_nonignored_paths(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            authority = root / ".agents/README.md"
            authority.parent.mkdir()
            authority.write_text("# Common authority\n", encoding="utf-8")
            result = mock.Mock(returncode=0, stdout=".agents/README.md\0")
            with mock.patch.object(
                governance_support.subprocess, "run", return_value=result
            ) as command:
                self.assertEqual(
                    (authority,), current_authority_files((authority.parent,), root)
                )
            arguments = command.call_args.args[0]
            self.assertIn("--others", arguments)
            self.assertIn("--exclude-standard", arguments)
            self.assertIn("-z", arguments)

    def test_current_authority_residue_rejects_general_retired_agents_routes(
        self,
    ) -> None:
        retired_agents_root = "docs/00.agent-governance/"
        with tempfile.TemporaryDirectory() as directory:
            authority = Path(directory) / "authority.md"
            authority.write_text(
                "Load " + retired_agents_root + "agents/backend.md.\n",
                encoding="utf-8",
            )
            findings = current_authority_residue_findings(
                (authority,), (retired_agents_root,)
            )
        self.assertEqual((authority.as_posix(),), findings)

    def test_external_link_label_cannot_hide_a_retired_loader_instruction(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            authority = Path(directory) / "authority.md"
            authority.write_text(
                "Run [load docs/00.agent-governance/skills/build/skill.md](https://example.org/skills).",
                encoding="utf-8",
            )
            findings = current_authority_residue_findings(
                (authority,), ("docs/00.agent-governance/",)
            )
            self.assertEqual((authority.as_posix(),), findings)

    def test_current_authority_residue_covers_each_provider_surface_type(
        self,
    ) -> None:
        retired_agents_root = "docs/00.agent-governance/"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            surfaces = (
                root / "AGENTS.md",
                root / ".claude/agents/probe.md",
                root / ".codex/agents/probe.toml",
            )
            for surface in surfaces:
                surface.parent.mkdir(parents=True, exist_ok=True)
                surface.write_text(
                    "Load " + retired_agents_root + "agents/probe.md.\n",
                    encoding="utf-8",
                )
            findings = current_authority_residue_findings(
                (surfaces[0], surfaces[1].parent.parent, surfaces[2].parent.parent),
                (retired_agents_root,),
            )
        self.assertEqual(tuple(surface.as_posix() for surface in surfaces), findings)

    def test_current_authority_residue_excludes_only_validation_negative_tests(
        self,
    ) -> None:
        retired_agents_root = "docs/00.agent-governance/"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            validation_test = root / "tests/template_contract/runtime/negative.py"
            unrelated_test = root / "scripts/other/tests/authority.py"
            for path in (validation_test, unrelated_test):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(retired_agents_root, encoding="utf-8")
            with mock.patch.object(governance_support, "ROOT", root):
                findings = current_authority_residue_findings(
                    (root / "scripts",), (retired_agents_root,)
                )
        self.assertEqual((unrelated_test.as_posix(),), findings)

    def test_active_authoring_inventory_declares_all_current_surfaces(self) -> None:
        relative_paths = {
            path.relative_to(ROOT).as_posix()
            for path in active_authoring_authority_files()
        }
        required = {
            "README.md",
            "AGENTS.md",
            "CLAUDE.md",
            "CONTRIBUTING.md",
            "DESIGN.md",
            ".github/PULL_REQUEST_TEMPLATE.md",
            "docs/03.specs/README.md",
            "docs/05.operations/guides/0001-workspace-onboarding.md",
            "docs/99.templates/README.md",
            "docs/99.templates/templates/README.md",
        }
        self.assertTrue(required <= relative_paths)
        self.assertTrue(
            all(
                path.relative_to(ROOT).as_posix() in relative_paths
                for path in (ROOT / ".agents/governance").glob("*.md")
            )
        )
        self.assertTrue(
            all(
                path.relative_to(ROOT).as_posix() in relative_paths
                for path in (ROOT / ".agents/skills").glob("*/SKILL.md")
            )
        )
        self.assertTrue(
            all(
                path.relative_to(ROOT).as_posix() in relative_paths
                for path in (ROOT / "docs/99.templates/templates").rglob("README.md")
            )
        )
        self.assertFalse(
            any(
                path.startswith(("docs/90.references/", "docs/98.archive/"))
                or (
                    path.startswith("docs/03.specs/")
                    and path != "docs/03.specs/README.md"
                )
                for path in relative_paths
            )
        )

    def test_active_authoring_scan_uses_registered_spec_targets(self) -> None:
        registry = {
            "profiles": [
                {
                    "id": "sdlc:spec",
                    "targets": ["docs/03.specs/[0-9][0-9][0-9][0-9]-*/spec.md"],
                }
            ]
        }
        cases = {
            "stale-package": (
                "Create `docs/03.specs/chg-####-slug/spec.md` before work.\n",
                True,
            ),
            "separate-design": (
                "Create `docs/03.specs/####-slug/design.md` before work.\n",
                True,
            ),
            "registered-current": (
                "Create `docs/03.specs/####-slug/spec.md` before work.\n",
                False,
            ),
        }
        for name, (text, should_fail) in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "docs/99.templates").mkdir(parents=True)
                (root / "docs/99.templates/registry.json").write_text(
                    json.dumps(registry), encoding="utf-8"
                )
                (root / "CONTRIBUTING.md").write_text(text, encoding="utf-8")
                findings = scan_active_authoring_routes(root)
                self.assertEqual(should_fail, bool(findings))

    def test_active_authoring_scan_fails_closed_on_registry_topology(self) -> None:
        cases = {
            "missing": None,
            "malformed-json": "{not-json",
            "empty-profiles": json.dumps({"profiles": []}),
            "empty-targets": json.dumps(
                {"profiles": [{"id": "sdlc:spec", "targets": []}]}
            ),
        }
        for name, registry_text in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "CONTRIBUTING.md").write_text(
                    "Create `docs/03.specs/####-slug/spec.md`.\n",
                    encoding="utf-8",
                )
                if registry_text is not None:
                    (root / "docs/99.templates").mkdir(parents=True)
                    (root / "docs/99.templates/registry.json").write_text(
                        registry_text, encoding="utf-8"
                    )
                findings = scan_active_authoring_routes(root)
                self.assertEqual(
                    ("docs/99.templates/registry.json",),
                    tuple(finding.path for finding in findings),
                )

    def test_active_authoring_scan_ignores_diagnostics_and_design_prose(
        self,
    ) -> None:
        registry = {
            "profiles": [
                {
                    "id": "sdlc:spec",
                    "targets": ["docs/03.specs/[0-9][0-9][0-9][0-9]-*/spec.md"],
                }
            ]
        }
        text = """\
Stage 03 packages do not contain `design.md` or `tests.md`.
Product design and testing prose is not an authoring route.
Diagnostic only: `docs/03.specs/chg-####-slug/design.md` is retired; do not use it.
Create `docs/03.specs/####-slug/spec.md` for the current change.
"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs/99.templates").mkdir(parents=True)
            (root / "docs/99.templates/registry.json").write_text(
                json.dumps(registry), encoding="utf-8"
            )
            (root / "docs/03.specs").mkdir(parents=True)
            (root / "docs/03.specs/README.md").write_text(text, encoding="utf-8")
            self.assertEqual((), scan_active_authoring_routes(root))

    def test_active_authoring_routes_follow_the_registry_topology(self) -> None:
        self.assertEqual((), scan_active_authoring_routes())
        self.assertTrue((ROOT / "DESIGN.md").is_file())


if __name__ == "__main__":
    unittest.main()
