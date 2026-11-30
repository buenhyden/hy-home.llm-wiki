"""P03 execution authority regression tests.

These use a closed, generation-four package as a retained-history sentinel.
New authority must not silently reinterpret its original contract.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
import contextlib
import io
import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch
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


class ExecutionAuthorityTests(unittest.TestCase):
    def test_real_pre_cutover_registry_chain_reaches_generation_two(self) -> None:
        from scripts.lib.document_contracts import load_registry_structure
        from scripts.lib.frozen_generation import _last_pre_cutover_registry

        current, diagnostics = load_registry_structure(
            ROOT / "docs/99.templates/registry.json"
        )
        self.assertIsNotNone(current, diagnostics)
        previous = _last_pre_cutover_registry(ROOT, current)
        self.assertIsNotNone(previous)
        registry, generation_three_commit = previous
        self.assertEqual("2.0.0", registry.schema_version)
        self.assertIsNotNone(generation_three_commit)
        source = subprocess.run(
            [
                "git",
                "show",
                f"{generation_three_commit}:docs/99.templates/registry.json",
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        self.assertEqual("3.0.0", json.loads(source)["schema_version"])

    def test_real_legacy_archive_uses_first_retained_registry_generation(self) -> None:
        from scripts.lib.frozen_generation import _first_retained_commit
        from scripts.lib.spec_plan_authority import (
            package_execution_view,
            selected_package_registry,
        )

        relative = (
            "docs/98.archive/completed/"
            "0057-package-retirement-and-decision-consolidation"
        )
        package = ROOT / relative
        first = _first_retained_commit(ROOT, relative)
        self.assertIsNotNone(first)
        self.assertEqual(
            "2.0.0", selected_package_registry(ROOT, package, first).schema_version
        )
        self.assertEqual(
            "2.0.0", selected_package_registry(ROOT, package).schema_version
        )
        view = package_execution_view(ROOT, package)
        self.assertEqual("2.0.0", view.contract_generation)
        self.assertEqual(("completed", "completed"), view.parent_authority_statuses)
        self.assertEqual(
            (
                "tsk-0001-eligible-package-retirement.md",
                "tsk-0002-decision-consolidation.md",
                "tsk-0003-disposition-closure.md",
            ),
            tuple(path.name for path in view.task_paths),
        )
        self.assertEqual("completed", view.execution_state)
        self.assertFalse(view.complete)
        self.assertEqual((), view.diagnostics)

    def test_real_generation_three_archive_keeps_its_retained_execution_view(
        self,
    ) -> None:
        from scripts.lib.frozen_generation import _first_retained_commit
        from scripts.lib.spec_plan_authority import (
            package_execution_view,
            selected_package_registry,
        )

        relative = "docs/98.archive/completed/0136-single-research-pack-refresh"
        package = ROOT / relative
        first = _first_retained_commit(ROOT, relative)
        self.assertIsNotNone(first)
        self.assertEqual(
            "3.0.0", selected_package_registry(ROOT, package, first).schema_version
        )
        self.assertEqual(
            "3.0.0", selected_package_registry(ROOT, package).schema_version
        )
        view = package_execution_view(ROOT, package)
        self.assertEqual("3.0.0", view.contract_generation)
        self.assertEqual(("completed", "completed"), view.parent_authority_statuses)
        self.assertEqual(
            ("tsk-0001-research-refresh.md",),
            tuple(path.name for path in view.task_paths),
        )
        self.assertEqual("completed", view.execution_state)
        self.assertFalse(view.complete)
        self.assertEqual((), view.diagnostics)

    def test_legacy_archive_without_first_retained_registry_is_unavailable(
        self,
    ) -> None:
        from scripts.lib.spec_plan_authority import (
            ContractSelectionError,
            selected_package_registry,
        )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "docs/98.archive/completed/0001-legacy"
            package.mkdir(parents=True)
            (package / "spec.md").write_text(
                '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0001"\n'
                'status: "completed"\n---\n# Legacy Spec\n',
                encoding="utf-8",
            )
            (package / "plan.md").write_text(
                '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0001-PLAN-0001"\n'
                'spec_id: "SPEC-0001"\nstatus: "completed"\n---\n# Legacy Plan\n',
                encoding="utf-8",
            )
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "retain without Registry provenance")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            _commit(root, "generation four")
            registry.write_text(_candidate_six(baseline), encoding="utf-8")
            _commit(root, "adopt generation six")

            with self.assertRaises(ContractSelectionError) as caught:
                selected_package_registry(root, package)
            self.assertEqual("AUTH_REGISTRY_UNAVAILABLE", caught.exception.code)

    def test_legacy_archive_rejects_changed_frozen_plan_bytes(self) -> None:
        from scripts.lib.spec_plan_authority import (
            ContractSelectionError,
            selected_package_registry,
        )

        relative = (
            "docs/98.archive/completed/"
            "0057-package-retirement-and-decision-consolidation"
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / relative
            package.mkdir(parents=True)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            first = subprocess.run(
                ["git", "log", "--reverse", "--format=%H", "--", relative],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.splitlines()[0]
            for name, destination in (
                ("docs/99.templates/registry.json", registry),
                (f"{relative}/spec.md", package / "spec.md"),
                (f"{relative}/plan.md", package / "plan.md"),
            ):
                source = subprocess.run(
                    ["git", "show", f"{first}:{name}"],
                    cwd=ROOT,
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout
                destination.write_text(source, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "retain historical generation two package")
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            _commit(root, "generation four")
            registry.write_text(_candidate_six(baseline), encoding="utf-8")
            _commit(root, "adopt generation six")

            self.assertEqual(
                "2.0.0", selected_package_registry(root, package).schema_version
            )
            plan = package / "plan.md"
            plan.write_text(
                plan.read_text(encoding="utf-8") + "\nchanged\n", encoding="utf-8"
            )
            with self.assertRaises(ContractSelectionError) as caught:
                selected_package_registry(root, package)
            self.assertEqual("AUTH_PARENT_CHAIN_INVALID", caught.exception.code)

    def test_legacy_execution_cli_reports_generation_four(self) -> None:
        from scripts.lib import execution_cli
        from scripts.lib.document_contracts import load_registry
        from scripts.validation.documents import DocumentArgumentParser, _safe_selector

        current, _diagnostics = load_registry(
            ROOT / "docs/99.templates/registry.json", repo_root=ROOT
        )
        self.assertIsNotNone(current)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = _package(root, "0001-legacy", "0001")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            registry.write_text(generation_four_registry(ROOT), encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "generation four package")
            output = io.StringIO()
            with (
                patch.object(
                    execution_cli, "load_registry", return_value=(current, [])
                ),
                contextlib.redirect_stdout(output),
            ):
                status = execution_cli.run_execution(
                    ["--spec", str(package / "spec.md"), "--format", "json"],
                    script_root=root,
                    safe_selector=_safe_selector,
                    parser_type=DocumentArgumentParser,
                )
            self.assertEqual(0, status, output.getvalue())
            self.assertEqual(
                "4.0.0", json.loads(output.getvalue())["contract_generation"]
            )

    def test_execution_cli_reports_valid_incomplete_and_usage_errors(self) -> None:
        command = [sys.executable, "scripts/validation/documents.py", "execution"]
        with tempfile.TemporaryDirectory() as directory:
            fixture_root = Path(directory) / "fixture"
            subprocess.run(
                ["git", "clone", "-q", "--shared", str(ROOT), str(fixture_root)],
                check=True,
                capture_output=True,
            )
            registry_path = fixture_root / "docs/99.templates/registry.json"
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
            next_number = registry["identity_controls"]["issued_high_water"]["SPEC"] + 1
            package = _package(
                fixture_root,
                f"{next_number:04d}-incomplete",
                f"{next_number:04d}",
            )
            registry["identity_controls"]["issued_high_water"]["SPEC"] = next_number
            registry_path.write_text(json.dumps(registry), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/validation/documents.py"),
                    "execution",
                    "--spec",
                    str(package / "spec.md"),
                    "--format",
                    "json",
                ],
                cwd=fixture_root,
                env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(fixture_root)},
                text=True,
                capture_output=True,
                check=False,
            )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual("6.0.0", payload["contract_generation"])
        self.assertFalse(payload["complete"])
        self.assertIn(
            payload["execution_state"], {"not-started", "in-progress", "blocked"}
        )
        usage = subprocess.run(
            command, cwd=ROOT, text=True, capture_output=True, check=False
        )
        self.assertEqual(2, usage.returncode)
        unavailable = subprocess.run(
            command
            + ["--spec", "docs/03.specs/9999-missing/spec.md", "--format", "json"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(
            1, unavailable.returncode, unavailable.stdout + unavailable.stderr
        )
        invalid_payload = json.loads(unavailable.stdout)
        self.assertIsNone(invalid_payload["execution_state"])
        self.assertFalse(invalid_payload["complete"])
        self.assertTrue(invalid_payload["diagnostics"])

    def test_new_execution_sync_write_rejected_without_parent_mutation(self) -> None:
        # The newest tracked package is generation 6 and survives any one
        # package moving to the Archive.
        task = max(
            subprocess.run(
                ["git", "ls-files", "docs/03.specs/*/tasks/tsk-*.md"],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=True,
            ).stdout.split()
        )
        package = (ROOT / task).parents[1]
        spec, plan = package / "spec.md", package / "plan.md"
        before = (spec.read_bytes(), plan.read_bytes())
        result = subprocess.run(
            [
                sys.executable,
                "scripts/validation/documents.py",
                "sync-status",
                "--task",
                task,
                "--write",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertIn("generation-6 authority cannot be written", result.stderr)
        self.assertEqual(before, (spec.read_bytes(), plan.read_bytes()))

    def test_registry_accepts_generation_six_with_adoption_control(self) -> None:
        from scripts.lib.registry_parsing import _parse_registry_text

        registry = json.loads(
            _candidate_six(
                (ROOT / "docs/99.templates/registry.json").read_text(encoding="utf-8")
            )
        )
        parsed, errors = _parse_registry_text(
            json.dumps(registry), source_path="docs/99.templates/registry.json"
        )
        self.assertIsNotNone(parsed, errors)
        self.assertEqual("6.0.0", parsed.schema_version)
        stale_graph = json.loads(json.dumps(registry))
        for profile in stale_graph["profiles"]:
            if profile["id"] == "sdlc:spec":
                profile["allowed_statuses"].append("completed")
                profile["transitions"]["completed"] = []
                break
        rejected_graph, graph_errors = _parse_registry_text(
            json.dumps(stale_graph), source_path="docs/99.templates/registry.json"
        )
        self.assertIsNone(rejected_graph, [error.code for error in graph_errors])
        self.assertTrue(graph_errors)
        stopped = {**registry, "schema_version": "5.0.0"}
        rejected, errors = _parse_registry_text(
            json.dumps(stopped), source_path="docs/99.templates/registry.json"
        )
        self.assertIsNone(rejected)
        self.assertTrue(errors)

    def test_document_profile_schema_rejects_stopped_and_unknown_generations(
        self,
    ) -> None:
        from jsonschema import Draft202012Validator, RefResolver

        schemas = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in (ROOT / "docs/99.templates/contracts").glob("*.schema.json")
        ]
        schema = next(
            item
            for item in schemas
            if item["$id"].endswith("document-profile.schema.json")
        )
        resolver = RefResolver.from_schema(
            schema, store={item["$id"]: item for item in schemas}
        )
        validator = Draft202012Validator(schema, resolver=resolver)
        current = json.loads(
            (ROOT / "docs/99.templates/registry.json").read_text(encoding="utf-8")
        )
        self.assertFalse(list(validator.iter_errors(current)))
        for unsupported in ("5.0.0", "7.0.0"):
            with self.subTest(schema_version=unsupported):
                candidate = {**current, "schema_version": unsupported}
                errors = list(validator.iter_errors(candidate))
                self.assertTrue(
                    any(tuple(error.path) == ("schema_version",) for error in errors),
                    errors,
                )

    def test_required_failure_needs_later_related_pass(self) -> None:
        from scripts.lib.task_effective import effective_task

        task = """---
