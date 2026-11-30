"""Public lint and format behavior across local, PR, and release phases."""

from __future__ import annotations

import contextlib
import copy
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/validation"))
import cli  # noqa: E402
import profiles  # noqa: E402
import validation_impact as impact  # noqa: E402
import workflow_roles  # noqa: E402

SPEC_TEXT = (
    '---\ntitle: "Fixture"\nversion: "1.0.0"\ntype: "sdlc/spec"\n'
    'status: "draft"\nowner: "Fixture"\nupdated: "2026-10-06"\n'
    'layer: "specs"\nartifact_id: "SPEC-0999"\n---\n# Fixture\n'
)
DOCUMENT_CONTENT = {
    "document-contract-all",
    "lifecycle-corpus",
    "lifecycle-transitions",
}
LINT_FORMAT = {
    "tracked-markdown-lint",
    "yaml-lint",
    "shell-lint",
    "code-style",
    "python-format-check",
    "prettier-format-check",
}


def git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ("git", "-C", str(root), *arguments),
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def commit(root: Path) -> str:
    git(root, "add", ".")
    git(
        root,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "-q",
        "-m",
        "fixture",
    )
    return git(root, "rev-parse", "HEAD")


def pinned_formatter_fixture(root: Path, *, version: str = "3.8.3") -> Path:
    """Supply a deterministic executable with the pinned command interface."""
    shutil.copyfile(ROOT / ".pre-commit-config.yaml", root / ".pre-commit-config.yaml")
    shutil.copyfile(ROOT / ".prettierignore", root / ".prettierignore")
    binary_dir = root / "bin"
    binary_dir.mkdir()
    executable = binary_dir / "prettier"
    executable.write_text(
        "#!/usr/bin/env python3\n"
        "import json, pathlib, sys\n"
        "if sys.argv[1:] == ['--version']:\n"
        f"    print({version!r})\n"
        "    raise SystemExit(0)\n"
        "ignored = set()\n"
        "for line in pathlib.Path('.prettierignore').read_text().splitlines():\n"
        "    if line and not line.startswith('#'):\n        ignored.add(line)\n"
        "if sys.argv[1:2] == ['--file-info']:\n"
        "    item = sys.argv[2]\n"
        "    excluded = item in ignored or item.startswith(\n"
        "        'docs/98.archive/completed/'\n"
        "    )\n"
        "    print(json.dumps({\n"
        "        'ignored': excluded,\n"
        "        'inferredParser': None if excluded else 'json',\n"
        "    }))\n"
        "    raise SystemExit(0)\n"
        "if sys.argv[1:3] != ['--check', '--']:\n    raise SystemExit(97)\n"
        "pathlib.Path('prettier-invocations.txt').write_text('\\n'.join(sys.argv[3:]))\n"
        "for item in sys.argv[3:]:\n"
        "    if item in ignored:\n        continue\n"
        "    path = pathlib.Path(item)\n"
        "    if path.suffix == '.json':\n"
        "        try:\n            value = json.loads(path.read_text())\n"
        "        except (ValueError, OSError):\n            raise SystemExit(1)\n"
        "        if path.read_text() != json.dumps(value, indent=2) + '\\n':\n"
        "            raise SystemExit(1)\n"
        "raise SystemExit(0)\n",
        encoding="utf-8",
    )
    executable.chmod(0o755)
    return binary_dir


