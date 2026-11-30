#!/usr/bin/env python3
"""Prove the root router diagnostics still fire for a real break."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import os
import shutil
import unittest
from pathlib import Path

from tests.template_contract.support.diagnostic_emission_support import (  # noqa: F401
    ROOT,
    Case,
    DiagnosticEmissionTestCase,
    routers,
)

ROUTER_SPECS = routers.ROUTER_SPECS


def _seed(root: Path) -> None:
    for relative in ROUTER_SPECS:
        shutil.copy2(ROOT / relative, root / relative)


def rewrite(relative: str, old: str, new: str):
    def apply(root: Path) -> None:
        _seed(root)
        path = root / relative
        path.write_text(
            path.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8"
        )

    return apply


def create(relative: str, text: str):
    def apply(root: Path) -> None:
        _seed(root)
        (root / relative).write_text(text, encoding="utf-8")

    return apply


def remove(relative: str):
    def apply(root: Path) -> None:
        _seed(root)
        (root / relative).unlink()

    return apply


def _symlink(root: Path) -> None:
    _seed(root)
    (root / "AGENTS.md").unlink()
    (root / "AGENTS.md").symlink_to("CLAUDE.md")


def _invalid_utf8(root: Path) -> None:
    _seed(root)
    (root / "AGENTS.md").write_bytes(b"# AGENTS.md\n\xff\xfe not utf-8\n")


def _unreadable(root: Path) -> None:
    _seed(root)
    os.chmod(root / "AGENTS.md", 0o000)


def _invalid_authority_utf8(root: Path) -> None:
    _seed(root)
    policy = root / ".agents/governance/current-policy.md"
    policy.parent.mkdir(parents=True)
    policy.write_bytes(b"# Current policy\n\xff\xfe")


def _unreadable_authority(root: Path) -> None:
    _seed(root)
    policy = root / ".agents/governance/current-policy.md"
    policy.parent.mkdir(parents=True)
    policy.write_text("# Current policy\n", encoding="utf-8")
    os.chmod(policy, 0o000)


CASES = {
    "ROUTER_MISSING": Case("router", remove("AGENTS.md")),
    "ROUTER_H1": Case(
        "router", rewrite("AGENTS.md", "# AGENTS.md", "# Renamed Router")
    ),
    "ROUTER_H1_DUPLICATE": Case(
        "router",
        create("COPY.md", "# AGENTS.md\n\nA second file claiming the heading.\n"),
    ),
    "ROUTER_ROLE": Case(
        "router",
        rewrite(
            "AGENTS.md", "Common agent entrypoint for every provider.", "Another role."
        ),
    ),
    "ROUTER_ROLE_DUPLICATE": Case(
        "router", create("EXTRA.md", "# Extra\n\n> Thin Claude runtime shim.\n")
    ),
    "ROUTER_FRONTMATTER": Case(
        "router",
        rewrite(
            "AGENTS.md", "# AGENTS.md", "---\ntitle: unexpected\n---\n\n# AGENTS.md"
        ),
    ),
    "ROUTER_SYMLINK": Case("router", _symlink),
    "ROUTER_SECTIONS": Case(
        "router", rewrite("AGENTS.md", "## Start Here", "## Elsewhere")
    ),
    "ROUTER_SECTION_LINK": Case(
        "router", rewrite("AGENTS.md", "## Start Here", "## Elsewhere")
    ),
    # The Registry route is carried as a code-span path, not a link, because
    # the Documentation Protocol forbids linking into a numbered docs stage.
    "ROUTER_SECTION_PATH_ROUTE": Case(
        "router",
        rewrite(
            "AGENTS.md",
            "`docs/99.templates/registry.json`",
            "the document registry",
        ),
    ),
    "ROUTER_LINK": Case(
        "router",
        rewrite(
            "AGENTS.md",
            ".agents/governance/bootstrap.md",
            ".agents/governance/unregistered.md",
        ),
    ),
    "ROUTER_LINK_UNEXPECTED": Case(
        "router",
        rewrite(
            "AGENTS.md", "# AGENTS.md", "# AGENTS.md\n\n[extra](docs/unexpected.md)"
        ),
    ),
    "ROUTER_SIZE": Case(
        "router",
        rewrite("AGENTS.md", "# AGENTS.md", "# AGENTS.md\n" + "\nfiller\n" * 400),
    ),
    "ROUTER_SECTION_SIZE": Case(
        "router",
        rewrite("AGENTS.md", "## Start Here", "## Start Here\n" + "\nfiller\n" * 200),
    ),
    "ROUTER_ENCODING": Case("router", _invalid_utf8),
    "ROUTER_PROVIDER_SYNTAX": Case(
        "router",
        rewrite("AGENTS.md", "## Start Here", "## Start Here\n\nUse `spawn_agent`.\n"),
    ),
    "ROUTER_IMPORTS": Case(
        "router", rewrite("CLAUDE.md", "@.agents/governance/bootstrap.md", "@AGENTS.md")
    ),
    "ROUTER_UNREADABLE": Case("router", _unreadable),
    "ROUTER_AUTHORITY_ENCODING": Case("router", _invalid_authority_utf8),
    "ROUTER_AUTHORITY_UNREADABLE": Case("router", _unreadable_authority),
    "ROUTER_DUPLICATE_GOVERNANCE": Case(
        "router", create("GOVERNANCE.md", "# Governance\n")
    ),
    "ROUTER_PROVIDER_DELTA_BOUNDARY": Case(
        "router",
        rewrite(
            "CLAUDE.md",
            "remains the common policy authority",
            "is documented elsewhere",
        ),
    ),
}


class RouterDiagnosticEmissionTests(DiagnosticEmissionTestCase):
    def test_every_registered_case_emits_its_code(self) -> None:
        self.assertTrue(CASES)
        for code, case in sorted(CASES.items()):
            with self.subTest(code=code):
                self.assert_emits(code, case)


if __name__ == "__main__":
    unittest.main()