type: "sdlc/task"
artifact_id: "SPEC-9001-TSK-0001"
parent_ids: ["SPEC-9001-PLAN-0001"]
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
| Check A | `true` | PASS | same input, first observation |
| Check B | `true` | FAIL | same input, later observation |
## Review and Completion
| Failed Check | Resolution Check | Input/Scope |
| --- | --- | --- |
| Check B | Check A | AC-1: same affected input and tool mode |
"""
        self.assertFalse(effective_task(task, generation="6.0.0").complete)
        from scripts.validation.spec_evidence import evaluate_task_tdd_evidence

        readiness_source = task.replace(
            "## Execution Items",
            "## Authorization and Inputs\n| Input | Required state | Source |\n"
            "| --- | --- | --- |\n"
            "| Change kind | documentation | Quality Standards |\n"
            "## Execution Items",
        )
        relative = "docs/03.specs/9001-synthetic/tasks/tsk-0001-work.md"
        readiness = evaluate_task_tdd_evidence(
            relative, readiness_source, path=ROOT / relative
        )
        self.assertFalse(readiness[0].has_evidence, readiness)
        self.assertEqual("unavailable", readiness[0].disposition)
        later_pass = task.replace(
            "| Check A | `true` | PASS | same input, first observation |\n"
            "| Check B | `true` | FAIL | same input, later observation |",
            "| Check B | `true` | FAIL | same input, later observation |\n"
            "| Check A | `true` | PASS | same input, final observation |",
        )
        self.assertTrue(effective_task(later_pass, generation="6.0.0").complete)

    def test_adoption_uses_issued_identity_across_archive_move(self) -> None:
        from scripts.lib.spec_plan_authority import select_contract_generation

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            old = _package(root, "0001-old", "0001")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            baseline_revision = _commit(root, "generation four")

            new = _package(root, "0002-new", "0002")
            registry.write_text(_candidate_six(baseline), encoding="utf-8")
            self.assertEqual("4.0.0", select_contract_generation(root, old))
            self.assertEqual("6.0.0", select_contract_generation(root, new))
            adoption_revision = _commit(root, "adopt generation six")
            archived = root / "docs/98.archive/0001-old"
            archived.parent.mkdir(parents=True)
            shutil.move(old, archived)
            _commit(root, "archive old package")
            self.assertEqual("4.0.0", select_contract_generation(root, archived))
            self.assertEqual("6.0.0", select_contract_generation(root, new))
            archived_new = root / "docs/98.archive/0002-new"
            shutil.move(new, archived_new)
            _commit(root, "archive new package")
            self.assertEqual("6.0.0", select_contract_generation(root, archived_new))
            self.assertEqual(
                "4.0.0",
                select_contract_generation(root, old, revision=baseline_revision),
            )
            self.assertEqual(
                "6.0.0",
                select_contract_generation(root, new, revision=adoption_revision),
            )
            tampered = json.loads(registry.read_text(encoding="utf-8"))
            tampered["lifecycle_controls"]["spec_plan_authority_adoption"][
                "cutover"
            ] = "changed"
            registry.write_text(json.dumps(tampered), encoding="utf-8")
            from scripts.lib.spec_plan_authority import ContractSelectionError

            with self.assertRaises(ContractSelectionError):
                select_contract_generation(root, archived_new)

    def test_missing_adoption_marker_is_unavailable(self) -> None:
        from scripts.lib.spec_plan_authority import (
            ContractSelectionError,
            select_contract_generation,
        )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            package = _package(root, "0001-new", "0001")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "generation four")
            invalid = json.loads(_candidate_six(baseline))
            invalid["lifecycle_controls"].pop("spec_plan_authority_adoption")
            registry.write_text(json.dumps(invalid), encoding="utf-8")
            with self.assertRaises(ContractSelectionError) as caught:
                select_contract_generation(root, package)
            self.assertEqual("AUTH_MARKER_INVALID", caught.exception.code)

    def test_shallow_adopted_history_is_unavailable(self) -> None:
        from scripts.lib.spec_plan_authority import (
            ContractSelectionError,
            select_contract_generation,
        )

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            registry = source / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=source, check=True)
            _commit(source, "generation four")
            _package(source, "0001-new", "0001")
            registry.write_text(_candidate_six(baseline), encoding="utf-8")
            _commit(source, "adopt generation six")
            shallow = Path(directory) / "shallow"
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", source.as_uri(), str(shallow)],
                check=True,
                capture_output=True,
            )
            with self.assertRaises(ContractSelectionError) as caught:
                select_contract_generation(shallow, shallow / "docs/03.specs/0001-new")
            self.assertEqual("AUTH_HISTORY_UNAVAILABLE", caught.exception.code)

    def test_warmed_adoption_cache_rechecks_shallow_state_for_same_head(self) -> None:
        from scripts.lib.spec_plan_authority import (
            ContractSelectionError,
            select_contract_generation,
            selector_invocation,
        )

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
            head = _commit(root, "adopt generation six")

            with selector_invocation():
                self.assertEqual("6.0.0", select_contract_generation(root, package))
                (root / ".git/shallow").write_text(head + "\n", encoding="ascii")
                shallow = subprocess.run(
                    ["git", "rev-parse", "--is-shallow-repository"],
                    cwd=root,
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout.strip()
                self.assertEqual("true", shallow)
                with self.assertRaises(ContractSelectionError) as caught:
                    select_contract_generation(root, package)
                self.assertEqual("AUTH_HISTORY_UNAVAILABLE", caught.exception.code)

    def test_warmed_selector_rechecks_required_historical_blobs(self) -> None:
        from scripts.lib.spec_plan_authority import (
            ContractSelectionError,
            select_contract_generation,
            selector_invocation,
        )

        for member, expected_code in (
            ("docs/99.templates/registry.json", "AUTH_HISTORY_UNAVAILABLE"),
            ("docs/03.specs/0001-old/plan.md", "AUTH_PARENT_CHAIN_INVALID"),
        ):
            with (
                self.subTest(member=member),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                registry = root / "docs/99.templates/registry.json"
                registry.parent.mkdir(parents=True)
                baseline = generation_four_registry(ROOT)
                registry.write_text(baseline, encoding="utf-8")
                package = _package(root, "0001-old", "0001")
                subprocess.run(["git", "init", "-q"], cwd=root, check=True)
                _commit(root, "generation four package")
                registry.write_text(_candidate_six(baseline), encoding="utf-8")
                _commit(root, "adopt generation six")
                with selector_invocation():
                    self.assertEqual("4.0.0", select_contract_generation(root, package))

                    object_id = subprocess.run(
                        ["git", "rev-parse", f"HEAD^:{member}"],
                        cwd=root,
                        check=True,
                        capture_output=True,
                        text=True,
                    ).stdout.strip()
                    loose_object = root / ".git/objects" / object_id[:2] / object_id[2:]
                    self.assertTrue(loose_object.is_file())
                    loose_object.unlink()
                    missing = subprocess.run(
                        ["git", "cat-file", "-e", object_id],
                        cwd=root,
                        capture_output=True,
                    )
                    self.assertNotEqual(0, missing.returncode)
                    with self.assertRaises(ContractSelectionError) as caught:
                        select_contract_generation(root, package)
                    self.assertEqual(expected_code, caught.exception.code)

    def test_warmed_selector_rejects_missing_listed_pre_cutover_spec(self) -> None:
        from scripts.lib.spec_plan_authority import (
            ContractSelectionError,
            select_contract_generation,
            selector_invocation,
        )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            package = _package(root, "0001-old", "0001")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            _commit(root, "generation four package")

            spec = package / "spec.md"
            spec.write_text(
                spec.read_text(encoding="utf-8").replace(
                    "Synthetic Spec", "Revised Spec"
                ),
                encoding="utf-8",
            )
            registry.write_text(_candidate_six(baseline), encoding="utf-8")
            _commit(root, "adopt generation six with revised Spec body")

            with selector_invocation():
                self.assertEqual("4.0.0", select_contract_generation(root, package))
                object_id = subprocess.run(
                    ["git", "rev-parse", "HEAD^:docs/03.specs/0001-old/spec.md"],
                    cwd=root,
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout.strip()
                loose_object = root / ".git/objects" / object_id[:2] / object_id[2:]
                self.assertTrue(loose_object.is_file())
                loose_object.unlink()
                self.assertNotEqual(
                    0,
                    subprocess.run(
                        ["git", "cat-file", "-e", object_id],
                        cwd=root,
                        capture_output=True,
                    ).returncode,
                )
                with self.assertRaises(ContractSelectionError) as caught:
                    select_contract_generation(root, package)
                self.assertIn(
                    caught.exception.code,
                    {"AUTH_HISTORY_UNAVAILABLE", "AUTH_PARENT_CHAIN_INVALID"},
                )

    def test_uncommitted_adoption_on_shallow_legacy_checkout_is_unavailable(
        self,
    ) -> None:
        from scripts.lib.spec_plan_authority import (
            ContractSelectionError,
            select_contract_generation,
        )

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            registry = source / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            baseline = generation_four_registry(ROOT)
            registry.write_text(baseline, encoding="utf-8")
            _package(source, "0001-old", "0001")
            subprocess.run(["git", "init", "-q"], cwd=source, check=True)
            _commit(source, "generation four")
            shallow = Path(directory) / "shallow"
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", source.as_uri(), str(shallow)],
                check=True,
                capture_output=True,
            )
            (shallow / "docs/99.templates/registry.json").write_text(
                _candidate_six(baseline), encoding="utf-8"
            )
            with self.assertRaises(ContractSelectionError) as caught:
                select_contract_generation(shallow, shallow / "docs/03.specs/0001-old")
            self.assertEqual("AUTH_HISTORY_UNAVAILABLE", caught.exception.code)

    def test_complete_legacy_ancestry_has_no_prior_adoption(self) -> None:
        from scripts.lib.spec_plan_authority import _adoption_parent

        retained_four = generation_four_registry(ROOT)
        self.assertEqual("4.0.0", json.loads(retained_four)["schema_version"])
        with tempfile.TemporaryDirectory() as directory:
            legacy = Path(directory)
            registry = legacy / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            registry.write_text(retained_four, encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=legacy, check=True)
            revision = _commit(legacy, "complete generation-four ancestry")
            self.assertEqual(
                retained_four,
                subprocess.run(
                    ["git", "show", f"{revision}:docs/99.templates/registry.json"],
                    cwd=legacy,
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout,
            )
            self.assertIsNone(_adoption_parent(legacy, revision))
