#!/usr/bin/env python3
"""Verify the registered workspace roots and Stage 00 governance topology."""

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


# The one tracked filename admitted at the root of the transient tree. Read from
# the declaration the validator reads, so a rename cannot leave this file
# asserting a name the repository no longer uses.
PROBE_INDEX_NAME = workspace_constants.WORKSPACE_INDEX_NAME


class WorkspaceTopologyTests(WorkspacePathTestCase):
    def path_is_ignored(self, relative: str) -> bool:
        """Report whether this repository ignores a path under the tree."""

        result = subprocess.run(
            ["git", "check-ignore", "-q", relative],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertIn(
            result.returncode, (0, 1), f"git check-ignore failed for {relative}"
        )
        return result.returncode == 0

    def test_only_supported_root_ignore_files_may_declare_workspace_root(self) -> None:
        invalid_ignore_surfaces = (
            "docs/policyignore",
            "notignore",
            "docs/guides/policy.md",
            "docs/nested/.gitignore",
            "docs/nested/.graphifyignore",
        )
        for relative in invalid_ignore_surfaces:
            with (
                self.subTest(relative=relative),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("_workspace/\n", encoding="utf-8")
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn(
                    "plain workspace root is prohibited",
                    result.stdout + result.stderr,
                )

    def test_stage00_governance_topology_accepts_only_final_packages(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage00 = root / ".agents"
            for package in (
                "evaluations",
                "governance",
                "knowledge",
                "prompts",
                "roles",
                "skills",
            ):
                package_root = stage00 / package
                package_root.mkdir(parents=True, exist_ok=True)
                (package_root / "README.md").write_text("fixture\n", encoding="utf-8")
            for filename in ("README.md",):
                (stage00 / filename).write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_common_authority_rejects_untracked_shadow_policy_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.initialize_fixture_repository(root)
            shadow = root / ".agents/policies"
            shadow.mkdir(parents=True)
            (shadow / "rule.md").write_text("shadow authority\n", encoding="utf-8")
            result = self.run_validator(root)
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn(
                ".agents/policies: unregistered", result.stdout + result.stderr
            )

    def test_common_authority_rejects_root_symlink_without_following_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "workspace"
            root.mkdir()
            self.initialize_fixture_repository(root)
            outside = Path(directory) / "external"
            outside.mkdir()
            (root / ".agents").symlink_to(outside, target_is_directory=True)
            result = self.run_validator(root)
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn(
                "authority root must be a real directory", result.stdout + result.stderr
            )
            self.assertEqual([], list(outside.iterdir()))

    def test_registered_topology_and_generic_boundary_are_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            support_producer = root / "scripts/qa/generate-sbom.sh"
            support_producer.parent.mkdir(parents=True)
            support_producer.write_text(
                "OUT=_workspace/repo-support/audit/sbom.json\n",
                encoding="utf-8",
            )
            diagnostic_producer = root / "scripts/harness/collect-context.sh"
            diagnostic_producer.parent.mkdir(parents=True)
            diagnostic_producer.write_text(
                "DIAG=_workspace/diagnostics/ci/context.txt\n",
                encoding="utf-8",
            )
            (root / "docs/policy.md").parent.mkdir(parents=True, exist_ok=True)
            (root / "docs/policy.md").write_text(
                "`_workspace/**` is transient and non-authoritative.\n",
                encoding="utf-8",
            )
            workspace = root / "_workspace"
            for relative in (
                "repo-support/analysis/example/result.json",
                "repo-support/dry-run/example.txt",
                "repo-support/previews/release-template/manifest.json",
                "repo-support/intelligence/repository/repo_map.json",
                "repo-support/audit/sbom.json",
                "repo-support/dispatch/task/dispatch.md",
                "diagnostics/ci/context.txt",
                "diagnostics/validation/result.txt",
                "diagnostics/ci/context.txt",
            ):
                path = workspace / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("[REDACTED]\n", encoding="utf-8")
            self.initialize_fixture_repository(root)

            result = self.run_validator(root, workspace_root=workspace)

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("Workspace path validation passed", result.stdout)

    def test_historical_evidence_cannot_bypass_path_validation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            relative = "docs/90.references/audits/old/report.md"
            document = root / relative
            document.parent.mkdir(parents=True)
            historical_line = (
                "Historical evidence recorded `_workspace/legacy/result.json`."
            )
            document.write_text(f"{historical_line}\n", encoding="utf-8")
            self.initialize_fixture_repository(root)

            rejected = self.run_validator(root)

            self.assertNotEqual(0, rejected.returncode)
            output = rejected.stdout + rejected.stderr
            self.assertIn("[TRACKED_TOPOLOGY]", output)
            self.assertIn(relative, output)

    def test_unregistered_root_symlink_and_non_regular_entries_fail_closed(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            workspace = root / "_workspace"
            workspace.mkdir()
            (workspace / "legacy").mkdir()
            (workspace / "root-file.txt").write_text("data\n", encoding="utf-8")
            (workspace / "escape").symlink_to(root / "README.md")
            os.mkfifo(workspace / "pipe")

            result = self.run_validator(root, workspace_root=workspace)

            self.assertNotEqual(0, result.returncode)
            output = result.stdout + result.stderr
            for relative in (
                "_workspace/legacy",
                "_workspace/root-file.txt",
                "_workspace/escape",
                "_workspace/pipe",
            ):
                self.assertIn(relative, output)

    def test_the_transient_tree_ignores_everything_but_its_index(self) -> None:
        """The retention rule holds in the repository, not only in prose.

        Thirteen Stage 00 documents name this tree and several call it ignored.
        Nothing enforced that: `.gitignore` carried no entry, so a file written
        there could be committed, and an empty index file was sitting untracked
        while the claim read as a rule. Both directions are asserted here
        because a negation that also hid the index would satisfy one of them
        and defeat the other.
        """

        index = f"_workspace/{PROBE_INDEX_NAME}"
        siblings = (
            "_workspace/diagnostics/ci/run.log",
            "_workspace/repo-support/previews/release-template/x",
            "_workspace/stray.txt",
        )
        self.assertFalse(
            self.path_is_ignored(index),
            "the tree's index must stay trackable",
        )
        for relative in siblings:
            with self.subTest(relative=relative):
                self.assertTrue(
                    self.path_is_ignored(relative),
                    "every non-index path under the tree must be ignored",
                )

    def test_the_transient_tree_index_is_a_registered_root_entry(self) -> None:
        """The index is admitted by the topology check, not by its filename."""

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            workspace = root / "_workspace"
            workspace.mkdir()
            (workspace / PROBE_INDEX_NAME).write_text("index\n", encoding="utf-8")
            (workspace / "diagnostics").mkdir()
            (workspace / "diagnostics" / "ci").mkdir()

            accepted = self.run_validator(root, workspace_root=workspace)
            self.assertEqual(0, accepted.returncode, accepted.stdout + accepted.stderr)

            (workspace / PROBE_INDEX_NAME).unlink()
            (workspace / PROBE_INDEX_NAME).mkdir()
            rejected = self.run_validator(root, workspace_root=workspace)
            self.assertNotEqual(0, rejected.returncode)
            self.assertIn(
                "the workspace index must be a file",
                rejected.stdout + rejected.stderr,
            )

    def test_workspace_root_symlink_is_rejected_without_following_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            root.mkdir()
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            outside = Path(directory) / "outside-workspace"
            allowed = outside / "repo-support/analysis/task/result.txt"
            allowed.parent.mkdir(parents=True)
            allowed.write_text("safe\n", encoding="utf-8")
            workspace = root / "_workspace"
            workspace.symlink_to(outside, target_is_directory=True)

            result = self.run_validator(root, workspace_root=workspace)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("[UNSAFE_ROOT] _workspace", result.stdout + result.stderr)

    def test_broken_workspace_root_symlink_is_rejected_without_following_it(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            root.mkdir()
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            workspace = root / "_workspace"
            workspace.symlink_to(Path(directory) / "missing", target_is_directory=True)

            result = self.run_validator(root, workspace_root=workspace)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("[UNSAFE_ROOT] _workspace", result.stdout + result.stderr)

    def test_workspace_root_outside_repository_is_rejected_without_scanning_it(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            root.mkdir()
            (root / "README.md").write_text("fixture\n", encoding="utf-8")
            self.initialize_fixture_repository(root)
            outside = Path(directory) / "outside"
            outside.mkdir()
            outside_marker = "outside-secret-must-never-appear"
            (outside / "token.txt").write_text(
                f"token={outside_marker}\n", encoding="utf-8"
            )

            result = self.run_validator(root, workspace_root=outside)

            self.assertNotEqual(0, result.returncode)
            output = result.stdout + result.stderr
            self.assertIn("[WORKSPACE_ROOT_SCOPE] _workspace", output)
            self.assertNotIn(outside_marker, output)

    def test_plain_workspace_root_is_rejected_without_action_verb_allowlist(
        self,
    ) -> None:
        for verb in ("Produce", "Put", "Export", "Archive"):
            with self.subTest(verb=verb), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                skill = root / "docs/skill.md"
                skill.parent.mkdir(parents=True)
                skill.write_text(
                    f"{verb} the current report in `_workspace/`.\n",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("docs/skill.md", result.stdout + result.stderr)

    def test_bare_workspace_root_is_rejected_without_action_verb_allowlist(
        self,
    ) -> None:
        for verb in ("Produce", "Put", "Export", "Archive"):
            with self.subTest(verb=verb), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                skill = root / "docs/skill.md"
                skill.parent.mkdir(parents=True)
                skill.write_text(
                    f"{verb} the current report in `_workspace`.\n",
                    encoding="utf-8",
                )
                self.initialize_fixture_repository(root)

                result = self.run_validator(root)

                self.assertNotEqual(0, result.returncode)
                self.assertIn("docs/skill.md", result.stdout + result.stderr)

    def test_archive_body_records_are_rejected_from_the_current_tree(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            relative = "docs/98.archive/changes/chg-1001-legacy/plan.md"
            document = root / relative
            document.parent.mkdir(parents=True)
            document.write_text(
                "Historical command: write `_workspace/legacy/result.json`.\n",
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn("[TRACKED_TOPOLOGY]", result.stdout + result.stderr)

    def test_archive_subtree_exclusion_does_not_match_prefix_siblings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            relative = "docs/98.archive-current/changes/chg-0001/plan.md"
            document = root / relative
            document.parent.mkdir(parents=True)
            document.write_text(
                "Current command: write `_workspace/legacy/result.json`.\n",
                encoding="utf-8",
            )
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)

            self.assertNotEqual(0, result.returncode)
            self.assertIn(relative, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
