#!/usr/bin/env python3
"""Validate the active PR, application and security producer boundaries."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import re
import sys
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from delivery_scan import WORKFLOW_DIR, executable_shell_lines, iter_runs  # noqa: E402
import workflow_shape  # noqa: E402


def workflow_on(data: dict[str, Any]) -> Any:
    return data.get("on", data.get(True, {}))


def shell_commands(run_text: Any) -> list[str]:
    if not isinstance(run_text, str):
        return []
    return [
        line.strip()
        for line in executable_shell_lines(run_text)
        if line.strip() and not line.lstrip().startswith("#")
    ]


def workflow_run_text(data: dict[str, Any]) -> str:
    jobs = data.get("jobs")
    if not isinstance(jobs, dict):
        return ""
    return "\n".join(iter_runs(job) for job in jobs.values() if isinstance(job, dict))


def validate_ci_skip_substitutes(
    workflow_data: dict[Path, dict[str, Any]], *, root: Path
) -> list[str]:
    """Require one reachable producer at each current PR/security boundary.

    The public name is retained for existing delivery callers; current CI has
    no SKIP declarations. A PR's selected validation, application verification,
    Gitleaks scan and scheduled/manual deep security are distinct producers.
    """
    errors: list[str] = []
    ci_path = WORKFLOW_DIR / "ci-global.yml"
    security_path = WORKFLOW_DIR / "ci-security.yml"

    def fail(path: Path, detail: str) -> None:
        errors.append(f"{path}: CI_PHASE_OWNER {detail}")

    def reachable_run(
        path: Path,
        data: dict,
        job: dict,
        step: dict,
        detail: str,
        *,
        exact_run: bool = False,
    ) -> None:
        context: dict = {}
        for parent in (data, job):
            defaults = parent.get("defaults", {})
            run_defaults = (
                defaults.get("run", {}) if isinstance(defaults, dict) else None
            )
            if not isinstance(run_defaults, dict):
                fail(path, f"{detail} run defaults must be a literal mapping")
                continue
            context.update(run_defaults)
        context.update(
            {key: step[key] for key in ("shell", "working-directory") if key in step}
        )
        if context.get("shell") not in (None, "bash") or context.get(
            "working-directory"
        ) not in (None, "."):
            fail(path, f"{detail} must execute Bash in the repository root")
        if path == ci_path:
            effective_env: dict = {}
            for parent in (data, job, step):
                values = parent.get("env", {})
                if not isinstance(values, dict):
                    fail(path, f"{detail} environment must be a literal mapping")
                    continue
                effective_env.update(values)
            if "SKIP" in effective_env and effective_env["SKIP"] != "":
                fail(path, f"{detail} inherits a nonempty pre-commit SKIP")
        if not exact_run and re.search(
            r"\|\|\s*(?:true|:|exit\s+0)\b|;\s*exit\s+0\b",
            str(step.get("run", "")),
        ):
            fail(path, f"{detail} masks command failure")

    try:
        config = yaml.safe_load((root / ".pre-commit-config.yaml").read_text("utf-8"))
        hooks = [hook for repo in config["repos"] for hook in repo["hooks"]]
        if not all(isinstance(hook, dict) for hook in hooks):
            raise ValueError("hook declaration must be a mapping")
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError):
        return [".pre-commit-config.yaml: CI_PHASE_OWNER hook declarations unavailable"]
    for hook_id, expected_stage in (
        ("validate-docs-schema", "pre-commit"),
        ("verify-application", "manual"),
    ):
        found = [hook for hook in hooks if hook.get("id") == hook_id]
        if len(found) != 1 or found[0].get("stages", ["pre-commit"]) != [
            expected_stage
        ]:
            fail(
                Path(".pre-commit-config.yaml"),
                f"{hook_id} must have one {expected_stage} owner",
            )

    ci = workflow_data.get(ci_path, {})
    ci_events = workflow_on(ci)
    if not isinstance(ci_events, dict) or set(ci_events) != {"pull_request"}:
        fail(
            ci_path,
            "PR purpose validation must have only pull_request trigger; push repeats QA",
        )
    else:
        pr = ci_events.get("pull_request")
        if (
            not isinstance(pr, dict)
            or workflow_shape.normalize_branches(pr.get("branches")) != {"dev", "main"}
            or set(pr) - {"branches", "types"}
        ):
            fail(
                ci_path,
                "PR purpose validation must cover dev/main without path restriction",
            )
    ci_jobs = ci.get("jobs", {})
    ci_job = ci_jobs.get("pre-commit", {}) if isinstance(ci_jobs, dict) else {}
    steps = ci_job.get("steps", []) if isinstance(ci_job, dict) else []
    if not isinstance(steps, list):
        steps = []
    if (
        not steps
        or ci_job.get("if") is not None
        or ci_job.get("continue-on-error") not in (None, False, "false")
        or "needs" in ci_job
    ):
        fail(ci_path, "PR quality job must be unconditional and propagate failure")
    named = [
        (index, step) for index, step in enumerate(steps) if isinstance(step, dict)
    ]
    application_condition = (
        "${{ steps.impact_plan.outputs.application_required == 'true' }}"
    )
    plan_steps = [
        (index, step) for index, step in named if step.get("id") == "impact_plan"
    ]
    plan_index = plan_steps[0][0] if len(plan_steps) == 1 else -1
    if plan_index < 0:
        fail(ci_path, "PR application scope must have one impact_plan step")
    else:
        plan_step = steps[plan_index]
        plan_run = str(plan_step.get("run", ""))
        if (
            plan_step.get("if") is not None
            or plan_step.get("continue-on-error") not in (None, False, "false")
            or plan_step.get("env")
            != {"BASE_SHA": "${{ github.event.pull_request.base.sha }}"}
            or shell_commands(plan_run)
            != [
                "set -euo pipefail",
                "[[ \"$BASE_SHA\" =~ ^[0-9a-f]{40}$ ]] || { echo 'PR base SHA is required.' >&2; exit 1; }",
                "candidate_sha=\"$(git rev-parse --verify 'HEAD^{commit}')\"",
                "python3 scripts/validation/plan_contract.py \\",
                "--execute \\",
                '--plan "$RUNNER_TEMP/impact-plan.json" \\',
                '--base "$BASE_SHA" --stage pr --candidate "$candidate_sha" \\',
                '--github-output "$GITHUB_OUTPUT" \\',
                "--installer .github/checks/install-validation-toolchain.sh",
            ]
        ):
            fail(
                ci_path, "PR application scope plan must classify the exact base safely"
            )
        reachable_run(ci_path, ci, ci_job, plan_step, "PR application scope plan")
    if ci_job.get("outputs") != {
        "application_required": "${{ steps.impact_plan.outputs.application_required }}"
    }:
        fail(ci_path, "PR application scope output must come from impact_plan")

    def producer(
        path: Path, entries: list[tuple[int, dict]], marker: str, detail: str
    ) -> int:
        matches = [
            (index, step)
            for index, step in entries
            if any(
                command == marker
                or (detail != "PR stage selector" and command.startswith(f"{marker} "))
                for command in shell_commands(step.get("run"))
            )
        ]
        if len(matches) != 1:
            fail(path, f"{detail} must have exactly one producer")
            return -1
        index, step = matches[0]
        expected_condition = (
            application_condition if detail == "application verifier" else None
        )
        if (
            step.get("if") != expected_condition
            or step.get("continue-on-error") not in (None, False, "false")
            or step.get("working-directory") not in (None, ".")
        ):
            fail(
                path, f"{detail} must execute in repository root and propagate failure"
            )
        expected_run = (
            "pre-commit run verify-application --hook-stage manual --all-files"
            if detail == "application verifier"
            else marker
        )
        if detail != "PR stage selector" and shell_commands(step.get("run")) != [
            expected_run
        ]:
            fail(path, f"{detail} must execute its exact command without a wrapper")
        if path == ci_path:
            reachable_run(path, ci, ci_job, step, detail)
        else:
            reachable_run(path, security, deep, step, detail)
        return index

    application = producer(
        ci_path, named, "pre-commit run verify-application", "application verifier"
    )
    if application >= 0 and shell_commands(steps[application].get("run")) != [
        "pre-commit run verify-application --hook-stage manual --all-files"
    ]:
        fail(ci_path, "application verifier must invoke its manual hook exactly")
    if min(plan_index, application) < 0 or not plan_index < application:
        fail(
            ci_path,
            "PR controller and application producer are out of order",
        )
    summaries = [
        step
        for step in steps
        if isinstance(step, dict) and step.get("name") == "Summarize PR verification"
    ]
    if (
        len(summaries) != 1
        or summaries[0].get("if") != "${{ always() }}"
        or summaries[0].get("continue-on-error") not in (None, False, "false")
        or summaries[0].get("env")
        != {
            "CONTROLLER_RESULT": "${{ steps.impact_plan.outcome }}",
            "APPLICATION_TOOLS_RESULT": "${{ steps.application_tools.outcome }}",
            "APPLICATION_RESULT": "${{ steps.application_validation.outcome }}",
            "APPLICATION_REQUIRED": "${{ steps.impact_plan.outputs.application_required }}",
        }
        or not all(
            marker in str(summaries[0].get("run", ""))
            for marker in (
                '[[ "$CONTROLLER_RESULT" == success ]] || exit 1',
                '[[ "$APPLICATION_TOOLS_RESULT" == success && "$APPLICATION_RESULT" == success ]] || exit 1',
                '[[ "$APPLICATION_REQUIRED" == false ]] || exit 1',
                "Application verifier: N/A (no applicable active stack)",
            )
        )
    ):
        fail(
            ci_path,
            "PR summary must bind canonical applicability and propagate failure",
        )
    coverage_candidate = (
        ci_jobs.get("test-coverage") if isinstance(ci_jobs, dict) else None
    )
    coverage_job = coverage_candidate if isinstance(coverage_candidate, dict) else {}
    coverage_steps = coverage_job.get("steps", [])
    coverage_condition = (
        "${{ needs.pre-commit.outputs.application_required == 'true' }}"
    )
    required_coverage_steps = (
        "Record document-only coverage N/A",
        "Checkout Repository",
        "Materialize full checkout",
        "Produce conditional stack coverage when available",
        "Enforce project coverage threshold",
    )
    coverage_named = (
        [
            (index, step)
            for index, step in enumerate(coverage_steps)
            if isinstance(step, dict)
        ]
        if isinstance(coverage_steps, list)
        else []
    )
    coverage_positions = [
        [index for index, step in coverage_named if step.get("name") == name]
        for name in required_coverage_steps
    ]
    ordered_coverage = (
        all(len(positions) == 1 for positions in coverage_positions)
        and [positions[0] for positions in coverage_positions]
        == sorted(positions[0] for positions in coverage_positions)
        and coverage_positions[0] == [0]
    )
    if (
        not isinstance(coverage_steps, list)
        or coverage_job.get("needs") != "pre-commit"
        or coverage_job.get("if") != "${{ always() }}"
        or coverage_job.get("continue-on-error") not in (None, False, "false")
        or not ordered_coverage
        or any(
            coverage_steps[positions[0]].get("if") != coverage_condition
            or coverage_steps[positions[0]].get("continue-on-error")
            not in (None, False, "false")
            for positions in coverage_positions[1:]
            if positions
        )
    ):
        fail(ci_path, "coverage must be gated by the exact PR application output")
    elif (
        coverage_steps[0].get("if") != "${{ always() }}"
        or coverage_steps[0].get("continue-on-error") not in (None, False, "false")
        or coverage_steps[0].get("env")
        != {
            "APPLICATION_REQUIRED": "${{ needs.pre-commit.outputs.application_required }}",
            "PR_RESULT": "${{ needs.pre-commit.result }}",
        }
        or shell_commands(coverage_steps[0].get("run"))
        != [
            "set -euo pipefail",
            "[[ \"$PR_RESULT\" == success ]] || { echo 'PR verification did not succeed; coverage is unavailable.' >&2; exit 1; }",
            'case "$APPLICATION_REQUIRED" in',
            "true) ;;",
            "false) echo 'Coverage N/A: no applicable active application stack.' >> \"$GITHUB_STEP_SUMMARY\" ;;",
            "*) echo 'Application impact output is missing or invalid.' >&2; exit 1 ;;",
            "esac",
        ]
    ):
        fail(ci_path, "document-only coverage N/A must be explicit and fail closed")
    if ordered_coverage:
        expected_runs = {
            2: [
                "set -euo pipefail",
                "git sparse-checkout disable",
                'if [ "$(git config --bool --get core.sparseCheckout 2>/dev/null || true)" = true ]; then',
                'echo "Full checkout still has sparse mode enabled." >&2',
                "exit 1",
                "fi",
                "test -f .github/checks/install-stack-toolchain.sh || {",
                'echo "Missing stack toolchain installer." >&2',
                "exit 1",
                "}",
                "test -f .github/checks/check-coverage.sh || {",
                'echo "Missing coverage check." >&2',
                "exit 1",
                "}",
            ],
            3: 'bash .github/checks/prepare-coverage.sh "${COVERAGE_FILE:-coverage/coverage.xml}"',
            4: 'bash .github/checks/check-coverage.sh "${COVERAGE_FILE:-coverage/coverage.xml}"',
        }
        for name_index, expected in expected_runs.items():
            step = coverage_steps[coverage_positions[name_index][0]]
            run = step.get("run")
            actual = shell_commands(run) if name_index == 2 else run
            if actual != expected:
                fail(
                    ci_path,
                    f"coverage {required_coverage_steps[name_index]} must execute its exact command",
                )
            reachable_run(
                ci_path,
                ci,
                coverage_job,
                step,
                f"coverage {required_coverage_steps[name_index]}",
                exact_run=True,
            )

    security = workflow_data.get(security_path, {})
    security_events = workflow_on(security)
    if not isinstance(security_events, dict) or set(security_events) != {
        "pull_request",
        "schedule",
        "workflow_dispatch",
    }:
        fail(
            security_path, "security events must be PR, schedule and explicit dispatch"
        )
    security_jobs = security.get("jobs", {})
    audit = (
        security_jobs.get("security-audit", {})
        if isinstance(security_jobs, dict)
        else {}
    )
    audit_steps = audit.get("steps", []) if isinstance(audit, dict) else []
    if (
        audit.get("if") is not None
        or audit.get("continue-on-error") not in (None, False, "false")
        or "needs" in audit
    ):
        fail(
            security_path, "PR Gitleaks job must be unconditional and propagate failure"
        )
    if not isinstance(audit_steps, list):
        audit_steps = []
    scanners = [
        step
        for step in audit_steps
        if isinstance(step, dict)
        and workflow_shape.step_uses_action(step, "gitleaks/gitleaks-action")
    ]
    if (
        len(scanners) != 1
        or scanners[0].get("if") is not None
        or scanners[0].get("continue-on-error") not in (None, False, "false")
    ):
        fail(security_path, "PR Gitleaks scanner must run once and propagate failure")
    deep = (
        security_jobs.get("security-deep", {})
        if isinstance(security_jobs, dict)
        else {}
    )
    deep_steps = deep.get("steps", []) if isinstance(deep, dict) else []
    if not isinstance(deep_steps, list):
        deep_steps = []
    if (
        deep.get("if")
        != "${{ github.event_name == 'schedule' || github.event_name == 'workflow_dispatch' }}"
        or deep.get("continue-on-error") not in (None, False, "false")
        or "needs" in deep
    ):
        fail(
            security_path,
            "deep security must be limited to schedule/manual events and propagate failure",
        )
    deep_entries = [
        (i, step) for i, step in enumerate(deep_steps) if isinstance(step, dict)
    ]
    deep_run = producer(
        security_path,
        deep_entries,
        "bash scripts/qa/validate-security.sh",
        "deep security verification",
    )
    if deep_run < 0:
        fail(security_path, "deep security verification must execute")
    for path, data in workflow_data.items():
        text = workflow_run_text(data)
        if "--skip-js-lint" in text or re.search(r"\bSKIP\s*=", text):
            fail(path, "unowned skip of security or hook checks")
    return errors
