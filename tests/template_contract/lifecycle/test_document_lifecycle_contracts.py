#!/usr/bin/env python3
"""Verify the lifecycle runtime surface and the declared lifecycle itself."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import re
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests.template_contract.support.lifecycle_support import *  # noqa: F401,F403
from tests.template_contract.support.legacy_registry import generation_four_registry
from tests.template_contract.lifecycle.test_p03_execution_proof import _candidate_six


def _seed_generation_four_registry(root: _Path) -> None:
    """Give a synthetic legacy package its real retained Registry contract."""

    source = generation_four_registry(ROOT).encode("utf-8")
    target = root / "docs/99.templates/registry.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source)


class LifecycleRuntimeSurfaceTests(LifecycleContractTestsBase):
    def test_root_readme_responsibilities_use_current_spec_and_archive_terms(
        self,
    ) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")

        def responsibility_cell(path: str) -> str:
            prefix = f"| `{path}` |"
            rows = tuple(
                line for line in readme.splitlines() if line.startswith(prefix)
            )
            self.assertEqual(1, len(rows), f"README responsibility row: {path}")
            return rows[0].removeprefix(prefix).removesuffix("|").strip()

        spec_responsibility = responsibility_cell("docs/03.specs/")
        spec_semantics = re.compile(
            r"(?<![0-9A-Za-z가-힣_])Spec[ \t]+Package와[ \t]+그[ \t]+안의"
            r"[ \t]+Spec,[ \t]+Plan,[ \t]+Task(?![0-9A-Za-z가-힣_])"
        )
        self.assertRegex(spec_responsibility, spec_semantics)
        self.assertIsNone(
            spec_semantics.search("Spec Package-like Spec-like Plan-like Task-like")
        )
        retired_identity = re.compile(
            r"(?<![A-Za-z0-9_])(?:manifests?|change[- ]packages?)"
            r"(?![A-Za-z0-9_])",
            re.IGNORECASE,
        )
        self.assertIsNone(
            retired_identity.search(spec_responsibility),
            "Stage 03 current responsibility must use Spec Package identity",
        )

        archive_responsibility = responsibility_cell("docs/98.archive/")
        archive_semantics = (
            (
                "non-current evidence",
                re.compile(
                    r"(?<![0-9A-Za-z가-힣_])비현재[ \t]+증거(?:와)?(?![0-9A-Za-z가-힣_])"
                ),
            ),
            (
                "frozen body retention",
                re.compile(
                    r"(?<![0-9A-Za-z가-힣_])동결[ \t]+원문(?:과)?(?![0-9A-Za-z가-힣_])"
                ),
            ),
            (
                "metadata-only disposition records",
                re.compile(
                    r"(?<![0-9A-Za-z_])metadata-only[ \t]+기록(?:의)?(?![0-9A-Za-z가-힣_])"
                ),
            ),
        )
        archive_decoys = (
            "예외적·최소 Archive route disposition과 필요한 경우의 최소 Tombstone; "
            "원문 body는 Git history로 복구",
            "비현재성 증거 비동결 원문 nonmetadata-only 기록",
        )
        for responsibility, pattern in archive_semantics:
            with self.subTest(responsibility=responsibility):
                self.assertRegex(archive_responsibility, pattern)
                for decoy in archive_decoys:
                    self.assertIsNone(pattern.search(decoy), decoy)


class EffectiveTaskTests(unittest.TestCase):
    def test_additive_authority_rejects_missing_parent_or_reissued_task(self) -> None:
        from scripts.lib.task_effective import _authority_changed_since_task

        for missing_kind in ("spec", "plan", "historical_plan", "existing_task"):
            with (
                self.subTest(missing_kind=missing_kind),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = _Path(directory)
                package = root / "docs/03.specs/0001-example"
                tasks = package / "tasks"
                tasks.mkdir(parents=True)
                registry = root / "docs/99.templates/registry.json"
                registry.parent.mkdir(parents=True)
                baseline = generation_four_registry(ROOT)
                registry.write_text(baseline, encoding="utf-8")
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
                        "generation four",
                    ],
                    cwd=root,
                    check=True,
                )
                spec = package / "spec.md"
                plan = package / "plan.md"
                old_task = tasks / "tsk-0001-work.md"
                new_task = tasks / "tsk-0002-extension.md"
                spec_identity = (
                    "" if missing_kind == "spec" else 'artifact_id: "SPEC-0001"\n'
                )
                plan_identity = (
                    ""
                    if missing_kind == "plan"
                    else 'artifact_id: "SPEC-0001-PLAN-0001"\n'
                )
                spec_source = (
                    f'---\ntype: "sdlc/spec"\n{spec_identity}status: "approved"\n---\n'
                    "## Scope\nExisting scope.\n## Contracts\nExisting contract.\n"
                    "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                    "| --- | --- | --- |\n| AC-1 | Existing work | Existing proof |\n"
                )
                plan_source = (
                    f'---\ntype: "sdlc/plan"\n{plan_identity}'
                    'parent_ids: ["SPEC-0001"]\nstatus: "approved"\n---\n'
                    "## Scope\nExisting plan scope.\n## Global Constraints\nExisting constraint.\n"
                    "## Work Units\n"
                    "| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n"
                    "| --- | --- | --- | --- | --- | --- |\n"
                    "| WU-1 | AC-1 | Existing | None | [Task 1](tasks/tsk-0001-work.md) | Existing check |\n"
                )
                spec.write_text(spec_source, encoding="utf-8")
                if missing_kind != "historical_plan":
                    plan.write_text(plan_source, encoding="utf-8")
                old_task.write_text(
                    '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
                    'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n',
                    encoding="utf-8",
                )
                if missing_kind == "existing_task":
                    new_task.write_text(
                        '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0002"\n'
                        'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "draft"\n---\n',
                        encoding="utf-8",
                    )
                registry.write_text(_candidate_six(baseline), encoding="utf-8")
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
                        "prior proof",
                    ],
                    cwd=root,
                    check=True,
                )
                extension = (
                    "Prospective AC-2 / WU-2 belongs to SPEC-0001-TSK-0002; "
                    "completed Task 1 remains historical.\n"
                )
                spec.write_text(
                    spec_source.replace("## Contracts", extension + "## Contracts")
                    + "| AC-2 | New work | New proof |\n",
                    encoding="utf-8",
                )
                plan.write_text(
                    plan_source.replace(
                        "## Global Constraints", extension + "## Global Constraints"
                    )
                    + "| WU-2 | AC-2 | New | WU-1 | [Task 2](tasks/tsk-0002-extension.md) | New check |\n",
                    encoding="utf-8",
                )
                new_task.write_text(
                    '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0002"\n'
                    'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "in-progress"\n'
                    'initial_authorization: "SPEC-0001-TSK-0002"\n---\n'
                    "## Authorization and Inputs\nAuthenticated user instruction "
                    "prospectively authorizes WU-2 / AC-2.\n",
                    encoding="utf-8",
                )
                self.assertTrue(
                    _authority_changed_since_task(root, spec, old_task),
                    "missing parent identity cannot preserve completed Task proof",
                )
                self.assertTrue(
                    _authority_changed_since_task(root, plan, old_task),
                    "missing parent identity cannot preserve completed Task proof",
                )

    def test_approved_additive_authority_keeps_prior_task_proof_scoped(self) -> None:
        from scripts.lib.task_effective import _authority_changed_since_task
        from scripts.lib.task_proof import _generation_for_task

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            package = root / "docs/03.specs/0001-example"
            tasks = package / "tasks"
            tasks.mkdir(parents=True)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline_registry = generation_four_registry(ROOT)
            registry.write_text(baseline_registry, encoding="utf-8")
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
                    "generation four baseline",
                ],
                cwd=root,
                check=True,
            )
            spec = package / "spec.md"
            plan = package / "plan.md"
            old_task = tasks / "tsk-0001-work.md"
            new_task = tasks / "tsk-0002-extension.md"
            spec_source = (
                '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0001"\n'
                'status: "approved"\n---\n'
                "## Scope\nExisting scope remains approved.\n"
                "## Contracts\nExisting contract remains binding.\n"
                "## Acceptance Criteria\n"
                "| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
                "| AC-1 | Existing feature | Existing proof |\n"
            )
            plan_source = (
                '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0001-PLAN-0001"\n'
                'parent_ids: ["SPEC-0001"]\nstatus: "approved"\n---\n'
                "## Scope\nExisting plan scope remains approved.\n"
                "## Global Constraints\nExisting constraint remains binding.\n"
                "## Work Units\n"
                "| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                "| WU-1 | AC-1 | Existing work | None | [Task 1](tasks/tsk-0001-work.md) | Existing check |\n"
            )
            spec.write_text(spec_source, encoding="utf-8")
            plan.write_text(plan_source, encoding="utf-8")
            registry.write_text(_candidate_six(baseline_registry), encoding="utf-8")
            old_task.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n'
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                "| --- | --- | --- |\n| AC-1 | Existing feature | accepted |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n"
                "| --- | --- |\n| AC-1 | Existing check |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n| Existing check | fixture | PASS | exit 0 |\n",
                encoding="utf-8",
            )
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
                    "completed prior task",
                ],
                cwd=root,
                check=True,
            )
            added_scope = (
                "Prospective AC-2 / WU-2 belongs to SPEC-0001-TSK-0002; "
                "completed Task 1 remains historical.\n"
            )
            spec_extended = (
                spec_source.replace("## Contracts", added_scope + "## Contracts")
                + "| AC-2 | New feature | New proof |\n"
            )
            plan_extended = plan_source.replace(
                "## Global Constraints", added_scope + "## Global Constraints"
            ) + (
                "| WU-2 | AC-2 | New work | WU-1 | "
                "[Task 2](tasks/tsk-0002-extension.md) | New check |\n"
            )
            new_task_source = (
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0002"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "in-progress"\n'
                'initial_authorization: "SPEC-0001-TSK-0002"\n---\n'
                "## Authorization and Inputs\n"
                "Authenticated user instruction prospectively authorizes "
                "WU-2 / AC-2; completed Task 1 remains historical.\n"
            )
            spec.write_text(spec_extended, encoding="utf-8")
            plan.write_text(plan_extended, encoding="utf-8")
            new_task.write_text(new_task_source, encoding="utf-8")
            self.assertEqual("6.0.0", _generation_for_task(root, old_task))

            def changed(authority: _Path) -> bool:
                return _authority_changed_since_task(root, authority, old_task)

            self.assertFalse(changed(spec), "new AC must not reopen completed Task 1")
            self.assertFalse(changed(plan), "new WU must not reopen completed Task 1")

            spaced_parent = new_task_source.replace(
                'parent_ids: ["SPEC-0001-PLAN-0001"]',
                'parent_ids: [ "SPEC-0001-PLAN-0001" ]',
            )
            new_task.write_text(spaced_parent, encoding="utf-8")
            for authority in (spec, plan):
                with self.subTest(
                    case="equivalent parent JSON", authority=authority.name
                ):
                    self.assertFalse(
                        changed(authority), "equivalent JSON spacing keeps Task parent"
                    )
            new_task.write_text(new_task_source, encoding="utf-8")

            two_paragraph_scope = (
                "Prospective AC-2 / WU-2 belongs to SPEC-0001-TSK-0002.\n\n"
                "Completed Task 1 remains historical.\n"
            )
            spec.write_text(
                spec_extended.replace(added_scope, two_paragraph_scope),
                encoding="utf-8",
            )
            plan.write_text(
                plan_extended.replace(added_scope, two_paragraph_scope),
                encoding="utf-8",
            )
            self.assertFalse(
                changed(spec),
                "separate prospective and historical paragraphs remain scoped",
            )
            self.assertFalse(
                changed(plan),
                "separate prospective and historical paragraphs remain scoped",
            )
            spec.write_text(spec_extended, encoding="utf-8")
            plan.write_text(plan_extended, encoding="utf-8")

            for case, path, candidate in (
                (
                    "old AC edited",
                    spec,
                    spec_extended.replace("Existing feature", "Revised feature"),
                ),
                (
                    "old WU edited",
                    plan,
                    plan_extended.replace("Existing work", "Revised work"),
                ),
                (
                    "old scope edited",
                    spec,
                    spec_extended.replace("Existing scope", "Revised scope"),
                ),
                (
                    "old plan scope edited",
                    plan,
                    plan_extended.replace("Existing plan scope", "Revised plan scope"),
                ),
                (
                    "unbound spec scope append",
                    spec,
                    spec_extended.replace(added_scope, "Unrelated new work.\n"),
                ),
                (
                    "unbound plan scope append",
                    plan,
                    plan_extended.replace(added_scope, "Unrelated new work.\n"),
                ),
                (
                    "contract edited",
                    spec,
                    spec_extended.replace("Existing contract", "Revised contract"),
                ),
                (
                    "malformed acceptance table",
                    spec,
                    spec_extended.replace(
                        "| ID | Criterion | Acceptance |", "| ID | Unknown |"
                    ),
                ),
                (
                    "no new acceptance criterion",
                    spec,
                    spec_extended.replace("| AC-2 | New feature | New proof |\n", ""),
                ),
                (
                    "incomplete acceptance assignment",
                    spec,
                    spec_extended + "| AC-3 | Another new feature | Another proof |\n",
                ),
                (
                    "global constraint edited",
                    plan,
                    plan_extended.replace("Existing constraint", "Revised constraint"),
                ),
                (
                    "global constraint section removed",
                    plan,
                    plan_extended.replace(
                        "## Global Constraints\nExisting constraint remains binding.\n",
                        "",
                    ),
                ),
                (
                    "no new work unit",
                    plan,
                    plan_extended.replace(
                        "| WU-2 | AC-2 | New work | WU-1 | "
                        "[Task 2](tasks/tsk-0002-extension.md) | New check |\n",
                        "",
                    ),
                ),
                (
                    "work unit lacks new criterion",
                    plan,
                    plan_extended.replace("| WU-2 | AC-2 |", "| WU-2 | AC-1 |"),
                ),
                (
                    "unbound new Task link",
                    plan,
                    plan_extended.replace(
                        "[Task 2](tasks/tsk-0002-extension.md)",
                        "[Task 2](../tsk-0002-extension.md)",
                    ),
                ),
                (
                    "malformed Plan frontmatter",
                    plan,
                    plan_extended.replace('type: "sdlc/plan"', "type: ["),
                ),
                (
                    "missing Plan parent",
                    plan,
                    plan_extended.replace('parent_ids: ["SPEC-0001"]\n', ""),
                ),
                (
                    "spec no longer approved",
                    spec,
                    spec_extended.replace(
                        'status: "approved"', 'status: "in-progress"'
                    ),
                ),
                (
                    "plan no longer approved",
                    plan,
                    plan_extended.replace(
                        'status: "approved"', 'status: "in-progress"'
                    ),
                ),
                (
                    "plan parent changed",
                    plan,
                    plan_extended.replace(
                        'parent_ids: ["SPEC-0001"]', 'parent_ids: ["SPEC-0002"]'
                    ),
                ),
            ):
                with self.subTest(case=case):
                    original = path.read_text(encoding="utf-8")
                    path.write_text(candidate, encoding="utf-8")
                    self.assertTrue(changed(path))
                    if path == plan:
                        self.assertTrue(changed(spec))
                    path.write_text(original, encoding="utf-8")

            plan.unlink()
            self.assertTrue(changed(spec), "missing Plan cannot preserve old proof")
            plan.write_text(plan_extended, encoding="utf-8")

            new_task.unlink()
            self.assertTrue(changed(spec), "unissued Task cannot preserve old proof")
            self.assertTrue(changed(plan), "unissued Task cannot preserve old proof")
            for case, candidate in (
                (
                    "missing authorization marker",
                    new_task_source.replace(
                        'initial_authorization: "SPEC-0001-TSK-0002"\n', ""
                    ),
                ),
                (
                    "missing authorization receipt",
                    new_task_source.replace(
                        "prospectively authorizes", "does not authorize"
                    ),
                ),
                ("missing new AC binding", new_task_source.replace("AC-2", "AC-3")),
                ("missing new WU binding", new_task_source.replace("WU-2", "WU-3")),
                (
                    "wrong new Task identity",
                    new_task_source.replace(
                        'artifact_id: "SPEC-0001-TSK-0002"',
                        'artifact_id: "SPEC-0001-TSK-0003"',
                    ),
                ),
                (
                    "wrong new Task parent",
                    new_task_source.replace(
                        'parent_ids: ["SPEC-0001-PLAN-0001"]',
                        'parent_ids: ["SPEC-0002-PLAN-0001"]',
                    ),
                ),
                (
                    "malformed new Task",
                    new_task_source.replace('type: "sdlc/task"', "type: ["),
                ),
                (
                    "invalid parent JSON",
                    new_task_source.replace(
                        'parent_ids: ["SPEC-0001-PLAN-0001"]',
                        "parent_ids: malformed-json",
                    ),
                ),
            ):
                with self.subTest(case=case):
                    new_task.write_text(candidate, encoding="utf-8")
                    self.assertTrue(changed(spec))
                    self.assertTrue(changed(plan))

            new_task.write_text(new_task_source, encoding="utf-8")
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
                    "authorized extension",
                ],
                cwd=root,
                check=True,
            )
            pinned_revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            alternate = tasks / "tsk-0003-live-decoy.md"
            alternate.write_text(new_task_source, encoding="utf-8")
            new_task.unlink()
            new_task.symlink_to(alternate.name)
            self.assertTrue(
                changed(spec), "live symlink cannot issue an extension Task"
            )
            self.assertTrue(
                changed(plan), "live symlink cannot issue an extension Task"
            )
            for authority in (spec, plan):
                with self.subTest(case="pinned regular Task", authority=authority.name):
                    self.assertFalse(
                        _authority_changed_since_task(
                            root, authority, old_task, revision=pinned_revision
                        ),
                        "pinned regular Task proof must ignore a later live symlink",
                    )

            spec.unlink()
            subprocess.run(
                ["git", "add", "-u", "--", spec.relative_to(root).as_posix()],
                cwd=root,
                check=True,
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
                    "remove pinned Spec authority",
                ],
                cwd=root,
                check=True,
            )
            removed_revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            self.assertTrue(
                _authority_changed_since_task(
                    root, spec, old_task, revision=removed_revision
                ),
                "pinned revision without the prior Spec authority fails closed",
            )

            with tempfile.TemporaryDirectory() as older_directory:
                older_root = _Path(older_directory)
                older_package = older_root / "docs/03.specs/0001-example"
                older_tasks = older_package / "tasks"
                older_tasks.mkdir(parents=True)
                older_spec = older_package / "spec.md"
                older_plan = older_package / "plan.md"
                older_task = older_tasks / "tsk-0001-work.md"
                older_new_task = older_tasks / "tsk-0002-extension.md"
                older_registry = older_root / "docs/99.templates/registry.json"
                older_registry.parent.mkdir(parents=True)
                older_registry.write_text(
                    json.dumps(
                        {**json.loads(baseline_registry), "schema_version": "5.0.0"}
                    ),
                    encoding="utf-8",
                )
                older_spec.write_text(spec_source, encoding="utf-8")
                older_plan.write_text(plan_source, encoding="utf-8")
                older_task.write_text(
                    old_task.read_text(encoding="utf-8"), encoding="utf-8"
                )
                subprocess.run(["git", "init", "-q"], cwd=older_root, check=True)
                subprocess.run(["git", "add", "."], cwd=older_root, check=True)
                subprocess.run(
                    [
                        "git",
                        "-c",
                        "user.name=Fixture",
                        "-c",
                        "user.email=fixture@example.test",
                        "commit",
                        "-qm",
                        "generation five completed task",
                    ],
                    cwd=older_root,
                    check=True,
                )
                older_spec.write_text(spec_extended, encoding="utf-8")
                older_plan.write_text(plan_extended, encoding="utf-8")
                older_new_task.write_text(new_task_source, encoding="utf-8")
                self.assertNotEqual(
                    "6.0.0", _generation_for_task(older_root, older_task)
                )
                self.assertTrue(
                    _authority_changed_since_task(older_root, older_spec, older_task),
                    "generation five must retain strict Spec authority comparison",
                )
                self.assertTrue(
                    _authority_changed_since_task(older_root, older_plan, older_task),
                    "generation five must retain strict Plan authority comparison",
                )

    def test_duplicate_review_completion_section_cannot_hide_resolution(self) -> None:
        from scripts.lib.task_effective import effective_task

        source = (
            '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
            'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n'
            "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
            "| AC-1 | Preserve the outcome. | accepted |\n"
            "## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n| AC-1 | Proof |\n"
            "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n| Proof | check | PASS | exit 0 |\n"
            "| Independent review | reviewer | PASS | reviewed |\n"
        )
        self.assertTrue(effective_task(source).complete)
        repeated = source + (
            "## Review and Completion\n| Failed Check | Resolution Check | Input/Scope |\n"
            "| --- | --- | --- |\n| None | None | AC-1: none |\n"
            "## Review and Completion\n| Failed Check | Resolution Check | Input/Scope |\n"
            "| --- | --- | --- |\n| Proof | Proof | AC-1: false resolution |\n"
        )
        self.assertFalse(effective_task(repeated).valid)

    def test_canonical_long_acceptance_id_is_an_exact_task_obligation(self) -> None:
        from scripts.lib.task_effective import effective_task

        source = (
            '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
            'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n'
            "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
            "| AC-0001-001 | Preserve the outcome. | accepted |\n"
            "## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n"
            "| AC-0001-001 | Proof |\n"
            "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n| Proof | check | PASS | exit 0 |\n"
            "| Independent review | reviewer | PASS | reviewed |\n"
        )
        self.assertTrue(effective_task(source).complete)
        self.assertFalse(
            effective_task(
                source.replace("AC-0001-001 | Proof", "AC-0001-002 | Proof")
            ).valid
        )

    def test_historical_package_reads_exact_source_revision_after_move(self) -> None:
        from scripts.lib.archive_history import revision_promotion_valid
        from scripts.lib.task_effective import effective_package

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            _seed_generation_four_registry(root)
            package = root / "docs/03.specs/0001-example"
            tasks = package / "tasks"
            tasks.mkdir(parents=True)
            (package / "spec.md").write_text(
                '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0001"\nstatus: "completed"\n---\n'
            )
            (package / "plan.md").write_text(
                '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0001-PLAN-0001"\n'
                'parent_ids: ["SPEC-0001"]\nstatus: "completed"\n---\n'
                "## Promotion\n| Durable contract | Promoted to | Where |\n"
                "| --- | --- | --- |\n| none | none | none |\n"
            )
            task = tasks / "tsk-0001-work.md"
            task.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n'
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                "| --- | --- | --- |\n| AC-1 | Checked source. | accepted |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n"
                "| AC-1 | Source check |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n| Source check | fixture | PASS | exit 0 |\n"
                "| Independent review | reviewer | PASS | reviewed source |\n"
            )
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
                    "source",
                ],
                cwd=root,
                check=True,
            )
            revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            promotion = revision_promotion_valid(
                root, revision, "docs/03.specs/0001-example/plan.md"
            )
            self.assertTrue(promotion)
            self.assertEqual(
                (True, ()),
                effective_package(
                    root, package, promotion_valid=promotion, revision=revision
                ),
            )
            passing_source = task.read_text(encoding="utf-8")
            task.write_text(
                passing_source.replace(
                    "| Source check | fixture | PASS |",
                    "| Source check | fixture | FAIL |",
                ),
                encoding="utf-8",
            )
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
                    "failed source",
                ],
                cwd=root,
                check=True,
            )
            failed_revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            failed, issues = effective_package(
                root, package, promotion_valid=promotion, revision=failed_revision
            )
            self.assertFalse(failed)
            self.assertTrue(issues)
            retained = root / "docs/98.archive/completed/0001-example"
            retained.parent.mkdir(parents=True)
            package.rename(retained)
            self.assertFalse(task.exists())
            (retained / "tasks/tsk-0001-work.md").write_text(
                passing_source, encoding="utf-8"
            )
            self.assertEqual(
                (True, ()),
                effective_package(
                    root, package, promotion_valid=promotion, revision=revision
                ),
            )
            self.assertFalse(
                effective_package(
                    root, package, promotion_valid=promotion, revision=failed_revision
                )[0]
            )
            package.symlink_to(retained, target_is_directory=True)
            self.assertEqual(
                (True, ()),
                effective_package(
                    root, package, promotion_valid=promotion, revision=revision
                ),
            )
            self.assertFalse(
                effective_package(root, package, promotion_valid=promotion)[0]
            )

    def test_new_work_unit_keeps_unchanged_issued_task_proof(self) -> None:
        from scripts.lib.task_effective import _work_units_changed

        header = "## Work Units\n| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n| --- | --- | --- | --- | --- | --- |\n"
        first = "| WU-1 | AC-1 | Original work | ready | [TSK-0001](tasks/tsk-0001.md) | Check A |\n"
        second = "| WU-2 | AC-2 | New work | ready | [TSK-0002](tasks/tsk-0002.md) | Check B |\n"
        self.assertFalse(_work_units_changed(header + first, header + first + second))
        self.assertTrue(
            _work_units_changed(
                header + first, header + first.replace("Original work", "Changed work")
            )
        )

    def test_legacy_work_unit_projection_preserves_assignment_and_inputs(self) -> None:
        from scripts.lib.task_effective import _work_units_changed

        old = (
            "## Work Units\n| Work unit | Ordered change | Inputs | Acceptance evidence |\n"
            "| --- | --- | --- | --- |\n"
            "| [Task 1](tasks/tsk-0001-work.md) | Implement work | Source and rules | AC-0146-01 |\n"
        )
        new = (
            "## Work Units\n| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| Work | AC-0146-01 | Implement work. Inputs: Source and rules. | source read | "
            "[Task 1](tasks/tsk-0001-work.md) | Existing check |\n"
        )
        self.assertFalse(_work_units_changed(old, new))
        for altered in (
            new.replace("AC-0146-01", "AC-0146-02"),
            new.replace("tsk-0001-work.md", "tsk-0002-work.md"),
            new.replace("Source and rules", "Different input"),
        ):
            self.assertTrue(_work_units_changed(old, altered))

    def test_qualified_resolution_uses_approval_revision_not_later_worktree(
        self,
    ) -> None:
        from scripts.lib.task_effective import _qualified_resolution, effective_task

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            task_dir = root / "docs/03.specs/0146-sample/tasks"
            task_dir.mkdir(parents=True)
            current = task_dir / "tsk-0001-first.md"
            source = task_dir / "tsk-0003-later.md"
            current.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0146-TSK-0001"\n---\n'
            )
            (task_dir.parent / "spec.md").write_text(
                '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0146"\n---\n'
            )
            (task_dir.parent / "plan.md").write_text(
                '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0146-PLAN-0001"\nparent_ids: ["SPEC-0146"]\n---\n'
            )
            source.write_text("""---
