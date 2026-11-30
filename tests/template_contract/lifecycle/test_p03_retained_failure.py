"""Retained failure proof remains part of a generation-six Task."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.template_contract.lifecycle.test_p03_execution_authority import (
    _commit,
    _package,
)


class RetainedFailureTests(unittest.TestCase):
    def test_first_completion_preserves_retained_required_failure(self) -> None:
        from scripts.lib.task_effective import effective_task

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = _package(root, "0001-example", "0001")
            task = package / "tasks/tsk-0001-work.md"
            task.parent.mkdir()
            source = (
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\n---\n'
                "## Execution Items\n| Item | Work | State | Acceptance | Evidence |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| ITEM-0001 | First | completed | AC-1 | Check A |\n"
                "| ITEM-0002 | Second | completed | AC-1 | Check A |\n"
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                "| --- | --- | --- |\n| AC-1 | Both work. | accepted |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n"
                "| --- | --- |\n| AC-1 | Check A |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n"
                "| Check A | same-tool | PASS | same input |\n"
                "| Check B | same-tool | FAIL | same input |\n"
                "| Independent review | reviewer | PASS | reviewed |\n"
            )
            task.write_text(source, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "retained failed observation")
            self.assertFalse(
                effective_task(
                    source, root=root, path=task, generation="6.0.0"
                ).complete
            )
            rewritten = source.replace(
                "| Check B | same-tool | FAIL |", "| Check B | same-tool | PASS |"
            )
            hidden = (
                source.replace("| Check B | same-tool | FAIL | same input |\n", "")
                + "## Historical notes\nCheck B failed on the original input.\n"
            )
            for candidate in (rewritten, hidden):
                with self.subTest(
                    change="rewrite" if candidate == rewritten else "hide"
                ):
                    self.assertFalse(
                        effective_task(
                            candidate, root=root, path=task, generation="6.0.0"
                        ).complete
                    )
            resolved = source.replace(
                "| AC-1 | Check A |", "| AC-1 | Check A; Check C |"
            ).replace(
                "| Check B | same-tool | FAIL | same input |",
                "| Check B | same-tool | FAIL | same input |\n"
                "| Check C | same-tool | PASS | same input |",
            ) + (
                "## Review and Completion\n"
                "| Failed Check | Resolution Check | Input/Scope |\n"
                "| --- | --- | --- |\n"
                "| Check B | Check C | AC-1: same affected input and tool mode |\n"
            )
            self.assertTrue(
                effective_task(
                    resolved, root=root, path=task, generation="6.0.0"
                ).complete,
                effective_task(
                    resolved, root=root, path=task, generation="6.0.0"
                ).issues,
            )
