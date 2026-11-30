#!/usr/bin/env python3
"""Pending same-state Archive capture reassessment regression coverage."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

from . import test_archive_contracts as archive_contracts

ROOT = archive_contracts.ROOT
sys.path.insert(0, str(ROOT / "scripts/lib"))

import archive_assessments  # noqa: E402
import document_contracts  # noqa: E402


class ArchiveReassessmentTests(unittest.TestCase):
    """Exercise one pending merge without rediscovering the legacy test class."""

    SOURCE = archive_contracts.ArchiveEnvelopeTests.SOURCE
    RETAINED = archive_contracts.ArchiveEnvelopeTests.RETAINED
    CATALOG = archive_contracts.ArchiveEnvelopeTests.CATALOG
    ENVELOPE_HEADER = archive_contracts.ArchiveEnvelopeTests.ENVELOPE_HEADER
    git = staticmethod(archive_contracts.ArchiveEnvelopeTests.git)
    row = staticmethod(archive_contracts.ArchiveEnvelopeTests.row)
    commit = archive_contracts.ArchiveEnvelopeTests.commit
    repository = archive_contracts.ArchiveEnvelopeTests.repository
    move = archive_contracts.ArchiveEnvelopeTests.move
    catalog = archive_contracts.ArchiveEnvelopeTests.catalog
    package_row = archive_contracts.ArchiveEnvelopeTests.package_row
    codes = archive_contracts.ArchiveEnvelopeTests.codes
    defective_capture_with_assessment = (
        archive_contracts.ArchiveEnvelopeTests.defective_capture_with_assessment
    )

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = document_contracts.load_registry_structure(
            archive_contracts.REGISTRY_PATH
        )
        if diagnostics or cls.registry is None:
            raise AssertionError(diagnostics)

    def pending_reassessment(
        self,
        root: Path,
        *,
        disagreeing_parent: bool = False,
        head_defect: str | None = None,
    ) -> None:
        """Stage a separate same-state decision during a two-parent merge."""

        self.defective_capture_with_assessment(root)
        self.commit(root, "admit first invalidated assessment")
        frozen = root / self.RETAINED / "spec.md"
        frozen_text = frozen.read_text(encoding="utf-8")
        if head_defect == "envelope":
            catalog = root / self.CATALOG
            catalog.write_text(
                catalog.read_text(encoding="utf-8").replace(
                    "2026-09-15", "2026-09-16", 1
                ),
                encoding="utf-8",
            )
            self.commit(root, "damage committed envelope")
        elif head_defect == "payload":
            frozen.write_text(frozen_text + "later mutation\n", encoding="utf-8")
            self.commit(root, "damage committed payload")
        elif head_defect == "sibling":
            catalog = root / self.CATALOG
            catalog.write_text(
                catalog.read_text(encoding="utf-8")
                + "| `completed/0998-other/` | superseded | retained | none | "
                "SPEC-0997-TSK-0001 | Missing successor | 2026-10-03 | none |\n",
                encoding="utf-8",
            )
            self.commit(root, "damage committed sibling assessment")
        elif head_defect == "identity":
            duplicate = root / ".agents/governance/bootstrap.md"
            duplicate.write_text(
                '---\ntitle: "Duplicate identity"\ntype: "governance/rule"\n'
                'status: "active"\nowner: "Governance Architect"\n'
                'artifact_id: "SPEC-0997-TSK-0001"\n---\n',
                encoding="utf-8",
            )
            self.commit(root, "duplicate original decision identity outside docs")
            governed = tuple(
                path.relative_to(root).as_posix() for path in root.rglob("*.md")
            )
            baseline, _ = document_contracts.validate_archive_assessments(
                self.registry, paths=governed, root=root
            )
            self.assertIn(
                "DOC_ARCHIVE_ASSESSMENT_INVALID", [item.code for item in baseline]
            )
            docs_only, _ = document_contracts.validate_archive_assessments(
                self.registry,
                paths=tuple(path for path in governed if path.startswith("docs/")),
                root=root,
            )
            self.assertEqual((), docs_only)
        self.git(root, "branch", "topic")
        task_path = "docs/03.specs/0997-decision/tasks/tsk-0002-reassess.md"
        task = root / task_path
        task.write_text(
            '---\ntitle: "Reassessment"\ntype: "sdlc/task"\n'
            'status: "in-progress"\nowner: "Archive Maintainer"\n'
            'artifact_id: "SPEC-0997-TSK-0002"\n'
            'parent_ids: ["SPEC-0997-PLAN-0001"]\n'
            "---\n\n# Reassessment\n\n"
            "## Acceptance Criteria\n\n| ID | Criterion | Acceptance |\n| --- | --- | --- |\n"
            "| AC-1 | Reassess the retained capture. | pending |\n\n"
            "## Acceptance Evidence\n\n| Acceptance | Checks |\n| --- | --- |\n"
            "| AC-1 | Capture reassessment |\n\n"
            "## Verification Evidence\n\n| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n| Capture reassessment | planned | NOT_RUN | awaiting approved reassessment |\n\n"
            "## Archive Authorization\n\n"
            "| Field | Value |\n| --- | --- |\n"
            f"| Unit | {self.RETAINED} |\n| Action | assess |\n"
            "| Before | invalidated / retained / capture-review |\n"
            "| After | invalidated / retained / capture-review |\n"
            "| Actor | Archive Maintainer |\n"
            f"| Scope | assess {self.RETAINED} |\n"
            "| Approving instruction | User approved this separate reassessment |\n"
            "| Authority | .agents/governance/approval-boundaries.md |\n",
            encoding="utf-8",
        )
        self.commit(root, "authorize separate reassessment")
        approval = self.git(root, "rev-parse", "HEAD")
        self.git(root, "checkout", "-q", "topic")
        (root / "topic.txt").write_text("independent branch\n", encoding="utf-8")
        if disagreeing_parent:
            catalog = root / self.CATALOG
            catalog.write_text(
                catalog.read_text(encoding="utf-8").replace(
                    "Capture mismatch retained for review",
                    "Different parent assessment",
                ),
                encoding="utf-8",
            )
        self.commit(root, "independent branch")
        self.git(root, "checkout", "-q", "main")
        self.git(
            root,
            "merge",
            "-q",
            "--no-ff",
            "--no-commit",
            *(("-s", "ours") if disagreeing_parent else ()),
            "topic",
        )
        reason = "Current capture mismatch remains under review"
        task.write_text(
            task.read_text(encoding="utf-8") + "\n## Archive Decisions\n\n"
            "| Unit | Action | Before | After | Authorization reference | Authority | Reason |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            f"| {self.RETAINED} | assess | invalidated / retained / capture-review | "
            "invalidated / retained / capture-review | "
            f"{approval}:{task_path} | .agents/governance/approval-boundaries.md | "
            f"{reason} |\n",
            encoding="utf-8",
        )
        catalog = root / self.CATALOG
        catalog.write_text(
            catalog.read_text(encoding="utf-8").replace(
                "SPEC-0997-TSK-0001 | Capture mismatch retained for review | "
                "2026-10-03 | capture-review |",
                f"SPEC-0997-TSK-0002 | {reason} | 2026-10-04 | capture-review |",
            ),
            encoding="utf-8",
        )
        if head_defect == "envelope":
            catalog.write_text(
                catalog.read_text(encoding="utf-8").replace(
                    "2026-09-16", "2026-09-15", 1
                ),
                encoding="utf-8",
            )
        elif head_defect == "payload":
            frozen.write_text(frozen_text, encoding="utf-8")
            self.git(root, "add", "--", f"{self.RETAINED}/spec.md")
        elif head_defect == "sibling":
            catalog.write_text(
                catalog.read_text(encoding="utf-8").replace(
                    "| `completed/0998-other/` | superseded | retained | none | "
                    "SPEC-0997-TSK-0001 | Missing successor | 2026-10-03 | none |\n",
                    "",
                ),
                encoding="utf-8",
            )
        elif head_defect == "identity":
            duplicate.unlink()
            self.git(root, "add", "-u", "--", ".agents/governance/bootstrap.md")
        self.git(root, "add", "--", self.CATALOG, task_path)

    def test_pending_merge_reassessment_keeps_capture_quarantined(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.pending_reassessment(root)
            self.assertEqual(
                1, len((root / ".git/MERGE_HEAD").read_text().splitlines())
            )
            self.assertEqual([], self.codes(root))
            self.commit(root, "record separate reassessment merge")
            self.assertEqual([], self.codes(root))

    def test_committed_reassessment_rejects_two_independent_origins(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.pending_reassessment(root)
            self.commit(root, "record reassessment on main")
            catalog = (root / self.CATALOG).read_text(encoding="utf-8")
            task_path = "docs/03.specs/0997-decision/tasks/tsk-0002-reassess.md"
            task = (root / task_path).read_text(encoding="utf-8")
            self.git(root, "checkout", "-q", "topic")
            (root / self.CATALOG).write_text(catalog, encoding="utf-8")
            alternate_task = root / task_path
            alternate_task.parent.mkdir(parents=True, exist_ok=True)
            alternate_task.write_text(task, encoding="utf-8")
            self.commit(root, "independent reassessment origin")
            self.git(root, "checkout", "-q", "main")
            self.git(root, "merge", "-q", "--no-ff", "--no-commit", "topic")
            self.commit(root, "merge independent origins")
            self.assertEqual(
                ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                self.codes(root),
            )

    def test_pending_reassessment_rejects_missing_approval_or_changed_hold(
        self,
    ) -> None:
        for defect in ("missing approval", "changed hold"):
            with (
                self.subTest(defect=defect),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self.pending_reassessment(root)
                if defect == "missing approval":
                    task = (
                        root / "docs/03.specs/0997-decision/tasks/tsk-0002-reassess.md"
                    )
                    task.write_text(
                        re.sub(
                            r"[0-9a-f]{40}(?=:docs/03.specs/0997-decision/tasks/tsk-0002-reassess.md)",
                            "0" * 40,
                            task.read_text(encoding="utf-8"),
                        ),
                        encoding="utf-8",
                    )
                    self.git(root, "add", "--", str(task.relative_to(root)))
                else:
                    catalog = root / self.CATALOG
                    catalog.write_text(
                        catalog.read_text(encoding="utf-8").replace(
                            "2026-10-04 | capture-review |",
                            "2026-10-04 | legal-hold |",
                        ),
                        encoding="utf-8",
                    )
                    self.git(root, "add", "--", self.CATALOG)
                self.assertEqual(
                    ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                    self.codes(root),
                )

    def test_pending_reassessment_rejects_merge_parent_or_head_loss(self) -> None:
        for defect in (
            "disagreeing parent",
            "missing merge head",
            "multiple merge heads",
            "unavailable head",
        ):
            with (
                self.subTest(defect=defect),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self.pending_reassessment(
                    root, disagreeing_parent=defect == "disagreeing parent"
                )
                merge_head = root / ".git/MERGE_HEAD"
                if defect == "missing merge head":
                    merge_head.unlink()
                elif defect == "multiple merge heads":
                    merge_head.write_text(
                        merge_head.read_text(encoding="ascii") * 2, encoding="ascii"
                    )
                if defect == "unavailable head":
                    original = archive_assessments._catalog_row_at

                    def unavailable(path, revision, retained):
                        return (
                            archive_assessments._UNAVAILABLE
                            if revision == "HEAD"
                            else original(path, revision, retained)
                        )

                    with mock.patch.object(
                        archive_assessments, "_catalog_row_at", side_effect=unavailable
                    ):
                        codes = self.codes(root)
                else:
                    codes = self.codes(root)
                self.assertEqual(
                    ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                    codes,
                )

    def test_pending_reassessment_rejects_index_and_worktree_drift(self) -> None:
        task_path = "docs/03.specs/0997-decision/tasks/tsk-0002-reassess.md"
        targets = (self.CATALOG, task_path, "docs/99.templates/registry.json")
        for target in targets:
            for location in ("worktree", "index"):
                with (
                    self.subTest(target=target, location=location),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    root = Path(directory)
                    self.pending_reassessment(root)
                    path = root / target
                    original = path.read_text(encoding="utf-8")
                    path.write_text(original + "\n", encoding="utf-8")
                    if location == "index":
                        self.git(root, "add", "--", target)
                        path.write_text(original, encoding="utf-8")
                    self.assertEqual(
                        [
                            "DOC_ARCHIVE_ENVELOPE_SOURCE",
                            "DOC_ARCHIVE_MOVE_NOT_IDENTICAL",
                        ],
                        self.codes(root),
                    )

    def test_pending_reassessment_rejects_payload_and_envelope_mutation(self) -> None:
        for target in (f"{self.RETAINED}/spec.md", self.CATALOG):
            with (
                self.subTest(target=target),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self.pending_reassessment(root)
                path = root / target
                original = path.read_text(encoding="utf-8")
                if target == self.CATALOG:
                    changed = original.replace("2026-09-15", "2026-09-16", 1)
                else:
                    changed = original + "changed after freeze\n"
                path.write_text(changed, encoding="utf-8")
                self.git(root, "add", "--", target)
                path.write_text(original, encoding="utf-8")
                self.assertEqual(
                    ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                    self.codes(root),
                )

    def test_pending_reassessment_rejects_defective_immutable_head(self) -> None:
        for defect in ("envelope", "payload", "sibling", "identity"):
            with (
                self.subTest(defect=defect),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self.pending_reassessment(root, head_defect=defect)
                self.assertEqual(
                    ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                    self.codes(root),
                )

    def test_pending_reassessment_rejects_loaded_registry_drift(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.pending_reassessment(root)
            loaded_drift = replace(
                self.registry, policy_authority="different authority"
            )
            self.assertEqual(
                ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                self.codes(root, loaded_drift),
            )

    def test_pending_reassessment_allows_staged_catalog_prose_edit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.pending_reassessment(root)
            catalog = root / self.CATALOG
            catalog.write_text(
                catalog.read_text(encoding="utf-8").replace(
                    "# Central Archive Index",
                    "# Central Archive Index\n\nCurrent guidance",
                ),
                encoding="utf-8",
            )
            self.git(root, "add", "--", self.CATALOG)
            self.assertEqual([], self.codes(root))

    def test_pending_reassessment_preserves_source_git_state_with_inherited_env(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.pending_reassessment(root)
            git_dir = root / ".git"
            tracked = (git_dir / "HEAD", git_dir / "refs/heads/main", git_dir / "index")
            before = tuple(path.read_bytes() for path in tracked)
            inherited = {
                "GIT_DIR": str(git_dir),
                "GIT_COMMON_DIR": str(git_dir),
                "GIT_WORK_TREE": str(root),
                "GIT_INDEX_FILE": str(git_dir / "index"),
            }
            original_env = {name: os.environ.get(name) for name in inherited}
            with mock.patch.dict(os.environ, inherited):
                self.assertEqual([], self.codes(root))
                self.assertEqual(
                    inherited, {name: os.environ[name] for name in inherited}
                )
            self.assertEqual(before, tuple(path.read_bytes() for path in tracked))
            self.assertEqual(
                original_env, {name: os.environ.get(name) for name in inherited}
            )

            other = Path(directory) / "other"
            other.mkdir()
            self.git(other, "init", "-q", "-b", "main")
            (other / "README.md").write_text("other history\n", encoding="utf-8")
            self.commit(other, "other history")
            mismatched = {
                **inherited,
                "GIT_DIR": str(other / ".git"),
                "GIT_COMMON_DIR": str(other / ".git"),
            }
            with mock.patch.dict(os.environ, mismatched):
                self.assertEqual(
                    ["DOC_ARCHIVE_ENVELOPE_SOURCE", "DOC_ARCHIVE_MOVE_NOT_IDENTICAL"],
                    self.codes(root),
                )
            self.assertEqual(before, tuple(path.read_bytes() for path in tracked))
            self.assertEqual(
                original_env, {name: os.environ.get(name) for name in inherited}
            )