type: "sdlc/task"
artifact_id: "SPEC-0146-TSK-0003"
parent_ids: ["SPEC-0146-PLAN-0001"]
status: "completed"
---
## Acceptance Criteria
| ID | Criterion | Acceptance |
| --- | --- | --- |
| AC-1 | Check current readiness and links. | accepted |
## Acceptance Evidence
| Acceptance | Checks |
| --- | --- |
| AC-1 | Current readiness and links |
## Verification Evidence
| Check | Command or review | Result | Evidence |
| --- | --- | --- | --- |
| Current readiness and links | candidate | PASS | exit 0 |
""")
            _seed_generation_four_registry(root)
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
                    "approval",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            approved_source = source.read_text()
            current.write_text("""---
type: "sdlc/task"
artifact_id: "SPEC-0146-TSK-0001"
parent_ids: ["SPEC-0146-PLAN-0001"]
---
## Execution Items
| Item | Work | State | Acceptance | Evidence |
| --- | --- | --- | --- | --- |
| ITEM-0001 | First | completed | AC-1 | Check A |
| ITEM-0002 | Second | completed | AC-2 | Check B |
## Acceptance Criteria
| ID | Criterion | Acceptance |
| --- | --- | --- |
| AC-1 | Repaired candidate. | accepted |
| AC-2 | Local check. | accepted |
## Acceptance Evidence
| Acceptance | Checks |
| --- | --- |
| AC-1 | Check A |
| AC-2 | Check B |
## Verification Evidence
| Check | Command or review | Result | Evidence |
| --- | --- | --- | --- |
| Check A | candidate | FAIL | original failed input |
| Check B | candidate | PASS | exit 0 |
| Independent review | reviewer | PASS | reviewed resolution |
## Review and Completion
| Failed Check | Resolution Check | Input/Scope |
| --- | --- | --- |
| Check A | SPEC-0146-TSK-0003::Current readiness and links | AC-1: same candidate input and tool mode repaired by the source Task. |
""")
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
                    "item completion",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            item_revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            from scripts.lib.task_effective import _task_evidence_revision

            self.assertTrue(
                effective_task(
                    current.read_text(), root=root, path=current, revision=item_revision
                ).complete
            )
            self.assertEqual(
                item_revision, _task_evidence_revision(root, current, item_revision)
            )
            source.write_text(source.read_text().replace("| PASS |", "| FAIL |"))
            reference = "SPEC-0146-TSK-0003::Current readiness and links"
            target = ("docs/03.specs/*/tasks/tsk-*.md",)
            self.assertFalse(
                _qualified_resolution(root, current, reference, targets=target)
            )
            self.assertTrue(
                _qualified_resolution(
                    root, current, reference, revision=revision, targets=target
                )
            )
            self.assertFalse(
                _qualified_resolution(
                    root,
                    current,
                    reference,
                    revision=revision,
                    targets=("docs/other/*",),
                )
            )
            self.assertFalse(
                _qualified_resolution(
                    root,
                    current,
                    "SPEC-0999-TSK-0003::Current readiness and links",
                    revision=revision,
                    targets=target,
                )
            )
            invalid = approved_source.replace(
                'status: "completed"', 'status: "unknown"'
            )
            source.write_text(invalid)
            self.assertFalse(
                _qualified_resolution(root, current, reference, targets=target)
            )
            source.write_text(
                approved_source.replace(
                    'parent_ids: ["SPEC-0146-PLAN-0001"]',
                    'parent_ids: ["SPEC-9999-PLAN-0001"]',
                )
            )
            self.assertFalse(
                _qualified_resolution(root, current, reference, targets=target)
            )
            unbound = approved_source.replace(
                "| AC-1 | Current readiness and links |",
                "| AC-1 | Other passed check |",
            )
            unbound += "| Other passed check | candidate | PASS | exit 0 |\n"
            source.write_text(unbound)
            self.assertFalse(
                _qualified_resolution(root, current, reference, targets=target)
            )
            source.write_text(approved_source)
            retained = root / "docs/98.archive/completed/0146-sample"
            retained.parent.mkdir(parents=True)
            task_dir.parent.rename(retained)
            task_dir.parent.symlink_to(retained, target_is_directory=True)
            self.assertFalse(
                _qualified_resolution(root, current, reference, targets=target)
            )
            self.assertTrue(
                _qualified_resolution(
                    root, current, reference, revision=revision, targets=target
                )
            )

    def test_first_completion_requires_healthy_nonterminal_history(self) -> None:
        from scripts.lib.task_effective import (
            _fresh_task_completion,
            had_retained_execution_start,
        )

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            task = root / "docs/03.specs/0148-sample/tasks/tsk-0001-work.md"
            task.parent.mkdir(parents=True)
            task.write_text('---\nstatus: "in-progress"\n---\n')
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
                    "started",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            task.write_text('---\nstatus: "ready"\n---\n')
            self.assertTrue(had_retained_execution_start(root, task))
            task.write_text('---\nstatus: "completed"\n---\n')
            self.assertTrue(_fresh_task_completion(root, task))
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
                    "finished",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            self.assertFalse(_fresh_task_completion(root, task))

    def test_historical_qualified_source_rejects_symlink_blob(self) -> None:
        from scripts.lib.task_effective import historical_regular_blob

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            task_dir = root / "docs/03.specs/0146-sample/tasks"
            task_dir.mkdir(parents=True)
            source = task_dir / "tsk-0003-source.md"
            target = task_dir / "target.md"
            target.write_text("retained")
            source.symlink_to("target.md")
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
                    "symlink",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            self.assertFalse(
                historical_regular_blob(
                    root, revision, source.relative_to(root).as_posix()
                )
            )
            self.assertTrue(
                historical_regular_blob(
                    root, revision, target.relative_to(root).as_posix()
                )
            )

    def test_items_and_acceptance_reject_unresolved_required_check(self) -> None:
        from scripts.lib.task_effective import effective_task

        source = """---
