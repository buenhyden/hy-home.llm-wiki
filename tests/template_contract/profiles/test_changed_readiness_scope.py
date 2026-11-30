#!/usr/bin/env python3
"""A changed-impact readiness run checks only the Spec packages it changed.

The full and release profiles still read the whole corpus; a PR that touches
one package must not fail on another package it never changed.
"""

from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/validation"))
sys.path.insert(0, str(ROOT / "scripts/lib"))

import profiles  # noqa: E402
import readiness  # noqa: E402
import spec_evidence  # noqa: E402


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


class ChangedReadinessScopeTests(unittest.TestCase):
    def test_changed_packages_cover_tracked_and_untracked_package_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q", "-b", "main")
            for package in ("0001-one", "0002-two"):
                (root / "docs/03.specs" / package).mkdir(parents=True)
                (root / "docs/03.specs" / package / "spec.md").write_text("a\n")
            (root / "README.md").write_text("a\n")
            git(root, "add", "--all")
            git(root, "commit", "-q", "-m", "base")
            base = git(root, "rev-parse", "HEAD")
            (root / "docs/03.specs/0001-one/spec.md").write_text("b\n")
            (root / "docs/03.specs/0003-new/tasks").mkdir(parents=True)
            (root / "docs/03.specs/0003-new/tasks/tsk-0001-x.md").write_text("c\n")
            (root / "README.md").write_text("b\n")
            self.assertEqual(
                {"0001-one", "0003-new"},
                readiness.changed_spec_packages(base, root),
            )
            self.assertIsNone(readiness.changed_spec_packages("0" * 40, root))
            with mock.patch.object(readiness.subprocess, "run", side_effect=OSError):
                self.assertIsNone(readiness.changed_spec_packages(base, root))

    def test_scoped_package_checks_skip_unchanged_packages(self) -> None:
        package = sorted(ROOT.glob("docs/03.specs/*/spec.md"))[-1].parent
        selected = package.name
        with (
            mock.patch.object(
                spec_evidence, "spec_traceability_findings", return_value=[]
            ) as traced,
            mock.patch.object(
                spec_evidence, "package_work_unit_findings", return_value=[]
            ) as units,
        ):
            spec_evidence.validate_spec_traceability_coherence({selected})
        self.assertEqual(
            [package / "spec.md"],
            [call.args[0] for call in units.call_args_list],
        )
        self.assertEqual(1, traced.call_count)
        with (
            mock.patch.object(
                spec_evidence,
                "completed_package_plans",
                return_value=[
                    package / "plan.md",
                    ROOT / "docs/03.specs/9997-unselected/plan.md",
                ],
            ),
            mock.patch.object(
                spec_evidence, "promotion_findings", return_value=[]
            ) as promoted,
        ):
            spec_evidence.validate_spec_package_promotion({selected})
        self.assertEqual(
            [package / "plan.md"],
            [call.args[0] for call in promoted.call_args_list],
        )

    def test_changed_profile_hands_its_base_to_readiness(self) -> None:
        base = "a" * 40
        with mock.patch.object(profiles, "_run_command", return_value=0) as command:
            profiles.run_member("doc-readiness", stdin=io.BytesIO(), base=base)
        self.assertEqual(("--base", base), tuple(command.call_args.args[0][-2:]))


if __name__ == "__main__":
    unittest.main()
