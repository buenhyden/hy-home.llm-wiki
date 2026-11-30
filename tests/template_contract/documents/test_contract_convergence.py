"""Boundary regressions for the Registry/form/consumer contract slice."""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/lib"))
sys.path.insert(0, str(ROOT / "scripts/validation"))
from document_contracts import load_registry, validate_template_asset
import docs_inventory
import spec_evidence
from tests.template_contract.support.legacy_registry import generation_four_registry


class ContractConvergenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry, diagnostics = load_registry(
            ROOT / "docs/99.templates/registry.json", repo_root=ROOT
        )
        assert cls.registry is not None and not diagnostics
        cls.path = "docs/99.templates/templates/specs/spec.template.md"
        cls.form = (ROOT / cls.path).read_text()

    def test_optional_supersession_is_not_required_in_copy_source(self):
        form = re.sub(r"^supersede(?:s|d_by):.*\n", "", self.form, flags=re.M)
        self.assertEqual(
            [], validate_template_asset(self.registry, path=self.path, text=form)
        )

    def test_malformed_tokens_in_table_and_code_are_rejected(self):
        for body in ("\n| {{lower_case}} |\n", "\n```text\n{{NOT-A-TOKEN}}\n```\n"):
            with self.subTest(body=body):
                self.assertTrue(
                    validate_template_asset(
                        self.registry, path=self.path, text=self.form + body
                    )
                )

    def test_actual_identity_and_title_do_not_become_copy_defaults(self):
        for before, after in (
            ("{{ARTIFACT_ID}}", "SPEC-0042"),
            ("{{TITLE}}", "A repository-specific title"),
        ):
            with self.subTest(field=before):
                self.assertTrue(
                    validate_template_asset(
                        self.registry,
                        path=self.path,
                        text=self.form.replace(before, after),
                    )
                )

    def test_orphan_form_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for profile in self.registry.profiles:
                target = root / profile.template
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("form")
            orphan = root / "docs/99.templates/templates/specs/orphan.template.md"
            orphan.write_text("unregistered")
            with (
                patch.object(docs_inventory, "ROOT", root),
                patch.object(
                    docs_inventory, "load_registry", return_value=(self.registry, [])
                ),
            ):
                self.assertTrue(
                    any(
                        "orphan" in error
                        for error in docs_inventory.validate_template_inventory()
                    )
                )

    def test_formatter_excludes_frozen_bodies_but_keeps_live_catalogs(self):
        import yaml

        config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
        script = (ROOT / "scripts/qa/format-code-style.sh").read_text()
        hooks = (
            re.search(r"^STYLE_HOOKS=\(\n(.*?)^\)", script, re.M | re.S)
            .group(1)
            .split()
        )
        declarations = {h["id"]: h for repo in config["repos"] for h in repo["hooks"]}
        for hook in hooks:
            exclusion = declarations[hook].get("exclude", "(?!)")
            with self.subTest(hook=hook):
                for disposition in ("completed", "superseded", "retired", "resolved"):
                    self.assertTrue(
                        re.search(
                            exclusion, f"docs/98.archive/{disposition}/payload.md"
                        )
                    )
                self.assertFalse(re.search(exclusion, "docs/98.archive/README.md"))
                self.assertFalse(
                    re.search(exclusion, "docs/98.archive/tombstones/tomb-ADR-0001.md")
                )

    def test_promotion_admits_operations_and_rejects_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            operation = root / "docs/05.operations/runbooks/0001-example.md"
            operation.parent.mkdir(parents=True)
            operation.write_text('---\nstatus: "active"\n---\n')
            plan = root / "plan.md"
            for target, valid in (
                (operation.relative_to(root).as_posix(), True),
                ("docs/05.operations/../05.operations/runbooks/0001-example.md", False),
                ("docs/05.operations-lookalike/runbooks/0001-example.md", False),
            ):
                plan.write_text(
                    f"## Promotion\n\n| Operational procedure | `{target}` | Procedure |\n"
                )
                with self.subTest(target=target):
                    self.assertEqual(
                        valid,
                        not spec_evidence.promotion_findings(plan, set(), root=root),
                    )

    def test_schema_filename_has_one_responsibility(self):
        schema = json.loads(
            (
                ROOT / "docs/99.templates/contracts/document-frontmatter.schema.json"
            ).read_text()
        )
        self.assertTrue(schema["$id"].endswith("/document-frontmatter.schema.json"))
        self.assertFalse(
            (ROOT / "docs/99.templates/contracts/frontmatter.schema.json").exists()
        )
        self.assertNotIn("required", schema)
        self.assertNotIn("enum", schema["properties"]["component"])
        # Generic ID syntax is legal to the value grammar; the profile must
        # still reject an identifier that does not belong to its bound path.
        self.assertTrue(
            re.fullmatch(schema["properties"]["artifact_id"]["pattern"], "OTHER-0001")
        )
        from document_contracts import validate_document
        from tests.template_contract.support.diagnostic_emission_support import (
            document,
            governed_spec_document,
        )

        path = governed_spec_document()
        original = document(path).replace(
            'status: "in-progress"', 'status: "approved"', 1
        )
        self.assertEqual([], validate_document(self.registry, path=path, text=original))
        text = re.sub(
            r"^artifact_id:.*$",
            'artifact_id: "OTHER-0001"',
            original,
            count=1,
            flags=re.M,
        )
        self.assertTrue(validate_document(self.registry, path=path, text=text))

    def test_semver_grammar_is_shared_with_schema(self):
        from document_content import _valid_version

        schema = json.loads(
            (
                ROOT / "docs/99.templates/contracts/document-frontmatter.schema.json"
            ).read_text()
        )
        for value, valid in [
            ("1.2.3", True),
            ("1.2.3-rc.1+build.7", True),
            ("01.2.3", False),
            ("1.2", False),
            ("1.2.3-01", False),
        ]:
            with self.subTest(value=value):
                self.assertEqual(valid, _valid_version(value))
                self.assertEqual(
                    valid,
                    bool(
                        re.fullmatch(schema["properties"]["version"]["pattern"], value)
                    ),
                )

    def test_native_envelope_exemption_is_explicit(self):
        data = json.loads((ROOT / "docs/99.templates/registry.json").read_text())
        for profile in data["profiles"]:
            if profile["exception_class"] == "native-format":
                self.assertEqual({"mode": "absent"}, profile["frontmatter"])

    @staticmethod
    def coverage_package(root: Path, number: str, criterion: str) -> tuple[Path, Path]:
        from tests.template_contract.profiles.test_readiness_commands import (
            TddCoverageSummaryTests,
        )

        package = root / f"docs/03.specs/{number}-fixture"
        task = package / "tasks/tsk-0001-fixture.md"
        TddCoverageSummaryTests.write_task(
            task, task_id="TSK-0001", kind="documentation", red="NOT_APPLICABLE"
        )
        spec = package / "spec.md"
        spec.write_text(
            f'---\ntype: "sdlc/spec"\nartifact_id: "SPEC-{number}"\nstatus: "completed"\n---\n## Acceptance Criteria\n{criterion}\n'
        )
        (package / "plan.md").write_text(
            f'---\ntype: "sdlc/plan"\nartifact_id: "SPEC-{number}-PLAN-0001"\nparent_ids: ["SPEC-{number}"]\nstatus: "completed"\n---\n'
            "## Work Units\n| Work Unit | Criteria | Work | Dependencies | Task | Verification |\n| --- | --- | --- | --- | --- | --- |\n"
            f"| WU-1 | {criterion} | Implement | none | [TSK-0001](tasks/tsk-0001-fixture.md) | proof; Task acceptance: AC-1 |\n"
            "## Promotion\n| Durable contract | Target | Evidence |\n| --- | --- | --- |\n| none | fixture only | no durable contract |\n"
        )
        task.write_text(
            task.read_text().replace(
                "\n\n## Review and Completion",
                "\n| Independent review | fixture reviewer | PASS | fixture verdict only |\n\n## Review and Completion",
            )
        )
        return spec, task

    @staticmethod
    def retain_fixture(root: Path) -> None:
        registry = root / "docs/99.templates/registry.json"
        registry.parent.mkdir(parents=True, exist_ok=True)
        registry.write_text(generation_four_registry(ROOT), encoding="utf-8")
        for args in (
            ("init", "-q"),
            ("add", "."),
            (
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.test",
                "commit",
                "-qm",
                "fixture proof",
            ),
        ):
            subprocess.run(["git", *args], cwd=root, capture_output=True, check=True)

    def test_work_unit_coverage_requires_real_task_and_completed_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec, task = self.coverage_package(root, "0001", "AC-0001-001")
            self.retain_fixture(root)
            passing = task.read_text()
            self.assertEqual([], spec_evidence.package_work_unit_findings(spec))
            task.unlink()
            self.assertTrue(spec_evidence.package_work_unit_findings(spec))
            task.write_text(
                passing.replace('status: "completed"', 'status: "in-progress"')
            )
            self.assertTrue(spec_evidence.package_work_unit_findings(spec))
            task.write_text(
                passing.replace(
                    "| GREEN | focused corrective test | PASS |",
                    "| GREEN | focused corrective test | FAIL |",
                )
            )
            self.assertTrue(spec_evidence.package_work_unit_findings(spec))
            task.write_text(
                passing.replace('status: "completed"', 'status: "cancelled"')
            )
            self.assertTrue(spec_evidence.package_work_unit_findings(spec))
            task.write_text(passing)
            self.assertEqual([], spec_evidence.package_work_unit_findings(spec))
            plan = spec.parent / "plan.md"
            plan.write_text(plan.read_text().replace("AC-0001-001", "AC-0001-002"))
            self.assertTrue(spec_evidence.package_work_unit_findings(spec))

    def test_short_acceptance_id_requires_plan_work_unit_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec, task = self.coverage_package(root, "0001", "AC-01")
            self.retain_fixture(root)
            plan = spec.parent / "plan.md"
            passing = plan.read_text()
            plan.write_text(passing.replace("AC-01", "AC-02"))
            findings = spec_evidence.package_work_unit_findings(spec)
            self.assertTrue(any("AC-01" in item for item in findings), findings)
            plan.write_text(passing)
            passing_task = task.read_text()
            task.unlink()
            self.assertTrue(spec_evidence.package_work_unit_findings(spec))
            task.write_text(passing_task)
            self.assertEqual([], spec_evidence.package_work_unit_findings(spec))

    def test_short_acceptance_traceability_uses_complete_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "spec.md"
            spec.write_text("## Acceptance Criteria\nAC-01\n## Traceability\nAC-010\n")

            findings = spec_evidence.spec_traceability_findings(spec, set())
            self.assertEqual(2, len(findings), findings)
            self.assertTrue(
                any("AC-01 is declared but not traced" in x for x in findings)
            )
            self.assertTrue(
                any("AC-010 is traced but not declared" in x for x in findings)
            )

    def test_completed_work_unit_accepts_cross_package_assignee(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec, _ = self.coverage_package(root, "0001", "AC-0001-001")
            _, receiver = self.coverage_package(root, "0002", "AC-0002-001")
            plan = spec.parent / "plan.md"
            plan.write_text(
                plan.read_text().replace(
                    "[TSK-0001](tasks/tsk-0001-fixture.md)",
                    "[SPEC-0002-TSK-0001](../0002-fixture/tasks/tsk-0001-fixture.md)",
                )
            )
            self.retain_fixture(root)
            self.assertEqual([], spec_evidence.package_work_unit_findings(spec))
            passing = receiver.read_text()
            receiver.unlink()
            self.assertTrue(spec_evidence.package_work_unit_findings(spec))
            receiver.write_text(
                passing.replace(
                    "| AC-1 | Verify the fixture. | accepted |",
                    "| AC-1 | Verify the fixture. | rejected |",
                )
            )
            findings = spec_evidence.package_work_unit_findings(spec)
            self.assertTrue(
                any(
                    "Work Unit Task completion or required acceptance evidence is unavailable"
                    in finding
                    for finding in findings
                ),
                findings,
            )
            receiver.write_text(
                passing.replace('status: "completed"', 'status: "in-progress"')
            )
            findings = spec_evidence.package_work_unit_findings(spec)
            self.assertTrue(
                any(
                    "Work Unit Task completion or required acceptance evidence is unavailable"
                    in finding
                    for finding in findings
                ),
                findings,
            )
            receiver.write_text(passing)
            self.assertEqual([], spec_evidence.package_work_unit_findings(spec))

    def test_index_generator_reads_type_not_retired_classifier(self):
        script = (ROOT / "scripts/docs/update-doc-readme-index.sh").read_text()
        function = script[
            script.index("def doc_type(") : script.index("def normalize_link_target(")
        ]
        namespace = {"Path": Path}
        exec(compile(function, "readme-index-doc-type", "exec"), namespace)
        self.assertEqual(
            "sdlc/plan",
            namespace["doc_type"](ROOT / "AGENTS.md", {"type": "sdlc/plan"}),
        )