class LintFormatPhaseTests(unittest.TestCase):
    def test_ordinary_document_pr_selects_local_style_and_markdown_lint(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / "docs/99.templates/registry.json", registry)
            path = root / "docs/03.specs/0999-fixture/spec.md"
            path.parent.mkdir(parents=True)
            path.write_text(SPEC_TEXT, encoding="utf-8")
            commit(root)
            path.write_text(SPEC_TEXT + "changed\n", encoding="utf-8")
            with patch.object(
                impact.profiles,
                "load_identity",
                return_value=SimpleNamespace(workspace_mode="template"),
            ):
                plan = impact.select_impact("HEAD", root=root, stage="pr")
            self.assertEqual(
                DOCUMENT_CONTENT | {"tracked-markdown-lint", "code-style"},
                set(plan.members),
            )
            self.assertNotIn("cross-links", plan.members)
            self.assertNotIn("contract-tests", plan.members)
            self.assertTrue(plan.ordinary_document_only)

    def test_clean_checkout_reports_committed_whitespace_from_valid_base(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            subject = root / "subject.md"
            subject.write_text("clean\n", encoding="utf-8")
            base = commit(root)
            subject.write_text("committed trailing space   \n", encoding="utf-8")
            commit(root)
            before = (subject.read_bytes(), git(root, "status", "--porcelain=v1"))
            result = subprocess.run(
                (
                    "bash",
                    str(ROOT / "scripts/validation/validate-code-style.sh"),
                    "--base",
                    base,
                ),
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(
                before, (subject.read_bytes(), git(root, "status", "--porcelain=v1"))
            )

    def test_clean_checkout_clean_commit_passes_without_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            subject = root / "subject.md"
            subject.write_text("baseline\n", encoding="utf-8")
            base = commit(root)
            subject.write_text("clean edit\n", encoding="utf-8")
            commit(root)
            before = subject.read_bytes()
            result = subprocess.run(
                (
                    "bash",
                    str(ROOT / "scripts/validation/validate-code-style.sh"),
                    "--base",
                    base,
                ),
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(before, subject.read_bytes())

    def test_committed_style_check_ignores_foreign_git_environment(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "local"
            root.mkdir()
            git(root, "init", "-q")
            subject = root / "subject.md"
            subject.write_text("clean\n", encoding="utf-8")
            base = commit(root)
            foreign = parent / "foreign"
            subprocess.run(
                ("git", "clone", "-q", str(root), str(foreign)),
                check=True,
                capture_output=True,
            )
            subject.write_text("committed trailing space   \n", encoding="utf-8")
            commit(root)
            result = subprocess.run(
                (
                    "bash",
                    str(ROOT / "scripts/validation/validate-code-style.sh"),
                    "--base",
                    base,
                ),
                cwd=root,
                env={
                    **os.environ,
                    "GIT_DIR": str(foreign / ".git"),
                    "GIT_WORK_TREE": str(root),
                },
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)

    def test_pr_execution_uses_resolved_base_for_selected_style(self) -> None:
        resolved = "a" * 40
        plan = SimpleNamespace(
            base="HEAD",
            resolved_base=resolved,
            input="worktree",
            changed_paths=("docs/03.specs/0999-fixture/spec.md",),
            members=("code-style",),
            reasons=("fixture",),
            required_tools=(),
            fallback_profile=None,
        )
        with (
            patch.object(cli, "select_impact", return_value=plan),
            patch.object(cli.profiles, "check_selected_prerequisites", return_value=0),
            patch.object(
                cli.profiles, "run_selected_members", return_value=0
            ) as runner,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(
                0, cli.main(["--profile", "changed", "--base", "HEAD", "--stage", "pr"])
            )
        self.assertEqual(resolved, runner.call_args.kwargs["base"])

    def test_lint_format_rejects_unvalidated_base_before_tools_or_runner(self) -> None:
        with (
            patch.object(cli.profiles, "check_prerequisites") as prerequisite,
            patch.object(cli.profiles, "run_profile") as runner,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertNotEqual(
                0, cli.main(["--profile", "lint-format", "--base", "not-a-commit"])
            )
        prerequisite.assert_not_called()
        runner.assert_not_called()

    def test_lint_format_profile_has_only_read_only_phase_leaves(self) -> None:
        self.assertEqual(LINT_FORMAT, set(profiles.PROFILES["lint-format"]))
        self.assertIn("prettier-format-check", profiles.LEAVES)

    def test_missing_selected_prettier_is_unavailable_before_execution(self) -> None:
        with patch.object(
            profiles.shutil,
            "which",
            side_effect=lambda name: None if name == "prettier" else "/usr/bin/" + name,
        ):
            self.assertEqual(
                1,
                profiles.check_selected_prerequisites(
                    ("prettier-format-check",), root=ROOT
                ),
            )

    def test_wrong_prettier_version_is_unavailable_before_execution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary_dir = pinned_formatter_fixture(root, version="9.0.0")
            with patch.dict(os.environ, {"PATH": f"{binary_dir}:{os.environ['PATH']}"}):
                self.assertEqual(
                    1,
                    profiles.check_selected_prerequisites(
                        ("prettier-format-check",), root=root
                    ),
                )

    def test_prettier_check_does_not_change_a_misformatted_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            subject = root / "subject.json"
            subject.write_text('{"a":1}\n', encoding="utf-8")
            binary_dir = pinned_formatter_fixture(root)
            commit(root)
            before = subject.read_bytes()
            with (
                patch.dict(os.environ, {"PATH": f"{binary_dir}:{os.environ['PATH']}"}),
                open(os.devnull, "rb") as stream,
            ):
                self.assertEqual(
                    0,
                    profiles.check_selected_prerequisites(
                        ("prettier-format-check",), root=root
                    ),
                )
                result = profiles.run_member(
                    "prettier-format-check", root=root, stdin=stream
                )
            self.assertNotEqual(0, result)
            self.assertEqual(before, subject.read_bytes())

            self.assertIn(
                "subject.json", (root / "prettier-invocations.txt").read_text()
            )

    def test_prettier_ignores_fixture_and_rejects_ordinary_invalid_json(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            binary_dir = pinned_formatter_fixture(root)
            fixture = root / (
                "tests/template_contract/fixtures/document-contracts/"
                "registry-duplicate-json-key.invalid.json"
            )
            fixture.parent.mkdir(parents=True)
            fixture.write_text("{ bad fixture }\n", encoding="utf-8")
            archived = root / "docs/98.archive/completed/archived.json"
            archived.parent.mkdir(parents=True)
            archived.write_text("{ frozen archive }\n", encoding="utf-8")
            commit(root)
            with (
                patch.dict(os.environ, {"PATH": f"{binary_dir}:{os.environ['PATH']}"}),
                open(os.devnull, "rb") as stream,
            ):
                self.assertEqual(
                    0,
                    profiles.run_member(
                        "prettier-format-check", root=root, stdin=stream
                    ),
                )
                self.assertFalse((root / "prettier-invocations.txt").exists())
                ordinary = root / "ordinary.json"
                ordinary.write_text("{ malformed }\n", encoding="utf-8")
                commit(root)
                self.assertNotEqual(
                    0,
                    profiles.run_member(
                        "prettier-format-check", root=root, stdin=stream
                    ),
                )
                self.assertIn(
                    "ordinary.json", (root / "prettier-invocations.txt").read_text()
                )
                self.assertNotIn(
                    "archived.json", (root / "prettier-invocations.txt").read_text()
                )

    def test_all_ignored_prettier_candidates_report_not_applicable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            binary_dir = pinned_formatter_fixture(root)
            fixture = root / (
                "tests/template_contract/fixtures/document-contracts/"
                "registry-duplicate-json-key.invalid.json"
            )
            fixture.parent.mkdir(parents=True)
            fixture.write_text("{ deliberately malformed }\n", encoding="utf-8")
            commit(root)
            output = io.StringIO()
            with (
                patch.dict(os.environ, {"PATH": f"{binary_dir}:{os.environ['PATH']}"}),
                open(os.devnull, "rb") as stream,
                contextlib.redirect_stdout(output),
            ):
                self.assertEqual(
                    0,
                    profiles.run_member(
                        "prettier-format-check", root=root, stdin=stream
                    ),
                )
            self.assertIn("not-applicable", output.getvalue())
            self.assertFalse((root / "prettier-invocations.txt").exists())

    def test_release_publish_requires_lint_profile_before_helper(self) -> None:
        directory = ROOT / ".github/workflows"
        workflows = {
            path.relative_to(ROOT): yaml.safe_load(path.read_text(encoding="utf-8"))
            for path in directory.glob("*.yml")
        }
        release_path = Path(".github/workflows/release.yml")
        self.assertEqual([], workflow_roles.validate_workflow_roles(workflows))
        for mutation in (
            "missing",
            "masked",
            "after-publish",
            "wrong-main",
            "duplicate-lint",
        ):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(workflows)
                steps = changed[release_path]["jobs"]["version-release"]["steps"]
                lint_index = next(
                    index
                    for index, step in enumerate(steps)
                    if "--profile lint-format" in str(step.get("run", ""))
                )
                if mutation == "missing":
                    steps.pop(lint_index)
                elif mutation == "masked":
                    steps[lint_index]["run"] += " || true"
                elif mutation == "after-publish":
                    steps.append(steps.pop(lint_index))
                elif mutation == "duplicate-lint":
                    publish_index = next(
                        index
                        for index, step in enumerate(steps)
                        if step.get("name") == "Publish verified release"
                    )
                    steps.insert(
                        publish_index,
                        {
                            "name": "Check lint and format before publication",
                            "if": "${{ inputs.mode == 'publish' }}",
                            "run": "echo inert",
                        },
                    )
                else:
                    checkout = next(
                        step
                        for step in steps
                        if step.get("name")
                        == "Verify exact main checkout for publication"
                    )
                    checkout["run"] = "echo skipped"
                errors = workflow_roles.validate_workflow_roles(changed)
                self.assertTrue(any("lint-format" in error for error in errors), errors)

    def test_publication_checks_reject_inherited_repository_overrides(self) -> None:
        directory = ROOT / ".github/workflows"
        workflows = {
            path.relative_to(ROOT): yaml.safe_load(path.read_text(encoding="utf-8"))
            for path in directory.glob("*.yml")
        }
        release_path = Path(".github/workflows/release.yml")
        self.assertEqual([], workflow_roles.validate_workflow_roles(workflows))
        for scope in ("workflow", "job", "step"):
            for producer in (
                "Checkout trusted main",
                "Check lint and format before publication",
            ):
                for name, value in (
                    ("PROJECT_TEMPLATE_ROOT", "/tmp/other-checkout"),
                    ("GIT_DIR", "/tmp/other-checkout/.git"),
                ):
                    with self.subTest(scope=scope, producer=producer, name=name):
                        changed = copy.deepcopy(workflows)
                        release = changed[release_path]
                        job = release["jobs"]["version-release"]
                        if scope == "workflow":
                            target = release
                        elif scope == "job":
                            target = job
                        else:
                            target = next(
                                step
                                for step in job["steps"]
                                if step.get("name") == producer
                            )
                        target.setdefault("env", {})[name] = value
                        errors = workflow_roles.validate_workflow_roles(changed)
                        self.assertTrue(
                            any("lint-format" in error for error in errors), errors
                        )


if __name__ == "__main__":
    unittest.main()
