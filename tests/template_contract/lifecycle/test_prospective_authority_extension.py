"""A sealed reviewed candidate survives later authorized additive work."""

from __future__ import annotations

import unittest
import subprocess
import tempfile
from pathlib import Path
import hashlib

from scripts.lib.spec_plan_authority import package_execution_view
from scripts.lib.authority_rebase import reviewed_authority_rebase
from scripts.lib.task_effective import effective_package
from tests.template_contract.lifecycle.test_p03_execution_authority import _commit
from tests.template_contract.lifecycle import (
    test_reviewed_authority_rebase as rebase_fixture,
)
from tests.template_contract.lifecycle.test_reviewed_authority_rebase import (
    NEW_TASK,
    OLD_TASK,
    PACKAGE,
    PLAN,
    SPEC,
    _new_task,
    _write,
)

LATER_TASK = PACKAGE / "tasks/tsk-0003-later.md"


class ProspectiveAuthorityExtensionTests(unittest.TestCase):
    def setUp(self) -> None:
        fixture = rebase_fixture.ReviewedAuthorityRebaseTests(
            "test_reviewed_original_scope_rewrite_keeps_old_task_complete"
        )
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.root = fixture.root

        fixture.rewrite_with_receipt()
        owner = self.root / NEW_TASK
        owner.write_text(
            owner.read_text(encoding="utf-8")
            .replace('status: "in-progress"', 'status: "completed"', 1)
            .replace(
                "| AC-2 | Reviewed parent rewrite. | pending |",
                "| AC-2 | Reviewed parent rewrite. | accepted |",
                1,
            ),
            encoding="utf-8",
        )
        self.reviewed_revision = _commit(self.root, "seal reviewed authority candidate")
        self.assertFalse(fixture.authority_issue())

    def add_later_work(self) -> None:
        spec = self.root / SPEC
        spec.write_text(
            spec.read_text(encoding="utf-8")
            .replace(
                "| AC-2 | Reviewed parent rewrite. | pending |",
                "| AC-2 | Reviewed parent rewrite. | pending |\n"
                "| AC-3 | Later authorized work. | pending |",
                1,
            )
            .replace(
                "## Contracts\n",
                "Prospective approved scope for WU-3 AC-3 SPEC-0001-TSK-0003; "
                "completed Task proof remains historical.\n## Contracts\n",
                1,
            ),
            encoding="utf-8",
        )
        plan = self.root / PLAN
        plan.write_text(
            plan.read_text(encoding="utf-8")
            .replace(
                "| WU-2 | AC-2 | Review rewrite | WU-1 | "
                "[Task](tasks/tsk-0002-rebase.md) | authority review |",
                "| WU-2 | AC-2 | Review rewrite | WU-1 | "
                "[Task](tasks/tsk-0002-rebase.md) | authority review |\n"
                "| WU-3 | AC-3 | Later work | WU-2 | "
                "[Task](tasks/tsk-0003-later.md) | current proof |",
                1,
            )
            .replace(
                "## Global Constraints\n",
                "Prospective approved scope for WU-3 AC-3 SPEC-0001-TSK-0003; "
                "completed Task proof remains historical.\n## Global Constraints\n",
                1,
            ),
            encoding="utf-8",
        )
        later = (
            _new_task()
            .replace("SPEC-0001-TSK-0002", "SPEC-0001-TSK-0003")
            .replace("AC-2", "AC-3")
            .replace("WU-2", "WU-3")
            .replace("Reviewed parent rewrite.", "Later authorized work.")
        )
        _write(self.root, LATER_TASK, later)
        _commit(self.root, "approve later prospective work")

    def old_authority_issue(self) -> bool:
        _complete, issues = effective_package(
            self.root, self.root / PACKAGE, promotion_valid=True, generation="6.0.0"
        )
        return any(
            "tsk-0001-original.md precedes changed Spec or Plan acceptance" in issue
            for issue in issues
        )

    def test_later_authorized_task_keeps_original_reviewed_proof(self) -> None:
        self.add_later_work()
        old = self.fixture.old_effective()
        self.assertTrue(old.complete, old.issues)
        self.assertFalse(self.old_authority_issue())
        view = package_execution_view(self.root, self.root / PACKAGE)
        self.assertEqual("in-progress", view.execution_state, view.diagnostics)

    def test_later_work_cannot_rewrite_original_acceptance_or_constraints(self) -> None:
        self.add_later_work()
        cases = (
            (SPEC, "Original behavior works.", "Different behavior works."),
            (PLAN, "| WU-1 | AC-1 | Original work |", "| WU-1 | AC-1 | Changed work |"),
            (
                SPEC,
                "The original contract remains in force.",
                "The original contract is replaced.",
            ),
            (PLAN, "Reviewed safety constraint.", "Changed safety constraint."),
        )
        for relative, old, new in cases:
            with self.subTest(path=relative, change=new):
                path = self.root / relative
                original = path.read_text(encoding="utf-8")
                self.assertIn(old, original)
                path.write_text(original.replace(old, new, 1), encoding="utf-8")
                self.assertTrue(self.old_authority_issue())
                path.write_text(original, encoding="utf-8")

    def test_later_work_without_its_task_authorization_cannot_preserve_proof(
        self,
    ) -> None:
        self.add_later_work()
        later = self.root / LATER_TASK
        original = later.read_text(encoding="utf-8")
        later.write_text(
            original.replace('initial_authorization: "SPEC-0001-TSK-0003"\n', "", 1),
            encoding="utf-8",
        )
        self.assertTrue(self.old_authority_issue())

    def test_later_work_does_not_launder_tampered_review_receipt(self) -> None:
        self.add_later_work()
        owner = self.root / NEW_TASK
        original = owner.read_text(encoding="utf-8")
        self.assertIn('"independent reviewer"', original)
        owner.write_text(
            original.replace('"independent reviewer"', '"current owner"', 1),
            encoding="utf-8",
        )
        self.assertTrue(self.old_authority_issue())

    def test_sealed_candidate_on_side_ref_cannot_authorize_later_work(self) -> None:
        self.add_later_work()
        current = {
            relative: (self.root / relative).read_bytes()
            for relative in (SPEC, PLAN, NEW_TASK, LATER_TASK)
        }
        subprocess.run(
            ["git", "branch", "side-reviewed", self.reviewed_revision],
            cwd=self.root,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "checkout", "-q", "--detach", self.fixture.baseline_revision],
            cwd=self.root,
            check=True,
            capture_output=True,
        )
        for relative, body in current.items():
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
        _commit(self.root, "later work without reviewed candidate ancestry")
        self.assertTrue(self.old_authority_issue())

    def test_shallow_later_history_cannot_supply_sealed_candidate(self) -> None:
        self.add_later_work()
        with tempfile.TemporaryDirectory() as directory:
            shallow = Path(directory) / "shallow"
            subprocess.run(
                [
                    "git",
                    "clone",
                    "-q",
                    "--depth",
                    "1",
                    f"file://{self.root}",
                    str(shallow),
                ],
                check=True,
                capture_output=True,
            )
            complete, issues = effective_package(
                shallow,
                shallow / PACKAGE,
                promotion_valid=True,
                generation="6.0.0",
            )
            self.assertFalse(complete, issues)
            self.assertFalse(
                reviewed_authority_rebase(
                    shallow,
                    shallow / SPEC,
                    shallow / OLD_TASK,
                    self.fixture.proof_revision,
                )
            )

    def two_package_later_work(self) -> tuple[Path, Path, Path]:
        fixture = rebase_fixture.ReviewedAuthorityRebaseTests(
            "test_reviewed_original_scope_rewrite_keeps_old_task_complete"
        )
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.root = fixture.root
        other = Path("docs/03.specs/0002-secondary")
        other_spec = other / "spec.md"
        other_plan = other / "plan.md"
        other_old_task = other / "tasks/tsk-0001-original.md"
        for relative, body in (
            (other_spec, rebase_fixture._original_spec()),
            (other_plan, rebase_fixture._original_plan()),
            (other_old_task, rebase_fixture._old_task()),
        ):
            _write(self.root, relative, body.replace("SPEC-0001", "SPEC-0002"))
        self.fixture.baseline_revision = _commit(
            self.root, "retain second approved package and completed task"
        )
        from scripts.lib.task_evidence import effective_task

        second_task = self.root / other_old_task
        second_state = effective_task(
            second_task.read_text(encoding="utf-8"),
            generation="6.0.0",
            root=self.root,
            path=second_task,
            revision=self.fixture.baseline_revision,
        )
        self.assertTrue(second_state.complete, second_state.issues)
        receipt = self.fixture.rewrite_with_receipt()
        marker = (
            "## Authority Rebase\n| Task | Receipt |\n| --- | --- |\n"
            "| SPEC-0001-TSK-0002 | "
            "[Review](../0001-reviewed-authority/tasks/tsk-0002-rebase.md"
            "#authorization-and-inputs) |\n"
        )
        second_spec = (self.root / other_spec).read_text(encoding="utf-8").replace(
            "Original approved scope.", "Reviewed approved scope."
        ) + marker
        second_plan = (self.root / other_plan).read_text(encoding="utf-8").replace(
            "Original implementation scope.", "Reviewed implementation scope."
        ).replace("Original safety constraint.", "Reviewed safety constraint.") + marker
        _write(self.root, other_spec, second_spec)
        _write(self.root, other_plan, second_plan)
        extra_targets = []
        for relative, identity in (
            (other_spec, "SPEC-0002"),
            (other_plan, "SPEC-0002-PLAN-0001"),
        ):
            previous = subprocess.run(
                ["git", "show", f"{self.fixture.baseline_revision}:{relative}"],
                cwd=self.root,
                check=True,
                capture_output=True,
            ).stdout
            extra_targets.append(
                {
                    "path": relative.as_posix(),
                    "artifact_id": identity,
                    "baseline_sha256": hashlib.sha256(previous).hexdigest(),
                    "candidate_sha256": hashlib.sha256(
                        (self.root / relative).read_bytes()
                    ).hexdigest(),
                }
            )
        receipt = {
            **receipt,
            "targets": [*receipt["targets"], *extra_targets],
            "scope": {
                **receipt["scope"],
                other_spec.as_posix(): ["Scope"],
                other_plan.as_posix(): ["Scope", "Global Constraints"],
            },
        }
        self.fixture.reissue(receipt)
        _commit(self.root, "seal one reviewed candidate for both packages")
        self.assertTrue(
            reviewed_authority_rebase(
                self.root,
                self.root / SPEC,
                self.root / OLD_TASK,
                self.fixture.proof_revision,
            )
        )

        spec = self.root / other_spec
        spec.write_text(
            spec.read_text(encoding="utf-8")
            .replace(
                "Reviewed approved scope.\n",
                "Reviewed approved scope.\n"
                "Prospective WU-2 AC-2 SPEC-0002-TSK-0002 applies to new work; "
                "completed Task proof remains historical.\n",
                1,
            )
            .replace(
                "| AC-1 | Original behavior works. | accepted |\n",
                "| AC-1 | Original behavior works. | accepted |\n"
                "| AC-2 | Later authorized work. | pending |\n",
                1,
            ),
            encoding="utf-8",
        )
        plan = self.root / other_plan
        plan.write_text(
            plan.read_text(encoding="utf-8")
            .replace(
                "Reviewed implementation scope.\n",
                "Reviewed implementation scope.\n"
                "Prospective WU-2 AC-2 SPEC-0002-TSK-0002 applies to new work; "
                "completed Task proof remains historical.\n",
                1,
            )
            .replace(
                "| WU-1 | AC-1 | Original work | none | "
                "[Task](tasks/tsk-0001-original.md) | Proof |\n",
                "| WU-1 | AC-1 | Original work | none | "
                "[Task](tasks/tsk-0001-original.md) | Proof |\n"
                "| WU-2 | AC-2 | Later work | WU-1 | "
                "[Task](tasks/tsk-0002-later.md) | current proof |\n",
                1,
            ),
            encoding="utf-8",
        )
        later = other / "tasks/tsk-0002-later.md"
        _write(
            self.root,
            later,
            rebase_fixture._new_task()
            .replace("SPEC-0001", "SPEC-0002")
            .replace("Reviewed parent rewrite.", "Later authorized work."),
        )
        _commit(self.root, "approve later work in second package only")
        return other_spec, other_plan, other_old_task

    def test_other_package_later_task_keeps_both_original_proofs(self) -> None:
        other_spec, other_plan, other_old_task = self.two_package_later_work()
        self.assertTrue(self.fixture.old_effective().complete)
        other_text = (self.root / other_old_task).read_text(encoding="utf-8")
        from scripts.lib.task_evidence import effective_task

        self.assertTrue(
            effective_task(
                other_text,
                generation="6.0.0",
                root=self.root,
                path=self.root / other_old_task,
            ).complete
        )
        self.assertTrue(
            reviewed_authority_rebase(
                self.root,
                self.root / SPEC,
                self.root / OLD_TASK,
                self.fixture.proof_revision,
            )
        )

        first_spec = self.root / SPEC
        original = first_spec.read_text(encoding="utf-8")
        first_spec.write_text(
            original.replace(
                "The original contract remains in force.",
                "The original contract is replaced.",
                1,
            ),
            encoding="utf-8",
        )
        self.assertFalse(
            reviewed_authority_rebase(
                self.root,
                first_spec,
                self.root / OLD_TASK,
                self.fixture.proof_revision,
            )
        )
        first_spec.write_text(original, encoding="utf-8")
        owner = self.root / NEW_TASK
        owner_text = owner.read_text(encoding="utf-8")
        owner.write_text(
            owner_text.replace('"independent reviewer"', '"current owner"', 1),
            encoding="utf-8",
        )
        self.assertFalse(
            reviewed_authority_rebase(
                self.root,
                self.root / other_spec,
                self.root / other_old_task,
                self.fixture.baseline_revision,
            )
        )


if __name__ == "__main__":
    unittest.main()
