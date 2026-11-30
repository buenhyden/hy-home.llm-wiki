#!/usr/bin/env python3
"""Stage 03 Spec Package identity, lifecycle, and composition contracts."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib.document_contracts import (  # noqa: E402
    load_registry,
    parse_frontmatter,
    validate_document,
    validate_template_asset,
)
from scripts.lib.document_lifecycle import validate_lifecycle_snapshot  # noqa: E402
from scripts.lib.spec_plan_authority import selector_invocation  # noqa: E402
from scripts.validation import docs_inventory  # noqa: E402
from scripts.validation import spec_evidence  # noqa: E402
from scripts.validation.documents import lifecycle_snapshot  # noqa: E402
from tests.template_contract.support.legacy_registry import generation_four_registry


REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"
STAGE03 = ROOT / "docs/03.specs"
SPEC_TEMPLATE = ROOT / "docs/99.templates/templates/specs/spec.template.md"


def stage03_package_rows(text: str) -> set[str]:
    """Return package directories indexed by the current Documents table."""
    pattern = re.compile(
        r"^\|\s*\[[^\]]+\]\(\./(?P<package>[0-9]{4}-[^/)]+)/?\)\s*\|",
        re.MULTILINE,
    )
    return {match.group("package") for match in pattern.finditer(text)}


class SpecPackageContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        if cls.registry is None or diagnostics:
            raise AssertionError(diagnostics)
        cls.profiles = {profile.id: profile for profile in cls.registry.profiles}

    def authored_spec(self) -> str:
        profile = self.profiles["sdlc:spec"]
        values = {
            "title": '"Synthetic Spec Package"',
            "version": '"1.0.0"',
            "owner": '"Governance Architect"',
            "layer": "specs",
            "status": "draft",
            "updated": '"2026-08-31"',
            "type": "sdlc/spec",
            "artifact_id": "SPEC-0999",
        }
        frontmatter = "\n".join(
            f"{key}: {values[key]}" for key in profile.required_keys
        )
        sections = "\n\n".join(
            f"## {heading}\n\nAuthored contract evidence."
            for heading in profile.required_sections
        )
        return f"---\n{frontmatter}\n---\n\n# Synthetic Spec Package\n\n{sections}\n"

    def test_registry_has_one_spec_package_model(self) -> None:
        # Before the family normalization, "the specs family" and "the profiles
        # of the Spec Package" were the same set, so selecting on the `specs:`
        # prefix was enough. The `sdlc` family is broader - it also carries the
        # requirement, architecture and data-model profiles - so this now
        # selects on the stage the profile actually governs.
        spec_profiles = {
            profile.id
            for profile in self.registry.profiles
            if any(target.startswith("docs/03.specs/") for target in profile.targets)
        }
        self.assertEqual(
            {
                "sdlc:readme-docs-stage",
                "sdlc:spec",
                "sdlc:plan",
                "sdlc:task",
                "sdlc:data-model",
                "sdlc:openapi",
                "sdlc:graphql-schema",
                "sdlc:proto-service",
            },
            spec_profiles,
        )
        self.assertFalse(
            any(
                token in profile_id
                for profile_id in spec_profiles
                for token in ("manifest", "full", "reduced")
            )
        )

    def test_spec_package_lifecycle_is_exact(self) -> None:
        profile = self.profiles["sdlc:spec"]
        self.assertEqual(
            (
                "draft",
                "in-review",
                "approved",
                "cancelled",
                "superseded",
            ),
            profile.allowed_statuses,
        )
        self.assertEqual(
            {
                "draft": ("in-review", "approved", "cancelled"),
                "in-review": ("approved", "cancelled", "superseded"),
                "approved": ("in-review", "cancelled", "superseded"),
                "cancelled": (),
                "superseded": (),
            },
            profile.transitions,
        )
        self.assertEqual(
            ("approved",),
            profile.authorized_initial_statuses,
        )
        self.assertEqual(
            ("approved",),
            profile.current_allowed_statuses,
        )
        self.assertEqual(("artifact_id",), profile.stable_identity.keys)
        self.assertEqual({"artifact_id": "SPEC"}, profile.stable_identity.prefixes)

    def test_registry_profiles_do_not_own_test_fixtures(self) -> None:
        registry_data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        for profile in registry_data["profiles"]:
            with self.subTest(profile=profile["id"]):
                self.assertNotIn("fixtures", profile)
                self.assertNotIn("target_group", profile)
                self.assertNotIn("required_companions", profile)

    def test_stage03_package_shape_and_completion_are_coherent(self) -> None:
        package_dirs = sorted(path for path in STAGE03.iterdir() if path.is_dir())
        package_rows = stage03_package_rows(
            (STAGE03 / "README.md").read_text(encoding="utf-8")
        )
        cancelled_tasks: set[str] = set()
        for package in package_dirs:
            self.assertFalse((package / "README.md").exists())
            self.assertFalse((package / "design.md").exists())
            self.assertFalse((package / "tests.md").exists())
            specification = package / "spec.md"
            self.assertTrue(specification.is_file())
            relative = specification.relative_to(ROOT).as_posix()
            parsed, diagnostics = parse_frontmatter(
                specification.read_text(encoding="utf-8"),
                path=relative,
            )
            self.assertEqual([], diagnostics)
            assert parsed is not None
            package_status = parsed.fields["status"].value
            self.assertIn(package.name, package_rows)
            if package_status != "completed" or any(
                'status: "in-progress"' in task.read_text(encoding="utf-8")
                or 'status: "ready"' in task.read_text(encoding="utf-8")
                for task in (package / "tasks").glob("*.md")
            ):
                continue

            plan = package / "plan.md"
            self.assertTrue(plan.is_file())
            relative = plan.relative_to(ROOT).as_posix()
            parsed_plan, diagnostics = parse_frontmatter(
                plan.read_text(encoding="utf-8"),
                path=relative,
            )
            self.assertEqual([], diagnostics)
            assert parsed_plan is not None
            self.assertEqual("completed", parsed_plan.fields["status"].value)

            tasks = sorted((package / "tasks").glob("*.md"))
            self.assertTrue(tasks)
            for task in tasks:
                relative = task.relative_to(ROOT).as_posix()
                parsed_task, diagnostics = parse_frontmatter(
                    task.read_text(encoding="utf-8"),
                    path=relative,
                )
                self.assertEqual([], diagnostics)
                assert parsed_task is not None
                task_status = parsed_task.fields["status"].value
                self.assertIn(task_status, {"completed", "cancelled"})
                if task_status == "cancelled":
                    cancelled_tasks.add(relative)

        if cancelled_tasks:
            with selector_invocation():
                snapshot = lifecycle_snapshot(ROOT, self.registry)
                self.assertLessEqual(cancelled_tasks, {item.path for item in snapshot})
                findings = validate_lifecycle_snapshot(
                    self.registry,
                    snapshot,
                    as_of=datetime.now(timezone.utc).date(),
                    root=ROOT,
                )
                self.assertEqual(
                    [],
                    [
                        finding
                        for finding in findings
                        if finding.path in cancelled_tasks
                    ],
                )

    def test_derived_stage03_index_enforces_package_row_co_removal(self) -> None:
        header = """\
