#!/usr/bin/env python3
"""Verify artifact identity uniqueness, composition, and package owner binding."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from dataclasses import replace
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from tests.template_contract.support.document_identity_support import *  # noqa: F401,F403
from scripts.lib import identity_history, repository_contracts


class ArtifactUniquenessScopeTests(unittest.TestCase):
    """Artifact IDs are unique within their declaring component owner."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        if cls.registry is None or diagnostics:
            raise AssertionError(f"registry failed to load: {diagnostics}")

    def task(self, package: str, slug: str, artifact_id: str, spec_id: str):
        document, diagnostics = document_contracts.parse_frontmatter(
            "---\n"
            'title: "Task"\nversion: "0.1.0"\ntype: "sdlc/task"\n'
            'status: "completed"\nowner: "Owner"\nupdated: "2026-09-01"\n'
            'layer: "specs"\n'
            f'artifact_id: "{artifact_id}"\nspec_id: "{spec_id}"\n'
            "---\n\n# Task\n",
            path=f"docs/03.specs/{package}/tasks/{slug}.md",
        )
        self.assertEqual([], diagnostics)
        assert document is not None
        return document

    def duplicates(self, documents) -> list[str]:
        found = document_contracts.validate_repository_contracts(
            self.registry, tuple(documents), root=ROOT
        )
        return [item.path for item in found if item.code == "ARTIFACT_ID_DUPLICATE"]

    def test_two_packages_may_declare_the_same_task_number(self) -> None:
        documents = (
            self.task(
                "0050-first", "tsk-0001-first", "SPEC-0050-TSK-0001", "SPEC-0050"
            ),
            self.task(
                "0051-second", "tsk-0001-second", "SPEC-0051-TSK-0001", "SPEC-0051"
            ),
        )

        self.assertEqual([], self.duplicates(documents))

    def test_one_package_may_not_declare_the_same_task_number_twice(self) -> None:
        documents = (
            self.task(
                "0050-first", "tsk-0001-alpha", "SPEC-0050-TSK-0001", "SPEC-0050"
            ),
            self.task("0050-first", "tsk-0001-beta", "SPEC-0050-TSK-0001", "SPEC-0050"),
        )

        self.assertEqual(2, len(self.duplicates(documents)))

    def test_an_artifact_without_a_component_owner_stays_globally_unique(
        self,
    ) -> None:
        documents = []
        for path in (
            "docs/05.operations/runbooks/0001-incident-response.md",
            "docs/05.operations/policies/0001-github-actions-scanner-suppression.md",
        ):
            document, diagnostics = document_contracts.parse_frontmatter(
                "---\n"
                'title: Doc\nversion: "0.1.0"\nowner: Owner\nlayer: operations\n'
                'status: active\nupdated: "2026-09-01"\n'
                "type: operation/runbook\nartifact_id: RUN-0001\n"
                "---\n\n# Doc\n",
                path=path,
            )
            self.assertEqual([], diagnostics)
            documents.append(document)

        self.assertEqual(2, len(self.duplicates(documents)))

    def test_registry_declares_the_uniqueness_scope_it_enforces(self) -> None:
        identity = self.registry.identity_controls

        self.assertEqual("component-owner", identity.uniqueness_scope)
        self.assertFalse(hasattr(identity, "global_uniqueness"))


