#!/usr/bin/env python3
"""Behavior tests for the commands a governed Skill credits with a question.

A Verification row is a promise about a command: run this, and it settles that.
Reading the row proves nothing, because the row and the command are written in
different places at different times. `agent-instruction-surface` credited
`runtime.py harness-contract` with adapter-set agreement and hand-edit
detection; both were seeded here and that command passed twice, so a reader
following the row would have recorded a false observation while an adapter was
missing.

These tests seed the two states the row promises to catch and require the named
command to report them. They mutate a rendered adapter and restore it, so they
run against the working tree rather than a fixture: the claim is about this
repository's own commands, and a fixture copy would test a different one.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SKILL = ROOT / ".agents/skills/agent-instruction-surface/SKILL.md"
# A role whose adapter is generated for both providers, chosen so the seeded
# break exercises the same path an unnoticed deletion would take.
SAMPLE_ADAPTER = ROOT / ".claude/agents/qa-inspector.md"

SET_AGREEMENT_COMMAND = ("python3", "scripts/validation/runtime.py", "contracts")


def run(command: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command), cwd=ROOT, capture_output=True, text=True, check=False
    )


class AdapterSetClaimTests(unittest.TestCase):
    """The command the Skill names reports a broken adapter set."""

    def setUp(self) -> None:
        self.original = SAMPLE_ADAPTER.read_text(encoding="utf-8")

    def tearDown(self) -> None:
        SAMPLE_ADAPTER.write_text(self.original, encoding="utf-8")

    def test_the_skill_credits_this_command_with_set_agreement(self) -> None:
        """Keep the test and the Skill from drifting apart silently."""

        row = " ".join(SET_AGREEMENT_COMMAND[0:1] + SET_AGREEMENT_COMMAND[1:])
        self.assertIn(row, SKILL.read_text(encoding="utf-8"))

    def test_a_missing_adapter_is_reported(self) -> None:
        SAMPLE_ADAPTER.unlink()
        result = run(SET_AGREEMENT_COMMAND)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("qa-inspector", result.stdout + result.stderr)

    def test_a_hand_edited_adapter_is_reported(self) -> None:
        SAMPLE_ADAPTER.write_text(
            self.original + "\nHand-added line that no manifest produced.\n",
            encoding="utf-8",
        )
        result = run(SET_AGREEMENT_COMMAND)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("qa-inspector", result.stdout + result.stderr)

    def test_the_restored_tree_passes(self) -> None:
        """Guard against a command that fails whatever it is given."""

        self.assertEqual(0, run(SET_AGREEMENT_COMMAND).returncode)


class ProfileMemberCommandTests(unittest.TestCase):
    """The helper `ci-quality-check` routes to answers all three cases."""

    HELPER = (
        "python3",
        ".agents/skills/ci-quality-check/scripts/profile-member-command.py",
    )

    def test_a_member_with_a_command_prints_it(self) -> None:
        result = run(self.HELPER + ("architecture",))
        self.assertEqual(0, result.returncode)
        self.assertTrue(result.stdout.strip())
        self.assertNotIn("adapter:", result.stdout)

    def test_an_adapter_member_says_it_has_no_standalone_command(self) -> None:
        """The honest answer is the one that prevents a fabricated narrow run."""

        result = run(self.HELPER + ("shell-lint",))
        self.assertEqual(0, result.returncode)
        self.assertIn("adapter:", result.stdout)

    def test_an_unknown_member_fails_rather_than_printing_nothing(self) -> None:
        result = run(self.HELPER + ("no-such-member",))
        self.assertEqual(1, result.returncode)
        self.assertIn("unknown member", result.stderr)

    def test_the_skill_routes_to_this_helper(self) -> None:
        skill = ROOT / ".agents/skills/ci-quality-check/SKILL.md"
        self.assertIn(
            "scripts/profile-member-command.py",
            skill.read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