artifact_id: "SPEC-0148-TSK-0001"
---
## Execution Items
| Item | Work | State | Acceptance | Evidence |
| --- | --- | --- | --- | --- |
| ITEM-0001 | First work | completed | AC-1 | Check A |
| ITEM-0002 | Second work | completed | AC-1 | Check A |
## Acceptance Criteria
| ID | Criterion | Acceptance |
| --- | --- | --- |
| AC-1 | Both items work. | accepted |
## Acceptance Evidence
| Acceptance | Checks |
| --- | --- |
| AC-1 | Check A |
## Verification Evidence
| Check | Command or review | Result | Evidence |
| --- | --- | --- | --- |
| Check A | `true` | PASS | exit 0 |
| Check B | `true` | FAIL | exit 1 |
"""
        task = effective_task(source)
        self.assertEqual("completed", task.state)
        self.assertFalse(task.complete)
        self.assertTrue(any("Check B" in issue for issue in task.issues))
        for pending in ("NOT_RUN", "DEFER"):
            with self.subTest(unmapped_result=pending):
                candidate = source.replace(
                    "| Check B | `true` | FAIL |", f"| Check B | `true` | {pending} |"
                )
                self.assertFalse(effective_task(candidate).complete)
        mapped_na = source.replace(
            "| Check A | `true` | PASS |", "| Check A | `true` | NOT_APPLICABLE |"
        )
        self.assertFalse(effective_task(mapped_na).complete)
        self.assertFalse(
            effective_task(
                source.replace(
                    "| Check A | `true` | PASS |", "| Check A | `true` | NOT_RUN |"
                )
            ).complete
        )
        unrelated_command = source.replace(
            "| Check B | `true` | FAIL |", "| Check B | `other` | FAIL |"
        )
        self.assertFalse(effective_task(unrelated_command).complete)
        resolved = (
            unrelated_command.replace(
                "| Check A | `true` | PASS | exit 0 |\n| Check B | `other` | FAIL | exit 1 |",
                "| Check B | `other` | FAIL | exit 1 |\n| Check A | `true` | PASS | exit 0 |",
            )
            + "\n## Review and Completion\n| Failed Check | Resolution Check | Input/Scope |\n| --- | --- | --- |\n| Check B | Check A | AC-1: same affected input and tool mode |\n"
        )
        self.assertTrue(effective_task(resolved).complete)
        unrelated_item_check = source.replace(
            "completed | AC-1 | Check A |", "completed | AC-1 | Check B |", 2
        )
        unrelated_item_check = unrelated_item_check.replace(
            "| Check A | `true` | PASS |", "| Check A | `true` | FAIL |"
        ).replace("| Check B | `true` | FAIL |", "| Check B | `other` | PASS |")
        unrelated_item_check = unrelated_item_check.replace(
            "| ITEM-0002 | Second work | completed |",
            "| ITEM-0002 | Second work | in-progress |",
        )
        self.assertEqual("unavailable", effective_task(unrelated_item_check).state)
        self.assertEqual(
            "unavailable",
            effective_task(
                source.replace(
                    'artifact_id: "SPEC-0148-TSK-0001"',
                    'artifact_id: "SPEC-0148-TSK-0001"\nstatus: ""',
                )
            ).state,
        )
        self.assertEqual(
            "unavailable",
            effective_task(
                source
                + "\n## Acceptance Evidence\n\n| Acceptance | Checks |\n| --- | --- |\n| AC-1 | Check A |\n"
            ).state,
        )
        self.assertEqual(
            "unavailable",
            effective_task(
                source.replace(
                    "## Acceptance Criteria",
                    "\n| ITEM-0003 | Third work | draft | AC-1 | Check A |\n## Acceptance Criteria",
                )
            ).state,
        )
        self.assertEqual(
            "unavailable",
            effective_task(
                source.replace(
                    "| AC-1 | Both items work. | accepted |",
                    "| AC-1 | Both items work. | accepted |\n- [ ] AC-X: Missing local ID.",
                )
            ).state,
        )
        self.assertEqual(
            "unavailable",
            effective_task(source.replace("| ITEM-0002 |", "| ITEM-0001 |")).state,
        )
        nested = source.replace(
            "| Check B | `true` | FAIL | exit 1 |",
            "### Additional required check\n\n| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n| Check B | `true` | FAIL | exit 1 |",
        )
        self.assertFalse(effective_task(nested).complete)
        for result in (
            "passive",
            "exit 2; zero diagnostics",
            "exit 0; FAIL required check",
        ):
            with self.subTest(result=result):
                candidate = source.replace(
                    "| Check B | `true` | FAIL |", "| Check B | `true` | PASS |"
                ).replace(
                    "| Check A | `true` | PASS |", f"| Check A | `true` | {result} |"
                )
                self.assertFalse(effective_task(candidate).complete)

    def test_blocked_item_precedes_in_progress_and_cancelled_needs_receipt(
        self,
    ) -> None:
        from scripts.lib.task_effective import effective_task

        source = """---
