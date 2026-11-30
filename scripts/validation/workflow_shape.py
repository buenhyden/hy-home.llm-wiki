#!/usr/bin/env python3
"""Validate one workflow file's events, branches, permissions, and steps."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import re
import sys
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from delivery_scan import (  # noqa: E402
    SCRIPT_REF_RE,
    iter_runs,
    repository_path,
)

FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


TAG_OR_BRANCH_RE = re.compile(r"^[A-Za-z0-9_./-]+$")


DIRECT_PROTECTED_PUSH_RE = re.compile(
    r"git\s+push(?:\s+--[A-Za-z0-9_=:/.-]+)*\s+origin\s+"
    r"(?:(?:refs/heads/)?(?:main|dev)|HEAD:(?:refs/heads/)?(?:main|dev))\b"
)


FORCE_PUSH_RE = re.compile(
    r"git\s+push[^\n]*(?:(?:--force(?:-with-lease)?|-f)(?:\s|$)|\s[\"']?\+[^\s\"']+)"
)


AUTO_MERGE_RE = re.compile(
    r"(gh\s+pr\s+merge|auto-merge|enablePullRequestAutoMerge)", re.IGNORECASE
)


AUTO_APPROVE_RE = re.compile(
    r"(gh\s+pr\s+review\b[^\n]*(?:--approve|-a)\b|"
    r"createReview\s*\(|"
    r"event\s*:\s*['\"]APPROVE['\"]|"
    r"PullRequestReviewEvent\s*:\s*APPROVE)",
    re.IGNORECASE,
)

SKIP_CI_RE = re.compile(
    r"\[(?:skip ci|ci skip|no ci|skip actions|actions skip)\]", re.I
)


STACK_PATH_RE = re.compile(r"\b(web|server|app|desktop|monitoring|tests)/")


REQUIRED_BRANCHES = {"main", "dev"}


PR_CONCURRENCY_GROUP = (
    "${{ github.workflow }}-${{ github.event_name }}-"
    "${{ github.event.pull_request.number || github.ref }}"
)


REQUIRED_PR_ACTIVITY_TYPES = {
    "labeler.yml": ("opened", "synchronize", "reopened"),
    "pr-lint.yml": ("opened", "edited", "synchronize", "reopened"),
}


PROHIBITED_EVENTS = {"pull_request_target"}


CHECKOUT_CREDENTIALS_ALLOWLIST: set[tuple[str, str, str]] = set()


PROHIBITED_INLINE_RELEASE_EVIDENCE = (
    "<<'PR_BODY'",
    "SPEC-0076",
    "PR #40",
    "v0.3.0",
    "All commands passed as hosted workflow evidence",
)


AI_DIAGNOSTIC_STEPS = (
    "Collect failed run metadata",
    "Report Diagnostics Disposition",
    "Retain Collected Diagnostics",
)


AI_METADATA_ENV = {
    "RUN_ID": "${{ github.event.workflow_run.id }}",
    "EVENT": "${{ github.event.workflow_run.event }}",
    "HEAD_SHA": "${{ github.event.workflow_run.head_sha }}",
    "HEAD_BRANCH": "${{ github.event.workflow_run.head_branch }}",
    "CONCLUSION": "${{ github.event.workflow_run.conclusion }}",
    "RUN_URL": "${{ github.event.workflow_run.html_url }}",
}


AI_COLLECTOR_COMMANDS = (
    "set -euo pipefail",
    "mkdir -p _workspace/diagnostics/ci",
    'metadata_file="_workspace/diagnostics/ci/failed-run-metadata.txt"',
    "{",
    "printf 'run_id=%s\\n' \"${RUN_ID}\"",
    "printf 'event=%s\\n' \"${EVENT}\"",
    "printf 'head_sha=%s\\n' \"${HEAD_SHA}\"",
    "printf 'head_branch=%s\\n' \"${HEAD_BRANCH}\"",
    "printf 'conclusion=%s\\n' \"${CONCLUSION}\"",
    "printf 'url=%s\\n' \"${RUN_URL}\"",
    '} > "${metadata_file}"',
)


AI_REPORTER_COMMANDS = (
    'echo "Collected CI failure diagnostics for workflow run ${{ github.event.workflow_run.id }}."',
    'echo "Policy: diagnostics only; this job dispatches no agent and changes no protected branch."',
    'echo "Review the retained ci-failure-diagnostics artifact to continue triage."',
)


AI_DIAGNOSTIC_UPLOAD_ACTION = (
    "actions/upload-artifact@043fb46d1a93c77aae656e7c1c64a875d1fc6a0a"
)


AI_DIAGNOSTIC_UPLOAD_WITH = {
    "name": "ci-failure-diagnostics",
    "path": "_workspace/diagnostics/ci/",
    "if-no-files-found": "error",
    "retention-days": 7,
}


def precommit_gitleaks_version() -> str:
    """Return the Gitleaks version the local hook pins; CI must scan with the same one."""
    try:
        config = yaml.safe_load(
            repository_path(".pre-commit-config.yaml").read_text(encoding="utf-8")
        )
    except (OSError, yaml.YAMLError):
        config = None
    if not isinstance(config, dict):
        return "<missing .pre-commit-config.yaml gitleaks rev>"
    for repo in config.get("repos", []):
        if repo.get("repo") == "https://github.com/gitleaks/gitleaks":
            return str(repo["rev"]).removeprefix("v")
    return "<missing .pre-commit-config.yaml gitleaks rev>"


def is_first_party_action(ref: str) -> bool:
    return ref.startswith("actions/")


def iter_step_payload_text(job: dict[str, Any]) -> str:
    chunks = [iter_runs(job)]
    for step in job.get("steps", []) or []:
        if isinstance(step, dict):
            with_block = step.get("with")
            if isinstance(with_block, dict):
                chunks.extend(str(value) for value in with_block.values())
    return "\n".join(chunks)


def workflow_on(data: dict[str, Any]) -> Any:
    return data.get("on", data.get(True, {}))


def shell_commands(run_text: Any) -> list[str]:
    if not isinstance(run_text, str):
        return []
    return [
        line.strip()
        for line in run_text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def workflow_event_names(on_block: Any) -> set[str]:
    if isinstance(on_block, str):
        return {on_block}
    if isinstance(on_block, list) and all(isinstance(item, str) for item in on_block):
        return set(on_block)
    if isinstance(on_block, dict):
        return {str(key) for key in on_block.keys()}
    return set()


def workflow_has_write_permissions(data: dict[str, Any]) -> bool:
    jobs = data.get("jobs")
    if not isinstance(jobs, dict):
        return False
    for job in jobs.values():
        if not isinstance(job, dict):
            continue
        permissions = job.get("permissions")
        if isinstance(permissions, str) and "write" in permissions:
            return True
        if isinstance(permissions, dict) and any(
            value in {"write", "write-all"} for value in permissions.values()
        ):
            return True
    return False


def codeql_languages_include_actions(step: dict[str, Any]) -> bool:
    uses = step.get("uses")
    if not isinstance(uses, str):
        return False
    action = uses.rsplit("@", 1)[0].lower()
    if action != "github/codeql-action/init":
        return False
    with_block = step.get("with")
    if not isinstance(with_block, dict):
        return False
    languages = with_block.get("languages")
    if isinstance(languages, str):
        return "actions" in {
            language.strip() for language in languages.split(",") if language.strip()
        }
    if isinstance(languages, list):
        return "actions" in {str(language).strip() for language in languages}
    return False


def step_uses_action(step: dict[str, Any], expected_action: str) -> bool:
    uses = step.get("uses")
    if not isinstance(uses, str):
        return False
    return uses.rsplit("@", 1)[0].lower() == expected_action


def normalize_branches(value: Any) -> set[str] | None:
    if value is None:
        return None
    if isinstance(value, str):
        return {value}
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return set(value)
    return set()


def validate_branch_filters(path: Path, data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    on_block = workflow_on(data)
    if not isinstance(on_block, dict):
        for event_name in sorted(
            workflow_event_names(on_block) & {"push", "pull_request"}
        ):
            errors.append(
                f"{path}: `{event_name}` must use explicit branches {sorted(REQUIRED_BRANCHES)}"
            )
        return errors
    for event_name in ("push", "pull_request"):
        if event_name not in on_block:
            continue
        event = on_block.get(event_name)
        if not isinstance(event, dict):
            errors.append(
                f"{path}: `{event_name}` must use explicit branches {sorted(REQUIRED_BRANCHES)}"
            )
            continue
        if event_name == "push" and "tags" in event and "branches" not in event:
            continue
        branches = normalize_branches(event.get("branches"))
        required = REQUIRED_BRANCHES
        if branches != required:
            errors.append(
                f"{path}: `{event_name}` branches must be {sorted(required)}, got {sorted(branches or [])}"
            )
    return errors


def requires_concurrency(data: dict[str, Any]) -> bool:
    on_block = workflow_on(data)
    event_names = workflow_event_names(on_block)
    if {"pull_request", "workflow_run", "schedule"} & event_names:
        return True
    if workflow_has_write_permissions(data):
        return True
    if not isinstance(on_block, dict):
        return False
    push = on_block.get("push")
    return isinstance(push, dict) and ("branches" in push or "tags" in push)


def validate_events(path: Path, data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    on_block = workflow_on(data)
    event_names = workflow_event_names(on_block)
    for event_name in sorted(PROHIBITED_EVENTS & event_names):
        errors.append(f"{path}: `{event_name}` is prohibited for this template")
    if requires_concurrency(data) and "concurrency" not in data:
        errors.append(
            f"{path}: branch/workflow-run/schedule/tag/write workflows must declare top-level `concurrency`"
        )
    if "pull_request" in event_names and "issues" not in event_names:
        concurrency = data.get("concurrency")
        group = concurrency.get("group") if isinstance(concurrency, dict) else None
        if group != PR_CONCURRENCY_GROUP:
            errors.append(
                f"{path}: pull-request concurrency must use workflow, event, "
                "pull-request number, and full-ref identity"
            )
    expected_types = REQUIRED_PR_ACTIVITY_TYPES.get(path.name)
    if expected_types is not None and isinstance(on_block, dict):
        pull_request = on_block.get("pull_request")
        actual_types = (
            pull_request.get("types") if isinstance(pull_request, dict) else None
        )
        if actual_types != list(expected_types):
            errors.append(
                f"{path}: pull-request activity types must be {list(expected_types)}"
            )
    return errors


def validate_permissions(prefix: str, permissions: Any) -> list[str]:
    errors: list[str] = []
    if isinstance(permissions, str):
        errors.append(f"{prefix}: `permissions` must be a least-privilege mapping")
        if permissions == "write-all":
            errors.append(f"{prefix}: `permissions: write-all` is prohibited")
        return errors
    if not isinstance(permissions, dict):
        errors.append(f"{prefix}: `permissions` must be a mapping")
        return errors
    for scope, value in permissions.items():
        if value == "write-all":
            errors.append(f"{prefix}: `{scope}: write-all` is prohibited")
    return errors


def token_env_is_used(run_text: str, token_name: str) -> bool:
    return token_name in run_text


def checkout_persists_credentials(step: dict[str, Any]) -> bool:
    with_block = step.get("with")
    if not isinstance(with_block, dict):
        return True
    value = with_block.get("persist-credentials")
    return value is True or (isinstance(value, str) and value.lower() == "true")


def checkout_credentials_allowed(path: Path, job_id: str, step: dict[str, Any]) -> bool:
    step_name = step.get("name", "")
    return (path.name, job_id, step_name) in CHECKOUT_CREDENTIALS_ALLOWLIST


def validate_workflow(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        source_text = repository_path(path).read_text(encoding="utf-8")
        data = yaml.safe_load(source_text)
    except Exception as exc:  # noqa: BLE001 - report parser detail
        return [f"{path}: YAML parse failed: {exc}"]

    if not isinstance(data, dict):
        return [f"{path}: workflow must be a mapping"]

    if path.name == "release-template-pr.yml":
        for literal in PROHIBITED_INLINE_RELEASE_EVIDENCE:
            if literal.casefold() in source_text.casefold():
                errors.append(
                    f"{path}: release PR body contains stale inline evidence "
                    f"`{literal}`"
                )

    for key in ("name", "jobs"):
        if key not in data:
            errors.append(f"{path}: missing required top-level key `{key}`")
    if "permissions" in data:
        errors.append(
            f"{path}: workflow-level `permissions` is prohibited; set job-level permissions"
        )
    if "on" not in data and True not in data:
        errors.append(f"{path}: missing required top-level key `on`")
    errors.extend(validate_branch_filters(path, data))
    errors.extend(validate_events(path, data))

    jobs = data.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        errors.append(f"{path}: `jobs` must be a non-empty mapping")
        return errors
    if path.name == "ai-remediation.yml" and set(jobs) != {"on-failure"}:
        errors.append(
            f"{path}: metadata-only diagnostics must contain only the `on-failure` job"
        )

    for job_id, job in jobs.items():
        if not isinstance(job, dict):
            errors.append(f"{path}: job `{job_id}` must be a mapping")
            continue
        prefix = f"{path}: job `{job_id}`"
        if not job.get("runs-on"):
            errors.append(f"{prefix}: missing `runs-on`")
        if "permissions" not in job:
            errors.append(f"{prefix}: missing job-level `permissions`")
        else:
            errors.extend(validate_permissions(prefix, job.get("permissions")))
        if "timeout-minutes" not in job:
            errors.append(f"{prefix}: missing `timeout-minutes`")
        steps = job.get("steps")
        if not isinstance(steps, list) or not steps:
            errors.append(f"{prefix}: `steps` must be non-empty")
            continue

        codeql_actions_analysis = any(
            isinstance(step, dict) and codeql_languages_include_actions(step)
            for step in steps
        )
        codeql_analyze = any(
            isinstance(step, dict)
            and step_uses_action(step, "github/codeql-action/analyze")
            for step in steps
        )
        required_artifact_upload = any(
            isinstance(step, dict) and step_uses_action(step, "actions/upload-artifact")
            for step in steps
        )
        run_text = iter_runs(job)
        step_payload_text = iter_step_payload_text(job)
        permissions = job.get("permissions")
        if path.name == "ai-remediation.yml":
            if set(job) != {
                "runs-on",
                "timeout-minutes",
                "permissions",
                "if",
                "steps",
            }:
                errors.append(
                    f"{prefix}: metadata-only diagnostics job must keep the fixed execution schema"
                )
            if permissions != {}:
                errors.append(
                    f"{prefix}: metadata-only diagnostics require empty permissions"
                )
            if any(
                isinstance(step, dict) and step_uses_action(step, "actions/checkout")
                for step in steps
            ):
                errors.append(
                    f"{prefix}: metadata-only diagnostics must not checkout code"
                )
            if any(marker in run_text for marker in ("scripts/", "git ", "artifacts")):
                errors.append(
                    f"{prefix}: metadata-only diagnostics must not execute repository or failed-run content"
                )
            for required_fragment in (
                "run_id=%s",
                "event=%s",
                "head_sha=%s",
                "head_branch=%s",
                "conclusion=%s",
                "url=%s",
            ):
                if required_fragment not in run_text:
                    errors.append(
                        f"{prefix}: metadata-only diagnostics are missing `{required_fragment}`"
                    )
            step_names = [
                step.get("name") if isinstance(step, dict) else None for step in steps
            ]
            if step_names != list(AI_DIAGNOSTIC_STEPS):
                errors.append(
                    f"{prefix}: metadata-only diagnostics must use the fixed metadata, disposition, and upload steps"
                )
            if job.get("env"):
                errors.append(
                    f"{prefix}: metadata-only diagnostics must not declare job-level environment data"
                )
            collector = steps[0] if isinstance(steps[0], dict) else {}
            if set(collector) != {"name", "env", "run"}:
                errors.append(
                    f"{prefix}: metadata collector must keep the fixed execution schema"
                )
            if collector.get("env") != AI_METADATA_ENV:
                errors.append(
                    f"{prefix}: metadata collector environment must match the six-field allowlist"
                )
            if tuple(shell_commands(collector.get("run"))) != AI_COLLECTOR_COMMANDS:
                errors.append(
                    f"{prefix}: metadata collector contains execution outside the allowlist"
                )
            reporter = steps[1] if len(steps) > 1 and isinstance(steps[1], dict) else {}
            if set(reporter) != {"name", "run"}:
                errors.append(
                    f"{prefix}: diagnostics disposition must keep the fixed execution schema"
                )
            if (
                reporter.get("env")
                or tuple(shell_commands(reporter.get("run"))) != AI_REPORTER_COMMANDS
            ):
                errors.append(
                    f"{prefix}: diagnostics disposition must remain metadata-only reporting"
                )
            uploader = steps[2] if len(steps) > 2 and isinstance(steps[2], dict) else {}
            if uploader != {
                "name": AI_DIAGNOSTIC_STEPS[2],
                "uses": AI_DIAGNOSTIC_UPLOAD_ACTION,
                "with": AI_DIAGNOSTIC_UPLOAD_WITH,
            }:
                errors.append(
                    f"{prefix}: diagnostics upload must retain only the fixed metadata artifact"
                )
            for step in steps:
                if not isinstance(step, dict) or "uses" not in step:
                    continue
                if not step_uses_action(step, "actions/upload-artifact"):
                    errors.append(
                        f"{prefix}: metadata-only diagnostics may only use the artifact upload action"
                    )
        if codeql_analyze and "continue-on-error" in job:
            errors.append(f"{prefix}: CodeQL analysis failures must propagate")
        if required_artifact_upload and "continue-on-error" in job:
            errors.append(f"{prefix}: required artifact failures must propagate")
        if DIRECT_PROTECTED_PUSH_RE.search(run_text):
            errors.append(f"{prefix}: direct push to protected branch is prohibited")
        if FORCE_PUSH_RE.search(run_text):
            errors.append(f"{prefix}: generated branch history rewriting is prohibited")
        if AUTO_MERGE_RE.search(run_text):
            errors.append(f"{prefix}: auto-merge behavior is prohibited")
        if AUTO_APPROVE_RE.search(step_payload_text):
            errors.append(f"{prefix}: workflow PR auto-approval is prohibited")
        if "git commit" in run_text and SKIP_CI_RE.search(run_text):
            errors.append(f"{prefix}: generated commits must not skip CI")
        for script_ref in SCRIPT_REF_RE.findall(run_text):
            if not repository_path(script_ref).exists():
                errors.append(f"{prefix}: references missing script `{script_ref}`")
        if STACK_PATH_RE.search(run_text):
            errors.append(
                f"{prefix}: active workflow references stack/example path; keep stack workflows under examples/"
            )
        if (
            isinstance(permissions, dict)
            and permissions.get("pull-requests") == "write"
            and AUTO_MERGE_RE.search(run_text)
        ):
            errors.append(
                f"{prefix}: pull-requests: write cannot combine with auto-merge"
            )

        for index, step in enumerate(steps, start=1):
            if not isinstance(step, dict):
                errors.append(f"{prefix}: step {index} must be a mapping")
                continue
            if codeql_actions_analysis and step_uses_action(
                step, "github/codeql-action/autobuild"
            ):
                errors.append(
                    f"{prefix}: step {index} must not run CodeQL autobuild for `languages: actions`"
                )
            step_run = step.get("run")
            step_env = step.get("env")
            if isinstance(step_run, str) and isinstance(step_env, dict):
                for token_name in ("GITHUB_TOKEN", "GH_TOKEN"):
                    if token_name in step_env and not token_env_is_used(
                        step_run, token_name
                    ):
                        errors.append(
                            f"{prefix}: step {index} declares unused `{token_name}` env"
                        )
            uses = step.get("uses")
            if not isinstance(uses, str):
                continue
            if "@" not in uses:
                errors.append(f"{prefix}: step {index} action `{uses}` missing ref")
                continue
            action, ref = uses.rsplit("@", 1)
            normalized_action = action.lower()
            with_block = step.get("with")
            if normalized_action == "actions/upload-artifact":
                absence = (
                    with_block.get("if-no-files-found")
                    if isinstance(with_block, dict)
                    else None
                )
                if absence != "error":
                    errors.append(
                        f"{prefix}: step {index} required artifact must set `if-no-files-found: error`"
                    )
                if "continue-on-error" in step:
                    errors.append(
                        f"{prefix}: step {index} required artifact failures must propagate"
                    )
            if normalized_action == "gitleaks/gitleaks-action":
                environment = step.get("env")
                expected_gitleaks = precommit_gitleaks_version()
                if (
                    not isinstance(environment, dict)
                    or str(environment.get("GITLEAKS_VERSION")) != expected_gitleaks
                ):
                    errors.append(
                        f"{prefix}: step {index} must freeze Gitleaks {expected_gitleaks}"
                        " from .pre-commit-config.yaml"
                    )
                upload_artifact = (
                    environment.get("GITLEAKS_ENABLE_UPLOAD_ARTIFACT")
                    if isinstance(environment, dict)
                    else None
                )
                if upload_artifact is not False and upload_artifact != "false":
                    errors.append(
                        f"{prefix}: step {index} must disable built-in artifact upload"
                    )
            if normalized_action == "github/codeql-action/analyze":
                upload = (
                    with_block.get("upload") if isinstance(with_block, dict) else None
                )
                if (
                    upload
                    != "${{ vars.CODE_SCANNING_REQUIRED == 'true' && 'always' || 'never' }}"
                ):
                    errors.append(
                        f"{prefix}: step {index} must select CodeQL upload as `always` or `never`"
                    )
                if "continue-on-error" in step:
                    errors.append(
                        f"{prefix}: step {index} CodeQL analysis failures must propagate"
                    )
            if action == "actions/checkout" and checkout_persists_credentials(step):
                if not checkout_credentials_allowed(path, job_id, step):
                    errors.append(
                        f"{prefix}: step {index} checkout must set `persist-credentials: false`"
                    )
            if is_first_party_action(action):
                continue
            if not FULL_SHA_RE.fullmatch(ref):
                errors.append(
                    f"{prefix}: step {index} third-party action `{uses}` must pin a full SHA"
                )
            elif not TAG_OR_BRANCH_RE.fullmatch(ref):
                errors.append(f"{prefix}: step {index} action ref `{ref}` is invalid")

    return errors
