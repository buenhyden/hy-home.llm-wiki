"""A status may only move along an edge its own profile declares.

`registry_validation.py` already confirms that a profile's `transitions`
graph is well formed. Nothing compared a document's status against the status
it declared before the change, so SPEC-0109 moved six documents from `draft`
to `completed` in one commit -- an edge neither `sdlc:spec` nor `sdlc:task`
declares -- and every check passed. These tests hold that comparison open.

The negative cases are the seeds `transition_support` also feeds to the
diagnostic emission suite, so the contracts asserted here and the codes proven
to still fire there cannot drift apart. What is added here is the other half:
the movements and the changes that must keep passing, because a check that
rejects everything closes the gap no better than one that rejects nothing.
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from dataclasses import replace
from datetime import date
from pathlib import Path

from scripts.lib.document_lifecycle import (
    LifecycleDocument,
    validate_lifecycle_snapshot,
)
from scripts.lib.lifecycle_transitions import (
    _Declared,
    _evaluate_movement,
    _evaluate_new_document,
    _read_declared,
    changed_transition_diagnostics,
    has_comparable_history,
)
from scripts.lib.registry_parsing import _parse_registry_text
from tests.template_contract.support.transition_support import (
    SPEC_PROFILE,
    TASK_PROFILE,
    archivable_package,
    archive_destination,
    first_task,
    fixture,
    initial_statuses,
    movable_spec,
    profile,
    relocate,
    replace_status,
    replace_type,
    reported_codes,
    restore,
    seed_undeclared_movement,
    seed_undeclared_start,
    seed_unresolvable_path,
    rooted_transfer_codes,
    undeclared_statuses,
)
from tests.template_contract.support.workspace_support import (
    validation_profile_members,
)

# A Skill declares its status inside the native `metadata` string map.
SKILL_STATUS_LINE = re.compile(r'^  status: "([^"]+)"$', re.MULTILINE)


class RetiredAdmissionTests(unittest.TestCase):
    def registry(self):
        data = json.loads(
            (
                _Path(__file__).resolve().parents[3] / "docs/99.templates/registry.json"
            ).read_text()
        )
        registry, errors = _parse_registry_text(
            json.dumps(data), source_path="docs/99.templates/registry.json"
        )
        self.assertIsNotNone(registry, errors)
        return registry

    def test_schema_three_cutover_no_longer_admits_draft_to_active(self):
        registry = self.registry()
        selected = profile(registry, "governance:readme-repository-surface")
        historical = subprocess.CompletedProcess(
            [], 0, stdout='{"schema_version":"3.0.0"}'
        )
        with patch(
            "scripts.lib.lifecycle_transitions._run_git", return_value=historical
        ):
            finding = _evaluate_movement(
                registry,
                Path("/tmp"),
                selected,
                "_workspace/README.md",
                "draft",
                "active",
            )
        self.assertIsNotNone(finding)

    def test_completed_profile_migration_cannot_replay_as_current_type_change(self):
        from tests.template_contract.support.profile_migration_support import (
            retained_migration_row,
        )

        source_revision = retained_migration_row()["source_revision"]
        path = ".github/repository-surface.md"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in ("docs/99.templates/registry.json", path):
                source = subprocess.check_output(
                    ["git", "show", f"{source_revision}:{relative}"],
                    cwd=_Path(__file__).resolve().parents[3],
                )
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(source)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.test",
                    "commit",
                    "-qm",
                    "before completed profile migration",
                ],
                cwd=root,
                check=True,
            )
            repository = _Path(__file__).resolve().parents[3]
            (root / "docs/99.templates/registry.json").write_bytes(
                (repository / "docs/99.templates/registry.json").read_bytes()
            )
            (root / path).write_bytes((repository / path).read_bytes())
            findings = changed_transition_diagnostics(self.registry(), root)
        self.assertTrue(
            any(
                item.path == path and item.code == "LIFECYCLE_TRANSITION_UNRESOLVED"
                for item in findings
            ),
            findings,
        )


class TransitionCheckTests(unittest.TestCase):
    """Run every case against a fixture repository that owns a real `HEAD`."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.root, cls.registry = fixture()

    def setUp(self) -> None:
        self._created: list[Path] = []

    def tearDown(self) -> None:
        restore(self.root, self._created)

    def codes(self) -> list[str]:
        return [
            item.code
            for item in changed_transition_diagnostics(self.registry, self.root)
        ]

    def test_generation_three_skill_reads_its_actual_prefixed_status(self) -> None:
        historical = (
            _Path(__file__).resolve().parents[1]
            / "fixtures/document-contracts/registry-v3.json"
        )
        old, errors = _parse_registry_text(
            historical.read_text(encoding="utf-8"),
            source_path="docs/99.templates/registry.json",
            historical=True,
        )
        self.assertIsNotNone(old, errors)
        skill = (
            '---\nname: "agent-eval"\ndescription: "Existing native Skill."\nmetadata:\n'
            '  governance.title: "Agent Eval"\n  governance.version: "1.1.1"\n'
            '  governance.type: "governance/skill"\n  governance.status: "active"\n'
            '  governance.owner: "Agent Evaluator"\n  governance.updated: "2026-09-29"\n'
            "---\n# Agent Eval\n"
        )
        declared = _read_declared(old, ".agents/skills/agent-eval/SKILL.md", skill)
        self.assertIsInstance(declared, _Declared, declared)
        self.assertEqual("active", declared.status)
        invalid = skill.replace(
            'governance.status: "active"', 'governance.unexpected: "active"'
        )
        self.assertNotIsInstance(
            _read_declared(old, ".agents/skills/agent-eval/SKILL.md", invalid),
            _Declared,
        )

    def test_retired_generation_three_readme_cutover_does_not_admit_transition(
        self,
    ) -> None:
        cutover = {
            "schema_version": "3.0.0",
            "cutover": "first-common-document-contract-commit",
            "transitions": (
                {
                    "path": "_workspace/README.md",
                    "profile_id": "governance:readme-repository-surface",
                    "from": "draft",
                    "to": "active",
                },
                {
                    "path": "docs/90.references/audits/README.md",
                    "profile_id": "reference:readme-package",
                    "from": "draft",
                    "to": "active",
                },
            ),
        }
        registry = replace(
            self.registry,
            lifecycle_controls=replace(
                self.registry.lifecycle_controls,
                document_contract_cutover=cutover,
            ),
        )
        historical = (
            _Path(__file__).resolve().parents[1]
            / "fixtures/document-contracts/registry-v3.json"
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "docs/99.templates/registry.json"
            target.parent.mkdir(parents=True)
            target.write_bytes(historical.read_bytes())
            subprocess.run(
                ["git", "init", "-q"], cwd=root, check=True, capture_output=True
            )
            subprocess.run(
                ["git", "add", "."], cwd=root, check=True, capture_output=True
            )
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.test",
                    "commit",
                    "-qm",
                    "Registry 3",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            for path, profile_id in (
                ("_workspace/README.md", "governance:readme-repository-surface"),
                ("docs/90.references/audits/README.md", "reference:readme-package"),
            ):
                selected = profile(registry, profile_id)
                self.assertIsNotNone(
                    _evaluate_movement(
                        registry, root, selected, path, "draft", "active"
                    )
                )
                self.assertIsNotNone(
                    _evaluate_movement(
                        registry, root, selected, path, "draft", "invented"
                    )
                )
            selected = profile(registry, "governance:readme-repository-surface")
            self.assertIsNotNone(
                _evaluate_movement(
                    registry, root, selected, "tests/README.md", "draft", "active"
                )
            )
            target.write_bytes(
                (self.root / "docs/99.templates/registry.json").read_bytes()
            )
            subprocess.run(
                ["git", "add", "."], cwd=root, check=True, capture_output=True
            )
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.test",
                    "commit",
                    "-qm",
                    "Registry 4",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            self.assertIsNotNone(
                _evaluate_movement(
                    registry, root, selected, "_workspace/README.md", "draft", "active"
                )
            )

    def test_retired_generation_two_alias_does_not_admit_transition(self) -> None:
        selected = profile(self.registry, SPEC_PROFILE)
        historical = subprocess.CompletedProcess(
            [], 0, stdout='{"schema_version":"2.0.0"}'
        )
        with patch(
            "scripts.lib.lifecycle_transitions._run_git", return_value=historical
        ):
            finding = _evaluate_movement(
                self.registry,
                self.root,
                selected,
                "docs/03.specs/0001-seeded/spec.md",
                "review",
                "approved",
            )
        self.assertIsNotNone(finding)

    def test_blocked_initial_status_requires_actual_scoped_task_receipt(self) -> None:
        selected = profile(self.registry, SPEC_PROFILE)
        source = first_task(self.registry, self.root)
        source_text = source.read_text(encoding="utf-8")
        match = re.search(r'^artifact_id: "([^"]+)"$', source_text, re.MULTILINE)
        self.assertIsNotNone(match)
        task_id = match.group(1)
        artifact = "SPEC-0097"
        path = "docs/03.specs/0097-seeded/spec.md"

        def finding(owner: str) -> object:
            return _evaluate_new_document(
                self.registry,
                selected,
                path,
                "blocked",
                root=self.root,
                artifact_id=artifact,
                initial_authorization=owner,
            )

        self.assertIsNotNone(finding(task_id))
        row = (
            "\n## Lifecycle Authorizations\n\n"
            "| Artifact | Path | Approving instruction | Authority | Evidence |\n"
            "| --- | --- | --- | --- | --- |\n"
            f"| {artifact} | draft -> approved -> blocked | Reviewed instruction | "
            ".agents/governance/approval-boundaries.md | "
            f"{source.relative_to(self.root).as_posix()} |\n"
        )
        try:
            source.write_text(source_text + row, encoding="utf-8")
            self.assertIsNone(finding(task_id))
            self.assertIsNotNone(finding("SPEC-0097-TSK-9999"))
            source.write_text(
                source_text + row.replace(artifact, "SPEC-0098"), encoding="utf-8"
            )
            self.assertIsNotNone(finding(task_id))
        finally:
            source.write_text(source_text, encoding="utf-8")

    def test_terminal_item_task_cannot_reopen_by_issuing_draft_item(self) -> None:
        from scripts.lib.task_effective import effective_task

        source_root, registry = fixture()
        self.addCleanup(self._item_fixture_cleanup)
        root = self._item_fixture_root(source_root)
        task = root / "docs/03.specs/0001-seeded-completed/tasks/tsk-0001-seeded.md"
        baseline = task.read_text(encoding="utf-8")
        baseline = baseline.replace('status: "completed"\n', "", 1).replace(
            "## Acceptance Criteria",
            "## Execution Items\n| Item | Work | State | Acceptance | Evidence |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| ITEM-0001 | One | completed | AC-1 | Seeded check |\n"
            "| ITEM-0002 | Two | completed | AC-1 | Seeded check |\n\n"
            "## Acceptance Criteria",
            1,
        )
        task.write_text(baseline, encoding="utf-8")
        subprocess.run(
            ["git", "add", task.relative_to(root).as_posix()],
            cwd=root,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "commit",
                "-qm",
                "fixture item mode",
            ],
            cwd=root,
            check=True,
            capture_output=True,
        )
        task.write_text(
            baseline.replace(
                "| ITEM-0002 | Two | completed | AC-1 | Seeded check |",
                "| ITEM-0002 | Two | completed | AC-1 | Seeded check |\n"
                "| ITEM-0003 | New | draft | AC-1 | Seeded check |",
            ),
            encoding="utf-8",
        )
        self.assertTrue(
            effective_task(task.read_text()).valid,
            effective_task(task.read_text()).issues,
        )
        findings = changed_transition_diagnostics(registry, root)
        self.assertTrue(
            any(
                item.code == "LIFECYCLE_TRANSITION_UNRESOLVED"
                and "terminal Task" in item.message
                for item in findings
            ),
            findings,
        )

    def test_item_edge_can_lower_derived_summary_without_rejecting_valid_work(
        self,
    ) -> None:
        source_root, registry = fixture()
        self.addCleanup(self._item_fixture_cleanup)
        root = self._item_fixture_root(source_root)
        task = root / "docs/03.specs/0001-seeded-completed/tasks/tsk-0001-seeded.md"
        baseline = task.read_text(encoding="utf-8").replace(
            'status: "completed"\n', "", 1
        )
        baseline = baseline.replace(
            "## Acceptance Criteria",
            "## Execution Items\n| Item | Work | State | Acceptance | Evidence |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| ITEM-0001 | One | in-progress | AC-1 | Seeded check |\n"
            "| ITEM-0002 | Two | draft | AC-1 | Seeded check |\n\n"
            "## Acceptance Criteria",
            1,
        )
        task.write_text(baseline, encoding="utf-8")
        subprocess.run(
            ["git", "add", task.relative_to(root).as_posix()],
            cwd=root,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "commit",
                "-qm",
                "fixture item mode",
            ],
            cwd=root,
            check=True,
            capture_output=True,
        )
        task.write_text(
            baseline.replace(
                "| ITEM-0001 | One | in-progress |", "| ITEM-0001 | One | completed |"
            ),
            encoding="utf-8",
        )
        self.assertEqual([], changed_transition_diagnostics(registry, root))
        task.write_text(
            baseline.replace(
                "| ITEM-0002 | Two | draft |", "| ITEM-0002 | Two | completed |"
            ),
            encoding="utf-8",
        )
        self.assertTrue(
            any(
                item.code == "LIFECYCLE_TRANSITION_UNRESOLVED"
                for item in changed_transition_diagnostics(registry, root)
            )
        )

    def _item_fixture_root(self, source: Path) -> Path:
        self._item_fixture_directory = tempfile.TemporaryDirectory()
        root = Path(self._item_fixture_directory.name) / "workspace"
        shutil.copytree(source, root, symlinks=True)
        return root

    def _item_fixture_cleanup(self) -> None:
        self._item_fixture_directory.cleanup()

    def test_cancelled_task_keeps_acceptance_assigned(self) -> None:
        code = "LIFECYCLE_TASK_CANCELLATION_UNRESOLVED"
        self.assertNotIn(code, rooted_transfer_codes(self.registry, "AC-01"))
        self.assertIn(
            code, rooted_transfer_codes(self.registry, "AC-01", omit_target=True)
        )
        self.assertIn(
            "LIFECYCLE_CONDITIONAL_EVIDENCE_MISSING",
            rooted_transfer_codes(self.registry, "AC-01", omit_receipt=True),
        )
        self.assertIn(
            code,
            rooted_transfer_codes(self.registry, "AC-01", target_criterion="AC-010"),
        )
        self.assertNotIn(
            code, rooted_transfer_codes(self.registry, "AC-01", target_spec="0002")
        )
        self.assertIn(
            code,
            rooted_transfer_codes(
                self.registry,
                "AC-01",
                target_spec="0002",
                duplicate_target_package=True,
            ),
        )

    def test_cancelled_task_requires_exact_long_acceptance_successor(self) -> None:
        code = "LIFECYCLE_TASK_CANCELLATION_UNRESOLVED"
        self.assertIn(
            code,
            rooted_transfer_codes(
                self.registry,
                "AC-0001-001",
                target_criterion="AC-0001-002",
            ),
        )
        self.assertNotIn(code, rooted_transfer_codes(self.registry, "AC-0001-001"))

    def test_cancellation_transfer_ownership_does_not_complete_unproven_target(
        self,
    ) -> None:
        codes, allocated, complete, summary = rooted_transfer_codes(
            self.registry,
            "AC-01",
            target_spec="0002",
            target_status="ready",
            return_completion=True,
        )
        self.assertNotIn("LIFECYCLE_TASK_CANCELLATION_UNRESOLVED", codes)
        self.assertTrue(allocated)
        self.assertFalse(complete)
        self.assertEqual("cancelled", summary)
        codes, allocated, complete, summary = rooted_transfer_codes(
            self.registry,
            "AC-01",
            target_spec="0002",
            target_plan_status="draft",
            return_completion=True,
        )
        self.assertIn("LIFECYCLE_TASK_CANCELLATION_UNRESOLVED", codes)
        self.assertFalse(allocated)
        self.assertFalse(complete)
        self.assertIsNone(summary)
        _, allocated, complete, summary = rooted_transfer_codes(
            self.registry,
            "AC-01",
            target_spec="0002",
            invalidate_proof=True,
            return_completion=True,
        )
        self.assertTrue(allocated)
        self.assertFalse(complete)
        self.assertEqual("cancelled", summary)

    def test_completed_package_requires_completed_plan_and_finished_tasks(self) -> None:
        package = "docs/03.specs/0001-seeded-completed"

        def member(name: str, profile_id: str, status: str) -> LifecycleDocument:
            return LifecycleDocument(
                path=f"{package}/{name}",
                profile_id=profile_id,
                status=status,
                owner="QA Inspector",
                last_updated=date(2026, 9, 28),
                related_paths=(),
                h2_sections=(),
            )

        spec = member("spec.md", SPEC_PROFILE, "completed")
        plan = member("plan.md", "sdlc:plan", "completed")
        task = member("tasks/tsk-0001-seeded.md", TASK_PROFILE, "completed")

        def codes_for(*members: LifecycleDocument) -> set[str]:
            return {
                item.code
                for item in validate_lifecycle_snapshot(
                    self.registry, members, as_of=date(2026, 9, 28)
                )
            }

        self.assertNotIn("LIFECYCLE_PACKAGE_INCOHERENT", codes_for(spec, plan, task))
        self.assertIn("LIFECYCLE_PACKAGE_INCOHERENT", codes_for(spec, task))
        self.assertIn(
            "LIFECYCLE_PACKAGE_INCOHERENT",
            codes_for(spec, plan, replace(task, status="in-progress")),
        )

    def test_slug_rename_does_not_hide_an_issued_task_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "workspace"
            subprocess.run(
                ["git", "clone", "-q", "--no-hardlinks", str(self.root), str(root)],
                check=True,
            )
            old = root / "docs/03.specs/0001-seeded-completed"
            first = old / "tasks/tsk-0001-seeded.md"
            second = old / "tasks/tsk-0002-seeded.md"
            second.write_text(
                first.read_text(encoding="utf-8").replace(
                    "SPEC-0001-TSK-0001", "SPEC-0001-TSK-0002"
                ),
                encoding="utf-8",
            )
            for arguments in (
                ("add", "--", str(second.relative_to(root))),
                (
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.com",
                    "commit",
                    "-q",
                    "-m",
                    "fixture: issue second task",
                ),
            ):
                subprocess.run(
                    ["git", "-c", "core.hooksPath=/dev/null", *arguments],
                    cwd=root,
                    check=True,
                )
            new = old.with_name("0001-renamed-completed")
            old.rename(new)

            def member(name: str, profile_id: str, identity: str) -> LifecycleDocument:
                return LifecycleDocument(
                    path=f"docs/03.specs/{new.name}/{name}",
                    profile_id=profile_id,
                    status="completed",
                    owner="QA Inspector",
                    last_updated=date(2026, 9, 28),
                    related_paths=(),
                    h2_sections=(),
                    stable_identity=identity,
                )

            spec = member("spec.md", SPEC_PROFILE, "SPEC-0001")
            plan = member("plan.md", "sdlc:plan", "SPEC-0001-PLAN-0001")
            task1 = member(
                "tasks/tsk-0001-seeded.md", TASK_PROFILE, "SPEC-0001-TSK-0001"
            )
            task2 = member(
                "tasks/tsk-0002-seeded.md", TASK_PROFILE, "SPEC-0001-TSK-0002"
            )

            def codes_for(*documents: LifecycleDocument) -> set[str]:
                return {
                    item.code
                    for item in validate_lifecycle_snapshot(
                        self.registry, documents, as_of=date(2026, 9, 28), root=root
                    )
                }

            self.assertNotIn(
                "LIFECYCLE_ISSUED_TASK_MISSING", codes_for(spec, plan, task1, task2)
            )
            (new / "tasks/tsk-0002-seeded.md").unlink()
            self.assertIn("LIFECYCLE_ISSUED_TASK_MISSING", codes_for(spec, plan, task1))

    # Contract 1: a movement follows a declared edge ----------------------

    def test_an_undeclared_movement_is_rejected(self) -> None:
        """AC-0113-001. The shortcut SPEC-0109 took must now fail."""

        self.assertIn(
            "LIFECYCLE_TRANSITION_UNDECLARED",
            reported_codes(seed_undeclared_movement)(),
        )

    def test_a_declared_movement_passes(self) -> None:
        """AC-0113-002. Rejecting everything closes the gap no better."""

        path, status = movable_spec(self.registry, self.root)
        declared = sorted(profile(self.registry, SPEC_PROFILE).transitions[status])
        path.write_text(
            replace_status(path.read_text(encoding="utf-8"), declared[0]),
            encoding="utf-8",
        )
        self.assertEqual([], self.codes())

    def test_an_unchanged_status_is_not_a_movement(self) -> None:
        """Editing a document's body is not a lifecycle event."""

        path, _ = movable_spec(self.registry, self.root)
        path.write_text(
            path.read_text(encoding="utf-8") + "\nSeeded body line.\n",
            encoding="utf-8",
        )
        self.assertEqual([], self.codes())

    # Contract 2: a new document starts where no edge points ---------------

    def test_a_new_document_may_not_start_at_a_reached_status(self) -> None:
        """AC-0113-003. Creating a document at `completed` is the same shortcut."""

        self.assertIn(
            "LIFECYCLE_TRANSITION_UNDECLARED_START",
            reported_codes(seed_undeclared_start)(),
        )

    def test_a_new_document_may_start_at_an_initial_status(self) -> None:
        initial = initial_statuses(self.registry, TASK_PROFILE)
        self.assertTrue(initial, "the Task graph declares no initial status")
        source = first_task(self.registry, self.root)
        seeded = source.parent / "tsk-0097-seeded.md"
        self._created.append(seeded)
        seeded.write_text(
            replace_status(source.read_text(encoding="utf-8"), initial[0]),
            encoding="utf-8",
        )
        self.assertEqual([], self.codes())

    def test_authorized_initial_status_requires_a_matching_task_receipt(self) -> None:
        """A late issued Task may start completed only with a scoped receipt."""

        source = first_task(self.registry, self.root)
        source_text = source.read_text(encoding="utf-8")
        owner_id = re.search(r'^artifact_id: "([^"]+)"$', source_text, re.MULTILINE)
        self.assertIsNotNone(owner_id)
        target_id = "SPEC-0001-TSK-0097"
        seeded = source.parent / "tsk-0097-seeded.md"
        self._created.append(seeded)
        text = re.sub(
            r'^artifact_id: "[^"]+"$',
            f'artifact_id: "{target_id}"',
            replace_status(source_text, "completed"),
            count=1,
            flags=re.MULTILINE,
        )
        text = text.replace(
            'status: "completed"',
            f'status: "completed"\ninitial_authorization: "{owner_id.group(1)}"',
            1,
        )
        seeded.write_text(text, encoding="utf-8")

        with self.subTest(evidence="missing"):
            self.assertIn("LIFECYCLE_TRANSITION_UNDECLARED_START", self.codes())

        receipt = (
            "\n## Lifecycle Authorizations\n\n"
            "| Artifact | Path | Approving instruction | Authority | Evidence |\n"
            "| --- | --- | --- | --- | --- |\n"
            f"| {target_id} | draft -> ready -> in-progress -> completed | "
            "Approved early completion | .agents/governance/approval-boundaries.md | "
            f"{source.relative_to(self.root).as_posix()} |\n"
        )
        try:
            source.write_text(source_text + receipt, encoding="utf-8")
            with self.subTest(evidence="matching"):
                self.assertEqual([], self.codes())
            for wrapper in ("<!--\n{}\n-->", "```markdown\n{}\n```"):
                source.write_text(
                    source_text + wrapper.format(receipt), encoding="utf-8"
                )
                with self.subTest(
                    evidence="hidden or example receipt", wrapper=wrapper
                ):
                    self.assertIn("LIFECYCLE_TRANSITION_UNDECLARED_START", self.codes())
            source.write_text(
                source_text + receipt + '\n```yaml\nstatus: "cancelled"\n```\n',
                encoding="utf-8",
            )
            with self.subTest(evidence="body status is not metadata"):
                self.assertEqual([], self.codes())
            fake_owner = "SPEC-0001-TSK-0099"
            source.write_text(
                source_text
                + receipt
                + f'\n```yaml\nartifact_id: "{fake_owner}"\n```\n',
                encoding="utf-8",
            )
            seeded.write_text(
                text.replace(
                    f'initial_authorization: "{owner_id.group(1)}"',
                    f'initial_authorization: "{fake_owner}"',
                ),
                encoding="utf-8",
            )
            with self.subTest(evidence="body identity is not an owning Task"):
                self.assertIn("LIFECYCLE_TRANSITION_UNDECLARED_START", self.codes())
            seeded.write_text(text, encoding="utf-8")
            source.write_text(
                source_text + receipt.replace("Approved early completion", "TBD"),
                encoding="utf-8",
            )
            with self.subTest(evidence="placeholder instruction"):
                self.assertIn("LIFECYCLE_TRANSITION_UNDECLARED_START", self.codes())
            source.write_text(
                source_text + receipt.replace(target_id, "SPEC-0001-TSK-0098"),
                encoding="utf-8",
            )
            with self.subTest(evidence="wrong artifact"):
                self.assertIn("LIFECYCLE_TRANSITION_UNDECLARED_START", self.codes())
        finally:
            source.write_text(source_text, encoding="utf-8")

    def test_accepted_adr_initial_receipt_needs_current_adoption_link(self) -> None:
        owner = first_task(self.registry, self.root)
        owner_text = owner.read_text(encoding="utf-8")
        owner_id = re.search(r'^artifact_id: "([^"]+)"$', owner_text, re.MULTILINE)
        self.assertIsNotNone(owner_id)
        adr = self.root / "docs/02.architecture/decisions/0098-seeded.md"
        ad = self.root / "docs/02.architecture/descriptions/0098-seeded.md"
        self._created.extend((adr, ad))
        active_ad = next(
            path
            for path in sorted(
                (self.root / "docs/02.architecture/descriptions").glob("*.md")
            )
            if re.search(
                r'^status: "active"$', path.read_text(encoding="utf-8"), re.MULTILINE
            )
        )
        active_text = active_ad.read_text(encoding="utf-8")
        adr.write_text(
            "---\n"
            'title: "Seeded Decision"\nversion: "1.0.0"\n'
            'type: "sdlc/architecture-decision"\nstatus: "accepted"\n'
            f'initial_authorization: "{owner_id.group(1)}"\n'
            'owner: "QA Inspector"\nupdated: "2026-09-28"\n'
            'layer: "architecture"\nartifact_id: "ADR-0098"\n'
            "---\n\n# Seeded Decision\n",
            encoding="utf-8",
        )
        receipt = (
            "\n## Lifecycle Authorizations\n\n"
            "| Artifact | Path | Approving instruction | Authority | Evidence |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| ADR-0098 | proposed -> accepted | Approved decision | "
            ".agents/governance/approval-boundaries.md | "
            f"{owner.relative_to(self.root).as_posix()} |\n"
        )
        try:
            owner.write_text(owner_text + receipt, encoding="utf-8")

            def ad_text(status: str, target: str) -> str:
                return (
                    "---\n"
                    'title: "Seeded Description"\nversion: "1.0.0"\n'
                    'type: "sdlc/architecture-description"\n'
                    f'status: "{status}"\nowner: "QA Inspector"\n'
                    'updated: "2026-09-28"\nlayer: "architecture"\n'
                    'artifact_id: "AD-0098"\n---\n\n'
                    f"# Seeded Description\n\n[Decision]({target})\n"
                )

            ad.write_text(
                ad_text("draft", "../decisions/0098-seeded.md"), encoding="utf-8"
            )
            with self.subTest(adoption="draft"):
                self.assertIn("LIFECYCLE_TRANSITION_UNDECLARED_START", self.codes())
            ad.unlink()
            active_ad.write_text(
                active_text + "\n[Decision](../decisions/0098-other.md)\n",
                encoding="utf-8",
            )
            with self.subTest(adoption="wrong path"):
                self.assertIn("LIFECYCLE_TRANSITION_UNDECLARED_START", self.codes())
            active_ad.write_text(
                active_text + "\n[Decision](../decisions/0098-seeded.md)\n",
                encoding="utf-8",
            )
            with self.subTest(adoption="current exact link"):
                diagnostics = changed_transition_diagnostics(self.registry, self.root)
                self.assertNotIn(
                    "LIFECYCLE_TRANSITION_UNDECLARED_START",
                    [item.code for item in diagnostics],
                    [item.message for item in diagnostics],
                )
        finally:
            owner.write_text(owner_text, encoding="utf-8")
            active_ad.write_text(active_text, encoding="utf-8")

    # Contract 4: what cannot be checked is reported, never passed ---------

    def test_an_unresolvable_governed_path_is_reported(self) -> None:
        """AC-0113-004. Silence on an unreadable document is the hole itself."""

        self.assertIn(
            "LIFECYCLE_TRANSITION_UNRESOLVED",
            reported_codes(seed_unresolvable_path)(),
        )

    def test_an_ungoverned_change_is_not_reported(self) -> None:
        """The scope boundary. A script is not a governed document."""

        seeded = self.root / "scripts" / "seeded-note.txt"
        self._created.append(seeded)
        seeded.write_text("not a governed document\n", encoding="utf-8")
        self.assertEqual([], self.codes())

    # SPEC-0114: a relocation keeps the lifecycle of its previous path ------

    def _on_each_route(self, case) -> None:
        """Run `case` for each way an author can move a file.

        `mv` and `git mv` perform the same relocation and Git reports them
        differently, so each case must hold on both. The fixture is restored
        between routes so the second is never judged against the first.
        """

        for staged in (False, True):
            with self.subTest(staged=staged):
                try:
                    case(staged)
                finally:
                    restore(self.root, self._created)
                    self._created.clear()

    def test_rename_uses_head_registry_and_rejects_unproven_history(self) -> None:
        registry_path = "docs/99.templates/registry.json"
        current_text = (self.root / registry_path).read_text(encoding="utf-8")
        readme_text = (self.root / ".agents/evaluations/README.md").read_text(
            encoding="utf-8"
        )
        for historical in ("registered", "ungoverned", "corrupt", "missing"):
            with (
                self.subTest(historical=historical),
                tempfile.TemporaryDirectory() as tmp,
            ):
                root = Path(tmp)
                old_path = (
                    "notes/README.md"
                    if historical == "ungoverned"
                    else "evals/README.md"
                )
                old_readme = root / old_path
                old_readme.parent.mkdir(parents=True)
                old_readme.write_text(readme_text, encoding="utf-8")
                old_registry = root / registry_path
                if historical != "missing":
                    old_registry.parent.mkdir(parents=True)
                    if historical == "corrupt":
                        old_registry.write_text("{", encoding="utf-8")
                    else:
                        data = json.loads(current_text)
                        if historical == "registered":
                            selected = next(
                                item
                                for item in data["profiles"]
                                if item["id"] == "governance:readme-repository-surface"
                            )
                            selected["targets"] = [
                                old_path
                                if target == ".agents/evaluations/README.md"
                                else target
                                for target in selected["targets"]
                            ]
                        old_registry.write_text(json.dumps(data), encoding="utf-8")
                subprocess.run(["git", "init", "-q"], cwd=root, check=True)
                subprocess.run(
                    ["git", "config", "user.email", "test@example.invalid"],
                    cwd=root,
                    check=True,
                )
                subprocess.run(
                    ["git", "config", "user.name", "Test"], cwd=root, check=True
                )
                subprocess.run(["git", "add", "."], cwd=root, check=True)
                subprocess.run(
                    [
                        "git",
                        "-c",
                        "core.hooksPath=/dev/null",
                        "commit",
                        "-qm",
                        "fixture",
                    ],
                    cwd=root,
                    check=True,
                )
                old_registry.parent.mkdir(parents=True, exist_ok=True)
                old_registry.write_text(current_text, encoding="utf-8")
                destination = root / ".agents/evaluations/README.md"
                destination.parent.mkdir(parents=True)
                subprocess.run(
                    ["git", "mv", old_path, str(destination.relative_to(root))],
                    cwd=root,
                    check=True,
                )
                codes = [
                    item.code
                    for item in changed_transition_diagnostics(self.registry, root)
                ]
                # common/readme has only active as its authorized initial state;
                # a formerly ungoverned import starts there without inherited history.
                expected = (
                    []
                    if historical in {"registered", "ungoverned"}
                    else ["LIFECYCLE_TRANSITION_UNRESOLVED"]
                )
                self.assertEqual(expected, codes)

    def test_an_archive_move_passes(self) -> None:
        """AC-0114-001, AC-0114-002.

        Stage 98 requires a finished package to move, and every archived
        document keeps `completed`. Nothing moved in the lifecycle, so there
        is nothing to reject on either route.
        """

        def case(staged: bool) -> None:
            package = archivable_package(self.registry, self.root)
            relocate(
                self.root,
                package,
                archive_destination(self.registry, self.root, package),
                self._created,
                staged=staged,
            )
            self.assertEqual([], self.codes())

        self._on_each_route(case)

    def _relocate_movable_spec(self, staged: bool) -> Path:
        path, _ = movable_spec(self.registry, self.root)
        destination = (
            archive_destination(self.registry, self.root, path.parent) / path.name
        )
        relocate(self.root, path, destination, self._created, staged=staged)
        return destination

    def test_a_relocation_carrying_a_shortcut_is_rejected(self) -> None:
        """AC-0114-003. A move must not launder the jump it carries."""

        def case(staged: bool) -> None:
            _, status = movable_spec(self.registry, self.root)
            destination = self._relocate_movable_spec(staged)
            destination.write_text(
                replace_status(
                    destination.read_text(encoding="utf-8"),
                    undeclared_statuses(self.registry, SPEC_PROFILE, status)[0],
                ),
                encoding="utf-8",
            )
            self.assertEqual(["LIFECYCLE_TRANSITION_UNDECLARED"], self.codes())

        self._on_each_route(case)

    def test_a_relocation_carrying_a_declared_edge_passes(self) -> None:
        """AC-0114-004."""

        def case(staged: bool) -> None:
            _, status = movable_spec(self.registry, self.root)
            declared = sorted(profile(self.registry, SPEC_PROFILE).transitions[status])
            destination = self._relocate_movable_spec(staged)
            destination.write_text(
                replace_status(destination.read_text(encoding="utf-8"), declared[0]),
                encoding="utf-8",
            )
            self.assertEqual([], self.codes())

        self._on_each_route(case)

    def test_a_relocation_across_profiles_is_reported(self) -> None:
        """AC-0114-005.

        A Spec rewritten as a Task keeps a status that is also the Task
        graph's initial status, so reading it as a new document passes it in
        silence. Two graphs cannot be compared, so the move is reported.
        """

        def case(staged: bool) -> None:
            path, _ = movable_spec(self.registry, self.root)
            destination = path.parent / "tasks" / "tsk-0096-seeded.md"
            relocate(self.root, path, destination, self._created, staged=staged)
            destination.write_text(
                replace_type(
                    destination.read_text(encoding="utf-8"), self.registry, TASK_PROFILE
                ),
                encoding="utf-8",
            )
            self.assertEqual(["LIFECYCLE_TRANSITION_UNRESOLVED"], self.codes())

        self._on_each_route(case)

    def test_a_copy_is_checked_as_a_new_document(self) -> None:
        """AC-0114-006. A source that still exists was copied, not moved."""

        package = archivable_package(self.registry, self.root)
        source = min(package.glob("tasks/*.md"))
        copy = source.parent / "tsk-0095-seeded.md"
        self._created.append(copy)
        copy.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(["LIFECYCLE_TRANSITION_UNDECLARED_START"], self.codes())

    def test_an_identity_claimed_twice_is_reported(self) -> None:
        """AC-0114-007. Two successors cannot both inherit one lifecycle."""

        package = archivable_package(self.registry, self.root)
        source = min(package.glob("tasks/*.md"))
        text = source.read_text(encoding="utf-8")
        claimants = [
            archive_destination(self.registry, self.root, package)
            / "tasks"
            / source.name,
            source.parent / "tsk-0094-seeded.md",
        ]
        for claimant in claimants:
            self._created.append(claimant)
            claimant.parent.mkdir(parents=True, exist_ok=True)
            claimant.write_text(text, encoding="utf-8")
        source.unlink()
        self.assertEqual(["LIFECYCLE_TRANSITION_UNRESOLVED"] * 2, self.codes())

    # SPEC-0114: a status is read the way its own profile declares it ------

    def test_an_edit_to_a_native_format_path_is_not_a_movement(self) -> None:
        """AC-0114-009.

        A provider projection or interface contract carries no Frontmatter by
        contract, and its profile forbids governed keys in the file. Parsing
        it as flat Frontmatter reported every edit to it as unchecked, which
        blocked the commit of any change to a provider surface.
        """

        exercised = []
        for selected in self.registry.profiles:
            if selected.frontmatter_mode != "absent":
                continue
            paths = sorted(
                path for target in selected.targets for path in self.root.glob(target)
            )
            if not paths:
                continue
            exercised.append(selected.id)
            with self.subTest(profile=selected.id):
                try:
                    paths[0].write_text(
                        paths[0].read_text(encoding="utf-8") + "\n# seeded\n",
                        encoding="utf-8",
                    )
                    self.assertEqual([], self.codes())
                finally:
                    restore(self.root, self._created)
        self.assertTrue(exercised, "the fixture carries no native-format path")

    def test_a_skill_status_is_read_from_its_native_envelope(self) -> None:
        """AC-0114-010. The envelope moves the status; it does not hide it."""

        selected = next(
            item
            for item in self.registry.profiles
            if item.frontmatter_mode == "agent-skill"
        )
        path = min(
            path for target in selected.targets for path in self.root.glob(target)
        )
        text = path.read_text(encoding="utf-8")
        match = SKILL_STATUS_LINE.search(text)
        if match is None:
            self.fail("the Skill carries no native metadata.status")
        status = match.group(1)

        with self.subTest(change="body"):
            try:
                path.write_text(text + "\nSeeded body line.\n", encoding="utf-8")
                self.assertEqual([], self.codes())
            finally:
                restore(self.root, self._created)

        with self.subTest(change="undeclared edge"):
            jumped = undeclared_statuses(self.registry, selected.id, status)[0]
            path.write_text(
                SKILL_STATUS_LINE.sub(f'  status: "{jumped}"', text, count=1),
                encoding="utf-8",
            )
            self.assertEqual(["LIFECYCLE_TRANSITION_UNDECLARED"], self.codes())

    # The route the check runs on ------------------------------------------

    def test_a_tree_with_no_history_is_not_applicable(self) -> None:
        """A first commit has no previous status to move away from.

        Failing there would block the first commit of every derived project
        while enforcing nothing, so absent history is separated from a Git
        query that genuinely failed.
        """

        self.assertTrue(has_comparable_history(self.root))
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(has_comparable_history(Path(directory)))

    def test_the_commit_gate_runs_the_member(self) -> None:
        """AC-0113-005.

        The check compares the working tree against `HEAD`, so it can only
        observe a movement before that movement is committed. `fast` is the
        profile the `validate-docs-schema` commit hook runs, and it is
        therefore the only route on which this member can report anything.
        Registering it solely on the later profiles left it passing every run
        without ever having two states to compare.
        """

        for name in ("fast", "task", "full"):
            with self.subTest(profile=name):
                self.assertIn("lifecycle-transitions", validation_profile_members(name))


if __name__ == "__main__":
    unittest.main()
