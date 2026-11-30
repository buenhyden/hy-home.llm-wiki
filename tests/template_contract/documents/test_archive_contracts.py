#!/usr/bin/env python3
"""Current-only Stage 98 and exceptional Tombstone contract coverage."""

from __future__ import annotations

from dataclasses import replace
import io
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/lib"))

import document_contracts  # noqa: E402
import archive_history  # noqa: E402
import archive_envelopes  # noqa: E402
import archive_citations  # noqa: E402
import frozen_generation  # noqa: E402
import repository_contracts  # noqa: E402
from scripts.lib import historical_profile_migrations  # noqa: E402
from tests.template_contract.support.profile_migration_support import (  # noqa: E402
    retained_migration_row,
    retained_registry,
)
from tests.template_contract.support.legacy_registry import generation_four_registry


ARCHIVE_ROOT = ROOT / "docs/98.archive"
REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"
# Exact Registry 3 blob from the approved pre-v4 baseline (Git object 7db3a1d8ad9725111df69eb5be2a4f44ddb372f7).
REGISTRY_V3_PATH = (
    ROOT / "tests/template_contract/fixtures/document-contracts/registry-v3.json"
)
TOMBSTONE_TEMPLATE = ROOT / "docs/99.templates/templates/archive/tombstone.template.md"


class CommittedArchiveRegistryTests(unittest.TestCase):
    def test_retained_head_registry_with_migration_remains_readable(self) -> None:
        current, diagnostics = document_contracts.load_registry_structure(REGISTRY_PATH)
        self.assertIsNotNone(current, diagnostics)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry_path = root / "docs/99.templates/registry.json"
            registry_path.parent.mkdir(parents=True)
            registry_path.write_text(json.dumps(retained_registry()))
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
                    "retained registry",
                ],
                cwd=root,
                check=True,
            )
            committed = archive_history._committed_registry(current, root)
        self.assertEqual("4.0.0", getattr(committed, "schema_version", None))
        self.assertEqual(1, len(committed.lifecycle_controls.profile_migrations))


class CommonAuthorityCrossLinkSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = document_contracts.load_registry_structure(
            REGISTRY_PATH
        )
        if diagnostics or cls.registry is None:
            raise AssertionError(diagnostics)

    def test_unsafe_common_sources_fail_before_body_read(self) -> None:
        cases = (
            "root-symlink",
            "file-symlink",
            "unregistered-file-symlink",
            "directory-symlink",
            "root-mount",
            "file-mount",
            "fifo",
            "root-file",
        )
        for kind in cases:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / "repository"
                root.mkdir()
                outside = Path(directory) / "outside"
                outside.mkdir()
                external = outside / "reference.md"
                external.write_text("# Harmless external fixture\n", encoding="utf-8")
                # The Registry preflight needs a regular file; its body is mocked.
                registry = root / "docs/99.templates/registry.json"
                registry.parent.mkdir(parents=True)
                registry.write_text("{}\n", encoding="utf-8")
                authority = root / ".agents"
                if kind == "root-symlink":
                    authority.symlink_to(outside, target_is_directory=True)
                    unsafe = authority
                elif kind == "root-file":
                    authority.write_text("# Invalid authority file\n", encoding="utf-8")
                    unsafe = authority
                else:
                    skill = authority / "skills/audit"
                    skill.mkdir(parents=True)
                    unsafe = skill / "SKILL.md"
                    if kind == "file-symlink":
                        unsafe.symlink_to(external)
                    elif kind == "unregistered-file-symlink":
                        unsafe = authority / "governance/unregistered.md"
                        unsafe.parent.mkdir()
                        unsafe.symlink_to(external)
                    elif kind == "directory-symlink":
                        unsafe = skill / "references"
                        unsafe.symlink_to(outside, target_is_directory=True)
                    elif kind == "fifo":
                        os.mkfifo(unsafe)
                    else:
                        unsafe.write_text("# Mounted fixture\n", encoding="utf-8")
                        if kind == "root-mount":
                            unsafe = authority

                documents = runpy.run_path(
                    str(ROOT / "scripts/validation/documents.py")
                )
                validate = documents["_validate_cross_links"]
                reads: list[Path] = []
                original_read = Path.read_text
                original_mount = Path.is_mount

                def read(path: Path, *args, **kwargs):
                    if path == unsafe or path.is_relative_to(unsafe):
                        reads.append(path)
                        # A FIFO regression must fail the assertion, never hang.
                        return "# Unsafe body was read\n"
                    return original_read(path, *args, **kwargs)

                with (
                    mock.patch.dict(
                        validate.__globals__,
                        {
                            "_link_repository_root": lambda: root,
                            # Isolate the source boundary after Registry preflight.
                            "load_registry": lambda *args, **kwargs: (
                                self.registry,
                                [],
                            ),
                        },
                    ),
                    mock.patch.object(
                        Path, "read_text", autospec=True, side_effect=read
                    ),
                    mock.patch.object(
                        Path,
                        "is_mount",
                        autospec=True,
                        side_effect=lambda path: (
                            (kind.endswith("mount") and path == unsafe)
                            or original_mount(path)
                        ),
                    ),
                    mock.patch("sys.stdout", io.StringIO()) as output,
                ):
                    result = validate()
                self.assertEqual([], reads, output.getvalue())
                self.assertEqual(1, result, output.getvalue())
                self.assertIn("SOURCE:", output.getvalue())
                # The refusal must name the unsafe source, not the Registry.
                self.assertNotIn("REGISTRY_SOURCE", output.getvalue())

    def test_regular_common_source_remains_in_the_current_link_graph(self) -> None:
        documents = runpy.run_path(str(ROOT / "scripts/validation/documents.py"))
        validate = documents["_validate_cross_links"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ".agents/skills/audit/SKILL.md"
            source.parent.mkdir(parents=True)
            source.write_text("[Evidence](./evidence.md)\n", encoding="utf-8")
            source.with_name("evidence.md").write_text("# Evidence\n", encoding="utf-8")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            registry.write_text("{}\n", encoding="utf-8")
            with (
                mock.patch.dict(
                    validate.__globals__,
                    {
                        "_link_repository_root": lambda: root,
                        "load_registry": lambda *args, **kwargs: (self.registry, []),
                    },
                ),
                mock.patch("sys.stdout", io.StringIO()),
            ):
                self.assertEqual(0, validate())


class FrozenArchiveHistoryTests(unittest.TestCase):
    """A retained body equals the snapshot first committed at its Archive path."""

    ARCHIVED_SPEC = "docs/98.archive/completed/0999-evidence/spec.md"

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = document_contracts.load_registry_structure(
            REGISTRY_PATH
        )
        if diagnostics or cls.registry is None:
            raise AssertionError(diagnostics)

    @staticmethod
    def git(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *arguments],
            cwd=root,
            check=True,
            text=True,
            capture_output=True,
        )

    def commit(self, root: Path, message: str) -> None:
        self.git(root, "add", "--all")
        self.git(
            root,
            "-c",
            "user.name=Archive Contract",
            "-c",
            "user.email=archive@example.invalid",
            "commit",
            "-qm",
            message,
        )

    def repository(self, root: Path) -> None:
        self.git(root, "init", "-q", "-b", "main")
        self.git(root, "config", "user.name", "Archive Contract")
        self.git(root, "config", "user.email", "archive@example.invalid")
        (root / "README.md").write_text("fixture\n", encoding="utf-8")
        registry = root / "docs/99.templates/registry.json"
        registry.parent.mkdir(parents=True, exist_ok=True)
        registry.write_text(REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        self.commit(root, "baseline")

    def archived_spec(self, root: Path, text: str = "frozen\n") -> Path:
        target = root / self.ARCHIVED_SPEC
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def findings(self, root: Path, *paths: str):
        return document_contracts.validate_frozen_archive_history(
            self.registry,
            paths=paths,
            root=root,
        )

    def test_frozen_status_uses_the_retained_registry_generation(self) -> None:
        path = (
            "docs/98.archive/completed/"
            "0057-package-retirement-and-decision-consolidation/spec.md"
        )
        old_registry = self.git(
            ROOT,
            "show",
            "4abb00d6ee96c84f0e1e0d6e7b3452fa646ba320:docs/99.templates/registry.json",
        ).stdout
        old_text = (
            (ROOT / path)
            .read_text(encoding="utf-8")
            .replace("status: completed", "status: active", 1)
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            registry_file = root / "docs/99.templates/registry.json"
            registry_file.write_text(old_registry, encoding="utf-8")
            self.commit(root, "declare old generation")
            retained = root / path
            retained.parent.mkdir(parents=True)
            retained.write_text(old_text, encoding="utf-8")
            self.commit(root, "retain under old generation")
            registry_file.write_text(
                REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8"
            )
            self.commit(root, "adopt current generation")

            selected, errors = frozen_generation.frozen_registry_generations(
                self.registry, root=root, paths=(path,)
            )
            self.assertEqual([], errors)
            historical = selected[str(Path(path).parent)]
            self.assertEqual("2.0.0", historical.schema_version)
            self.assertEqual(
                [],
                document_contracts.validate_document(
                    historical, path=path, text=old_text
                ),
            )
            self.assertIn(
                "DOC_INVALID_STATUS",
                [
                    item.code
                    for item in document_contracts.validate_document(
                        historical,
                        path=path,
                        text=old_text.replace(
                            "status: active", "status: impossible", 1
                        ),
                    )
                ],
            )
            self.assertIn(
                "DOC_INVALID_STATUS",
                [
                    item.code
                    for item in document_contracts.validate_document(
                        self.registry, path=path, text=old_text
                    )
                ],
            )

    def test_malformed_historical_registry_blocks_frozen_generation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            (root / "docs/99.templates/registry.json").write_text(
                "{invalid", encoding="utf-8"
            )
            self.archived_spec(root)
            self.commit(root, "retain with unreadable historical declaration")
            (root / "docs/99.templates/registry.json").write_text(
                REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8"
            )
            self.commit(root, "restore current declaration")

            selected, errors = frozen_generation.frozen_registry_generations(
                self.registry, root=root, paths=(self.ARCHIVED_SPEC,)
            )

        self.assertEqual({}, selected)
        self.assertIn("DOC_FROZEN_HISTORY_UNAVAILABLE", [item.code for item in errors])

    def test_first_staged_freeze_is_valid_with_complete_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.archived_spec(root)
            self.git(root, "add", "--", self.ARCHIVED_SPEC)

            findings = self.findings(root, self.ARCHIVED_SPEC)

        self.assertEqual((), findings)

    def test_pre_freeze_finalization_becomes_the_retained_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            source = root / "docs/03.specs/0999-evidence/spec.md"
            source.parent.mkdir(parents=True)
            source.write_text("draft\n", encoding="utf-8")
            self.commit(root, "draft source")
            source.write_text("final before freeze\n", encoding="utf-8")
            target = self.archived_spec(root, source.read_text(encoding="utf-8"))
            source.unlink()
            self.commit(root, "freeze final source")

            findings = self.findings(root, self.ARCHIVED_SPEC)
            retained = target.read_text(encoding="utf-8")

        self.assertEqual((), findings)
        self.assertEqual("final before freeze\n", retained)

    def test_later_edit_and_deletion_are_detected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            target = self.archived_spec(root)
            self.commit(root, "freeze")
            target.write_text("later edit\n", encoding="utf-8")
            edited = self.findings(root, self.ARCHIVED_SPEC)
            target.unlink()
            deleted = self.findings(root)

        self.assertEqual(["DOC_FROZEN_BODY_MUTATED"], [item.code for item in edited])
        self.assertEqual(["DOC_ARCHIVE_UNIT_REMOVED"], [item.code for item in deleted])

    def test_committed_registry_keeps_removed_frozen_owner_in_scope(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            target = self.archived_spec(root)
            self.commit(root, "freeze")
            target.write_text("later edit\n", encoding="utf-8")
            current_registry = replace(
                self.registry,
                profiles=tuple(
                    profile
                    for profile in self.registry.profiles
                    if profile.id != "sdlc:spec"
                ),
            )

            findings = document_contracts.validate_frozen_archive_history(
                current_registry,
                paths=(),
                root=root,
            )

        self.assertEqual(["DOC_FROZEN_BODY_MUTATED"], [item.code for item in findings])
        self.assertEqual(self.ARCHIVED_SPEC, findings[0].path)

    def test_archive_ancestor_symlink_is_not_traversed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "repository"
            outside = Path(directory) / "outside"
            root.mkdir()
            outside.mkdir()
            self.repository(root)
            self.archived_spec(root)
            self.commit(root, "freeze")
            completed = root / "docs/98.archive/completed"
            stored = root / "stored-completed"
            completed.rename(stored)
            sentinel = outside / "private-sentinel.txt"
            sentinel.write_text("must remain unopened\n", encoding="utf-8")
            completed.symlink_to(outside, target_is_directory=True)

            with mock.patch.object(
                archive_history,
                "_current_archive_object",
                side_effect=AssertionError("outside content must not be hashed"),
            ):
                findings = self.findings(root, self.ARCHIVED_SPEC)

        self.assertEqual(["DOC_FROZEN_BODY_MUTATED"], [item.code for item in findings])
        self.assertEqual("docs/98.archive/completed", findings[0].path)
        self.assertNotIn("private-sentinel.txt", str(findings[0]))

    def test_new_path_is_reported_without_reading_its_contents(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.archived_spec(root)
            self.commit(root, "freeze")
            extra = root / "docs/98.archive/completed/0999-evidence/private.tmp"
            extra.write_text("opaque fixture\n", encoding="utf-8")
            original_read_bytes = Path.read_bytes

            def guarded_read(path: Path) -> bytes:
                if path == extra:
                    raise AssertionError("extra path contents must not be read")
                return original_read_bytes(path)

            with mock.patch.object(
                Path, "read_bytes", autospec=True, side_effect=guarded_read
            ):
                findings = self.findings(root, self.ARCHIVED_SPEC)

        self.assertEqual(["DOC_FROZEN_BODY_MUTATED"], [item.code for item in findings])
        self.assertEqual(
            "docs/98.archive/completed/0999-evidence/private.tmp",
            findings[0].path,
        )

    def test_first_freeze_created_by_merge_commit_is_observed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.git(root, "branch", "topic")
            (root / "main.txt").write_text("main\n", encoding="utf-8")
            self.commit(root, "main work")
            self.git(root, "checkout", "-q", "topic")
            (root / "topic.txt").write_text("topic\n", encoding="utf-8")
            self.commit(root, "topic work")
            self.git(root, "checkout", "-q", "main")
            self.git(root, "merge", "--no-commit", "topic")
            self.archived_spec(root, "merge snapshot\n")
            self.commit(root, "merge with freeze")

            findings = self.findings(root, self.ARCHIVED_SPEC)

        self.assertEqual((), findings)

    def test_shallow_history_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            clone = Path(directory) / "clone"
            source.mkdir()
            self.repository(source)
            self.archived_spec(source)
            self.commit(source, "freeze")
            (source / "after.txt").write_text("after\n", encoding="utf-8")
            self.commit(source, "after freeze")
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", source.as_uri(), str(clone)],
                check=True,
                text=True,
                capture_output=True,
            )

            findings = self.findings(clone, self.ARCHIVED_SPEC)

        self.assertEqual(
            ["DOC_FROZEN_HISTORY_UNAVAILABLE"],
            [item.code for item in findings],
        )


class ArchiveEnvelopeTests(unittest.TestCase):
    """Every retained root has one envelope row naming its pre-move source object.

    The catalog records each frozen payload's original path and the Git object
    it held before the move, and a disposition moves those bytes unchanged. A
    row that is missing, repeated, orphaned, or names the wrong path, kind, or
    object, and a move that rewrote the payload, are each a separate break.
    """

    SOURCE = "docs/03.specs/0999-evidence"
    RETAINED = "docs/98.archive/completed/0999-evidence"
    CATALOG = "docs/98.archive/README.md"
    ENVELOPE_HEADER = (
        "| Retained path | Original path | Source object | Archived | "
        "Disposition | Replacement or current owner |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
    )

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = document_contracts.load_registry_structure(
            REGISTRY_PATH
        )
        if diagnostics or cls.registry is None:
            raise AssertionError(diagnostics)

    @staticmethod
    def git(root: Path, *arguments: str) -> str:
        return subprocess.run(
            ["git", *arguments],
            cwd=root,
            check=True,
            text=True,
            capture_output=True,
        ).stdout.strip()

    def commit(self, root: Path, message: str) -> None:
        self.git(root, "add", "--all")
        self.git(
            root,
            "-c",
            "user.name=Archive Contract",
            "-c",
            "user.email=archive@example.invalid",
            "commit",
            "-qm",
            message,
        )

    def repository(self, root: Path) -> str:
        """Commit a finished package and return its tree."""

        self.git(root, "init", "-q", "-b", "main")
        self.git(root, "config", "user.name", "Archive Contract")
        self.git(root, "config", "user.email", "archive@example.invalid")
        registry = root / "docs/99.templates/registry.json"
        registry.parent.mkdir(parents=True, exist_ok=True)
        registry.write_text(generation_four_registry(ROOT), encoding="utf-8")
        package = root / self.SOURCE
        package.mkdir(parents=True, exist_ok=True)
        (package / "spec.md").write_text(
            '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0999"\nstatus: "completed"\n---\n# Spec\n',
            encoding="utf-8",
        )
        (package / "plan.md").write_text(
            '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0999-PLAN-0001"\n'
            'parent_ids: ["SPEC-0999"]\nstatus: "completed"\n---\n'
            "## Promotion\n| Durable contract | Promoted to | Where |\n"
            "| --- | --- | --- |\n| none | none | none |\n",
            encoding="utf-8",
        )
        task = package / "tasks/tsk-0001-proof.md"
        task.parent.mkdir()
        task.write_text(
            '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0999-TSK-0001"\n'
            'parent_ids: ["SPEC-0999-PLAN-0001"]\nstatus: "completed"\n---\n'
            "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
            "| --- | --- | --- |\n| AC-1 | Archive source complete. | accepted |\n"
            "## Acceptance Evidence\n| Acceptance | Checks |\n"
            "| --- | --- |\n| AC-1 | Source proof |\n"
            "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n| Source proof | fixture | PASS | exit 0 |\n"
            "| Independent review | reviewer | PASS | source reviewed |\n",
            encoding="utf-8",
        )
        self.commit(root, "finished package")
        return self.git(root, "rev-parse", f"HEAD:{self.SOURCE}")

    def test_v4_completed_source_requires_exact_execution_proof(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.git(root, "init", "-q", "-b", "main")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True, exist_ok=True)
            registry.write_text(generation_four_registry(ROOT), encoding="utf-8")
            package = root / self.SOURCE
            tasks = package / "tasks"
            tasks.mkdir(parents=True)
            (package / "spec.md").write_text(
                '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0999"\nstatus: "completed"\n---\n'
            )
            (package / "plan.md").write_text(
                '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0999-PLAN-0001"\n'
                'parent_ids: ["SPEC-0999"]\nstatus: "completed"\n---\n'
                "## Promotion\n| Durable contract | Promoted to | Where |\n"
                "| --- | --- | --- |\n| none | none | none |\n"
            )
            task = tasks / "tsk-0001-work.md"
            task.write_text(
                '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0999-TSK-0001"\n'
                'parent_ids: ["SPEC-0999-PLAN-0001"]\nstatus: "completed"\n---\n'
                "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n"
                "| --- | --- | --- |\n| AC-1 | Source proof. | accepted |\n"
                "## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n"
                "| AC-1 | Source proof |\n"
                "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                "| --- | --- | --- | --- |\n| Source proof | fixture | PASS | exit 0 |\n"
                "| Independent review | reviewer | PASS | source reviewed |\n"
            )
            completed_task = task.read_text(encoding="utf-8")
            multi_items = (
                "\n## Execution Items\n| Item | Work | State | Acceptance | Evidence |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| ITEM-0001 | Source work | completed | AC-1 | Source proof |\n"
                "| ITEM-0002 | Source review | completed | AC-1 | Independent review |\n"
            )
            multi_completed = (
                completed_task.replace(
                    "SPEC-0999-TSK-0001", "SPEC-0999-TSK-0003"
                ).replace('status: "completed"\n', "")
                + multi_items
            )
            multi_task = tasks / "tsk-0003-items.md"
            multi_task.write_text(
                multi_completed.replace("| completed |", "| in-progress |")
                .replace("| accepted |", "| pending |")
                .replace("| fixture | PASS |", "| fixture | NOT_RUN |"),
                encoding="utf-8",
            )
            task.write_text(
                completed_task.replace('status: "completed"', 'status: "in-progress"')
                .replace(
                    "| AC-1 | Source proof. | accepted |",
                    "| AC-1 | Source proof. | pending |",
                )
                .replace(
                    "| Source proof | fixture | PASS |",
                    "| Source proof | fixture | NOT_RUN |",
                ),
                encoding="utf-8",
            )
            self.commit(root, "started source")
            started_revision = self.git(root, "rev-parse", "HEAD")
            task.write_text(completed_task, encoding="utf-8")
            multi_task.write_text(multi_completed, encoding="utf-8")
            self.commit(root, "completed source")
            source_tree = self.git(root, "rev-parse", f"HEAD:{self.SOURCE}")
            with tempfile.TemporaryDirectory() as negative_dir:
                negative = Path(negative_dir) / "repo"
                subprocess.run(
                    ["git", "clone", "-q", root.as_uri(), str(negative)], check=True
                )
                mismatch = Path(negative_dir) / "mismatch"
                subprocess.run(
                    ["git", "clone", "-q", root.as_uri(), str(mismatch)], check=True
                )
                resolved = Path(negative_dir) / "resolved"
                subprocess.run(
                    ["git", "clone", "-q", root.as_uri(), str(resolved)], check=True
                )
                self.git(resolved, "checkout", "-q", started_revision)
                cancelled = Path(negative_dir) / "cancelled"
                subprocess.run(
                    ["git", "clone", "-q", root.as_uri(), str(cancelled)], check=True
                )
                self.git(cancelled, "checkout", "-q", started_revision)
                self.move(root)
                self.catalog(root, self.package_row(source_tree))
                self.commit(root, "retain completed source")
                self.assertEqual([], self.codes(root))

                failed_task = negative / self.SOURCE / "tasks/tsk-0001-work.md"
                failed_task.write_text(
                    failed_task.read_text(encoding="utf-8").replace(
                        "| Source proof | fixture | PASS |",
                        "| Source proof | fixture | FAIL |",
                    )
                    + "\n## Review and Completion\n| Failed Check | Resolution Check | Input/Scope |\n"
                    "| --- | --- | --- |\n"
                    "| Source proof | SPEC-0999-TSK-0002::Repair check | AC-1: same source input, but the referenced repair Task is absent. |\n",
                    encoding="utf-8",
                )
                self.commit(negative, "failed source with absent qualified repair")
                failed_tree = self.git(negative, "rev-parse", f"HEAD:{self.SOURCE}")
                self.move(negative)
                self.catalog(negative, self.package_row(failed_tree))
                self.commit(negative, "retain failed source")
                self.assertIn(
                    "DOC_ARCHIVE_SOURCE_TASK_UNAVAILABLE", self.codes(negative)
                )

                source_registry = mismatch / "docs/99.templates/registry.json"
                altered = source_registry.read_text(encoding="utf-8").replace(
                    '"authorized_initial_statuses": [',
                    '"authorized_initial_statuses": ["unknown", ',
                    1,
                )
                source_registry.write_text(altered, encoding="utf-8")
                self.commit(mismatch, "source Registry differs")
                self.move(mismatch)
                source_registry.write_text(
                    REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8"
                )
                self.catalog(mismatch, self.package_row(source_tree))
                self.commit(mismatch, "retain under a different Registry")
                self.assertIn(
                    "DOC_ARCHIVE_SOURCE_TASK_UNAVAILABLE", self.codes(mismatch)
                )

                resolved_task = resolved / self.SOURCE / "tasks/tsk-0001-work.md"
                resolved_task.write_text(
                    completed_task.replace(
                        "| Source proof | fixture | PASS |",
                        "| Source proof | fixture | FAIL |",
                    )
                    + "\n## Review and Completion\n| Failed Check | Resolution Check | Input/Scope |\n"
                    "| --- | --- | --- |\n"
                    "| Source proof | SPEC-0999-TSK-0002::Repair check | AC-1: same source input and fixture mode verified the corrected work. |\n",
                    encoding="utf-8",
                )
                (resolved / self.SOURCE / "tasks/tsk-0002-repair.md").write_text(
                    completed_task.replace(
                        "SPEC-0999-TSK-0001", "SPEC-0999-TSK-0002"
                    ).replace("Source proof", "Repair check"),
                    encoding="utf-8",
                )
                (resolved / self.SOURCE / "tasks/tsk-0003-items.md").write_text(
                    resolved_task.read_text(encoding="utf-8")
                    .replace("SPEC-0999-TSK-0001", "SPEC-0999-TSK-0003")
                    .replace('status: "completed"\n', "")
                    + multi_items,
                    encoding="utf-8",
                )
                self.commit(resolved, "completed with qualified repair")
                resolved_tree = self.git(resolved, "rev-parse", f"HEAD:{self.SOURCE}")
                self.move(resolved)
                self.catalog(resolved, self.package_row(resolved_tree))
                self.commit(resolved, "retain qualified source")
                self.assertEqual([], self.codes(resolved))
                retained_task = resolved / self.RETAINED / "tasks/tsk-0001-work.md"
                shape_codes = {
                    item.code
                    for item in document_contracts.validate_document(
                        self.registry,
                        path=retained_task.relative_to(resolved).as_posix(),
                        text=retained_task.read_text(encoding="utf-8"),
                        root=resolved,
                    )
                }
                self.assertNotIn("DOC_TASK_EFFECTIVE_UNAVAILABLE", shape_codes)
                retained_items = resolved / self.RETAINED / "tasks/tsk-0003-items.md"
                item_text = retained_items.read_text(encoding="utf-8")
                item_shape_codes = {
                    item.code
                    for item in document_contracts.validate_document(
                        self.registry,
                        path=retained_items.relative_to(resolved).as_posix(),
                        text=item_text,
                        root=resolved,
                    )
                }
                self.assertNotIn("DOC_TASK_EFFECTIVE_UNAVAILABLE", item_shape_codes)
                from scripts.lib.task_evidence import effective_task

                shape = effective_task(item_text, shape_only=True)
                self.assertTrue(shape.valid)
                self.assertFalse(shape.complete)
                self.assertFalse(
                    effective_task(
                        item_text.replace("ITEM-0002", "ITEM-0001"), shape_only=True
                    ).valid
                )
                retained_repair = resolved / self.RETAINED / "tasks/tsk-0002-repair.md"
                retained_repair.write_text(
                    retained_repair.read_text(encoding="utf-8").replace(
                        "| Repair check | fixture | PASS |",
                        "| Repair check | fixture | FAIL |",
                    ),
                    encoding="utf-8",
                )
                self.assertNotIn(
                    "DOC_ARCHIVE_SOURCE_TASK_UNAVAILABLE", self.codes(resolved)
                )

                cancelled_spec = cancelled / self.SOURCE / "spec.md"
                cancelled_spec.write_text(
                    cancelled_spec.read_text(encoding="utf-8")
                    + "\n## Scope\nAC-2 scope change approved: cancelled work withdrawn.\n",
                    encoding="utf-8",
                )
                (cancelled / self.SOURCE / "tasks/tsk-0001-work.md").write_text(
                    completed_task, encoding="utf-8"
                )
                (cancelled / self.SOURCE / "tasks/tsk-0003-items.md").write_text(
                    multi_completed, encoding="utf-8"
                )
                (cancelled / self.SOURCE / "tasks/tsk-0002-withdrawn.md").write_text(
                    '---\ntype: "sdlc/task"\nartifact_id: "SPEC-0999-TSK-0002"\n'
                    'parent_ids: ["SPEC-0999-PLAN-0001"]\nstatus: "cancelled"\n'
                    'cancellation: {"reason":"approved withdrawal","authorization_ref":"docs/03.specs/0999-evidence/spec.md",'
                    '"criteria_disposition":"AC-2 scope change removes this acceptance"}\n---\n'
                    "## Acceptance Criteria\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
                    "| AC-2 | Withdrawn work. | not-required |\n"
                    "## Acceptance Evidence\n| Acceptance | Checks |\n| --- | --- |\n| AC-2 | Scope receipt |\n"
                    "## Verification Evidence\n| Check | Command or review | Result | Evidence |\n"
                    "| --- | --- | --- | --- |\n| Scope receipt | reviewer | NOT_APPLICABLE | approved withdrawal |\n",
                    encoding="utf-8",
                )
                self.commit(cancelled, "completed with approved withdrawn Task")
                bad_cancel = Path(negative_dir) / "bad-cancel"
                subprocess.run(
                    ["git", "clone", "-q", cancelled.as_uri(), str(bad_cancel)],
                    check=True,
                )
                cancelled_tree = self.git(cancelled, "rev-parse", f"HEAD:{self.SOURCE}")
                self.move(cancelled)
                self.catalog(cancelled, self.package_row(cancelled_tree))
                self.commit(cancelled, "retain mixed terminal source")
                self.assertEqual([], self.codes(cancelled))
                invalid_receipt = (
                    bad_cancel / self.SOURCE / "tasks/tsk-0002-withdrawn.md"
                )
                invalid_receipt.write_text(
                    invalid_receipt.read_text(encoding="utf-8").replace(
                        "AC-2 scope change removes", "AC-9 scope change removes"
                    ),
                    encoding="utf-8",
                )
                self.commit(bad_cancel, "unbound cancellation disposition")
                invalid_tree = self.git(bad_cancel, "rev-parse", f"HEAD:{self.SOURCE}")
                self.move(bad_cancel)
                self.catalog(bad_cancel, self.package_row(invalid_tree))
                self.commit(bad_cancel, "retain unbound cancellation")
                self.assertIn(
                    "DOC_ARCHIVE_SOURCE_TASK_UNAVAILABLE", self.codes(bad_cancel)
                )

    def move(
        self, root: Path, source: str | None = None, retained: str | None = None
    ) -> None:
        source_path = root / (source or self.SOURCE)
        retained_path = root / (retained or self.RETAINED)
        retained_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.rename(retained_path)

    def catalog(self, root: Path, *rows: str) -> None:
        path = root / self.CATALOG
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "# Central Archive Index\n\n## Retention Envelopes\n\n"
            + self.ENVELOPE_HEADER
            + "".join(rows)
            + "\n## Related Documents\n\n- none\n",
            encoding="utf-8",
        )

    @staticmethod
    def row(retained: str, original: str, kind: str, object_id: str) -> str:
        return (
            f"| `{retained}` | `{original}` | Git {kind} `{object_id}` | "
            "2026-09-15 | completed | none |\n"
        )

    def package_row(self, object_id: str, *, kind: str = "tree") -> str:
        return self.row(
            "completed/0999-evidence/", "docs/03.specs/0999-evidence/", kind, object_id
        )

    def codes(self, root: Path, registry=None) -> list[str]:
        archive = root / "docs"
        paths = tuple(
            sorted(
                path.relative_to(root).as_posix()
                for path in archive.rglob("*.md")
                if path.is_file()
            )
        )
        findings = document_contracts.validate_archive_envelopes(
            registry or self.registry, paths=paths, root=root
        )
        return sorted(item.code for item in findings)

    def defective_capture_with_assessment(
        self,
        root: Path,
        *,
        prior_approval: bool = True,
        frozen_anchor: str | None = None,
        retained_anchor: str | None = None,
        stale_row: bool = False,
        removed_source_link: bool = False,
    ) -> None:
        """Retain a bad capture, then record a scoped later assessment."""

        original_tree = self.repository(root)
        registry = root / "docs/99.templates/registry.json"
        registry.parent.mkdir(parents=True, exist_ok=True)
        registry.write_bytes(REGISTRY_V3_PATH.read_bytes())
        if frozen_anchor is not None:
            neighbor = root / "docs/03.specs/0998-neighbor/doc.md"
            neighbor.parent.mkdir(parents=True)
            neighbor.write_text("# Source evidence\n", encoding="utf-8")
        source_text = (
            f"# Spec\n\n[neighbor](../0998-neighbor/doc.md#{frozen_anchor})\n"
            if frozen_anchor is not None
            else "finalized\n"
        )
        if frozen_anchor is not None:
            (root / self.SOURCE / "spec.md").write_text(source_text, encoding="utf-8")
        if removed_source_link:
            (root / self.SOURCE / "extra.md").write_text(
                "[missing](../0998-absent/doc.md)\n", encoding="utf-8"
            )
        self.commit(root, "adopt Archive controls and source links")
        self.move(root)
        if removed_source_link:
            (root / self.RETAINED / "extra.md").unlink()
        retained_text = (
            source_text.replace(f"#{frozen_anchor}", f"#{retained_anchor}")
            if retained_anchor is not None
            else source_text
        )
        (root / self.RETAINED / "spec.md").write_text(
            retained_text + "capture edit\n", encoding="utf-8"
        )
        self.git(root, "add", "--all")
        index_tree = self.git(root, "write-tree")
        captured = self.git(root, "rev-parse", f"{index_tree}:{self.RETAINED}")
        self.catalog(root, self.package_row(original_tree if stale_row else captured))
        self.commit(root, "retain defective capture")

        registry.write_text(generation_four_registry(ROOT), encoding="utf-8")
        self.commit(root, "adopt generation four for scoped assessment")
        registry.write_text(REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        self.commit(root, "adopt generation six authority")

        authority = root / ".agents/governance/approval-boundaries.md"
        authority.parent.mkdir(parents=True)
        authority.write_text(
            '---\ntitle: "Approval Boundaries"\ntype: "governance/control"\n'
            'status: "active"\nowner: "Governance Architect"\n---\n',
            encoding="utf-8",
        )
        task_path = "docs/03.specs/0997-decision/tasks/tsk-0001-assess.md"
        task = root / task_path
        task.parent.mkdir(parents=True)
        (task.parent.parent / "spec.md").write_text(
            '---\ntype: "sdlc/spec"\nartifact_id: "SPEC-0997"\nstatus: "approved"\n---\n',
            encoding="utf-8",
        )
        (task.parent.parent / "plan.md").write_text(
            '---\ntype: "sdlc/plan"\nartifact_id: "SPEC-0997-PLAN-0001"\nparent_ids: ["SPEC-0997"]\nstatus: "approved"\n---\n',
            encoding="utf-8",
        )
        task.write_text(
            '---\ntitle: "Assessment"\ntype: "sdlc/task"\nstatus: "in-progress"\n'
            'owner: "Archive Maintainer"\nartifact_id: "SPEC-0997-TSK-0001"\n'
            'parent_ids: ["SPEC-0997-PLAN-0001"]\n---\n\n# Assessment\n\n'
            "## Acceptance Criteria\n\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
            "| AC-1 | Assess the retained capture. | pending |\n\n"
            "## Acceptance Evidence\n\n| Acceptance | Checks |\n| --- | --- |\n"
            "| AC-1 | Capture assessment |\n\n"
            "## Verification Evidence\n\n| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n| Capture assessment | planned | NOT_RUN | awaiting approved assessment |\n\n"
            "## Archive Authorization\n\n| Field | Value |\n| --- | --- |\n"
            f"| Unit | {self.RETAINED} |\n| Action | assess |\n"
            "| Before | unreviewed / retained / none |\n"
            "| After | invalidated / retained / capture-review |\n"
            "| Actor | Archive Maintainer |\n"
            f"| Scope | assess {self.RETAINED} |\n"
            "| Approving instruction | User approved this exact isolated action |\n"
            "| Authority | .agents/governance/approval-boundaries.md |\n",
            encoding="utf-8",
        )
        if prior_approval:
            self.commit(root, "authorize later assessment")
        approval = self.git(root, "rev-parse", "HEAD")
        task.write_text(
            task.read_text(encoding="utf-8") + "\n## Archive Decisions\n\n"
            "| Unit | Action | Before | After | Authorization reference | Authority | Reason |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            f"| {self.RETAINED} | assess | unreviewed / retained / none | "
            f"invalidated / retained / capture-review | {approval}:{task_path} | "
            ".agents/governance/approval-boundaries.md | Capture mismatch retained for review |\n",
            encoding="utf-8",
        )
        catalog = root / self.CATALOG
        catalog.write_text(
            catalog.read_text(encoding="utf-8") + "\n## Retention Assessments\n\n"
            "| Retained path | Assessment | Availability | Current owner or replacement "
            "| Decision | Reason | Assessed | Hold |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| `completed/0999-evidence/` | invalidated | retained | none | "
            "SPEC-0997-TSK-0001 | Capture mismatch retained for review | "
            "2026-10-03 | capture-review |\n",
            encoding="utf-8",
        )

    def test_later_authorized_invalidated_hold_quarantines_only_capture_errors(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.defective_capture_with_assessment(root)
            paths = tuple(
                path.relative_to(root).as_posix()
                for path in (root / "docs").rglob("*.md")
            )
            assessment, _ = document_contracts.validate_archive_assessments(
                self.registry, paths=paths, root=root
            )
            self.assertEqual([], [item.code for item in assessment])
            blocking_capture = [
                "DOC_ARCHIVE_ENVELOPE_SOURCE",
                "DOC_ARCHIVE_MOVE_NOT_IDENTICAL",
            ]
            self.assertEqual(blocking_capture, self.codes(root))  # pending worktree
            self.git(root, "add", "--all")
            self.assertEqual(blocking_capture, self.codes(root))  # staged assessment
            self.commit(root, "assess retained capture")
            self.assertEqual([], self.codes(root))  # committed assessment
            blocking, acknowledged = archive_envelopes.assess_archive_envelopes(
                self.registry, paths=paths, root=root
            )
            self.assertEqual((), blocking)
            self.assertEqual(
                ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                [item.code for item in acknowledged],
            )
            self.assertEqual({self.RETAINED}, {item.path for item in acknowledged})

    def test_capture_quarantine_rejects_same_commit_or_missing_hold(self) -> None:
        for prior_approval, missing_hold in ((False, False), (True, True)):
            with self.subTest(prior_approval=prior_approval, missing_hold=missing_hold):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    self.defective_capture_with_assessment(
                        root, prior_approval=prior_approval
                    )
                    if missing_hold:
                        catalog = root / self.CATALOG
                        catalog.write_text(
                            catalog.read_text(encoding="utf-8").replace(
                                "2026-10-03 | capture-review |", "2026-10-03 | none |"
                            ),
                            encoding="utf-8",
                        )
                    self.commit(root, "record attempted assessment")
                    self.assertEqual(
                        [
                            "DOC_ARCHIVE_ENVELOPE_SOURCE",
                            "DOC_ARCHIVE_MOVE_NOT_IDENTICAL",
                        ],
                        self.codes(root),
                    )

    def test_legacy_assessment_without_scoped_approval_cannot_quarantine_capture(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.move(root)
            (root / self.RETAINED / "spec.md").write_text(
                "edited during capture\n", encoding="utf-8"
            )
            self.git(root, "add", "--all")
            tree = self.git(root, "write-tree")
            captured = self.git(root, "rev-parse", f"{tree}:{self.RETAINED}")
            self.catalog(root, self.package_row(captured))
            self.commit(root, "retain defective capture before controls")
            task = root / "docs/03.specs/0997-decision/tasks/tsk-0001-assess.md"
            task.parent.mkdir(parents=True)
            task.write_text(
                '---\ntitle: "Legacy assessment"\ntype: "sdlc/task"\n'
                'status: "completed"\nowner: "Archive Maintainer"\n'
                'artifact_id: "SPEC-0997-TSK-0001"\nspec_id: "SPEC-0997"\n'
                "---\n\n# Legacy assessment\n",
                encoding="utf-8",
            )
            catalog = root / self.CATALOG
            catalog.write_text(
                catalog.read_text(encoding="utf-8") + "\n## Retention Assessments\n\n"
                "| Retained path | Assessment | Availability | Current owner or replacement "
                "| Decision | Reason | Assessed | Hold |\n"
                "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
                "| `completed/0999-evidence/` | invalidated | retained | none | "
                "SPEC-0997-TSK-0001 | Capture mismatch retained for review | "
                "2026-10-03 | capture-review |\n",
                encoding="utf-8",
            )
            self.commit(root, "record legacy assessment without approval")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True, exist_ok=True)
            registry.write_text(
                REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8"
            )
            self.commit(root, "adopt Archive controls after assessment")
            paths = tuple(
                path.relative_to(root).as_posix()
                for path in (root / "docs").rglob("*.md")
            )
            assessed, _ = document_contracts.validate_archive_assessments(
                self.registry, paths=paths, root=root
            )
            self.assertIn(
                "DOC_ARCHIVE_ASSESSMENT_INVALID",
                [item.code for item in assessed],
            )
            self.assertEqual(
                [
                    "DOC_ARCHIVE_ENVELOPE_SOURCE",
                    "DOC_ARCHIVE_MOVE_NOT_IDENTICAL",
                    "DOC_ARCHIVE_SOURCE_TASK_UNAVAILABLE",
                ],
                self.codes(root),
            )

    def test_acknowledged_capture_still_checks_original_outbound_links(self) -> None:
        for anchor, retained, expected in (
            ("source-evidence", None, []),
            ("missing", None, ["#missing"]),
            ("source-evidence", "missing", ["#missing"]),
        ):
            with (
                self.subTest(anchor=anchor),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self.defective_capture_with_assessment(
                    root, frozen_anchor=anchor, retained_anchor=retained
                )
                self.commit(root, "assess retained capture")
                findings = archive_citations.frozen_source_link_findings(
                    root, self.registry
                )
                if expected:
                    self.assertTrue(
                        any(expected[0] in finding for finding in findings), findings
                    )
                else:
                    self.assertEqual([], findings)

    def test_acknowledged_capture_checks_original_only_markdown_members(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.defective_capture_with_assessment(root, removed_source_link=True)
            self.commit(root, "assess retained capture")
            self.assertEqual([], self.codes(root))
            findings = archive_citations.frozen_source_link_findings(
                root, self.registry
            )
            self.assertTrue(
                any("extra.md" in item and "0998-absent" in item for item in findings),
                findings,
            )

    def test_malformed_frozen_link_returns_a_finding(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            (root / self.SOURCE / "spec.md").write_text(
                "# Spec\n\n[bad](%FF)\n", encoding="utf-8"
            )
            self.commit(root, "record malformed source link")
            source_tree = self.git(root, "rev-parse", f"HEAD:{self.SOURCE}")
            self.move(root)
            self.catalog(root, self.package_row(source_tree))
            self.commit(root, "retain malformed source link")
            findings = archive_citations.frozen_source_link_findings(
                root, self.registry
            )
            self.assertTrue(
                any("frozen link extraction unavailable" in item for item in findings),
                findings,
            )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.defective_capture_with_assessment(
                root, frozen_anchor="source-evidence", retained_anchor="%FF"
            )
            self.commit(root, "assess malformed captured link")
            findings = archive_citations.frozen_source_link_findings(
                root, self.registry
            )
            self.assertTrue(
                any("frozen link extraction unavailable" in item for item in findings),
                findings,
            )

    def test_capture_quarantine_requires_original_row_binding_and_frozen_body(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.defective_capture_with_assessment(root, stale_row=True)
            self.commit(root, "assess stale envelope")
            self.assertEqual(
                ["DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                self.codes(root),
            )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.defective_capture_with_assessment(root)
            self.commit(root, "assess captured envelope")
            catalog = root / self.CATALOG
            original = catalog.read_text(encoding="utf-8")
            catalog.write_text(
                original.replace("2026-09-15", "2026-09-16", 1), encoding="utf-8"
            )
            self.git(root, "add", "--", self.CATALOG)
            catalog.write_text(original, encoding="utf-8")
            self.assertEqual(
                ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                self.codes(root),
            )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.defective_capture_with_assessment(root)
            self.commit(root, "assess captured envelope")
            (root / self.RETAINED / "spec.md").write_text(
                "changed after capture\n", encoding="utf-8"
            )
            paths = tuple(
                path.relative_to(root).as_posix()
                for path in (root / "docs").rglob("*.md")
            )
            findings = document_contracts.validate_frozen_archive_history(
                self.registry, paths=paths, root=root
            )
            self.assertIn("DOC_FROZEN_BODY_MUTATED", [item.code for item in findings])
            self.assertEqual(
                ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                self.codes(root),
            )

    def test_capture_quarantine_requires_source_descendant_objects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.defective_capture_with_assessment(root)
            self.commit(root, "assess captured envelope")
            self.assertEqual([], self.codes(root))
            first = archive_envelopes._first_retained_commit(root, self.RETAINED)
            self.assertIsNotNone(first)
            source_blob = self.git(root, "rev-parse", f"{first}^:{self.SOURCE}/spec.md")
            (root / ".git/objects" / source_blob[:2] / source_blob[2:]).unlink()
            self.assertEqual(
                ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                self.codes(root),
            )

    def test_frozen_link_resolves_at_original_revision_and_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            neighbor = root / "docs/03.specs/0998-neighbor/doc.md"
            neighbor.parent.mkdir(parents=True)
            neighbor.write_text("# Source evidence\n", encoding="utf-8")
            spec = root / self.SOURCE / "spec.md"
            spec.write_text(
                "# Spec\n\n[Original evidence](../0998-neighbor/doc.md#source-evidence)\n",
                encoding="utf-8",
            )
            self.commit(root, "record source-context link")
            source_tree = self.git(root, "rev-parse", f"HEAD:{self.SOURCE}")
            self.move(root)
            self.catalog(root, self.package_row(source_tree))
            self.commit(root, "retain package at Archive path")

            valid = archive_citations.frozen_source_link_findings(root, self.registry)
            self.assertEqual([], valid)
            self.assertFalse(
                (root / "docs/98.archive/completed/0998-neighbor/doc.md").exists()
            )

            neighbor.write_text("# Different heading\n", encoding="utf-8")
            self.commit(root, "change current neighbor after retention")
            self.assertEqual(
                [], archive_citations.frozen_source_link_findings(root, self.registry)
            )

    def test_frozen_link_rejects_missing_anchor_in_original_revision(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            neighbor = root / "docs/03.specs/0998-neighbor/doc.md"
            neighbor.parent.mkdir(parents=True)
            neighbor.write_text("# Source evidence\n", encoding="utf-8")
            (root / self.SOURCE / "spec.md").write_text(
                "# Spec\n\n[Original evidence](../0998-neighbor/doc.md#missing)\n",
                encoding="utf-8",
            )
            self.commit(root, "record broken source-context anchor")
            source_tree = self.git(root, "rev-parse", f"HEAD:{self.SOURCE}")
            self.move(root)
            self.catalog(root, self.package_row(source_tree))
            self.commit(root, "retain package at Archive path")

            findings = archive_citations.frozen_source_link_findings(
                root, self.registry
            )

        self.assertTrue(any("historical anchor #missing" in item for item in findings))

    def test_uncommitted_identical_move_with_its_row_is_valid(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            self.catalog(root, self.package_row(tree))

            self.assertEqual([], self.codes(root))

    def test_committed_identical_move_with_its_row_is_valid(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            self.catalog(root, self.package_row(tree))
            self.commit(root, "dispose")

            self.assertEqual([], self.codes(root))

    def test_a_move_after_the_section_exists_needs_a_row(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.catalog(root)
            self.commit(root, "envelope section")
            self.move(root)
            self.commit(root, "dispose without a row")

            self.assertEqual(["DOC_ARCHIVE_ENVELOPE_MISSING"], self.codes(root))

    def test_a_repeated_row_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            self.catalog(root, self.package_row(tree), self.package_row(tree))

            self.assertEqual(["DOC_ARCHIVE_ENVELOPE_DUPLICATE"], self.codes(root))

    def test_rows_that_name_no_retained_root_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            self.catalog(
                root,
                self.package_row(tree),
                self.row(
                    "completed/0998-absent/", "docs/03.specs/0998-absent/", "tree", tree
                ),
                "| completed/0997-unformatted/ | docs/03.specs/0997-unformatted/ | tree | 2026-09-15 | completed | none |\n",
            )

            self.assertEqual(
                ["DOC_ARCHIVE_ENVELOPE_ORPHAN", "DOC_ARCHIVE_ENVELOPE_ORPHAN"],
                self.codes(root),
            )

    def test_a_row_naming_another_original_path_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            self.catalog(
                root,
                self.row(
                    "completed/0999-evidence/",
                    "docs/03.specs/0998-evidence/",
                    "tree",
                    tree,
                ),
            )

            self.assertEqual(["DOC_ARCHIVE_ENVELOPE_ORIGIN"], self.codes(root))

    def test_a_package_recorded_as_a_blob_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            self.catalog(root, self.package_row(tree, kind="blob"))

            self.assertEqual(["DOC_ARCHIVE_ENVELOPE_KIND"], self.codes(root))

    def test_a_row_naming_an_earlier_revision_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stale = self.repository(root)
            note = root / self.SOURCE / "tasks/tsk-0001-proof.md"
            note.write_text(
                note.read_text(encoding="utf-8") + "\nFinalized.\n", encoding="utf-8"
            )
            self.commit(root, "finalize before the move")
            self.move(root)
            self.catalog(root, self.package_row(stale))

            self.assertEqual(
                [
                    "DOC_ARCHIVE_ENVELOPE_SOURCE",
                    "DOC_ARCHIVE_MOVE_NOT_IDENTICAL",
                    "DOC_ARCHIVE_SOURCE_TASK_UNAVAILABLE",
                ],
                self.codes(root),
            )

    def test_an_edit_made_during_the_move_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            (root / self.RETAINED / "spec.md").write_text(
                "status changed while moving\n", encoding="utf-8"
            )
            self.catalog(root, self.package_row(tree))
            uncommitted = self.codes(root)
            self.commit(root, "dispose with an edit")
            committed = self.codes(root)

        self.assertEqual(["DOC_ARCHIVE_MOVE_NOT_IDENTICAL"], uncommitted)
        self.assertEqual(["DOC_ARCHIVE_MOVE_NOT_IDENTICAL"], committed)

    def test_a_root_retained_before_the_section_existed_is_legacy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.move(root)
            self.commit(root, "dispose before envelopes existed")
            self.catalog(root)
            self.commit(root, "introduce the envelope section")

            self.assertEqual([], self.codes(root))

    def test_a_root_retained_with_the_section_is_not_legacy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.move(root)
            self.catalog(root)
            self.commit(root, "dispose and introduce the section together")

            self.assertEqual(["DOC_ARCHIVE_ENVELOPE_MISSING"], self.codes(root))

    def test_a_superseded_file_maps_back_to_its_mirrored_origin(self) -> None:
        decision = "docs/02.architecture/decisions/0999-evidence.md"
        retained = (
            "docs/98.archive/superseded/02.architecture/decisions/0999-evidence.md"
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            (root / decision).parent.mkdir(parents=True)
            (root / decision).write_text("superseded decision\n", encoding="utf-8")
            self.commit(root, "decision")
            blob = self.git(root, "rev-parse", f"HEAD:{decision}")
            self.move(root, decision, retained)
            self.catalog(
                root,
                self.row(
                    "superseded/02.architecture/decisions/0999-evidence.md",
                    decision,
                    "blob",
                    blob,
                ),
            )

            self.assertEqual([], self.codes(root))

    def test_a_disposition_landed_by_a_merge_commit_is_valid(self) -> None:
        """Only the merged parent holds the finalized package the row names."""

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.git(root, "branch", "topic")
            (root / "main.txt").write_text("main\n", encoding="utf-8")
            self.commit(root, "main work")
            self.git(root, "checkout", "-q", "topic")
            spec = root / self.SOURCE / "spec.md"
            spec.write_text(
                spec.read_text(encoding="utf-8") + "finalized on topic\n",
                encoding="utf-8",
            )
            self.commit(root, "finalize on topic")
            tree = self.git(root, "rev-parse", f"topic:{self.SOURCE}")
            self.git(root, "checkout", "-q", "main")
            self.git(root, "merge", "--no-commit", "topic")
            self.move(root)
            self.catalog(root, self.package_row(tree))
            self.commit(root, "merge with disposition")

            self.assertEqual([], self.codes(root))

    def superseded_decision(self, root: Path) -> tuple[str, str, str]:
        """Commit a decision and return its path, retained path, and blob."""

        decision = "docs/02.architecture/decisions/0999-evidence.md"
        retained = (
            "docs/98.archive/superseded/02.architecture/decisions/0999-evidence.md"
        )
        (root / decision).parent.mkdir(parents=True)
        (root / decision).write_text("superseded decision\n", encoding="utf-8")
        self.commit(root, "decision")
        return decision, retained, self.git(root, "rev-parse", f"HEAD:{decision}")

    def test_a_mode_change_during_the_move_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            decision, retained, blob = self.superseded_decision(root)
            self.move(root, decision, retained)
            (root / retained).chmod(0o755)
            self.catalog(
                root,
                self.row(
                    retained.removeprefix("docs/98.archive/"), decision, "blob", blob
                ),
            )
            uncommitted = self.codes(root)
            self.commit(root, "dispose with a mode change")
            committed = self.codes(root)

        self.assertEqual(["DOC_ARCHIVE_MOVE_NOT_IDENTICAL"], uncommitted)
        self.assertEqual(["DOC_ARCHIVE_MOVE_NOT_IDENTICAL"], committed)

    def test_profiles_that_disagree_on_the_origin_are_reported(self) -> None:
        registry = replace(
            self.registry,
            profiles=tuple(
                replace(
                    profile,
                    targets=tuple(
                        target.replace("docs/03.specs/", "docs/04.elsewhere/")
                        for target in profile.targets
                    ),
                )
                if profile.id == "sdlc:plan"
                else profile
                for profile in self.registry.profiles
            ),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            self.catalog(root, self.package_row(tree))

            self.assertEqual(
                ["DOC_ARCHIVE_ENVELOPE_ORIGIN"], self.codes(root, registry)
            )

    def test_a_catalog_reached_through_a_symlink_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            self.catalog(root, self.package_row(tree))
            catalog = root / self.CATALOG
            stored = root / "catalog-copy.txt"
            catalog.rename(stored)
            catalog.symlink_to(stored)

            self.assertEqual(["DOC_FROZEN_HISTORY_UNAVAILABLE"], self.codes(root))

    def test_a_package_row_without_its_trailing_slash_is_misshapen(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            self.catalog(
                root,
                self.row(
                    "completed/0999-evidence",
                    "docs/03.specs/0999-evidence",
                    "tree",
                    tree,
                ),
            )

            self.assertEqual(["DOC_ARCHIVE_ENVELOPE_KIND"], self.codes(root))

    def test_rows_outside_a_table_name_no_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            (root / self.CATALOG).parent.mkdir(parents=True, exist_ok=True)
            (root / self.CATALOG).write_text(
                "# Central Archive Index\n\n## Retention Envelopes\n\n"
                + self.package_row(tree),
                encoding="utf-8",
            )

            self.assertEqual(
                ["DOC_ARCHIVE_ENVELOPE_MISSING", "DOC_ARCHIVE_ENVELOPE_ORPHAN"],
                self.codes(root),
            )

    def test_a_root_retained_by_a_parentless_commit_has_no_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.git(root, "init", "-q", "-b", "main")
            member = root / self.RETAINED / "spec.md"
            member.parent.mkdir(parents=True)
            member.write_text("retained from the first commit\n", encoding="utf-8")
            self.catalog(root, self.package_row("0" * 40))
            self.commit(root, "retained without a source")

            self.assertEqual(
                ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                self.codes(root),
            )

    def test_a_checkout_below_its_history_root_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outer = Path(directory)
            root = outer / "nested"
            self.git(outer, "init", "-q", "-b", "main")
            member = root / self.SOURCE / "spec.md"
            member.parent.mkdir(parents=True)
            member.write_text("nested package\n", encoding="utf-8")
            self.commit(outer, "nested package")
            tree = self.git(outer, "rev-parse", f"HEAD:nested/{self.SOURCE}")
            self.move(root)
            self.catalog(root, self.package_row(tree))

            self.assertEqual(["DOC_FROZEN_HISTORY_UNAVAILABLE"], self.codes(root))

    def test_an_exempt_root_may_differ_from_its_source(self) -> None:
        source = "docs/03.specs/0076-unified-document-contract-model"
        retained = "docs/98.archive/completed/0076-unified-document-contract-model"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.git(root, "init", "-q", "-b", "main")
            member = root / source / "spec.md"
            member.parent.mkdir(parents=True)
            member.write_text("active package\n", encoding="utf-8")
            self.commit(root, "active package")
            tree = self.git(root, "rev-parse", f"HEAD:{source}")
            self.move(root, source, retained)
            (root / retained / "spec.md").write_text(
                "completed during the move\n", encoding="utf-8"
            )
            self.catalog(
                root,
                self.row(
                    "completed/0076-unified-document-contract-model/",
                    f"{source}/",
                    "tree",
                    tree,
                ),
            )
            self.commit(root, "dispose with a status edit")

            self.assertEqual([], self.codes(root))

    def test_git_errors_are_reported_as_unavailable(self) -> None:
        """A failing Git query is not evidence that a row is missing or wrong."""

        real = archive_envelopes._git_status

        def failing(command: str):
            def run(history_root: Path, *arguments: str):
                if arguments[0] == command:
                    return subprocess.CompletedProcess(
                        ["git", *arguments], 128, "", "fatal: simulated"
                    )
                return real(history_root, *arguments)

            return run

        for command, with_row in (
            ("merge-base", False),
            ("log", False),
            ("rev-list", True),
        ):
            with (
                self.subTest(command=command),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                tree = self.repository(root)
                self.move(root)
                if with_row:
                    self.catalog(root, self.package_row(tree))
                    self.commit(root, "dispose")
                else:
                    self.commit(root, "dispose before envelopes existed")
                    self.catalog(root)
                    self.commit(root, "introduce the envelope section")
                with mock.patch.object(
                    archive_envelopes, "_git_status", side_effect=failing(command)
                ):
                    codes = self.codes(root)

                self.assertEqual(["DOC_FROZEN_HISTORY_UNAVAILABLE"], codes)

    def test_shallow_history_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            clone = Path(directory) / "clone"
            source.mkdir()
            tree = self.repository(source)
            self.move(source)
            self.catalog(source, self.package_row(tree))
            self.commit(source, "dispose")
            (source / "after.txt").write_text("after\n", encoding="utf-8")
            self.commit(source, "after the disposition")
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", source.as_uri(), str(clone)],
                check=True,
                text=True,
                capture_output=True,
            )

            self.assertEqual(["DOC_FROZEN_HISTORY_UNAVAILABLE"], self.codes(clone))

    def test_a_catalog_with_no_retained_root_and_no_row_needs_no_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.catalog(root)

            self.assertEqual([], self.codes(root))

    def test_the_repository_catalog_holds(self) -> None:
        # Approved history-only removals keep their envelope rows; the
        # assessment admits them exactly as the product's contract run does.
        paths = tuple(
            sorted(
                path.relative_to(ROOT).as_posix()
                for path in (ROOT / "docs").rglob("*.md")
                if path.is_file()
            )
        )
        assessments, admitted = document_contracts.validate_archive_assessments(
            self.registry, paths=paths, root=ROOT
        )
        self.assertEqual([], [item.code for item in assessments])
        findings = document_contracts.validate_archive_envelopes(
            self.registry, paths=paths, root=ROOT, admitted_removals=admitted
        )
        self.assertEqual([], sorted(item.code for item in findings))

    def test_the_pre_identity_exception_set_is_closed(self) -> None:
        """The exempt set is exactly the roots whose move rewrote the payload.

        The set is recomputed from Git without the validator: a root belongs to
        it when the first commit containing its retained path holds an object
        other than the one its envelope row names.
        """

        catalog = (ARCHIVE_ROOT / "README.md").read_text(encoding="utf-8")
        envelope = catalog.split("## Retention Envelopes", 1)[1].split("\n## ", 1)[0]
        differing = set()
        for retained, original, object_id in re.findall(
            r"^\| `([^`]+)` \| `([^`]+)` \| Git (?:blob|tree) `([0-9a-f]{40})` \|",
            envelope,
            re.M,
        ):
            path = "docs/98.archive/" + retained.rstrip("/")
            history = self.git(
                ROOT, "log", "--reverse", "--full-history", "--format=%H", "--", path
            )
            first = next(
                (
                    commit
                    for commit in history.split()
                    if self.git(ROOT, "ls-tree", commit, "--", path)
                ),
                None,
            )
            if first is None:
                # A pending first retention has no retained-path commit yet.
                self.assertTrue((ROOT / path).exists(), path)
                self.assertEqual(
                    object_id,
                    self.git(ROOT, "rev-parse", f"HEAD:{original.rstrip('/')}"),
                )
                continue
            if self.git(ROOT, "rev-parse", f"{first}:{path}") != object_id:
                differing.add(path)

        self.assertEqual(archive_envelopes.PRE_IDENTITY_MOVES, differing)

    def test_pending_first_retention_checks_head_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = self.repository(root)
            self.move(root)
            with (
                mock.patch.object(sys.modules[__name__], "ROOT", root),
                mock.patch.object(
                    sys.modules[__name__], "ARCHIVE_ROOT", root / "docs/98.archive"
                ),
                mock.patch.object(archive_envelopes, "PRE_IDENTITY_MOVES", frozenset()),
            ):
                self.catalog(root, self.package_row(tree))
                self.test_the_pre_identity_exception_set_is_closed()

                self.catalog(root, self.package_row("0" * 40))
                with self.assertRaises(AssertionError):
                    self.test_the_pre_identity_exception_set_is_closed()


class MinimalArchiveContractTests(unittest.TestCase):
    @staticmethod
    def _citation_catalog(root: Path, *rows: str) -> None:
        catalog = root / "docs/98.archive/README.md"
        catalog.parent.mkdir(parents=True, exist_ok=True)
        catalog.write_text(
            "# Archive\n\n## Retention Assessments\n\n"
            "| Retained path | Assessment | Availability | Current owner or replacement | Decision | Reason | Assessed | Hold |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n" + "".join(rows),
            encoding="utf-8",
        )

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = document_contracts.load_registry(
            REGISTRY_PATH,
            repo_root=ROOT,
        )
        if diagnostics or cls.registry is None:
            raise AssertionError(diagnostics)
        cls.profiles = {profile.id: profile for profile in cls.registry.profiles}

    RETENTION_CLASSES = ("completed", "superseded", "retired", "resolved")
    ROUTE_DISPOSITIONS = ("tombstones", "migrations")
    TERMINAL_DISPOSITION_STATUSES = {
        "completed": frozenset({"completed"}),
        "superseded": frozenset({"superseded"}),
        "retired": frozenset({"retired", "cancelled"}),
        "resolved": frozenset({"resolved", "published"}),
    }

    def test_the_archive_root_has_only_catalog_and_registered_families(self) -> None:
        """The Registry owns admitted Archive directories; no loose body is allowed."""

        families = {
            target.split("/")[2]
            for profile in self.registry.profiles
            for target in profile.targets
            if target.startswith("docs/98.archive/") and target.count("/") > 2
        }
        entries = sorted(path.name for path in ARCHIVE_ROOT.iterdir())

        self.assertNotEqual([], entries, "the reader found no Archive entry")
        self.assertEqual(
            ["README.md"], [name for name in entries if (ARCHIVE_ROOT / name).is_file()]
        )
        self.assertEqual(
            set(),
            {name for name in entries if (ARCHIVE_ROOT / name).is_dir()} - families,
        )

    def test_every_archive_file_is_selected_by_a_registered_target(self) -> None:
        """A retained body keeps the profile that governed it while current.

        This replaced a shape regex written by hand, which admitted a package
        directory holding `spec.md`, `plan.md`, and Tasks and nothing else. It
        was a second declaration of the Registry's own targets and it disagreed
        with them: a package carrying a data model or an interface contract
        could not be retained at all, though rule 3 keeps a completed package in
        full. Reading the targets instead leaves one declaration, and a file
        no target selects is a file no profile governs.
        """

        selected = {
            path.resolve()
            for profile in self.registry.profiles
            for target in profile.targets
            for path in ROOT.glob(target)
            if path.is_file()
        }
        present = sorted(path for path in ARCHIVE_ROOT.rglob("*") if path.is_file())

        self.assertNotEqual([], present, "the reader found no Archive file")
        self.assertNotEqual(set(), selected, "the reader selected no file at all")
        self.assertEqual(
            [],
            [
                path.relative_to(ROOT).as_posix()
                for path in present
                if path.resolve() not in selected
            ],
        )

    def test_every_registered_retention_target_has_a_compatible_lifecycle_state(
        self,
    ) -> None:
        """Every retained home names a compatible domain outcome.

        Disposition names describe why a body moved; they do not replace the
        domain vocabulary. For example, a cancelled package is retired while a
        published Postmortem belongs to the resolved Incident evidence bundle.
        """

        offenders: dict[str, list[str]] = {}
        registered = 0
        for profile in self.registry.profiles:
            for target in profile.targets:
                for retention_class in self.RETENTION_CLASSES:
                    if not target.startswith(f"docs/98.archive/{retention_class}/"):
                        continue
                    registered += 1
                    compatible = self.TERMINAL_DISPOSITION_STATUSES[retention_class]
                    if (
                        self.registry.schema_version == "6.0.0"
                        and retention_class == "completed"
                        and profile.id in {"sdlc:spec", "sdlc:plan"}
                    ):
                        # These are approved authority in generation six; the
                        # Archive source Task proof establishes completion.
                        compatible = frozenset({"approved"})
                    if set(profile.allowed_statuses).isdisjoint(compatible):
                        offenders.setdefault(profile.id, []).append(target)

        self.assertNotEqual(0, registered, "the reader found no retention target")
        self.assertEqual({}, offenders)

    def test_a_retained_class_holds_whole_packages(self) -> None:
        """A retained package keeps the body that was governed, not a summary."""

        packages = sorted((ARCHIVE_ROOT / "completed").glob("[0-9][0-9][0-9][0-9]-*"))

        self.assertNotEqual([], packages, "the reader found no retained package")
        for package in packages:
            with self.subTest(package=package.name):
                self.assertTrue((package / "spec.md").is_file())
                self.assertTrue((package / "plan.md").is_file())
                self.assertNotEqual([], sorted((package / "tasks").glob("tsk-*.md")))

    def test_registry_exposes_only_catalog_and_exceptional_tombstone(self) -> None:
        archive_profiles = {
            profile.id: profile
            for profile in self.registry.profiles
            if profile.lifecycle_class == "archive"
        }
        self.assertEqual(
            {"archive:readme-catalog", "archive:migration", "archive:tombstone"},
            set(archive_profiles),
        )
        catalog = archive_profiles["archive:readme-catalog"]
        self.assertEqual("retain-in-place", catalog.retention_mode)
        tombstone = archive_profiles["archive:tombstone"]
        # A Tombstone names the artifact it retires, so its identifier carries
        # that identifier rather than a family prefix of its own.
        self.assertEqual(
            "tomb-{retired_prefix}-{filename_number}",
            tombstone.stable_identity.identity_forms["artifact_id"],
        )
        migration = archive_profiles["archive:migration"]
        self.assertEqual("sealed-record", tombstone.retention_mode)
        self.assertEqual("sealed-record", migration.retention_mode)
        self.assertEqual(
            {"artifact_id": "MIG-{filename_number}"},
            migration.stable_identity.identity_forms,
        )
        self.assertEqual(
            ("docs/98.archive/migrations/[0-9][0-9][0-9][0-9]-*.md",),
            migration.targets,
        )
        self.assertEqual(("sealed",), tombstone.allowed_statuses)
        self.assertEqual(("Disposition",), tombstone.required_sections)
        self.assertEqual(
            ("docs/98.archive/tombstones/[0-9][0-9][0-9][0-9]-*.md",),
            tombstone.targets,
        )

    def test_tombstone_form_is_minimal_route_disposition(self) -> None:
        text = TOMBSTONE_TEMPLATE.read_text(encoding="utf-8")
        for required in (
            "Retired route:",
            "Current route:",
            "Reason:",
        ):
            self.assertIn(required, text)
        for forbidden in (
            "recovery_commit",
            "body_sha256",
            "line_number",
            "expected_total",
        ):
            self.assertNotIn(forbidden, text)
        self.assertIsNone(re.search(r"\b[0-9a-f]{40}\b", text))

    def _archive_provenance_registry_text(self, payload: dict) -> str:
        controls = payload["lifecycle_controls"]
        declaration = controls.get("profile_migrations")
        if declaration is not None:
            # Independently governed profile provenance is not archive recovery.
            # Mask only its validated revision, preserving every other field.
            parsed = historical_profile_migrations.parse_profile_migrations(declaration)
            self.assertIsInstance(parsed, tuple)
            row = dict(declaration[0], source_revision="approved-profile-migration")
            controls = dict(controls, profile_migrations=[row])
            payload = dict(payload, lifecycle_controls=controls)
        return json.dumps(payload)

    def test_profile_revision_does_not_exempt_other_archive_provenance(self) -> None:
        payload = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        row = retained_migration_row()
        pin = row["source_revision"]
        payload["lifecycle_controls"]["profile_migrations"] = [row]
        seeded = dict(payload, unrelated_provenance=pin)
        self.assertRegex(
            self._archive_provenance_registry_text(seeded), r"\b[0-9a-f]{40}\b"
        )
        self.assertEqual(
            pin,
            row["source_revision"],
        )

    def test_archive_provenance_is_confined_to_retention_envelopes(self) -> None:
        catalog = (ARCHIVE_ROOT / "README.md").read_text(encoding="utf-8")
        prefix, remainder = catalog.split("## Retention Envelopes", maxsplit=1)
        envelope, suffix = remainder.split("## Related Documents", maxsplit=1)
        other_surfaces = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (
                TOMBSTONE_TEMPLATE,
                ROOT / "docs/99.templates/templates/README.md",
            )
        )

        other_surfaces += self._archive_provenance_registry_text(
            json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        )

        for forbidden in (
            "recovery_commit",
            "migration_profile",
            "stage04_archive_package_exception",
        ):
            self.assertNotIn(forbidden, catalog + other_surfaces)
        self.assertIsNone(re.search(r"\b[0-9a-f]{40}\b", prefix + suffix))
        self.assertIsNone(re.search(r"\b[0-9a-f]{40}\b", other_surfaces))
        source_objects = re.findall(r"Git (blob|tree) `([0-9a-f]{40})`", envelope)
        self.assertNotEqual(
            [], source_objects, "no canonical provenance envelope found"
        )
        self.assertEqual(
            [object_id for _kind, object_id in source_objects],
            re.findall(r"\b[0-9a-f]{40}\b", envelope),
        )
        for expected_kind, object_id in source_objects:
            with self.subTest(object_id=object_id):
                actual_kind = subprocess.check_output(
                    ["git", "cat-file", "-t", object_id],
                    cwd=ROOT,
                    text=True,
                ).strip()
                self.assertEqual(expected_kind, actual_kind)

    def test_active_stage_links_to_archive_are_rejected(self) -> None:
        links = runpy.run_path(str(ROOT / "scripts/validation/docs_links.py"))
        validate = links["validate_archive_recovery_links"]

        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            self._citation_catalog(repo_root)
            active_doc = repo_root / ".agents/governance/policy.md"
            active_doc.parent.mkdir(parents=True)
            active_doc.write_text(
                "[Archive catalog](../../docs/98.archive/README.md)\n"
                "[Replaced](../../docs/98.archive/superseded/02.architecture/decisions/0999-replaced.md)\n",
                encoding="utf-8",
            )
            root_router = repo_root / "docs/README.md"
            root_router.parent.mkdir(parents=True, exist_ok=True)
            root_router.write_text(
                "[Archive](./98.archive/README.md)\n",
                encoding="utf-8",
            )

            original_root = validate.__globals__["ROOT"]
            validate.__globals__["ROOT"] = repo_root
            try:
                errors = validate()
            finally:
                validate.__globals__["ROOT"] = original_root

        self.assertEqual(1, len(errors))
        self.assertIn(".agents/governance/policy.md", errors[0])
        self.assertIn(
            "docs/98.archive/superseded/02.architecture/decisions/0999-replaced.md",
            errors[0],
        )

    def test_only_completed_is_open_by_class_and_incidents_by_form(self) -> None:
        """The index and one class are citable, plus two forms inside a closed class.

        The index is open because it is how a reader reaches a frozen record a
        current document names only by identifier. `superseded/` is closed
        because citing a superseded rule is how a superseded rule returns; its
        successor is the thing worth citing. The one opening below the index is
        scoped to a form rather than a class: a resolved incident record and its
        postmortem stay citable, because a runbook that cannot point at a
        postmortem has to restate it. The two cases under `resolved/` that differ
        only in path shape are what prove the exception is bound to the owning
        profiles and has not widened into the class.
        """

        links = runpy.run_path(str(ROOT / "scripts/validation/docs_links.py"))
        validate = links["validate_archive_recovery_links"]
        linkable = links["LINKABLE_ARCHIVE_CLASSES"]
        profiles = links["linkable_archive_profile_targets"]()

        self.assertEqual(("completed",), linkable)
        self.assertNotEqual((), profiles, "the incident exception resolved to nothing")

        cases = (
            ("completed/0999-retained/spec.md", 0),
            ("superseded/02.architecture/decisions/0999-replaced.md", 1),
            ("resolved/0999-incident/incident.md", 1),
            (
                "resolved/05.operations/incidents/2026/inc-0001-outage/incident.md",
                0,
            ),
            (
                "resolved/05.operations/incidents/2026/inc-0001-outage/postmortem.md",
                0,
            ),
            ("resolved/05.operations/incidents/2026/inc-0001-outage/notes.md", 1),
            ("retired/01.requirements/0999-withdrawn.md", 1),
            ("README.md", 0),
            ("completed/README.md", 1),
            ("superseded/README.md", 1),
            ("migrations/0999-moved.md", 1),
        )
        for target, expected in cases:
            with self.subTest(target=target):
                with tempfile.TemporaryDirectory() as temp_dir:
                    repo_root = Path(temp_dir)
                    self._citation_catalog(repo_root)
                    owner = repo_root / "docs/03.specs/0998-owner/spec.md"
                    owner.parent.mkdir(parents=True)
                    owner.write_text("# Current owner\n", encoding="utf-8")
                    active = repo_root / ".agents/governance/policy.md"
                    active.parent.mkdir(parents=True)
                    active.write_text(
                        "## Historical evidence\n\n"
                        "[Current owner](../../docs/03.specs/0998-owner/spec.md)\n"
                        f"[archive](../../docs/98.archive/{target})\n",
                        encoding="utf-8",
                    )
                    original = validate.__globals__["ROOT"]
                    validate.__globals__["ROOT"] = repo_root
                    try:
                        errors = validate()
                    finally:
                        validate.__globals__["ROOT"] = original

                self.assertEqual(expected, len(errors))

    def test_incident_historical_evidence_still_obeys_assessment_and_route(
        self,
    ) -> None:
        """Incident forms gain historical scope after assessment and route checks."""

        links = runpy.run_path(str(ROOT / "scripts/validation/docs_links.py"))
        validate = links["validate_archive_recovery_links"]
        sources = links["archive_citing_source_patterns"]()

        self.assertNotEqual(
            (), sources, "the incident source exception resolved to nothing"
        )
        self.assertFalse(any(p.startswith("docs/98.archive/") for p in sources))

        folder = "docs/05.operations/incidents/2026/inc-0001-outage"
        cases = (
            (f"{folder}/incident.md", 2),
            (f"{folder}/postmortem.md", 2),
            (f"{folder}/notes.md", 3),
            ("docs/05.operations/runbooks/0001-restore.md", 3),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                with tempfile.TemporaryDirectory() as temp_dir:
                    repo_root = Path(temp_dir)
                    self._citation_catalog(
                        repo_root,
                        "| `retired/01.requirements/0999-withdrawn.md` | withdrawn | retained | none | SPEC-0999-TSK-0001 | Withdrawn evidence | 2026-09-28 | none |\n",
                    )
                    path = repo_root / source
                    path.parent.mkdir(parents=True)
                    depth = "../" * (len(Path(source).parts) - 1)
                    path.write_text(
                        "## Historical evidence\n\n"
                        f"[replaced]({depth}docs/98.archive/superseded/02.architecture/decisions/0999-replaced.md)\n"
                        f"[withdrawn]({depth}docs/98.archive/retired/01.requirements/0999-withdrawn.md)\n"
                        f"[route]({depth}docs/98.archive/tombstones/0999-route.md)\n",
                        encoding="utf-8",
                    )
                    original = validate.__globals__["ROOT"]
                    validate.__globals__["ROOT"] = repo_root
                    try:
                        errors = validate()
                    finally:
                        validate.__globals__["ROOT"] = original

                self.assertEqual(expected, len(errors))

    def test_direct_archive_citations_require_their_source_context(self) -> None:
        links = runpy.run_path(str(ROOT / "scripts/validation/docs_links.py"))
        validate = links["validate_archive_recovery_links"]
        target = "docs/98.archive/completed/0999-evidence/spec.md"
        cases = (
            (
                "docs/03.specs/0998-consumer/spec.md",
                "[evidence](../../98.archive/completed/0999-evidence/spec.md)\n",
                "current owner",
            ),
            (
                "docs/05.operations/incidents/2026/inc-0001-outage/incident.md",
                "[evidence](../../../../../docs/98.archive/completed/0999-evidence/spec.md)\n",
                "historical context",
            ),
        )
        for source, content, expected_reason in cases:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as temp_dir:
                repo_root = Path(temp_dir)
                self._citation_catalog(repo_root)
                source_path = repo_root / source
                source_path.parent.mkdir(parents=True)
                source_path.write_text(content, encoding="utf-8")
                original = validate.__globals__["ROOT"]
                validate.__globals__["ROOT"] = repo_root
                try:
                    errors = validate()
                finally:
                    validate.__globals__["ROOT"] = original

                self.assertEqual(1, len(errors), errors)
                self.assertIn(target, errors[0])
                self.assertIn(expected_reason, errors[0])

    def test_documentation_hub_and_stage99_keep_the_target_rule(self) -> None:
        """The hub and Stage 99 reach the Archive through its index only.

        Both are maintenance discovery surfaces for Stage 98, so a link to the
        index is how they lead a maintainer in. They were outside the scan, so
        a link from either into a closed class passed unread.
        """

        links = runpy.run_path(str(ROOT / "scripts/validation/docs_links.py"))
        validate = links["validate_archive_recovery_links"]
        sources = {
            "docs/README.md": (
                "[Archive](./98.archive/README.md)\n"
                "[Replaced](./98.archive/superseded/0999-replaced.md)\n"
            ),
            "docs/99.templates/README.md": (
                "[Archive](../98.archive/README.md)\n"
                "[Withdrawn](../98.archive/retired/0999-withdrawn.md)\n"
            ),
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            for relative, text in sources.items():
                source = repo_root / relative
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_text(text, encoding="utf-8")
            original = validate.__globals__["ROOT"]
            validate.__globals__["ROOT"] = repo_root
            try:
                errors = validate()
            finally:
                validate.__globals__["ROOT"] = original

        self.assertEqual(2, len(errors), errors)
        self.assertTrue(
            any(
                error.startswith("docs/README.md:")
                and "docs/98.archive/superseded/0999-replaced.md" in error
                for error in errors
            ),
            errors,
        )
        self.assertTrue(
            any(
                error.startswith("docs/99.templates/README.md:")
                and "docs/98.archive/retired/0999-withdrawn.md" in error
                for error in errors
            ),
            errors,
        )

    def test_frozen_bodies_do_not_publish_current_outbound_links(self) -> None:
        """Only current Stage 98 metadata participates in the current link graph."""

        documents = runpy.run_path(str(ROOT / "scripts/validation/documents.py"))
        link_sources = documents["_link_sources"]

        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            current = repo_root / "docs/03.specs/0001-current/spec.md"
            catalog = repo_root / "docs/98.archive/README.md"
            frozen = [
                repo_root / "docs/98.archive/completed/0001-evidence/spec.md",
                repo_root
                / "docs/98.archive/superseded/02.architecture/decisions/0001-evidence.md",
                repo_root / "docs/98.archive/retired/01.requirements/0001-evidence.md",
                repo_root
                / "docs/98.archive/resolved/05.operations/incidents/2026/inc-0001-evidence/incident.md",
            ]
            for source in (current, catalog, *frozen):
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_text("[historical](missing.md)\n", encoding="utf-8")

            sources = {
                source.relative_to(repo_root).as_posix()
                for source in link_sources(repo_root, self.registry)
            }

        self.assertIn("docs/03.specs/0001-current/spec.md", sources)
        self.assertIn("docs/98.archive/README.md", sources)
        for source in frozen:
            self.assertNotIn(source.relative_to(repo_root).as_posix(), sources)

    def test_frozen_source_filtering_consumes_registry_retention_mode(self) -> None:
        documents = runpy.run_path(str(ROOT / "scripts/validation/documents.py"))
        is_frozen = documents["_is_frozen_archive_source"]
        path = "docs/98.archive/completed/0001-evidence/spec.md"

        self.assertTrue(is_frozen(self.registry, path))
        registry = replace(
            self.registry,
            profiles=tuple(
                replace(profile, retention_mode="retain-in-place")
                if profile.id == "sdlc:spec"
                else profile
                for profile in self.registry.profiles
            ),
        )

        self.assertFalse(is_frozen(registry, path))

    def test_frozen_frontmatter_presentation_consumes_retention_mode(self) -> None:
        relative = (
            "docs/98.archive/superseded/02.architecture/decisions/"
            "0014-current-authority-and-archive-boundary.md"
        )
        text = (
            (ROOT / relative)
            .read_text(encoding="utf-8")
            .replace('owner: "System Architect"', "owner: System Architect", 1)
        )
        frozen_codes = {
            item.code
            for item in document_contracts.validate_document(
                self.registry, path=relative, text=text
            )
        }
        self.assertNotIn("DOC_NONCANONICAL_SCALAR_QUOTE", frozen_codes)

        registry = replace(
            self.registry,
            profiles=tuple(
                replace(profile, retention_mode="retain-in-place")
                if profile.id == "sdlc:architecture-decision"
                else profile
                for profile in self.registry.profiles
            ),
        )
        current_codes = {
            item.code
            for item in document_contracts.validate_document(
                registry, path=relative, text=text
            )
        }

        self.assertIn("DOC_NONCANONICAL_SCALAR_QUOTE", current_codes)

    def test_the_retention_index_agrees_with_the_retention_tier(self) -> None:
        """A body and its catalog envelope row relocate together or not at all.

        The catalog indexes the class directory, not each package, so the
        package-level record is the envelope. Packages 0057 to 0074 predate
        envelopes and are reached by identifier under `completed/`.
        """

        catalog = (ARCHIVE_ROOT / "README.md").read_text(encoding="utf-8")
        envelopes = catalog.split("## Retention Envelopes", 1)[1].split("\n## ", 1)[0]
        rows = set(
            re.findall(r"^\| `completed/([0-9]{4}-[a-z0-9-]+)/` \|", envelopes, re.M)
        )
        directories = {
            path.name
            for path in (ARCHIVE_ROOT / "completed").glob("[0-9][0-9][0-9][0-9]-*")
            if int(path.name[:4]) >= 75
        }
        # An approved history-only removal keeps its envelope row, and its
        # assessment records that the body now lives only in Git history.
        assessments = catalog.split("## Retention Assessments", 1)[1].split("\n## ", 1)[
            0
        ]
        history_only = set(
            re.findall(
                r"^\| `completed/([0-9]{4}-[a-z0-9-]+)/` \| [^|]+ \| git-history-only \|",
                assessments,
                re.M,
            )
        )

        self.assertNotEqual(set(), directories, "the reader found no retained package")
        self.assertLessEqual(history_only, rows)
        self.assertEqual(set(), directories & history_only)
        self.assertEqual(directories, rows - history_only)
        self.assertIn("](./completed/)", catalog)

    def test_completed_current_spec_keeps_current_presentation_checks(self) -> None:
        """Completion alone does not grant a frozen-body presentation exemption."""

        text = (
            '---\ntitle: "Example"\nversion: "1.0.0"\ntype: "sdlc/spec"\n'
            'status: "completed"\nowner: Example\nupdated: "2026-09-05"\n'
            'layer: "specs"\nartifact_id: "SPEC-0999"\n---\n'
        )
        for stage, expects_quote_check in (
            ("docs/03.specs", True),
            ("docs/98.archive/completed", False),
        ):
            with self.subTest(stage=stage):
                codes = {
                    item.code
                    for item in document_contracts.validate_document(
                        self.registry,
                        path=f"{stage}/0999-example/spec.md",
                        text=text,
                    )
                }
                self.assertEqual(
                    expects_quote_check, "DOC_NONCANONICAL_SCALAR_QUOTE" in codes
                )


if __name__ == "__main__":
    unittest.main()
