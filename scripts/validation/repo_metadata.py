#!/usr/bin/env python3
"""Validate non-workflow GitHub metadata surfaces."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import hashlib
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from delivery_scan import (  # noqa: E402
    GITHUB_DIR,
    METADATA_WORKFLOW_DIR,
    ROOT,
)

STALE_TEXT = {
    "Node.js/NPM": "default stack wording",
}


FORBIDDEN_ACTIVE_GLOBS = {
    "web/**",
    "server/**",
    "app/**",
    "desktop/**",
    "monitoring/**",
    "tests/**",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
}


CONDITIONAL_COVERAGE_MARKERS = (
    "Pull requests affecting an active implementation stack must meet the project's declared coverage threshold; ordinary document-only changes report N/A.",
    "Conditional Test Coverage Enforcement",
    'COVERAGE_THRESHOLD="${COVERAGE_THRESHOLD:-}"',
    "stack_discovery_has_active_stack_roots",
    "QUALITY CHECK SKIPPED",
)


HUMAN_APPROVAL_PR_MARKER = (
    "At least one human approving review is required before merge; "
    "agent or automated review output is advisory only."
)


DERIVED_REQUIRED_PLACEHOLDERS = {
    "OWNER/REPO": "GitHub discussion/docs URLs must use the derived repository slug",
    "<owner>/<repo>": "security advisory URLs must use the derived repository slug",
    "<org>/<repo>": "issue template placeholders must use the derived repository slug",
    "security@example.com": "SECURITY.md must use a real security contact",
    "@your-org/": "CODEOWNERS must use real users or teams",
    "your-github-username-or-team": "Dependabot reviewer examples must use real owners",
}


REQUIRED_CODEOWNERS_PATHS = {
    "AGENTS.md": "the common agent router requires governance owner review",
    "CLAUDE.md": "the Claude root adapter requires governance owner review",
    "README.md": "the root documentation router requires governance owner review",
    "CONTRIBUTING.md": "the contributor workflow requires governance owner review",
    "DESIGN.md": "the design contract exception requires governance owner review",
    "mkdocs.yml": "the published documentation navigation requires governance owner review",
    ".claude/**": "Claude runtime adapters require governance owner review",
    ".codex/**": "Codex runtime adapters require governance owner review",
    ".agents/**": "governance rules, controls, roles, and provider routes require governance owner review",
    "docs/01.requirements/**": "requirements require product owner review",
    "docs/02.architecture/descriptions/**": "architecture descriptions require architecture owner review",
    "docs/02.architecture/decisions/**": "architecture decisions require architecture owner review",
    "docs/03.specs/**": "spec packages require delivery owner review",
    "docs/05.operations/**": "operations documents require operations owner review",
    "docs/90.references/**": "reviewed evidence requires governance owner review",
    "docs/98.archive/**": "Archive evidence requires governance owner review",
    "docs/99.templates/**": "document contracts and templates require governance owner review",
    "scripts/validation/**": "canonical validation code requires devops/infra owner review",
    ".pre-commit-config.yaml": "local validation routing requires devops/infra owner review",
    ".github/workflows/**": "workflow files require devops/infra owner review",
    ".github/checks/**": "GitHub check helpers require devops/infra owner review",
    ".github/scripts/**": "GitHub workflow helper scripts require devops/infra owner review",
    ".github/zizmor.yml": "workflow scanner config requires devops/infra owner review",
    ".github/**": "remaining GitHub metadata requires maintainer review",
}


CODEOWNER_OWNER_RE = r"@[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?"


ALLOWED_WORKFLOW_CLASSIFICATIONS = {
    "CI/CD workflow",
    "Security workflow",
    "Repository intelligence",
    "Release automation",
    "Diagnostics",
    "Repository automation",
}


ALLOWED_DUPLICATE_BASENAMES = {
    "labeler.yml": {
        Path("labeler.yml"),
        Path("workflows/labeler.yml"),
    },
}


def iter_github_text_files() -> list[Path]:
    suffixes = {".md", ".yml", ".yaml", ".sh", ""}
    return [
        path
        for path in sorted(GITHUB_DIR.rglob("*"))
        if path.is_file() and path.suffix in suffixes
    ]


def validate_labeler() -> list[str]:
    path = GITHUB_DIR / "labeler.yml"
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    for glob in sorted(FORBIDDEN_ACTIVE_GLOBS):
        if glob in text:
            errors.append(
                f"{path.relative_to(ROOT)}: active labeler glob `{glob}` implies a default stack"
            )
    return errors


def validate_text_drift() -> list[str]:
    errors: list[str] = []
    for path in iter_github_text_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        rel = path.relative_to(ROOT)
        for marker, reason in STALE_TEXT.items():
            if marker in text:
                errors.append(f"{rel}: contains {reason} `{marker}`")
    return errors


def validate_pr_template() -> list[str]:
    path = GITHUB_DIR / "PULL_REQUEST_TEMPLATE.md"
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    if "Resolves #" in text and "optional when known/available" not in text:
        errors.append(
            f"{path.relative_to(ROOT)}: issue linking must be optional when known/available"
        )
    if "coverage is > 80%" in text or "no exceptions" in text.lower():
        errors.append(
            f"{path.relative_to(ROOT)}: coverage wording must describe the conditional base-template exception"
        )
    if CONDITIONAL_COVERAGE_MARKERS[0] not in text:
        errors.append(
            f"{path.relative_to(ROOT)}: missing project coverage threshold checklist wording"
        )
    if HUMAN_APPROVAL_PR_MARKER not in text:
        errors.append(
            f"{path.relative_to(ROOT)}: missing human approval requirement checklist wording"
        )
    return errors


def validate_coverage_check() -> list[str]:
    path = GITHUB_DIR / "checks/check-coverage.sh"
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    for marker in CONDITIONAL_COVERAGE_MARKERS[1:]:
        if marker not in text:
            errors.append(
                f"{path.relative_to(ROOT)}: missing conditional coverage marker `{marker}`"
            )
    if "no active stack manifest" not in text:
        errors.append(
            f"{path.relative_to(ROOT)}: coverage skip must be limited to the no-active-stack-manifest case"
        )
    return errors


def validate_codeowners() -> list[str]:
    path = GITHUB_DIR / "CODEOWNERS"
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    entry_positions: dict[str, int] = {}
    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) >= 2:
            entry_positions[parts[0]] = line_number
    for required_path, reason in REQUIRED_CODEOWNERS_PATHS.items():
        pattern = re.compile(
            rf"^{re.escape(required_path)}\s+{CODEOWNER_OWNER_RE}\s*$",
            re.MULTILINE,
        )
        if not pattern.search(text):
            errors.append(
                f"{path.relative_to(ROOT)}: missing owner line for `{required_path}` ({reason})"
            )
    for broad_path, specific_paths in {
        ".github/**": (
            ".github/workflows/**",
            ".github/checks/**",
            ".github/scripts/**",
            ".github/zizmor.yml",
        ),
        "scripts/**": ("scripts/validation/**",),
    }.items():
        broad_position = entry_positions.get(broad_path)
        if broad_position is None:
            continue
        for specific_path in specific_paths:
            specific_position = entry_positions.get(specific_path)
            if specific_position is not None and specific_position < broad_position:
                errors.append(
                    f"{path.relative_to(ROOT)}: CODEOWNERS last-match order requires "
                    f"`{broad_path}` before `{specific_path}`"
                )
    return errors


def validate_about_workflow_coverage() -> list[str]:
    path = GITHUB_DIR / "repository-surface.md"
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    workflow_names = {workflow.name for workflow in METADATA_WORKFLOW_DIR.glob("*.yml")}
    inventory_rows: list[tuple[str, str]] = []
    in_inventory = False
    for line in text.splitlines():
        if line.strip() == "## Workflow Inventory":
            in_inventory = True
            continue
        if in_inventory and line.startswith("## "):
            break
        if not in_inventory or not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 3 or cells[0] == "Workflow" or set(cells[0]) <= {"-", ":"}:
            continue
        if cells[0].startswith("`") and cells[0].endswith("`"):
            inventory_rows.append((cells[0].strip("`"), cells[1]))

    seen: dict[str, list[str]] = defaultdict(list)
    for workflow_name, classification in inventory_rows:
        seen[workflow_name].append(classification)
        if workflow_name not in workflow_names:
            errors.append(
                f"{path.relative_to(ROOT)}: workflow inventory includes unknown workflow `{workflow_name}`"
            )
        if classification not in ALLOWED_WORKFLOW_CLASSIFICATIONS:
            errors.append(
                f"{path.relative_to(ROOT)}: workflow `{workflow_name}` uses unknown classification `{classification}`"
            )

    for workflow_name in sorted(workflow_names):
        if workflow_name not in seen:
            errors.append(
                f"{path.relative_to(ROOT)}: missing workflow coverage entry `{workflow_name}`"
            )
        elif len(seen[workflow_name]) != 1:
            errors.append(
                f"{path.relative_to(ROOT)}: workflow `{workflow_name}` must appear exactly once in Workflow Inventory"
            )
    return errors


def validate_security_branch_policy() -> list[str]:
    path = GITHUB_DIR / "SECURITY.md"
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    required_rows = {
        "main": "production security support",
        "dev": "integration security validation",
    }
    for branch, reason in required_rows.items():
        pattern = re.compile(rf"^\|\s*{branch}\s*\|.*\bYes\b", re.MULTILINE)
        if not pattern.search(text):
            errors.append(
                f"{path.relative_to(ROOT)}: missing supported `{branch}` row for {reason}"
            )
    return errors


def validate_duplicate_github_surfaces() -> list[str]:
    errors: list[str] = []
    basename_locations: dict[str, set[Path]] = defaultdict(set)
    content_locations: dict[str, list[Path]] = defaultdict(list)

    for path in sorted(GITHUB_DIR.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(GITHUB_DIR)
        basename_locations[path.name].add(rel)
        content_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        content_locations[content_hash].append(rel)

    for basename, locations in sorted(basename_locations.items()):
        if len(locations) <= 1:
            continue
        if ALLOWED_DUPLICATE_BASENAMES.get(basename) == locations:
            continue
        rendered = ", ".join(str(location) for location in sorted(locations))
        errors.append(
            f"{GITHUB_DIR.relative_to(ROOT)}: duplicate basename `{basename}` found in {rendered}"
        )

    for locations in content_locations.values():
        if len(locations) <= 1:
            continue
        rendered = ", ".join(str(location) for location in sorted(locations))
        errors.append(
            f"{GITHUB_DIR.relative_to(ROOT)}: duplicate file content found in {rendered}"
        )

    return errors


def validate_no_github_native_instruction_layer() -> list[str]:
    errors: list[str] = []
    forbidden_paths = [
        GITHUB_DIR / "copilot-instructions.md",
        GITHUB_DIR / "instructions",
    ]
    for path in forbidden_paths:
        if path.exists():
            errors.append(
                f"{path.relative_to(ROOT)}: GitHub-native AI instruction layer is prohibited"
            )
    return errors


def validate_derived_placeholders() -> list[str]:
    errors: list[str] = []
    for path in iter_github_text_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        rel = path.relative_to(ROOT)
        for marker, reason in DERIVED_REQUIRED_PLACEHOLDERS.items():
            if marker in text:
                errors.append(
                    f"{rel}: unresolved derived-project placeholder `{marker}` ({reason})"
                )
    return errors