artifact_id: "SPEC-0148-TSK-0001"
---
## Execution Items
| Item | Work | State | Acceptance | Evidence |
| --- | --- | --- | --- | --- |
| ITEM-0001 | One | blocked | AC-1 | Check A |
| ITEM-0002 | Two | in-progress | AC-1 | Check A |
## Acceptance Criteria
| ID | Criterion | Acceptance |
| --- | --- | --- |
| AC-1 | Work. | pending |
## Acceptance Evidence
| Acceptance | Checks |
| --- | --- |
| AC-1 | Check A |
## Verification Evidence
| Check | Command or review | Result | Evidence |
| --- | --- | --- | --- |
| Check A | command | NOT_RUN | pending |
"""
        self.assertEqual("blocked", effective_task(source).state)
        self.assertEqual(
            "unavailable",
            effective_task(source.replace("| blocked |", "| cancelled |")).state,
        )

    def test_completed_item_task_with_cancelled_item_needs_actual_scope(self) -> None:
        from scripts.lib.task_effective import effective_package, effective_task

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            _seed_generation_four_registry(root)
            package = root / "docs/03.specs/0001-sample"
            tasks = package / "tasks"
            tasks.mkdir(parents=True)
            (package / "spec.md").write_text(
                '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0001"\nstatus: "completed"\n---\n'
            )
            (package / "plan.md").write_text(
                '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0001-PLAN-0001"\nparent_ids: ["SPEC-0001"]\nstatus: "completed"\n---\n'
            )
            task = tasks / "tsk-0001-work.md"
            task.write_text("""---
