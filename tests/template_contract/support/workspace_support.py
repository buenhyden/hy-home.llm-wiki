#!/usr/bin/env python3
"""Share the workspace contract fixtures, helpers, and module handles."""

from __future__ import annotations

import atexit
import copy
from dataclasses import FrozenInstanceError, fields
import functools
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
from types import ModuleType
import unittest
from unittest import mock

import yaml

POSIX_TEST_TEMP_ROOT = Path("/tmp")

if os.name == "posix" and POSIX_TEST_TEMP_ROOT.is_dir():
    tempfile.tempdir = os.fspath(POSIX_TEST_TEMP_ROOT)

ROOT = Path(__file__).resolve().parents[3]

IDENTITY_MODULE = ROOT / "scripts/lib/project_template_identity.py"

IDENTITY_CLI = ROOT / "scripts/setup/project-template-identity.py"

IDENTITY_SHELL = ROOT / "scripts/lib/project-template-identity.sh"

BOOTSTRAP = ROOT / "scripts/setup/bootstrap-project.sh"

READINESS_VALIDATOR = ROOT / "scripts/validation/readiness.py"

RELEASE_PREP = ROOT / "scripts/setup/prepare-release-template.sh"

SETUP_ENVIRONMENT = ROOT / "scripts/setup/setup-environment.sh"

WORKSPACE_CLI = ROOT / "scripts/ws.sh"

DELIVERY_SCAN = ROOT / "scripts/validation/delivery_scan.py"


DESIGN_VALIDATOR = READINESS_VALIDATOR

VALIDATION_PROFILE_AUTHORITY = ROOT / "scripts/validation/profiles.py"

WORKSPACE_PATH_VALIDATOR = ROOT / "scripts/validation/workspace.py"

WORKSPACE_CONSTANTS = ROOT / "scripts/validation/workspace_constants.py"

WORKSPACE_CONTAINER_VALIDATOR = ROOT / "scripts/validation/workspace_containers.py"

WORKSPACE_DISTRIBUTION_VALIDATOR = ROOT / "scripts/validation/workspace_distribution.py"

EXAMPLE_ADMISSION_VALIDATOR = ROOT / "scripts/validation/workspace.py"

EXAMPLE_ADMISSION_LEDGER = ROOT / ".agents/governance/example-admissions.json"

BOOTSTRAP_ARGS = (
    "--name",
    "SampleProject",
    "--product-purpose",
    "sample",
    "--target-users",
    "maintainers",
    "--core-features",
    "governance",
    "--success-criteria",
    "validated",
    "--app-type",
    "documentation",
    "--language",
    "none",
    "--framework",
    "none",
    "--runtime",
    "none",
    "--package-manager",
    "none",
    "--database",
    "none",
    "--deployment-target",
    "none",
    "--ci-target",
    "github-actions",
    "--data-constraints",
    "none",
    "--security-constraints",
    "no-secrets",
    "--external-services",
    "none",
    "--environments",
    "local",
    "--observability",
    "none",
    "--slo-needed",
    "no",
    "--release-model",
    "template",
    "--github-owner",
    "sample",
    "--security-email",
    "security@example.org",
)


