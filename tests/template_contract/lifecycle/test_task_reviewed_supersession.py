"""Generation-six Task completion keeps prior observations and reviews later proof."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from scripts.lib.task_effective import effective_task

TASK_RELATIVE = Path(
    "docs/03.specs/0001-reviewed-proof/tasks/tsk-0001-reviewed-proof.md"
)
ORIGINAL = "Original observation"
RESOLUTION = "Later verification"
REVIEW = "Independent scope review"


def task_source(
    result: str,
    *,
    rows: tuple[str, ...] = (),
    scope: str | None = None,
    status: str = "completed",
    original_evidence: str = "retained observed result",
    mapping: str = f"{ORIGINAL}; {RESOLUTION}; {REVIEW}",
) -> str:
    original = f"| {ORIGINAL} | `verify input` | {result} | {original_evidence} |"
    review_section = (
        "\n## Review and Completion\n"
        "| Failed Check | Resolution Check | Input/Scope |\n"
        "| --- | --- | --- |\n"
        f"| {ORIGINAL} | {RESOLUTION} | {scope} |\n"
        if scope is not None
        else ""
    )
    return (
        "---\n"
        'type: "sdlc/task"\n'
        'artifact_id: "SPEC-0001-TSK-0001"\n'
        'parent_ids: ["SPEC-0001-PLAN-0001"]\n'
        f'status: "{status}"\n'
        "---\n"
        "## Acceptance Criteria\n"
        "| ID | Criterion | Acceptance |\n"
        "| --- | --- | --- |\n"
        "| AC-1 | Exact input was checked and reviewed. | accepted |\n"
        "## Acceptance Evidence\n"
        "| Acceptance | Checks |\n"
        "| --- | --- |\n"
        f"| AC-1 | {mapping} |\n"
        "## Verification Evidence\n"
        "| Check | Command or review | Result | Evidence |\n"
        "| --- | --- | --- | --- |\n"
        + "\n".join((original, *rows))
        + "\n"
        + review_section
    )


def reviewed_scope(**overrides: str) -> str:
    return json.dumps(
        {
            "acceptance": "AC-1",
            "reason": "same affected input; distinct commands are not proof of reuse",
            "review_check": REVIEW,
            **overrides,
        },
        separators=(",", ":"),
    )


@contextmanager
def retained_task(
    result: str,
    *,
    original_evidence: str = "retained observed result",
    prior_rows: tuple[str, ...] = (),
):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        path = root / TASK_RELATIVE
        path.parent.mkdir(parents=True)
        path.write_text(
            task_source(
                result,
                rows=prior_rows,
                status="in-progress",
                mapping=ORIGINAL,
                original_evidence=original_evidence,
            ),
            encoding="utf-8",
        )
        for argv in (
            ("git", "init", "-q"),
            ("git", "config", "user.name", "Task Evidence Fixture"),
            ("git", "config", "user.email", "task-evidence@example.invalid"),
            ("git", "add", TASK_RELATIVE.as_posix()),
            ("git", "-c", "core.hooksPath=/dev/null", "commit", "-qm", "original"),
        ):
            subprocess.run(argv, cwd=root, check=True, capture_output=True)
        yield root, path


class ReviewedSupersessionTests(unittest.TestCase):
    def test_one_effective_task_reuses_its_retained_history(self) -> None:
        """Completion and reviewed proof must share one exact history input."""
        from scripts.lib import task_resolution

        with retained_task("FAIL") as (root, path):
            original = task_resolution._history_rows
            with patch.object(
                task_resolution, "_history_rows", wraps=original
            ) as history:
                task = effective_task(
                    self.candidate("FAIL"), generation="6.0.0", root=root, path=path
                )
            self.assertTrue(task.complete, task.issues)
            self.assertEqual(1, history.call_count)

    def test_invocation_history_reuse_fails_closed_when_git_state_changes(self) -> None:
        """A retained parse cannot cross a changed HEAD or shallow boundary."""
        from scripts.lib.task_resolution import invocation_history_reader

        with retained_task("FAIL") as (root, path):
            read = invocation_history_reader()
            self.assertIsNotNone(read(root, path, None))
            self.assertIsNotNone(read(root, path, None))
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "--allow-empty",
                    "-qm",
                    "new horizon",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            self.assertIsNone(read(root, path, None))

        with retained_task("FAIL") as (root, path):
            read = invocation_history_reader()
            self.assertIsNotNone(read(root, path, None))
            head = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            (root / ".git/shallow").write_text(head + "\n", encoding="ascii")
            self.assertIsNone(read(root, path, None))

    def test_invocation_history_reuse_rejects_other_root_path_and_ref(self) -> None:
        """History from one Task cannot authorize another path or unavailable ref."""
        from scripts.lib.task_resolution import invocation_history_reader

        with (
            retained_task("FAIL") as (root, path),
            retained_task("FAIL") as (other_root, other_path),
        ):
            read = invocation_history_reader()
            self.assertIsNotNone(read(root, path, None))
            self.assertIsNone(read(other_root, other_path, None))
            self.assertIsNone(read(root, root / "other-task.md", None))
            self.assertIsNone(read(root, path, "missing-ref"))

    @staticmethod
    def later_rows() -> tuple[str, str]:
        return (
            f"| {RESOLUTION} | `verify changed input` | PASS | exit 0 on the affected input |",
            f"| {REVIEW} | independent review | PASS | scope and new proof checked |",
        )

    def candidate(self, result: str, **kwargs: str) -> str:
        return task_source(
            result,
            rows=self.later_rows(),
            scope=reviewed_scope(),
            **kwargs,
        )

    def test_committed_incomplete_observation_needs_later_reviewed_pass(self) -> None:
        for result in ("FAIL", "DEFER", "NOT_RUN"):
            with self.subTest(result=result), retained_task(result) as (root, path):
                task = effective_task(
                    self.candidate(result), generation="6.0.0", root=root, path=path
                )
                self.assertTrue(task.complete, task.issues)

    def test_structured_resolution_requires_exact_prior_observation(self) -> None:
        with retained_task("DEFER") as (root, path):
            candidate = self.candidate("DEFER")
            self.assertFalse(effective_task(candidate, generation="6.0.0").complete)
            rewritten = candidate.replace(
                "retained observed result", "rewritten observation", 1
            )
            self.assertFalse(
                effective_task(
                    rewritten, generation="6.0.0", root=root, path=path
                ).complete
            )
        with retained_task("DEFER", original_evidence="different HEAD row") as (
            root,
            path,
        ):
            self.assertFalse(
                effective_task(
                    self.candidate("DEFER"), generation="6.0.0", root=root, path=path
                ).complete
            )

    def test_structured_scope_rejects_unreviewed_or_malformed_receipts(self) -> None:
        invalid_scopes = (
            "not JSON",
            "{}",
            '{"acceptance":"AC-1","reason":"x","review_check":"x","extra":"x"}',
            '{"acceptance":"AC-1","acceptance":"AC-1","reason":"x","review_check":"x"}',
            reviewed_scope(acceptance="AC-2"),
            reviewed_scope(reason=""),
            reviewed_scope(review_check=RESOLUTION),
        )
        with retained_task("DEFER") as (root, path):
            for scope in invalid_scopes:
                with self.subTest(scope=scope):
                    candidate = task_source(
                        "DEFER", rows=self.later_rows(), scope=scope
                    )
                    self.assertFalse(
                        effective_task(
                            candidate, generation="6.0.0", root=root, path=path
                        ).complete
                    )

    def test_review_and_resolution_must_be_later_mapped_passes(self) -> None:
        with retained_task("NOT_RUN") as (root, path):
            good = self.candidate("NOT_RUN")
            cases = (
                good.replace(
                    "| AC-1 | Original observation; Later verification; Independent scope review |",
                    "| AC-1 | Original observation; Independent scope review |",
                ),
                good.replace(
                    "| PASS | exit 0 on the affected input |",
                    "| DEFER | no successful rerun |",
                ),
                good.replace(
                    "| PASS | scope and new proof checked |", "| NOT_RUN | no review |"
                ),
                good.replace("scope and new proof checked", "", 1),
                good.replace("exit 0 on the affected input", "", 1),
                good.replace(self.later_rows()[0] + "\n", "", 1),
                good.replace(self.later_rows()[1] + "\n", "", 1),
            )
            for candidate in cases:
                with self.subTest(candidate=candidate[-150:]):
                    self.assertFalse(
                        effective_task(
                            candidate, generation="6.0.0", root=root, path=path
                        ).complete
                    )
            earlier_pass = good.replace(
                "| Original observation | `verify input` | NOT_RUN | retained observed result |\n"
                + self.later_rows()[0],
                self.later_rows()[0]
                + "\n| Original observation | `verify input` | NOT_RUN | retained observed result |",
            )
            self.assertFalse(
                effective_task(
                    earlier_pass, generation="6.0.0", root=root, path=path
                ).complete
            )
            earlier_review = good.replace(
                self.later_rows()[0] + "\n" + self.later_rows()[1],
                self.later_rows()[1] + "\n" + self.later_rows()[0],
            )
            self.assertFalse(
                effective_task(
                    earlier_review, generation="6.0.0", root=root, path=path
                ).complete
            )

    def test_structured_receipt_cannot_target_another_task(self) -> None:
        with retained_task("FAIL") as (root, path):
            candidate = self.candidate("FAIL").replace(
                f"| {ORIGINAL} | {RESOLUTION} |",
                f"| {ORIGINAL} | SPEC-0001-TSK-0002::{RESOLUTION} |",
            )
            self.assertFalse(
                effective_task(
                    candidate, generation="6.0.0", root=root, path=path
                ).complete
            )

    def test_claimed_acceptance_must_match_the_original_check(self) -> None:
        with retained_task("DEFER") as (root, path):
            candidate = self.candidate("DEFER")
            candidate = (
                candidate.replace(
                    "| AC-1 | Exact input was checked and reviewed. | accepted |",
                    "| AC-1 | Exact input was checked and reviewed. | accepted |\n"
                    "| AC-2 | A different input was checked. | accepted |",
                )
                .replace(
                    f"| AC-1 | {ORIGINAL}; {RESOLUTION}; {REVIEW} |",
                    f"| AC-1 | {ORIGINAL}; {RESOLUTION}; {REVIEW} |\n"
                    "| AC-2 | Different proof |",
                )
                .replace(
                    self.later_rows()[1],
                    self.later_rows()[1]
                    + "\n| Different proof | `verify another input` | PASS | exit 0 |",
                )
                .replace(reviewed_scope(), reviewed_scope(acceptance="AC-2"))
            )
            self.assertFalse(
                effective_task(
                    candidate, generation="6.0.0", root=root, path=path
                ).complete
            )

    def test_prior_pass_observation_is_not_removed_or_rewritten(self) -> None:
        prior_pass = (
            "| Earlier passing baseline | `verify baseline` | PASS | "
            "prior successful observation |"
        )
        with retained_task("FAIL", prior_rows=(prior_pass,)) as (root, path):
            original = (
                f"| {ORIGINAL} | `verify input` | FAIL | retained observed result |"
            )
            preserved = self.candidate("FAIL").replace(
                original, original + "\n" + prior_pass
            )
            self.assertTrue(
                effective_task(
                    preserved, generation="6.0.0", root=root, path=path
                ).complete
            )
            for candidate in (
                self.candidate("FAIL"),
                self.candidate("FAIL").replace(
                    self.later_rows()[1],
                    self.later_rows()[1]
                    + "\n"
                    + prior_pass.replace("prior successful", "rewritten successful"),
                ),
            ):
                with self.subTest(candidate=candidate[-120:]):
                    self.assertFalse(
                        effective_task(
                            candidate, generation="6.0.0", root=root, path=path
                        ).complete
                    )

    def test_unrelated_incomplete_scope_still_blocks_completion(self) -> None:
        unrelated = (
            "| Unrelated pending scope | `verify another input` | NOT_RUN | "
            "separate input remains pending |"
        )
        with retained_task("DEFER") as (root, path):
            candidate = self.candidate("DEFER").replace(
                self.later_rows()[1], self.later_rows()[1] + "\n" + unrelated
            )
            self.assertFalse(
                effective_task(
                    candidate, generation="6.0.0", root=root, path=path
                ).complete
            )

    def test_foreign_git_environment_cannot_supply_the_retained_row(self) -> None:
        with (
            retained_task("DEFER", original_evidence="actual local row") as (
                root,
                path,
            ),
            retained_task("DEFER") as (foreign_root, _foreign_path),
        ):
            candidate = self.candidate("DEFER")
            self.assertFalse(
                effective_task(
                    candidate, generation="6.0.0", root=root, path=path
                ).complete
            )
            with patch.dict(
                os.environ,
                {
                    "GIT_DIR": str(foreign_root / ".git"),
                    "GIT_WORK_TREE": str(foreign_root),
                },
            ):
                self.assertFalse(
                    effective_task(
                        candidate, generation="6.0.0", root=root, path=path
                    ).complete
                )

    def test_replace_object_cannot_rewrite_the_retained_row(self) -> None:
        with retained_task("DEFER", original_evidence="actual local row") as (
            root,
            path,
        ):
            candidate = self.candidate("DEFER")
            self.assertFalse(
                effective_task(
                    candidate, generation="6.0.0", root=root, path=path
                ).complete
            )

    def test_retained_order_cannot_turn_an_earlier_pass_into_a_later_one(self) -> None:
        with retained_task("DEFER") as (root, path):
            original = (
                f"| {ORIGINAL} | `verify input` | DEFER | retained observed result |"
            )
            earlier_pass = self.later_rows()[0]
            source = path.read_text(encoding="utf-8")
            self.assertEqual(1, source.count(original))
            path.write_text(
                source.replace(original, earlier_pass + "\n" + original),
                encoding="utf-8",
            )
            for command in (
                ("git", "add", TASK_RELATIVE.as_posix()),
                (
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "commit",
                    "--amend",
                    "--no-edit",
                    "-q",
                ),
            ):
                subprocess.run(command, cwd=root, check=True, capture_output=True)
            candidate = self.candidate("DEFER")
            self.assertIn(earlier_pass, candidate)
            self.assertIn(original, candidate)
            self.assertFalse(
                effective_task(
                    candidate, generation="6.0.0", root=root, path=path
                ).complete
            )

            def git(*args: str) -> str:
                return subprocess.run(
                    ("git", *args),
                    cwd=root,
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout.strip()

            original_oid = git("rev-parse", "HEAD")
            path.write_text(
                task_source("DEFER", status="in-progress", mapping=ORIGINAL),
                encoding="utf-8",
            )
            git("add", TASK_RELATIVE.as_posix())
            replacement_tree = git("write-tree")
            replacement_oid = git("commit-tree", replacement_tree, "-m", "replacement")
            git("replace", original_oid, replacement_oid)
            self.assertFalse(
                effective_task(
                    candidate, generation="6.0.0", root=root, path=path
                ).complete
            )

    def test_new_committed_observation_can_precede_older_last_row(self) -> None:
        older = (
            "| Earlier passing baseline | `verify baseline` | PASS | "
            "prior successful observation |"
        )
        new = "| Captured receipt | `capture current input` | PASS | source-bound receipt |"
        with retained_task("DEFER", prior_rows=(older,)) as (root, path):
            path.write_text(
                task_source(
                    "DEFER",
                    rows=(new, older),
                    status="in-progress",
                    mapping=ORIGINAL,
                ),
                encoding="utf-8",
            )
            for command in (
                ("git", "add", TASK_RELATIVE.as_posix()),
                (
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "commit",
                    "-qm",
                    "capture later observation",
                ),
            ):
                subprocess.run(command, cwd=root, check=True, capture_output=True)
            candidate = task_source(
                "DEFER", rows=(new, older, *self.later_rows()), scope=reviewed_scope()
            )
            completed = effective_task(
                candidate, generation="6.0.0", root=root, path=path
            )
            self.assertTrue(completed.complete, completed.issues)

    def test_prior_committed_pass_cannot_resolve_newer_inserted_failure(self) -> None:
        earlier_pass = self.later_rows()[0]
        newer_fail = (
            "| New failed input | `verify changed input` | FAIL | "
            "new input failed after the earlier pass |"
        )
        with retained_task("PASS", prior_rows=(earlier_pass,)) as (root, path):
            path.write_text(
                task_source(
                    "PASS",
                    rows=(newer_fail, earlier_pass),
                    status="in-progress",
                    mapping=ORIGINAL,
                ),
                encoding="utf-8",
            )
            for command in (
                ("git", "add", TASK_RELATIVE.as_posix()),
                (
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "commit",
                    "-qm",
                    "observe new failure",
                ),
            ):
                subprocess.run(command, cwd=root, check=True, capture_output=True)
            candidate = task_source(
                "PASS",
                rows=(newer_fail, earlier_pass, self.later_rows()[1]),
                scope=reviewed_scope(),
                mapping=(f"{ORIGINAL}; New failed input; {RESOLUTION}; {REVIEW}"),
            ).replace(
                f"| {ORIGINAL} | {RESOLUTION} |",
                f"| New failed input | {RESOLUTION} |",
            )
            completed = effective_task(
                candidate, generation="6.0.0", root=root, path=path
            )
            self.assertFalse(completed.complete)


if __name__ == "__main__":
    unittest.main()
