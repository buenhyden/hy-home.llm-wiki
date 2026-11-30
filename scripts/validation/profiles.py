#!/usr/bin/env python3
"""Canonical validation profile composition and member execution."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
from importlib.metadata import PackageNotFoundError, version as package_version
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO


ROOT = Path(
    os.environ.get("PROJECT_TEMPLATE_ROOT", Path(__file__).resolve().parents[2])
).resolve()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_template_identity import load_identity  # noqa: E402
from detect_secrets_policy import DETECT_SECRETS_VERSION  # noqa: E402
import validation_prettier  # noqa: E402

MARKDOWNLINT_ARG_BUDGET = 32 * 1024
PREREQUISITE_VERSION_TIMEOUT_SECONDS = 5.0
JSONSCHEMA_VERSION = "4.10.3"
PYYAML_VERSION = "6.0.1"
PYYAML_MEMBERS = frozenset(
    {
        "contract-tests",
        "document-contract-all",
        "lifecycle-corpus",
        "lifecycle-transitions",
        "cross-links",
    }
)
# Resolving a named formatter build can fetch it once before it is cached.
PINNED_FORMATTER_TIMEOUT_SECONDS = 120.0

# The repository whose pinned `rev` names the Ruff version the enforcement
# point actually runs. It is read from `.pre-commit-config.yaml` rather than
# copied here, because a second copy is a second owner that drifts from the
# first.
RUFF_PRE_COMMIT_REPO = "astral-sh/ruff-pre-commit"


@dataclass(frozen=True)
class ValidationLeaf:
    """One immutable validation execution and its availability contract."""

    argv: tuple[str, ...] | None = None
    adapter: str | None = None
    required_binaries: tuple[str, ...] = ()
    optional_binaries: tuple[str, ...] = ()
    template_only: bool = False

    def __post_init__(self) -> None:
        if (self.argv is None) == (self.adapter is None):
            raise ValueError("a validation leaf requires exactly one execution mode")
        if self.argv == () or self.adapter == "":
            raise ValueError("a validation leaf execution mode cannot be empty")


# A template-only member checks the template's own maintenance surface, which
# a derived workspace no longer carries.
DERIVED_WORKSPACE_REASON = "template-maintenance check in a derived workspace"

PROFILES: dict[str, tuple[str, ...]] = {
    "fast": (
        "document-contract-all",
        "lifecycle-transitions",
        "workspace-paths",
        "tracked-markdown-lint",
        "yaml-lint",
        "shell-lint",
        "python-format-check",
    ),
    "task": (
        "document-contract-all",
        "archive-contract-tests",
        "doc-readiness",
        "secret-scan",
        "document-lifecycle-tests",
        "lifecycle-corpus",
        "lifecycle-transitions",
        "harness-contract",
        "doc-governance",
        "cross-links",
    ),
    "full": (
        "document-contract-all",
        "workspace-paths",
        "example-admissions",
        "doc-readiness",
        "doc-governance",
        "cross-links",
        "lifecycle-corpus",
        "lifecycle-transitions",
        "tracked-markdown-lint",
        "yaml-lint",
        "shell-lint",
        "code-style",
        "python-format-check",
        "prettier-format-check",
        "script-inventory",
        "github-workflows",
        "github-metadata",
        "runtime-contracts",
        "harness-contract",
        "skill-quality",
        "version-drift",
        "secret-scan",
        "dependency-audit",
        "container-validation",
        "design-initialization",
        "template-distribution",
    ),
}

PROFILES["regression"] = ("contract-tests",)
PROFILES["commit-index"] = ("final-index-style",)

# The skeleton omits maintenance documents and history used by contract tests.
# Every reusable leaf still runs against the actual distributed files.
PROFILES["release"] = tuple(
    "template-distribution-strict" if member == "template-distribution" else member
    for member in PROFILES["full"]
)

PROFILES["lint-format"] = (
    "tracked-markdown-lint",
    "yaml-lint",
    "shell-lint",
    "code-style",
    "python-format-check",
    "prettier-format-check",
)

# The directories `shell-lint` walks. Every shell file the repository tracks
# lives under one of these, which `test_shell_lint_corpus.py` pins so a script
# added where the linter does not look is reported rather than left unchecked.
# `.agents/skills/` is here because a governed Skill owns the executable code
# only it uses; a skill-owned script is production shell like any other and the
# alternative to linting it is trusting it.
SHELL_LINT_ROOTS: tuple[str, ...] = (
    "scripts/",
    ".agents/skills/",
    ".claude/hooks/",
    ".codex/",
    ".github/checks/",
)

LEAVES: dict[str, ValidationLeaf] = {
    "archive-contract-tests": ValidationLeaf(
        template_only=True,
        argv=(
            "python3",
            "-m",
            "unittest",
            "tests.template_contract.documents.test_archive_contracts",
            "tests.template_contract.documents.test_archive_reassessment",
            "tests.template_contract.documents.test_archive_assessments",
            "tests.template_contract.documents.test_archive_citations",
            "tests.template_contract.documents.test_archive_registry_controls",
        ),
    ),
    "code-style": ValidationLeaf(
        argv=("bash", "scripts/validation/validate-code-style.sh")
    ),
    "container-validation": ValidationLeaf(
        argv=("python3", "scripts/validation/workspace.py", "containers")
    ),
    "contract-tests": ValidationLeaf(
        template_only=True,
        required_binaries=("rsync",),
        argv=(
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
    ),
    "cross-links": ValidationLeaf(
        argv=("python3", "scripts/validation/documents.py", "cross-links")
    ),
    "dependency-audit": ValidationLeaf(
        argv=("python3", "scripts/validation/security.py", "dependency-audit")
    ),
    "design-initialization": ValidationLeaf(
        argv=("python3", "scripts/validation/readiness.py", "design-initialization")
    ),
    "doc-governance": ValidationLeaf(
        argv=("python3", "scripts/validation/runtime.py", "doc-governance")
    ),
    "doc-readiness": ValidationLeaf(
        argv=("python3", "scripts/validation/readiness.py", "doc-readiness")
    ),
    "document-contract-all": ValidationLeaf(
        argv=(
            "python3",
            "scripts/validation/documents.py",
            "contracts",
            "--mode",
            "all",
        )
    ),
    "document-lifecycle-tests": ValidationLeaf(
        template_only=True,
        argv=(
            "python3",
            "tests/template_contract/lifecycle/test_document_lifecycle_contracts.py",
        ),
    ),
    "example-admissions": ValidationLeaf(
        argv=("python3", "scripts/validation/workspace.py", "example-admissions")
    ),
    "final-index-style": ValidationLeaf(
        argv=("python3", "scripts/validation/final_index_style.py")
    ),
    "github-metadata": ValidationLeaf(
        argv=("python3", "scripts/validation/delivery.py", "metadata")
    ),
    "github-workflows": ValidationLeaf(
        argv=("python3", "scripts/validation/delivery.py", "workflows")
    ),
    "harness-contract": ValidationLeaf(
        argv=("python3", "scripts/validation/runtime.py", "harness-contract")
    ),
    "lifecycle-corpus": ValidationLeaf(
        argv=("python3", "scripts/validation/documents.py", "lifecycle")
    ),
    "lifecycle-transitions": ValidationLeaf(
        argv=("python3", "scripts/validation/transitions.py")
    ),
    "python-format-check": ValidationLeaf(
        adapter="python-format-check", optional_binaries=("ruff",)
    ),
    "prettier-format-check": ValidationLeaf(
        adapter="prettier-format-check", required_binaries=("prettier",)
    ),
    "runtime-contracts": ValidationLeaf(
        argv=("python3", "scripts/validation/runtime.py", "contracts")
    ),
    "script-inventory": ValidationLeaf(
        argv=("python3", "scripts/validation/workspace.py", "script-inventory")
    ),
    "secret-scan": ValidationLeaf(
        argv=("python3", "scripts/validation/security.py", "secret-scan"),
        required_binaries=("detect-secrets-hook",),
    ),
    "shell-lint": ValidationLeaf(
        adapter="shell-lint", optional_binaries=("shellcheck",)
    ),
    "skill-quality": ValidationLeaf(
        argv=("python3", "scripts/validation/runtime.py", "skill-quality")
    ),
    "template-distribution": ValidationLeaf(
        argv=("python3", "scripts/validation/workspace.py", "template-distribution"),
        template_only=True,
    ),
    "template-distribution-strict": ValidationLeaf(
        argv=(
            "python3",
            "scripts/validation/workspace.py",
            "template-distribution",
            "--strict",
        ),
        template_only=True,
    ),
    "tracked-markdown-lint": ValidationLeaf(
        adapter="tracked-markdown-lint",
        optional_binaries=("markdownlint-cli2",),
    ),
    "version-drift": ValidationLeaf(
        argv=("python3", "scripts/validation/workspace.py", "version-drift")
    ),
    "workspace-paths": ValidationLeaf(
        argv=("python3", "scripts/validation/workspace.py", "paths")
    ),
    "yaml-lint": ValidationLeaf(adapter="yaml-lint", optional_binaries=("yamllint",)),
}


def required_binaries(profile: str, *, root: Path = ROOT) -> tuple[str, ...]:
    """Return the exact required runtime binaries for one selected profile."""

    members = PROFILES[profile]
    mode = (
        load_identity(root).workspace_mode
        if any(
            LEAVES[name].template_only and LEAVES[name].required_binaries
            for name in members
        )
        else "template"
    )
    return tuple(
        sorted(
            {
                binary
                for name in members
                if mode != "derived" or not LEAVES[name].template_only
                for binary in LEAVES[name].required_binaries
            }
        )
    )


def _jsonschema_version() -> str | None:
    """Identify the schema engine used by template contract tests in this Python."""

    try:
        module = importlib.import_module("jsonschema")
        if not hasattr(module, "Draft202012Validator"):
            return None
        return package_version("jsonschema")
    except (ImportError, PackageNotFoundError):
        return None


def _pyyaml_version() -> str | None:
    """Identify the YAML parser imported by document contract readers."""
    try:
        importlib.import_module("yaml")
        return package_version("PyYAML")
    except (ImportError, PackageNotFoundError):
        return None


def check_prerequisites(profile: str, *, root: Path = ROOT) -> int:
    """Report missing selected-profile requirements without mutating the host."""

    if profile not in PROFILES:
        print("ERROR: unknown validation profile", file=sys.stderr)
        return 2
    try:
        mode = (
            load_identity(root).workspace_mode
            if any(LEAVES[name].template_only for name in PROFILES[profile])
            else "template"
        )
        binaries = required_binaries(profile, root=root)
    except (OSError, ValueError, TypeError):
        print(
            "ERROR: template test applicability requires valid workspace identity.",
            file=sys.stderr,
        )
        return 1
    resolved = {binary: shutil.which(binary) for binary in binaries}
    missing = [binary for binary in binaries if resolved[binary] is None]
    for binary in missing:
        print(
            f"ERROR: {binary} is required by validation profile '{profile}'.",
            file=sys.stderr,
        )
    mismatch = False
    detector = resolved.get("detect-secrets-hook")
    if detector is not None:
        try:
            version = subprocess.run(
                (detector, "--version"),
                capture_output=True,
                text=True,
                check=False,
                timeout=PREREQUISITE_VERSION_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.TimeoutExpired):
            version = None
        if (
            version is None
            or version.returncode != 0
            or version.stdout.strip() != DETECT_SECRETS_VERSION
        ):
            mismatch = True
            print(
                f"ERROR: detect-secrets-hook {DETECT_SECRETS_VERSION} is required "
                f"by validation profile '{profile}'.",
                file=sys.stderr,
            )
    if "contract-tests" in PROFILES[profile] and mode == "template":
        if _jsonschema_version() != JSONSCHEMA_VERSION:
            mismatch = True
            print(
                f"ERROR: Python jsonschema {JSONSCHEMA_VERSION} is required "
                "by template regression contract tests.",
                file=sys.stderr,
            )
    if any(
        member in PYYAML_MEMBERS
        and (mode != "derived" or not LEAVES[member].template_only)
        for member in PROFILES[profile]
    ):
        if _pyyaml_version() != PYYAML_VERSION:
            mismatch = True
            print(
                f"ERROR: Python PyYAML {PYYAML_VERSION} is required by document validation.",
                file=sys.stderr,
            )
    if "prettier-format-check" in PROFILES[profile] and not any(
        binary == "prettier" for binary in missing
    ):
        if validation_prettier.pinned_binary(root) is None:
            mismatch = True
            print(
                "ERROR: the pinned Prettier build is required by this validation profile.",
                file=sys.stderr,
            )
    if missing or mismatch:
        print(
            "ERROR: Run 'bash scripts/ws.sh setup' and provide the selected "
            "profile prerequisites; repository setup remains report-only.",
            file=sys.stderr,
        )
        return 1
    if profile == "lint-format":
        return check_selected_prerequisites(PROFILES[profile], root=root)
    return 0


def check_selected_prerequisites(members: tuple[str, ...], *, root: Path = ROOT) -> int:
    """Require tools for every selected changed-profile observation."""
    try:
        mode = (
            load_identity(root).workspace_mode
            if any(LEAVES[name].template_only for name in members)
            else "template"
        )
    except (OSError, ValueError, TypeError):
        print("ERROR: changed validation identity is unavailable.", file=sys.stderr)
        return 1
    active = tuple(
        name for name in members if mode != "derived" or not LEAVES[name].template_only
    )
    if "contract-tests" in active and _jsonschema_version() != JSONSCHEMA_VERSION:
        print(
            f"ERROR: Python jsonschema {JSONSCHEMA_VERSION} is required "
            "for selected template regression tests.",
            file=sys.stderr,
        )
        return 1
    if any(member in PYYAML_MEMBERS for member in active):
        if _pyyaml_version() != PYYAML_VERSION:
            print(
                f"ERROR: Python PyYAML {PYYAML_VERSION} is required for selected document validation.",
                file=sys.stderr,
            )
            return 1
    required = tuple(
        sorted({binary for name in active for binary in LEAVES[name].required_binaries})
    )
    optional = tuple(
        sorted({binary for name in active for binary in LEAVES[name].optional_binaries})
    )
    missing = [
        binary for binary in (*required, *optional) if shutil.which(binary) is None
    ]
    for binary in missing:
        print(
            f"ERROR: {binary} is unavailable for selected changed validation.",
            file=sys.stderr,
        )
    if "python-format-check" in active and "ruff" not in missing:
        pinned = _pinned_ruff_version(root)
        local = _local_ruff_version()
        if pinned is None or _pinned_ruff_command(pinned, local) is None:
            print(
                "ERROR: pinned Ruff is unavailable for selected changed validation.",
                file=sys.stderr,
            )
            return 1
    if "prettier-format-check" in active and "prettier" not in missing:
        if validation_prettier.pinned_binary(root) is None:
            print(
                "ERROR: pinned Prettier is unavailable for selected validation.",
                file=sys.stderr,
            )
            return 1
    if "detect-secrets-hook" in required and "detect-secrets-hook" not in missing:
        try:
            probe = subprocess.run(
                ("detect-secrets-hook", "--version"),
                capture_output=True,
                text=True,
                check=False,
                timeout=PREREQUISITE_VERSION_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.TimeoutExpired):
            probe = None
        if (
            probe is None
            or probe.returncode
            or probe.stdout.strip() != DETECT_SECRETS_VERSION
        ):
            print(
                f"ERROR: detect-secrets-hook {DETECT_SECRETS_VERSION} is required "
                "by changed validation.",
                file=sys.stderr,
            )
            return 1
    return 1 if missing else 0


def _run_command(command: tuple[str, ...], *, root: Path, stdin: BinaryIO) -> int:
    try:
        return subprocess.run(
            command,
            cwd=root,
            stdin=stdin,
            check=False,
        ).returncode
    except OSError:
        print(
            "ERROR: validation command could not be started.",
            file=sys.stderr,
        )
        return 1


def _markdownlint_batches(
    encoded_paths: list[bytes],
) -> list[tuple[str, ...]] | None:
    """Build ordered argv batches without reflecting repository path bytes."""
    prefix = ("markdownlint-cli2", "--")
    prefix_bytes = sum(len(os.fsencode(argument)) + 1 for argument in prefix)
    batches: list[tuple[str, ...]] = []
    current: list[str] = []
    current_bytes = prefix_bytes

    for encoded_path in encoded_paths:
        path_bytes = len(encoded_path) + 1
        if prefix_bytes + path_bytes > MARKDOWNLINT_ARG_BUDGET:
            return None
        if current and current_bytes + path_bytes > MARKDOWNLINT_ARG_BUDGET:
            batches.append((*prefix, *current))
            current = []
            current_bytes = prefix_bytes
        current.append(os.fsdecode(encoded_path))
        current_bytes += path_bytes

    if current:
        batches.append((*prefix, *current))
    return batches


def _run_markdownlint_command(
    command: tuple[str, ...], *, root: Path, stdin: BinaryIO
) -> int:
    """Run one lint batch without exposing child-controlled output."""
    try:
        status = subprocess.run(
            command,
            cwd=root,
            stdin=stdin,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        ).returncode
    except OSError:
        print(
            "ERROR: validation command could not be started.",
            file=sys.stderr,
        )
        return 1
    if status != 0:
        print("ERROR: Markdown lint batch failed.", file=sys.stderr)
        return 1
    return 0


def _run_tracked_markdown_lint(*, root: Path, stdin: BinaryIO) -> int:
    binary = LEAVES["tracked-markdown-lint"].optional_binaries[0]
    if shutil.which(binary) is None:
        print(
            "WARNING: markdownlint-cli2 is not installed; Markdown linting was skipped."
        )
        return 0

    try:
        inventory = subprocess.run(
            ("git", "ls-files", "-z", "--", "*.md", "*.mdx"),
            cwd=root,
            stdin=stdin,
            capture_output=True,
            check=False,
        )
    except OSError:
        inventory = None
    if inventory is None or inventory.returncode != 0:
        print(
            "ERROR: tracked Markdown inventory could not be read.",
            file=sys.stderr,
        )
        return 1

    encoded_paths = [path for path in inventory.stdout.split(b"\0") if path]
    if any(b"\r" in path or b"\n" in path for path in encoded_paths):
        print(
            "ERROR: tracked Markdown inventory contains a path with "
            "a forbidden CR or LF byte.",
            file=sys.stderr,
        )
        return 1
    if not encoded_paths:
        print("Skipping markdownlint: no tracked Markdown files.")
        return 0

    batches = _markdownlint_batches(encoded_paths)
    if batches is None:
        print(
            "ERROR: tracked Markdown path exceeds the command byte budget.",
            file=sys.stderr,
        )
        return 1
    status = 0
    for command in batches:
        if _run_markdownlint_command(command, root=root, stdin=stdin) != 0:
            status = 1
    return status


def _run_yaml_lint(*, root: Path, stdin: BinaryIO) -> int:
    binary = LEAVES["yaml-lint"].optional_binaries[0]
    if shutil.which(binary) is None:
        print("WARNING: yamllint is not installed; YAML linting was skipped.")
        return 0
    return _run_command(("yamllint", "."), root=root, stdin=stdin)


def _run_shell_lint(*, root: Path, stdin: BinaryIO) -> int:
    """Lint every governed shell file, including the provider paths.

    `.pre-commit-config.yaml` excludes `.claude/` and `.codex/` from every
    hook, so the `shellcheck` hook never sees a script stored there and this
    member is the only owner of shell defects in those paths. `.codex/` was
    missing from this list, which left a script there checked by nothing:
    excluded from the hook and never selected here.

    The roots stay explicit rather than becoming a whole-tree walk, because a
    walk would also reach vendored and generated scripts the repository does
    not own. `test_shell_lint_corpus.py` binds the list to the shell files the
    repository actually tracks, so a script added outside it is reported
    instead of silently unchecked.
    """

    binary = LEAVES["shell-lint"].optional_binaries[0]
    if shutil.which(binary) is None:
        print("WARNING: shellcheck is not installed; shell linting was skipped.")
        return 0
    # `find` exits non-zero for a path that does not exist, so naming a root a
    # derived workspace removed would report a shell defect that no file has.
    present = [name for name in SHELL_LINT_ROOTS if (root / name).is_dir()]
    if not present:
        print("No shell lint roots are present; there is no shell file to check.")
        return 0
    return _run_command(
        (
            "find",
            *present,
            "-type",
            "f",
            "-name",
            "*.sh",
            "-exec",
            "shellcheck",
            "{}",
            "+",
        ),
        root=root,
        stdin=stdin,
    )


def _pinned_ruff_version(root: Path) -> str | None:
    """Return the Ruff version the enforcing `ruff-format` hook pins."""

    try:
        text = (root / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(
        rf"repo:\s*https://github\.com/{re.escape(RUFF_PRE_COMMIT_REPO)}"
        r"(?:\.git)?\s*\n(?:\s*#.*\n)*\s*rev:\s*v?([0-9][0-9A-Za-z.\-]*)",
        text,
    )
    return match.group(1) if match else None


def _local_ruff_version() -> str | None:
    """Return the Ruff version this member would actually run."""

    try:
        result = subprocess.run(
            ("ruff", "--version"), capture_output=True, text=True, check=False
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    match = re.search(r"([0-9][0-9A-Za-z.\-]*)", result.stdout)
    return match.group(1) if match else None


def _pinned_ruff_command(
    pinned: str | None, local: str | None
) -> tuple[str, ...] | None:
    """Return the argv prefix that runs the pinned formatter, or `None`.

    The host binary is used when it already is the pinned build. Otherwise the
    pinned build is requested from `uvx`, which resolves a named version
    without installing over the host tool. A launcher that cannot serve that
    exact version yields `None`, because a different build cannot answer for
    the enforced one.

    The runner and the not-run reporter both call this, so the verdict and the
    availability line answer to one decision rather than two.
    """

    if pinned is None or (local is not None and local == pinned):
        return ("ruff",)
    launcher = shutil.which("uvx")
    if launcher is None:
        return None
    request = f"ruff@{pinned}"
    try:
        probe = subprocess.run(
            (launcher, request, "--version"),
            capture_output=True,
            text=True,
            check=False,
            timeout=PINNED_FORMATTER_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if probe.returncode != 0 or pinned not in probe.stdout:
        return None
    return (launcher, request)


def _run_python_format_check(*, root: Path, stdin: BinaryIO) -> int:
    """Report formatter drift without writing to any file.

    `validate-code-style.sh` checks staged and unstaged whitespace, but it does
    not own Python formatting. `ws validate` therefore reported a clean tree
    while the `pre-commit` job of Template CI failed on `ruff-format`. Run
    34105385730 is that split: `verify-template` passed and `pre-commit`
    reformatted two files on the same commit.

    `--check` reports and never rewrites, so this closes that gap without
    giving `ws validate` the mutating behavior it deliberately refuses; `ws
    format` remains the only path that edits.

    Ruff walks the worktree itself and honors `.gitignore`. That corpus can
    include untracked Python and remains distinct from the staged, filename-
    selected hook corpus; no second path list is kept here.

    The enforcement owner stays the `pre-commit` job, which runs the pinned
    hook. The hosted validation installer supplies that pinned Ruff build, so
    this member also reports the worktree-wide formatting verdict there.
    """

    binary = LEAVES["python-format-check"].optional_binaries[0]
    if shutil.which(binary) is None:
        print("WARNING: ruff is not installed; Python format checking was skipped.")
        return 0
    # Name the split instead of leaving it silent. This reports the verdict of
    # whatever Ruff the host installed, while the enforcing hook runs the
    # pinned one, and Ruff changes formatting between releases. A disagreement
    # is then explained here rather than discovered in CI.
    pinned = _pinned_ruff_version(root)
    local = _local_ruff_version()
    command = _pinned_ruff_command(pinned, local)
    if command is None:
        # A different Ruff cannot reach the verdict this member exists to
        # report: 0.16.6 reformatted a file 0.14.14 accepts, so `--profile
        # fast` failed locally while the enforcement point passed. With no way
        # to obtain the pinned build, it declines and names what does answer.
        print(
            f"WARNING: Python format checking was skipped; this host has Ruff "
            f"{local} and the enforcing `ruff-format` hook pins {pinned}, and "
            "the pinned build could not be resolved. Run `pre-commit run "
            "ruff-format --all-files` for the enforced verdict.",
            # The child writes to this stdout directly, so an unflushed note
            # would print after the verdict it is meant to qualify.
            flush=True,
        )
        return 0
    return _run_command((*command, "format", "--check", "."), root=root, stdin=stdin)


ADAPTER_RUNNERS: dict[str, Callable[..., int]] = {
    "python-format-check": _run_python_format_check,
    "prettier-format-check": validation_prettier.run_check,
    "shell-lint": _run_shell_lint,
    "tracked-markdown-lint": _run_tracked_markdown_lint,
    "yaml-lint": _run_yaml_lint,
}


def run_member(
    member: str, *, root: Path = ROOT, stdin: BinaryIO, base: str | None = None
) -> int:
    """Execute one member directly from the repository root."""
    leaf = LEAVES.get(member)
    if leaf is None:
        return 2
    if leaf.template_only:
        try:
            mode = load_identity(root).workspace_mode
        except (OSError, ValueError, TypeError):
            print(
                "ERROR: template test applicability requires valid workspace identity.",
                file=sys.stderr,
            )
            return 1
        if mode == "derived":
            print(f"{member}: not-applicable ({DERIVED_WORKSPACE_REASON})")
            return 0
    if leaf.argv is not None:
        if member in {"code-style", "doc-readiness"} and base is not None:
            return _run_command((*leaf.argv, "--base", base), root=root, stdin=stdin)
        return _run_command(leaf.argv, root=root, stdin=stdin)
    assert leaf.adapter is not None
    return ADAPTER_RUNNERS[leaf.adapter](root=root, stdin=stdin)


def _unexecuted_members(
    members: tuple[str, ...], *, root: Path = ROOT
) -> tuple[tuple[str, str, str], ...]:
    """Return the profile members that could not run, with why.

    Availability is read here rather than accumulated while the members run, so
    the verdict and the adapter answer to the same declaration instead of to a
    ledger one of them forgot to append to.
    """

    found: list[tuple[str, str, str]] = []
    for member in members:
        leaf = LEAVES[member]
        if leaf.template_only:
            try:
                mode = load_identity(root).workspace_mode
            except (OSError, ValueError, TypeError):
                # Invalid identity is an execution failure, never a skipped check.
                continue
            if mode == "derived":
                found.append(
                    (
                        member,
                        "not-applicable",
                        DERIVED_WORKSPACE_REASON,
                    )
                )
                continue
        # A host Ruff that is not the pinned one cannot reach the enforced
        # verdict, so the member declines. Declining is a skip, and this
        # reporter is where a skip is kept from reading as a pass.
        if member == "python-format-check":
            pinned = _pinned_ruff_version(root)
            local = _local_ruff_version()
            if shutil.which("ruff") is not None and (
                _pinned_ruff_command(pinned, local) is None
            ):
                found.append(
                    (
                        member,
                        "unavailable",
                        f"host Ruff {local} is not the pinned {pinned} and the "
                        "pinned build could not be resolved",
                    )
                )
                continue
        missing = tuple(
            binary for binary in leaf.optional_binaries if shutil.which(binary) is None
        )
        if missing:
            found.append(
                (
                    member,
                    "unavailable",
                    f"{', '.join(missing)} "
                    f"{'is' if len(missing) == 1 else 'are'} not installed",
                )
            )
            continue
    return tuple(found)


def _report_unexecuted(members: tuple[str, ...], *, root: Path = ROOT) -> None:
    """Name the checks that did not run so the run is not read as a clean pass."""

    unexecuted = _unexecuted_members(members, root=root)
    if not unexecuted:
        return
    print("")
    print(f"=== checks that did not run: {len(unexecuted)} ===")
    for member, outcome, reason in unexecuted:
        print(f"  {member}: {outcome} ({reason})")
    print(
        "A skipped, unavailable, or not-applicable check is not a pass "
        "(quality-standards.md). Install the tool or record the outcome as such "
        "in the owning Spec Task."
    )


def normalized_leaf_identity(
    leaf: ValidationLeaf,
    root: Path,
    profile: str,
) -> tuple[str, ...]:
    """Normalize one leaf to its executable path, argv, and selected profile."""

    if leaf.adapter is not None:
        return (
            profile,
            str((root / "scripts/validation/profiles.py").resolve()),
            "adapter",
            leaf.adapter,
        )
    assert leaf.argv is not None
    normalized: list[str] = []
    for index, token in enumerate(leaf.argv):
        if index == 0:
            executable = shutil.which(token)
            normalized.append(
                str(Path(executable).resolve()) if executable is not None else token
            )
            continue
        if "/" in token or "\\" in token:
            candidate = Path(token)
            if not candidate.is_absolute():
                candidate = root / candidate
            normalized.append(str(candidate.resolve()))
            continue
        normalized.append(token)
    return (profile, *normalized)


def run_profile(
    profile: str,
    *,
    before_member: Callable[[str], None] | None = None,
    member_runner: Callable[..., int] = run_member,
    root: Path = ROOT,
    base: str | None = None,
) -> int:
    """Run one flat profile with its governed failure semantics."""
    members = PROFILES.get(profile)
    if members is None:
        return 2
    if profile == "lint-format" and base is None:
        print("ERROR: lint-format requires a validated --base commit.", file=sys.stderr)
        return 2

    return run_selected_members(
        members,
        profile=profile,
        before_member=before_member,
        member_runner=member_runner,
        root=root,
        base=base,
    )


def run_selected_members(
    members: tuple[str, ...],
    *,
    profile: str = "changed",
    before_member: Callable[[str], None] | None = None,
    member_runner: Callable[..., int] = run_member,
    root: Path = ROOT,
    base: str | None = None,
) -> int:
    """Run unique flat leaves and retain aggregate full/release semantics."""

    # nosec B108 - this names the base directory handed to child
    # processes through TMPDIR, not a temp file path. Each child still
    # creates its own securely named entry underneath it through
    # `tempfile`, so no predictable path is opened here.
    posix_temp_root = Path("/tmp")  # nosec B108
    normalize_temp = os.name == "posix" and posix_temp_root.is_dir()
    previous_temp = os.environ.get("TMPDIR")
    if normalize_temp:
        os.environ["TMPDIR"] = os.fspath(posix_temp_root)

    aggregate = profile in {"full", "release", "changed"}
    status = 0
    observed: set[tuple[str, ...]] = set()
    try:
        with open(os.devnull, "rb") as member_stdin:
            for member in members:
                identity = normalized_leaf_identity(LEAVES[member], root, profile)
                if identity in observed:
                    print(
                        "ERROR: validation profile contains a duplicate normalized leaf.",
                        file=sys.stderr,
                    )
                    status = 1
                    if not aggregate:
                        return status
                    continue
                observed.add(identity)
                if before_member is not None:
                    before_member(member)
                if member in {"code-style", "doc-readiness"} and base is not None:
                    result = member_runner(
                        member, root=root, stdin=member_stdin, base=base
                    )
                else:
                    result = member_runner(member, root=root, stdin=member_stdin)
                if result != 0:
                    status = 1
                    if not aggregate:
                        return status
        _report_unexecuted(members, root=root)
        return status
    finally:
        if normalize_temp:
            if previous_temp is None:
                os.environ.pop("TMPDIR", None)
            else:
                os.environ["TMPDIR"] = previous_temp


def _is_profile_command_path(token: str, relative: tuple[str, ...]) -> bool:
    """Match one direct repository-owned command path."""

    relative_path = Path(*relative)
    normalized = Path(os.path.normpath(token))
    if normalized.is_absolute():
        return normalized.resolve() == ROOT.joinpath(*relative).resolve()
    return normalized == relative_path


def _leaf_dispatches_profile(leaf: ValidationLeaf) -> bool:
    """Reject direct or opaque routes back into the profile entrypoint."""

    if leaf.argv is None:
        return False
    command = leaf.argv
    program_name = Path(command[0]).name
    if program_name in {"env", "exec"}:
        return True
    if program_name in {"bash", "dash", "sh", "zsh"}:
        if len(command) < 2 or command[1].startswith(("-", "+")):
            return True
        command = command[1:]
    elif program_name.startswith("python"):
        if len(command) >= 3 and command[1:3] == ("-m", "scripts.validation.cli"):
            return True
        if len(command) < 2 or command[1].startswith("-"):
            return False
        command = command[1:]
    if not command:
        return False
    if _is_profile_command_path(command[0], ("scripts", "ws.sh")):
        return len(command) > 1 and command[1] == "validate"
    return any(
        _is_profile_command_path(command[0], relative)
        for relative in (
            ("scripts", "validation", "cli.py"),
            ("scripts", "validation", "validation-profiles.sh"),
        )
    )


def _validate_composition() -> None:
    members = {member for profile in PROFILES.values() for member in profile}
    if members != set(LEAVES):
        raise RuntimeError("validation profile composition is incomplete or ambiguous")
    if any(name in members for name in PROFILES):
        raise RuntimeError("validation profiles cannot contain another profile")
    if any(len(profile) != len(set(profile)) for profile in PROFILES.values()):
        raise RuntimeError("validation profiles cannot contain duplicate members")
    if any(_leaf_dispatches_profile(leaf) for leaf in LEAVES.values()):
        raise RuntimeError("validation members cannot dispatch another profile")
    for profile, profile_members in PROFILES.items():
        identities = [
            normalized_leaf_identity(LEAVES[member], ROOT, profile)
            for member in profile_members
        ]
        if len(identities) != len(set(identities)):
            raise RuntimeError(
                "validation profile contains duplicate normalized leaves"
            )


_validate_composition()


def main(arguments: list[str] | None = None) -> int:
    """Expose the read-only profile prerequisite check."""

    values = list(sys.argv[1:] if arguments is None else arguments)
    if len(values) != 2 or values[0] != "check-prerequisites":
        print(
            "usage: profiles.py check-prerequisites {fast,task,full,release}",
            file=sys.stderr,
        )
        return 2
    return check_prerequisites(values[1])


if __name__ == "__main__":
    raise SystemExit(main())
