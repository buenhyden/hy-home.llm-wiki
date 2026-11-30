"""The Project projection reads current governed execution without writing it."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.template_contract.lifecycle.test_p03_execution_proof import (
    _candidate_six,
    _commit,
    _package,
)
from tests.template_contract.support.legacy_registry import generation_four_registry

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts/validation/project_view.py"
SPEC = Path("docs/03.specs/0001-project-view/spec.md")


class ProjectViewTests(unittest.TestCase):
    def fixture(self, root: Path) -> Path:
        registry = root / "docs/99.templates/registry.json"
        registry.parent.mkdir(parents=True)
        baseline = generation_four_registry(ROOT)
        registry.write_text(baseline, encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(
            [
                "git",
                "remote",
                "add",
                "origin",
                "https://github.com/buenhyden/Project-Template.git",
            ],
            cwd=root,
            check=True,
        )
        _commit(root, "fixture baseline")
        package = _package(root, "0001-project-view", "0001")
        spec = package / "spec.md"
        spec.write_text(
            spec.read_text(encoding="utf-8").replace(
                'type: "sdlc/spec"', 'title: "Synthetic Spec"\ntype: "sdlc/spec"'
            ),
            encoding="utf-8",
        )
        task = package / "tasks/tsk-0001-work.md"
        task.parent.mkdir()
        task.write_text(
            '---\ntitle: "Execute package"\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
            'parent_ids: ["SPEC-0001-PLAN-0001"]\n---\n'
            "# Execute package\n\n## Execution Items\n"
            "| Item | Work | State | Acceptance | Evidence |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| ITEM-0001 | Implement | in-progress | AC-1 | Proof |\n"
            "| ITEM-0002 | Verify | in-progress | AC-1 | Proof |\n"
            "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
            "| --- | --- | --- |\n| AC-1 | Delivery works. | pending |\n"
            "## Acceptance Evidence\n| Acceptance | Checks |\n"
            "| --- | --- |\n| AC-1 | Proof |\n"
            "## Verification Evidence\n"
            "| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n"
            "| Proof | check | NOT_RUN | pending |\n",
            encoding="utf-8",
        )
        registry.write_text(_candidate_six(baseline), encoding="utf-8")
        return task

    def run_view(self, root: Path, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--spec", str(SPEC), *extra],
            cwd=root,
            env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(root)},
            capture_output=True,
            text=True,
            check=False,
        )

    def test_projection_uses_authoritative_task_state_and_does_not_write(self) -> None:
        from scripts.lib.spec_plan_authority import package_execution_view

        with tempfile.TemporaryDirectory(prefix="project-view-qa-") as directory:
            root = Path(directory)
            task = self.fixture(root)
            before = task.read_bytes()
            authority = package_execution_view(root, root / SPEC.parent)
            self.assertFalse(authority.diagnostics, authority.diagnostics)
            result = self.run_view(root)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual("SPEC-0001", payload["spec"]["artifact_id"])
            self.assertEqual(
                authority.contract_generation, payload["contract_generation"]
            )
            self.assertEqual(authority.execution_state, payload["execution_state"])
            self.assertEqual(authority.complete, payload["complete"])
            self.assertEqual("SPEC-0001-TSK-0001", payload["tasks"][0]["artifact_id"])
            self.assertEqual("unknown", payload["remote_availability"])
            self.assertEqual("untracked", payload["spec"]["source_state"])
            self.assertEqual("untracked", payload["tasks"][0]["source_state"])
            for source in (payload["spec"], payload["tasks"][0]):
                self.assertIsNone(source["url"])
                self.assertIsNone(source["source_revision"])
                self.assertTrue(source["source_path"].startswith("docs/03.specs/"))
            self.assertEqual(before, task.read_bytes())

            committed = _commit(root, "docs: Add projected package")
            result = self.run_view(root)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(committed, payload["local_head"])
            for source in (payload["spec"], payload["tasks"][0]):
                self.assertEqual("committed", source["source_state"])
                self.assertEqual(committed, source["source_revision"])
                self.assertIn(f"/blob/{committed}/", source["url"])
                self.assertNotIn("/blob/HEAD/", source["url"])

            task.write_text(
                task.read_text(encoding="utf-8").replace(
                    "| in-progress |", "| blocked |"
                ),
                encoding="utf-8",
            )
            authority = package_execution_view(root, root / SPEC.parent)
            result = self.run_view(root)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(authority.execution_state, payload["execution_state"])
            self.assertEqual("blocked", payload["tasks"][0]["execution_state"])
            self.assertEqual("modified", payload["tasks"][0]["source_state"])
            self.assertIsNone(payload["tasks"][0]["source_revision"])
            self.assertIsNone(payload["tasks"][0]["url"])

            spec = root / SPEC
            spec.write_text(
                spec.read_text(encoding="utf-8").replace(
                    'title: "Synthetic Spec"', 'title: "Updated Spec"'
                ),
                encoding="utf-8",
            )
            result = self.run_view(root)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual("Updated Spec", payload["spec"]["title"])
            self.assertEqual("modified", payload["spec"]["source_state"])
            self.assertIsNone(payload["spec"]["source_revision"])
            self.assertIsNone(payload["spec"]["url"])

    def test_issue_metadata_is_explicit_validated_external_input(self) -> None:
        with tempfile.TemporaryDirectory(prefix="project-view-qa-") as directory:
            root = Path(directory)
            task = self.fixture(root)
            issue = root / "issue.json"
            issue.write_text(
                json.dumps(
                    {
                        "url": "https://github.com/buenhyden/Project-Template/issues/12",
                        "priority": "P1",
                    }
                ),
                encoding="utf-8",
            )
            before = task.read_bytes()
            result = self.run_view(root, "--issue-metadata", "issue.json")
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(
                "external_input", json.loads(result.stdout)["issue"]["provenance"]
            )
            for invalid in (
                {"url": "https://attacker.invalid/issues/12", "priority": "P1"},
                {
                    "url": "https://github.com/buenhyden/Project-Template/issues/12",
                    "priority": "P1\nP0",
                },
                {
                    "url": "https://github.com/buenhyden/Project-Template/issues/12",
                    "priority": "P1",
                    "execution_state": "completed",
                },
            ):
                with self.subTest(invalid=invalid):
                    issue.write_text(json.dumps(invalid), encoding="utf-8")
                    self.assertNotEqual(
                        0,
                        self.run_view(
                            root, "--issue-metadata", "issue.json"
                        ).returncode,
                    )
            issue.write_text("{broken", encoding="utf-8")
            self.assertNotEqual(
                0, self.run_view(root, "--issue-metadata", "issue.json").returncode
            )
            self.assertNotEqual(
                0,
                self.run_view(root, "--issue-metadata", "../outside.json").returncode,
            )
            self.assertEqual(before, task.read_bytes())

    def test_projection_rejects_credentialed_origin_and_redirected_issue_file(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory(prefix="project-view-qa-") as directory:
            root = Path(directory)
            self.fixture(root)
            subprocess.run(
                [
                    "git",
                    "remote",
                    "set-url",
                    "origin",
                    "https://viewer@github.com/buenhyden/Project-Template.git",
                ],
                cwd=root,
                check=True,
            )
            self.assertNotEqual(0, self.run_view(root).returncode)

            subprocess.run(
                [
                    "git",
                    "remote",
                    "set-url",
                    "origin",
                    "https://github.com/buenhyden/Project-Template.git",
                ],
                cwd=root,
                check=True,
            )
            target = root / "issue-target.json"
            target.write_text(
                json.dumps(
                    {
                        "url": "https://github.com/buenhyden/Project-Template/issues/12",
                        "priority": "P1",
                    }
                ),
                encoding="utf-8",
            )
            (root / "issue.json").symlink_to(target)
            self.assertNotEqual(
                0,
                self.run_view(root, "--issue-metadata", "issue.json").returncode,
            )


if __name__ == "__main__":
    unittest.main()
