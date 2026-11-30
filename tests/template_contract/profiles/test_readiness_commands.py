#!/usr/bin/env python3
"""Verify the TDD coverage summary and DESIGN.md initialization commands."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest
import subprocess

from tests.template_contract.support.legacy_registry import generation_four_registry

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import (  # noqa: F401
    WorkspacePathTestCase,
    _build_workspace,
    _fixture_inventory,
)


def run_tdd_fixture(
    command: list[str], *, cwd: Path
) -> subprocess.CompletedProcess[str]:
    """Run the real CLI with each synthetic Task bound to its own Git root."""

    tasks_dir = Path(command[command.index("--tasks-dir") + 1])
    fixture_root = tasks_dir.parents[1]
    registry = fixture_root / "docs/99.templates/registry.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text(generation_four_registry(cwd), encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=fixture_root, check=True)
    subprocess.run(["git", "add", "--all"], cwd=fixture_root, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "-qm",
            "fixture",
        ],
        cwd=fixture_root,
        check=True,
    )
    script = (
        "import sys; from pathlib import Path; "
        "from scripts.validation import readiness; "
        "readiness.spec_evidence.ROOT = Path(sys.argv[1]); "
        "raise SystemExit(readiness.cli(['tdd-coverage', '--fail-on-missing', "
        "'--tasks-dir', sys.argv[2]]))"
    )
    return run(
        [sys.executable, "-c", script, str(fixture_root), str(tasks_dir)], cwd=cwd
    )


class TddCoverageSummaryTests(unittest.TestCase):
    @staticmethod
    def write_task(
        path: Path,
        *,
        task_id: str,
        status: str = "completed",
        kind: str = "behavior",
        source: str = "Quality Standards",
        red: str = "FAIL, reproduced",
        green: str = "PASS",
        review: str = "REFACTOR review found no remaining issue.",
    ) -> None:
        path.parent.mkdir(parents=True)
        spec_id = "SPEC-" + path.parent.parent.name.split("-", 1)[0]
        spec = path.parent.parent / "spec.md"
        if not spec.exists():
            spec.write_text(
                f'---\ntype: "sdlc/spec"\nstatus: "in-progress"\nartifact_id: "{spec_id}"\n---\n',
                encoding="utf-8",
            )
        red_result = (
            "FAIL" if red == "FAIL, reproduced" else red.replace("NOT RUN", "NOT_RUN")
        )
        green_result = green.replace("NOT RUN", "NOT_RUN")
        cancellation = (
            'cancellation: {"reason":"synthetic cancellation","authorization_ref":"fixture-only approval","criteria_disposition":"AC-1 reassigned in fixture"}\n'
            if status == "cancelled"
            else ""
        )
        decision = "accepted" if status == "completed" else "pending"
        mapped = "RED; GREEN" if kind == "behavior" else "GREEN"
        path.write_text(
            f'---\ntitle: "Task fixture"\ntype: "sdlc/task"\nstatus: "{status}"\nartifact_id: "{spec_id}-{task_id}"\nparent_ids: ["{spec_id}-PLAN-0001"]\n{cancellation}---\n\n'
            "# Task fixture\n\n## Authorization and Inputs\n\n"
            "| Input | Required state | Source |\n| --- | --- | --- |\n"
            f"| `Change kind` | `{kind}` | {source} |\n\n"
            "## Acceptance Criteria\n\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
            f"| AC-1 | Verify the fixture. | {decision} |\n\n"
            "## Acceptance Evidence\n\n| Acceptance | Checks |\n| --- | --- |\n"
            f"| AC-1 | {mapped} |\n\n"
            "## Verification Evidence\n\n| Check | Command or review | Result | Evidence |\n| --- | --- | --- | --- |\n"
            f"| RED | focused negative test | {red_result} | {red} |\n"
            f"| GREEN | focused corrective test | {green_result} | {green} |\n\n"
            f"## Review and Completion\n\n{review}\n\n"
            "| Failed Check | Resolution Check | Input/Scope |\n| --- | --- | --- |\n"
            "| RED | GREEN | AC-1: same fixture input after corrective change |\n",
            encoding="utf-8",
        )

    def test_default_topology_scans_every_spec_tasks_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            specs = Path(directory) / "docs/03.specs"
            first = specs / "0002-second/tasks/tsk-0002-second.md"
            second = specs / "0001-first/tasks/tsk-0001-first.md"
            self.write_task(first, task_id="TSK-0002")
            self.write_task(second, task_id="TSK-0001")

            result = run_tdd_fixture(
                [
                    sys.executable,
                    str(READINESS_VALIDATOR),
                    "tdd-coverage",
                    "--fail-on-missing",
                    "--tasks-dir",
                    str(specs),
                ],
                cwd=ROOT,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("Total in-scope Tasks: 2", result.stdout)
            self.assertLess(
                result.stdout.index("tsk-0001-first.md"),
                result.stdout.index("tsk-0002-second.md"),
            )

    def test_missing_evidence_in_any_spec_package_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            specs = Path(directory) / "docs/03.specs"
            self.write_task(
                specs / "0001-first/tasks/tsk-0001-complete.md",
                task_id="TSK-0001",
            )
            self.write_task(
                specs / "0002-second/tasks/tsk-0002-missing.md",
                task_id="TSK-0002",
                green="NOT RUN",
            )

            result = run_tdd_fixture(
                [
                    sys.executable,
                    str(READINESS_VALIDATOR),
                    "tdd-coverage",
                    "--fail-on-missing",
                    "--tasks-dir",
                    str(specs),
                ],
                cwd=ROOT,
            )

            self.assertNotEqual(0, result.returncode)
            self.assertIn("Unavailable Tasks: 1", result.stdout)
            self.assertIn(
                "Tasks are missing required completion evidence", result.stderr
            )

    def test_registered_task_evidence_matrix_preserves_status_obligations(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            specs = Path(directory) / "docs/03.specs"
            cases = (
                ("ready", "behavior", "NOT RUN", "NOT RUN", "Pending", "pending"),
                (
                    "cancelled",
                    "behavior",
                    "NOT RUN",
                    "NOT RUN",
                    "Cancelled before implementation.",
                    "cancelled",
                ),
                (
                    "completed",
                    "documentation",
                    "NOT_APPLICABLE",
                    "PASS",
                    "Contract review complete.",
                    "complete",
                ),
                (
                    "completed",
                    "mechanical",
                    "NOT_APPLICABLE",
                    "PASS",
                    "Deterministic review complete.",
                    "complete",
                ),
            )
            for index, (status, kind, red, green, review, _outcome) in enumerate(
                cases, start=1
            ):
                self.write_task(
                    specs / f"{index:04d}-case/tasks/tsk-{index:04d}-case.md",
                    task_id=f"TSK-{index:04d}",
                    status=status,
                    kind=kind,
                    red=red,
                    green=green,
                    review=review,
                )

            result = run_tdd_fixture(
                [
                    sys.executable,
                    str(READINESS_VALIDATOR),
                    "tdd-coverage",
                    "--fail-on-missing",
                    "--tasks-dir",
                    str(specs),
                ],
                cwd=ROOT,
            )

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("Completed Tasks with evidence: 2", result.stdout)
        self.assertIn("Pending Tasks: 1", result.stdout)
        self.assertIn("Cancelled Tasks: 1", result.stdout)
        self.assertIn("Unavailable Tasks: 0", result.stdout)

    def test_missing_or_unknown_change_kind_fails_instead_of_becoming_na(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            specs = Path(directory) / "docs/03.specs"
            self.write_task(
                specs / "0001-case/tasks/tsk-0001-case.md",
                task_id="TSK-0001",
                kind="unknown",
            )

            result = run_tdd_fixture(
                [
                    sys.executable,
                    str(READINESS_VALIDATOR),
                    "tdd-coverage",
                    "--fail-on-missing",
                    "--tasks-dir",
                    str(specs),
                ],
                cwd=ROOT,
            )

        self.assertNotEqual(0, result.returncode)
        self.assertIn("Total in-scope Tasks: 1", result.stdout)
        self.assertNotIn("N/A", result.stdout)
        self.assertIn("unknown Change kind", result.stderr)

    def test_completed_behavior_requires_each_evidence_phase(self) -> None:
        cases = (
            ("RED", {"red": "NOT RUN"}),
            ("GREEN", {"green": "NOT RUN"}),
            ("REFACTOR", {"review": "Review found no remaining issue."}),
        )
        for phase, overrides in cases:
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as directory:
                specs = Path(directory) / "docs/03.specs"
                self.write_task(
                    specs / "0001-case/tasks/tsk-0001-case.md",
                    task_id="TSK-0001",
                    **overrides,
                )

                result = run_tdd_fixture(
                    [
                        sys.executable,
                        str(READINESS_VALIDATOR),
                        "tdd-coverage",
                        "--fail-on-missing",
                        "--tasks-dir",
                        str(specs),
                    ],
                    cwd=ROOT,
                )

            self.assertNotEqual(0, result.returncode)
            self.assertIn(
                f"required Check {phase} is unresolved"
                if phase != "REFACTOR"
                else "missing explicit REFACTOR review",
                result.stderr,
            )

    def test_completed_evidence_rejects_noncompletion_results(self) -> None:
        cases = (
            ("behavior", "FAIL", "required Check GREEN is unresolved"),
            ("behavior", "FAILED", "invalid Result for Check GREEN"),
            ("behavior", "NOT_APPLICABLE", "required Check GREEN is unresolved"),
            (
                "documentation",
                "FAIL",
                "required Check GREEN is unresolved",
            ),
            ("mechanical", "FAILED", "invalid Result for Check GREEN"),
        )
        for index, (kind, green, diagnostic) in enumerate(cases, start=1):
            with (
                self.subTest(kind=kind, green=green),
                tempfile.TemporaryDirectory() as directory,
            ):
                specs = Path(directory) / "docs/03.specs"
                self.write_task(
                    specs / f"{index:04d}-case/tasks/tsk-{index:04d}-case.md",
                    task_id=f"TSK-{index:04d}",
                    kind=kind,
                    red="NOT_APPLICABLE" if kind != "behavior" else "FAIL",
                    green=green,
                )

                result = run_tdd_fixture(
                    [
                        sys.executable,
                        str(READINESS_VALIDATOR),
                        "tdd-coverage",
                        "--fail-on-missing",
                        "--tasks-dir",
                        str(specs),
                    ],
                    cwd=ROOT,
                )

            self.assertNotEqual(0, result.returncode)
            self.assertIn(diagnostic, result.stderr)

    def test_refactor_review_rejects_explicit_noncompletion_only_in_its_clause(
        self,
    ) -> None:
        noncompletion = (
            "REFACTOR: NOT RUN.",
            "REFACTOR was NOT RUN.",
            "REFACTOR PENDING.",
            "REFACTOR SKIPPED.",
            "REFACTOR UNAVAILABLE.",
            "REFACTOR NOT_APPLICABLE.",
            "REFACTOR review FAILED.",
            "REFACTOR review ERROR.",
            "REFACTOR was\nNOT RUN.",
            "REFACTOR review:\nPENDING.",
        )
        for review in noncompletion:
            with (
                self.subTest(review=review),
                tempfile.TemporaryDirectory() as directory,
            ):
                specs = Path(directory) / "docs/03.specs"
                self.write_task(
                    specs / "0001-case/tasks/tsk-0001-case.md",
                    task_id="TSK-0001",
                    review=review,
                )

                result = run_tdd_fixture(
                    [
                        sys.executable,
                        str(READINESS_VALIDATOR),
                        "tdd-coverage",
                        "--fail-on-missing",
                        "--tasks-dir",
                        str(specs),
                    ],
                    cwd=ROOT,
                )

            self.assertNotEqual(0, result.returncode)
            self.assertIn("missing explicit REFACTOR review", result.stderr)

        with tempfile.TemporaryDirectory() as directory:
            specs = Path(directory) / "docs/03.specs"
            self.write_task(
                specs / "0001-case/tasks/tsk-0001-case.md",
                task_id="TSK-0001",
                review=(
                    "REFACTOR review found no remaining issue. "
                    "Native permission enforcement was NOT RUN."
                ),
            )

            valid = run_tdd_fixture(
                [
                    sys.executable,
                    str(READINESS_VALIDATOR),
                    "tdd-coverage",
                    "--fail-on-missing",
                    "--tasks-dir",
                    str(specs),
                ],
                cwd=ROOT,
            )

        self.assertEqual(0, valid.returncode, valid.stdout + valid.stderr)


class DesignInitializationTests(unittest.TestCase):
    def test_full_profile_owns_design_initialization_once(self) -> None:
        self.assertNotIn("design-initialization", validation_profile_members("fast"))
        self.assertEqual(
            1,
            validation_profile_members("full").count("design-initialization"),
        )
        self.assertEqual(
            (
                "python3",
                "scripts/validation/readiness.py",
                "design-initialization",
            ),
            profile_authority.LEAVES["design-initialization"].argv,
        )

    def make_fixture(
        self,
        root: Path,
        *,
        mode: str,
        design: str,
        frontend_spec: bool,
    ) -> None:
        # Copy whole module directories rather than a hand-listed set, so a
        # validator that gains a sibling module keeps working here.
        shutil.copytree(
            ROOT / "scripts/lib",
            root / "scripts/lib",
            dirs_exist_ok=True,
        )
        validation = root / "scripts/validation"
        validation.mkdir(parents=True, exist_ok=True)
        for source in sorted((ROOT / "scripts/validation").glob("*.py")):
            shutil.copy2(source, validation / source.name)
        write_identity(
            root,
            mode=mode,
            project_name="Project-Template" if mode == "template" else "Derived",
        )
        (root / "DESIGN.md").write_text(design, encoding="utf-8")
        specs = root / "docs/03.specs/0001-ui-fixture"
        specs.mkdir(parents=True)
        if frontend_spec:
            (specs / "feature.md").write_text(
                "# Feature\n\n## Frontend Design Contract\n", encoding="utf-8"
            )
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)

    def test_template_identity_skips_design_initialization(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_fixture(
                root,
                mode="template",
                design="version: ready\nname: already-ready\n",
                frontend_spec=True,
            )
            result = run(
                [
                    sys.executable,
                    str(root / DESIGN_VALIDATOR.relative_to(ROOT)),
                    "design-initialization",
                ],
                cwd=root,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_derived_non_ui_workspace_does_not_use_design_as_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_fixture(
                root,
                mode="derived",
                design="version: <string>\nname: <string>\n",
                frontend_spec=False,
            )
            result = run(
                [
                    sys.executable,
                    str(root / DESIGN_VALIDATOR.relative_to(ROOT)),
                    "design-initialization",
                ],
                cwd=root,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_derived_ui_workspace_enforces_only_design_token_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_fixture(
                root,
                mode="derived",
                design="version: <string>\nname: <string>\nprimary-base\n",
                frontend_spec=True,
            )
            result = run(
                [
                    sys.executable,
                    str(root / DESIGN_VALIDATOR.relative_to(ROOT)),
                    "design-initialization",
                ],
                cwd=root,
            )
            self.assertNotEqual(0, result.returncode)

        initialized = """version: 1.0.0
name: Derived UI
primary-base: '#123456'
surface-base: '#ffffff'
text-primary: '#111111'
body-md: 1rem
heading-md: 1.5rem
button-primary: primary-base
fontFamily: system-ui
"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_fixture(
                root,
                mode="derived",
                design=initialized,
                frontend_spec=True,
            )
            result = run(
                [
                    sys.executable,
                    str(root / DESIGN_VALIDATOR.relative_to(ROOT)),
                    "design-initialization",
                ],
                cwd=root,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
