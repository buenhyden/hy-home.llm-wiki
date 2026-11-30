"""Executable handoff boundaries in an isolated repository."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/harness/validate-handoff.py"
ROOT = SCRIPT.parents[2]
from tests.template_contract.support.legacy_registry import generation_four_registry


def legacy_registry() -> str:
    return generation_four_registry(ROOT)


class HandoffTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.email", "fixture@example.test")
        self.git("config", "user.name", "Fixture")
        (self.root / "README.md").write_text("fixture\n", encoding="utf-8")
        registry = self.root / "docs/99.templates/registry.json"
        registry.parent.mkdir(parents=True)
        registry.write_text(legacy_registry(), encoding="utf-8")
        self.git("add", "README.md", "docs/99.templates/registry.json")
        self.git("commit", "-qm", "fixture")
        self.base = self.git("rev-parse", "HEAD").stdout.strip()
        self.task = "docs/03.specs/0001-fixture/tasks/tsk-0001-check.md"
        self.assignment_path = self.root / "assignment.json"
        self.packet = self.root / "_workspace/repo-support/dispatch/handoff.json"
        self.assignment = {
            "goal": "Fix README",
            "non_goals": ["No remote writes"],
            "role": "platform-engineer",
            "writer": "worker-a",
            "read_paths": ["README.md"],
            "write_paths": ["README.md"],
            "changed_paths": ["README.md"],
            "success_criteria": "README is updated",
            "next_action": "Review the diff",
            "budget": {"remaining_iterations": 2, "retry_limit": 1},
            "approval": {
                "reference": "current human instruction A",
                "date": "2026-09-29",
                "action": "edit",
                "scope": ["README.md"],
            },
            "redaction": {"attested": True, "attestor": "worker-a"},
            "verification": [
                {
                    "command": "git diff --check",
                    "revision": "HEAD",
                    "exit_code": 0,
                    "attested_current": True,
                }
            ],
            "blockers": [],
            "not_run": [
                {
                    "check": "full suite",
                    "owner": "QA",
                    "resume_condition": "after implementation",
                }
            ],
            "partial_result": "README draft ready for review",
            "local_assignments": [{"writer": "worker-a", "paths": ["README.md"]}],
            "selected_facts": [],
        }
        (self.root / "README.md").write_text("changed\n", encoding="utf-8")
        role = self.root / ".agents/roles/platform-engineer.md"
        role.parent.mkdir(parents=True)
        role.write_text("# Platform Engineer\n", encoding="utf-8")
        self.write_task()

    def test_output_swap_does_not_overwrite_existing_file(self) -> None:
        spec = importlib.util.spec_from_file_location("handoff_race", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        victim = self.root / "retained.txt"
        victim.write_text("retain this content\n")
        self.packet.parent.mkdir(parents=True)
        original_mkdir = Path.mkdir

        def swap(path, *args, **kwargs):
            result = original_mkdir(path, *args, **kwargs)
            if path == self.packet.parent and not self.packet.exists():
                self.packet.symlink_to(victim)
            return result

        previous = Path.cwd()
        try:
            os.chdir(self.root)
            with (
                patch.object(Path, "mkdir", swap),
                patch.object(
                    sys,
                    "argv",
                    [
                        str(SCRIPT),
                        "create",
                        "--task",
                        self.task,
                        "--assignment",
                        str(self.assignment_path),
                        "--output",
                        str(self.packet),
                    ],
                ),
            ):
                module.main()
        finally:
            os.chdir(previous)
        self.assertEqual("retain this content\n", victim.read_text())

    def git(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args], cwd=self.root, text=True, capture_output=True, check=True
        )

    def write_task(self, *, status: str = "in-progress") -> None:
        path = self.root / self.task
        path.parent.mkdir(parents=True, exist_ok=True)
        for name in ("spec.md", "plan.md"):
            (path.parent.parent / name).write_text(
                (
                    '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0001"\nstatus: "in-progress"\n---\n'
                    if name == "spec.md"
                    else '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0001-PLAN-0001"\nparent_ids: ["SPEC-0001"]\nstatus: "in-progress"\n---\n## Promotion\n| Durable contract | Current owner | Where |\n| --- | --- | --- |\n| none | none | none |\n'
                ),
                encoding="utf-8",
            )
        path.write_text(
            "---\n"
            'artifact_id: "SPEC-0001-TSK-0001"\n'
            'type: "sdlc/task"\n'
            'parent_ids: ["SPEC-0001-PLAN-0001"]\n'
            f'status: "{status}"\n'
            "---\n\n# Check\n\n## Objective\n\nFix README.\n\n"
            "## Authorization and Inputs\n\n```json\n"
            + json.dumps({"handoff_assignment": self.assignment}, indent=2)
            + "\n```\n\n## Acceptance Criteria\n\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n| AC-1 | README is updated. | pending |\n"
            "\n## Acceptance Evidence\n\n| Acceptance | Checks |\n| --- | --- |\n"
            "| AC-1 | Handoff check |\n"
            "\n## Verification Evidence\n\n| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n"
            f"| Baseline Git revision | `git rev-parse HEAD` | PASS | `{self.base}` |\n"
            "| Handoff check | `git diff --check` | NOT_RUN | pending |\n",
            encoding="utf-8",
        )
        self.assignment_path.write_text(json.dumps(self.assignment), encoding="utf-8")

    def run_cli(self, command: str, *extra: str) -> subprocess.CompletedProcess[str]:
        args = [sys.executable, str(SCRIPT), command]
        if command == "create":
            args += [
                "--task",
                self.task,
                "--assignment",
                str(self.assignment_path),
                "--output",
                str(self.packet),
            ]
        else:
            args += [
                "--task",
                self.task,
                "--assignment",
                str(self.assignment_path),
                "--packet",
                str(self.packet),
            ]
        return subprocess.run(
            [*args, *extra], cwd=self.root, text=True, capture_output=True, check=False
        )

    def test_create_accept_and_partial_result(self) -> None:
        created = self.run_cli("create")
        self.assertEqual(0, created.returncode, created.stderr)
        packet = json.loads(self.packet.read_text(encoding="utf-8"))
        self.assertEqual(
            "README draft ready for review", packet["assignment"]["partial_result"]
        )
        self.assertEqual(
            0,
            self.run_cli(
                "accept", "--confirm-authorization", "current human instruction A"
            ).returncode,
        )
        self.assertNotEqual(0, self.run_cli("accept").returncode)

    def test_handoff_without_attempt_budget_is_usable(self) -> None:
        """An active assignment does not need an arbitrary attempt allowance."""
        del self.assignment["budget"]
        self.write_task()
        created = self.run_cli("create")
        self.assertEqual(0, created.returncode, created.stderr)
        self.assertEqual(
            0,
            self.run_cli(
                "accept", "--confirm-authorization", "current human instruction A"
            ).returncode,
        )

    def test_legacy_exhausted_attempt_count_does_not_block_handoff(self) -> None:
        """Old attempt bookkeeping cannot overrule current task authority."""
        self.assignment["budget"] = {"remaining_iterations": 0, "retry_limit": 0}
        self.write_task()
        created = self.run_cli("create")
        self.assertEqual(0, created.returncode, created.stderr)
        self.assertEqual(
            0,
            self.run_cli(
                "accept", "--confirm-authorization", "current human instruction A"
            ).returncode,
        )

    def test_blocked_parent_summary_allows_other_running_task_but_completed_mismatch_fails(
        self,
    ) -> None:
        task1 = self.root / self.task
        task2 = task1.with_name("tsk-0002-blocked.md")
        task2.write_text(
            task1.read_text()
            .replace("SPEC-0001-TSK-0001", "SPEC-0001-TSK-0002")
            .replace('status: "in-progress"', 'status: "blocked"', 1),
            encoding="utf-8",
        )
        parents = [task1.parent.parent / name for name in ("spec.md", "plan.md")]
        for parent in parents:
            parent.write_text(
                parent.read_text().replace('status: "in-progress"', 'status: "blocked"')
            )
        self.assertEqual(0, self.run_cli("create").returncode)
        for parent in parents:
            parent.write_text(
                parent.read_text().replace('status: "blocked"', 'status: "completed"')
            )
        self.assertNotEqual(0, self.run_cli("create").returncode)

    def test_stale_path_and_task_are_rejected(self) -> None:
        self.assertEqual(0, self.run_cli("create").returncode)
        (self.root / "README.md").write_text("later edit\n", encoding="utf-8")
        self.assertNotEqual(
            0,
            self.run_cli(
                "accept", "--confirm-authorization", "current human instruction A"
            ).returncode,
        )
        (self.root / "README.md").write_text("changed\n", encoding="utf-8")
        self.write_task(status="completed")
        self.assertNotEqual(
            0,
            self.run_cli(
                "accept", "--confirm-authorization", "current human instruction A"
            ).returncode,
        )

    def test_dispatch_draft_is_non_resumable(self) -> None:
        script = SCRIPT.with_name("dispatch-subagent.sh")
        result = subprocess.run(
            ["bash", str(script), "docs", "fixture", "--dry-run"],
            cwd=self.root,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("non-resumable", result.stdout)

    def test_dispatch_actual_route_uses_validator(self) -> None:
        script = SCRIPT.with_name("dispatch-subagent.sh")
        result = subprocess.run(
            [
                "bash",
                str(script),
                "docs",
                "fixture",
                "--task",
                self.task,
                "--assignment",
                str(self.assignment_path),
            ],
            cwd=self.root,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        packets = list(
            (self.root / "_workspace/repo-support/dispatch").rglob("handoff.json")
        )
        self.assertEqual(1, len(packets))
        self.assertEqual(
            "SPEC-0001-TSK-0001", json.loads(packets[0].read_text())["task_id"]
        )

    def test_fact_chronology_and_erasure_block_handoff(self) -> None:
        fact_path = self.root / ".agents/knowledge/project-map.md"
        fact_path.parent.mkdir(parents=True)
        fact = {
            "fact": "A reviewed orientation claim",
            "owner": "Governance Architect",
            "scope": "fixture",
            "source": "README.md",
            "source_sha256": hashlib.sha256(
                (self.root / "README.md").read_bytes()
            ).hexdigest(),
            "observed_at": "2026-09-30",
            "verified_at": "2026-09-29",
            "expires_at": "2099-01-01",
            "invalidated_by": "source change",
            "review_status": "reviewed",
            "invalidation_status": "clear",
            "erased": False,
            "sensitivity": "public",
            "current_consumer": "README.md",
            "correction_route": "owner review",
            "erasure_route": "owner removal",
        }
        self.assignment["selected_facts"] = [".agents/knowledge/project-map.md"]
        fact_path.write_text(
            "## Entries\n\n```json\n" + json.dumps({"current_fact": fact}) + "\n```\n",
            encoding="utf-8",
        )
        self.write_task()
        self.assertNotEqual(0, self.run_cli("create").returncode)
        self.assertFalse(self.packet.exists())
        fact["observed_at"] = "2026-09-28"
        fact["erased"] = True
        fact_path.write_text(
            "## Entries\n\n```json\n" + json.dumps({"current_fact": fact}) + "\n```\n",
            encoding="utf-8",
        )
        self.assertNotEqual(0, self.run_cli("create").returncode)
        fact["erased"] = False
        fact_path.write_text(
            "## Entries\n\n```json\n" + json.dumps({"current_fact": fact}) + "\n```\n",
            encoding="utf-8",
        )
        self.assertEqual(0, self.run_cli("create").returncode)
        (self.root / "README.md").write_text("source changed\n", encoding="utf-8")
        self.assertNotEqual(
            0,
            self.run_cli(
                "accept", "--confirm-authorization", "current human instruction A"
            ).returncode,
        )

    def test_head_verification_needs_fresh_sender_attestation(self) -> None:
        self.assignment["verification"][0]["attested_current"] = False
        self.write_task()
        self.assertNotEqual(0, self.run_cli("create").returncode)
        self.assertFalse(self.packet.exists())

    def test_changed_path_omission_is_rejected(self) -> None:
        self.assignment["changed_paths"] = []
        self.write_task()
        self.assertNotEqual(0, self.run_cli("create").returncode)
        self.assertFalse(self.packet.exists())

    def test_noncanonical_role_is_rejected(self) -> None:
        self.assignment["role"] = "invented-role"
        self.write_task()
        self.assertNotEqual(0, self.run_cli("create").returncode)
        self.assertFalse(self.packet.exists())

    def test_unknown_assignment_content_and_stale_approval_are_rejected(self) -> None:
        self.assignment["approval"]["private_context"] = "untrusted text"
        self.write_task()
        self.assertNotEqual(0, self.run_cli("create").returncode)
        self.assertFalse(self.packet.exists())
        del self.assignment["approval"]["private_context"]
        self.write_task()
        self.assertEqual(0, self.run_cli("create").returncode)
        self.assignment["approval"]["reference"] = "new instruction B"
        self.write_task()
        self.assertNotEqual(
            0,
            self.run_cli(
                "accept", "--confirm-authorization", "current human instruction A"
            ).returncode,
        )

    def test_new_head_and_unsafe_path_are_rejected(self) -> None:
        self.assertEqual(0, self.run_cli("create").returncode)
        self.git("add", "README.md")
        self.git("commit", "-qm", "new head")
        self.assertNotEqual(
            0,
            self.run_cli(
                "accept", "--confirm-authorization", "current human instruction A"
            ).returncode,
        )
        self.packet.unlink()
        self.assignment["read_paths"] = ["../outside"]
        self.write_task()
        self.assertNotEqual(0, self.run_cli("create").returncode)
        self.assertFalse(self.packet.exists())

    def test_missing_attestation_or_conflicting_writer_rejected_without_packet(
        self,
    ) -> None:
        self.assignment["redaction"]["attested"] = False
        self.write_task()
        self.assertNotEqual(0, self.run_cli("create").returncode)
        self.assertFalse(self.packet.exists())
        self.assignment["redaction"]["attested"] = True
        self.assignment["local_assignments"].append(
            {"writer": "worker-b", "paths": ["README.md"]}
        )
        self.write_task()
        self.assertNotEqual(0, self.run_cli("create").returncode)
        self.assertFalse(self.packet.exists())

    def test_unhashable_path_input_fails_closed_without_traceback(self) -> None:
        self.assignment["read_paths"] = [{}]
        self.write_task()
        result = self.run_cli("create")
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(self.packet.exists())

    def test_local_writer_alias_conflicts_with_the_same_file(self) -> None:
        self.assignment["local_assignments"].append(
            {"writer": "worker-b", "paths": ["README.md/"]}
        )
        self.write_task()
        result = self.run_cli("create")
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertFalse(self.packet.exists())

    def test_local_writer_symlink_alias_conflicts_with_the_same_file(self) -> None:
        (self.root / "readme-alias.md").symlink_to("README.md")
        self.assignment["local_assignments"].append(
            {"writer": "worker-b", "paths": ["readme-alias.md"]}
        )
        self.write_task()
        result = self.run_cli("create")
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertFalse(self.packet.exists())

    def test_future_approval_date_cannot_create_a_packet(self) -> None:
        self.assignment["approval"]["date"] = "2099-01-01"
        self.write_task()
        result = self.run_cli("create")
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertFalse(self.packet.exists())


if __name__ == "__main__":
    unittest.main()
