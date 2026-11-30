#!/usr/bin/env python3
"""Removed Archive units and the catalog's Retention Assessments section."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/lib"))

import document_contracts  # noqa: E402
import archive_history  # noqa: E402
import archive_assessments  # noqa: E402
import archive_envelopes  # noqa: E402
from tests.template_contract.support.legacy_registry import generation_four_registry


REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"


class ArchiveFixture(unittest.TestCase):
    """A synthetic repository holding one retained package."""

    PACKAGE = "docs/98.archive/completed/0999-evidence"
    OTHER = "docs/98.archive/completed/0998-other"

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

    def repository(self, root: Path) -> None:
        self.git(root, "init", "-q", "-b", "main")
        (root / "README.md").write_text("fixture\n", encoding="utf-8")
        registry = root / "docs/99.templates/registry.json"
        registry.parent.mkdir(parents=True)
        historical_registry = subprocess.run(
            [
                "git",
                "show",
                "4abb00d6ee96c84f0e1e0d6e7b3452fa646ba320:docs/99.templates/registry.json",
            ],
            cwd=ROOT,
            check=True,
            text=True,
            capture_output=True,
        ).stdout
        registry.write_text(historical_registry, encoding="utf-8")
        self.commit(root, "baseline")

    def retain(self, root: Path, package: str | None = None) -> None:
        for name in ("spec.md", "plan.md"):
            member = root / (package or self.PACKAGE) / name
            member.parent.mkdir(parents=True, exist_ok=True)
            member.write_text(f"{name} frozen\n", encoding="utf-8")

    def remove(self, root: Path, package: str | None = None) -> None:
        self.git(root, "rm", "-rq", package or self.PACKAGE)

    def paths(self, root: Path) -> tuple[str, ...]:
        archive = root / "docs/98.archive"
        if not archive.exists():
            return ()
        return tuple(
            sorted(
                path.relative_to(root).as_posix()
                for path in archive.rglob("*.md")
                if path.is_file()
            )
        )

    def history_codes(self, root: Path) -> list[tuple[str, str]]:
        findings = document_contracts.validate_frozen_archive_history(
            self.registry, paths=self.paths(root), root=root
        )
        return sorted((item.code, item.path) for item in findings)


class ArchiveUnitRemovalTests(ArchiveFixture):
    """A retained unit that leaves the tree without a decision is reported."""

    INCIDENT = "docs/98.archive/resolved/05.operations/incidents/2026/inc-0999-outage"

    def test_incident_and_postmortem_disappear_as_one_unit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            for name in ("incident.md", "postmortem.md"):
                member = root / self.INCIDENT / name
                member.parent.mkdir(parents=True, exist_ok=True)
                member.write_text(f"{name} frozen\n", encoding="utf-8")
            self.commit(root, "retain incident bundle")

            self.git(root, "rm", "-q", f"{self.INCIDENT}/postmortem.md")
            self.assertEqual(
                [("DOC_FROZEN_BODY_MUTATED", f"{self.INCIDENT}/postmortem.md")],
                self.history_codes(root),
            )

            self.git(root, "rm", "-q", f"{self.INCIDENT}/incident.md")
            self.assertEqual(
                [("DOC_ARCHIVE_UNIT_REMOVED", self.INCIDENT)],
                self.history_codes(root),
            )

    def test_committed_removal_of_a_legacy_unit_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            self.remove(root)
            self.commit(root, "remove without a decision")

            self.assertEqual(
                [("DOC_ARCHIVE_UNIT_REMOVED", self.PACKAGE)], self.history_codes(root)
            )

    def test_uncommitted_removal_is_one_unit_finding(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            self.remove(root)

            self.assertEqual(
                [("DOC_ARCHIVE_UNIT_REMOVED", self.PACKAGE)], self.history_codes(root)
            )

    def test_partial_removal_stays_a_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            self.git(root, "rm", "-q", f"{self.PACKAGE}/plan.md")
            self.commit(root, "remove one member")

            self.assertEqual(
                [("DOC_FROZEN_BODY_MUTATED", f"{self.PACKAGE}/plan.md")],
                self.history_codes(root),
            )

    def test_recreated_unit_with_different_bytes_is_a_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            self.remove(root)
            self.commit(root, "remove")
            self.retain(root)
            (root / self.PACKAGE / "spec.md").write_text(
                "rewritten\n", encoding="utf-8"
            )
            self.commit(root, "recreate")

            self.assertEqual(
                [("DOC_FROZEN_BODY_MUTATED", f"{self.PACKAGE}/spec.md")],
                self.history_codes(root),
            )

    def test_unit_introduced_by_a_merge_is_tracked(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.git(root, "checkout", "-q", "-b", "topic")
            self.retain(root)
            self.commit(root, "retain on topic")
            self.git(root, "checkout", "-q", "main")
            (root / "main.txt").write_text("main\n", encoding="utf-8")
            self.commit(root, "main work")
            self.git(
                root,
                "-c",
                "user.name=Archive Contract",
                "-c",
                "user.email=archive@example.invalid",
                "merge",
                "-q",
                "--no-ff",
                "-m",
                "merge topic",
                "topic",
            )
            self.git(root, "branch", "-D", "topic")
            self.remove(root)
            self.commit(root, "remove after merge")

            self.assertEqual(
                [("DOC_ARCHIVE_UNIT_REMOVED", self.PACKAGE)], self.history_codes(root)
            )

    def test_removal_hidden_by_a_similar_addition_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            self.remove(root)
            self.retain(root, self.OTHER)
            self.commit(root, "remove one unit and add a near-identical one")
            self.remove(root, self.OTHER)
            self.commit(root, "remove the second unit")

            self.assertEqual(
                [
                    ("DOC_ARCHIVE_UNIT_REMOVED", self.OTHER),
                    ("DOC_ARCHIVE_UNIT_REMOVED", self.PACKAGE),
                ],
                self.history_codes(root),
            )

    def test_shallow_clone_with_a_retained_unit_is_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            clone = Path(directory) / "clone"
            source.mkdir()
            self.repository(source)
            self.retain(source)
            self.retain(source, self.OTHER)
            self.commit(source, "retain two")
            self.remove(source)
            self.commit(source, "remove one")
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", source.as_uri(), str(clone)],
                check=True,
                text=True,
                capture_output=True,
            )

            codes = [code for code, _path in self.history_codes(clone)]

        self.assertEqual(["DOC_FROZEN_HISTORY_UNAVAILABLE"], codes)


class ArchiveIndexTests(ArchiveFixture):
    """Staged changes cannot hide behind an unchanged checkout."""

    def test_custom_filter_is_not_executed_during_frozen_validation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            marker = root / "filter-ran"
            (root / ".gitattributes").write_text(
                "docs/98.archive/**/*.md filter=archive-probe\n", encoding="utf-8"
            )
            self.git(
                root,
                "config",
                "filter.archive-probe.clean",
                f"touch {marker}; cat",
            )
            self.git(
                root,
                "config",
                "filter.archive-probe.smudge",
                f"touch {marker}; cat",
            )

            self.assertEqual(
                [
                    ("DOC_FROZEN_HISTORY_UNAVAILABLE", f"{self.PACKAGE}/plan.md"),
                    ("DOC_FROZEN_HISTORY_UNAVAILABLE", f"{self.PACKAGE}/spec.md"),
                ],
                self.history_codes(root),
            )
            self.assertFalse(
                marker.exists(), "validation executed a Git content filter"
            )

    def test_declared_crlf_checkout_preserves_canonical_frozen_blob(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            (root / ".gitattributes").write_text(
                "*.md text eol=crlf\n", encoding="utf-8"
            )
            self.retain(root)
            self.commit(root, "retain under checkout conversion")
            member = f"{self.PACKAGE}/plan.md"
            canonical = self.git(root, "rev-parse", f"HEAD:{member}")
            (root / member).write_bytes(b"plan.md frozen\r\n")

            self.assertEqual(canonical, self.git(root, "rev-parse", f":{member}"))
            self.assertEqual([], self.history_codes(root))

    def test_index_only_member_removal_is_a_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            member = f"{self.PACKAGE}/plan.md"
            self.git(root, "rm", "--cached", "-q", member)

            self.assertEqual("plan.md frozen\n", (root / member).read_text())
            self.assertEqual(
                [("DOC_FROZEN_BODY_MUTATED", member)], self.history_codes(root)
            )

    def test_index_only_whole_unit_removal_requires_admission(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            self.git(root, "rm", "--cached", "-rq", self.PACKAGE)

            self.assertEqual(
                "plan.md frozen\n", (root / self.PACKAGE / "plan.md").read_text()
            )
            self.assertEqual(
                [("DOC_ARCHIVE_UNIT_REMOVED", self.PACKAGE)], self.history_codes(root)
            )

    def test_index_only_content_change_is_a_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            member = f"{self.PACKAGE}/plan.md"
            blob = subprocess.run(
                ["git", "hash-object", "-w", "--stdin"],
                cwd=root,
                input="changed in index\n",
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip()
            self.git(root, "update-index", "--cacheinfo", "100644", blob, member)

            self.assertEqual("plan.md frozen\n", (root / member).read_text())
            self.assertEqual(
                [("DOC_FROZEN_BODY_MUTATED", member)], self.history_codes(root)
            )

    def test_index_only_mode_change_is_a_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            member = f"{self.PACKAGE}/plan.md"
            blob = self.git(root, "rev-parse", f"HEAD:{member}")
            self.git(root, "update-index", "--cacheinfo", "100755", blob, member)

            self.assertEqual("plan.md frozen\n", (root / member).read_text())
            self.assertEqual(
                [("DOC_FROZEN_BODY_MUTATED", member)], self.history_codes(root)
            )

    def test_index_only_member_addition_is_a_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            member = f"{self.PACKAGE}/extra.md"
            blob = self.git(root, "rev-parse", f"HEAD:{self.PACKAGE}/plan.md")
            self.git(
                root, "update-index", "--add", "--cacheinfo", "100644", blob, member
            )

            self.assertFalse((root / member).exists())
            self.assertEqual(
                [("DOC_FROZEN_BODY_MUTATED", member)], self.history_codes(root)
            )

    def test_unmerged_index_member_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            member = f"{self.PACKAGE}/plan.md"
            blob = self.git(root, "rev-parse", f"HEAD:{member}")
            self.git(root, "rm", "--cached", "-q", member)
            subprocess.run(
                ["git", "update-index", "--index-info"],
                cwd=root,
                input=f"100644 {blob} 1\t{member}\n100644 {blob} 2\t{member}\n",
                text=True,
                capture_output=True,
                check=True,
            )

            self.assertEqual("plan.md frozen\n", (root / member).read_text())
            self.assertEqual(
                [("DOC_FROZEN_BODY_MUTATED", member)], self.history_codes(root)
            )

    def test_export_checkout_uses_its_own_frozen_body(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            history_root = Path(directory)
            self.repository(history_root)
            self.retain(history_root)
            self.commit(history_root, "retain")
            export = history_root / "export"
            self.retain(export)
            self.git(history_root, "rm", "--cached", "-rq", self.PACKAGE)

            self.assertEqual([], self.history_codes(export))

    def test_unreadable_index_is_reported_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.commit(root, "retain")
            read = archive_history._git_read

            def index_unavailable(path: Path, *arguments: str):
                if arguments[:2] == ("ls-files", "--stage"):
                    return None
                return read(path, *arguments)

            with mock.patch.object(
                archive_history, "_git_read", side_effect=index_unavailable
            ):
                self.assertEqual(
                    [("DOC_FROZEN_HISTORY_UNAVAILABLE", self.PACKAGE)],
                    self.history_codes(root),
                )


class ArchiveAssessmentTests(ArchiveFixture):
    """Later judgements live in one catalog section and bind removal to a decision."""

    SOURCE = "docs/03.specs/0999-evidence"
    CATALOG = "docs/98.archive/README.md"
    DECISION = "docs/03.specs/0997-decision/tasks/tsk-0001-removal.md"
    HEADER = (
        "| Retained path | Assessment | Availability | Current owner or replacement "
        "| Decision | Reason | Assessed | Hold |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
    )
    ENVELOPE_HEADER = (
        "| Retained path | Original path | Source object | Archived | "
        "Disposition | Replacement or current owner |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
    )

    def batch_authorization(self, root: Path, *, alter: str = "") -> None:
        """Replace the pre-action receipt with two independently scoped records."""

        task = root / self.DECISION
        source = task.read_text(encoding="utf-8")
        start = source.index("## Archive Authorization")
        end = source.index("## Acceptance Criteria")

        def record(unit: str) -> str:
            return (
                f"### {unit}\n\n| Field | Value |\n| --- | --- |\n"
                f"| Unit | {unit} |\n| Action | remove-body |\n"
                "| Before | unreviewed / retained / none |\n"
                "| After | withdrawn / git-history-only / none |\n"
                "| Actor | Archive Maintainer |\n"
                f"| Scope | remove-body {unit} |\n"
                "| Approving instruction | User approved this exact isolated action |\n"
                "| Authority | .agents/governance/approval-boundaries.md |\n"
            )

        selected = record(self.PACKAGE)
        other = record(self.OTHER)
        if alter == "duplicate-unit":
            other = record(self.PACKAGE)
        elif alter == "duplicate-key":
            other += "| Actor | Duplicate Maintainer |\n"
        elif alter == "incomplete":
            other = other.replace("| Actor | Archive Maintainer |\n", "")
        elif alter == "heading-mismatch":
            other = other.replace(
                f"| Unit | {self.OTHER} |", f"| Unit | {self.PACKAGE} |"
            )
        elif alter == "unexpected-row":
            other += "| Unknown | unexpected |\n"
        elif alter == "mixed":
            selected = "| Actor | Archive Maintainer |\n" + selected
        elif alter == "cross-unit-scope":
            other = other.replace(
                f"| Scope | remove-body {self.OTHER} |",
                f"| Scope | remove-body {self.PACKAGE} |",
            )
        elif alter == "leaking-scope":
            other = other.replace(
                f"| Scope | remove-body {self.OTHER} |",
                f"| Scope | remove-body {self.OTHER} {self.PACKAGE} |",
            )
        elif alter == "malformed-heading":
            other = other.replace(f"### {self.OTHER}", f"#### {self.OTHER}")
        batch = "## Archive Authorization\n\n" + selected + "\n" + other + "\n"
        task.write_text(source[:start] + batch + source[end:], encoding="utf-8")

    def paths(self, root: Path) -> tuple[str, ...]:
        return tuple(
            sorted(
                path.relative_to(root).as_posix()
                for path in (root / "docs").rglob("*.md")
                if path.is_file()
            )
        )

    def decision(self, root: Path) -> None:
        path = root / self.DECISION
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            '---\ntitle: "Removal"\nartifact_id: "SPEC-0997-TSK-0001"\n'
            'spec_id: "SPEC-0997"\n---\n\n# Removal\n',
            encoding="utf-8",
        )

    @staticmethod
    def row(
        *,
        retained: str = "completed/0999-evidence/",
        assessment: str = "withdrawn",
        availability: str = "git-history-only",
        owner: str = "none",
        decision: str = "SPEC-0997-TSK-0001",
        reason: str = "No consumer or retention need remains",
        assessed: str = "2026-09-17",
        hold: str = "none",
    ) -> str:
        return (
            f"| `{retained}` | {assessment} | {availability} | {owner} | "
            f"{decision} | {reason} | {assessed} | {hold} |\n"
        )

    def catalog(self, root: Path, *rows: str, envelope: str = "") -> None:
        path = root / self.CATALOG
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "# Archive\n\n## Retention Envelopes\n\n"
            + self.ENVELOPE_HEADER
            + envelope
            + "\n## Retention Assessments\n\n"
            + self.HEADER
            + "".join(rows)
            + "\n## Related Documents\n\n- none\n",
            encoding="utf-8",
        )

    def legacy(self, root: Path) -> None:
        """Retain a legacy package, then commit the catalog and a decision."""

        self.repository(root)
        self.retain(root)
        self.commit(root, "retain before the envelope section")
        self.decision(root)
        self.catalog(root)
        self.commit(root, "catalog and decision")

    def scoped_removal(
        self,
        root: Path,
        *,
        approved_unit: str | None = None,
        approved_action: str = "remove-body",
        approved_before: str = "unreviewed / retained / none",
        approved_after: str = "withdrawn / git-history-only / none",
        current_unit: str | None = None,
        current_action: str = "remove-body",
        current_before: str = "unreviewed / retained / none",
        current_after: str = "withdrawn / git-history-only / none",
        approval_path: str | None = None,
        prior_row: str | None = None,
        final_row: str | None = None,
        remove_body: bool = True,
        approved_plan_parent: str = "SPEC-0997",
        approved_plan_present: bool = True,
        approval_generation: str = "6.0.0",
    ) -> None:
        """Seed a prospective approval commit and a pending whole-unit removal."""

        unit = self.PACKAGE
        self.repository(root)
        registry = root / "docs/99.templates/registry.json"
        registry.write_text(generation_four_registry(ROOT), encoding="utf-8")
        self.commit(root, "adopt generation four Archive controls")
        if approval_generation == "6.0.0":
            registry.write_text(
                REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8"
            )
            self.commit(root, "adopt generation six authority")
        else:
            self.assertEqual("4.0.0", approval_generation)
        self.retain(root)
        self.commit(root, "retain before the envelope section")
        self.catalog(root, *((prior_row,) if prior_row is not None else ()))
        self.commit(root, "create catalog before action")
        authority = root / ".agents/governance/approval-boundaries.md"
        authority.parent.mkdir(parents=True)
        authority.write_text(
            '---\ntitle: "Approval Boundaries"\ntype: "governance/control"\n'
            'status: "active"\nowner: "Governance Architect"\n---\n\n'
            "# Approval Boundaries\n",
            encoding="utf-8",
        )
        historical_path = approval_path or self.DECISION
        task = root / historical_path
        task.parent.mkdir(parents=True, exist_ok=True)
        parent_package = task.parent.parent
        (parent_package / "spec.md").write_text(
            '---\ntype: "sdlc/spec"\nstatus: "approved"\nartifact_id: "SPEC-0997"\n---\n',
            encoding="utf-8",
        )
        if approved_plan_present:
            (parent_package / "plan.md").write_text(
                '---\ntype: "sdlc/plan"\nstatus: "approved"\n'
                'artifact_id: "SPEC-0997-PLAN-0001"\n'
                f'parent_ids: ["{approved_plan_parent}"]\n---\n',
                encoding="utf-8",
            )
        task.write_text(
            '---\ntitle: "Removal"\ntype: "sdlc/task"\nstatus: "in-progress"\n'
            'owner: "Archive Maintainer"\nartifact_id: "SPEC-0997-TSK-0001"\n'
            'parent_ids: ["SPEC-0997-PLAN-0001"]\n---\n\n'
            "# Removal\n\n## Archive Authorization\n\n"
            "| Field | Value |\n| --- | --- |\n"
            f"| Unit | {approved_unit or unit} |\n"
            f"| Action | {approved_action} |\n"
            f"| Before | {approved_before} |\n"
            f"| After | {approved_after} |\n"
            "| Actor | Archive Maintainer |\n"
            f"| Scope | {approved_action} {approved_unit or unit} |\n"
            "| Approving instruction | User approved this exact isolated action |\n"
            "| Authority | .agents/governance/approval-boundaries.md |\n"
            "\n## Acceptance Criteria\n\n| ID | Criterion | Acceptance |\n"
            "| --- | --- | --- |\n| AC-1 | Scoped removal remains authorized. | pending |\n"
            "\n## Acceptance Evidence\n\n| Acceptance | Checks |\n| --- | --- |\n"
            "| AC-1 | Approval scope |\n"
            "\n## Verification Evidence\n\n| Check | Command or review | Result | Evidence |\n"
            "| --- | --- | --- | --- |\n| Approval scope | Scoped authorization receipt | NOT_RUN | pending |\n",
            encoding="utf-8",
        )
        self.commit(root, "record scoped approval before action")
        approval = self.git(root, "rev-parse", "HEAD")
        if approval_generation == "4.0.0":
            registry.write_text(
                REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8"
            )
            self.commit(root, "adopt generation six after scoped approval")
        if approval_path is not None:
            current_task = root / self.DECISION
            current_task.parent.mkdir(parents=True, exist_ok=True)
            task.rename(current_task)
            task = current_task
        task.write_text(
            task.read_text(encoding="utf-8") + "\n## Archive Decisions\n\n"
            "| Unit | Action | Before | After | Authorization reference | Authority | Reason |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            f"| {current_unit or unit} | {current_action} | {current_before} | "
            f"{current_after} | {approval}:{historical_path} | "
            ".agents/governance/approval-boundaries.md | "
            "No current consumer or retention need remains |\n",
            encoding="utf-8",
        )
        if remove_body:
            self.remove(root)
        self.catalog(root, final_row or self.row())

    def codes(self, root: Path) -> list[str]:
        paths = self.paths(root)
        assessed, admitted = document_contracts.validate_archive_assessments(
            self.registry, paths=paths, root=root
        )
        history = document_contracts.validate_frozen_archive_history(
            self.registry, paths=paths, root=root, admitted_removals=admitted
        )
        envelopes = document_contracts.validate_archive_envelopes(
            self.registry, paths=paths, root=root, admitted_removals=admitted
        )
        return sorted(item.code for item in (*assessed, *history, *envelopes))

    def test_admitted_removal_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.remove(root)
            self.catalog(root, self.row())
            self.commit(root, "remove under a decision")

            self.assertEqual([], self.codes(root))

    def test_admitted_removal_keeps_its_envelope_row_verified(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            for name in ("spec.md", "plan.md"):
                member = root / self.SOURCE / name
                member.parent.mkdir(parents=True, exist_ok=True)
                member.write_text(f"{name} frozen\n", encoding="utf-8")
            self.decision(root)
            self.catalog(root)
            self.commit(root, "finished package and catalog")
            tree = self.git(root, "rev-parse", f"HEAD:{self.SOURCE}")
            (root / self.PACKAGE).parent.mkdir(parents=True, exist_ok=True)
            (root / self.SOURCE).rename(root / self.PACKAGE)
            envelope = (
                f"| `completed/0999-evidence/` | `{self.SOURCE}/` | Git tree `{tree}` | "
                "2026-09-17 | completed | none |\n"
            )
            self.catalog(root, envelope=envelope)
            self.commit(root, "dispose")
            self.remove(root)
            self.catalog(root, self.row(), envelope=envelope)
            self.commit(root, "legacy removal before Archive controls")
            admitted = self.codes(root)
            self.catalog(root, envelope=envelope)
            refused = self.codes(root)
            wrong = envelope.replace(tree, "0" * 40)
            self.catalog(root, self.row(), envelope=wrong)
            stale = self.codes(root)

        self.assertEqual([], admitted)
        self.assertEqual(
            [
                "DOC_ARCHIVE_ASSESSMENT_INVALID",
                "DOC_ARCHIVE_ENVELOPE_ORPHAN",
                "DOC_ARCHIVE_UNIT_REMOVED",
            ],
            refused,
        )
        self.assertIn("DOC_ARCHIVE_ENVELOPE_SOURCE", stale)

    def test_a_hold_blocks_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.remove(root)
            self.catalog(root, self.row(hold="AUD-0009"))

            self.assertEqual(
                ["DOC_ARCHIVE_REMOVAL_BLOCKED", "DOC_ARCHIVE_UNIT_REMOVED"],
                self.codes(root),
            )

    def test_a_remaining_payload_blocks_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.catalog(root, self.row())

            self.assertEqual(["DOC_ARCHIVE_REMOVAL_BLOCKED"], self.codes(root))

    def test_an_unresolved_decision_blocks_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.remove(root)
            self.catalog(root, self.row(decision="SPEC-0996-TSK-0001"))

            self.assertEqual(
                ["DOC_ARCHIVE_REMOVAL_BLOCKED", "DOC_ARCHIVE_UNIT_REMOVED"],
                self.codes(root),
            )

    def test_partial_removal_under_a_row_is_a_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.git(root, "rm", "-q", f"{self.PACKAGE}/plan.md")
            self.catalog(root, self.row())

            self.assertEqual(
                ["DOC_ARCHIVE_REMOVAL_BLOCKED", "DOC_FROZEN_BODY_MUTATED"],
                self.codes(root),
            )

    def test_purged_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.remove(root)
            self.catalog(root, self.row(availability="purged"))

            self.assertEqual(
                ["DOC_ARCHIVE_REMOVAL_BLOCKED", "DOC_ARCHIVE_UNIT_REMOVED"],
                self.codes(root),
            )

    def test_later_judgements_on_a_present_unit_leave_its_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.retain(root, self.OTHER)
            self.commit(root, "retain two before the envelope section")
            self.decision(root)
            self.catalog(root)
            self.commit(root, "catalog and decision")
            successor = root / "docs/03.specs/0997-decision/spec.md"
            successor.write_text(
                '---\nartifact_id: "SPEC-0997"\n---\n\n# Successor\n',
                encoding="utf-8",
            )
            before = self.git(root, "rev-parse", f"HEAD:{self.PACKAGE}")
            self.catalog(
                root,
                self.row(
                    assessment="superseded",
                    availability="retained",
                    owner="SPEC-0997",
                ),
                self.row(
                    retained="completed/0998-other/",
                    assessment="invalidated",
                    availability="retained",
                ),
            )
            self.commit(root, "judge two units")
            codes = self.codes(root)
            after = self.git(root, "rev-parse", f"HEAD:{self.PACKAGE}")

        self.assertEqual([], codes)
        self.assertEqual(before, after)

    def test_invalid_rows_are_reported(self) -> None:
        cases = {
            "duplicate": (self.row(availability="retained"),) * 2,
            "orphan": (
                self.row(retained="completed/0990-absent/", availability="retained"),
            ),
            "unreviewed": (self.row(assessment="unreviewed", availability="retained"),),
            "unknown assessment": (
                self.row(assessment="obsolete", availability="retained"),
            ),
            "unknown availability": (self.row(availability="archived"),),
            "blank reason": (self.row(reason=" ", availability="retained"),),
            "bad date": (self.row(assessed="2026-13-01", availability="retained"),),
            "ownerless superseded": (
                self.row(assessment="superseded", availability="retained"),
            ),
            "unresolved decision": (
                self.row(decision="ADR-0999", availability="retained"),
            ),
            "malformed": ("| completed/0999-evidence/ | usable |\n",),
        }
        for name, rows in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.legacy(root)
                self.catalog(root, *rows)

                codes = self.codes(root)

                self.assertIn("DOC_ARCHIVE_ASSESSMENT_INVALID", codes)
                self.assertTrue(set(codes) <= {"DOC_ARCHIVE_ASSESSMENT_INVALID"}, codes)

    def test_single_file_root_removal_is_admitted(self) -> None:
        decision = (
            "docs/98.archive/superseded/02.architecture/decisions/0999-evidence.md"
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            (root / decision).parent.mkdir(parents=True)
            (root / decision).write_text("frozen decision\n", encoding="utf-8")
            self.commit(root, "retain a file root")
            self.decision(root)
            self.catalog(root)
            self.commit(root, "catalog and decision")
            self.git(root, "rm", "-q", decision)
            self.catalog(
                root,
                self.row(
                    retained="superseded/02.architecture/decisions/0999-evidence.md"
                ),
            )
            self.commit(root, "legacy single file removal before Archive controls")

            self.assertEqual([], self.codes(root))

    def test_row_path_without_a_trailing_slash_names_the_same_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.remove(root)
            self.catalog(root, self.row(retained="completed/0999-evidence"))
            self.commit(root, "legacy normalized removal before Archive controls")

            self.assertEqual([], self.codes(root))

    def test_two_admitted_removals_in_one_change(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.repository(root)
            self.retain(root)
            self.retain(root, self.OTHER)
            self.commit(root, "retain two")
            self.decision(root)
            self.catalog(root)
            self.commit(root, "catalog and decision")
            self.remove(root)
            self.remove(root, self.OTHER)
            self.catalog(root, self.row(), self.row(retained="completed/0998-other/"))
            self.commit(root, "remove both")

            self.assertEqual([], self.codes(root))

    def test_a_decision_naming_two_documents_blocks_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            twin = root / "docs/03.specs/0997-decision/tasks/tsk-0001-twin.md"
            twin.write_text(
                (root / self.DECISION).read_text(encoding="utf-8"), encoding="utf-8"
            )
            self.remove(root)
            self.catalog(root, self.row())

            self.assertEqual(
                ["DOC_ARCHIVE_REMOVAL_BLOCKED", "DOC_ARCHIVE_UNIT_REMOVED"],
                self.codes(root),
            )

    def test_an_unreadable_first_retained_snapshot_blocks_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.remove(root)
            self.catalog(root, self.row())
            with mock.patch.object(
                archive_assessments, "_retained_tree_entries", return_value=None
            ):
                codes = self.codes(root)

        self.assertEqual(
            ["DOC_ARCHIVE_REMOVAL_BLOCKED", "DOC_ARCHIVE_UNIT_REMOVED"], codes
        )

    def test_empty_exports_need_no_owned_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            self.legacy(source)
            for root in (Path(directory) / "standalone", source / "preview"):
                with self.subTest(root=root.name):
                    self.catalog(root)
                    self.assertEqual(
                        ((), frozenset()),
                        document_contracts.validate_archive_assessments(
                            self.registry, paths=self.paths(root), root=root
                        ),
                    )

    def test_empty_owned_tree_still_requires_available_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.remove(root)
            self.catalog(root)
            with mock.patch.object(
                archive_assessments, "_archive_git_context", return_value=None
            ):
                findings, admitted = document_contracts.validate_archive_assessments(
                    self.registry, paths=self.paths(root), root=root
                )
            self.assertEqual(
                ["DOC_FROZEN_HISTORY_UNAVAILABLE"], [item.code for item in findings]
            )
            self.assertEqual(frozenset(), admitted)

    def test_rows_without_owned_complete_history_are_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            clone = Path(directory) / "clone"
            source.mkdir()
            self.legacy(source)
            self.catalog(source, self.row(availability="retained"))
            self.commit(source, "judge")
            (source / "after.txt").write_text("after\n", encoding="utf-8")
            self.commit(source, "after")
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", source.as_uri(), str(clone)],
                check=True,
                text=True,
                capture_output=True,
            )
            shallow, _ = document_contracts.validate_archive_assessments(
                self.registry, paths=self.paths(clone), root=clone
            )
            inner = source / "preview"
            (inner / "docs/98.archive").mkdir(parents=True)
            (inner / self.CATALOG).write_text(
                (source / self.CATALOG).read_text(encoding="utf-8"), encoding="utf-8"
            )
            subdirectory, _ = document_contracts.validate_archive_assessments(
                self.registry, paths=(), root=inner
            )

        self.assertEqual(
            ["DOC_FROZEN_HISTORY_UNAVAILABLE"], [item.code for item in shallow]
        )
        self.assertEqual(
            ["DOC_FROZEN_HISTORY_UNAVAILABLE"], [item.code for item in subdirectory]
        )

    def test_unresolvable_removed_root_makes_envelopes_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.remove(root)
            with mock.patch.object(
                archive_envelopes, "_archive_git_context", return_value=None
            ):
                findings = document_contracts.validate_archive_envelopes(
                    self.registry,
                    paths=self.paths(root),
                    root=root,
                    admitted_removals=frozenset({self.PACKAGE}),
                )

        self.assertEqual(
            ["DOC_FROZEN_HISTORY_UNAVAILABLE"], [item.code for item in findings]
        )

    def test_catalog_without_the_section_admits_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            (root / self.CATALOG).write_text("# Archive\n", encoding="utf-8")

            assessed, admitted = document_contracts.validate_archive_assessments(
                self.registry, paths=self.paths(root), root=root
            )

        self.assertEqual(((), frozenset()), (assessed, admitted))

    def test_deleting_a_previously_assessed_row_does_not_restore_unreviewed(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.catalog(root, self.row(availability="retained"))
            self.commit(root, "record current assessment")
            self.catalog(root)

            self.assertIn("DOC_ARCHIVE_ASSESSMENT_INVALID", self.codes(root))

    def test_deleting_catalog_and_body_together_does_not_hide_retained_unit(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.catalog(root, self.row(availability="retained"))
            self.commit(root, "record current assessment")
            self.remove(root)
            (root / self.CATALOG).unlink()

            codes = self.codes(root)

        self.assertIn("DOC_ARCHIVE_ASSESSMENT_INVALID", codes)
        self.assertIn("DOC_ARCHIVE_UNIT_REMOVED", codes)

    def test_pre_cutover_row_cannot_authorize_post_cutover_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.legacy(root)
            self.catalog(root, self.row())
            self.commit(root, "record historical assessment while body remains")
            (root / "docs/99.templates/registry.json").write_text(
                REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8"
            )
            self.commit(root, "adopt Archive controls")
            self.remove(root)
            self.commit(root, "remove body without scoped approval")

            codes = self.codes(root)

        self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", codes)
        self.assertIn("DOC_ARCHIVE_UNIT_REMOVED", codes)

    def test_scoped_prospective_approval_admits_pending_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(root)
            self.assertEqual([], self.codes(root))

    def test_batch_authorization_selects_exact_historical_unit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original_commit = self.commit

            def commit_batch(path: Path, message: str) -> None:
                if message == "record scoped approval before action":
                    self.batch_authorization(path)
                original_commit(path, message)

            with mock.patch.object(self, "commit", side_effect=commit_batch):
                self.scoped_removal(root)
            self.assertEqual([], self.codes(root))

    def test_batch_authorization_rejects_malformed_other_record(self) -> None:
        for alteration in (
            "duplicate-unit",
            "duplicate-key",
            "incomplete",
            "heading-mismatch",
            "unexpected-row",
            "mixed",
            "cross-unit-scope",
            "leaking-scope",
            "malformed-heading",
        ):
            with (
                self.subTest(alteration=alteration),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                original_commit = self.commit

                def commit_batch(
                    path: Path,
                    message: str,
                    alter: str = alteration,
                    commit=original_commit,
                ) -> None:
                    if message == "record scoped approval before action":
                        self.batch_authorization(path, alter=alter)
                    commit(path, message)

                with mock.patch.object(self, "commit", side_effect=commit_batch):
                    self.scoped_removal(root)
                self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", self.codes(root))

    def test_batch_authorization_rejects_changed_current_selected_record(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original_commit = self.commit

            def commit_batch(path: Path, message: str) -> None:
                if message == "record scoped approval before action":
                    self.batch_authorization(path)
                original_commit(path, message)

            with mock.patch.object(self, "commit", side_effect=commit_batch):
                self.scoped_removal(root)
            task = root / self.DECISION
            source = task.read_text(encoding="utf-8")
            task.write_text(
                source.replace(
                    "| Approving instruction | User approved this exact isolated action |",
                    "| Approving instruction | A changed instruction |",
                    1,
                ),
                encoding="utf-8",
            )
            self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", self.codes(root))

    def test_batch_authorization_rejects_malformed_current_other_record(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original_commit = self.commit

            def commit_batch(path: Path, message: str) -> None:
                if message == "record scoped approval before action":
                    self.batch_authorization(path)
                original_commit(path, message)

            with mock.patch.object(self, "commit", side_effect=commit_batch):
                self.scoped_removal(root)
            self.batch_authorization(root, alter="duplicate-key")
            self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", self.codes(root))

    def test_retained_generation_four_approval_survives_six_cutover(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(root, approval_generation="4.0.0")
            self.assertEqual([], self.codes(root))

    def test_v4_historical_parent_chain_must_match_approval_revision(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(root, approved_plan_parent="SPEC-0998")
            self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", self.codes(root))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(root, approved_plan_present=False)
            self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", self.codes(root))

    def test_historical_task_identity_must_be_in_its_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original_commit = self.commit

            def commit_with_spoof(path: Path, message: str) -> None:
                if message == "record scoped approval before action":
                    task = path / self.DECISION
                    source = task.read_text(encoding="utf-8")
                    source = source.replace(
                        'artifact_id: "SPEC-0997-TSK-0001"',
                        'artifact_id: "SPEC-0997-TSK-0002"',
                        1,
                    )
                    task.write_text(
                        source + '\n```yaml\nartifact_id: "SPEC-0997-TSK-0001"\n'
                        'type: "sdlc/task"\n```\n',
                        encoding="utf-8",
                    )
                original_commit(path, message)

            with mock.patch.object(self, "commit", side_effect=commit_with_spoof):
                self.scoped_removal(root)
            self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", self.codes(root))

    def test_pending_removal_requires_current_authorization_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(root)
            task = root / self.DECISION
            text = task.read_text(encoding="utf-8")
            start = text.index("## Archive Authorization")
            end = text.index("## Archive Decisions")
            task.write_text(text[:start] + text[end:], encoding="utf-8")

            self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", self.codes(root))

    def test_pending_removal_requires_unchanged_authorization_fields(self) -> None:
        replacements = (
            (
                "| Unit |",
                f"| Unit | {self.PACKAGE} |",
                f"| Unit | {self.OTHER} |",
            ),
            ("| Action |", "| Action | remove-body |", "| Action | assess |"),
            (
                "| Before |",
                "| Before | unreviewed / retained / none |",
                "| Before | usable / retained / none |",
            ),
            (
                "| After |",
                "| After | withdrawn / git-history-only / none |",
                "| After | withdrawn / retained / none |",
            ),
            (
                "| Actor |",
                "| Actor | Archive Maintainer |",
                "| Actor | Another Maintainer |",
            ),
            (
                "| Scope |",
                f"| Scope | remove-body {self.PACKAGE} |",
                f"| Scope | remove-body {self.PACKAGE} broad |",
            ),
            (
                "| Approving instruction |",
                "| Approving instruction | User approved this exact isolated action |",
                "| Approving instruction | A different instruction |",
            ),
            (
                "| Authority |",
                "| Authority | .agents/governance/approval-boundaries.md |",
                "| Authority | docs/another-authority.md |",
            ),
        )
        for field, original, changed in replacements:
            with self.subTest(field=field), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.scoped_removal(root)
                task = root / self.DECISION
                text = task.read_text(encoding="utf-8")
                self.assertIn(original, text)
                task.write_text(text.replace(original, changed, 1), encoding="utf-8")

                self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", self.codes(root))

    def test_pending_removal_allows_unrelated_task_edit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(root)
            task = root / self.DECISION
            task.write_text(
                task.read_text(encoding="utf-8")
                + "\n## Review and Completion\n\nLater note.\n",
                encoding="utf-8",
            )

            self.assertEqual([], self.codes(root))

    def test_pending_removal_rejects_ambiguous_authorization_heading(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(root)
            task = root / self.DECISION
            task.write_text(
                task.read_text(encoding="utf-8") + "\n## Archive Authorization\n",
                encoding="utf-8",
            )

            self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", self.codes(root))

    def test_hidden_authorization_or_decision_cannot_admit_removal(self) -> None:
        for heading in ("Archive Authorization", "Archive Decisions"):
            for wrapper in ("<!--\n{}\n-->", "```markdown\n{}\n```"):
                with (
                    self.subTest(heading=heading, wrapper=wrapper),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    root = Path(directory)

                    def hide_section() -> None:
                        task = root / self.DECISION
                        text = task.read_text(encoding="utf-8")
                        before, section = text.split(f"## {heading}", 1)
                        task.write_text(
                            before + wrapper.format(f"## {heading}" + section),
                            encoding="utf-8",
                        )

                    original_commit = self.commit

                    def commit_with_hidden_approval(path: Path, message: str) -> None:
                        if (
                            heading == "Archive Authorization"
                            and message == "record scoped approval before action"
                        ):
                            hide_section()
                        original_commit(path, message)

                    with mock.patch.object(
                        self, "commit", side_effect=commit_with_hidden_approval
                    ):
                        self.scoped_removal(root)
                    if heading == "Archive Decisions":
                        hide_section()
                    self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", self.codes(root))

    def test_wrong_historical_unit_action_or_state_blocks_removal(self) -> None:
        cases = (
            {"approved_unit": self.OTHER},
            {"approved_action": "assess"},
            {"approved_before": "usable / retained / none"},
            {"approved_after": "withdrawn / retained / none"},
            {"current_unit": self.OTHER},
            {"current_action": "assess"},
            {"current_before": "usable / retained / none"},
            {"current_after": "withdrawn / retained / none"},
        )
        for changes in cases:
            with (
                self.subTest(changes=changes),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self.scoped_removal(root, **changes)
                codes = self.codes(root)
                self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", codes)
                self.assertIn("DOC_ARCHIVE_UNIT_REMOVED", codes)

    def test_reinstatement_decision_alone_cannot_authorize_body_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(
                root,
                approved_action="reinstate-assessment",
                approved_before="invalidated / retained / none",
                approved_after="usable / git-history-only / none",
                current_action="reinstate-assessment",
                current_before="invalidated / retained / none",
                current_after="usable / git-history-only / none",
                prior_row=self.row(
                    assessment="invalidated",
                    availability="retained",
                    reason="Original assessment found a documentation defect",
                ),
            )
            task = root / self.DECISION
            task.write_text(
                task.read_text(encoding="utf-8").replace(
                    "No current consumer or retention need remains",
                    "Prior assessment was mistaken; corrective evidence: audited fix",
                ),
                encoding="utf-8",
            )
            self.catalog(
                root,
                self.row(
                    assessment="usable",
                    availability="git-history-only",
                    reason="Original assessment found a documentation defect; corrective evidence: audited fix",
                ),
            )

            codes = self.codes(root)

        self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", codes)
        self.assertIn("DOC_ARCHIVE_UNIT_REMOVED", codes)

    def test_hold_release_requires_its_own_scoped_action(self) -> None:
        prior = self.row(
            assessment="usable",
            availability="retained",
            hold="legal-retention",
            reason="Keep while the review is open",
        )
        final = self.row(
            assessment="usable",
            availability="retained",
            reason="The review closed and the hold ended",
        )
        for action, expected in (
            ("release-hold", []),
            ("assess", ["DOC_ARCHIVE_ASSESSMENT_INVALID"]),
        ):
            with (
                self.subTest(action=action),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self.scoped_removal(
                    root,
                    approved_action=action,
                    approved_before="usable / retained / legal-retention",
                    approved_after="usable / retained / none",
                    current_action=action,
                    current_before="usable / retained / legal-retention",
                    current_after="usable / retained / none",
                    prior_row=prior,
                    final_row=final,
                    remove_body=False,
                )
                codes = self.codes(root)
                if expected:
                    self.assertIn(expected[0], codes)
                else:
                    self.assertEqual([], codes)

    def test_reinstatement_requires_prior_reason_and_corrective_evidence(self) -> None:
        prior_reason = "Earlier source was inaccurate"
        prior = self.row(
            assessment="invalidated",
            availability="retained",
            reason=prior_reason,
        )
        for reason, valid in (
            (f"{prior_reason}; corrective evidence: audited fix", True),
            ("Audited fix", False),
        ):
            with (
                self.subTest(reason=reason),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self.scoped_removal(
                    root,
                    approved_action="reinstate-assessment",
                    approved_before="invalidated / retained / none",
                    approved_after="usable / retained / none",
                    current_action="reinstate-assessment",
                    current_before="invalidated / retained / none",
                    current_after="usable / retained / none",
                    prior_row=prior,
                    final_row=self.row(
                        assessment="usable",
                        availability="retained",
                        reason=reason,
                    ),
                    remove_body=False,
                )
                codes = self.codes(root)
                if valid:
                    self.assertEqual([], codes)
                else:
                    self.assertIn("DOC_ARCHIVE_ASSESSMENT_INVALID", codes)

    def test_later_assessment_preserves_earlier_approved_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(root)
            self.commit(root, "remove body under scoped approval")
            self.assertEqual([], self.codes(root))

            task = root / self.DECISION
            authorization, decisions = task.read_text(encoding="utf-8").split(
                "## Archive Decisions", 1
            )
            authorization = (
                authorization.replace("| Action | remove-body |", "| Action | assess |")
                .replace(
                    "| Before | unreviewed / retained / none |",
                    "| Before | withdrawn / git-history-only / none |",
                )
                .replace(
                    "| After | withdrawn / git-history-only / none |",
                    "| After | invalidated / git-history-only / none |",
                )
                .replace(
                    f"| Scope | remove-body {self.PACKAGE} |",
                    f"| Scope | assess {self.PACKAGE} |",
                )
            )
            task.write_text(authorization + "## Archive Decisions" + decisions)
            self.commit(root, "authorize later reassessment")
            approval = self.git(root, "rev-parse", "HEAD")
            task.write_text(
                task.read_text(encoding="utf-8")
                + f"| {self.PACKAGE} | assess | withdrawn / git-history-only / none | "
                "invalidated / git-history-only / none | "
                f"{approval}:{self.DECISION} | "
                ".agents/governance/approval-boundaries.md | Newly discovered defect |\n"
            )
            self.catalog(
                root,
                self.row(
                    assessment="invalidated",
                    reason="Newly discovered defect",
                ),
            )

            codes = self.codes(root)

        self.assertEqual([], codes)

    def test_merge_cannot_make_later_approval_prospective(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(
                root,
                approved_action="assess",
                approved_after="usable / retained / none",
                current_action="assess",
                current_after="usable / retained / none",
            )
            decision = (root / self.DECISION).read_text(encoding="utf-8")
            self.git(root, "restore", "--source=HEAD", "--staged", "--worktree", ".")
            self.git(root, "checkout", "-q", "-b", "topic", "HEAD^")
            self.catalog(root, self.row(assessment="usable", availability="retained"))
            self.commit(root, "perform assessment before approval")
            self.git(root, "checkout", "-q", "main")
            self.git(
                root,
                "-c",
                "user.name=Archive Contract",
                "-c",
                "user.email=archive@example.invalid",
                "merge",
                "-q",
                "--no-ff",
                "-m",
                "merge unapproved assessment",
                "topic",
            )
            (root / self.DECISION).write_text(decision, encoding="utf-8")

            codes = self.codes(root)

        self.assertIn("DOC_ARCHIVE_ASSESSMENT_INVALID", codes)

    def test_current_task_edit_does_not_revoke_historical_removal_approval(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(root)
            task = root / self.DECISION
            before = task.read_text(encoding="utf-8")
            self.commit(root, "remove unit under prior approval")
            (root / "later.txt").write_text("later approval marker\n", encoding="utf-8")
            self.commit(root, "later approval record")
            later = self.git(root, "rev-parse", "HEAD")
            task.write_text(
                re.sub(
                    rf"[0-9a-f]{{40}}(?=:{re.escape(self.DECISION)})",
                    later,
                    before,
                ),
                encoding="utf-8",
            )

            codes = self.codes(root)

        self.assertEqual([], codes)

    def test_approval_recorded_after_unapproved_removal_cannot_authorize_it(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(
                root,
                approved_action="assess",
                current_action="assess",
            )
            self.commit(root, "remove body without remove-body approval")
            task = root / self.DECISION
            task.write_text(
                task.read_text(encoding="utf-8")
                .replace("| Action | assess |", "| Action | remove-body |")
                .replace(
                    f"| Scope | assess {self.PACKAGE} |",
                    f"| Scope | remove-body {self.PACKAGE} |",
                )
            )
            self.commit(root, "record belated removal approval")
            later = self.git(root, "rev-parse", "HEAD")
            text = task.read_text(encoding="utf-8")
            text = text.replace(
                f"| {self.PACKAGE} | assess |",
                f"| {self.PACKAGE} | remove-body |",
            )
            text = re.sub(
                rf"[0-9a-f]{{40}}(?=:{re.escape(self.DECISION)})",
                later,
                text,
            )
            task.write_text(text, encoding="utf-8")

            codes = self.codes(root)

        self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", codes)
        self.assertIn("DOC_ARCHIVE_UNIT_REMOVED", codes)

    def test_worktree_absence_with_index_payload_blocks_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(root)
            for name in ("spec.md", "plan.md"):
                path = f"{self.PACKAGE}/{name}"
                blob = self.git(root, "rev-parse", f"HEAD:{path}")
                self.git(
                    root, "update-index", "--add", "--cacheinfo", "100644", blob, path
                )

            self.assertFalse((root / self.PACKAGE).exists())
            codes = self.codes(root)

        self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", codes)

    def test_approval_at_an_unregistered_task_path_blocks_removal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.scoped_removal(
                root,
                approval_path="docs/03.specs/not-a-package/tasks/approval.md",
            )
            codes = self.codes(root)

        self.assertIn("DOC_ARCHIVE_REMOVAL_BLOCKED", codes)


if __name__ == "__main__":
    unittest.main()
