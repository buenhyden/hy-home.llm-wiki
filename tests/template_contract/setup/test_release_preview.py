#!/usr/bin/env python3
"""Verify the release template preview build."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest
from tests.template_contract.support.profile_migration_support import (
    retained_migration_row,
)

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import (  # noqa: F401
    WorkspacePathTestCase,
    _build_workspace,
    _fixture_inventory,
)


class ReleasePreviewTests(unittest.TestCase):
    def test_changelog_ref_must_equal_actual_origin_main_commit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            main_oid = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip()
            changelog = root / "CHANGELOG.md"
            changelog.write_text(
                "# Changelog\n\n## [v1.2.3] - 2026-10-07\n"
                "<!-- release-source: " + main_oid + "; previous-tag: none -->\n\n"
                "### Added\n- Reviewed change\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "CHANGELOG.md"], cwd=root, check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "-qm",
                    "notes",
                ],
                cwd=root,
                check=True,
            )
            wrong_reachable = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip()
            subprocess.run(
                ["git", "update-ref", "refs/remotes/origin/main", main_oid],
                cwd=root,
                check=True,
            )
            self.assertNotEqual(main_oid, wrong_reachable)
            result = run(
                [
                    "bash",
                    "scripts/setup/prepare-release-template.sh",
                    "--output-dir",
                    "_workspace/repo-support/previews/release-template",
                    "--changelog-ref",
                    wrong_reachable,
                ],
                cwd=root,
            )
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("origin/main", result.stdout + result.stderr)

    def test_strict_distribution_validates_native_versioned_changelog(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            preview = Path(directory) / "release"
            copy_release_workspace(preview)
            changelog = preview / "CHANGELOG.md"
            valid = (
                "# Changelog\n\n"
                "## [v1.2.3] - 2026-10-07\n"
                "<!-- release-source: " + "a" * 40 + "; previous-tag: none -->\n\n"
                "### Added\n\n- A reviewed change.\n"
            )

            def validate(text: str | None) -> subprocess.CompletedProcess[str]:
                if text is None:
                    changelog.unlink(missing_ok=True)
                else:
                    changelog.write_text(text, encoding="utf-8")
                return run(
                    [
                        "python3",
                        "scripts/validation/workspace.py",
                        "template-distribution",
                        "--strict",
                    ],
                    cwd=preview,
                    env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)},
                )

            accepted = validate(valid)
            self.assertEqual(0, accepted.returncode, accepted.stdout + accepted.stderr)
            for name, content in (
                ("frontmatter", "---\ntitle: Changelog\n---\n" + valid),
                ("wrong title", valid.replace("# Changelog", "# Release Notes", 1)),
                ("malformed version", valid.replace("v1.2.3", "version-one", 1)),
                (
                    "malformed provenance",
                    valid.replace("release-source:", "source:", 1),
                ),
                ("empty release", "# Changelog\n"),
            ):
                with self.subTest(name=name):
                    rejected = validate(content)
                    self.assertNotEqual(0, rejected.returncode, content)
                    self.assertIn(
                        "CHANGELOG", (rejected.stdout + rejected.stderr).upper()
                    )

    def test_snapshot_does_not_recreate_parents_of_deleted_sources(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            (source / "README.md").write_text("fixture\n", encoding="utf-8")
            target = Path(directory) / "snapshot"
            target.mkdir()
            deleted = b"docs/00.agent-governance/policies/obsolete.md"
            with mock.patch.dict(
                _build_workspace.__globals__,
                ROOT=source,
                _fixture_inventory=lambda: (
                    (b"README.md", deleted),
                    frozenset({deleted}),
                ),
            ):
                _build_workspace(target)
            self.assertFalse(os.path.lexists(target / "docs/00.agent-governance"))
            self.assertTrue((target / "README.md").is_file())

    @staticmethod
    def run_release_prep(
        root: Path,
        *,
        dry_run: bool,
    ) -> subprocess.CompletedProcess[str]:
        command = ["bash", "scripts/setup/prepare-release-template.sh"]
        if dry_run:
            command.append("--dry-run")
        command.extend(
            [
                "--output-dir",
                "_workspace/repo-support/previews/release-template",
            ]
        )
        return run(command, cwd=root)

    def test_generated_registry_strips_maintenance_controls(self) -> None:
        import json

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            source = root / "docs/99.templates/registry.json"
            original = json.loads(source.read_bytes())
            original["lifecycle_controls"]["profile_migrations"] = [
                retained_migration_row()
            ]
            source.write_text(json.dumps(original))
            before = source.read_bytes()
            self.assertIn("profile_migrations", original["lifecycle_controls"])
            self.assertIn(
                "spec_plan_authority_adoption", original["lifecycle_controls"]
            )
            result = self.run_release_prep(root, dry_run=False)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            preview = root / "_workspace/repo-support/previews/release-template"
            target = preview / "docs/99.templates/registry.json"
            generated = json.loads(target.read_bytes())
            self.assertNotIn("profile_migrations", generated["lifecycle_controls"])
            self.assertNotIn(
                "spec_plan_authority_adoption", generated["lifecycle_controls"]
            )
            self.assertEqual(
                original["lifecycle_controls"]["document_contract_cutover"],
                generated["lifecycle_controls"]["document_contract_cutover"],
            )
            self.assertEqual(before, source.read_bytes())
            generated["lifecycle_controls"]["profile_migrations"] = original[
                "lifecycle_controls"
            ]["profile_migrations"]
            generated["lifecycle_controls"]["spec_plan_authority_adoption"] = original[
                "lifecycle_controls"
            ]["spec_plan_authority_adoption"]
            target.write_text(json.dumps(generated))
            rejected = run(
                [
                    "python3",
                    "scripts/validation/workspace.py",
                    "template-distribution",
                    "--strict",
                ],
                cwd=preview,
                env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)},
            )
            self.assertEqual(1, rejected.returncode, rejected.stdout + rejected.stderr)
            self.assertIn("profile_migrations", rejected.stdout)
            generated["lifecycle_controls"].pop("profile_migrations")
            target.write_text(json.dumps(generated))
            adoption_rejected = run(
                [
                    "python3",
                    "scripts/validation/workspace.py",
                    "template-distribution",
                    "--strict",
                ],
                cwd=preview,
                env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)},
            )
            self.assertEqual(
                1,
                adoption_rejected.returncode,
                adoption_rejected.stdout + adoption_rejected.stderr,
            )
            self.assertIn("spec_plan_authority_adoption", adoption_rejected.stdout)

    def test_strict_release_leaf_rejects_forbidden_materialized_file(self) -> None:
        from scripts.validation import profiles

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            prepared = self.run_release_prep(root, dry_run=False)
            self.assertEqual(0, prepared.returncode, prepared.stdout + prepared.stderr)
            preview = root / "_workspace/repo-support/previews/release-template"
            forbidden = preview / "docs/03.specs/forbidden.md"
            forbidden.write_text("must fail strict distribution\n", encoding="utf-8")
            leaf = profiles.LEAVES["template-distribution-strict"]
            checked = run(
                list(leaf.argv),
                cwd=preview,
                env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)},
            )
            self.assertEqual(1, checked.returncode, checked.stdout + checked.stderr)
            forbidden.unlink()
            home = "/" + "home/maintainer/"
            planted = {
                "scripts/planted.txt": f"cd {home}repo\n",
                ".workspace-memory/memory.sqlite3": "",
            }
            for relative, text in planted.items():
                with self.subTest(relative=relative):
                    path = preview / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding="utf-8")
                    checked = run(
                        list(leaf.argv),
                        cwd=preview,
                        env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)},
                    )
                    self.assertEqual(
                        1, checked.returncode, checked.stdout + checked.stderr
                    )
                    self.assertIn(relative, checked.stdout)
                    path.unlink()

    def test_release_preview_carries_no_assessment_rows(self) -> None:
        separator = "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        row = (
            "| `completed/0057-package-retirement-and-decision-consolidation/` "
            "| usable | retained | none | ADR-0024 | Fixture | 2026-09-17 | none |\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            source_catalog = root / "docs/98.archive/README.md"
            text = source_catalog.read_text(encoding="utf-8")
            section = text.split("## Retention Assessments", 1)[1]
            self.assertIn(separator, section)
            source_catalog.write_text(
                text.replace(separator, separator + row, 1), encoding="utf-8"
            )
            result = run(
                [
                    "bash",
                    "scripts/setup/prepare-release-template.sh",
                    "--output-dir",
                    "_workspace/repo-support/previews/release-template",
                ],
                cwd=root,
            )
            preview = root / "_workspace/repo-support/previews/release-template"
            catalog = (preview / "docs/98.archive/README.md").read_text(
                encoding="utf-8"
            )

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        assessments = catalog.split("## Retention Assessments", 1)[1].split("\n## ", 1)[
            0
        ]
        self.assertEqual(
            2, len([line for line in assessments.splitlines() if line.startswith("|")])
        )

    def test_production_release_preview_and_distribution_contract_pass(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            result = run(
                [
                    "bash",
                    "scripts/setup/prepare-release-template.sh",
                    "--output-dir",
                    "_workspace/repo-support/previews/release-template",
                ],
                cwd=root,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            preview = root / "_workspace/repo-support/previews/release-template"
            self.assertTrue((preview / "docs/98.archive/README.md").is_file())
            self.assertEqual(
                [Path("README.md")],
                sorted(
                    p.relative_to(preview / "docs/98.archive")
                    for p in (preview / "docs/98.archive").rglob("*")
                    if p.is_file()
                ),
            )
            self.assertFalse(os.path.lexists(preview / "docs/00.agent-governance"))
            self.assertTrue((preview / ".agents/governance/bootstrap.md").is_file())
            self.assertTrue(
                (preview / ".agents/skills/repo-bootstrap/SKILL.md").is_file()
            )
            catalog = preview / "docs/98.archive/README.md"
            before_catalog = catalog.read_bytes()
            for _ in range(2):
                reset = run(
                    [
                        "bash",
                        "scripts/docs/update-doc-readme-index.sh",
                        "--reset-history",
                        "98.archive",
                    ],
                    cwd=preview,
                    env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)},
                )
                self.assertEqual(0, reset.returncode, reset.stdout + reset.stderr)
                self.assertEqual(before_catalog, catalog.read_bytes())
            for command in (("contracts", "--mode", "all"), ("cross-links",)):
                checked = run(
                    ["python3", "scripts/validation/documents.py", *command],
                    cwd=preview,
                    env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)},
                )
                self.assertEqual(0, checked.returncode, checked.stdout + checked.stderr)
            self.assertNotIn(
                "legacy-pre-envelope",
                (preview / "docs/98.archive/README.md").read_text(),
            )
            self.assertTrue((preview / "tests/template_contract").is_dir())
            self.assertTrue((preview / "tests/application/README.md").is_file())
            self.assertTrue(
                (preview / "scripts/setup/project-template-identity.py").is_file()
            )
            self.assertEqual(
                4,
                len(list((preview / "scripts/setup/lib").glob("bootstrap-*.sh"))),
            )
            self.assertTrue((preview / "scripts/qa/redact-diagnostics.py").is_file())
            self.assertFalse((preview / "scripts/lib/redact-diagnostics.py").exists())
            self.assertEqual(
                [],
                list((preview / "tests/application").glob("test_*.py")),
            )

            distribution = run(
                [
                    "python3",
                    "scripts/validation/workspace.py",
                    "template-distribution",
                    "--strict",
                ],
                cwd=preview,
                env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)},
            )
            self.assertEqual(
                0,
                distribution.returncode,
                distribution.stdout + distribution.stderr,
            )
            registry = json.loads(
                (preview / "docs/99.templates/registry.json").read_text(
                    encoding="utf-8"
                )
            )
            distribution_roots = (
                "docs/01.requirements/",
                "docs/02.architecture/",
                "docs/03.specs/",
                "docs/05.operations/",
                "docs/90.references/",
                "docs/98.archive/",
            )
            registered_preview_readmes = {
                path.relative_to(preview).as_posix()
                for profile in registry["profiles"]
                for target in profile["targets"]
                if target.endswith("README.md")
                for path in preview.glob(target)
                if path.is_file()
                and path.relative_to(preview).as_posix().startswith(distribution_roots)
            }
            self.assertEqual(
                set(workspace_distribution._DISTRIBUTION_ALLOWED_FILES),
                registered_preview_readmes,
            )
            self.assertIn(
                f"mode=paths validated={len(registered_preview_readmes)} diagnostics=0",
                distribution.stdout,
            )

            from scripts.validation import readme_index

            specs_readme = (preview / "docs/03.specs/README.md").read_text(
                encoding="utf-8"
            )
            documents = specs_readme.split("## Documents\n", 1)[1].split("\n## ", 1)[0]
            self.assertEqual(
                [*readme_index.DOCUMENTS_HEADER, readme_index.EMPTY_DOCUMENTS_ROW],
                [line for line in documents.splitlines() if line.startswith("|")],
                "release preview retains a Stage 03 package row",
            )
            native_template = (
                preview / "docs/99.templates/templates/runtime/claude-skill.template.md"
            )
            native_template.write_text(
                native_template.read_text() + "\n[broken literal](missing.md)\n"
            )
            broken_link = run(
                ["python3", "scripts/validation/documents.py", "cross-links"],
                cwd=preview,
                env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)},
            )
            self.assertNotEqual(0, broken_link.returncode)
            self.assertIn("missing.md", broken_link.stdout + broken_link.stderr)

    def test_release_prep_rejects_retired_namespace_before_copy(self) -> None:
        for tracked in (False, True):
            with (
                self.subTest(tracked=tracked),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory) / "fixture"
                copy_workspace(root)
                retired = root / "docs/00.agent-governance"
                retired.mkdir()
                if tracked:
                    (retired / "skill.md").write_text("retired\n")
                    subprocess.run(
                        ["git", "add", "--", "docs/00.agent-governance"],
                        cwd=root,
                        check=True,
                    )
                result = self.run_release_prep(root, dry_run=False)
                self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertIn("docs/00.agent-governance", result.stdout + result.stderr)
                self.assertFalse(
                    (
                        root / "_workspace/repo-support/previews/release-template"
                    ).exists()
                )

    def test_history_reset_refuses_authority_or_remaining_project_content(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            before = tree_fingerprint(root)
            for arguments in (
                ("--reset-history",),
                ("--reset-history", "00.agent-governance"),
                ("--reset-history", "01.requirements"),
            ):
                with self.subTest(arguments=arguments):
                    result = run(
                        ["bash", "scripts/docs/update-doc-readme-index.sh", *arguments],
                        cwd=root,
                    )
                    self.assertNotEqual(
                        0, result.returncode, result.stdout + result.stderr
                    )
                    self.assertEqual(before, tree_fingerprint(root))

    def test_history_reset_rejects_missing_router_and_hidden_symlink_content(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            stage = root / "docs/98.archive"
            for child in stage.iterdir():
                if child.is_dir():
                    shutil.rmtree(child)
            outside = Path(directory) / "outside"
            outside.mkdir()
            (outside / "old.md").write_text("retained history")
            link = stage / "hidden"
            link.symlink_to(outside, target_is_directory=True)
            for missing in (False, True):
                with self.subTest(missing=missing):
                    if missing:
                        link.unlink()
                        (stage / "README.md").unlink()
                    before = tree_fingerprint(root)
                    result = run(
                        [
                            "bash",
                            "scripts/docs/update-doc-readme-index.sh",
                            "--reset-history",
                            "98.archive",
                        ],
                        cwd=root,
                    )
                    self.assertNotEqual(
                        0, result.returncode, result.stdout + result.stderr
                    )
                    self.assertEqual(before, tree_fingerprint(root))
                    self.assertEqual(
                        "retained history", (outside / "old.md").read_text()
                    )

    def test_untracked_index_refuses_external_metadata_and_preserves_bytes(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            outside = Path(directory) / "outside.md"
            outside.write_text('---\ntitle: "EXTERNAL_SENTINEL"\n---\n')
            (root / "docs/01.requirements/untracked.md").symlink_to(outside)
            before = tree_fingerprint(root)
            result = run(
                [
                    "bash",
                    "scripts/docs/update-doc-readme-index.sh",
                    "--include-untracked",
                    "01.requirements",
                ],
                cwd=root,
            )
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertNotIn("EXTERNAL_SENTINEL", result.stdout + result.stderr)
            self.assertEqual(before, tree_fingerprint(root))

    def test_index_run_without_target_changes_no_index(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            before = tree_fingerprint(root)
            result = run(["bash", "scripts/docs/update-doc-readme-index.sh"], cwd=root)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(before, tree_fingerprint(root))

    def test_directory_row_keeps_its_purpose_without_status_columns(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            readme = root / "docs/02.architecture/README.md"
            text = readme.read_text(encoding="utf-8")
            row = re.search(r"^\| \[decisions\]\(\./decisions/\) \|.*$", text, re.M)
            self.assertIsNotNone(row)
            readme.write_text(
                text.replace(
                    row.group(0),
                    "| [decisions](./decisions/) | SUMMARY_SENTINEL |",
                ),
                encoding="utf-8",
            )
            result = run(
                ["bash", "scripts/docs/update-doc-readme-index.sh", "02.architecture"],
                cwd=root,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn(
                "| [decisions](./decisions/) | SUMMARY_SENTINEL |",
                readme.read_text(encoding="utf-8"),
            )

    def test_empty_index_writes_the_one_empty_row(self) -> None:
        from scripts.validation import readme_index

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            readme = root / "docs/90.references/audits/README.md"
            text = readme.read_text(encoding="utf-8")
            text = re.sub(
                r"^\| _(No documents yet|문서 없음)_ \|.*$",
                "| _No documents yet_ | — | OUTSIDE | — | — |",
                text,
                flags=re.M,
            )
            readme.write_text(text, encoding="utf-8")
            result = run(
                [
                    "bash",
                    "scripts/docs/update-doc-readme-index.sh",
                    "90.references/audits",
                ],
                cwd=root,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            documents = readme.read_text(encoding="utf-8").split("## Documents")[1]
            documents = documents.split("## Related Documents")[0]
            self.assertNotIn("OUTSIDE", documents)
            self.assertIn(readme_index.EMPTY_DOCUMENTS_ROW, documents)

    def test_reset_then_runs_are_byte_identical(self) -> None:
        from scripts.validation import readme_index

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            readme = root / "docs/90.references/audits/README.md"
            updater = ["bash", "scripts/docs/update-doc-readme-index.sh"]
            result = run(
                [*updater, "--reset-history", "90.references/audits"], cwd=root
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            after_reset = readme.read_bytes()
            for _ in range(2):
                result = run([*updater, "90.references/audits"], cwd=root)
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertEqual(after_reset, readme.read_bytes())
            documents = after_reset.decode("utf-8").split("## Documents\n")[1]
            documents = documents.split("\n## ")[0]
            self.assertEqual(
                [
                    "| Path | Purpose |",
                    "| --- | --- |",
                    readme_index.EMPTY_DOCUMENTS_ROW,
                ],
                [line for line in documents.splitlines() if line.startswith("|")],
            )

    def test_release_preview_refreshes_the_current_specs_route(self) -> None:
        source = RELEASE_PREP.read_text(encoding="utf-8")
        self.assertIn(
            "docs/03.specs/README.md",
            workspace_distribution._DISTRIBUTION_ALLOWED_FILES,
        )
        self.assertIn('for readme in "${ALLOWED_FILES[@]}"', source)
        self.assertIn("--reset-history", source)
        self.assertNotIn("03.changes", source)

    def test_release_preflight_checks_example_admissions_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            fake_bin = Path(directory) / "bin"
            fake_bin.mkdir()
            trace = Path(directory) / "admission-calls"
            python = shutil.which("python3")
            self.assertIsNotNone(python)
            wrapper = fake_bin / "python3"
            wrapper.write_text(
                "#!/bin/bash\n"
                'for arg in "$@"; do\n'
                '  if [[ "$arg" == example-admissions ]]; then\n'
                '    printf "call\\n" >> "$ADMISSION_TRACE"\n'
                "  fi\n"
                "done\n"
                f'exec "{python}" "$@"\n',
                encoding="utf-8",
            )
            wrapper.chmod(0o755)
            result = run(
                [
                    "bash",
                    "scripts/setup/prepare-release-template.sh",
                    "--dry-run",
                    "--output-dir",
                    "_workspace/repo-support/previews/release-template",
                ],
                cwd=root,
                env={
                    **os.environ,
                    "ADMISSION_TRACE": str(trace),
                    "PATH": str(fake_bin) + os.pathsep + os.environ["PATH"],
                },
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(["call"], trace.read_text().splitlines())

    def test_distribution_rejects_empty_retired_namespace(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            result = self.run_release_prep(root, dry_run=False)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            preview = root / "_workspace/repo-support/previews/release-template"
            (preview / "docs/00.agent-governance").mkdir()
            result = run(
                [
                    "python3",
                    "scripts/validation/workspace.py",
                    "template-distribution",
                    "--strict",
                ],
                cwd=preview,
                env={**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)},
            )
            self.assertEqual(1, result.returncode, result.stdout + result.stderr)
            self.assertIn("DISTRIBUTION_RETIRED", result.stdout)

    def test_release_preview_uses_only_tracked_working_tree_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            tracked = root / "CONTRIBUTING.md"
            tracked_marker = "\nTracked working-tree release marker.\n"
            tracked.write_text(
                tracked.read_text(encoding="utf-8") + tracked_marker,
                encoding="utf-8",
            )
            untracked = root / "release-untracked-sentinel.txt"
            untracked.write_text("must not enter release preview\n", encoding="utf-8")

            result = run(
                [
                    "bash",
                    "scripts/setup/prepare-release-template.sh",
                    "--output-dir",
                    "_workspace/repo-support/previews/release-template",
                ],
                cwd=root,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            preview = root / "_workspace/repo-support/previews/release-template"
            self.assertIn(
                tracked_marker.strip(),
                (preview / tracked.relative_to(root)).read_text(encoding="utf-8"),
            )
            self.assertFalse((preview / untracked.relative_to(root)).exists())

    def test_release_prep_rejects_an_arbitrary_tracked_symlink_in_all_modes(
        self,
    ) -> None:
        for dry_run in (True, False):
            with (
                self.subTest(dry_run=dry_run),
                tempfile.TemporaryDirectory() as directory,
            ):
                container = Path(directory)
                root = container / "fixture"
                copy_workspace(root)
                outside = container / "outside.txt"
                outside.write_text("must remain unchanged\n", encoding="utf-8")
                link = root / "tracked-release-symlink.txt"
                link.symlink_to(outside)
                subprocess.run(
                    ["git", "add", "--", link.name],
                    cwd=root,
                    check=True,
                )

                result = self.run_release_prep(root, dry_run=dry_run)

                self.assertNotEqual(0, result.returncode)
                output = result.stdout + result.stderr
                self.assertIn("tracked-release-symlink.txt", output)
                self.assertIn("120000", output)
                self.assertEqual(
                    "must remain unchanged\n",
                    outside.read_text(encoding="utf-8"),
                )
                self.assertFalse(
                    (
                        root / "_workspace/repo-support/previews/release-template"
                    ).exists()
                )

    def test_release_prep_rejects_a_symlinked_inventory_ancestor_in_all_modes(
        self,
    ) -> None:
        for dry_run in (True, False):
            with (
                self.subTest(dry_run=dry_run),
                tempfile.TemporaryDirectory() as directory,
            ):
                container = Path(directory)
                root = container / "fixture"
                copy_workspace(root)
                tracked_root = root / "tracked-release-component"
                tracked_root.mkdir()
                tracked_file = tracked_root / "payload.txt"
                tracked_file.write_text("must remain unchanged\n", encoding="utf-8")
                subprocess.run(
                    ["git", "add", "--", "tracked-release-component/payload.txt"],
                    cwd=root,
                    check=True,
                )
                outside = container / "outside-component"
                tracked_root.rename(outside)
                tracked_root.symlink_to(outside, target_is_directory=True)

                result = self.run_release_prep(root, dry_run=dry_run)

                self.assertNotEqual(0, result.returncode)
                output = result.stdout + result.stderr
                self.assertIn("tracked-release-component", output)
                self.assertIn("symlink", output.lower())
                self.assertEqual(
                    "must remain unchanged\n",
                    (outside / "payload.txt").read_text(encoding="utf-8"),
                )
                self.assertFalse(
                    (
                        root / "_workspace/repo-support/previews/release-template"
                    ).exists()
                )

    def test_release_prep_rejects_symlinked_executable_validators_before_execution(
        self,
    ) -> None:
        scripts = {
            "scripts/validation/workspace.py": "python",
        }
        for relative, interpreter in scripts.items():
            for dry_run in (True, False):
                with (
                    self.subTest(relative=relative, dry_run=dry_run),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    container = Path(directory)
                    root = container / "fixture"
                    copy_workspace(root)
                    marker = container / "external-execution-marker.txt"
                    external = container / f"external-validator.{interpreter}"
                    if interpreter == "python":
                        external.write_text(
                            "#!/usr/bin/env python3\n"
                            "from pathlib import Path\n"
                            f"Path({str(marker)!r}).write_text('executed\\n')\n",
                            encoding="utf-8",
                        )
                    else:
                        external.write_text(
                            "#!/usr/bin/env bash\n"
                            f"printf 'executed\\n' > {str(marker)!r}\n",
                            encoding="utf-8",
                        )
                    external.chmod(0o755)
                    target = root / relative
                    target.unlink()
                    target.symlink_to(external)
                    subprocess.run(
                        ["git", "add", "--", relative],
                        cwd=root,
                        check=True,
                    )

                    result = self.run_release_prep(root, dry_run=dry_run)

                    self.assertNotEqual(0, result.returncode)
                    output = result.stdout + result.stderr
                    self.assertIn(relative, output)
                    self.assertIn("120000", output)
                    self.assertFalse(marker.exists())
                    self.assertFalse(
                        (
                            root / "_workspace/repo-support/previews/release-template"
                        ).exists()
                    )

    def test_distribution_rejects_missing_selected_profile_dependency(self) -> None:
        relative = "docs/99.templates/templates/common/readme-docs-stage.template.md"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            prepared = self.run_release_prep(root, dry_run=False)
            self.assertEqual(0, prepared.returncode, prepared.stdout + prepared.stderr)
            preview = root / "_workspace/repo-support/previews/release-template"
            command = [
                "python3",
                "scripts/validation/workspace.py",
                "template-distribution",
                "--strict",
            ]
            environment = {**os.environ, "PROJECT_TEMPLATE_ROOT": str(preview)}
            baseline = run(command, cwd=preview, env=environment)
            self.assertEqual(0, baseline.returncode, baseline.stdout + baseline.stderr)
            (preview / relative).unlink()
            result = run(command, cwd=preview, env=environment)
        self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("REG_MISSING_TEMPLATE", result.stdout + result.stderr)

    def test_release_prep_rejects_symlinked_preview_ancestors_without_external_mutation(
        self,
    ) -> None:
        for symlink_relative in (
            "_workspace",
            "_workspace/repo-support",
            "_workspace/repo-support/previews",
        ):
            for dry_run in (True, False):
                with (
                    self.subTest(
                        symlink_relative=symlink_relative,
                        dry_run=dry_run,
                    ),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    container = Path(directory)
                    root = container / "fixture"
                    copy_workspace(root)
                    outside = container / "external"
                    outside.mkdir()
                    sentinel = outside / "sentinel.txt"
                    sentinel.write_text("must remain unchanged\n", encoding="utf-8")
                    link = root / symlink_relative
                    link.parent.mkdir(parents=True, exist_ok=True)
                    # The transient tree carries a tracked index, so a copied
                    # fixture already has `_workspace` as a real directory.
                    # Replacing it is what puts the symlink under test in place.
                    if link.is_dir() and not link.is_symlink():
                        shutil.rmtree(link)
                    link.symlink_to(outside, target_is_directory=True)
                    command = [
                        "bash",
                        "scripts/setup/prepare-release-template.sh",
                    ]
                    if dry_run:
                        command.append("--dry-run")
                    command.extend(
                        [
                            "--output-dir",
                            "_workspace/repo-support/previews/release-template",
                        ]
                    )

                    result = run(command, cwd=root)

                    self.assertNotEqual(
                        0,
                        result.returncode,
                        result.stdout + result.stderr,
                    )
                    self.assertIn("symlink", (result.stdout + result.stderr).lower())
                    self.assertEqual(
                        "must remain unchanged\n",
                        sentinel.read_text(encoding="utf-8"),
                    )
                    self.assertEqual(
                        ["sentinel.txt"],
                        sorted(path.name for path in outside.iterdir()),
                    )

    def test_release_prep_rejects_noncanonical_template_source_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            write_identity(root, mode="template", project_name="Arbitrary Template")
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
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)

    def test_release_prep_rejects_noncanonical_preview_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            updater = root / "scripts/docs/update-doc-readme-index.sh"
            updater.write_text(
                textwrap.dedent(
                    r"""
                    #!/usr/bin/env bash
                    set -euo pipefail
                    python3 - "${PROJECT_TEMPLATE_ROOT:?}/.project-template.json" <<'PY'
                    from pathlib import Path
                    import json
                    import sys
                    path = Path(sys.argv[1])
                    payload = json.loads(path.read_text(encoding="utf-8"))
                    payload["project_name"] = "Arbitrary Preview"
                    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                    PY
                    """
                ).lstrip(),
                encoding="utf-8",
            )
            updater.chmod(0o755)
            distribution = root / "scripts/validation/workspace.py"
            distribution.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
            distribution.chmod(0o755)

            result = run(
                [
                    "bash",
                    "scripts/setup/prepare-release-template.sh",
                    "--output-dir",
                    "_workspace/repo-support/previews/release-template",
                ],
                cwd=root,
            )
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            preview_manifest = (
                root
                / "_workspace/repo-support/previews/release-template/.project-template.json"
            )
            self.assertEqual(
                "Arbitrary Preview",
                json.loads(preview_manifest.read_text(encoding="utf-8"))[
                    "project_name"
                ],
            )

    def test_distribution_rejects_a_noncanonical_template_name(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            write_identity(root, mode="template", project_name="Arbitrary Template")
            result = run(
                [
                    "python3",
                    "scripts/validation/workspace.py",
                    "template-distribution",
                    "--strict",
                ],
                cwd=root,
            )
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn(
                "requires a valid template workspace identity",
                result.stdout + result.stderr,
            )

    def test_release_preview_carries_valid_template_identity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            distribution = root / "scripts/validation/workspace.py"
            distribution.write_text(
                "#!/usr/bin/env python3\n"
                "import os, sys\n"
                "from pathlib import Path\n"
                "sys.path.insert(0, str(Path(os.environ.get('PROJECT_TEMPLATE_ROOT', '.')) / 'scripts/lib'))\n"
                "from project_template_identity import load_identity\n"
                "if sys.argv[1:2] == ['template-distribution']:\n"
                "    raise SystemExit(load_identity(Path(os.environ['PROJECT_TEMPLATE_ROOT'])).workspace_mode != 'template')\n",
                encoding="utf-8",
            )
            distribution.chmod(0o755)
            result = run(
                [
                    "bash",
                    "scripts/setup/prepare-release-template.sh",
                    "--output-dir",
                    "_workspace/repo-support/previews/release-template",
                ],
                cwd=root,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            preview = root / "_workspace/repo-support/previews/release-template"
            preview_identity = load_module(
                preview / "scripts/lib/project_template_identity.py",
                "project_template_identity_release_fixture",
            ).load_identity(preview)
            self.assertEqual("template", preview_identity.workspace_mode)
            self.assertEqual("Project-Template", preview_identity.project_name)
            self.assertFalse((preview / "examples").exists())


if __name__ == "__main__":
    unittest.main()
