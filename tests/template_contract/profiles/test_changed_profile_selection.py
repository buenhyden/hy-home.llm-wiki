"""Impact selection is based on real staged, unstaged and untracked Git paths."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/validation"))
import validation_impact as impact  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts/lib"))
import stack_discovery  # noqa: E402
from task_proof import _origin_github_repository  # noqa: E402

DOCUMENT_MEMBERS = (
    "document-contract-all",
    "cross-links",
    "lifecycle-corpus",
    "lifecycle-transitions",
)
SPEC_TEXT = (
    '---\ntitle: "Fixture"\nversion: "1.0.0"\ntype: "sdlc/spec"\n'
    'status: "draft"\nowner: "Fixture"\nupdated: "2026-10-06"\n'
    'layer: "specs"\nartifact_id: "SPEC-0999"\n---\n# Fixture\n'
)


def git(root: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        capture_output=True,
        text=True,
    )


def write(root: Path, path: str, content: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


class ChangedProfileSelectionTests(unittest.TestCase):
    def test_prepared_index_preserves_only_validated_github_origin(self) -> None:
        for origin, expected in (
            ("https://github.com/acme/project.git", ("acme", "project")),
            ("git@github.com:acme/project.git", ("acme", "project")),
            (
                "https://user:token@github.com/acme/project.git",  # pragma: allowlist secret; synthetic rejected-origin fixture
                None,
            ),
            ("https://example.invalid/acme/project.git", None),
        ):
            with (
                self.subTest(origin=origin),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                git(root, "init", "-q")
                write(root, "fixture.txt", "initial\n")
                git(root, "add", "fixture.txt")
                git(
                    root,
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "commit",
                    "-qm",
                    "initial",
                )
                git(root, "remote", "add", "origin", origin)
                write(root, "fixture.txt", "staged\n")
                git(root, "add", "fixture.txt")
                with impact.prepared_index(root) as (_, snapshot):
                    self.assertEqual(expected, _origin_github_repository(snapshot))
                self.assertEqual(
                    origin,
                    subprocess.run(
                        [
                            "git",
                            "-C",
                            str(root),
                            "config",
                            "--local",
                            "--get",
                            "remote.origin.url",
                        ],
                        check=True,
                        capture_output=True,
                        text=True,
                    ).stdout.strip(),
                )

    def test_prepared_index_rejects_origin_identity_change_during_validation(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            write(root, "fixture.txt", "initial\n")
            git(root, "add", "fixture.txt")
            git(
                root,
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "-qm",
                "initial",
            )
            git(root, "remote", "add", "origin", "https://github.com/acme/project.git")
            with self.assertRaisesRegex(impact.ImpactError, "origin identity changed"):
                with impact.prepared_index(root):
                    git(
                        root,
                        "remote",
                        "set-url",
                        "origin",
                        "https://github.com/acme/other.git",
                    )

    def test_final_index_style_declares_only_applicable_staged_formatters(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            shutil.copyfile(
                ROOT / ".pre-commit-config.yaml", root / ".pre-commit-config.yaml"
            )
            for name in ("README.md", "app.py", "data.json"):
                write(root, name, "fixture\n")
            git(root, "add", ".")

            def tools(paths: set[str]) -> dict[str, str | None]:
                return {
                    tool.name: tool.version
                    for tool in impact._tools(
                        ("final-index-style",), mode="template", root=root, paths=paths
                    )
                }

            self.assertFalse({"ruff", "prettier"} & tools({"README.md"}).keys())
            self.assertEqual({"ruff": "0.16.6"}, tools({"app.py"}))
            self.assertEqual({"prettier": "3.8.3"}, tools({"data.json"}))
            self.assertEqual(
                {"ruff": "0.16.6", "prettier": "3.8.3"},
                tools({".pre-commit-config.yaml"}),
            )

    def test_nested_examples_and_build_are_active_like_shell_discovery(self) -> None:
        """Only top-level template output roots are excluded from app discovery."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (
                "apps/examples/package.json",
                "apps/build/package.json",
                "examples/package.json",
                "build/package.json",
            ):
                write(root, name, "{}\n")
            shell = subprocess.run(
                [
                    "bash",
                    "-c",
                    'source "$1"; stack_discovery_find_stack_manifests "$2"',
                    "_",
                    str(ROOT / "scripts/lib/stack-discovery.sh"),
                    str(root),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            shell_paths = {
                str(Path(path).relative_to(root)) for path in shell.stdout.splitlines()
            }
            python_paths = {
                str(path.relative_to(root))
                for path in stack_discovery.active_application_manifests(root)
            }
            self.assertEqual(
                {"apps/examples/package.json", "apps/build/package.json"},
                shell_paths,
            )
            self.assertEqual(shell_paths, python_paths)
            self.assertTrue(impact._active_application(root))

    def test_dockerfile_only_does_not_require_application_verification(self) -> None:
        """Container scanning is separate from application tests and coverage."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertFalse(impact._active_application(root))
            write(root, "Dockerfile", "FROM scratch\n")
            self.assertFalse(impact._active_application(root))
            write(root, "package.json", "{}\n")
            self.assertTrue(impact._active_application(root))
            (root / "package.json").unlink()
            write(root, "requirements.txt", "example==1.0\n")
            self.assertTrue(impact._active_application(root))

    def test_selected_tool_requirements_follow_active_stack_manifests(self) -> None:
        """Optional ecosystem tools are selected only for real active inputs."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            members = ("dependency-audit", "container-validation")

            def names() -> set[str]:
                return {
                    tool.name
                    for tool in impact._tools(members, mode="template", root=root)
                }

            absent = names()
            self.assertFalse({"pip-audit", "npm", "corepack", "trivy"} & absent)
            write(root, "requirements.txt", "example==1.0\n")
            write(root, "Dockerfile", "FROM scratch\n")
            python_container = names()
            self.assertIn("pip-audit", python_container)
            self.assertIn("trivy", python_container)
            self.assertNotIn("npm", python_container)
            self.assertNotIn("corepack", python_container)
            write(root, "package.json", "{}\n")
            write(root, "pnpm-lock.yaml", "lockfileVersion: '9.0'\n")
            self.assertIn("corepack", names())
            self.assertNotIn("npm", names())
            write(root, "package-lock.json", "{}\n")
            self.assertIn("npm", names())

    def test_commit_plan_uses_staged_document_even_when_worktree_is_malformed(
        self,
    ) -> None:
        """An unstaged edit must not turn a valid index candidate into a fallback."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            git(root, "branch", "-M", "dev")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / "docs/99.templates/registry.json", registry)
            path = "docs/03.specs/0999-fixture/spec.md"
            write(root, path, SPEC_TEXT)
            git(root, "add", ".")
            git(
                root,
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "-qm",
                "fixture",
            )
            write(root, path, SPEC_TEXT + "staged prose\n")
            git(root, "add", path)
            write(root, path, "broken unstaged frontmatter\n")
            with patch.object(
                impact.profiles,
                "load_identity",
                return_value=SimpleNamespace(workspace_mode="template"),
            ):
                plan = impact.select_impact("HEAD", root=root, stage="commit")
            self.assertEqual("index", plan.input)
            self.assertEqual((path,), plan.changed_paths)
            self.assertTrue(plan.ordinary_document_only)
            self.assertFalse(plan.fallback)
            self.assertEqual(1, plan.members.count("final-index-style"))

    def test_unstaged_registry_edit_does_not_change_commit_classification(self) -> None:
        """The index candidate must use its own document rules."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            git(root, "branch", "-M", "dev")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / "docs/99.templates/registry.json", registry)
            path = "docs/03.specs/0999-fixture/spec.md"
            write(root, path, SPEC_TEXT)
            git(root, "add", ".")
            git(
                root,
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "-qm",
                "fixture",
            )
            write(root, path, SPEC_TEXT + "staged prose\n")
            git(root, "add", path)
            registry.write_text("invalid unstaged registry\n", encoding="utf-8")
            with patch.object(
                impact.profiles,
                "load_identity",
                return_value=SimpleNamespace(workspace_mode="template"),
            ):
                plan = impact.select_impact("HEAD", root=root, stage="commit")
            self.assertEqual("index", plan.input)
            self.assertTrue(plan.ordinary_document_only)
            self.assertFalse(plan.fallback)

    def test_phase_specific_document_selection_includes_pr_lint_and_style(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            git(root, "branch", "-M", "dev")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / "docs/99.templates/registry.json", registry)
            path = "docs/03.specs/0999-fixture/spec.md"
            write(root, path, SPEC_TEXT)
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
            write(root, path, SPEC_TEXT + "changed\n")
            git(root, "add", path)
            with patch.object(
                impact.profiles,
                "load_identity",
                return_value=SimpleNamespace(workspace_mode="template"),
            ):
                author = impact.select_impact("HEAD", root=root, stage="author")
                commit = impact.select_impact("HEAD", root=root, stage="commit")
                pr = impact.select_impact("HEAD", root=root, stage="pr")
            self.assertEqual(
                set(DOCUMENT_MEMBERS) | {"code-style"}, set(author.members)
            )
            self.assertEqual(
                set(DOCUMENT_MEMBERS) | {"final-index-style"}, set(commit.members)
            )
            self.assertEqual(
                set(DOCUMENT_MEMBERS) | {"tracked-markdown-lint", "code-style"},
                set(pr.members),
            )
            self.assertIs(pr.as_dict()["ordinary_document_only"], True)
            self.assertIn(
                ("PyYAML", "required", "6.0.1"),
                {(tool.name, tool.kind, tool.version) for tool in pr.required_tools},
            )
            self.assertIn("cross-links", pr.members)
            with (
                patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}),
                patch.object(
                    impact.profiles,
                    "load_identity",
                    return_value=SimpleNamespace(workspace_mode="template"),
                ),
            ):
                hosted_author = impact.select_impact("HEAD", root=root, stage="author")
            self.assertIn("cross-links", hosted_author.members)
            self.assertFalse(commit.fallback)
            self.assertEqual(6, len(pr.members))
            self.assertFalse(
                {"jsonschema", "rsync"} & {tool.name for tool in commit.required_tools}
            )
            git(root, "branch", "-M", "main")
            with patch.object(
                impact.profiles,
                "load_identity",
                return_value=SimpleNamespace(workspace_mode="template"),
            ):
                main_pr = impact.select_impact("HEAD", root=root, stage="pr")
            self.assertIsNone(main_pr.fallback_profile)
            self.assertEqual(
                set(DOCUMENT_MEMBERS) | {"tracked-markdown-lint", "code-style"},
                set(main_pr.members),
            )
            self.assertIs(main_pr.as_dict()["ordinary_document_only"], True)
            with patch.object(
                impact.profiles,
                "load_identity",
                return_value=SimpleNamespace(workspace_mode="derived"),
            ):
                derived_pr = impact.select_impact("HEAD", root=root, stage="pr")
            self.assertIsNone(derived_pr.fallback_profile)
            self.assertEqual(
                set(DOCUMENT_MEMBERS) | {"tracked-markdown-lint", "code-style"},
                set(derived_pr.members),
            )
            self.assertIs(derived_pr.as_dict()["ordinary_document_only"], True)

    def test_selected_document_checks_require_pinned_yaml_before_execution(
        self,
    ) -> None:
        with patch.object(
            impact.profiles.importlib,
            "import_module",
            side_effect=ImportError("No module named 'yaml'"),
        ):
            self.assertEqual(
                1,
                impact.profiles.check_selected_prerequisites(
                    ("document-contract-all", "lifecycle-corpus")
                ),
            )

    def test_commit_phase_rename_delete_and_untracked_paths_remain_conservative(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            git(root, "branch", "-M", "dev")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / "docs/99.templates/registry.json", registry)
            shutil.copyfile(
                ROOT / ".pre-commit-config.yaml", root / ".pre-commit-config.yaml"
            )
            old = "docs/03.specs/0999-old/spec.md"
            gone = "docs/03.specs/0998-gone/spec.md"
            new = "docs/03.specs/0997-new/spec.md"
            for path in (old, gone):
                write(root, path, SPEC_TEXT)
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
            (root / new).parent.mkdir(parents=True)
            (root / old).rename(root / new)
            (root / gone).unlink()
            git(root, "add", "-A")
            with patch.object(
                impact.profiles,
                "load_identity",
                return_value=SimpleNamespace(workspace_mode="template"),
            ):
                plan = impact.select_impact("HEAD", root=root, stage="commit")
                self.assertFalse(plan.fallback, plan.reasons)
                self.assertEqual({old, gone, new}, set(plan.changed_paths))
                self.assertIn("lifecycle-transitions", plan.members)
                write(root, "scripts/validation/unknown.py", "# unknown impact\n")
                unstaged = impact.select_impact("HEAD", root=root, stage="commit")
                self.assertEqual(set(plan.changed_paths), set(unstaged.changed_paths))
                self.assertFalse(unstaged.fallback)
                git(root, "add", "scripts/validation/unknown.py")
                fallback = impact.select_impact("HEAD", root=root, stage="commit")
                self.assertEqual(1, fallback.members.count("final-index-style"))
                self.assertFalse(
                    {"code-style", "python-format-check", "prettier-format-check"}
                    & set(fallback.members)
                )
                self.assertEqual("full", fallback.fallback_profile)
                self.assertIn("script-inventory", fallback.members)
                self.assertIn("github-workflows", fallback.members)
                self.assertNotIn("contract-tests", fallback.members)
                self.assertNotIn("document-lifecycle-tests", fallback.members)
                self.assertIs(fallback.as_dict()["ordinary_document_only"], False)
                with patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}):
                    hosted_fallback = impact.select_impact(
                        "HEAD", root=root, stage="author"
                    )
                self.assertIn("cross-links", hosted_fallback.members)
                with self.assertRaises(impact.ImpactError):
                    impact.select_impact("missing-ref", root=root, stage="commit")
                git(root, "branch", "-M", "main")
                main = impact.select_impact("HEAD", root=root, stage="commit")
                self.assertEqual("release", main.fallback_profile)
                self.assertIn("template-distribution-strict", main.members)
                self.assertNotIn("contract-tests", main.members)
                self.assertNotIn("secret-scan", main.members)

    def test_ordinary_document_rename_delete_staged_unstaged_and_untracked(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            git(root, "init", "-q")
            git(root, "branch", "-M", "dev")
            registry = root / "docs/99.templates/registry.json"
            registry.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / "docs/99.templates/registry.json", registry)
            before = "docs/03.specs/0999-before/spec.md"
            after = "docs/03.specs/0999-after/spec.md"
            modified = "docs/03.specs/0998-modified/spec.md"
            deleted = "docs/03.specs/0997-deleted/spec.md"
            untracked = "docs/03.specs/0996-new/spec.md"
            for path in (before, modified, deleted):
                write(root, path, SPEC_TEXT)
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
            (root / after).parent.mkdir(parents=True)
            (root / before).rename(root / after)
            (root / deleted).unlink()
            write(root, modified, SPEC_TEXT + "staged\n")
            git(root, "add", modified)
            write(root, modified, SPEC_TEXT + "staged and unstaged\n")
            write(root, untracked, SPEC_TEXT)

            with patch.object(
                impact.profiles,
                "load_identity",
                return_value=SimpleNamespace(workspace_mode="template"),
            ):
                plan = impact.select_impact("HEAD", root=root)
                self.assertFalse(plan.fallback, plan.reasons)
                self.assertEqual(
                    set(DOCUMENT_MEMBERS) | {"code-style"}, set(plan.members)
                )
                self.assertEqual(5, len(plan.members))
                self.assertFalse(
                    {"jsonschema", "rsync"}
                    & {tool.name for tool in plan.required_tools}
                )
                self.assertEqual(
                    tuple(sorted((before, after, modified, deleted, untracked))),
                    plan.changed_paths,
                )
                parsed_registry, registry_diagnostics = impact.load_registry_structure(
                    registry
                )
                self.assertIsNotNone(parsed_registry, registry_diagnostics)
                spec_profile = next(
                    profile
                    for profile in parsed_registry.profiles
                    if profile.id == "sdlc:spec"
                )
                ambiguous_registry = replace(
                    parsed_registry,
                    profiles=(*parsed_registry.profiles, spec_profile),
                )
                with patch.object(
                    impact,
                    "load_registry_structure",
                    return_value=(ambiguous_registry, []),
                ):
                    ambiguous = impact.select_impact("HEAD", root=root)
                self.assertEqual("full", ambiguous.fallback_profile)
                self.assertEqual(1, ambiguous.members.count("contract-tests"))
                write(root, untracked, "# missing frontmatter\n")
                malformed = impact.select_impact("HEAD", root=root)
                self.assertEqual("full", malformed.fallback_profile)
                self.assertEqual(1, malformed.members.count("contract-tests"))
                write(root, untracked, SPEC_TEXT)
                link = root / "docs/03.specs/0995-symlink/spec.md"
                link.parent.mkdir(parents=True)
                link.symlink_to(root / untracked)
                linked = impact.select_impact("HEAD", root=root)
                self.assertEqual("full", linked.fallback_profile)
                self.assertEqual(1, linked.members.count("contract-tests"))
                link.unlink()
                with patch.object(
                    impact.profiles,
                    "load_identity",
                    return_value=SimpleNamespace(workspace_mode="derived"),
                ):
                    derived = impact.select_impact("HEAD", root=root)
                self.assertIsNone(derived.fallback_profile)
                self.assertEqual(
                    set(DOCUMENT_MEMBERS) | {"code-style"}, set(derived.members)
                )
                self.assertIs(derived.as_dict()["ordinary_document_only"], True)
                write(root, "scripts/validation/new.py", "# code\n")
                global_plan = impact.select_impact("HEAD", root=root)
                self.assertTrue(global_plan.fallback)
                self.assertEqual("full", global_plan.fallback_profile)
                self.assertLessEqual(
                    set(impact.profiles.PROFILES["full"]), set(global_plan.members)
                )
                self.assertEqual(1, global_plan.members.count("contract-tests"))
                self.assertIn(
                    "jsonschema", {tool.name for tool in global_plan.required_tools}
                )
                with self.assertRaises(impact.ImpactError):
                    impact.select_impact("missing-ref", root=root)
                git(root, "branch", "-M", "main")
                main_plan = impact.select_impact("HEAD", root=root)
                self.assertEqual("release", main_plan.fallback_profile)
                self.assertEqual(1, main_plan.members.count("contract-tests"))
                git(root, "checkout", "--detach", "-q", "HEAD")
                with self.assertRaises(impact.ImpactError):
                    impact.select_impact("HEAD", root=root)


if __name__ == "__main__":
    unittest.main()