class IssuedIdentityHistoryTests(unittest.TestCase):
    """Owner-level allocation never reuses a gap below issued high-water."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = load_registry(REGISTRY_PATH, repo_root=ROOT)
        if cls.registry is None or diagnostics:
            raise AssertionError(f"registry failed to load: {diagnostics}")

    @staticmethod
    def _git(root: Path, *arguments: str) -> None:
        subprocess.run(
            ["git", *arguments],
            cwd=root,
            check=True,
            text=True,
            capture_output=True,
        )

    def _history_root(self, root: Path) -> None:
        self._git(root, "init", "-q")
        registry = root / "docs/99.templates/registry.json"
        registry.parent.mkdir(parents=True)
        registry.write_text(
            json.dumps({"identity_controls": {"issued_high_water": {"SPEC": 5}}}),
            encoding="utf-8",
        )
        owner = root / "docs/03.specs/0005-existing/spec.md"
        owner.parent.mkdir(parents=True)
        owner.write_text(
            "---\nartifact_id: SPEC-0005\n---\n\n# Existing\n",
            encoding="utf-8",
        )
        self._git(
            root,
            "add",
            "--",
            "docs/99.templates/registry.json",
            "docs/03.specs/0005-existing/spec.md",
        )
        self._git(
            root,
            "-c",
            "user.name=Contract Test",
            "-c",
            "user.email=contract@example.invalid",
            "commit",
            "-qm",
            "seed identity control",
        )

    def _root_before_registry(self, root: Path) -> None:
        self._git(root, "init", "-q")
        readme = root / "README.md"
        readme.write_text("baseline before registry\n", encoding="utf-8")
        self._git(root, "add", "--", "README.md")
        self._git(
            root,
            "-c",
            "user.name=Contract Test",
            "-c",
            "user.email=contract@example.invalid",
            "commit",
            "-qm",
            "pre-registry baseline",
        )
        self._git(root, "branch", "-M", "main")

    def _commit_registry(self, root: Path, payload: object, message: str) -> str:
        registry = root / "docs/99.templates/registry.json"
        registry.parent.mkdir(parents=True, exist_ok=True)
        registry.write_text(json.dumps(payload), encoding="utf-8")
        self._git(root, "add", "--", "docs/99.templates/registry.json")
        self._git(
            root,
            "-c",
            "user.name=Contract Test",
            "-c",
            "user.email=contract@example.invalid",
            "commit",
            "-qm",
            message,
        )
        return subprocess.run(
            ["git", "rev-parse", "HEAD:docs/99.templates/registry.json"],
            cwd=root,
            check=True,
            text=True,
            capture_output=True,
        ).stdout.strip()

    def _commit_registry_text(self, root: Path, text: str, message: str) -> None:
        registry = root / "docs/99.templates/registry.json"
        registry.parent.mkdir(parents=True, exist_ok=True)
        registry.write_text(text, encoding="utf-8")
        self._git(root, "add", "--", "docs/99.templates/registry.json")
        self._git(
            root,
            "-c",
            "user.name=Contract Test",
            "-c",
            "user.email=contract@example.invalid",
            "commit",
            "-qm",
            message,
        )

    def test_only_an_uncommitted_derivation_reads_no_template_history(self) -> None:
        cases = {
            ("template", "derived"): (set(), {}),
            ("derived", "derived"): ({("SPEC", 5)}, {"SPEC": 5}),
            ("template", "template"): ({("SPEC", 5)}, {"SPEC": 5}),
        }
        for (committed, working), expected in cases.items():
            with (
                self.subTest(committed=committed, working=working),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self._history_root(root)
                manifest = root / ".project-template.json"
                manifest.write_text(json.dumps({"workspace_mode": committed}))
                self._git(root, "add", "--", ".project-template.json")
                self._git(
                    root,
                    "-c",
                    "user.name=Contract Test",
                    "-c",
                    "user.email=contract@example.invalid",
                    "commit",
                    "-qm",
                    "manifest",
                )
                manifest.write_text(json.dumps({"workspace_mode": working}))

                self.assertEqual(
                    expected, identity_history._issued_identity_history(root, {"SPEC"})
                )

    def _fallback_snapshot(
        self, root: Path
    ) -> tuple[set[tuple[str, int]], dict[str, int]] | None:
        return identity_history._issued_identity_history(root, {"SPEC"})

    def _registry_at(self, high_water: int):
        assert self.registry is not None
        identity = replace(
            self.registry.identity_controls,
            issued_high_water={"SPEC": high_water},
        )
        return replace(self.registry, identity_controls=identity)

    def _higher_reachable_issuance(self, root: Path) -> None:
        self._git(root, "branch", "-M", "main")
        self._git(root, "checkout", "-qb", "issued-seven")
        owner = root / "docs/03.specs/0007-issued/spec.md"
        owner.parent.mkdir(parents=True)
        owner.write_text(
            "---\nartifact_id: SPEC-0007\n---\n\n# Issued\n", encoding="utf-8"
        )
        self._git(root, "add", "--", "docs/03.specs/0007-issued/spec.md")
        self._git(
            root,
            "-c",
            "user.name=Contract Test",
            "-c",
            "user.email=contract@example.invalid",
            "commit",
            "-qm",
            "issue seven",
        )
        self._git(root, "checkout", "-q", "main")

    def test_reachable_issuance_above_head_allows_map_only_restoration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._history_root(root)
            self._higher_reachable_issuance(root)
            diagnostics = document_contracts.validate_issued_identity_history(
                self._registry_at(7), (), root=root
            )
        self.assertEqual((), diagnostics)

    def test_reachable_issuance_above_head_sets_next_sequential_owner(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._history_root(root)
            self._higher_reachable_issuance(root)
            accepted = document_contracts.validate_issued_identity_history(
                self._registry_at(8), (self._candidate(8),), root=root
            )
            reused = document_contracts.validate_issued_identity_history(
                self._registry_at(7), (self._candidate(6),), root=root
            )
            unsupported = document_contracts.validate_issued_identity_history(
                self._registry_at(8), (), root=root
            )
            gap = document_contracts.validate_issued_identity_history(
                self._registry_at(9), (self._candidate(9),), root=root
            )
            decrease = document_contracts.validate_issued_identity_history(
                self._registry_at(6), (), root=root
            )
        self.assertEqual((), accepted)
        self.assertEqual(["DOC_IDENTITY_REUSED"], [item.code for item in reused])
        for result in (unsupported, gap, decrease):
            self.assertEqual(
                ["REG_INVALID_IDENTITY_HIGH_WATER"], [item.code for item in result]
            )

    def _candidate(self, number: int):
        document, diagnostics = document_contracts.parse_frontmatter(
            "---\n"
            'title: "Candidate"\nversion: "0.1.0"\ntype: "sdlc/spec"\n'
            'status: "draft"\nowner: "Owner"\nupdated: "2026-09-05"\n'
            'layer: "specs"\n'
            f'artifact_id: "SPEC-{number:04d}"\n'
            "---\n\n# Candidate\n",
            path=f"docs/03.specs/{number:04d}-candidate/spec.md",
        )
        self.assertEqual([], diagnostics)
        assert document is not None
        return document

    def test_lower_gap_added_after_control_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._history_root(root)

            diagnostics = document_contracts.validate_issued_identity_history(
                self._registry_at(5), (self._candidate(2),), root=root
            )

        self.assertEqual(["DOC_IDENTITY_REUSED"], [item.code for item in diagnostics])

    def test_next_identity_passes_with_atomic_high_water_update(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._history_root(root)

            diagnostics = document_contracts.validate_issued_identity_history(
                self._registry_at(6), (self._candidate(6),), root=root
            )

        self.assertEqual((), diagnostics)

    def test_next_identity_requires_the_atomic_high_water_update(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._history_root(root)

            diagnostics = document_contracts.validate_issued_identity_history(
                self._registry_at(5), (self._candidate(6),), root=root
            )

        self.assertEqual(
            ["REG_INVALID_IDENTITY_HIGH_WATER"],
            [item.code for item in diagnostics],
        )

    def test_forward_identity_cannot_skip_the_next_number(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._history_root(root)

            diagnostics = document_contracts.validate_issued_identity_history(
                self._registry_at(7), (self._candidate(7),), root=root
            )

        self.assertEqual(
            ["REG_INVALID_IDENTITY_HIGH_WATER"],
            [item.code for item in diagnostics],
        )

    def test_unavailable_git_history_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            diagnostics = document_contracts.validate_issued_identity_history(
                self._registry_at(5), (), root=Path(directory)
            )

        self.assertEqual(
            ["DOC_IDENTITY_HISTORY_UNAVAILABLE"],
            [item.code for item in diagnostics],
        )

    def test_shallow_git_history_is_reported_as_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            clone = Path(directory) / "clone"
            source.mkdir()
            self._history_root(source)
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", source.as_uri(), str(clone)],
                check=True,
                text=True,
                capture_output=True,
            )

            diagnostics = document_contracts.validate_issued_identity_history(
                self._registry_at(5), (), root=clone
            )

        self.assertEqual(
            ["DOC_IDENTITY_HISTORY_UNAVAILABLE"],
            [item.code for item in diagnostics],
        )

    def test_head_absent_fallback_uses_maxima_from_unique_reachable_blobs(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._root_before_registry(root)
            self._git(root, "checkout", "-qb", "history-low")
            self._commit_registry(root, {}, "legacy registry")
            self._commit_registry(
                root,
                {"identity_controls": {"issued_high_water": {"SPEC": 5}}},
                "low high-water",
            )
            self._git(root, "checkout", "-q", "main")
            self._git(root, "checkout", "-qb", "history-high")
            self._commit_registry(
                root,
                {"identity_controls": {"issued_high_water": {"SPEC": 7}}},
                "high high-water",
            )
            self._git(root, "checkout", "-q", "main")

            snapshot = self._fallback_snapshot(root)

        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        _historical, previous = snapshot
        self.assertEqual({"SPEC": 7}, previous)

    def test_head_present_registry_keeps_existing_baseline_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._history_root(root)

            snapshot = self._fallback_snapshot(root)

        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        _historical, previous = snapshot
        self.assertEqual({"SPEC": 5}, previous)

    def test_nested_workspace_root_reads_repository_root_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            self._history_root(repository)
            nested = repository / "_workspace/repo-support/previews/release-template"
            nested.mkdir(parents=True)

            snapshot = self._fallback_snapshot(nested)

        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        _historical, previous = snapshot
        self.assertEqual({"SPEC": 5}, previous)

    def test_nested_workspace_root_recovers_head_absent_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            self._root_before_registry(repository)
            self._git(repository, "checkout", "-qb", "registry-history")
            self._commit_registry(
                repository,
                {"identity_controls": {"issued_high_water": {"SPEC": 7}}},
                "historical high-water",
            )
            self._git(repository, "checkout", "-q", "main")
            nested = repository / "_workspace/repo-support/previews/release-template"
            nested.mkdir(parents=True)

            snapshot = self._fallback_snapshot(nested)

        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        _historical, previous = snapshot
        self.assertEqual({"SPEC": 7}, previous)

    def test_head_absent_fallback_rejects_malformed_present_controls(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._root_before_registry(root)
            self._git(root, "checkout", "-qb", "valid-history")
            self._commit_registry(
                root,
                {"identity_controls": {"issued_high_water": {"SPEC": 5}}},
                "valid high-water",
            )
            self._git(root, "checkout", "-q", "main")
            self._git(root, "checkout", "-qb", "malformed-history")
            self._commit_registry(
                root,
                {"identity_controls": {"issued_high_water": {"SPEC": "six"}}},
                "malformed high-water",
            )
            self._git(root, "checkout", "-q", "main")

            snapshot = self._fallback_snapshot(root)

        self.assertIsNone(snapshot)

    def test_history_registry_rejects_duplicate_json_keys(self) -> None:
        duplicate = '{"identity_controls":{"issued_high_water":{"SPEC":9,"SPEC":6}}}'
        for head_present in (False, True):
            with (
                self.subTest(head_present=head_present),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self._root_before_registry(root)
                if not head_present:
                    self._git(root, "checkout", "-qb", "registry-history")
                self._commit_registry_text(root, duplicate, "duplicate high-water key")
                if not head_present:
                    self._git(root, "checkout", "-q", "main")

                snapshot = self._fallback_snapshot(root)

            self.assertIsNone(snapshot)

    def test_head_absent_fallback_rejects_explicit_null_controls(self) -> None:
        for payload in (
            {"identity_controls": None},
            {"identity_controls": {"issued_high_water": None}},
        ):
            with (
                self.subTest(payload=payload),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                self._root_before_registry(root)
                self._git(root, "checkout", "-qb", "valid-history")
                self._commit_registry(
                    root,
                    {"identity_controls": {"issued_high_water": {"SPEC": 5}}},
                    "valid high-water",
                )
                self._git(root, "checkout", "-q", "main")
                self._git(root, "checkout", "-qb", "null-history")
                self._commit_registry(root, payload, "explicit null control")
                self._git(root, "checkout", "-q", "main")

                snapshot = self._fallback_snapshot(root)

            self.assertIsNone(snapshot)

    def test_head_absent_fallback_includes_merge_resolution_blob(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._root_before_registry(root)
            self._git(root, "checkout", "-qb", "history-left")
            self._commit_registry(
                root,
                {"identity_controls": {"issued_high_water": {"SPEC": 5}}},
                "left high-water",
            )
            self._git(root, "checkout", "-q", "main")
            self._git(root, "checkout", "-qb", "history-right")
            self._commit_registry(
                root,
                {"identity_controls": {"issued_high_water": {"SPEC": 6}}},
                "right high-water",
            )
            merge = subprocess.run(
                ["git", "merge", "--no-ff", "history-left"],
                cwd=root,
                check=False,
                text=True,
                capture_output=True,
            )
            self.assertNotEqual(0, merge.returncode)
            self._commit_registry(
                root,
                {"identity_controls": {"issued_high_water": {"SPEC": 9}}},
                "resolve high-water merge",
            )
            self._git(root, "checkout", "-q", "main")

            snapshot = self._fallback_snapshot(root)

        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        _historical, previous = snapshot
        self.assertEqual({"SPEC": 9}, previous)

    def test_head_absent_fallback_requires_current_prefix_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._root_before_registry(root)
            self._git(root, "checkout", "-qb", "legacy-history")
            self._commit_registry(root, {}, "legacy registry")
            self._git(root, "checkout", "-q", "main")

            snapshot = self._fallback_snapshot(root)

        self.assertIsNone(snapshot)

    def test_introduced_then_deleted_head_registry_does_not_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._root_before_registry(root)
            self._commit_registry(
                root,
                {"identity_controls": {"issued_high_water": {"SPEC": 5}}},
                "introduce registry",
            )
            (root / "docs/99.templates/registry.json").unlink()
            self._git(root, "add", "--", "docs/99.templates/registry.json")
            self._git(
                root,
                "-c",
                "user.name=Contract Test",
                "-c",
                "user.email=contract@example.invalid",
                "commit",
                "-qm",
                "delete registry",
            )

            snapshot = self._fallback_snapshot(root)

        self.assertIsNone(snapshot)

    def test_corrupt_head_registry_does_not_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._root_before_registry(root)
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            registry.write_text("{not-json", encoding="utf-8")
            self._git(root, "add", "--", "docs/99.templates/registry.json")
            self._git(
                root,
                "-c",
                "user.name=Contract Test",
                "-c",
                "user.email=contract@example.invalid",
                "commit",
                "-qm",
                "corrupt registry",
            )

            snapshot = self._fallback_snapshot(root)

        self.assertIsNone(snapshot)

    def test_head_absent_fallback_rejects_missing_registry_blob(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._root_before_registry(root)
            self._git(root, "checkout", "-qb", "history")
            blob = self._commit_registry(
                root,
                {"identity_controls": {"issued_high_water": {"SPEC": 5}}},
                "registry history",
            )
            self._git(root, "checkout", "-q", "main")
            (root / ".git/objects" / blob[:2] / blob[2:]).unlink()

            snapshot = self._fallback_snapshot(root)

        self.assertIsNone(snapshot)


class ComposedArtifactIdentityTests(unittest.TestCase):
    """SPEC-0055: a subordinate identifier names the owner it belongs to."""

    @classmethod
    def setUpClass(cls) -> None:
        registry, diagnostics = document_contracts.load_registry(
            ROOT / "docs/99.templates/registry.json", repo_root=ROOT
        )
        if registry is None or diagnostics:
            raise AssertionError(diagnostics)
        cls.registry = registry

    def identity(self, *, path: str, fields: dict[str, str]):
        return resolve_document_identity(self.registry, path=path, fields=fields)

    def test_task_identity_composes_its_owning_package(self) -> None:
        identity, diagnostics = self.identity(
            path="docs/03.specs/0050-a-package/tasks/tsk-0001-a-unit.md",
            fields={
                "type": "sdlc/task",
                "artifact_id": "SPEC-0050-TSK-0001",
                "spec_id": "SPEC-0050",
            },
        )
        self.assertEqual((), diagnostics)
        self.assertIsNotNone(identity)

    def test_task_identity_rejects_a_bare_or_foreign_owner(self) -> None:
        for artifact_id in ("TSK-0001", "SPEC-0051-TSK-0001", "SPEC-0050-TSK-0002"):
            with self.subTest(artifact_id=artifact_id):
                _identity, diagnostics = self.identity(
                    path="docs/03.specs/0050-a-package/tasks/tsk-0001-a-unit.md",
                    fields={
                        "type": "sdlc/task",
                        "artifact_id": artifact_id,
                        "spec_id": "SPEC-0050",
                    },
                )
                self.assertTrue(diagnostics, artifact_id)

    def test_plan_identity_composes_its_owning_package(self) -> None:
        identity, diagnostics = self.identity(
            path="docs/03.specs/0050-a-package/plan.md",
            fields={
                "type": "sdlc/plan",
                "artifact_id": "SPEC-0050-PLAN-0001",
                "spec_id": "SPEC-0050",
            },
        )
        self.assertEqual((), diagnostics)
        self.assertIsNotNone(identity)

    def test_plan_identity_rejects_a_second_plan_number(self) -> None:
        _identity, diagnostics = self.identity(
            path="docs/03.specs/0050-a-package/plan.md",
            fields={
                "type": "sdlc/plan",
                "artifact_id": "SPEC-0050-PLAN-0002",
                "spec_id": "SPEC-0050",
            },
        )
        self.assertTrue(diagnostics)

    def test_every_present_task_and_plan_declares_its_composed_identity(self) -> None:
        # A package lives in Stage 03 until it completes and under a Stage 98
        # retention class afterwards. Reading Stage 03 alone made the check
        # depend on work being in progress, and an empty Stage 03 is a correct
        # state rather than a reason to fail.
        packages = sorted(
            package
            for pattern in (
                "docs/03.specs/[0-9][0-9][0-9][0-9]-*",
                "docs/98.archive/*/[0-9][0-9][0-9][0-9]-*",
            )
            for package in ROOT.glob(pattern)
            if package.is_dir()
        )
        self.assertTrue(packages)
        for package in packages:
            spec_id = f"SPEC-{package.name[:4]}"
            plan = package / "plan.md"
            with self.subTest(path=plan.relative_to(ROOT).as_posix()):
                relative = plan.relative_to(ROOT).as_posix()
                parsed, diagnostics = document_contracts.parse_frontmatter(
                    plan.read_text(encoding="utf-8"), path=relative
                )
                self.assertEqual([], diagnostics)
                assert parsed is not None
                self.assertEqual(
                    f"{spec_id}-PLAN-0001", parsed.fields["artifact_id"].value
                )
            for task in sorted((package / "tasks").glob("tsk-*.md")):
                with self.subTest(path=task.relative_to(ROOT).as_posix()):
                    relative = task.relative_to(ROOT).as_posix()
                    parsed, diagnostics = document_contracts.parse_frontmatter(
                        task.read_text(encoding="utf-8"), path=relative
                    )
                    self.assertEqual([], diagnostics)
                    assert parsed is not None
                    self.assertEqual(
                        f"{spec_id}-TSK-{task.name[4:8]}",
                        parsed.fields["artifact_id"].value,
                    )


class PackageOwnerBindingTests(unittest.TestCase):
    """SPEC-0060: every package family binds its identifier to its owner file."""

    @classmethod
    def setUpClass(cls) -> None:
        registry, diagnostics = load_registry(
            ROOT / "docs/99.templates/registry.json", repo_root=ROOT
        )
        assert registry is not None and not diagnostics
        cls.registry = registry

    @staticmethod
    def _package_owner_targets(registry):
        """Derive the package-owner families from the Registry, not a list.

        A package owner is a profile whose targets each name a fixed file inside
        a numbered directory. Reading them from the Registry keeps the coverage
        honest when a new package family is registered.

        The derivation once required exactly one such target. That held while a
        package lived in one stage for its whole life; a Spec Package now lives
        in Stage 03 until it completes and under the Stage 98 retention class
        afterwards, so the family has one target per stage and the old shape
        dropped it from the derived set while the declaration still carried it.
        """

        import re as _re

        owners: dict[str, tuple[tuple[str, ...], str]] = {}
        for profile in registry.profiles:
            prefix = profile.stable_identity.prefixes.get("artifact_id")
            if prefix is None:
                continue
            if "artifact_id" in profile.stable_identity.identity_forms:
                continue
            roots: list[str] = []
            owner_stem: str | None = None
            for target in profile.targets:
                match = _re.fullmatch(
                    r"(?P<root>.+)/\[0-9\]\[0-9\]\[0-9\]\[0-9\]-\*/(?P<owner>[^/]+)\.md",
                    target,
                )
                if match is None:
                    roots = []
                    break
                roots.append(match.group("root"))
                owner_stem = match.group("owner")
            if roots and owner_stem is not None:
                owners[prefix] = (tuple(roots), owner_stem)
        return owners

    def test_every_registered_package_family_has_an_owner_binding(self) -> None:
        """The data manifest family had no branch and could never bind.

        The audit and research families were spelled out one branch each, so
        the family added later resolved through the flat-file filename rule it
        can never satisfy: its identifier names a directory, not a file.
        """

        expected = self._package_owner_targets(self.registry)
        self.assertIn("DATA", expected)
        from scripts.lib import repository_contracts

        declared = repository_contracts._PACKAGE_OWNER_PATHS
        self.assertEqual(sorted(expected), sorted(declared))
        for prefix, (roots, owner) in expected.items():
            with self.subTest(prefix=prefix):
                declared_roots, declared_owner = declared[prefix]
                self.assertEqual(
                    sorted(roots),
                    sorted(root.replace("\\", "") for root in declared_roots),
                )
                self.assertEqual(owner, declared_owner)

    def test_a_package_owner_binds_only_inside_its_own_directory(self) -> None:
        from pathlib import PurePosixPath

        from scripts.lib import repository_contracts

        matches = repository_contracts._artifact_owner_path_matches
        derived = self._package_owner_targets(self.registry)
        self.assertNotEqual({}, derived)
        for prefix, (roots, owner) in derived.items():
            for root in roots:
                with self.subTest(prefix=prefix, root=root):
                    self.assertTrue(
                        matches(
                            f"{prefix}-0999",
                            PurePosixPath(f"{root}/0999-slug/{owner}.md"),
                        )
                    )
                    self.assertFalse(
                        matches(
                            f"{prefix}-0999",
                            PurePosixPath(f"{root}/0998-slug/{owner}.md"),
                        )
                    )
                    self.assertFalse(
                        matches(
                            f"{prefix}-0999",
                            PurePosixPath(f"{root}/0999-slug/other.md"),
                        )
                    )

    def test_a_flat_family_still_binds_through_its_filename(self) -> None:
        from pathlib import PurePosixPath

        from scripts.lib import repository_contracts

        matches = repository_contracts._artifact_owner_path_matches
        self.assertTrue(
            matches(
                "REQ-0001",
                PurePosixPath(
                    "docs/01.requirements/0001-agentic-sdlc-template-governance.md"
                ),
            )
        )
        self.assertFalse(
            matches("REQ-0001", PurePosixPath("docs/01.requirements/0002-other.md"))
        )


if __name__ == "__main__":
    unittest.main()