## Documents

| Path | Purpose |
| --- | --- |
"""
        package_member = "docs/03.specs/0999-example/spec.md"
        missing_row = docs_inventory.readme_inventory_issues(
            "docs/03.specs/README.md",
            header,
            frozenset({"docs/03.specs/README.md", package_member}),
        )
        self.assertTrue(
            any("missing=['./0999-example/']" in item for item in missing_row)
        )

        stale_row = docs_inventory.readme_inventory_issues(
            "docs/03.specs/README.md",
            header + "| [example](./0999-example/) | Example package |\n",
            frozenset({"docs/03.specs/README.md"}),
        )
        self.assertTrue(any("stale=['./0999-example/']" in item for item in stale_row))

    def test_registered_spec_template_validates_required_sections(self) -> None:
        relative = SPEC_TEMPLATE.relative_to(ROOT).as_posix()
        text = SPEC_TEMPLATE.read_text(encoding="utf-8")
        diagnostics = validate_template_asset(
            self.registry,
            path=relative,
            text=text,
        )
        self.assertEqual([], diagnostics)

    def test_missing_spec_sections_report_exact_diagnostics(self) -> None:
        source = self.authored_spec()
        source = source.replace(
            "\n## Technical Approach\n",
            "\n## Removed Technical Approach\n",
            1,
        ).replace(
            "\n## Acceptance Contract\n",
            "\n## Removed Acceptance Contract\n",
            1,
        )
        diagnostics = validate_document(
            self.registry,
            path="docs/03.specs/0999-synthetic/spec.md",
            text=source,
        )
        self.assertEqual(
            {"Technical Approach", "Acceptance Contract"},
            {
                diagnostic.expected
                for diagnostic in diagnostics
                if diagnostic.code == "DOC_MISSING_SECTION"
            },
        )


class SpecPackageCompletenessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        if cls.registry is None or diagnostics:
            raise AssertionError(diagnostics)
        cls.validate = staticmethod(spec_evidence.validate_stage03_package_completeness)

    def document(self, profile_id: str, *, spec_id: str = "SPEC-0999") -> str:
        profile = next(item for item in self.registry.profiles if item.id == profile_id)
        values = {
            "title": '"Spec Package composition evidence"',
            "version": '"1.0.0"',
            "owner": '"Governance Architect"',
            "layer": "specs",
            "status": "active" if profile_id != "sdlc:task" else "completed",
            "updated": '"2026-08-31"',
            "type": f"sdlc/{profile.profile}",
            "artifact_id": (
                spec_id
                if profile_id == "sdlc:spec"
                else f"{spec_id}-PLAN-0001"
                if profile_id == "sdlc:plan"
                else f"{spec_id}-TSK-0999"
            ),
            "parent_ids": (
                f'["{spec_id}"]'
                if profile_id == "sdlc:plan"
                else f'["{spec_id}-PLAN-0001"]'
            ),
        }
        frontmatter = "\n".join(
            f"{key}: {values[key]}" for key in profile.required_keys
        )
        sections = "\n\n".join(
            f"## {heading}\n\nAuthored Spec Package composition evidence."
            for heading in profile.required_sections
        )
        return (
            f"---\n{frontmatter}\n---\n\n"
            f"# Spec Package composition evidence\n\n{sections}\n"
        )

    def validate_files(self, files: dict[str, str]) -> list[str]:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "docs/03.specs/0999-composition"
            for relative, text in files.items():
                path = package / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            original_root = self.validate.__globals__["ROOT"]
            try:
                self.validate.__globals__["ROOT"] = root
                return self.validate()
            finally:
                self.validate.__globals__["ROOT"] = original_root

    def test_spec_plan_and_task_package_passes(self) -> None:
        self.assertEqual(
            [],
            self.validate_files(
                {
                    "spec.md": self.document("sdlc:spec"),
                    "plan.md": self.document("sdlc:plan"),
                    "tasks/tsk-0999-composition.md": self.document("sdlc:task"),
                }
            ),
        )

    def test_subordinate_records_cannot_replace_spec_authority(self) -> None:
        errors = self.validate_files(
            {
                "plan.md": self.document("sdlc:plan"),
                "tasks/tsk-0999-composition.md": self.document("sdlc:task"),
            }
        )
        self.assertTrue(any("spec.md authority" in error for error in errors))

    def test_subordinate_record_must_share_spec_identity(self) -> None:
        errors = self.validate_files(
            {
                "spec.md": self.document("sdlc:spec"),
                "plan.md": self.document("sdlc:plan", spec_id="SPEC-0998"),
            }
        )
        self.assertTrue(
            any("invalid registered identity" in error for error in errors),
            errors,
        )


class SpecTraceabilityCoherenceTests(unittest.TestCase):
    """A Spec traces what it declares and names only current Stage 01/02 IDs."""

    def spec(self, tmp: Path, acceptance: str, traceability: str) -> Path:
        path = tmp / "docs/03.specs/0001-sample/spec.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "# Sample\n\n"
            "## Acceptance Criteria\n\n"
            "| ID | Observable result | Requirement ID |\n| --- | --- | --- |\n"
            f"{acceptance}\n\n"
            "## Verification\n\nnone\n\n"
            "## Traceability\n\n"
            "| Requirement ID | Architecture ID | Acceptance ID | Verification ID |\n"
            "| --- | --- | --- | --- |\n"
            f"{traceability}\n\n"
            "## Related Documents\n\n- none\n",
            encoding="utf-8",
        )
        return path

    def test_declared_acceptance_criterion_must_be_traced(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            spec = self.spec(
                tmp,
                "| AC-0001-001 | first | REQ-0001-FR-0001 |\n"
                "| AC-0001-002 | second | REQ-0001-FR-0001 |",
                "| REQ-0001-FR-0001 | AD-0001 | AC-0001-001 | VER-0001-001 |",
            )

            findings = spec_evidence.spec_traceability_findings(
                spec, {"REQ-0001-FR-0001", "AD-0001"}, root=tmp
            )

        self.assertEqual(1, len(findings))
        self.assertIn("AC-0001-002", findings[0])
        self.assertIn("not traced", findings[0])

    def test_traced_acceptance_criterion_must_be_declared(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            spec = self.spec(
                tmp,
                "| AC-0001-001 | first | REQ-0001-FR-0001 |",
                "| REQ-0001-FR-0001 | AD-0001 | AC-0001-001 | VER-0001-001 |\n"
                "| REQ-0001-FR-0001 | AD-0001 | AC-0001-009 | VER-0001-002 |",
            )

            findings = spec_evidence.spec_traceability_findings(
                spec, {"REQ-0001-FR-0001", "AD-0001"}, root=tmp
            )

        self.assertEqual(1, len(findings))
        self.assertIn("AC-0001-009", findings[0])
        self.assertIn("not declared", findings[0])

    def test_named_authority_identifier_must_resolve(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            spec = self.spec(
                tmp,
                "| AC-0001-001 | first | REQ-0001-FR-0001 |",
                "| REQ-0001-FR-0404 | ADR-0404 | AC-0001-001 | VER-0001-001 |",
            )

            findings = spec_evidence.spec_traceability_findings(
                spec, {"REQ-0001-FR-0001", "AD-0001"}, root=tmp
            )

        self.assertEqual(2, len(findings))
        self.assertTrue(any("REQ-0001-FR-0404" in item for item in findings))
        self.assertTrue(any("ADR-0404" in item for item in findings))
        self.assertTrue(all("does not resolve" in item for item in findings))

    def test_declared_identifier_set_is_read_from_current_documents(self) -> None:
        declared = spec_evidence.stage12_declared_identifiers()

        self.assertIn("REQ-0001-FR-0019", declared)
        self.assertIn("ADR-0018", declared)
        self.assertNotIn("ADR-0014", declared)
        self.assertNotIn("REQ-0001-FR-0404", declared)


class SpecPackagePromotionTests(unittest.TestCase):
    """A completed package declares a promotion, and the declaration resolves."""

    def plan(self, tmp: Path, rows: str, *, status: str = "approved") -> Path:
        path = tmp / "docs/03.specs/0001-sample/plan.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        spec = path.parent / "spec.md"
        if not spec.exists():
            spec.write_text(
                f'---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0001"\nstatus: "{status}"\n---\n'
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
                "| AC-1 | Sample. | accepted |\n",
                encoding="utf-8",
            )
        path.write_text(
            f'---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0001-PLAN-0001"\n'
            f'parent_ids: ["SPEC-0001"]\nstatus: "{status}"\n---\n\n# Sample\n\n'
            "## Promotion\n\n"
            "| Durable contract | Promoted to | Where |\n| --- | --- | --- |\n"
            f"{rows}\n\n"
            "## Related Documents\n\n- none\n",
            encoding="utf-8",
        )
        return path

    def authority(self, tmp: Path, relative: str, status: str) -> None:
        path = tmp / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"---\nstatus: {status}\n---\n\n# Authority\n", encoding="utf-8"
        )

    def test_work_unit_binds_spec_criterion_to_task_with_local_acceptance_id(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = self.plan(root, "| none | none | No durable contract |")
            spec = plan.parent / "spec.md"
            spec.write_text(
                spec.read_text(encoding="utf-8").replace("AC-1", "AC-0001-001"),
                encoding="utf-8",
            )
            plan.write_text(
                plan.read_text(encoding="utf-8") + "## Work Units\n"
                "| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                "| WU-1 | AC-0001-001 | Implement | none | [Task 1](tasks/tsk-0001-work.md) | Local check; Task acceptance: AC-1 |\n",
                encoding="utf-8",
            )
            task = plan.parent / "tasks/tsk-0001-work.md"
            task.parent.mkdir()
            task.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "in-progress"\n---\n'
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                "| --- | --- | --- |\n| AC-1 | Implement assigned work. | pending |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n"
                "| AC-1 | Local check |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n| Local check | test | NOT_RUN | pending work |\n",
                encoding="utf-8",
            )
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            registry.write_text(generation_four_registry(ROOT), encoding="utf-8")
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
                    "issued Work Unit",
                ],
                cwd=root,
                check=True,
            )
            self.assertEqual([], spec_evidence.package_work_unit_findings(spec))
            original_plan = plan.read_text(encoding="utf-8")
            for changed, expected in (
                (
                    original_plan.replace(
                        "AC-0001-001 | Implement", "AC-9999-001 | Implement"
                    ),
                    "owning Spec",
                ),
                (
                    original_plan.replace(
                        "Task acceptance: AC-1", "Task acceptance: AC-2"
                    ),
                    "owning Task",
                ),
                (
                    original_plan.replace("tsk-0001-work.md", "tsk-0002-work.md"),
                    "Work Unit Task cell",
                ),
            ):
                plan.write_text(changed, encoding="utf-8")
                self.assertTrue(
                    any(
                        expected in item
                        for item in spec_evidence.package_work_unit_findings(spec)
                    ),
                    expected,
                )

    def test_acceptance_tokens_preserve_issued_namespaced_widths(self) -> None:
        for value in ("AC-0001-01", "AC-0001-001", "AC-1"):
            with self.subTest(value=value):
                self.assertEqual([value], spec_evidence.ACCEPTANCE_ID.findall(value))
        for value in ("AC-0001-0001", "AC-0001-001-2", "AC-0001-01-2"):
            with self.subTest(value=value):
                self.assertEqual([], spec_evidence.ACCEPTANCE_ID.findall(value))

    def test_completed_current_package_still_requires_valid_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            plan = self.plan(
                tmp, "| none | none | No durable contract |", status="completed"
            )
            plan.write_text(
                plan.read_text(encoding="utf-8")
                + (
                    "## Work Units\n| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n"
                    "| --- | --- | --- | --- | --- | --- |\n"
                    "| WU-1 | AC-1 | Sample work | none | [TSK-0001](./tasks/tsk-0001-sample.md) | Sample check |\n"
                ),
                encoding="utf-8",
            )
            task = plan.parent / "tasks/tsk-0001-sample.md"
            task.parent.mkdir()
            task.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0001"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n'
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
                "| AC-1 | Sample. | accepted |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n| AC-1 | Sample check |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n| Sample check | test | PASS | exit 0 |\n"
                "| Independent review | reviewer | PASS | reviewed |\n",
                encoding="utf-8",
            )
            registry = tmp / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            registry.write_text(generation_four_registry(ROOT), encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
            subprocess.run(["git", "add", "."], cwd=tmp, check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.test",
                    "commit",
                    "-qm",
                    "completed package",
                ],
                cwd=tmp,
                check=True,
            )
            self.assertEqual([plan], spec_evidence.completed_package_plans(root=tmp))
            spec = plan.parent / "spec.md"
            original_plan = plan.read_text(encoding="utf-8")
            self.assertFalse(
                any(
                    "Work Unit Task cell" in item
                    for item in spec_evidence.package_work_unit_findings(spec)
                )
            )
            for wrong_cell in (
                "[SPEC-9999-TSK-0001](./tasks/tsk-0001-sample.md)",
                "[TSK-0001](./tasks/tsk-0002-other.md)",
            ):
                plan.write_text(
                    original_plan.replace(
                        "[TSK-0001](./tasks/tsk-0001-sample.md)", wrong_cell
                    ),
                    encoding="utf-8",
                )
                self.assertTrue(
                    any(
                        "Work Unit Task cell" in item
                        for item in spec_evidence.package_work_unit_findings(spec)
                    )
                )
            plan.write_text(
                original_plan.replace(
                    "| Dependencies | Task | Verification |",
                    "| Dependencies | Other | Verification |",
                ),
                encoding="utf-8",
            )
            self.assertTrue(
                any(
                    "six-column Work Units" in item
                    for item in spec_evidence.package_work_unit_findings(spec)
                )
            )
            for phase in ("draft", "in-review"):
                plan.write_text(
                    original_plan.replace('status: "completed"', f'status: "{phase}"'),
                    encoding="utf-8",
                )
                self.assertTrue(
                    any(
                        "Work Unit Task cell" in item
                        for item in spec_evidence.package_work_unit_findings(spec)
                    )
                )
            plan.write_text(original_plan, encoding="utf-8")
            original_spec = spec.read_text(encoding="utf-8")
            for phase in ("in-progress", "blocked"):
                spec.write_text(
                    original_spec.replace('status: "completed"', f'status: "{phase}"'),
                    encoding="utf-8",
                )
                self.assertIn(
                    task, spec_evidence.iter_tdd_task_files(tmp / "docs/03.specs")
                )
                self.assertEqual(
                    [plan], spec_evidence.completed_package_plans(root=tmp)
                )
                self.assertFalse(
                    any(
                        "Work Unit Task cell" in item
                        for item in spec_evidence.package_work_unit_findings(spec)
                    )
                )
            spec.write_text(original_spec, encoding="utf-8")
            malformed = task.parent / "tsk-0002-malformed.md"
            malformed.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0001-TSK-0002"\n'
                'parent_ids: ["SPEC-0001-PLAN-0001"]\nstatus: "completed"\n---\n',
                encoding="utf-8",
            )
            spec.write_text(
                original_spec.replace('status: "completed"', 'status: "in-progress"'),
                encoding="utf-8",
            )
            self.assertTrue(
                any(
                    "Acceptance Criteria" in item
                    for item in spec_evidence.package_work_unit_findings(spec)
                )
            )
            spec.write_text(original_spec, encoding="utf-8")
            malformed.unlink()
            original_task = task.read_text(encoding="utf-8")
            task.write_text(
                original_task.replace(
                    "| Sample check | test | PASS |", "| Sample check | test | FAIL |"
                ),
                encoding="utf-8",
            )
            self.assertEqual([plan], spec_evidence.completed_package_plans(root=tmp))
            failed_findings = spec_evidence.package_work_unit_findings(spec)
            self.assertTrue(
                any(
                    "required Check Sample check is unresolved" in item
                    for item in failed_findings
                ),
                failed_findings,
            )
            task.write_text(original_task, encoding="utf-8")
            original = spec_evidence.ROOT
            spec_evidence.ROOT = tmp
            try:
                self.assertEqual([], spec_evidence.validate_spec_package_promotion())
                self.plan(tmp, "| A rule | `docs/01.requirements/gone.md` | Missing |")
                findings = spec_evidence.validate_spec_package_promotion()
            finally:
                spec_evidence.ROOT = original
            self.assertEqual(1, len(findings))
            self.assertIn("does not resolve", findings[0])

    def test_an_empty_current_stage_is_valid(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            original = spec_evidence.ROOT
            spec_evidence.ROOT = tmp
            try:
                findings = spec_evidence.validate_spec_package_promotion()
            finally:
                spec_evidence.ROOT = original

        self.assertEqual([], findings)

    def test_frozen_completed_plans_are_not_semantically_revalidated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            frozen = tmp / "docs/98.archive/completed/0001-sample/plan.md"
            frozen.parent.mkdir(parents=True)
            frozen.write_text(
                "---\nstatus: completed\n---\n\n"
                "## Promotion\n\n| stale | `docs/01.requirements/gone.md` | none |\n",
                encoding="utf-8",
            )

            plans = spec_evidence.completed_package_plans(root=tmp)

        self.assertEqual([], plans)

    def test_a_declaration_without_a_row_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            findings = spec_evidence.promotion_findings(
                self.plan(tmp, ""), set(), root=tmp
            )

        self.assertEqual(1, len(findings))
        self.assertIn("has no row", findings[0])

    def test_a_target_that_does_not_exist_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            findings = spec_evidence.promotion_findings(
                self.plan(
                    tmp, "| A rule | `docs/01.requirements/0404-gone.md` | REQ |"
                ),
                set(),
                root=tmp,
            )

        self.assertEqual(1, len(findings))
        self.assertIn("does not resolve to a document that exists", findings[0])

    def test_a_target_outside_current_authority_is_reported(self) -> None:
        outside = (
            "docs/98.archive/completed/0001-sample/plan.md",
            "docs/03.specs/0001-sample/spec.md",
            "docs/90.references/0001-thing.md",
        )
        for relative in outside:
            with self.subTest(relative=relative):
                with tempfile.TemporaryDirectory() as directory:
                    tmp = Path(directory)
                    findings = spec_evidence.promotion_findings(
                        self.plan(tmp, f"| A rule | `{relative}` | none |"),
                        set(),
                        root=tmp,
                    )

                self.assertEqual(1, len(findings))
                self.assertIn(
                    "is not a contained Stage 00, 01, 02, or 05 path", findings[0]
                )

    def test_a_target_that_is_not_current_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            self.authority(tmp, "docs/01.requirements/0001-old.md", "superseded")
            findings = spec_evidence.promotion_findings(
                self.plan(
                    tmp, "| A rule | `docs/01.requirements/0001-old.md` | none |"
                ),
                set(),
                root=tmp,
            )

        self.assertEqual(1, len(findings))
        self.assertIn("declares `superseded`", findings[0])

    def test_a_named_identifier_must_resolve(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            self.authority(tmp, "docs/01.requirements/0001-now.md", "active")
            findings = spec_evidence.promotion_findings(
                self.plan(
                    tmp,
                    "| A rule | `docs/01.requirements/0001-now.md` "
                    "| REQ-0001-FR-0404 |",
                ),
                {"REQ-0001-FR-0001"},
                root=tmp,
            )

        self.assertEqual(1, len(findings))
        self.assertIn("REQ-0001-FR-0404", findings[0])
        self.assertIn("does not resolve", findings[0])

    def test_none_beside_a_promotion_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            self.authority(tmp, "docs/01.requirements/0001-now.md", "active")
            findings = spec_evidence.promotion_findings(
                self.plan(
                    tmp,
                    "| none | none | promoted nothing |\n"
                    "| A rule | `docs/01.requirements/0001-now.md` | none |",
                ),
                set(),
                root=tmp,
            )

        self.assertEqual(1, len(findings))
        self.assertIn("states `none` beside a promoted contract", findings[0])

    def test_an_explicit_none_row_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            findings = spec_evidence.promotion_findings(
                self.plan(tmp, "| none | none | promoted nothing |"), set(), root=tmp
            )

        self.assertEqual([], findings)

    def test_a_package_that_has_not_completed_is_not_read(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            self.plan(tmp, "", status="draft")
            plans = spec_evidence.completed_package_plans(root=tmp)

        self.assertEqual([], plans)


class SpecAuthorityIdentityTests(unittest.TestCase):
    """SPEC-0060: the Spec authority declares itself with the universal key."""

    @classmethod
    def setUpClass(cls) -> None:
        registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        assert registry is not None and not diagnostics
        cls.registry = registry
        cls.profile = next(item for item in registry.profiles if item.id == "sdlc:spec")

    def test_the_spec_declares_its_package_in_artifact_id(self) -> None:
        """`spec_id` on a Spec repeated the document's own identity.

        `identity_controls.declaration_key` is `artifact_id`, and the Spec was
        the one authority answering with a different key for the same value.
        """

        self.assertIn("artifact_id", self.profile.required_keys)
        self.assertNotIn("spec_id", self.profile.required_keys)
        self.assertNotIn("spec_id", self.profile.optional_keys)

    def test_a_plan_and_a_task_keep_their_owner_reference(self) -> None:
        """A current Plan or Task declares its direct parent only."""

        for profile_id in ("sdlc:plan", "sdlc:task"):
            profile = next(
                item for item in self.registry.profiles if item.id == profile_id
            )
            with self.subTest(profile=profile_id):
                self.assertIn("parent_ids", profile.required_keys)
                self.assertNotIn("spec_id", profile.required_keys)
                self.assertIn("artifact_id", profile.required_keys)
                self.assertEqual(("artifact_id",), profile.stable_identity.keys)


if __name__ == "__main__":
    unittest.main()
