#!/usr/bin/env python3
"""Exercise the canonical commit schema and each maintained consumer."""

from __future__ import annotations

import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

CONFIG = ROOT / ".cz.toml"
GITMESSAGE = ROOT / ".gitmessage"
POLICY = ROOT / ".agents/governance/git-workflow.md"
PROMPT = ROOT / ".agents/prompts/commit-message.md"
SKILL = ROOT / ".agents/skills/git-flow-pr-policy/SKILL.md"
PRE_COMMIT = ROOT / ".pre-commit-config.yaml"

TYPES = {
    "feat",
    "fix",
    "docs",
    "refactor",
    "style",
    "perf",
    "test",
    "build",
    "ci",
    "chore",
    "deps",
    "revert",
    "release",
}


def _customize() -> dict[str, object]:
    with CONFIG.open("rb") as stream:
        return tomllib.load(stream)["tool"]["commitizen"]["customize"]


def _accepts(message: str) -> bool:
    return re.fullmatch(str(_customize()["schema_pattern"]), message) is not None


def _subject(length: int, fill: str = "a") -> str:
    prefix = "fix(scope): A"
    return prefix + fill * (length - len(prefix))


class CanonicalCommitSchemaTests(unittest.TestCase):
    def test_complete_first_line_accepts_long_unicode_subjects(self) -> None:
        for length in (71, 72, 73, 75, 200):
            with self.subTest(length=length):
                message = _subject(length, "한")
                self.assertEqual(length, len(message))
                self.assertTrue(_accepts(message), message)

    def test_approved_grammar_matrix(self) -> None:
        accepted = (
            "fix: A",
            "fix: add guard",
            "FIX: Add guard.",
            "docs: 설명을 보강한다",
            "fix(한글 범위): add guard",
            "feat(API v2:read): Add access",
            "feat(api)!: Break access",
            "docs: Add 설명",
            "fix: Add guard\n\nExplain why.",
            "fix: Add guard\n\nFirst paragraph.\n\nSecond paragraph.",
            "fix: Add guard\n\nRefs: #95",
            "feat!: Break access\n\nBREAKING CHANGE: Remove the old route",
            "feat: change api\r\n\r\nBREAKING-CHANGE: Remove the old route",
        )
        rejected = (
            "",
            "fix: ",
            "fix:  ",
            "fix(   ): Add guard",
            "fix(): Add guard",
            "unknown: Add guard",
            "fix: Add guard\nBody without a blank separator",
            "fix: Add guard\r\nBody without a blank separator",
            "fix: Add guard\n\n   ",
            "Merge " + "x" * 90,
        )
        for message in accepted:
            with self.subTest(message=message):
                self.assertTrue(_accepts(message), message)
        for message in rejected:
            with self.subTest(message=message):
                self.assertFalse(_accepts(message), message)

    def test_schema_keeps_the_existing_type_set(self) -> None:
        for change_type in TYPES:
            with self.subTest(change_type=change_type):
                self.assertTrue(_accepts(f"{change_type}: A"))
        self.assertFalse(_accepts("unknown: A"))


class CommitConsumerBindingTests(unittest.TestCase):
    def test_commit_hook_uses_only_canonical_schema_exceptions(self) -> None:
        source = PRE_COMMIT.read_text(encoding="utf-8")
        block = re.search(
            r"- repo: https://github\.com/commitizen-tools/commitizen\n"
            r"(?P<body>[\s\S]*?)(?=\n  - repo:|\Z)",
            source,
        )
        self.assertIsNotNone(block)
        body = block.group("body")
        self.assertIn("rev: v4.15.1", body)
        self.assertRegex(body, r"args: \[--allow-abort, --commit-msg-file\]")
        self.assertNotIn("message-length-limit", body)
        self.assertNotIn("allowed-prefixes", body)
        self.assertIn("stages: [commit-msg]", body)

    def test_narrow_local_exception_hook_runs_at_commit_message_stage(self) -> None:
        source = PRE_COMMIT.read_text(encoding="utf-8")
        self.assertRegex(
            source,
            r"- id: commit-message-exceptions\n"
            r"(?:[ \t]+[^\n]*\n)*?"
            r"[ \t]+entry: python3 scripts/validation/commit_message_exceptions\.py",
        )
        self.assertIn("stages: [commit-msg]", source)

    def test_commit_procedure_invokes_the_canonical_hook(self) -> None:
        self.assertIn(
            "pre-commit run commitizen --hook-stage commit-msg",
            SKILL.read_text(encoding="utf-8"),
        )

    def test_human_guidance_points_to_the_canonical_commit_schema(self) -> None:
        for path in (POLICY, PROMPT, GITMESSAGE):
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8")
                self.assertIn(".cz.toml", source)

    def test_every_gitmessage_example_matches_the_schema(self) -> None:
        examples = re.findall(
            r"^#\s+(?:예시 제목:|ex\))\s+(.+)$",
            GITMESSAGE.read_text(encoding="utf-8"),
            flags=re.MULTILINE,
        )
        self.assertGreaterEqual(len(examples), 1, examples)
        for example in examples:
            with self.subTest(example=example):
                self.assertTrue(_accepts(example), example)


if __name__ == "__main__":
    unittest.main()
