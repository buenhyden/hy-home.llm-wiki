#!/usr/bin/env python3
"""Verify each profile member has one owner and the membership stays exact."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

import yaml

from tests.template_contract.support.profile_support import *  # noqa: F401,F403


class ProfileMembershipTests(unittest.TestCase):
    def test_release_owns_strict_distribution_once(self) -> None:
        owner = profile_owner()
        self.assertIn("template-distribution-strict", owner.PROFILES["release"])
        self.assertNotIn("template-distribution", owner.PROFILES["release"])
        self.assertEqual(
            (
                "python3",
                "scripts/validation/workspace.py",
                "template-distribution",
                "--strict",
            ),
            owner.LEAVES["template-distribution-strict"].argv,
        )
        self.assertEqual(
            1, owner.PROFILES["release"].count("template-distribution-strict")
        )

    def test_profile_registry_has_required_names_owners_and_no_recursion(self) -> None:
        owner = profile_owner()
        self.assertLessEqual(
            {"fast", "task", "full", "release", "lint-format"},
            set(owner.PROFILES),
        )

        leaves = set(owner.LEAVES)
        for profile, members in owner.PROFILES.items():
            with self.subTest(profile=profile):
                self.assertEqual(len(members), len(set(members)))
                self.assertEqual(set(), set(owner.PROFILES) & set(members))
                for member in members:
                    self.assertIn(member, leaves)
        self.assertEqual(
            leaves,
            {member for members in owner.PROFILES.values() for member in members},
        )

    def test_contract_tests_use_the_hybrid_template_contract_root(self) -> None:
        self.assertEqual(
            (
                "python3",
                "-m",
                "unittest",
                "discover",
                "--start-directory",
                "tests/template_contract",
                "--top-level-directory",
                ".",
                "--pattern",
                "test_*.py",
            ),
            profile_owner().LEAVES["contract-tests"].argv,
        )

    def test_workspace_members_have_one_owner_and_direct_dispatch(self) -> None:
        self.assertTrue(WORKSPACE_OWNER.is_file())
        commands = {
            "workspace-paths": "paths",
            "script-inventory": "script-inventory",
            "version-drift": "version-drift",
            "container-validation": "containers",
            "example-admissions": "example-admissions",
        }
        for member, command in commands.items():
            with self.subTest(member=member):
                self.assertEqual(
                    ("python3", "scripts/validation/workspace.py", command),
                    profile_owner().LEAVES[member].argv,
                )
        leaf = profile_owner().LEAVES["template-distribution"]
        self.assertEqual(
            ("python3", "scripts/validation/workspace.py", "template-distribution"),
            leaf.argv,
        )
        self.assertTrue(leaf.template_only)
        for member, candidate in profile_owner().LEAVES.items():
            with self.subTest(member=member):
                self.assertFalse(hasattr(candidate, "condition"))

    def test_readiness_members_have_one_owner_and_direct_dispatch(self) -> None:
        self.assertTrue(READINESS_OWNER.is_file())
        owner = profile_owner()
        commands = {
            "doc-readiness": ("doc-readiness",),
            "design-initialization": ("design-initialization",),
        }
        for member, arguments in commands.items():
            with self.subTest(member=member):
                self.assertEqual(
                    ("python3", "scripts/validation/readiness.py", *arguments),
                    owner.LEAVES[member].argv,
                )

    def test_delivery_members_have_one_owner_and_direct_dispatch(self) -> None:
        self.assertTrue(DELIVERY_OWNER.is_file())
        owner = profile_owner()
        commands = {
            "github-workflows": "workflows",
            "github-metadata": "metadata",
        }
        for member, command in commands.items():
            with self.subTest(member=member):
                self.assertEqual(
                    ("python3", "scripts/validation/delivery.py", command),
                    owner.LEAVES[member].argv,
                )

    def test_security_members_have_one_owner_and_direct_dispatch(self) -> None:
        self.assertTrue(SECURITY_OWNER.is_file())
        owner = profile_owner()
        for member in ("dependency-audit", "secret-scan"):
            with self.subTest(member=member):
                self.assertEqual(
                    ("python3", "scripts/validation/security.py", member),
                    owner.LEAVES[member].argv,
                )

    def test_strict_derived_uses_delivery_owner(self) -> None:
        source = (ROOT / "scripts/validation/validate-derived-activation.sh").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            'python3 "$REPO_ROOT/scripts/validation/delivery.py" metadata --strict-derived',
            source,
        )

    def test_delivery_metadata_preserves_cwd_independent_execution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, str(DELIVERY_OWNER), "metadata"],
                cwd=directory,
                text=True,
                capture_output=True,
                check=False,
            )

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertEqual("GitHub metadata validation passed.\n", result.stdout)
        self.assertEqual("", result.stderr)

    def test_delivery_workflows_preserve_cwd_independent_execution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, str(DELIVERY_OWNER), "workflows"],
                cwd=directory,
                text=True,
                capture_output=True,
                check=False,
            )

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertEqual(
            "GitHub workflow governance validation passed "
            f"({len(tuple((ROOT / '.github/workflows').glob('*.yml')))} workflows).\n",
            result.stdout,
        )
        self.assertEqual("", result.stderr)

    def test_workflow_resource_checks_are_root_anchored_and_repo_relative(
        self,
    ) -> None:
        delivery = runpy.run_path(
            str(DELIVERY_OWNER),
            run_name="delivery_root_boundary_under_test",
        )
        roles = delivery["workflow_roles"]
        # `repository_path` resolves against the scan module's ROOT, so the
        # fixture root is installed there rather than in the caller's globals.
        scan = delivery["delivery_scan"]
        workflow_data = {
            path.relative_to(ROOT): yaml.safe_load(path.read_text(encoding="utf-8"))
            for path in sorted((ROOT / ".github/workflows").glob("*.yml"))
        }
        resources = {
            script_ref
            for data in workflow_data.values()
            for script_ref in scan.SCRIPT_REF_RE.findall(roles.workflow_run_text(data))
        } | {
            roles.VERSIONED_RELEASE_HELPER,
            roles.COVERAGE_CHECK,
            "scripts/lib/stack-discovery.sh",
        }
        cases = {
            roles.VERSIONED_RELEASE_HELPER: (
                ".github/workflows/release.yml: missing helper "
                "`scripts/setup/versioned-release.py`"
            ),
            roles.COVERAGE_CHECK: (
                ".github/checks/check-coverage.sh: coverage check script is missing"
            ),
        }

        for missing, diagnostic in cases.items():
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as temp:
                container = Path(temp)
                fixture_root = container / "fixture"
                outside = container / "outside"
                outside.mkdir()
                shutil.copytree(
                    ROOT / ".github/workflows",
                    fixture_root / ".github/workflows",
                )
                for relative in resources - {missing}:
                    source = ROOT / relative
                    target = fixture_root / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)

                previous_root = scan.ROOT
                scan.ROOT = fixture_root
                previous_cwd = Path.cwd()
                output = io.StringIO()
                try:
                    os.chdir(outside)
                    with contextlib.redirect_stdout(output):
                        result = delivery["run_workflows"]()
                finally:
                    os.chdir(previous_cwd)
                    scan.ROOT = previous_root

                self.assertEqual(1, result, output.getvalue())
                self.assertIn(diagnostic, output.getvalue())

    def test_readiness_consumers_share_registered_task_evidence_evaluation(
        self,
    ) -> None:
        evidence = runpy.run_path(
            str(ROOT / "scripts/validation/spec_evidence.py"),
            run_name="shared_tdd_evidence_under_test",
        )
        evaluate = evidence["evaluate_task_tdd_evidence"]

        def task(kind: str) -> str:
            from tests.template_contract.profiles.test_readiness_commands import (
                TddCoverageSummaryTests,
            )

            with tempfile.TemporaryDirectory() as directory:
                path = (
                    Path(directory)
                    / "docs/03.specs/0001-fixture/tasks/tsk-0001-fixture.md"
                )
                TddCoverageSummaryTests.write_task(path, task_id="TSK-0001", kind=kind)
                return path.read_text(encoding="utf-8")

        accepted = evaluate("fixture.md", task("behavior"))
        rejected = evaluate("fixture.md", task("unknown"))
        self.assertTrue(accepted[0].has_evidence)
        self.assertFalse(rejected[0].has_evidence)
        self.assertIn("unknown Change kind", rejected[0].issues[0])

        duplicate_text = task("behavior").replace(
            "| `Change kind` | `behavior` | Quality Standards |",
            "| `Change kind` | `behavior` | Quality Standards |\n"
            "| Change kind | mechanical | Quality Standards |",
        )

        duplicate = evaluate("fixture.md", duplicate_text)
        self.assertFalse(duplicate[0].has_evidence)
        self.assertIn("exactly one Change kind row", duplicate[0].issues[0])

    def test_no_profile_member_is_itself_a_profile(self) -> None:
        """A member that starts another profile makes composition recursive.

        The existing duplicate check only rejects a profile listing its own
        name. That passes while `full` lists `docs`, which lists
        `governance-links`, so the suite a caller gets depends on a graph rather
        than on one list.
        """
        profiles = set(profile_owner().PROFILES)
        for profile in sorted(profiles):
            with self.subTest(profile=profile):
                members = profile_members(profile)
                self.assertEqual(len(members), len(set(members)))
                self.assertEqual(set(), profiles & set(members))

    def test_python_owner_dispatches_every_member_exactly_once(self) -> None:
        owner = profile_owner()
        members = {member for profile in owner.PROFILES.values() for member in profile}
        self.assertEqual(members, set(owner.LEAVES))

    def test_security_members_keep_frozen_order_and_owner_dispatch(self) -> None:
        """The task and full profiles retain the repository-wide security owner."""

        owner = profile_owner()
        fast = list(owner.PROFILES["fast"])
        task = list(owner.PROFILES["task"])
        full = list(owner.PROFILES["full"])
        self.assertNotIn("secret-scan", fast)
        self.assertIn("secret-scan", task)
        self.assertIn("secret-scan", full)
        self.assertIn("dependency-audit", full)
        for member in ("secret-scan", "dependency-audit"):
            self.assertEqual(
                ("python3", "scripts/validation/security.py", member),
                owner.LEAVES[member].argv,
            )

    def test_ws_usage_errors_are_cwd_independent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                ["bash", str(WS), "validate", "--profile", "unknown"],
                cwd=directory,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(2, result.returncode, result.stdout + result.stderr)
        self.assertEqual("ERROR: unknown validation profile\n", result.stderr)
        self.assertNotIn("validation profile:", result.stdout)


if __name__ == "__main__":
    unittest.main()
