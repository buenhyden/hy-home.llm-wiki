"""A reviewed generation-six parent rewrite preserves earlier completed proof."""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.lib.authority_rebase import reviewed_authority_rebase, unsafe_git_context
from scripts.lib.spec_plan_authority import package_execution_view
from scripts.lib.task_effective import effective_package
from scripts.lib.task_evidence import effective_task
from tests.template_contract.lifecycle.test_p03_execution_authority import (
    ROOT,
    _candidate_six,
    _commit,
)
from tests.template_contract.support.legacy_registry import generation_four_registry

PACKAGE = Path("docs/03.specs/0001-reviewed-authority")
SPEC = PACKAGE / "spec.md"
PLAN = PACKAGE / "plan.md"
OLD_TASK = PACKAGE / "tasks/tsk-0001-original.md"
NEW_TASK = PACKAGE / "tasks/tsk-0002-rebase.md"
AUTH_CHECK = "Current authorization review"
REVIEW_CHECK = "Independent authority review"


def _write(root: Path, relative: Path, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _original_spec() -> str:
    return (
        '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0001"\n'
        'status: "approved"\n---\n# Reviewed Authority Fixture\n'
        "## Scope\nOriginal approved scope.\n"
        "## Contracts\nThe original contract remains in force.\n"
        "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
        "| --- | --- | --- |\n| AC-1 | Original behavior works. | accepted |\n"
    )


def _original_plan() -> str:
    return (
        '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0001-PLAN-0001"\n'
        'parent_ids: ["SPEC-0001"]\nstatus: "approved"\n---\n'
        "# Reviewed Authority Plan\n## Scope\nOriginal implementation scope.\n"
        "## Global Constraints\nOriginal safety constraint.\n"
        "## Work Units\n"
        "| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| WU-1 | AC-1 | Original work | none | "
        "[Task](tasks/tsk-0001-original.md) | Proof |\n"
        "## Promotion\n| Durable contract | Target | Evidence |\n"
        "| --- | --- | --- |\n| none | fixture only | none |\n"
    )


def _old_task() -> str:
    return (
        '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
        'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n'
        "## Objective\nVerify the original scope.\n"
        "## Authorization and Inputs\nOriginal approved fixture.\n"
        "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
        "| --- | --- | --- |\n| AC-1 | Original behavior works. | accepted |\n"
        "## Acceptance Evidence\n| Acceptance | Checks |\n"
        "| --- | --- |\n| AC-1 | Proof |\n"
        "## Verification Evidence\n"
        "| Check | Command or review | Result | Evidence |\n"
        "| --- | --- | --- | --- |\n"
        "| Proof | fixture check | PASS | original source reviewed |\n"
        "| Independent review | reviewer | PASS | original scope reviewed |\n"
    )


def _new_task(receipt: dict | None = None, seal: str = "") -> str:
    fenced = (
        "```json\n"
        + json.dumps(
            {"authority_rebase": receipt}, sort_keys=True, separators=(",", ":")
        )
        + "\n```\n"
        if receipt is not None
        else ""
    )
    proof = json.dumps({"subject_sha256": seal, "actor": "current owner"})
    review = json.dumps({"subject_sha256": seal, "actor": "independent reviewer"})
    return (
        '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0002"\n'
        'parent_ids: ["SPEC-0001-PLAN-0001"]\n'
        'initial_authorization: "SPEC-0001-TSK-0002"\n'
        'status: "in-progress"\n---\n'
        "## Objective\nReview the current parent rewrite.\n"
        "## Authorization and Inputs\n"
        "Authenticated fixture prospectively authorizes WU-2 and AC-2.\n"
        + fenced
        + "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
        "| --- | --- | --- |\n| AC-2 | Reviewed parent rewrite. | pending |\n"
        "## Acceptance Evidence\n| Acceptance | Checks |\n"
        f"| --- | --- |\n| AC-2 | {AUTH_CHECK}; {REVIEW_CHECK} |\n"
        "## Verification Evidence\n"
        "| Check | Command or review | Result | Evidence |\n"
        "| --- | --- | --- | --- |\n"
        f"| {AUTH_CHECK} | actor compares actual request | PASS | {proof} |\n"
        f"| {REVIEW_CHECK} | independent review | PASS | {review} |\n"
    )


def _additive_scope() -> str:
    return (
        "Prospective WU-2 AC-2 SPEC-0001-TSK-0002 applies to current work; "
        "completed Task proof remains historical."
    )


def _seal(root: Path, receipt: dict) -> str:
    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
    material = b"P03-AUTHORITY-REBASE-V1\0" + canonical + b"\0"
    for target in sorted(receipt["targets"], key=lambda row: row["path"]):
        material += target["path"].encode() + b"\0"
        material += (root / target["path"]).read_bytes() + b"\0"
    return hashlib.sha256(material).hexdigest()


class ReviewedAuthorityRebaseTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        registry_path = Path("docs/99.templates/registry.json")
        generation_four = generation_four_registry(ROOT)
        _write(self.root, registry_path, generation_four)
        _commit(self.root, "retain generation four")
        _write(self.root, registry_path, _candidate_six(generation_four))
        _write(self.root, SPEC, _original_spec())
        _write(self.root, PLAN, _original_plan())
        _write(self.root, OLD_TASK, _old_task())
        self.proof_revision = _commit(
            self.root, "adopt generation six and complete original"
        )
        self.assertTrue(self.old_effective().complete, self.old_effective().issues)

        spec = (
            _original_spec()
            .replace(
                "Original approved scope.\n",
                "Original approved scope.\n" + _additive_scope() + "\n",
            )
            .replace(
                "| AC-1 | Original behavior works. | accepted |\n",
                "| AC-1 | Original behavior works. | accepted |\n"
                "| AC-2 | Reviewed parent rewrite. | pending |\n",
            )
        )
        plan = (
            _original_plan()
            .replace(
                "Original implementation scope.\n",
                "Original implementation scope.\n" + _additive_scope() + "\n",
            )
            .replace(
                "| WU-1 | AC-1 | Original work | none | "
                "[Task](tasks/tsk-0001-original.md) | Proof |\n",
                "| WU-1 | AC-1 | Original work | none | "
                "[Task](tasks/tsk-0001-original.md) | Proof |\n"
                "| WU-2 | AC-2 | Review rewrite | WU-1 | "
                "[Task](tasks/tsk-0002-rebase.md) | authority review |\n",
            )
        )
        _write(self.root, SPEC, spec)
        _write(self.root, PLAN, plan)
        _write(self.root, NEW_TASK, _new_task())
        self.baseline_revision = _commit(self.root, "initialize prospective task")
        self.assertTrue(self.old_effective().complete, self.old_effective().issues)

    def old_effective(self):
        return effective_task(
            (self.root / OLD_TASK).read_text(encoding="utf-8"),
            generation="6.0.0",
            root=self.root,
            path=self.root / OLD_TASK,
        )

    def rewrite_with_receipt(
        self,
        *,
        change_old_criterion: bool = False,
        change_old_work_unit: bool = False,
        plan_marker: bool = True,
    ) -> dict:
        marker = (
            "## Authority Rebase\n"
            "| Task | Receipt |\n| --- | --- |\n"
            "| SPEC-0001-TSK-0002 | "
            "[Review](tasks/tsk-0002-rebase.md#authorization-and-inputs) |\n"
        )
        spec = (self.root / SPEC).read_text(encoding="utf-8").replace(
            "Original approved scope.", "Reviewed approved scope."
        ) + marker
        if change_old_criterion:
            spec = spec.replace(
                "| AC-1 | Original behavior works. | accepted |",
                "| AC-1 | Changed behavior works. | accepted |",
            )
        plan = (
            (self.root / PLAN)
            .read_text(encoding="utf-8")
            .replace("Original implementation scope.", "Reviewed implementation scope.")
            .replace("Original safety constraint.", "Reviewed safety constraint.")
        )
        if change_old_work_unit:
            plan = plan.replace(
                "| WU-1 | AC-1 | Original work |",
                "| WU-1 | AC-1 | Changed work |",
            )
        if plan_marker:
            plan += marker
        _write(self.root, SPEC, spec)
        _write(self.root, PLAN, plan)
        targets = []
        for relative, identity in (
            (SPEC, "SPEC-0001"),
            (PLAN, "SPEC-0001-PLAN-0001"),
        ):
            source = subprocess.run(
                ["git", "show", f"{self.baseline_revision}:{relative.as_posix()}"],
                cwd=self.root,
                check=True,
                capture_output=True,
            ).stdout
            targets.append(
                {
                    "path": relative.as_posix(),
                    "artifact_id": identity,
                    "baseline_sha256": hashlib.sha256(source).hexdigest(),
                    "candidate_sha256": hashlib.sha256(
                        (self.root / relative).read_bytes()
                    ).hexdigest(),
                }
            )
        receipt = {
            "baseline_revision": self.baseline_revision,
            "targets": targets,
            "scope": {
                SPEC.as_posix(): ["Scope"],
                PLAN.as_posix(): ["Scope", "Global Constraints"],
            },
            "acceptance": "AC-2",
            "authorization_check": AUTH_CHECK,
            "independent_review_check": REVIEW_CHECK,
        }
        _write(self.root, NEW_TASK, _new_task(receipt, _seal(self.root, receipt)))
        return receipt

    def authority_issue(self) -> bool:
        _complete, issues = effective_package(
            self.root, self.root / PACKAGE, promotion_valid=True, generation="6.0.0"
        )
        return any(
            "tsk-0001-original.md precedes changed Spec or Plan acceptance" in issue
            for issue in issues
        )

    def reissue(self, receipt: dict) -> None:
        revised = {
            **receipt,
            "targets": [
                {
                    **target,
                    "candidate_sha256": hashlib.sha256(
                        (self.root / target["path"]).read_bytes()
                    ).hexdigest(),
                }
                for target in receipt["targets"]
            ],
        }
        _write(self.root, NEW_TASK, _new_task(revised, _seal(self.root, revised)))

    def test_reviewed_original_scope_rewrite_keeps_old_task_complete(self) -> None:
        self.rewrite_with_receipt()
        old = self.old_effective()
        self.assertTrue(old.complete, old.issues)
        complete, issues = effective_package(
            self.root, self.root / PACKAGE, promotion_valid=True, generation="6.0.0"
        )
        self.assertFalse(complete)
        self.assertFalse(
            any(
                "precedes changed Spec or Plan acceptance" in issue for issue in issues
            ),
            issues,
        )
        view = package_execution_view(self.root, self.root / PACKAGE)
        self.assertEqual("in-progress", view.execution_state, view.diagnostics)
        self.assertFalse(view.complete)

    def test_failed_missing_or_same_actor_review_and_stale_seal_block_rebase(
        self,
    ) -> None:
        self.rewrite_with_receipt()
        original = (self.root / NEW_TASK).read_text(encoding="utf-8")
        cases = (
            original.replace("| PASS | {", "| FAIL | {", 1),
            "\n".join(
                line
                for line in original.splitlines()
                if not line.startswith(f"| {REVIEW_CHECK} |")
            )
            + "\n",
            original.replace('"independent reviewer"', '"current owner"'),
        )
        for candidate in cases:
            with self.subTest(candidate=candidate[-150:]):
                _write(self.root, NEW_TASK, candidate)
                self.assertTrue(self.authority_issue())
        _write(self.root, NEW_TASK, original)
        (self.root / SPEC).write_text(
            (self.root / SPEC).read_text(encoding="utf-8")
            + "\nA later unreviewed change.\n",
            encoding="utf-8",
        )
        self.assertTrue(self.authority_issue())

    def test_resealed_old_acceptance_rewrite_still_blocks_old_proof(self) -> None:
        self.rewrite_with_receipt(change_old_criterion=True)
        self.assertTrue(self.authority_issue())

    def test_resealed_old_work_unit_rewrite_still_blocks_old_proof(self) -> None:
        self.rewrite_with_receipt(change_old_work_unit=True)
        self.assertTrue(self.authority_issue())

    def test_one_parent_marker_is_not_a_reviewed_pair(self) -> None:
        self.rewrite_with_receipt(plan_marker=False)
        self.assertTrue(self.authority_issue())

    def test_completed_receipt_owner_with_accepted_criterion_preserves_proof(
        self,
    ) -> None:
        self.rewrite_with_receipt()
        owner = self.root / NEW_TASK
        owner.write_text(
            owner.read_text(encoding="utf-8")
            .replace('status: "in-progress"', 'status: "completed"', 1)
            .replace(
                "| AC-2 | Reviewed parent rewrite. | pending |",
                "| AC-2 | Reviewed parent rewrite. | accepted |",
            ),
            encoding="utf-8",
        )
        self.assertTrue(
            effective_task(
                owner.read_text(encoding="utf-8"),
                generation="6.0.0",
                root=self.root,
                path=owner,
            ).complete
        )
        self.assertFalse(self.authority_issue())

    def test_prospective_plan_preservation_without_historical_word_keeps_old_proof(
        self,
    ) -> None:
        plan = self.root / PLAN
        plan.write_text(
            plan.read_text(encoding="utf-8").replace(
                "completed Task proof remains historical.",
                "No completed Task is reopened.",
                1,
            ),
            encoding="utf-8",
        )
        self.baseline_revision = _commit(
            self.root, "approve prospective scope preserving completed tasks"
        )
        self.rewrite_with_receipt()
        owner = self.root / NEW_TASK
        completed = (
            owner.read_text(encoding="utf-8")
            .replace('status: "in-progress"', 'status: "completed"', 1)
            .replace(
                "| AC-2 | Reviewed parent rewrite. | pending |",
                "| AC-2 | Reviewed parent rewrite. | accepted |",
                1,
            )
        )
        _write(self.root, NEW_TASK, completed)
        self.assertTrue(
            effective_task(
                completed, generation="6.0.0", root=self.root, path=owner
            ).complete
        )
        self.assertFalse(self.authority_issue())

    def test_prospective_plan_mention_without_preservation_rejects_old_proof(
        self,
    ) -> None:
        plan = self.root / PLAN
        plan.write_text(
            plan.read_text(encoding="utf-8").replace(
                "completed Task proof remains historical.",
                "Completed Task evidence is replaced by this new work.",
                1,
            ),
            encoding="utf-8",
        )
        self.baseline_revision = _commit(
            self.root, "record prospective scope without old proof preservation"
        )
        self.rewrite_with_receipt()
        self.assertTrue(self.authority_issue())

    def test_blocked_or_cancelled_receipt_owner_cannot_rebase(self) -> None:
        self.rewrite_with_receipt()
        owner = self.root / NEW_TASK
        original = owner.read_text(encoding="utf-8")
        for state in ("blocked", "cancelled"):
            with self.subTest(state=state):
                owner.write_text(
                    original.replace('status: "in-progress"', f'status: "{state}"', 1),
                    encoding="utf-8",
                )
                self.assertTrue(self.authority_issue())

    def test_completed_owner_with_pending_acceptance_cannot_rebase(self) -> None:
        self.rewrite_with_receipt()
        owner = self.root / NEW_TASK
        owner.write_text(
            owner.read_text(encoding="utf-8").replace(
                'status: "in-progress"', 'status: "completed"', 1
            ),
            encoding="utf-8",
        )
        own_state = effective_task(
            owner.read_text(encoding="utf-8"),
            generation="6.0.0",
            root=self.root,
            path=owner,
        )
        self.assertFalse(own_state.complete)
        self.assertTrue(self.authority_issue())

    def test_receipt_rejects_duplicate_json_key_extra_member_and_second_fence(
        self,
    ) -> None:
        self.rewrite_with_receipt()
        original = (self.root / NEW_TASK).read_text(encoding="utf-8")
        cases = (
            original.replace(
                '"baseline_revision":',
                '"baseline_revision":"' + "0" * 40 + '","baseline_revision":',
                1,
            ),
            original.replace('"acceptance":', '"unknown":"x","acceptance":', 1),
            original.replace(
                "## Acceptance Criteria\n",
                "```json\n{}\n```\n## Acceptance Criteria\n",
                1,
            ),
        )
        for candidate in cases:
            with self.subTest(candidate=candidate[:120]):
                _write(self.root, NEW_TASK, candidate)
                self.assertTrue(self.authority_issue())

    def test_resealed_marker_and_receipt_scope_tampering_still_fail(self) -> None:
        receipt = self.rewrite_with_receipt()
        original_spec = (self.root / SPEC).read_text(encoding="utf-8")
        spec = original_spec.replace(
            "| SPEC-0001-TSK-0002 |", "| SPEC-0001-TSK-0999 |", 1
        )
        _write(self.root, SPEC, spec)
        self.reissue(receipt)
        self.assertTrue(self.authority_issue())
        _write(self.root, SPEC, original_spec)
        for invalid in (
            {**receipt, "baseline_revision": "0" * 40},
            {**receipt, "scope": {SPEC.as_posix(): ["Scope"]}},
            {
                **receipt,
                "scope": {
                    **receipt["scope"],
                    SPEC.as_posix(): ["Scope", "Unregistered Section"],
                },
            },
            {**receipt, "authorization_check": REVIEW_CHECK},
        ):
            with self.subTest(invalid=invalid):
                self.reissue(invalid)
                self.assertTrue(self.authority_issue())

    def test_resealed_target_digest_or_duplicate_target_is_rejected(self) -> None:
        receipt = self.rewrite_with_receipt()
        bad_digest = {
            **receipt,
            "targets": [
                {**receipt["targets"][0], "baseline_sha256": "0" * 64},
                receipt["targets"][1],
            ],
        }
        self.reissue(bad_digest)
        self.assertTrue(self.authority_issue())
        duplicate = {**receipt, "targets": [*receipt["targets"], receipt["targets"][0]]}
        self.reissue(duplicate)
        self.assertTrue(self.authority_issue())

    def test_public_rebase_rejects_unbound_proof_and_paths(self) -> None:
        self.rewrite_with_receipt()
        spec = self.root / SPEC
        task = self.root / OLD_TASK
        self.assertFalse(reviewed_authority_rebase(self.root, spec, task, "not-an-oid"))
        self.assertFalse(
            reviewed_authority_rebase(
                self.root,
                spec,
                self.root.parent / "outside-task.md",
                self.proof_revision,
            )
        )
        foreign_task = self.root / "docs/03.specs/0002-other/tasks/tsk-0001-other.md"
        self.assertFalse(
            reviewed_authority_rebase(
                self.root, spec, foreign_task, self.proof_revision
            )
        )
        spec.unlink()
        self.assertFalse(
            reviewed_authority_rebase(self.root, spec, task, self.proof_revision)
        )

    def test_completed_owner_proof_cannot_be_rewritten_after_commit(self) -> None:
        self.rewrite_with_receipt()
        owner = self.root / NEW_TASK
        completed = (
            owner.read_text(encoding="utf-8")
            .replace('status: "in-progress"', 'status: "completed"', 1)
            .replace(
                "| AC-2 | Reviewed parent rewrite. | pending |",
                "| AC-2 | Reviewed parent rewrite. | accepted |",
                1,
            )
        )
        _write(self.root, NEW_TASK, completed)
        _commit(self.root, "complete reviewed authority owner")
        self.assertFalse(self.authority_issue())

        delivered = completed + (
            "| Delivery follow-up | reviewed local output | PASS | "
            "Additional factual evidence after the completed review. |\n"
        )
        _write(self.root, NEW_TASK, delivered)
        self.assertFalse(self.authority_issue())

        tampered = delivered.replace(
            "## Objective\nReview the current parent rewrite.",
            "## Objective\nClaim a broader parent rewrite.",
            1,
        )
        _write(self.root, NEW_TASK, tampered)
        self.assertTrue(
            effective_task(
                tampered, generation="6.0.0", root=self.root, path=owner
            ).complete
        )
        self.assertTrue(self.authority_issue())

    def test_ambient_git_redirect_is_rejected_but_pager_is_harmless(self) -> None:
        self.rewrite_with_receipt()
        subject = (
            self.root,
            self.root / SPEC,
            self.root / OLD_TASK,
            self.proof_revision,
        )
        self.assertTrue(reviewed_authority_rebase(*subject))
        with patch.dict("os.environ", {"GIT_PAGER": "cat"}):
            self.assertTrue(reviewed_authority_rebase(*subject))
        with patch.dict(
            "os.environ",
            {
                "GIT_AUTHOR_NAME": "Fixture Author",
                "GIT_AUTHOR_EMAIL": "fixture@example.test",
                "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+0000",
            },
        ):
            self.assertTrue(reviewed_authority_rebase(*subject))
        with patch.dict("os.environ", {"GIT_EDITOR": "true"}):
            self.assertIsNone(unsafe_git_context(self.root))
            self.assertTrue(reviewed_authority_rebase(*subject))
        with patch.dict(
            "os.environ",
            {"GIT_DIR": str(self.root / ".git"), "GIT_WORK_TREE": str(self.root)},
        ):
            self.assertIn("GIT_WORK_TREE", unsafe_git_context(self.root) or "")
            self.assertFalse(reviewed_authority_rebase(*subject))
            _complete, issues = effective_package(
                self.root, self.root / PACKAGE, promotion_valid=True, generation="6.0.0"
            )
            self.assertTrue(
                any("reviewed rebase not checked: GIT_WORK_TREE" in i for i in issues),
                issues,
            )

    def test_real_pre_commit_git_context_preserves_valid_review(self) -> None:
        self.rewrite_with_receipt()
        captured_path = self.root / "hook-git-context.json"
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text(
            "#!/bin/sh\npython3 - <<'PY'\n"
            "import json, os\nfrom pathlib import Path\n"
            f"Path({str(captured_path)!r}).write_text(json.dumps("
            "{k: v for k, v in os.environ.items() if k.startswith('GIT_')}))\n"
            "PY\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)
        subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=.git/hooks",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "commit",
                "--allow-empty",
                "-qm",
                "probe native hook context",
            ],
            cwd=self.root,
            check=True,
            capture_output=True,
        )
        captured = json.loads(captured_path.read_text(encoding="utf-8"))
        self.assertTrue(
            {"GIT_INDEX_FILE", "GIT_PREFIX", "GIT_EDITOR", "GIT_EXEC_PATH"}
            <= captured.keys(),
            sorted(captured),
        )
        with patch.dict("os.environ", captured):
            self.assertTrue(
                reviewed_authority_rebase(
                    self.root,
                    self.root / SPEC,
                    self.root / OLD_TASK,
                    self.proof_revision,
                ),
                sorted(captured),
            )

    def test_linked_worktree_pre_commit_git_dir_preserves_valid_review(self) -> None:
        self.rewrite_with_receipt()
        _commit(self.root, "retain reviewed parent candidate")
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        linked = Path(temporary.name) / "linked"
        subprocess.run(
            ["git", "worktree", "add", "--detach", "-q", str(linked), "HEAD"],
            cwd=self.root,
            check=True,
            capture_output=True,
        )
        self.assertTrue((linked / ".git").is_file())

        captured_path = Path(temporary.name) / "linked-hook-git-context.json"
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text(
            "#!/bin/sh\npython3 - <<'PY'\n"
            "import json, os\nfrom pathlib import Path\n"
            f"Path({str(captured_path)!r}).write_text(json.dumps("
            "{k: v for k, v in os.environ.items() if k.startswith('GIT_')}))\n"
            "PY\n",
            encoding="utf-8",
        )
        hook.chmod(0o755)
        subprocess.run(
            [
                "git",
                "-c",
                f"core.hooksPath={hook.parent}",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "commit",
                "--allow-empty",
                "-qm",
                "probe linked worktree hook context",
            ],
            cwd=linked,
            check=True,
            capture_output=True,
        )
        captured = json.loads(captured_path.read_text(encoding="utf-8"))
        self.assertIn("GIT_DIR", captured, sorted(captured))
        selected_git_dir = subprocess.run(
            ["git", "rev-parse", "--absolute-git-dir"],
            cwd=linked,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        self.assertEqual(
            Path(selected_git_dir).resolve(),
            (linked / captured["GIT_DIR"]).resolve(),
        )
        subject = (linked, linked / SPEC, linked / OLD_TASK, self.proof_revision)
        with patch.dict("os.environ", captured):
            self.assertTrue(reviewed_authority_rebase(*subject), sorted(captured))
        with patch.dict("os.environ", {**captured, "GIT_DIR": str(self.root / ".git")}):
            self.assertFalse(reviewed_authority_rebase(*subject))

    def test_nonregular_owner_and_rewritten_completed_task_are_rejected(self) -> None:
        self.rewrite_with_receipt()
        subject = (
            self.root,
            self.root / SPEC,
            self.root / OLD_TASK,
            self.proof_revision,
        )
        self.assertTrue(reviewed_authority_rebase(*subject))
        old = self.root / OLD_TASK
        old.write_text(
            old.read_text(encoding="utf-8").replace(
                "Verify the original scope.", "Claim a different completed scope.", 1
            ),
            encoding="utf-8",
        )
        self.assertFalse(reviewed_authority_rebase(*subject))
        _write(self.root, OLD_TASK, _old_task())
        owner = self.root / NEW_TASK
        owner_copy = self.root / "receipt-copy.md"
        owner_copy.write_bytes(owner.read_bytes())
        owner.unlink()
        owner.symlink_to(owner_copy)
        self.assertFalse(reviewed_authority_rebase(*subject))

    def test_shallow_history_cannot_supply_a_rebase_baseline(self) -> None:
        self.rewrite_with_receipt()
        _commit(self.root, "candidate review receipt")
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        shallow = Path(temporary.name) / "shallow"
        subprocess.run(
            ["git", "clone", "-q", "--depth", "1", self.root.as_uri(), str(shallow)],
            check=True,
            capture_output=True,
        )
        probe = subprocess.run(
            ["git", "rev-parse", "--is-shallow-repository"],
            cwd=shallow,
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual("true", probe.stdout.strip())
        self.assertFalse(
            reviewed_authority_rebase(
                shallow,
                shallow / SPEC,
                shallow / OLD_TASK,
                self.proof_revision,
            )
        )