def load_module(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


identity = load_module(IDENTITY_MODULE, "project_template_identity_under_test")

workspace_paths = load_module(
    WORKSPACE_PATH_VALIDATOR,
    "workspace_path_validator_under_test",
)

workspace_shell_tokens = sys.modules["workspace_shell_tokens"]

workspace_constants = load_module(
    WORKSPACE_CONSTANTS,
    "workspace_constants_under_test",
)

workspace_containers = load_module(
    WORKSPACE_CONTAINER_VALIDATOR,
    "workspace_container_validator_under_test",
)

workspace_distribution = load_module(
    WORKSPACE_DISTRIBUTION_VALIDATOR,
    "workspace_distribution_validator_under_test",
)

secret_policy = sys.modules["detect_secrets_policy"]

delivery_scan = load_module(DELIVERY_SCAN, "delivery_scan_under_test")


profile_authority = load_module(
    VALIDATION_PROFILE_AUTHORITY,
    "validation_profile_authority_under_test",
)


def write_identity(
    root: Path,
    *,
    mode: str = "template",
    project_name: str = "Project-Template",
) -> bytes:
    payload = {
        "schema_version": 1,
        "workspace_mode": mode,
        "project_name": project_name,
    }
    content = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode()
    (root / ".project-template.json").write_bytes(content)
    return content


def run(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def validation_profile_members(profile: str) -> list[str]:
    return list(profile_authority.PROFILES[profile])


@functools.lru_cache(maxsize=1)
def _fixture_inventory() -> tuple[tuple[bytes, ...], frozenset[bytes]]:
    """Derive the tracked fixture inventory once per process.

    Every fixture copy asks the same two questions of the same unchanged
    working tree, so asking git 206 times costs two subprocesses and a README
    parse per copy for an answer that cannot differ within one run. The copy
    itself stays per test: only the inventory is shared, never a built tree.
    """

    tracked_inventory = subprocess.run(
        [
            "git",
            "ls-files",
            "--cached",
            # Fixture copies mirror the release script's tracked-only inventory.
            # Untracked files remain deliberate negative-fixture inputs.
            "--deduplicate",
            "-z",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout.split(b"\0")
    # A TDD candidate must be verifiable before staging. Include only untracked
    # script files already declared in the governed scripts inventory; arbitrary
    # untracked repository files remain excluded from release-shaped fixtures.
    readme = (ROOT / "scripts/README.md").read_text(encoding="utf-8")
    declared_candidate_scripts = {
        os.fsencode(f"scripts/{relative}")
        for relative in re.findall(
            r"^\|\s*(?:active-ws|active-ci|active-direct|reserved-direct)\s*"
            r"\|\s*`([^`]+)`",
            readme,
            re.MULTILINE,
        )
        if (ROOT / "scripts" / relative).is_file()
    }
    # The release command remains tracked-only. A test snapshot may register
    # candidate governed documents in its own isolated index so a reviewed
    # migration is testable before touching the maintainer's index.
    from document_contracts import _posix_glob_match
    from workspace_examples import LEDGER

    registry = json.loads((ROOT / "docs/99.templates/registry.json").read_text())
    targets = [
        target for profile in registry["profiles"] for target in profile["targets"]
    ]
    targets.extend(
        profile["template"]
        for profile in registry["profiles"]
        if profile.get("template")
    )
    renderer = load_module(
        ROOT / "scripts/harness/render-provider-projections.py",
        "fixture_projection_inventory",
    )
    targets.extend(
        (
            LEDGER.as_posix(),
            renderer.COMMON_MANIFEST.as_posix(),
            *(path.as_posix() for path in renderer.PROVIDER_MANIFESTS.values()),
            *(
                f"docs/99.templates/contracts/{name}-role-projections.schema.json"
                for name in renderer.PROVIDER_MANIFESTS
            ),
        )
    )
    untracked = subprocess.run(
        [
            "git",
            "ls-files",
            "--others",
            "--exclude-standard",
            "-z",
            "--",
            "docs",
            ".agents",
            ".claude",
            ".codex",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout.split(b"\0")
    candidate_documents = {
        relative
        for relative in untracked
        if relative
        and any(_posix_glob_match(target, os.fsdecode(relative)) for target in targets)
    }
    # Include pre-staging candidates only from registered Skill packages and
    # their generated Claude route. The graph owns resource reachability.
    skill_quality = load_module(
        ROOT / "scripts/validation/skill_quality.py", "fixture_skill_quality"
    )
    catalog = (ROOT / ".agents/skills/README.md").read_text(encoding="utf-8")
    skill_ids = {
        match.group(1)
        for match in re.finditer(
            r"^\| \[([a-z0-9-]+)\]\(\./\1/\) \| package \|",
            catalog,
            re.MULTILINE,
        )
    }
    untracked_set = set(untracked)
    candidate_skills: set[bytes] = set()
    for skill_id in skill_ids:
        package = ROOT / ".agents/skills" / skill_id
        entry = package / "SKILL.md"
        if not entry.is_file():
            continue
        invalid, incomplete, reachable = skill_quality.skill_package_graph(
            entry, root=ROOT
        )
        if invalid or incomplete:
            raise RuntimeError(
                f"registered Skill fixture is not inspectable: {skill_id}"
            )
        findings: list[str] = []
        resources = skill_quality.regular_skill_resources(
            package, findings.append, root=ROOT
        )
        if findings:
            raise RuntimeError(
                f"registered Skill fixture has unsafe resources: {skill_id}"
            )
        for resource in resources:
            if resource in reachable or resource == package / "agents/openai.yaml":
                relative = os.fsencode(resource.relative_to(ROOT))
                if relative in untracked_set:
                    candidate_skills.add(relative)
        adapter = os.fsencode(f".claude/skills/{skill_id}/SKILL.md")
        if adapter in untracked_set:
            candidate_skills.add(adapter)
    inventory = tuple(
        sorted(
            set(tracked_inventory)
            | declared_candidate_scripts
            | candidate_documents
            | candidate_skills
        )
    )
    deleted = frozenset(
        subprocess.run(
            ["git", "ls-files", "--deleted", "-z"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        ).stdout.split(b"\0")
    )
    return inventory, deleted


def _build_workspace(target: Path) -> None:
    inventory, deleted = _fixture_inventory()
    for raw_relative in inventory:
        if not raw_relative:
            continue
        relative = Path(os.fsdecode(raw_relative))
        source = ROOT / relative
        if raw_relative in deleted and not source.exists() and not source.is_symlink():
            continue
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if source.is_symlink():
            destination.symlink_to(os.readlink(source))
        elif source.is_file():
            shutil.copy2(source, destination)
        elif raw_relative in deleted:
            continue
        else:
            raise RuntimeError(
                f"tracked fixture inventory path is unavailable: {relative}"
            )
    _commit_fixture(target)


def _commit_fixture(target: Path) -> None:
    """Record the fixture tree as the single commit of a new repository."""

    subprocess.run(["git", "init", "-q"], cwd=target, check=True)
    subprocess.run(
        ["git", "config", "user.email", "workspace-contracts@example.invalid"],
        cwd=target,
        check=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Workspace Contracts"],
        cwd=target,
        check=True,
    )
    subprocess.run(["git", "add", "."], cwd=target, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=/dev/null",
            "commit",
            "-q",
            "-m",
            "fixture",
        ],
        cwd=target,
        check=True,
    )


@functools.lru_cache(maxsize=1)
def _fixture_snapshot() -> Path:
    """Build the pristine fixture repository once per process.

    Every test still receives its own directory to mutate; only the
    construction is shared. Building it costs seven git subprocesses and 1,383
    file copies, and 206 tests were each paying that in full.
    """

    snapshot = Path(tempfile.mkdtemp(prefix="fixture-snapshot-"))
    try:
        _build_workspace(snapshot)
    except BaseException:
        shutil.rmtree(snapshot, ignore_errors=True)
        raise
    atexit.register(shutil.rmtree, snapshot, True)
    return snapshot


@functools.lru_cache(maxsize=1)
def _release_fixture_snapshot() -> Path:
    """Build a one-commit release preview once per process.

    It is what a repository created from `main` holds: the release skeleton
    and no maintenance history.
    """

    source = Path(tempfile.mkdtemp(prefix="release-source-"))
    snapshot = Path(tempfile.mkdtemp(prefix="release-snapshot-"))
    atexit.register(shutil.rmtree, source, True)
    atexit.register(shutil.rmtree, snapshot, True)
    shutil.copytree(_fixture_snapshot(), source, symlinks=True, dirs_exist_ok=True)
    preview = "_workspace/repo-support/previews/release-template"
    prepared = run(
        ["bash", "scripts/setup/prepare-release-template.sh", "--output-dir", preview],
        cwd=source,
    )
    if prepared.returncode != 0:
        raise RuntimeError(prepared.stdout + prepared.stderr)
    shutil.copytree(source / preview, snapshot, symlinks=True, dirs_exist_ok=True)
    _commit_fixture(snapshot)
    return snapshot


def copy_release_workspace(target: Path) -> None:
    """Give the caller its own writable copy of the release fixture."""

    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        _release_fixture_snapshot(), target, symlinks=True, dirs_exist_ok=True
    )


def copy_workspace(target: Path) -> None:
    """Give the caller its own writable copy of the pristine fixture."""

    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        _fixture_snapshot(),
        target,
        symlinks=True,
        dirs_exist_ok=True,
    )


def tree_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if relative.parts[0] in {".git", "_workspace"}:
            continue
        digest.update(relative.as_posix().encode())
        mode = stat.S_IMODE(path.lstat().st_mode)
        digest.update(f"\0{mode:o}\0".encode())
        if path.is_symlink():
            digest.update(b"L")
            digest.update(os.readlink(path).encode())
        elif path.is_file():
            digest.update(b"F")
            digest.update(path.read_bytes())
        elif path.is_dir():
            digest.update(b"D")
    return digest.hexdigest()


def wait_until(predicate, *, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def path_without_pre_commit(directory: Path) -> str:
    """Build a deterministic command PATH that intentionally omits pre-commit."""
    for command in ("bash", "find", "git", "grep", "python3"):
        resolved = shutil.which(command)
        if resolved is None:
            raise AssertionError(f"test prerequisite unavailable: {command}")
        (directory / command).symlink_to(Path(resolved).resolve())
    return str(directory)


def path_without_detect_secrets(directory: Path) -> str:
    """Build a clean-CI PATH without the selected profile's secret scanner."""
    for command in (
        "bash",
        "find",
        "git",
        "grep",
        "python3",
    ):
        resolved = shutil.which(command)
        if resolved is None:
            raise AssertionError(f"test prerequisite unavailable: {command}")
        (directory / command).symlink_to(Path(resolved).resolve())
    return str(directory)


def _mutate_lifecycle_method(
    test_case: unittest.TestCase,
    source: str,
    needle: str,
    replacement: str,
) -> str:
    import ast

    tree = ast.parse(source)
    owner_classes = [
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "LifecycleContractTests"
    ]
    test_case.assertEqual(1, len(owner_classes))
    owner_methods = [
        node
        for node in owner_classes[0].body
        if isinstance(node, ast.FunctionDef)
        and node.name == "assert_lifecycle_case_collection"
    ]
    test_case.assertEqual(1, len(owner_methods))

    method = owner_methods[0]
    end_lineno = method.end_lineno
    test_case.assertIsNotNone(end_lineno)
    assert end_lineno is not None
    lines = source.splitlines(keepends=True)
    start = sum(len(line) for line in lines[: method.lineno - 1])
    end = sum(len(line) for line in lines[:end_lineno])
    method_source = source[start:end]
    before, separator, after = method_source.partition(needle)
    test_case.assertTrue(separator)
    test_case.assertNotIn(needle, after)
    return source[:start] + before + replacement + after + source[end:]


class WorkspacePathTestCase(unittest.TestCase):
    """Share the fixture repository and validator runner."""

    def initialize_fixture_repository(self, root: Path) -> None:
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", "."], cwd=root, check=True)

    def run_validator(
        self,
        root: Path,
        *,
        workspace_root: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        command = [
            sys.executable,
            str(WORKSPACE_PATH_VALIDATOR),
            "paths",
            "--repo-root",
            str(root),
        ]
        if workspace_root is not None:
            command.extend(["--workspace-root", str(workspace_root)])
        return run(command, cwd=root)

    def assert_python_contract_fixture(
        self,
        source_body: str,
        *,
        rejected: bool,
        future_annotations: bool = False,
    ) -> None:
        relative = "scripts/harness/generate-repo-intelligence.py"
        owner_line = (
            'OUT_DIR = REPO_ROOT / "_workspace" / "repo-support" / '
            '"intelligence" / "repository"'
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            producer = root / relative
            producer.parent.mkdir(parents=True)
            future = (
                "from __future__ import annotations\n" if future_annotations else ""
            )
            source = f"{future}{owner_line}\n{source_body}"
            compile(source, relative, "exec", dont_inherit=True)
            producer.write_text(source, encoding="utf-8")
            self.initialize_fixture_repository(root)

            result = self.run_validator(root)
            output = result.stdout + result.stderr

            if rejected:
                self.assertNotEqual(0, result.returncode, output)
                self.assertIn("[PATH_AGREEMENT]", output)
            else:
                self.assertEqual(0, result.returncode, output)