type: "sdlc/task"
artifact_id: "SPEC-0001-TSK-0001"
parent_ids: ["SPEC-0001-PLAN-0001"]
cancellation: {"reason":"withdrawn","authorization_ref":"docs/03.specs/0001-sample/spec.md","criteria_disposition":"ITEM-0002 AC-2 scope change removes this acceptance"}
---
## Execution Items
| Item | Work | State | Acceptance | Evidence |
| --- | --- | --- | --- | --- |
| ITEM-0001 | Finished | completed | AC-1 | Work check |
| ITEM-0002 | Withdrawn | cancelled | AC-2 | Scope receipt |
## Acceptance Criteria
| ID | Criterion | Acceptance |
| --- | --- | --- |
| AC-1 | Work. | accepted |
| AC-2 | Withdrawn. | not-required |
## Acceptance Evidence
| Acceptance | Checks |
| --- | --- |
| AC-1 | Work check |
| AC-2 | Scope receipt |
## Verification Evidence
| Check | Command or review | Result | Evidence |
| --- | --- | --- | --- |
| Work check | fixture | PASS | exit 0 |
| Scope receipt | reviewer | NOT_APPLICABLE | claimed withdrawal |
| Independent review | reviewer | PASS | reviewed work |
""")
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
                    "source",
                ],
                cwd=root,
                check=True,
            )
            self.assertTrue(effective_task(task.read_text(encoding="utf-8")).complete)
            unrelated_waiver = (
                task.read_text(encoding="utf-8")
                .replace(
                    "| AC-1 | Work. | accepted |", "| AC-1 | Work. | not-required |"
                )
                .replace(
                    "ITEM-0002 AC-2 scope change", "ITEM-0002 AC-1 AC-2 scope change"
                )
            )
            self.assertFalse(effective_task(unrelated_waiver).complete)
            complete, issues = effective_package(root, package, promotion_valid=True)
            self.assertFalse(complete)
            self.assertIn("cancelled Task scope disposition is unavailable", issues)

    def test_changed_approved_acceptance_invalidates_completed_package(self) -> None:
        from scripts.lib.task_effective import effective_package, parent_summary

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            _seed_generation_four_registry(root)
            package = root / "docs/03.specs/0001-sample"
            (package / "tasks").mkdir(parents=True)
            spec = package / "spec.md"
            spec.write_text(
                '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0001"\nstatus: "completed"\n---\n## Scope\n\nOriginal boundary.\n\n## Contracts\n\nOriginal tool mode.\n\n## Acceptance Criteria\n\n- AC-1: Original scope.\n'
            )
            (package / "plan.md").write_text(
                '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0001-PLAN-0001"\nparent_ids: ["SPEC-0001"]\nstatus: "completed"\n---\n## Work Units\n\n| Task | Acceptance |\n| --- | --- |\n| TSK-0001 | AC-1 |\n'
            )
            (package / "tasks/tsk-0001-sample.md").write_text("""---
