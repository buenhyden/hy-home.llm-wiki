#!/usr/bin/env python3
"""Verify the example admission surface."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import unittest

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import (  # noqa: F401
    WorkspacePathTestCase,
    _build_workspace,
    _fixture_inventory,
)


class ExamplesSurfaceTests(unittest.TestCase):
    @staticmethod
    def write_admissions(root: Path, admissions: list[dict[str, object]]) -> None:
        ledger = root / EXAMPLE_ADMISSION_LEDGER.relative_to(ROOT)
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.write_text(
            json.dumps(
                {"schema_version": 1, "admissions": admissions},
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )

    @staticmethod
    def admission(
        path: str,
        *,
        release_behavior: str = "omit",
    ) -> dict[str, object]:
        return {
            "path": path,
            "status": "non-authoritative",
            "stack_scope": ["fixture"],
            "validation_boundary": "admission-contract-only",
            "release_behavior": release_behavior,
            "active_project_discovery": False,
        }

    def run_admission_validator(
        self,
        root: Path,
        *,
        surface: str = "tracked",
    ) -> subprocess.CompletedProcess[str]:
        return run(
            [
                "python3",
                str(root / EXAMPLE_ADMISSION_VALIDATOR.relative_to(ROOT)),
                "example-admissions",
                "--root",
                str(root),
                "--surface",
                surface,
            ],
            cwd=root,
        )

    def test_tracked_ungoverned_example_and_symlink_are_rejected(self) -> None:
        for entry_kind in ("file", "symlink"):
            with (
                self.subTest(entry_kind=entry_kind),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory) / "fixture"
                copy_workspace(root)
                example = root / "examples/ungoverned/README.md"
                example.parent.mkdir(parents=True)
                if entry_kind == "file":
                    example.write_text("# Ungoverned\n", encoding="utf-8")
                else:
                    target = root / "outside.md"
                    target.write_text("outside\n", encoding="utf-8")
                    example.symlink_to(target)
                add_paths = ["examples"]
                if (root / "outside.md").exists():
                    add_paths.append("outside.md")
                subprocess.run(["git", "add", "--", *add_paths], cwd=root, check=True)

                result = self.run_admission_validator(root)

                self.assertNotEqual(0, result.returncode)
                output = result.stdout + result.stderr
                expected = "SYMLINK" if entry_kind == "symlink" else "UNADMITTED"
                self.assertIn(expected, output)

    def test_ledger_rejects_missing_decisions_unnormalized_and_overlapping_roots(
        self,
    ) -> None:
        cases = {
            "missing decision": [
                {
                    key: value
                    for key, value in self.admission("examples/fixture").items()
                    if key != "validation_boundary"
                }
            ],
            "unnormalized": [self.admission("examples/a/../fixture")],
            "overlapping": [
                self.admission("examples/fixture"),
                self.admission("examples/fixture/nested"),
            ],
            "active discovery": [
                {
                    **self.admission("examples/fixture"),
                    "active_project_discovery": True,
                }
            ],
            "unwired validation boundary": [
                {
                    **self.admission("examples/fixture"),
                    "validation_boundary": "explicit-example-checks",
                }
            ],
        }
        for label, admissions in cases.items():
            with (
                self.subTest(label=label),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory) / "fixture"
                copy_workspace(root)
                self.write_admissions(root, admissions)

                result = self.run_admission_validator(root)

                self.assertNotEqual(0, result.returncode)
                output = result.stdout + result.stderr
                self.assertIn("LEDGER", output)
                self.assertIn(
                    EXAMPLE_ADMISSION_LEDGER.relative_to(ROOT).as_posix(),
                    output,
                )

    def test_ledger_and_example_paths_reject_symlink_components(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            ledger = root / EXAMPLE_ADMISSION_LEDGER.relative_to(ROOT)
            outside_ledger = root / "outside-ledger.json"
            outside_ledger.write_text(
                '{"schema_version":1,"admissions":[]}\n',
                encoding="utf-8",
            )
            ledger.unlink()
            ledger.symlink_to(outside_ledger)

            ledger_result = self.run_admission_validator(
                root,
                surface="filesystem",
            )

            self.assertNotEqual(0, ledger_result.returncode)
            ledger_output = ledger_result.stdout + ledger_result.stderr
            self.assertIn("LEDGER_PATH", ledger_output)
            self.assertIn(
                EXAMPLE_ADMISSION_LEDGER.relative_to(ROOT).as_posix(),
                ledger_output,
            )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            self.write_admissions(root, [self.admission("examples/fixture")])
            outside = root / "outside-example"
            outside.mkdir()
            (outside / "README.md").write_text("outside\n", encoding="utf-8")
            (root / "examples").mkdir()
            (root / "examples/fixture").symlink_to(
                outside,
                target_is_directory=True,
            )

            example_result = self.run_admission_validator(
                root,
                surface="filesystem",
            )

            self.assertNotEqual(0, example_result.returncode)
            self.assertIn("SYMLINK", example_result.stdout + example_result.stderr)

    def test_release_preview_follows_governed_include_and_omit_decisions(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            self.write_admissions(
                root,
                [
                    self.admission(
                        "examples/included-reference",
                        release_behavior="include",
                    ),
                    self.admission("examples/dev-only-reference"),
                ],
            )
            included = root / "examples/included-reference/README.md"
            omitted = root / "examples/dev-only-reference/README.md"
            included.parent.mkdir(parents=True)
            omitted.parent.mkdir(parents=True)
            included.write_text("# Included reference\n", encoding="utf-8")
            omitted.write_text("# Dev-only reference\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "commit",
                    "-q",
                    "-m",
                    "add governed examples",
                ],
                cwd=root,
                check=True,
            )

            dry_run = run(
                [
                    "bash",
                    "scripts/setup/prepare-release-template.sh",
                    "--dry-run",
                    "--output-dir",
                    "_workspace/repo-support/previews/release-template",
                ],
                cwd=root,
            )

            self.assertEqual(
                0,
                dry_run.returncode,
                dry_run.stdout + dry_run.stderr,
            )
            self.assertIn(
                "  - examples/dev-only-reference/",
                dry_run.stdout,
            )
            self.assertNotIn(
                "  - examples/included-reference/",
                dry_run.stdout,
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

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            preview = root / "_workspace/repo-support/previews/release-template"
            self.assertTrue(
                (preview / included.relative_to(root)).is_file(),
                result.stdout + result.stderr,
            )
            self.assertFalse((preview / omitted.relative_to(root)).exists())

    def test_release_preview_propagates_omission_inventory_failure(self) -> None:
        for dry_run in (True, False):
            with (
                self.subTest(dry_run=dry_run),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory) / "fixture"
                copy_workspace(root)
                validator = root / EXAMPLE_ADMISSION_VALIDATOR.relative_to(ROOT)
                validator.write_text(
                    "#!/usr/bin/env python3\n"
                    "import sys\n"
                    "if '--print-release-omissions' in sys.argv:\n"
                    "    print('forced omission-list failure', file=sys.stderr)\n"
                    "    raise SystemExit(73)\n"
                    "print('Example admission validation passed.')\n",
                    encoding="utf-8",
                )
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

                self.assertNotEqual(0, result.returncode)
                output = result.stdout + result.stderr
                self.assertIn("forced omission-list failure", output)
                self.assertNotIn("Dry run complete", output)
                self.assertNotIn("Release-template preview ready", output)
                self.assertFalse(
                    (
                        root / "_workspace/repo-support/previews/release-template"
                    ).exists()
                )

    def test_release_preview_rejects_an_ungoverned_tracked_example(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            example = root / "examples/ungoverned/README.md"
            example.parent.mkdir(parents=True)
            example.write_text("# Ungoverned\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(
                [
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "commit",
                    "-q",
                    "-m",
                    "add ungoverned example",
                ],
                cwd=root,
                check=True,
            )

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

            self.assertNotEqual(0, result.returncode)
            self.assertIn("UNADMITTED", result.stdout + result.stderr)

    def test_admitted_examples_remain_outside_shell_and_python_stack_discovery(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "fixture"
            copy_workspace(root)
            self.write_admissions(
                root,
                [self.admission("examples/stack-reference")],
            )
            (root / "examples/stack-reference").mkdir(parents=True)
            (root / "examples/stack-reference/package.json").write_text(
                '{"name":"example"}\n',
                encoding="utf-8",
            )
            (root / "active-app").mkdir()
            (root / "active-app/package.json").write_text(
                '{"name":"active"}\n',
                encoding="utf-8",
            )
            shell = run(
                [
                    "bash",
                    "-c",
                    "source scripts/lib/stack-discovery.sh; "
                    'stack_discovery_find_stack_manifests "$1"',
                    "--",
                    str(root),
                ],
                cwd=root,
            )
            self.assertEqual(0, shell.returncode, shell.stdout + shell.stderr)
            self.assertIn("active-app/package.json", shell.stdout)
            self.assertNotIn("examples/", shell.stdout)

            module = load_module(
                root / "scripts/lib/stack_discovery.py",
                "stack_discovery_example_admission_fixture",
            )
            python_paths = [
                path.relative_to(root).as_posix()
                for path in module.active_stack_manifests(root)
            ]
            self.assertIn("active-app/package.json", python_paths)
            self.assertFalse(any(path.startswith("examples/") for path in python_paths))


if __name__ == "__main__":
    unittest.main()
