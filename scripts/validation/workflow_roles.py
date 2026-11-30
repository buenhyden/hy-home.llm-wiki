#!/usr/bin/env python3
"""Validate workflow semantic roles and required evidence lanes."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from delivery_scan import (  # noqa: E402
    WORKFLOW_DIR,
    executable_shell_lines,
    iter_runs,
    repository_path,
)

import profiles  # noqa: E402
from workflow_phase import validate_ci_skip_substitutes  # noqa: E402
import workflow_shape  # noqa: E402

VERSIONED_RELEASE_HELPER = "scripts/setup/versioned-release.py"
RELEASE_PR_HELPER = "scripts/setup/render-release-pr-body.py"
COVERAGE_CHECK = ".github/checks/check-coverage.sh"

AI_DIAGNOSTIC_UPSTREAM_PATHS = (
    WORKFLOW_DIR / "ci-global.yml",
    WORKFLOW_DIR / "ci-security.yml",
)

# These lanes can be configured as required checks outside the repository, so
# their identifiers and display names are stable integration contracts. This
# is deliberately not an inventory of every workflow or every job.
REQUIRED_EVIDENCE_LANES = {
    WORKFLOW_DIR / "ci-global.yml": {
        "workflow_name": "Template CI / 템플릿 정합성 검증",
        "jobs": {
            "pre-commit": "Pre-commit Checks / 정적 분석 및 포맷팅",
            "test-coverage": "Test Coverage / project threshold",
        },
    },
    WORKFLOW_DIR / "ci-security.yml": {
        "workflow_name": "Security CI",
        "jobs": {
            "security-audit": "Local security and secret checks",
            "codeql-analyze": "Optional CodeQL analysis",
        },
    },
}


def workflow_run_text(data: dict[str, Any]) -> str:
    jobs = data.get("jobs")
    if not isinstance(jobs, dict):
        return ""
    return "\n".join(iter_runs(job) for job in jobs.values() if isinstance(job, dict))


def job_display_name(job_id: str, job: dict[str, Any]) -> str:
    name = job.get("name")
    return name if isinstance(name, str) and name else job_id


def workflow_on(data: dict[str, Any]) -> Any:
    return data.get("on", data.get(True, {}))


def named_step_indexes(job: dict[str, Any]) -> dict[str, int]:
    return {
        step["name"]: index
        for index, step in enumerate(job.get("steps", []) or [])
        if isinstance(step, dict) and isinstance(step.get("name"), str)
    }


def named_step(job: dict[str, Any], name: str) -> dict[str, Any]:
    return next(
        (
            step
            for step in job.get("steps", []) or []
            if isinstance(step, dict) and step.get("name") == name
        ),
        {},
    )


def shell_commands(run_text: Any) -> list[str]:
    if not isinstance(run_text, str):
        return []
    return [
        line.strip()
        for line in executable_shell_lines(run_text)
        if line.strip() and not line.lstrip().startswith("#")
    ]


def validate_workflow_roles(workflow_data: dict[Path, dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    workflow_names = {
        name
        for data in workflow_data.values()
        if isinstance((name := data.get("name")), str)
    }
    for path, data in sorted(workflow_data.items()):
        if re.search(
            r"\bscripts/validation/documents\.py\s+cross-links\b",
            workflow_run_text(data),
        ):
            errors.append(
                f"{path}: cross-links is local-only and cannot run in GitHub Actions"
            )
        on_block = workflow_on(data)
        if not isinstance(on_block, dict):
            continue
        workflow_run = on_block.get("workflow_run")
        if not isinstance(workflow_run, dict):
            continue
        upstreams = workflow_run.get("workflows")
        if not isinstance(upstreams, list) or not upstreams:
            errors.append(
                f"{path}: `workflow_run.workflows` must name at least one upstream workflow"
            )
            continue
        for upstream in upstreams:
            if not isinstance(upstream, str) or not upstream:
                errors.append(
                    f"{path}: `workflow_run.workflows` entries must be non-empty strings"
                )
                continue
            if upstream not in workflow_names:
                errors.append(f"{path}: unknown upstream workflow `{upstream}`")

    ci_path = WORKFLOW_DIR / "ci-global.yml"
    ci_data = workflow_data.get(ci_path)
    if ci_data is None:
        errors.append(f"{ci_path}: retained template CI workflow is missing")

    versioned_path = WORKFLOW_DIR / "release.yml"
    versioned = workflow_data.get(versioned_path)
    if versioned is None:
        errors.append(
            f"{versioned_path}: explicit versioned release workflow is missing"
        )
    else:
        events = workflow_on(versioned)
        dispatch = events.get("workflow_dispatch") if isinstance(events, dict) else None
        inputs = dispatch.get("inputs") if isinstance(dispatch, dict) else None
        if not isinstance(events, dict) or set(events) != {"workflow_dispatch"}:
            errors.append(
                f"{versioned_path}: release must require explicit dispatch only"
            )
        if (
            not isinstance(inputs, dict)
            or any(
                not isinstance(inputs.get(name), dict)
                or not inputs[name].get("required")
                for name in ("mode", "version", "main_oid")
            )
            or inputs.get("mode", {}).get("options") != ["prepare", "publish"]
        ):
            errors.append(
                f"{versioned_path}: dispatch requires prepare/publish mode, version and fixed main_oid"
            )
        jobs = versioned.get("jobs")
        job = jobs.get("version-release") if isinstance(jobs, dict) else None
        if (
            not isinstance(jobs, dict)
            or set(jobs) != {"version-release"}
            or not isinstance(job, dict)
        ):
            errors.append(f"{versioned_path}: release requires one version-release job")
        else:
            if job.get("permissions") != {
                "contents": "write",
                "pull-requests": "write",
            }:
                errors.append(
                    f"{versioned_path}: release permissions must be scoped to contents and PR writes"
                )
            indexes = named_step_indexes(job)
            ordered = (
                "Verify trusted dispatch",
                "Checkout trusted main",
                "Generate exact changelog on main",
                "Commit reviewed changelog candidate",
                "Validate committed changelog candidate",
                "Publish changelog review branch",
                "Publish verified release",
            )
            positions = [indexes.get(name, -1) for name in ordered]
            if -1 in positions or positions != sorted(positions):
                errors.append(
                    f"{versioned_path}: release steps must verify, prepare, validate, review, then publish in order"
                )
            checkout_check = named_step(
                job, "Verify exact main checkout for publication"
            )
            lint_check = named_step(job, "Check lint and format before publication")
            checkout_commands = shell_commands(checkout_check.get("run"))
            lint_commands = shell_commands(lint_check.get("run"))
            if (
                any(
                    sum(
                        isinstance(step, dict) and step.get("name") == name
                        for step in job.get("steps", [])
                    )
                    != 1
                    for name in (
                        "Verify exact main checkout for publication",
                        "Check lint and format before publication",
                        "Publish verified release",
                    )
                )
                or indexes.get("Verify exact main checkout for publication", -1) < 0
                or indexes.get("Check lint and format before publication", -1) < 0
                or not (
                    indexes.get("Checkout trusted main", -1)
                    < indexes["Verify exact main checkout for publication"]
                    < indexes["Check lint and format before publication"]
                    < indexes.get("Publish verified release", -1)
                )
                or checkout_check.get("if") != "${{ inputs.mode == 'publish' }}"
                or checkout_check.get("env") != {"MAIN_OID": "${{ inputs.main_oid }}"}
                or checkout_check.get("continue-on-error") not in (None, False, "false")
                or checkout_commands
                != [
                    "set -euo pipefail",
                    '[[ "$(git rev-parse --verify \'HEAD^{commit}\')" == "$MAIN_OID" ]] || {',
                    "echo 'The publication checkout differs from the selected main commit.' >&2",
                    "exit 1",
                    "}",
                ]
                or lint_check.get("if") != "${{ inputs.mode == 'publish' }}"
                or lint_check.get("continue-on-error") not in (None, False, "false")
                or checkout_check.get("working-directory") not in (None, ".")
                or lint_check.get("working-directory") not in (None, ".")
                or checkout_check.get("shell") not in (None, "bash")
                or lint_check.get("shell") not in (None, "bash")
                or any(
                    not isinstance(environment, dict)
                    or any(
                        not isinstance(name, str)
                        or name == "PROJECT_TEMPLATE_ROOT"
                        or name.startswith("GIT_")
                        for name in environment
                    )
                    for environment in (
                        versioned.get("env", {}),
                        job.get("env", {}),
                        named_step(job, "Checkout trusted main").get("env", {}),
                        checkout_check.get("env", {}),
                        lint_check.get("env", {}),
                    )
                )
                or lint_commands
                != [
                    "set -euo pipefail",
                    "BASE_SHA=\"$(git rev-parse --verify 'HEAD^')\"",
                    'bash scripts/ws.sh validate --profile lint-format --base "$BASE_SHA"',
                ]
                or any(
                    defaults.get("run", {}).get("working-directory") not in (None, ".")
                    or defaults.get("run", {}).get("shell") not in (None, "bash")
                    for defaults in (
                        versioned.get("defaults", {}),
                        job.get("defaults", {}),
                    )
                    if isinstance(defaults, dict)
                    and isinstance(defaults.get("run", {}), dict)
                )
            ):
                errors.append(
                    f"{versioned_path}: lint-format must verify exact main and execute before publication"
                )
            trusted = named_step(job, "Verify trusted dispatch")
            if not all(
                marker in str(trusted.get("run", ""))
                for marker in ("refs/heads/main", "DISPATCH_SHA", "MAIN_OID")
            ):
                errors.append(
                    f"{versioned_path}: dispatch must bind main ref and exact OID before checkout"
                )
            checkout = named_step(job, "Checkout trusted main")
            checkout_with = checkout.get("with")
            if (
                not isinstance(checkout_with, dict)
                or checkout_with.get("ref") != "main"
                or checkout_with.get("fetch-depth") != 0
                or checkout_with.get("persist-credentials") is not False
            ):
                errors.append(
                    f"{versioned_path}: release checkout must use full trusted main history without persisted credentials"
                )
            prepare = named_step(job, "Generate exact changelog on main")
            publish = named_step(job, "Publish verified release")
            if (
                VERSIONED_RELEASE_HELPER not in str(prepare.get("run", ""))
                or " prepare " not in str(prepare.get("run", ""))
                or prepare.get("if") != "${{ inputs.mode == 'prepare' }}"
            ):
                errors.append(
                    f"{versioned_path}: prepare mode must invoke versioned release helper"
                )
            if (
                VERSIONED_RELEASE_HELPER not in str(publish.get("run", ""))
                or " publish " not in str(publish.get("run", ""))
                or publish.get("if") != "${{ inputs.mode == 'publish' }}"
            ):
                errors.append(
                    f"{versioned_path}: publish mode must invoke versioned release helper"
                )
            validation = str(
                named_step(job, "Validate committed changelog candidate").get("run", "")
            )
            if not all(
                command in validation
                for command in (
                    "python3 scripts/validation/runtime.py doc-governance",
                    "python3 scripts/validation/workspace.py template-distribution --strict",
                )
            ):
                errors.append(
                    f"{versioned_path}: committed changelog requires governance and strict distribution checks"
                )
            review = str(
                named_step(job, "Publish changelog review branch").get("run", "")
            )
            if not all(
                marker in review
                for marker in (
                    "gh pr create",
                    "gh pr edit",
                    "--base main",
                    "git push origin",
                )
            ):
                errors.append(
                    f"{versioned_path}: prepare mode must publish a review PR to main"
                )
        if not repository_path(VERSIONED_RELEASE_HELPER).is_file():
            errors.append(
                f"{versioned_path}: missing helper `{VERSIONED_RELEASE_HELPER}`"
            )

    if "template-distribution-strict" not in profiles.PROFILES.get("release", ()):
        errors.append("release profile must own strict distribution")

    release_path = WORKFLOW_DIR / "release-template-pr.yml"
    release_data = workflow_data.get(release_path)
    if release_data is None:
        errors.append(f"{release_path}: retained strict release workflow is missing")
    else:
        release_text = workflow_run_text(release_data)
        if RELEASE_PR_HELPER not in release_text:
            errors.append(
                f"{release_path}: release PR body must be rendered by "
                f"`{RELEASE_PR_HELPER}`"
            )
        if not repository_path(RELEASE_PR_HELPER).exists():
            errors.append(f"{release_path}: missing helper `{RELEASE_PR_HELPER}`")
        jobs = release_data.get("jobs")
        release_job = jobs.get("prepare-release-pr") if isinstance(jobs, dict) else None
        materialize = (
            named_step(release_job, "Materialize release branch and open PR")
            if isinstance(release_job, dict)
            else {}
        )
        commands = shell_commands(materialize.get("run"))
        ordered_commands = (
            ("rsync -a --delete", False),
            ("git --literal-pathspecs add", False),
            ("if git diff --cached --quiet", False),
            ("git commit", False),
            ("bash scripts/ws.sh validate --profile release", True),
            ("git push origin", False),
        )
        positions = [
            next(
                (
                    index
                    for index, command in enumerate(commands)
                    if command == expected
                    or (not exact and command.startswith(expected))
                ),
                -1,
            )
            for expected, exact in ordered_commands
        ]
        if -1 in positions or positions != sorted(positions):
            errors.append(
                f"{release_path}: materialized release must stage owned files, detect no-op, commit the candidate, validate the strict release profile, then publish"
            )
        if any(
            marker in release_text
            for marker in ("git add -A", "git add .", "pip install --upgrade pip")
        ):
            errors.append(
                f"{release_path}: release preparation must avoid blanket staging and mutable pip self-upgrade"
            )

    diagnostics_path = WORKFLOW_DIR / "ai-remediation.yml"
    diagnostics = workflow_data.get(diagnostics_path)
    if diagnostics is not None:
        on_block = workflow_on(diagnostics)
        workflow_run = (
            on_block.get("workflow_run") if isinstance(on_block, dict) else None
        )
        if not isinstance(workflow_run, dict) or "branches" in workflow_run:
            errors.append(
                f"{diagnostics_path}: failed-run diagnostics must accept named upstream heads from every branch"
            )
        upstreams = (
            workflow_run.get("workflows") if isinstance(workflow_run, dict) else None
        )
        expected_upstreams = [
            workflow_data.get(path, {}).get("name")
            for path in AI_DIAGNOSTIC_UPSTREAM_PATHS
        ]
        if (
            not isinstance(upstreams, list)
            or not all(isinstance(upstream, str) for upstream in upstreams)
            or not all(isinstance(upstream, str) for upstream in expected_upstreams)
            or len(upstreams) != len(expected_upstreams)
            or set(upstreams) != set(expected_upstreams)
        ):
            errors.append(
                f"{diagnostics_path}: failed-run diagnostics must name the approved upstream workflows"
            )
    return errors


def validate_workflow_identities(
    workflow_data: dict[Path, dict[str, Any]],
) -> list[str]:
    """Validate derived identities and the small set of stable evidence lanes."""

    errors: list[str] = []
    workflow_name_locations: dict[str, list[str]] = defaultdict(list)
    job_id_locations: dict[str, list[str]] = defaultdict(list)
    job_display_locations: dict[str, list[str]] = defaultdict(list)

    for path, data in workflow_data.items():
        workflow_name = data.get("name")
        if isinstance(workflow_name, str):
            workflow_name_locations[workflow_name].append(str(path))
        jobs = data.get("jobs")
        if not isinstance(jobs, dict):
            continue
        for job_id, job in jobs.items():
            if not isinstance(job, dict):
                continue
            job_id_locations[str(job_id)].append(str(path))
            job_display_locations[job_display_name(str(job_id), job)].append(
                f"{path}: job `{job_id}`"
            )

    for workflow_name, locations in sorted(workflow_name_locations.items()):
        if len(locations) > 1:
            errors.append(
                f"duplicate workflow display name `{workflow_name}` appears in {locations}"
            )
    for job_id, locations in sorted(job_id_locations.items()):
        if len(locations) > 1:
            errors.append(
                f"duplicate workflow job id `{job_id}` appears in {locations}"
            )
    for display_name, locations in sorted(job_display_locations.items()):
        if len(locations) > 1:
            errors.append(
                f"duplicate workflow job display name `{display_name}` appears in {locations}"
            )

    for path, contract in REQUIRED_EVIDENCE_LANES.items():
        data = workflow_data.get(path)
        if data is None:
            errors.append(f"{path}: required evidence workflow is missing")
            continue
        expected_workflow_name = contract["workflow_name"]
        if data.get("name") != expected_workflow_name:
            errors.append(
                f"{path}: workflow display name must stay "
                f"`{expected_workflow_name}`, got `{data.get('name')}`"
            )
        jobs = data.get("jobs")
        if not isinstance(jobs, dict):
            continue
        for job_id, expected_display in contract["jobs"].items():
            job = jobs.get(job_id)
            if not isinstance(job, dict):
                errors.append(f"{path}: required evidence job `{job_id}` is missing")
                continue
            actual_display = job_display_name(job_id, job)
            if actual_display != expected_display:
                errors.append(
                    f"{path}: job `{job_id}` display name must stay "
                    f"`{expected_display}`, got `{actual_display}`"
                )
    return errors


def validate_coverage_check_contract() -> list[str]:
    errors: list[str] = []
    path = Path(COVERAGE_CHECK)
    absolute_path = repository_path(path)
    if not absolute_path.exists():
        return [f"{COVERAGE_CHECK}: coverage check script is missing"]

    text = absolute_path.read_text(encoding="utf-8", errors="ignore")
    helper_path = repository_path("scripts/lib/stack-discovery.sh")
    helper_text = (
        helper_path.read_text(encoding="utf-8", errors="ignore")
        if helper_path.exists()
        else ""
    )
    required_check_markers = {
        "QUALITY CHECK SKIPPED",
        "stack_discovery_has_active_stack_roots",
    }
    required_discovery_markers = {
        "package.json",
        "pyproject.toml",
        "go.mod",
        "Cargo.toml",
    }
    for marker in sorted(required_check_markers):
        if marker not in text:
            errors.append(
                f"{COVERAGE_CHECK}: missing conditional coverage marker `{marker}`"
            )
    for marker in sorted(required_discovery_markers):
        if marker not in text and marker not in helper_text:
            errors.append(
                f"{COVERAGE_CHECK}: missing conditional coverage discovery marker `{marker}`"
            )
    return errors
