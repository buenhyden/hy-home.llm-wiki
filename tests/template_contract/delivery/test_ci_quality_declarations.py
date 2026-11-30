#!/usr/bin/env python3
"""The quality workflows and the enforcement point name the same things."""

from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]

PRE_COMMIT = ROOT / ".pre-commit-config.yaml"
WORKFLOWS = ROOT / ".github/workflows"


def _hook_ids() -> frozenset[str]:
    return frozenset(
        re.findall(r"^\s+- id: ([\w.-]+)", PRE_COMMIT.read_text("utf-8"), re.M)
    )


class CiQualityDeclarationTests(unittest.TestCase):
    """Bind each workflow claim to the declaration it refers to."""

    def test_the_reader_found_declarations_to_read(self) -> None:
        """Refuse to pass on an empty read.

        The checks below quantify over a set the reader produces and hold
        vacuously when it is empty. A regex that stops matching after a
        reformat would otherwise turn this file green.
        """

        self.assertTrue(_hook_ids(), "no hook ids were read")

    def test_every_sha_pinned_action_names_the_version_it_pins(self) -> None:
        """A 40-character SHA says nothing about what version runs.

        The annotation is how a reader, a reviewer, and an upgrade decide
        whether a pin is current. The same SHA was annotated in some files and
        left bare in others, and one comment named a version the SHA does not
        belong to, so the tree disagreed with itself about what was pinned.

        Presence and shape are what this can check offline. Whether the named
        version is the one the SHA belongs to is resolved against the upstream
        repository when a pin is added or moved.
        """

        pinned = re.compile(
            r"uses:\s*(?P<action>[\w.-]+/[\w.-]+(?:/[\w./-]+)?)@(?P<sha>[a-f0-9]{40})"
            r"(?P<comment>[^\S\n]*#[^\S\n]*\S+)?"
        )
        seen = 0
        for workflow in sorted(WORKFLOWS.glob("*.y*ml")):
            for match in pinned.finditer(workflow.read_text("utf-8")):
                seen += 1
                with self.subTest(workflow=workflow.name, action=match["action"]):
                    self.assertIsNotNone(
                        match["comment"],
                        f"{match['action']} pins a SHA without naming its version",
                    )
                    self.assertRegex(match["comment"].strip(), r"^#\s*v[0-9][\w.\-]*$")
        self.assertTrue(seen, "no SHA-pinned action was read")

    def test_one_action_is_pinned_to_one_sha_across_the_tree(self) -> None:
        """The same action at two SHAs runs two versions and reads as one."""

        pinned = re.compile(
            r"uses:\s*(?P<action>[\w.-]+/[\w.-]+)(?:/[\w./-]+)?@(?P<sha>[a-f0-9]{40})"
        )
        by_action: dict[str, set[str]] = {}
        for workflow in sorted(WORKFLOWS.glob("*.y*ml")):
            for match in pinned.finditer(workflow.read_text("utf-8")):
                by_action.setdefault(match["action"], set()).add(match["sha"])
        self.assertTrue(by_action, "no SHA-pinned action was read")
        for action, shas in sorted(by_action.items()):
            with self.subTest(action=action):
                self.assertEqual(
                    1, len(shas), f"{action} is pinned to {len(shas)} SHAs"
                )


if __name__ == "__main__":
    unittest.main()
