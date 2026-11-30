#!/usr/bin/env python3
"""Prose states why and when; the Registry states what."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import json
import re
import unittest

from tests.template_contract.support.document_contract_support import *  # noqa: F401,F403


REQUIREMENT_AUTHORITY = "docs/01.requirements/0001-agentic-sdlc-template-governance.md"
ARROW_CHAIN = re.compile(r"`([a-z-]+(?:\s*→\s*[a-z-]+)+)`")


def _status_chains(text: str) -> list[str]:
    """Return every backtick-quoted `a → b → c` chain in one document."""

    return [match.group(1) for match in ARROW_CHAIN.finditer(text)]


class ProseContractBoundaryTests(unittest.TestCase):
    """The Documentation Protocol states this rule about itself.

    "Do not repeat registry field lists or form bodies in policy." Seven
    documents nonetheless spelled out the Spec Package transition graph that
    `sdlc:spec.transitions` owns, and nothing detected it, because no
    validation member reads a state machine out of a sentence.

    One of the seven is not a restatement. `REQ-0001-FR-0005` requires the
    lifecycle to be exactly that chain and requires a backward transition or
    shortcut to fail. Stage 01 states what the contract must be; Stage 99
    declares it; the validator enforces it. Deleting the requirement would
    remove the authority the Registry answers to, so it stays — bound to the
    Registry by a test rather than left free to drift.
    """

    @classmethod
    def setUpClass(cls) -> None:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        profile = next(
            item for item in registry["profiles"] if item["id"] == "sdlc:spec"
        )
        cls.statuses = tuple(profile["allowed_statuses"])

    def test_the_requirement_names_the_registry_lifecycle(self) -> None:
        text = (ROOT / REQUIREMENT_AUTHORITY).read_text(encoding="utf-8")
        requirement = text.split("**REQ-0001-FR-0005**:", 1)[1].split("- **REQ-", 1)[0]
        for status in self.statuses:
            with self.subTest(status=status):
                self.assertRegex(requirement, rf"\b{re.escape(status)}\b")
        self.assertRegex(
            requirement, r"Registry profiles\s+own the approved\s+transition graph"
        )

    def test_no_other_document_states_the_transition_graph(self) -> None:
        normalized = " → ".join(self.statuses)
        offenders = []
        for path in sorted((ROOT / "docs").rglob("*.md")):
            relative = path.relative_to(ROOT).as_posix()
            if relative == REQUIREMENT_AUTHORITY:
                continue
            text = path.read_text(encoding="utf-8")
            for number, line in enumerate(text.splitlines(), start=1):
                for chain in _status_chains(line):
                    if " → ".join(p.strip() for p in chain.split("→")) == normalized:
                        offenders.append(f"{relative}:{number}")
        self.assertEqual(
            [],
            offenders,
            "the Registry owns the Spec Package transition graph; these "
            "documents restate it: " + ", ".join(offenders),
        )


if __name__ == "__main__":
    unittest.main()
