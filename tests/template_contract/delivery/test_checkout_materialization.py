"""Exercise full-checkout recovery from a reused runner's sparse Git state."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
REQUIRED = (
    ".pre-commit-config.yaml",
    ".github/checks/install-stack-toolchain.sh",
    "scripts/ws.sh",
)
TRACKED = (
    ".cz.toml",
    ".gitleaks.toml",
    *REQUIRED,
    ".github/checks/install-validation-toolchain.sh",
    ".github/checks/check-coverage.sh",
    ".github/workflows/ci-security.yml",
    ".github/PULL_REQUEST_TEMPLATE.md",
    "scripts/validation/runtime.py",
    "scripts/qa/validate-security.sh",
    "scripts/setup/versioned-release.py",
    "docs/99.templates/registry.json",
)
FULL_CHECKOUTS = (
    ("ci-global.yml", "pre-commit", None),
    ("ci-global.yml", "test-coverage", None),
    ("ci-security.yml", "security-audit", None),
    ("ci-security.yml", "security-deep", None),
    ("ci-security.yml", "codeql-analyze", None),
    ("release.yml", "version-release", None),
    ("release-template-pr.yml", "prepare-release-pr", "source"),
    ("release-template-pr.yml", "prepare-release-pr", "release"),
)


def git(root: Path, *args: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def sparse_checkout(
    root: Path,
    *,
    inherited: bool,
    sparse: bool = True,
    missing: str | None = None,
) -> dict[str, str]:
    environment = dict(os.environ)
    environment["GIT_CONFIG_NOSYSTEM"] = "1"
    environment["GIT_CONFIG_GLOBAL"] = str(root.parent / "isolated-global.gitconfig")
    git(root, "init", "-q", env=environment)
    for relative in TRACKED:
        if relative == missing:
            continue
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"tracked {relative}\n")
    git(root, "add", ".", env=environment)
    git(
        root,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.test",
        "commit",
        "-qm",
        "tracked checkout",
        env=environment,
    )
    if sparse:
        git(root, "sparse-checkout", "set", "--no-cone", ".cz.toml", env=environment)
    if sparse and inherited:
        git(
            root,
            "config",
            "--file",
            environment["GIT_CONFIG_GLOBAL"],
            "core.sparseCheckout",
            "true",
            env=environment,
        )
        for scope in ("--local", "--worktree"):
            subprocess.run(
                ["git", "config", scope, "--unset-all", "core.sparseCheckout"],
                cwd=root,
                env=environment,
                capture_output=True,
                check=False,
            )
    return environment


def materialize_step(workflow: str, job: str) -> dict | None:
    document = yaml.safe_load((ROOT / ".github/workflows" / workflow).read_text())
    steps = document["jobs"][job]["steps"]
    checkout_index = next(
        index
        for index, step in enumerate(steps)
        if step.get("uses", "").startswith("actions/checkout@")
    )
    if checkout_index + 1 < len(steps):
        candidate = steps[checkout_index + 1]
        if candidate.get("name") == "Materialize full checkout":
            return candidate
    return None


def checkout_steps(workflow: str, job: str) -> list[tuple[dict, dict | None]]:
    document = yaml.safe_load((ROOT / ".github/workflows" / workflow).read_text())
    steps = document["jobs"][job]["steps"]
    return [
        (step, steps[index + 1] if index + 1 < len(steps) else None)
        for index, step in enumerate(steps)
        if step.get("uses", "").startswith("actions/checkout@")
    ]


def run_materialize(
    step: dict | None, root: Path, workspace: Path, environment: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-e", "-c", "" if step is None else step["run"]],
        cwd=root,
        env={**environment, "GITHUB_WORKSPACE": str(workspace)},
        capture_output=True,
        text=True,
        check=False,
    )


class CheckoutMaterializationTests(unittest.TestCase):
    def test_inherited_sparse_state_restores_required_tracked_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "checkout"
            root.mkdir()
            environment = sparse_checkout(root, inherited=True)
            self.assertEqual(
                "true",
                git(
                    root,
                    "config",
                    "--bool",
                    "--get",
                    "core.sparseCheckout",
                    env=environment,
                ),
            )
            for relative in REQUIRED:
                self.assertFalse((root / relative).exists(), relative)
                self.assertIn(
                    "S ", git(root, "ls-files", "-v", "--", relative, env=environment)
                )
            step = materialize_step("ci-global.yml", "pre-commit")
            if step is not None:
                result = run_materialize(step, root, root, environment)
                self.assertEqual(0, result.returncode, result.stderr)
            for relative in REQUIRED:
                self.assertTrue(
                    (root / relative).is_file(),
                    f"full checkout left tracked {relative} absent",
                )
                self.assertEqual(
                    f"tracked {relative}\n",
                    (root / relative).read_text(),
                )

    def test_worktree_sparse_state_restores_required_tracked_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "checkout"
            root.mkdir()
            environment = sparse_checkout(root, inherited=False)
            self.assertEqual(
                "true",
                git(
                    root,
                    "config",
                    "--bool",
                    "--get",
                    "core.sparseCheckout",
                    env=environment,
                ),
            )
            self.assertFalse((root / "scripts/ws.sh").exists())
            result = run_materialize(
                materialize_step("ci-global.yml", "pre-commit"),
                root,
                root,
                environment,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(
                "tracked scripts/ws.sh\n", (root / "scripts/ws.sh").read_text()
            )

    def test_each_full_checkout_materializes_in_its_own_directory(self) -> None:
        for workflow, job, subdirectory in FULL_CHECKOUTS:
            with self.subTest(workflow=workflow, job=job, path=subdirectory):
                with tempfile.TemporaryDirectory() as directory:
                    workspace = Path(directory)
                    root = workspace / (subdirectory or "checkout")
                    root.mkdir()
                    environment = sparse_checkout(root, inherited=True)
                    untracked = root / "untracked-note.txt"
                    untracked.write_text("preserve me\n")
                    head = git(root, "rev-parse", "HEAD", env=environment)
                    refs = git(root, "show-ref", env=environment)
                    index = git(root, "ls-files", "--stage", env=environment)
                    steps = checkout_steps(workflow, job)
                    checkout, following = next(
                        (checkout, following)
                        for checkout, following in steps
                        if checkout.get("with", {}).get("path") == subdirectory
                    )
                    self.assertNotIn("sparse-checkout", checkout.get("with", {}))
                    step = (
                        following
                        if following
                        and following.get("name") == "Materialize full checkout"
                        else None
                    )
                    if step is not None:
                        self.assertEqual(subdirectory, step.get("working-directory"))
                    result = run_materialize(step, root, workspace, environment)
                    self.assertEqual(0, result.returncode, result.stderr)
                    self.assertNotEqual(
                        "true",
                        git(
                            root,
                            "config",
                            "--bool",
                            "--get",
                            "core.sparseCheckout",
                            env=environment,
                        ),
                    )
                    for relative in REQUIRED:
                        self.assertTrue((root / relative).is_file(), relative)
                    for relative in TRACKED:
                        self.assertEqual(
                            f"tracked {relative}\n", (root / relative).read_text()
                        )
                    self.assertEqual(
                        head, git(root, "rev-parse", "HEAD", env=environment)
                    )
                    self.assertEqual(refs, git(root, "show-ref", env=environment))
                    self.assertEqual(
                        index, git(root, "ls-files", "--stage", env=environment)
                    )
                    self.assertEqual("preserve me\n", untracked.read_text())

    def test_full_checkout_does_not_disturb_nonsparse_repository(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "checkout"
            root.mkdir()
            environment = sparse_checkout(root, inherited=False, sparse=False)
            before = git(root, "rev-parse", "HEAD", env=environment)
            result = run_materialize(
                materialize_step("ci-global.yml", "pre-commit"),
                root,
                root,
                environment,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(before, git(root, "rev-parse", "HEAD", env=environment))
            self.assertEqual("", git(root, "status", "--porcelain", env=environment))
            for relative in REQUIRED:
                self.assertEqual(f"tracked {relative}\n", (root / relative).read_text())

    def test_required_file_absent_from_head_fails_materialization(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "checkout"
            root.mkdir()
            environment = sparse_checkout(root, inherited=True, missing="scripts/ws.sh")
            result = run_materialize(
                materialize_step("ci-global.yml", "pre-commit"),
                root,
                root,
                environment,
            )
            self.assertNotEqual(0, result.returncode)

    def test_pr_lint_retains_deliberate_sparse_checkout(self) -> None:
        checkout, following = checkout_steps("pr-lint.yml", "lint-pr")[0]
        self.assertEqual(".cz.toml", checkout["with"]["sparse-checkout"])
        self.assertFalse(checkout["with"]["sparse-checkout-cone-mode"])
        self.assertNotEqual(
            "Materialize full checkout",
            None if following is None else following.get("name"),
        )
