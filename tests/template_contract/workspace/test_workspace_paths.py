#!/usr/bin/env python3
"""Verify that every producer writes only to its registered workspace path."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
import workspace_constants  # noqa: E402
from tests.template_contract.support.workspace_support import (  # noqa: F401
    WorkspacePathTestCase,
    _build_workspace,
    _fixture_inventory,
)
import workspace_paths as path_references  # noqa: E402


class ProducerPathTests(WorkspacePathTestCase):
    def test_task_evidence_exemption_requires_typed_well_formed_table(self) -> None:
        preview = "_workspace/repo-support/previews/release-template"
        header = (
            '---\ntitle: "Evidence fixture"\nversion: "0.1.0"\n'
            'type: "sdlc/task"\nstatus: "completed"\nowner: "qa-inspector"\n'
            'updated: "2026-10-08"\nlayer: "specs"\n'
            'artifact_id: "SPEC-0005-TSK-0001"\nparent_ids: ["SPEC-0005-PLAN"]\n'
            "---\n\n# Evidence fixture\n\n"
        )
        section = (
            "## Verification Evidence\n\n"
            "| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n"
            f"| Release preparation | recorded PASS release-prep --output-dir {preview} | PASS | Preview inspected |\n"
        )
        for case, relative, content in (
            (
                "non-Task path",
                "docs/03.specs/0005-current-workspace/notes.md",
                header + section,
            ),
            (
                "malformed frontmatter",
                "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md",
                header.replace('type: "sdlc/task"', "type: [") + section,
            ),
            (
                "missing type",
                "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md",
                header.replace('type: "sdlc/task"\n', "") + section,
            ),
            (
                "wrong type",
                "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md",
                header.replace('type: "sdlc/task"', 'type: "sdlc/plan"') + section,
            ),
            (
                "missing evidence section",
                "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md",
                header + section.replace("## Verification Evidence", "## Notes"),
            ),
            (
                "duplicate evidence section",
                "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md",
                header + section + "\n## Verification Evidence\n\nOther note.\n",
            ),
            (
                "noncanonical heading whitespace",
                "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md",
                header
                + section.replace(
                    "## Verification Evidence\n", "## Verification Evidence \n"
                ),
            ),
            (
                "wrong table header",
                "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md",
                header + section.replace("Command or review", "Command"),
            ),
            (
                "wrong table separator",
                "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md",
                header + section.replace("| --- | --- | --- | --- |", "| --- | --- |"),
            ),
            (
                "missing result cell",
                "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md",
                header
                + section.replace(
                    "| PASS | Preview inspected |", "| | Preview inspected |"
                ),
            ),
            (
                "wrong row shape",
                "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md",
                header + section.replace("| PASS | Preview inspected |", "| PASS |"),
            ),
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / relative
                target.parent.mkdir(parents=True)
                target.write_text(content, encoding="utf-8")
                self.initialize_fixture_repository(root)
                errors = path_references.validate_tracked_references(root)
                self.assertTrue(
                    any("[PATH_OWNERSHIP]" in error for error in errors),
                    errors,
                )

    def test_task_evidence_records_registered_preview_without_claiming_ownership(
        self,
    ) -> None:
        preview = "_workspace/repo-support/previews/release-template"
        task_path = "docs/03.specs/0005-current-workspace/tasks/tsk-0001-evidence.md"
        task_header = (
            '---\ntitle: "Evidence fixture"\nversion: "0.1.0"\n'
            'type: "sdlc/task"\nstatus: "completed"\nowner: "qa-inspector"\n'
            'updated: "2026-10-08"\nlayer: "specs"\n'
            'artifact_id: "SPEC-0005-TSK-0001"\nparent_ids: ["SPEC-0005-PLAN"]\n'
            "---\n\n# Evidence fixture\n\n"
        )
        evidence = (
            "## Verification Evidence\n\n"
            "| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n"
            f"| Release preparation | recorded PASS release-prep --output-dir {preview} | PASS | Preview inspected |\n"
        )
        for case, relative, content, diagnostic in (
            ("recorded Task row", task_path, task_header + evidence, None),
            (
                "unregistered Task path",
                task_path,
                task_header
                + evidence.replace(preview, "_workspace/legacy/release-template"),
                "[TRACKED_TOPOLOGY]",
            ),
            (
                "Task prose outside evidence",
                task_path,
                task_header + evidence + f"\n## Notes\n\nRun --output-dir {preview}.\n",
                "[PATH_OWNERSHIP]",
            ),
            (
                "live script",
                "scripts/probe.sh",
                f"#!/usr/bin/env bash\nrelease-prep --output-dir {preview}\n",
                "[PATH_OWNERSHIP]",
            ),
            (
                "live workflow",
                ".github/workflows/probe.yml",
                f"name: fixture\nrun: release-prep --output-dir {preview}\n",
                "[PATH_OWNERSHIP]",
            ),
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / relative
                target.parent.mkdir(parents=True)
                target.write_text(content, encoding="utf-8")
                self.initialize_fixture_repository(root)
                result = self.run_validator(root)
                output = result.stdout + result.stderr
                in_process = path_references.validate_tracked_references(root)
                if diagnostic is None:
                    self.assertEqual(0, result.returncode, output)
                    self.assertEqual([], in_process)
                else:
                    self.assertNotEqual(0, result.returncode, output)
                    self.assertIn(diagnostic, output)
                    self.assertTrue(
                        any(diagnostic in error for error in in_process),
                        in_process,
                    )

    def test_retired_ci_output_and_retained_release_output_boundaries(self) -> None:
        for relative, valid in (
            (".github/workflows/ci-global.yml", True),
            (".github/workflows/release-template-pr.yml", False),
        ):
            with (
                self.subTest(relative=relative),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                target = root / relative
                target.parent.mkdir(parents=True)
                target.write_text("name: fixture\njobs: {}\n", encoding="utf-8")
                self.initialize_fixture_repository(root)
                result = self.run_validator(root)
                if valid:
                    self.assertEqual(
                        0, result.returncode, result.stdout + result.stderr
                    )
                else:
                    self.assertNotEqual(0, result.returncode)
                    self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_untracked_common_skill_cannot_bypass_output_ownership(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.initialize_fixture_repository(root)
            skill = root / ".agents/skills/governance-audit/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "Write `_workspace/repo-support/audit/governance.md`.\n",
                encoding="utf-8",
            )
            result = self.run_validator(root)
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_python_registry_rejects_inert_or_malformed_split_roots(self) -> None:
        registry_sources = {
            "inert-string": (
                "PATH_ALLOWED_PREFIXES = {\n"
                "    'scripts/producer.sh': "
                "'\"' '_workspace' '\" / \"repo-support\" / \"audit\"',\n"
                "}\n"
            ),
            "plain-generic-boundary": 'GENERIC_BOUNDARIES = {"_workspace"}\n',
            "wrong-registry-assignment": (
                "PATH_ALLOWED_PREFIXES = {\n"
                "    'scripts/producer.sh': "
                "(('marker', '_workspace', 'repo-support', 'audit'),),\n"
                "}\n"
            ),
            "malformed-output-contract": (
                "PYTHON_OUTPUT_CONTRACTS = {\n"
                "    'scripts/producer.py': "
                "(('OUT_DIR', 'REPO_ROOT', "
                "('_workspace', 'repo-support', 'audit')),),\n"
                "}\n"
            ),
        }
        for fixture, source in registry_sources.items():
            with (
                self.subTest(fixture=fixture),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                owner = root / "scripts/validation/workspace_constants.py"
                owner.parent.mkdir(parents=True)
                owner.write_text(source, encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(
                    "plain workspace root is prohibited",
                    result.stdout + result.stderr,
                )

    def test_validation_tests_are_not_production_reference_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            test_literal = root / "tests/template_contract/workspace/test_literal.py"
            test_literal.parent.mkdir(parents=True)
            test_literal.write_text(
                'EXAMPLE = "_workspace/legacy/test-only.txt"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            production_literal = root / "scripts/validation/literal.py"
            production_literal.parent.mkdir(parents=True)
            production_literal.write_text(
                'EXAMPLE = "_workspace/legacy/test-only.txt"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("unregistered workspace path", result.stdout + result.stderr)

    def test_workspace_path_exception_surfaces_are_absent(self) -> None:
        manifest = (
            ROOT
            / "tests/template_contract/fixtures"
            / ("workspace-path-line-" + "exceptions.json")
        )
        combined = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (
                ROOT / "scripts/validation/workspace_paths.py",
                ROOT / "scripts/validation/workspace_python_values.py",
                ROOT / "scripts/validation/workspace_constants.py",
                ROOT / "scripts/validation/workspace_shell_tokens.py",
            )
        )

        self.assertFalse(manifest.exists())
        for retired in (
            "PATH_" + "EXCEPTION",
            "workspace-path-line-" + "exceptions",
            "load_workspace_path_" + "exceptions",
            "line_" + "digest",
            "OWNERSHIP_" + "EXEMPT",
        ):
            with self.subTest(retired=retired):
                self.assertNotIn(retired, combined)

    def test_schema_token_type_is_benign_but_bare_access_key_is_rejected(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            analysis = root / "_workspace/repo-support/analysis/schema"
            analysis.mkdir(parents=True)
            (analysis / "contract.yaml").write_text(
                "properties:\n  token: string\n", encoding="utf-8"
            )

            benign = self.run_validator(root, workspace_root=root / "_workspace")

            self.assertEqual(0, benign.returncode, benign.stdout + benign.stderr)
            access_key = "AKIA" + "A" * 16
            key_file = analysis / "probe.txt"
            key_file.write_text(f"identifier {access_key}\n", encoding="utf-8")

            rejected = self.run_validator(root, workspace_root=root / "_workspace")

            self.assertNotEqual(0, rejected.returncode)
            output = rejected.stdout + rejected.stderr
            self.assertIn("_workspace/repo-support/analysis/schema/probe.txt", output)
            self.assertNotIn(access_key, output)

    def test_an_uninspected_file_is_refused_without_being_called_a_secret(
        self,
    ) -> None:
        """A file above the read limit is refused, and said to be unread.

        Both halves matter. Reporting it as clean would let an oversized file
        carry anything; reporting it as a credential finding sends a reader
        hunting for a secret in a file the validator never opened.
        """

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            previews = root / "_workspace/repo-support/previews/site"
            previews.mkdir(parents=True)
            oversized = previews / "index.json"
            oversized.write_text("a" * (2 * 1024 * 1024 + 1), encoding="utf-8")

            result = self.run_validator(root, workspace_root=root / "_workspace")

            output = result.stdout + result.stderr
            self.assertNotEqual(0, result.returncode, output)
            self.assertIn("[UNINSPECTABLE_CONTENT]", output)
            self.assertNotIn("[SECRET_CONTENT]", output)

            oversized.write_text("nothing to hide\n", encoding="utf-8")
            access_key = "AKIA" + "B" * 16
            (previews / "probe.txt").write_text(
                f"identifier {access_key}\n", encoding="utf-8"
            )

            still_detects = self.run_validator(root, workspace_root=root / "_workspace")

            detected = still_detects.stdout + still_detects.stderr
            self.assertNotEqual(0, still_detects.returncode)
            self.assertIn("[SECRET_CONTENT]", detected)
            self.assertNotIn("[UNINSPECTABLE_CONTENT]", detected)
            self.assertNotIn(access_key, detected)

    def test_a_preview_copy_of_a_tracked_file_is_not_rescanned(self) -> None:
        """A release preview copies tracked files the repository scanners
        already cover; only a copy that differs from its tracked blob, or a file
        nothing tracks, is scanned again."""

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            sample = "pass" + 'word = "x1y2z3"\n'
            (root / "sample.sh").write_text(sample, encoding="utf-8")
            (root / ".env.example").write_text("EXAMPLE=\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            preview = root / "_workspace/repo-support/previews/release-template"
            preview.mkdir(parents=True)
            (preview / "sample.sh").write_text(sample, encoding="utf-8")
            (preview / ".env.example").write_text("EXAMPLE=\n", encoding="utf-8")

            identical = self.run_validator(root, workspace_root=root / "_workspace")
            self.assertEqual(
                0, identical.returncode, identical.stdout + identical.stderr
            )

            (preview / "sample.sh").write_text(sample + "# edited\n", encoding="utf-8")
            edited = self.run_validator(root, workspace_root=root / "_workspace")
            self.assertIn("[SECRET_CONTENT]", edited.stdout + edited.stderr)

            (preview / "sample.sh").unlink()
            (preview / "other.sh").write_text(sample, encoding="utf-8")
            untracked = self.run_validator(root, workspace_root=root / "_workspace")
            self.assertIn("[SECRET_CONTENT]", untracked.stdout + untracked.stderr)

    def test_a_preview_copy_is_compared_with_the_working_tree(self) -> None:
        """The repository secret scan reads the working tree, so a preview copy
        of staged bytes the working tree no longer holds is scanned again, and
        a copy too large to read is still refused."""

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            staged = "pass" + 'word = "x1y2z3"\n'
            (root / "sample.sh").write_text(staged, encoding="utf-8")
            large = "a" * (2 * 1024 * 1024 + 1)
            (root / "large.txt").write_text(large, encoding="utf-8")
            self.initialize_fixture_repository(root)
            (root / "sample.sh").write_text("echo clean\n", encoding="utf-8")
            preview = root / "_workspace/repo-support/previews/release-template"
            preview.mkdir(parents=True)
            (preview / "sample.sh").write_text(staged, encoding="utf-8")
            (preview / "large.txt").write_text(large, encoding="utf-8")

            result = self.run_validator(root, workspace_root=root / "_workspace")

            output = result.stdout + result.stderr
            self.assertIn("[SECRET_CONTENT]", output)
            self.assertIn("[UNINSPECTABLE_CONTENT]", output)

    def test_benign_authoring_artifact_name_is_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            artifact = root / "_workspace/repo-support/analysis/docs/authoring-notes.md"
            artifact.parent.mkdir(parents=True)
            artifact.write_text("No credentials are stored here.\n", encoding="utf-8")

            result = self.run_validator(root, workspace_root=root / "_workspace")

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_trailing_comment_marker_does_not_mask_split_wrong_output_path(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            producer = root / "scripts/harness/generate-repo-intelligence.py"
            producer.parent.mkdir(parents=True)
            producer.write_text(
                'OUTPUT = ROOT / "_workspace" / "repo-support" / "audit"  '
                '# "_workspace" / "repo-support" / "intelligence" / '
                '"repository"\n',
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_changed_skill_registered_wrong_leaf_requires_exact_ownership(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / ".agents/skills/governance-audit/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "Generate the current governance report in "
                "`_workspace/repo-support/audit/governance.md`.\n",
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_registered_prefixes_reject_traversal_and_cross_leaf_escape(
        self,
    ) -> None:
        cases = {
            "scripts/qa/generate-sbom.sh": (
                'OUTPUT_DIR="_workspace/repo-support/audit/../../../tracked-output"\n'
            ),
            ".github/workflows/ai-remediation.yml": (
                "output: _workspace/diagnostics/ci/../../../tracked-output\n"
            ),
        }
        for relative, content in cases.items():
            with (
                self.subTest(relative=relative),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                path = root / relative
                path.parent.mkdir(parents=True)
                path.write_text(content, encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(relative, result.stdout + result.stderr)

    def test_registered_prefixes_reject_trailing_dot_segments(self) -> None:
        for segment in (".", ".."):
            with (
                self.subTest(segment=segment),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                relative = "scripts/qa/generate-sbom.sh"
                path = root / relative
                path.parent.mkdir(parents=True)
                path.write_text(
                    f'OUTPUT_DIR="_workspace/repo-support/audit/{segment}"\n',
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(relative, result.stdout + result.stderr)

    def test_context_free_legacy_keyword_does_not_allow_active_root_output(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            policy = root / "docs/policy.md"
            policy.parent.mkdir(parents=True)
            policy.write_text(
                "Current legacy mode: write `_workspace/legacy/current.txt`.\n",
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("docs/policy.md", result.stdout + result.stderr)

    def test_active_direct_root_copy_instruction_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "docs/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "Copy existing files directly to `_workspace/`.\n",
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("docs/SKILL.md", result.stdout + result.stderr)

    def test_natural_generate_in_direct_root_instruction_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "docs/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "Generate the current report in `_workspace/`.\n",
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("docs/SKILL.md", result.stdout + result.stderr)

    def test_split_python_owner_rejects_inert_expected_markers(self) -> None:
        expected = '"_workspace" / "repo-support" / "intelligence" / "repository"'
        inert_sources = {
            "normal-string": f"MARKER = '{expected}'\n",
            "module-docstring": f'"""Expected: {expected}."""\n',
            "dead-branch": (f"if False:\n    OUT_DIR = REPO_ROOT / {expected}\n"),
        }
        for marker_kind, inert_source in inert_sources.items():
            with (
                self.subTest(marker_kind=marker_kind),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                producer = root / "scripts/harness/generate-repo-intelligence.py"
                producer.parent.mkdir(parents=True)
                producer.write_text(
                    inert_source
                    + 'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / "audit"\n',
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("[PATH_AGREEMENT]", result.stdout + result.stderr)

    def test_current_history_surfaces_do_not_blanket_exempt_new_commands(
        self,
    ) -> None:
        historical_paths = (
            "docs/00.agent-governance/policy-change-log.md",
            "docs/90.references/research/current/report.md",
            "docs/90.references/audits/current/report.md",
        )
        for relative in historical_paths:
            with (
                self.subTest(relative=relative),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                document = root / relative
                document.parent.mkdir(parents=True)
                document.write_text(
                    "Current command: write `_workspace/legacy/current.txt`.\n",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(relative, result.stdout + result.stderr)

    def test_active_implementation_plan_is_not_a_historical_path_exemption(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = root / "docs/03.specs/0005-current-workspace/plan.md"
            plan.parent.mkdir(parents=True)
            plan.write_text(
                "Current command: write `_workspace/legacy/current.txt`.\n",
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn(
                plan.relative_to(root).as_posix(), result.stdout + result.stderr
            )

    def test_output_kind_and_generic_log_misplacement_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            workspace = root / "_workspace"
            misplaced = (
                "diagnostics/ci/sbom.json",
                "repo-support/audit/hook-errors.txt",
                "repo-support/analysis/task/debug.log",
            )
            for relative in misplaced:
                path = workspace / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("[REDACTED]\n", encoding="utf-8")

            result = self.run_validator(root, workspace_root=workspace)

            self.assertNotEqual(0, result.returncode)
            output = result.stdout + result.stderr
            for relative in misplaced:
                self.assertIn(
                    f"_workspace/{relative}",
                    output,
                )

    def test_release_preview_is_restricted_to_registered_preview_root(self) -> None:
        result = run(
            [
                "bash",
                "scripts/setup/prepare-release-template.sh",
                "--dry-run",
                "--output-dir",
                "_workspace/repo-support/analysis/release-template",
            ],
            cwd=ROOT,
        )

        self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("repo-support/previews", result.stdout + result.stderr)

    def test_release_preview_registered_path_is_accepted_in_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            result = run(
                [
                    "bash",
                    "scripts/setup/prepare-release-template.sh",
                    "--dry-run",
                    "--output-dir",
                    "_workspace/repo-support/previews/release-template",
                ],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertFalse(
                (root / "_workspace/repo-support/previews/release-template").exists()
            )

    def test_support_producers_write_only_to_registered_scoped_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dispatch = run(
                [
                    "bash",
                    str(ROOT / "scripts/harness/dispatch-subagent.sh"),
                    "docs",
                    "fixture",
                ],
                cwd=root,
            )
            self.assertEqual(0, dispatch.returncode, dispatch.stdout + dispatch.stderr)
            packets = list(
                (root / "_workspace/repo-support/dispatch").glob(
                    "*-fixture/dispatch.md"
                )
            )
            self.assertEqual(1, len(packets))
            legacy_dispatch = root / "_workspace/dispatch"
            self.assertFalse(legacy_dispatch.exists())

    def test_intelligence_and_sbom_producers_use_registered_support_leaves(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for source in (
                ROOT / "scripts/harness/generate-repo-intelligence.py",
                ROOT / "scripts/qa/generate-sbom.sh",
                ROOT / "scripts/lib/stack-discovery.sh",
            ):
                destination = root / source.relative_to(ROOT)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)

            intelligence = run(
                [sys.executable, "scripts/harness/generate-repo-intelligence.py"],
                cwd=root,
            )
            sbom = run(["bash", "scripts/qa/generate-sbom.sh"], cwd=root)

            self.assertEqual(
                0, intelligence.returncode, intelligence.stdout + intelligence.stderr
            )
            intelligence_root = root / "_workspace/repo-support/intelligence/repository"
            self.assertEqual(
                {"architecture.mmd", "repo_map.json", "summary.md"},
                {path.name for path in intelligence_root.iterdir()},
            )
            self.assertEqual(0, sbom.returncode, sbom.stdout + sbom.stderr)
            self.assertTrue(
                (root / "_workspace/repo-support/audit/sbom.json").is_file()
            )
            legacy_intelligence = root / "_workspace/intelligence"
            self.assertFalse(legacy_intelligence.exists())
            self.assertFalse((root / "_workspace/audit").exists())

    def test_bootstrap_dry_run_is_console_only(self) -> None:
        # The tree carries its own tracked index, so a fresh fixture is not
        # empty of `_workspace`. What a dry run must not do is add anything
        # beside that index, which is what both assertions now read.
        index_only = {workspace_constants.WORKSPACE_INDEX_NAME}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_release_workspace(root)
            workspace = root / "_workspace"
            self.assertEqual(index_only, {path.name for path in workspace.iterdir()})

            result = run(
                [
                    "bash",
                    "scripts/setup/bootstrap-project.sh",
                    "--dry-run",
                    *BOOTSTRAP_ARGS,
                ],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(index_only, {path.name for path in workspace.iterdir()})


class ProviderNativeAdrWorkspacePathAuthorityTests(unittest.TestCase):
    def run_validator(self, root: Path) -> subprocess.CompletedProcess[str]:
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        return run(
            [
                sys.executable,
                str(WORKSPACE_PATH_VALIDATOR),
                "paths",
                "--repo-root",
                str(root),
            ],
            cwd=root,
        )

    def test_provider_native_adr_owns_exact_transient_coordination_leaves(
        self,
    ) -> None:
        current = (
            "docs/02.architecture/decisions/0015-provider-native-runtime-boundaries.md"
        )
        expected = ("_workspace/repo-support/dispatch/",)

        self.assertEqual(expected, workspace_constants.PATH_REQUIREMENTS[current])
        self.assertEqual(
            tuple(item.rstrip("/") for item in expected),
            workspace_constants.PATH_ALLOWED_PREFIXES[current],
        )

    def test_provider_native_adr_rejects_broad_and_unregistered_routes(
        self,
    ) -> None:
        relative = (
            "docs/02.architecture/decisions/0015-provider-native-runtime-boundaries.md"
        )
        workspace_prefix = "_" + "workspace"
        cases = {
            "registered": (
                "Dispatch uses `_workspace/repo-support/dispatch/`.\n",
                False,
            ),
            "broad": (
                f"Coordination uses `{workspace_prefix}/repo-support/`.\n",
                True,
            ),
            "unregistered": (
                f"Parity state uses `{workspace_prefix}/repo-support/provider-parity/`.\n",
                True,
            ),
        }
        for name, (content, rejected) in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")

                result = self.run_validator(root)
                output = result.stdout + result.stderr

                if rejected:
                    self.assertNotEqual(0, result.returncode, output)
                    self.assertIn("[TRACKED_TOPOLOGY]", output)
                else:
                    self.assertEqual(0, result.returncode, output)


if __name__ == "__main__":
    unittest.main()