status: "completed"
type: "sdlc/task"
artifact_id: "SPEC-0001-TSK-0001"
parent_ids: ["SPEC-0001-PLAN-0001"]
---
## Authorization and Inputs
| Input | Required state | Source |
| --- | --- | --- |
| Change kind | documentation | Spec |
## Acceptance Criteria
| ID | Criterion | Acceptance |
| --- | --- | --- |
| AC-1 | Original scope. | accepted |
## Acceptance Evidence
| Acceptance | Checks |
| --- | --- |
| AC-1 | Check A |
## Verification Evidence
| Check | Command or review | Result | Evidence |
| --- | --- | --- | --- |
| Check A | command | PASS | exit 0 |
| Independent review | reviewer | PASS | approved |
""")

            def git(*args: str) -> None:
                subprocess.run(
                    ["git", *args], cwd=root, capture_output=True, check=True
                )

            git("init", "-q")
            git(
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "add",
                ".",
            )
            git(
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "commit",
                "-qm",
                "baseline",
            )
            self.assertEqual(
                (True, ()), effective_package(root, package, promotion_valid=True)
            )
            source_revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            self.assertEqual(
                (True, ()),
                effective_package(
                    root, package, promotion_valid=True, revision=source_revision
                ),
            )
            self.assertEqual(
                ("completed", ()),
                parent_summary(
                    root,
                    package,
                    current=("completed", "completed"),
                    promotion_valid=True,
                ),
            )
            self.assertEqual(
                ("superseded", ()),
                parent_summary(
                    root,
                    package,
                    current=("superseded", "superseded"),
                    promotion_valid=True,
                ),
            )
            self.assertIsNone(
                parent_summary(
                    root,
                    package,
                    current=("cancelled", "cancelled"),
                    promotion_valid=True,
                )[0]
            )
            self.assertIsNone(
                parent_summary(
                    root, package, current=("unknown", "unknown"), promotion_valid=True
                )[0]
            )
            real_run = subprocess.run

            def shallow_run(args, *positional, **keyword):
                if args[:3] == ["git", "rev-parse", "--is-shallow-repository"]:
                    return subprocess.CompletedProcess(args, 0, "true\n", "")
                return real_run(args, *positional, **keyword)

            with patch(
                "scripts.lib.task_effective.subprocess.run", side_effect=shallow_run
            ):
                self.assertFalse(
                    effective_package(root, package, promotion_valid=True)[0]
                )
            task_path = package / "tasks/tsk-0001-sample.md"
            cancelled_path = package / "tasks/tsk-0002-cancelled.md"
            cancelled_path.write_text(
                task_path.read_text()
                .replace("SPEC-0001-TSK-0001", "SPEC-0001-TSK-0002")
                .replace('status: "completed"', 'status: "cancelled"')
            )
            self.assertFalse(effective_package(root, package, promotion_valid=True)[0])
            self.assertIsNone(
                parent_summary(
                    root,
                    package,
                    current=("completed", "completed"),
                    promotion_valid=True,
                )[0]
            )
            cancelled_path.unlink()
            self.assertEqual(
                (True, ()),
                effective_package(
                    root, package, promotion_valid=True, revision=source_revision
                ),
            )
            self.assertIn(
                "Promotion receipt is unavailable",
                parent_summary(
                    root,
                    package,
                    current=("completed", "completed"),
                    promotion_valid=False,
                )[1],
            )
            task_path = package / "tasks/tsk-0001-sample.md"
            passing = task_path.read_text()
            task_path.write_text(
                passing.replace('status: "completed"', 'status: "in-progress"', 1)
            )
            self.assertIn(
                "terminal parent cannot resume Task execution",
                parent_summary(
                    root,
                    package,
                    current=("completed", "completed"),
                    promotion_valid=True,
                )[1],
            )
            task_path.write_text(passing)
            task_path.write_text(
                passing.replace(
                    "| Check A | command | PASS |", "| Check A | command | FAIL |"
                )
            )
            self.assertIsNone(
                parent_summary(
                    root,
                    package,
                    current=("completed", "completed"),
                    promotion_valid=True,
                )[0]
            )
            task_path.write_text(passing)
            original_spec = spec.read_text()
            for original, changed in (
                ("Original boundary.", "Changed boundary."),
                ("Original tool mode.", "Changed tool mode."),
            ):
                spec.write_text(original_spec.replace(original, changed))
                self.assertFalse(
                    effective_package(root, package, promotion_valid=True)[0]
                )
            spec.write_text(original_spec)
            self.assertEqual(
                (True, ()), effective_package(root, package, promotion_valid=True)
            )
            spec.write_text(spec.read_text().replace("Original scope", "Changed scope"))
            self.assertFalse(effective_package(root, package, promotion_valid=True)[0])
            git(
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "add",
                ".",
            )
            git(
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "commit",
                "-qm",
                "changed scope",
            )
            self.assertFalse(effective_package(root, package, promotion_valid=True)[0])
            changed_revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            self.assertFalse(
                effective_package(
                    root, package, promotion_valid=True, revision=changed_revision
                )[0]
            )
            task_path = package / "tasks/tsk-0001-sample.md"
            task_path.write_text(
                task_path.read_text().replace(
                    "| Independent review | reviewer | PASS | approved |",
                    "| Independent review | reviewer | PASS | approved |\n"
                    "| Unrelated check | other input | PASS | exit 0 |",
                )
                + "\nMetadata refreshed.\n"
            )
            git(
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "add",
                ".",
            )
            git(
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "commit",
                "-qm",
                "metadata only",
            )
            self.assertFalse(effective_package(root, package, promotion_valid=True)[0])

    def test_all_cancelled_summary_requires_specific_approved_scope_receipt(
        self,
    ) -> None:
        from scripts.lib.task_effective import parent_summary

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            package = root / "docs/03.specs/0001-sample"
            task_dir = package / "tasks"
            task_dir.mkdir(parents=True)
            spec = package / "spec.md"
            spec.write_text(
                '---\ntype: "sdlc/spec"\nstatus: "approved"\nartifact_id: "SPEC-0001"\n---\n## Scope\nAC-1 scope change approved: work withdrawn.\n'
            )
            (package / "plan.md").write_text(
                '---\ntype: "sdlc/plan"\nstatus: "approved"\nartifact_id: "SPEC-0001-PLAN-0001"\nparent_ids: ["SPEC-0001"]\n---\n'
            )
            task = task_dir / "tsk-0001-sample.md"
            body = """---
