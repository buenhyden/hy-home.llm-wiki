"""P03 execution proof and retained Task regression tests.

These use a closed, generation-four package as a retained-history sentinel.
New authority must not silently reinterpret its original contract.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
import json
import os
import shutil
import tempfile
from pathlib import Path
from tests.template_contract.support.legacy_registry import generation_four_registry


ROOT = Path(__file__).resolve().parents[3]


def _commit(root: Path, message: str) -> str:
    subprocess.run(["git", "add", "."], cwd=root, check=True, capture_output=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.test",
            "commit",
            "-qm",
            message,
        ],
        cwd=root,
        check=True,
        capture_output=True,
    )
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


def _package(root: Path, name: str, number: str) -> Path:
    package = root / "docs/03.specs" / name
    package.mkdir(parents=True)
    (package / "spec.md").write_text(
        f'---\ntype: "sdlc/spec"\nartifact_id: "SPEC-{number}"\n'
        'status: "approved"\n---\n# Synthetic Spec\n',
        encoding="utf-8",
    )
    (package / "plan.md").write_text(
        f'---\ntype: "sdlc/plan"\nartifact_id: "SPEC-{number}-PLAN-0001"\n'
        f'parent_ids: ["SPEC-{number}"]\nstatus: "approved"\n---\n# Synthetic Plan\n',
        encoding="utf-8",
    )
    return package


def _candidate_six(baseline: str) -> str:
    registry = json.loads(baseline)
    registry["schema_version"] = "6.0.0"
    registry["lifecycle_controls"]["spec_plan_authority_adoption"] = {
        "from_schema_version": "4.0.0",
        "cutover": "first-spec-plan-authority-only-commit",
    }
    edges = {
        "draft": ["in-review", "approved", "cancelled"],
        "in-review": ["approved", "cancelled", "superseded"],
        "approved": ["in-review", "cancelled", "superseded"],
        "cancelled": [],
        "superseded": [],
    }
    for profile in registry["profiles"]:
        if profile["id"] in {"sdlc:spec", "sdlc:plan"}:
            profile["allowed_statuses"] = list(edges)
            profile["transitions"] = edges
            profile["authorized_initial_statuses"] = ["approved"]
            if "current_allowed_statuses" in profile:
                profile["current_allowed_statuses"] = ["approved"]
    return json.dumps(registry)


class ExecutionProofTests(unittest.TestCase):
    def test_view_blocks_completed_task_when_parent_reenters_review(self) -> None:
        from scripts.lib.spec_plan_authority import package_execution_view

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "generation four")
            package = _package(root, "0001-new", "0001")
            plan = package / "plan.md"
            plan.write_text(
                plan.read_text(encoding="utf-8")
                + "## Promotion\n| Durable contract | Promoted to | Where |\n"
                "| --- | --- | --- |\n| none | none | none |\n",
                encoding="utf-8",
            )
            task = package / "tasks/tsk-0001-work.md"
            task.parent.mkdir()
            task.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\n---\n'
                "## Execution Items\n| Item | Work | State | Acceptance | Evidence |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| ITEM-0001 | First | completed | AC-1 | Proof |\n"
                "| ITEM-0002 | Second | completed | AC-1 | Proof |\n"
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                "| --- | --- | --- |\n| AC-1 | Both work. | accepted |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n"
                "| --- | --- |\n| AC-1 | Proof |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n| Proof | check | PASS | exit 0 |\n"
                "| Independent review | reviewer | PASS | reviewed |\n",
                encoding="utf-8",
            )
            registry.write_text(_candidate_six(baseline), encoding="utf-8")
            approved = package_execution_view(root, package)
            self.assertEqual("6.0.0", approved.contract_generation)
            self.assertEqual(
                ("approved", "approved"), approved.parent_authority_statuses
            )
            self.assertEqual("completed", approved.execution_state)
            self.assertTrue(approved.complete, approved.diagnostics)
            completed_task = task.read_text(encoding="utf-8")
            task.write_text(
                completed_task.replace("| completed |", "| in-progress |")
                .replace("| accepted |", "| pending |")
                .replace(
                    "| Proof | check | PASS | exit 0 |",
                    "| Proof | check | NOT_RUN | pending |",
                ),
                encoding="utf-8",
            )
            incomplete = package_execution_view(root, package)
            self.assertEqual(
                "in-progress", incomplete.execution_state, incomplete.diagnostics
            )
            self.assertFalse(incomplete.complete)
            self.assertFalse(incomplete.diagnostics)
            task.write_text(completed_task, encoding="utf-8")
            promoted_plan = plan.read_text(encoding="utf-8")
            plan.write_text(promoted_plan.split("## Promotion", 1)[0], encoding="utf-8")
            missing_proof = package_execution_view(root, package)
            self.assertIsNone(missing_proof.execution_state)
            self.assertFalse(missing_proof.complete)
            self.assertTrue(
                any("Promotion" in issue for issue in missing_proof.diagnostics)
            )
            plan.write_text(promoted_plan, encoding="utf-8")
            spec = package / "spec.md"
            spec.write_text(
                spec.read_text(encoding="utf-8").replace(
                    'status: "approved"', 'status: "in-review"'
                ),
                encoding="utf-8",
            )
            review = package_execution_view(root, package)
            self.assertFalse(review.complete)
            self.assertIsNone(review.execution_state)
            self.assertTrue(any("approved" in issue for issue in review.diagnostics))
            task.write_text(
                completed_task.replace("| completed |", "| blocked |")
                .replace("| accepted |", "| pending |")
                .replace(
                    "| Proof | check | PASS | exit 0 |",
                    "| Proof | check | NOT_RUN | pending |",
                ),
                encoding="utf-8",
            )
            blocked = package_execution_view(root, package)
            self.assertEqual("blocked", blocked.execution_state, blocked.diagnostics)
            self.assertFalse(blocked.complete)
            task.write_text(completed_task, encoding="utf-8")
            spec.write_text(
                spec.read_text(encoding="utf-8").replace(
                    'status: "in-review"', 'status: "approved"'
                ),
                encoding="utf-8",
            )
            cancellation = json.dumps(
                {
                    "reason": "Cancelled scope",
                    "authorization_ref": "synthetic authorized disposition",
                    "criteria_disposition": "ITEM-0001 AC-1; ITEM-0002 AC-1",
                }
            )
            task.write_text(
                task.read_text(encoding="utf-8")
                .replace(
                    'parent_ids: ["SPEC-0001-PLAN-0001"]',
                    f'parent_ids: ["SPEC-0001-PLAN-0001"]\ncancellation: {cancellation}',
                )
                .replace("| completed |", "| cancelled |"),
                encoding="utf-8",
            )
            cancelled = package_execution_view(root, package)
            self.assertEqual(
                "cancelled", cancelled.execution_state, cancelled.diagnostics
            )
            self.assertFalse(cancelled.complete)
            task.unlink()
            empty = package_execution_view(root, package)
            self.assertEqual("not-started", empty.execution_state)
            self.assertFalse(empty.complete)
            self.assertFalse(empty.diagnostics)

    def test_missing_plan_is_unavailable_but_empty_approved_package_is_incomplete(
        self,
    ) -> None:
        from scripts.lib.spec_plan_authority import package_execution_view

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "generation four")
            package = _package(root, "0001-new", "0001")
            registry.write_text(_candidate_six(baseline), encoding="utf-8")
            empty = package_execution_view(root, package)
            self.assertEqual("not-started", empty.execution_state, empty.diagnostics)
            self.assertFalse(empty.complete)
            spec = package / "spec.md"
            approved_source = spec.read_text(encoding="utf-8")
            for invalid_status in ("completed", "unrecognized"):
                with self.subTest(status=invalid_status):
                    spec.write_text(
                        approved_source.replace(
                            'status: "approved"', f'status: "{invalid_status}"'
                        ),
                        encoding="utf-8",
                    )
                    invalid = package_execution_view(root, package)
                    self.assertIsNone(invalid.execution_state)
                    self.assertFalse(invalid.complete)
                    self.assertTrue(invalid.diagnostics)
            spec.write_text(approved_source, encoding="utf-8")
            (package / "plan.md").unlink()
            unavailable = package_execution_view(root, package)
            self.assertIsNone(unavailable.execution_state)
            self.assertFalse(unavailable.complete)
            self.assertTrue(unavailable.diagnostics)
            query = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/validation/documents.py"),
                    "execution",
                    "--spec",
                    "docs/03.specs/0001-new/spec.md",
                    "--format",
                    "json",
                ],
                cwd=ROOT,
                env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(root)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(1, query.returncode, query.stdout + query.stderr)
            payload = json.loads(query.stdout)
            self.assertIsNone(payload["execution_state"])
            self.assertFalse(payload["complete"])

    def test_ready_task_retains_prior_execution_start_in_package_view(self) -> None:
        from scripts.lib.spec_plan_authority import package_execution_view

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "generation four")
            package = _package(root, "0001-new", "0001")
            registry.write_text(_candidate_six(baseline), encoding="utf-8")
            task = package / "tasks/tsk-0001-work.md"
            task.parent.mkdir()
            source = (
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\n---\n'
                "## Execution Items\n| Item | Work | State | Acceptance | Evidence |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| ITEM-0001 | Work | in-progress | AC-1 | Check A |\n"
                "| ITEM-0002 | Verify | ready | AC-1 | Check A |\n"
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                "| --- | --- | --- |\n| AC-1 | Outcome. | pending |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n"
                "| --- | --- |\n| AC-1 | Check A |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n| Check A | check | NOT_RUN | pending |\n"
            )
            task.write_text(
                source.replace("| in-progress |", "| ready |"), encoding="utf-8"
            )
            before_revision = _commit(root, "Task ready before execution")
            task.write_text(source, encoding="utf-8")
            _commit(root, "retained execution started")
            active = package_execution_view(root, package)
            self.assertEqual("in-progress", active.execution_state, active.diagnostics)
            task.write_text(
                source.replace("| in-progress |", "| ready |"), encoding="utf-8"
            )
            resumed = package_execution_view(root, package)
            self.assertEqual(
                "in-progress", resumed.execution_state, resumed.diagnostics
            )
            self.assertFalse(resumed.complete)
            after_revision = _commit(root, "Task ready after execution")
            before = package_execution_view(root, package, revision=before_revision)
            self.assertEqual("not-started", before.execution_state, before.diagnostics)
            after = package_execution_view(root, package, revision=after_revision)
            self.assertEqual("in-progress", after.execution_state, after.diagnostics)

    def test_cross_task_resolution_needs_retained_later_observation(self) -> None:
        from scripts.lib.task_effective import effective_task

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = _package(root, "0001-example", "0001")
            tasks = package / "tasks"
            tasks.mkdir()
            failed = tasks / "tsk-0001-failed.md"
            failed.write_text(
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
                "## Review and Completion\n"
                "| Failed Check | Resolution Check | Input/Scope |\n"
                "| --- | --- | --- |\n"
                "| Check B | SPEC-0001-TSK-0002::Proof | AC-1: same affected input and tool mode |\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "failed first observation")
            later = tasks / "tsk-0002-proof.md"
            later.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0002"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n'
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                "| --- | --- | --- |\n| AC-1 | Both work. | accepted |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n"
                "| --- | --- |\n| AC-1 | Proof |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n"
                "| Proof | same-tool | PASS | same input |\n"
                "| Independent review | reviewer | PASS | reviewed |\n",
                encoding="utf-8",
            )
            source = failed.read_text(encoding="utf-8")
            unretained = effective_task(
                source, root=root, path=failed, generation="6.0.0"
            )
            self.assertFalse(unretained.complete)
            _commit(root, "later proof observation")
            retained = effective_task(
                source, root=root, path=failed, generation="6.0.0"
            )
            self.assertTrue(retained.complete, retained.issues)
            foreign = later.read_text(encoding="utf-8").replace("AC-1", "AC-99")
            later.write_text(foreign, encoding="utf-8")
            mismatch = effective_task(
                source, root=root, path=failed, generation="6.0.0"
            )
            self.assertFalse(mismatch.complete, mismatch.issues)
            later.write_text(
                foreign.replace("AC-99", "AC-1").replace("Both work.", "Other scope."),
                encoding="utf-8",
            )
            changed_meaning = effective_task(
                source, root=root, path=failed, generation="6.0.0"
            )
            self.assertFalse(changed_meaning.complete, changed_meaning.issues)

    def test_completed_proof_invalidates_on_ac_rename_or_check_remap(self) -> None:
        from scripts.lib.task_effective import _task_input_changed_since_proof

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = _package(root, "0001-example", "0001")
            task = package / "tasks/tsk-0001-proof.md"
            task.parent.mkdir()
            task.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n'
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                "| --- | --- | --- |\n| AC-1 | Keep the result. | accepted |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n"
                "| --- | --- |\n| AC-1 | Proof |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n"
                "| Proof | check | PASS | input A |\n"
                "| Other | check | PASS | input A |\n"
                "| Independent review | reviewer | PASS | reviewed |\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "accepted proof")
            source = task.read_text(encoding="utf-8")
            self.assertFalse(
                _task_input_changed_since_proof(root, task, source, generation="6.0.0")
            )
            renamed = source.replace("AC-1", "AC-2")
            self.assertTrue(
                _task_input_changed_since_proof(root, task, renamed, generation="6.0.0")
            )
            remapped = source.replace("| AC-1 | Proof |", "| AC-1 | Other |")
            self.assertTrue(
                _task_input_changed_since_proof(
                    root, task, remapped, generation="6.0.0"
                )
            )
            self.assertFalse(
                _task_input_changed_since_proof(root, task, renamed, generation="4.0.0")
            )
            self.assertFalse(
                _task_input_changed_since_proof(
                    root, task, remapped, generation="4.0.0"
                )
            )

    def test_generation_six_state_location_and_acceptance_are_separate(self) -> None:
        from scripts.lib.task_effective import effective_task

        def task(status: str | None, acceptance: str, result: str, items=()) -> str:
            header = f'status: "{status}"\n' if status else ""
            rows = "".join(
                f"| ITEM-{index:04d} | Work | {state} | AC-1 | C |\n"
                for index, state in enumerate(items, 1)
            )
            item_section = (
                "## Execution Items\n\n| Item | Work | State | Acceptance | Evidence |\n"
                f"| --- | --- | --- | --- | --- |\n{rows}\n"
                if items
                else ""
            )
            return (
                f'---\ntitle: "T"\ntype: "sdlc/task"\n{header}'
                'artifact_id: "SPEC-0999-TSK-0001"\n'
                'parent_ids: ["SPEC-0999-PLAN-0001"]\n---\n# T\n\n'
                f"{item_section}## Acceptance Criteria\n\n"
                "| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
                f"| AC-1 | Criterion | {acceptance} |\n\n"
                "## Acceptance Evidence\n\n| Acceptance | Checks |\n| --- | --- |\n"
                "| AC-1 | C |\n\n## Verification Evidence\n\n"
                "| Check | Command or review | Result | Evidence |\n"
                f"| --- | --- | --- | --- |\n| C | command | {result} | output |\n\n"
                "## Review and Completion\n\nReviewed.\n"
            )

        # (task text, state, valid, complete, expected issue fragment)
        cases = {
            "unexecuted": (
                task("ready", "pending", "NOT_RUN"),
                "ready",
                True,
                False,
                None,
            ),
            "pass but pending acceptance": (
                task("completed", "pending", "PASS"),
                "completed",
                True,
                False,
                "is not accepted",
            ),
            "accepted but required failure": (
                task("completed", "accepted", "FAIL"),
                "completed",
                True,
                False,
                "is unresolved",
            ),
            "accepted and passed": (
                task("completed", "accepted", "PASS"),
                "completed",
                True,
                True,
                None,
            ),
            "blocked item dominates": (
                task(None, "pending", "NOT_RUN", ("blocked", "in-progress")),
                "blocked",
                True,
                False,
                None,
            ),
            "items forbid frontmatter status": (
                task("in-progress", "pending", "NOT_RUN", ("in-progress", "ready")),
                "unavailable",
                False,
                False,
                "forbid frontmatter status",
            ),
            "one item is not item mode": (
                task(None, "pending", "NOT_RUN", ("in-progress",)),
                "unavailable",
                False,
                False,
                "at least two complete rows",
            ),
        }
        for label, (text, state, valid, complete, issue) in cases.items():
            with self.subTest(label=label):
                result = effective_task(text, generation="6.0.0")
                self.assertEqual(
                    (state, valid, complete),
                    (result.state, result.valid, result.complete),
                    result.issues,
                )
                if issue is not None:
                    self.assertTrue(
                        any(issue in found for found in result.issues), result.issues
                    )