type: "sdlc/task"
status: "cancelled"
artifact_id: "SPEC-0001-TSK-0001"
parent_ids: ["SPEC-0001-PLAN-0001"]
cancellation: {"reason":"approved withdrawal","authorization_ref":"docs/03.specs/0001-sample/spec.md","criteria_disposition":"AC-1 scope change removes this acceptance"}
---
## Acceptance Criteria
| ID | Criterion | Acceptance |
| --- | --- | --- |
| AC-1 | Work withdrawn. | not-required |
## Acceptance Evidence
| Acceptance | Checks |
| --- | --- |
| AC-1 | Scope receipt |
## Verification Evidence
| Check | Command or review | Result | Evidence |
| --- | --- | --- | --- |
| Scope receipt | Reviewer | NOT_APPLICABLE | approved withdrawal |
"""
            task.write_text(body)
            _seed_generation_four_registry(root)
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
                    "approved scope",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            self.assertEqual(
                ("cancelled", ()),
                parent_summary(
                    root,
                    package,
                    current=("approved", "approved"),
                    promotion_valid=False,
                ),
            )
            task.write_text(
                body.replace("AC-1 scope change removes", "AC-2 scope change removes")
            )
            self.assertIsNone(
                parent_summary(
                    root,
                    package,
                    current=("approved", "approved"),
                    promotion_valid=False,
                )[0]
            )
            revision = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            spec.write_text(
                spec.read_text().replace('status: "approved"', 'status: "cancelled"')
            )
            (package / "plan.md").write_text(
                (package / "plan.md")
                .read_text()
                .replace('status: "approved"', 'status: "cancelled"')
            )
            task.write_text(
                body.replace(
                    'authorization_ref":"docs/', f'authorization_ref":"{revision}:docs/'
                )
            )
            self.assertEqual(
                ("cancelled", ()),
                parent_summary(
                    root,
                    package,
                    current=("cancelled", "cancelled"),
                    promotion_valid=False,
                ),
            )
            task.write_text(body)
            self.assertIsNone(
                parent_summary(
                    root,
                    package,
                    current=("cancelled", "cancelled"),
                    promotion_valid=False,
                )[0]
            )

    def test_completed_sibling_can_receive_cancelled_acceptance(self) -> None:
        from scripts.lib.task_effective import (
            _rows,
            _section,
            _visible_markdown,
            approved_cancelled_scope,
            effective_package,
            effective_task,
        )

        with tempfile.TemporaryDirectory() as directory:
            root = _Path(directory)
            _seed_generation_four_registry(root)
            package = root / "docs/03.specs/0001-sample"
            tasks = package / "tasks"
            tasks.mkdir(parents=True)
            (package / "spec.md").write_text(
                '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0001"\nstatus: "completed"\n---\n'
            )
            (package / "plan.md").write_text(
                '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0001-PLAN-0001"\n'
                'parent_ids: ["SPEC-0001"]\nstatus: "completed"\n---\n'
                "## Work Units\n| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                "| WU-1 | AC-2 | Reassigned work | none | [TSK-0002](tasks/tsk-0002-receiver.md) | Receiver check |\n"
            )
            cancelled = tasks / "tsk-0001-withdrawn.md"
            cancelled.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "cancelled"\n'
                'cancellation: {"reason":"reassigned","authorization_ref":"docs/03.specs/0001-sample/plan.md",'
                '"criteria_disposition":"AC-2 assigned to SPEC-0001-TSK-0002"}\n---\n'
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
                "| AC-2 | Reassigned work. | not-required |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n| AC-2 | Scope receipt |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n| Scope receipt | reviewer | NOT_APPLICABLE | approved assignment |\n"
            )
            receiver = tasks / "tsk-0002-receiver.md"
            receiver.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0002"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n'
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
                "| AC-2 | Reassigned work. | accepted |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n| AC-2 | Receiver check |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n| Receiver check | fixture | PASS | exit 0 |\n"
                "| Independent review | reviewer | PASS | reviewed receiver |\n"
            )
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
                    "reassignment",
                ],
                cwd=root,
                check=True,
            )
            self.assertTrue(
                effective_task(receiver.read_text(encoding="utf-8")).complete
            )
            self.assertTrue(effective_task(cancelled.read_text(encoding="utf-8")).valid)
            plan_body = (
                (package / "plan.md").read_text(encoding="utf-8").split("---", 2)[-1]
            )
            work_units, valid = _rows(
                _section(_visible_markdown(plan_body), "Work Units"),
                (
                    "Work Unit",
                    "Criteria",
                    "Work",
                    "Dependencies",
                    "Task",
                    "Verification",
                ),
            )
            self.assertTrue(valid, work_units)
            self.assertIn("TSK-0002", work_units[0][4])
            self.assertEqual(
                [receiver],
                [
                    path
                    for path in tasks.glob("*.md")
                    if re.fullmatch(r"tsk-0002-[^/]+\.md", path.name)
                ],
            )
            self.assertEqual(
                (True, ()), effective_package(root, package, promotion_valid=True)
            )
            receiver_original = receiver.read_text(encoding="utf-8")
            receiver.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0002"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\n'
                'cancellation: {"reason":"withdrawn","authorization_ref":"docs/03.specs/0001-sample/plan.md",'
                '"criteria_disposition":"ITEM-0002 AC-2 assigned to SPEC-0001-TSK-0002"}\n---\n'
                "## Execution Items\n| Item | Work | State | Acceptance | Evidence |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| ITEM-0001 | Finished | completed | AC-3 | Finished check |\n"
                "| ITEM-0002 | Withdrawn | cancelled | AC-2 | Scope receipt |\n"
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
                "| AC-2 | Transfer remains pending. | not-required |\n"
                "| AC-3 | Other work finished. | accepted |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n"
                "| AC-2 | Scope receipt |\n| AC-3 | Finished check |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n"
                "| Scope receipt | reviewer | NOT_APPLICABLE | withdrawal |\n"
                "| Finished check | fixture | PASS | exit 0 |\n"
                "| Independent review | reviewer | PASS | reviewed receiver |\n"
            )
            from unittest.mock import patch

            self.assertTrue(
                effective_task(receiver.read_text(encoding="utf-8")).complete
            )
            with (
                patch(
                    "scripts.lib.task_effective._task_input_changed_since_proof",
                    return_value=False,
                ),
                patch(
                    "scripts.lib.task_effective._authority_changed_since_task",
                    return_value=False,
                ),
            ):
                self.assertFalse(approved_cancelled_scope(root, package, [cancelled]))
            receiver.write_text(receiver_original, encoding="utf-8")
            plan_path = package / "plan.md"
            completed_plan = plan_path.read_text(encoding="utf-8")
            for phase in ("in-progress", "blocked"):
                plan_path.write_text(
                    completed_plan.replace('status: "completed"', f'status: "{phase}"')
                )
                self.assertTrue(approved_cancelled_scope(root, package, [cancelled]))
            approved_revision = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip()
            original_receipt = cancelled.read_text(encoding="utf-8")
            historic_receipt = original_receipt.replace(
                '"authorization_ref":"docs/03.specs/0001-sample/plan.md"',
                f'"authorization_ref":"{approved_revision}:docs/03.specs/0001-sample/plan.md"',
            )
            cancelled.write_text(historic_receipt)
            plan_path.write_text(
                completed_plan.replace(
                    "[TSK-0002](tasks/tsk-0002-receiver.md)",
                    "[TSK-0003](tasks/tsk-0003-other.md)",
                )
            )
            self.assertFalse(
                approved_cancelled_scope(
                    root, package, [cancelled], require_completion=False
                )
            )
            plan_path.write_text(
                completed_plan
                + "| WU-3 | AC-3 | Future independent work | none | [TSK-0002](tasks/tsk-0002-receiver.md) | Future check |\n"
            )
            self.assertTrue(
                approved_cancelled_scope(
                    root, package, [cancelled], require_completion=False
                )
            )
            cancelled.write_text(original_receipt)
            plan_path.write_text(
                completed_plan.replace('status: "completed"', 'status: "draft"')
            )
            self.assertFalse(approved_cancelled_scope(root, package, [cancelled]))
            plan_path.write_text(completed_plan)
            original_receipt = cancelled.read_text(encoding="utf-8")
            cancelled.write_text(
                original_receipt.replace("SPEC-0001-TSK-0002", "SPEC-9999-TSK-0002")
            )
            self.assertFalse(approved_cancelled_scope(root, package, [cancelled]))
            cancelled.write_text(original_receipt)
            plan_path.write_text(
                completed_plan.replace(
                    "| AC-2 | Reassigned work", "| AC-20 | Reassigned work"
                )
            )
            self.assertFalse(approved_cancelled_scope(root, package, [cancelled]))
            plan_path.write_text(completed_plan)
            plan_path.write_text(
                completed_plan.replace("[TSK-0002]", "[SPEC-9999-TSK-0002]")
            )
            self.assertFalse(approved_cancelled_scope(root, package, [cancelled]))
            plan_path.write_text(
                completed_plan.replace(
                    "tasks/tsk-0002-receiver.md", "tasks/tsk-0003-other.md"
                )
            )
            self.assertFalse(approved_cancelled_scope(root, package, [cancelled]))
            plan_path.write_text(completed_plan)
            receiver_original = receiver.read_text(encoding="utf-8")
            receiver.write_text(
                receiver_original.replace(
                    'artifact_id: "SPEC-0001-TSK-0002"',
                    'artifact_id: "SPEC-9999-TSK-0002"',
                )
            )
            self.assertFalse(approved_cancelled_scope(root, package, [cancelled]))
            receiver.write_text(receiver_original)
            receiver.write_text(
                receiver.read_text(encoding="utf-8").replace("| PASS |", "| FAIL |")
            )
            self.assertFalse(effective_package(root, package, promotion_valid=True)[0])


class MixedGenerationSupersessionTests(unittest.TestCase):
    def test_current_typed_successor_resolves_frozen_scalar_reciprocity(self) -> None:
        from datetime import date
        from scripts.lib.document_contracts import load_registry
        from scripts.lib.lifecycle_snapshot import _validate_supersession_graph
        from scripts.lib.lifecycle_types import LifecycleDocument

        registry, errors = load_registry(
            ROOT / "docs/99.templates/registry.json", repo_root=ROOT
        )
        self.assertIsNotNone(registry, errors)
        old = LifecycleDocument(
            path="docs/98.archive/superseded/02.architecture/decisions/0014-old.md",
            profile_id="sdlc:architecture-decision",
            status="superseded",
            owner="Architect",
            last_updated=date(2026, 9, 1),
            related_paths=(),
            h2_sections=(),
            stable_identity="ADR-0014",
            relationship_values=(("superseded_by", "ADR-0018"),),
        )
        new = LifecycleDocument(
            path="docs/02.architecture/decisions/0018-current.md",
            profile_id="sdlc:architecture-decision",
            status="accepted",
            owner="Architect",
            last_updated=date(2026, 10, 5),
            related_paths=(),
            h2_sections=(),
            stable_identity="ADR-0018",
            relationship_values=(("supersedes", '["ADR-0014"]'),),
        )
        self.assertEqual([], _validate_supersession_graph(registry, (old, new)))
        from dataclasses import replace

        wrong = replace(new, relationship_values=(("supersedes", '["ADR-0999"]'),))
        codes = {
            item.code for item in _validate_supersession_graph(registry, (old, wrong))
        }
        self.assertIn("LIFECYCLE_SUPERSESSION_TARGET_MISSING", codes)


# Terminal domain states remain profile-specific. This set verifies that every
# terminal has an intentional meaning without pretending the terminal word and
# the Stage 98 disposition must be identical.
TERMINAL_OUTCOMES = frozenset(
    {
        "completed",
        "cancelled",
        "rejected",
        "resolved",
        "published",
        "superseded",
        "retired",
        "sealed",
        "active",
    }
)


def _terminals(profile) -> frozenset[str]:
    # A status that requires closure evidence (a resolved Incident) closes the
    # lifecycle even though an actual recurrence may reopen it.
    return frozenset(
        status
        for status, destinations in profile.transitions.items()
        if not destinations or status in profile.required_keys_by_status
    )


class DeclaredLifecycleTests(LifecycleContractTestsBase):
    """Profile lifecycles are connected graphs with intentional outcomes."""

    def test_the_reader_saw_profiles_and_transitions(self) -> None:
        """A silent empty read would pass every other case in this class."""
        self.assertNotEqual((), self.registry.profiles)
        self.assertTrue(
            any(profile.transitions for profile in self.registry.profiles),
            "the reader found no lifecycle transitions",
        )

    def test_every_declared_status_is_reachable_from_the_entry_state(self) -> None:
        """A declared status must belong to the profile's executable graph."""
        unreachable: dict[str, list[str]] = {}
        for profile in self.registry.profiles:
            entry = profile.allowed_statuses[0]
            reached = {entry}
            pending = [entry]
            while pending:
                source = pending.pop()
                for destination in profile.transitions[source]:
                    if destination not in reached:
                        reached.add(destination)
                        pending.append(destination)
            missing = sorted(set(profile.allowed_statuses) - reached)
            if missing:
                unreachable[profile.id] = missing

        self.assertEqual({}, unreachable, "all lifecycle states must be reachable")

    def test_every_terminal_is_an_intentional_domain_outcome(self) -> None:
        """A terminal names a domain outcome, not necessarily its disposition."""
        offenders: dict[str, list[str]] = {}
        for profile in self.registry.profiles:
            for status in _terminals(profile):
                if status in TERMINAL_OUTCOMES:
                    continue
                offenders.setdefault(status, []).append(profile.id)

        self.assertEqual({}, offenders, "every terminal must have defined semantics")

    def test_every_nonterminal_can_reach_a_terminal(self) -> None:
        """Blocked or review loops must retain an explicit path to closure."""
        offenders: dict[str, list[str]] = {}
        for profile in self.registry.profiles:
            can_finish = set(_terminals(profile))
            changed = True
            while changed:
                changed = False
                for status, destinations in profile.transitions.items():
                    if status in can_finish or not any(
                        destination in can_finish for destination in destinations
                    ):
                        continue
                    can_finish.add(status)
                    changed = True
            missing = sorted(set(profile.allowed_statuses) - can_finish)
            if missing:
                offenders[profile.id] = missing

        self.assertEqual({}, offenders, "all lifecycle states need a terminal path")

    def test_reciprocal_supersession_profiles_register_their_terminal(
        self,
    ) -> None:
        """Profiles promising reciprocal replacement must expose that state."""
        missing = [
            profile.id
            for profile in self.registry.profiles
            if profile.supersession is not None
            and "superseded" not in profile.allowed_statuses
        ]
        self.assertEqual([], missing)


if __name__ == "__main__":
    unittest.main()
