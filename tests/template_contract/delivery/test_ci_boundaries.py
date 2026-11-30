"""Exercise CI identity selection and delivery failure boundaries."""

from __future__ import annotations

import copy
import json
import os
import shlex
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import shutil

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/validation"))
import profiles  # noqa: E402
import repo_metadata  # noqa: E402
import workflow_roles  # noqa: E402
import workflow_shape  # noqa: E402


def workflow(name: str) -> dict:
    return yaml.safe_load((ROOT / ".github/workflows" / name).read_text())


def step_by_name(name: str, step_name: str) -> dict:
    document = workflow(name)
    return next(
        step
        for job in document["jobs"].values()
        for step in job["steps"]
        if step.get("name") == step_name
    )


def run_git(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *arguments], cwd=root, capture_output=True, text=True, check=False
    )


def initialize_git_repository(root: Path) -> None:
    root.mkdir(parents=True)
    for arguments in (
        ("init", "-q"),
        ("config", "user.name", "Fixture"),
        ("config", "user.email", "fixture@example.com"),
    ):
        result = run_git(root, *arguments)
        if result.returncode != 0:
            raise AssertionError(result.stdout + result.stderr)


def release_staging_fragment() -> str:
    run_text = step_by_name(
        "release-template-pr.yml", "Materialize release branch and open PR"
    )["run"]
    start = run_text.index("rsync -a --delete")
    end = run_text.index("if git diff --cached --quiet")
    return run_text[start:end]


def release_publish_fragment() -> str:
    run_text = step_by_name(
        "release-template-pr.yml", "Materialize release branch and open PR"
    )["run"]
    start = run_text.index('remote_ref="refs/remotes/origin/${RELEASE_BRANCH}"')
    end = run_text.index('existing_pr="$(gh pr list')
    return run_text[start:end]


class CiBoundaryTests(unittest.TestCase):
    def test_pr_and_pr_diagnostic_jobs_declare_ephemeral_runner_label(self) -> None:
        """Every job reachable from a PR event declares the isolated runner pool."""
        checked = []
        for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            events = data.get("on", data.get(True, {}))
            if not isinstance(events, dict) or not (
                {"pull_request", "workflow_run"} & set(events)
            ):
                continue
            for name, job in data["jobs"].items():
                condition = job.get("if", "")
                if "github.event_name == 'schedule'" in condition:
                    continue
                checked.append((path.name, name))
                self.assertIn(
                    "project-template-pr-ephemeral",
                    job.get("runs-on", []),
                    f"{path.name}/{name}",
                )
        self.assertTrue(checked)

    def test_metadata_jobs_reject_elevated_pr_target_event(self) -> None:
        """PR metadata workflows cannot elevate into a write-token event."""
        for name in ("labeler.yml",):
            with self.subTest(name=name):
                data = workflow(name)
                self.assertEqual([], workflow_shape.validate_events(Path(name), data))
                elevated = copy.deepcopy(data)
                event = elevated.get("on", elevated.get(True))
                event["pull_request_target"] = event.pop("pull_request")
                errors = workflow_shape.validate_events(Path(name), elevated)
                self.assertTrue(
                    any("pull_request_target" in error for error in errors), errors
                )

    def test_pr_summary_reports_failed_or_missing_producers_as_failure(self) -> None:
        """An always-run summary must preserve the actual producer outcome."""
        job = workflow("ci-global.yml")["jobs"]["pre-commit"]
        summary_step = next(
            step
            for step in job["steps"]
            if step.get("name") == "Summarize PR verification"
        )
        self.assertIn("always()", summary_step["if"])
        cases = (
            (
                {
                    "CONTROLLER_RESULT": "failure",
                    "APPLICATION_REQUIRED": "",
                },
                1,
            ),
            (
                {
                    "CONTROLLER_RESULT": "success",
                    "APPLICATION_REQUIRED": "false",
                },
                0,
            ),
            (
                {
                    "CONTROLLER_RESULT": "success",
                    "APPLICATION_REQUIRED": "true",
                    "APPLICATION_TOOLS_RESULT": "success",
                    "APPLICATION_RESULT": "failure",
                },
                1,
            ),
        )
        for values, expected_status in cases:
            with (
                self.subTest(values=values),
                tempfile.TemporaryDirectory() as directory,
            ):
                summary = Path(directory) / "summary.md"
                result = subprocess.run(
                    ["bash", "-c", summary_step["run"]],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                    env={
                        **os.environ,
                        "GITHUB_STEP_SUMMARY": str(summary),
                        "CONTROLLER_RESULT": "",
                        "APPLICATION_REQUIRED": "",
                        "APPLICATION_TOOLS_RESULT": "",
                        "APPLICATION_RESULT": "",
                        **values,
                    },
                )
                self.assertEqual(expected_status, result.returncode, result.stderr)
                content = summary.read_text(encoding="utf-8")
                self.assertIn(values["CONTROLLER_RESULT"], content)
                self.assertNotIn("PASS", content)

    def test_coverage_metadata_rejects_implicit_or_missing_threshold(self) -> None:
        current = (ROOT / ".github/checks/check-coverage.sh").read_text(
            encoding="utf-8"
        )
        marker = 'COVERAGE_THRESHOLD="${COVERAGE_THRESHOLD:-}"'
        self.assertIn(marker, current)
        template = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(
            encoding="utf-8"
        )
        checklist = repo_metadata.CONDITIONAL_COVERAGE_MARKERS[0]
        self.assertIn(checklist, template)
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory)
            check = fixture / ".github/checks/check-coverage.sh"
            check.parent.mkdir(parents=True)
            pr_template = fixture / ".github/PULL_REQUEST_TEMPLATE.md"
            with (
                mock.patch.object(repo_metadata, "ROOT", fixture),
                mock.patch.object(repo_metadata, "GITHUB_DIR", fixture / ".github"),
            ):
                for replacement in (
                    "",
                    'COVERAGE_THRESHOLD="${COVERAGE_THRESHOLD:-90}"',
                ):
                    with self.subTest(replacement=replacement):
                        check.write_text(
                            current.replace(marker, replacement), encoding="utf-8"
                        )
                        errors = repo_metadata.validate_coverage_check()
                        self.assertTrue(
                            any(
                                "missing conditional coverage marker" in error
                                for error in errors
                            ),
                            errors,
                        )
                pr_template.write_text(
                    template.replace(checklist, ""), encoding="utf-8"
                )
                self.assertIn(
                    ".github/PULL_REQUEST_TEMPLATE.md: missing project coverage threshold checklist wording",
                    repo_metadata.validate_pr_template(),
                )

    def test_null_branch_events_are_rejected(self) -> None:
        for event in ("push", "pull_request"):
            with self.subTest(event=event):
                errors = workflow_shape.validate_branch_filters(
                    Path("probe.yml"), {"on": {event: None}}
                )
                self.assertTrue(
                    any(
                        f"`{event}`" in error and "branches" in error
                        for error in errors
                    ),
                    errors,
                )

    def test_workflow_run_does_not_treat_head_branch_as_pr_base(self) -> None:
        self.assertEqual(
            [],
            workflow_shape.validate_branch_filters(
                Path("probe.yml"),
                {
                    "on": {
                        "workflow_run": {
                            "workflows": ["Named upstream"],
                            "types": ["completed"],
                        }
                    }
                },
            ),
        )

    def test_release_profile_preserves_reusable_checks(self) -> None:
        self.assertIn("release", profiles.PROFILES)
        self.assertEqual(
            tuple(
                "template-distribution-strict"
                if name == "template-distribution"
                else name
                for name in profiles.PROFILES["full"]
                if name != "contract-tests"
            ),
            profiles.PROFILES["release"],
        )

    def test_identity_and_target_branch_select_the_surface(self) -> None:
        helper = ROOT / ".github/checks/select-validation-context.sh"
        self.assertTrue(helper.is_file(), "CI identity selector must exist")
        for mode, branch, profile, release in (
            ("template", "dev", "full", "preview"),
            ("template", "main", "release", "distribution"),
            ("derived", "dev", "full", "none"),
            ("derived", "main", "full", "none"),
        ):
            with (
                self.subTest(mode=mode, branch=branch),
                tempfile.TemporaryDirectory() as temp,
            ):
                root = Path(temp)
                (root / ".project-template.json").write_text(
                    json.dumps(
                        {
                            "schema_version": 1,
                            "workspace_mode": mode,
                            "project_name": "Project-Template"
                            if mode == "template"
                            else "Example",
                        }
                    )
                )
                result = subprocess.run(
                    ["bash", str(helper), str(root), branch],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(
                    {"mode": mode, "profile": profile, "release_action": release},
                    dict(line.split("=", 1) for line in result.stdout.splitlines()),
                )

    def test_invalid_identity_or_branch_fails_selection(self) -> None:
        helper = ROOT / ".github/checks/select-validation-context.sh"
        self.assertTrue(helper.is_file(), "CI identity selector must exist")
        with tempfile.TemporaryDirectory() as temp:
            for branch in ("main", "unexpected"):
                result = subprocess.run(
                    ["bash", str(helper), temp, branch],
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(0, result.returncode)
                self.assertEqual("", result.stdout)
            (Path(temp) / ".project-template.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "workspace_mode": "derived",
                        "project_name": "Example",
                    }
                )
            )
            result = subprocess.run(
                ["bash", str(helper), temp, "unexpected"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(0, result.returncode)
            self.assertEqual("", result.stdout)

    def test_changelog_validates_before_publishing_and_does_not_skip_ci(self) -> None:
        steps = workflow("release.yml")["jobs"]["version-release"]["steps"]
        validation = next(
            i
            for i, step in enumerate(steps)
            if step.get("name") == "Validate committed changelog candidate"
        )
        publication = next(
            i
            for i, step in enumerate(steps)
            if step.get("name") == "Publish changelog review branch"
        )
        self.assertLess(validation, publication)
        self.assertNotIn("[skip ci]", "\n".join(step.get("run", "") for step in steps))

    def test_generated_commit_markers_are_checked_by_the_validator(self) -> None:
        for marker in (
            "",
            "[skip ci]",
            "[ci skip]",
            "[no ci]",
            "[skip actions]",
            "[actions skip]",
            "[SKIP CI]",
        ):
            with self.subTest(marker=marker), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "generated.yml"
                path.write_text(
                    yaml.safe_dump(
                        {
                            "name": "Generated commit",
                            "on": "workflow_dispatch",
                            "jobs": {
                                "generate": {
                                    "runs-on": "ubuntu-latest",
                                    "timeout-minutes": 5,
                                    "permissions": {"contents": "read"},
                                    "steps": [
                                        {
                                            "run": f'git commit -m "docs: update changelog {marker}"'
                                        }
                                    ],
                                }
                            },
                        }
                    ),
                    encoding="utf-8",
                )
                errors = workflow_shape.validate_workflow(path)
                expected = (
                    [f"{path}: job `generate`: generated commits must not skip CI"]
                    if marker
                    else []
                )
                self.assertEqual(expected, errors)

    def test_pr_quality_owner_rejects_missing_stage_or_duplicate_push_route(
        self,
    ) -> None:
        workflows = {
            Path(".github/workflows") / path.name: yaml.safe_load(
                path.read_text(encoding="utf-8")
            )
            for path in sorted((ROOT / ".github/workflows").glob("*.yml"))
        }
        self.assertEqual(
            [], workflow_roles.validate_ci_skip_substitutes(workflows, root=ROOT)
        )
        ci_path = Path(".github/workflows/ci-global.yml")
        for mutation in ("missing-pr-stage", "push-duplicate"):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(workflows)
                ci = changed[ci_path]
                if mutation == "missing-pr-stage":
                    steps = ci["jobs"]["pre-commit"]["steps"]
                    step = next(
                        step for step in steps if "--stage pr" in step.get("run", "")
                    )
                    step["run"] = "echo 'changed --stage pr'"
                else:
                    ci.get("on", ci.get(True))["push"] = {"branches": ["dev", "main"]}
                errors = workflow_roles.validate_ci_skip_substitutes(changed, root=ROOT)
                self.assertTrue(
                    any("CI_PHASE_OWNER" in error for error in errors), errors
                )

    def test_phase_owner_rejects_hidden_or_nonpropagating_checks(self) -> None:
        workflows = {
            Path(".github/workflows") / path.name: yaml.safe_load(
                path.read_text(encoding="utf-8")
            )
            for path in sorted((ROOT / ".github/workflows").glob("*.yml"))
        }
        ci_path = Path(".github/workflows/ci-global.yml")
        security_path = Path(".github/workflows/ci-security.yml")
        for mutation in (
            "audit-disabled",
            "deep-continued",
            "selector-masked",
            "selector-plan-only",
            "selector-unreachable",
            "outside-directory",
            "workflow-skips-app",
            "job-skips-app",
            "step-skips-app",
        ):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(workflows)
                if mutation == "audit-disabled":
                    changed[security_path]["jobs"]["security-audit"]["if"] = False
                elif mutation == "deep-continued":
                    changed[security_path]["jobs"]["security-deep"][
                        "continue-on-error"
                    ] = True
                elif mutation == "selector-masked":
                    step = next(
                        step
                        for step in changed[ci_path]["jobs"]["pre-commit"]["steps"]
                        if "--stage pr" in step.get("run", "")
                    )
                    step["run"] = step["run"].replace(
                        "--installer .github/checks/install-validation-toolchain.sh",
                        "--installer .github/checks/install-validation-toolchain.sh || true",
                    )
                elif mutation == "selector-plan-only":
                    step = next(
                        step
                        for step in changed[ci_path]["jobs"]["pre-commit"]["steps"]
                        if "--stage pr" in step.get("run", "")
                    )
                    step["run"] = step["run"].replace(
                        "--execute \\\n",
                        "",
                    )
                elif mutation == "selector-unreachable":
                    step = next(
                        step
                        for step in changed[ci_path]["jobs"]["pre-commit"]["steps"]
                        if "--stage pr" in step.get("run", "")
                    )
                    step["run"] = "if false; then\n" + step["run"] + "\nfi"
                elif mutation == "workflow-skips-app":
                    changed[ci_path]["env"] = {"SKIP": "verify-application"}
                elif mutation == "job-skips-app":
                    changed[ci_path]["jobs"]["pre-commit"]["env"] = {
                        "SKIP": "verify-application"
                    }
                elif mutation == "step-skips-app":
                    step = next(
                        step
                        for step in changed[ci_path]["jobs"]["pre-commit"]["steps"]
                        if "verify-application --hook-stage manual"
                        in step.get("run", "")
                    )
                    step["env"] = {"SKIP": "verify-application"}
                else:
                    changed[ci_path]["defaults"] = {
                        "run": {"working-directory": "../outside"}
                    }
                errors = workflow_roles.validate_ci_skip_substitutes(changed, root=ROOT)
                self.assertTrue(
                    any("CI_PHASE_OWNER" in error for error in errors), errors
                )

    def test_coverage_producers_must_execute_and_propagate_failure(self) -> None:
        workflows = {
            Path(".github/workflows") / path.name: yaml.safe_load(
                path.read_text(encoding="utf-8")
            )
            for path in sorted((ROOT / ".github/workflows").glob("*.yml"))
        }
        ci_path = Path(".github/workflows/ci-global.yml")
        for step_name in (
            "Produce conditional stack coverage when available",
            "Enforce project coverage threshold",
        ):
            for mutation in ("unreachable", "masked"):
                with self.subTest(step=step_name, mutation=mutation):
                    changed = copy.deepcopy(workflows)
                    steps = changed[ci_path]["jobs"]["test-coverage"]["steps"]
                    step = next(item for item in steps if item.get("name") == step_name)
                    original = step["run"]
                    step["run"] = (
                        f"if false; then\n  {original}\nfi"
                        if mutation == "unreachable"
                        else f"{original} || true"
                    )
                    errors = workflow_roles.validate_ci_skip_substitutes(
                        changed, root=ROOT
                    )
                    self.assertTrue(
                        any("CI_PHASE_OWNER" in error for error in errors), errors
                    )

        for mutation in ("na-gate-continued", "coverage-outside-directory"):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(workflows)
                coverage = changed[ci_path]["jobs"]["test-coverage"]
                if mutation == "na-gate-continued":
                    coverage["steps"][0]["continue-on-error"] = True
                else:
                    coverage["defaults"] = {"run": {"working-directory": "/tmp"}}
                errors = workflow_roles.validate_ci_skip_substitutes(changed, root=ROOT)
                self.assertTrue(
                    any("CI_PHASE_OWNER" in error for error in errors), errors
                )

    def test_actions_workflows_do_not_run_local_only_cross_links(self) -> None:
        workflows = {
            Path(".github/workflows") / path.name: yaml.safe_load(
                path.read_text(encoding="utf-8")
            )
            for path in sorted((ROOT / ".github/workflows").glob("*.yml"))
        }
        release_path = Path(".github/workflows/release.yml")
        release = workflows[release_path]
        runs = [
            step.get("run", "")
            for job in release["jobs"].values()
            for step in job.get("steps", ())
        ]
        self.assertFalse(any("documents.py cross-links" in run for run in runs))
        changed = copy.deepcopy(workflows)
        steps = changed[release_path]["jobs"]["version-release"]["steps"]
        validation = next(
            step
            for step in steps
            if step.get("name") == "Validate committed changelog candidate"
        )
        validation["run"] += "\npython3 scripts/validation/documents.py cross-links"
        errors = workflow_roles.validate_workflow_roles(changed)
        self.assertTrue(any("cross-links" in error for error in errors), errors)

    def test_pr_document_only_plan_gates_application_and_coverage(self) -> None:
        ci = workflow("ci-global.yml")
        quality = ci["jobs"]["pre-commit"]
        coverage = ci["jobs"]["test-coverage"]
        self.assertEqual(
            "${{ steps.impact_plan.outputs.application_required }}",
            quality.get("outputs", {}).get("application_required"),
        )
        plan = next(
            step for step in quality["steps"] if step.get("id") == "impact_plan"
        )
        self.assertIn("--execute", plan.get("run", ""))
        self.assertIn("scripts/validation/plan_contract.py", plan.get("run", ""))
        self.assertIn("--candidate", plan.get("run", ""))
        self.assertIn(
            "--installer .github/checks/install-validation-toolchain.sh",
            plan.get("run", ""),
        )
        condition = "${{ steps.impact_plan.outputs.application_required == 'true' }}"
        verifier = next(
            step
            for step in quality["steps"]
            if step.get("name") == "Run derived application verifier"
        )
        self.assertEqual(condition, verifier.get("if"))
        self.assertTrue(any("N/A" in step.get("run", "") for step in quality["steps"]))
        self.assertIn("pre-commit", coverage.get("needs", ()))
        gate = "${{ needs.pre-commit.outputs.application_required == 'true' }}"
        for name in (
            "Produce conditional stack coverage when available",
            "Enforce project coverage threshold",
        ):
            step = next(step for step in coverage["steps"] if step.get("name") == name)
            self.assertEqual(gate, step.get("if"), name)
        self.assertTrue(any("N/A" in step.get("run", "") for step in coverage["steps"]))

    def test_pr_plan_wiring_uses_canonical_candidate_helper(self) -> None:
        """The hosted job must pass the event base and checkout candidate to one verifier."""
        quality = workflow("ci-global.yml")["jobs"]["pre-commit"]
        plan = next(
            step for step in quality["steps"] if step.get("id") == "impact_plan"
        )
        command = plan["run"]
        self.assertIn("scripts/validation/plan_contract.py", command)
        self.assertIn('--base "$BASE_SHA"', command)
        self.assertIn("--stage pr", command)
        self.assertIn('--candidate "$candidate_sha"', command)
        self.assertIn('--github-output "$GITHUB_OUTPUT"', command)

    def test_local_validation_uses_selected_full_profile_without_hosted_proof(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".project-template.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "workspace_mode": "template",
                        "project_name": "Project-Template",
                    }
                ),
                encoding="utf-8",
            )
            selector = ROOT / ".github/checks/select-validation-context.sh"
            for branch, expected_profile in (("dev", "full"), ("main", "release")):
                with self.subTest(branch=branch):
                    # No hosted run, billing, producer-step or leaf proof is supplied.
                    selected = subprocess.run(
                        ["bash", str(selector), str(root), branch],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(0, selected.returncode, selected.stderr)
                    outputs = dict(
                        line.split("=", 1) for line in selected.stdout.splitlines()
                    )
                    self.assertEqual(expected_profile, outputs["profile"])
                    executed: list[str] = []

                    def failing_member(member: str, **_kwargs: object) -> int:
                        executed.append(member)
                        return int(member == "workspace-paths")

                    with mock.patch.object(profiles, "_report_unexecuted"):
                        status = profiles.run_profile(
                            outputs["profile"], root=root, member_runner=failing_member
                        )
                    self.assertEqual(1, status)
                    self.assertEqual(
                        list(profiles.PROFILES[expected_profile]), executed
                    )

    def test_security_deep_runs_only_on_trusted_scheduled_or_manual_main(self) -> None:
        data = workflow("ci-security.yml")
        events = data.get("on", data.get(True))
        self.assertNotIn("push", events)
        self.assertIn("pull_request", events)
        self.assertIn("schedule", events)
        self.assertIn("workflow_dispatch", events)
        audit = data["jobs"]["security-audit"]
        deep = data["jobs"]["security-deep"]
        self.assertFalse(
            any(
                "validate-security.sh" in step.get("run", "") for step in audit["steps"]
            )
        )
        self.assertIn("github.event_name == 'schedule'", deep["if"])
        self.assertIn("github.event_name == 'workflow_dispatch'", deep["if"])
        guard = next(
            step
            for step in deep["steps"]
            if step.get("name") == "Require trusted main ref"
        )
        self.assertIn("refs/heads/main", guard["run"])
        calls = [
            step
            for step in deep["steps"]
            if step.get("run", "").strip() == "bash scripts/qa/validate-security.sh"
        ]
        self.assertEqual(1, len(calls))
        self.assertNotIn("--skip-js-lint", calls[0]["run"])


class DeliveryEvidenceWorkflowTests(unittest.TestCase):
    def test_stale_automation_labels_without_closing(self) -> None:
        steps = workflow("stale.yml")["jobs"]["stale"]["steps"]
        stale = next(step for step in steps if "actions/stale" in step["uses"])
        self.assertEqual(-1, stale["with"]["days-before-close"])
        self.assertNotIn("will be closed", stale["with"]["stale-issue-message"])
        self.assertNotIn("will be closed", stale["with"]["stale-pr-message"])

    def test_generated_changelog_is_staged_before_validation(self) -> None:
        steps = workflow("release.yml")["jobs"]["version-release"]["steps"]
        names = [step.get("name") for step in steps]
        generate = names.index("Generate exact changelog on main")
        stage = names.index("Commit reviewed changelog candidate")
        validate = names.index("Validate committed changelog candidate")
        publish = names.index("Publish changelog review branch")
        self.assertLess(generate, stage)
        self.assertLess(stage, validate)
        self.assertLess(validate, publish)
        self.assertIn("git add -- CHANGELOG.md", steps[stage]["run"])
        self.assertIn("git diff --cached --quiet", steps[stage]["run"])
        self.assertIn("git merge-base --is-ancestor", steps[publish]["run"])
        self.assertNotRegex(
            steps[publish]["run"], r"git push[^\n]*(?:--force|--force-with-lease)"
        )

    def test_release_generated_branch_updates_are_safe_in_local_git(self) -> None:
        publish_script = release_publish_fragment()
        with tempfile.TemporaryDirectory() as temp:
            fixture = Path(temp)
            remote = fixture / "remote.git"
            remote.mkdir()
            self.assertEqual(0, run_git(remote, "init", "--bare", "-q").returncode)
            seed = fixture / "seed"
            initialize_git_repository(seed)
            (seed / "README.md").write_text("base\n", encoding="utf-8")
            self.assertEqual(0, run_git(seed, "add", "--", "README.md").returncode)
            self.assertEqual(0, run_git(seed, "commit", "-qm", "base").returncode)
            self.assertEqual(0, run_git(seed, "branch", "-M", "main").returncode)
            self.assertEqual(
                0, run_git(seed, "remote", "add", "origin", str(remote)).returncode
            )
            self.assertEqual(
                0, run_git(seed, "push", "-q", "origin", "main").returncode
            )

            def candidate(
                name: str, content: str, branch: str = "release/template-fixture"
            ) -> tuple[Path, subprocess.CompletedProcess[str]]:
                root = fixture / name
                cloned = subprocess.run(
                    ["git", "clone", "-q", "--branch", "main", str(remote), str(root)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(0, cloned.returncode, cloned.stdout + cloned.stderr)
                run_git(root, "config", "user.name", "Fixture")
                run_git(root, "config", "user.email", "fixture@example.com")
                (root / "release.txt").write_text(content, encoding="utf-8")
                self.assertEqual(
                    0, run_git(root, "add", "--", "release.txt").returncode
                )
                self.assertEqual(
                    0, run_git(root, "commit", "-qm", "release candidate").returncode
                )
                result = subprocess.run(
                    ["bash", "-eu", "-o", "pipefail", "-c", publish_script],
                    cwd=root,
                    env={**os.environ, "RELEASE_BRANCH": branch},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                return root, result

            created, result = candidate("created", "one\n")
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            branch = "refs/heads/release/template-fixture"
            first_remote = run_git(remote, "rev-parse", branch).stdout.strip()
            self.assertEqual(
                run_git(created, "rev-parse", "HEAD").stdout.strip(), first_remote
            )

            _same, result = candidate("same", "one\n")
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn("already contains", result.stdout)
            self.assertEqual(
                first_remote, run_git(remote, "rev-parse", branch).stdout.strip()
            )

            reviewed = fixture / "reviewed"
            cloned = subprocess.run(
                [
                    "git",
                    "clone",
                    "-q",
                    "--branch",
                    "release/template-fixture",
                    str(remote),
                    str(reviewed),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, cloned.returncode, cloned.stdout + cloned.stderr)
            run_git(reviewed, "config", "user.name", "Fixture")
            run_git(reviewed, "config", "user.email", "fixture@example.com")
            (reviewed / "review.txt").write_text("preserve\n", encoding="utf-8")
            self.assertEqual(0, run_git(reviewed, "add", "--", "review.txt").returncode)
            self.assertEqual(0, run_git(reviewed, "commit", "-qm", "review").returncode)
            self.assertEqual(
                0, run_git(reviewed, "push", "-q", "origin", "HEAD").returncode
            )
            divergent_remote = run_git(remote, "rev-parse", branch).stdout.strip()

            _diverged, result = candidate("diverged", "two\n")
            self.assertNotEqual(0, result.returncode)
            self.assertIn("diverged", result.stdout + result.stderr)
            self.assertEqual(
                divergent_remote, run_git(remote, "rev-parse", branch).stdout.strip()
            )

            ff_branch = "release/template-fast-forward"
            self.assertEqual(
                0, run_git(seed, "push", "-q", "origin", f"main:{ff_branch}").returncode
            )
            ff, result = candidate("fast-forward", "three\n", ff_branch)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(
                run_git(ff, "rev-parse", "HEAD").stdout.strip(),
                run_git(remote, "rev-parse", f"refs/heads/{ff_branch}").stdout.strip(),
            )

    def test_release_stages_only_materialized_files_and_owned_deletions(self) -> None:
        fragment = release_staging_fragment()
        self.assertIn("git --literal-pathspecs add", fragment)
        self.assertNotRegex(fragment, r"git add (?:-A|\.|--all)(?:\s|$)")
        run_text = step_by_name(
            "release-template-pr.yml", "Materialize release branch and open PR"
        )["run"]
        self.assertLess(
            run_text.index("if git diff --cached --quiet"),
            run_text.index("pre-commit install"),
        )
        self.assertLess(
            run_text.index("pre-commit install"),
            run_text.index("for hook in pre-commit commit-msg pre-push"),
        )
        self.assertLess(
            run_text.index("for hook in pre-commit commit-msg pre-push"),
            run_text.index("git commit"),
        )

        with tempfile.TemporaryDirectory() as temp:
            fixture = Path(temp)
            source = fixture / "source/preview"
            initialize_git_repository(source.parent)
            source.mkdir()
            (source / "same.md").write_text("same\n", encoding="utf-8")
            (source / "new.md").write_text("new\n", encoding="utf-8")
            adversarial = ":(glob)*.md"
            (source / adversarial).write_text("literal\n", encoding="utf-8")
            ignored = source / "__pycache__/noise.pyc"
            ignored.parent.mkdir()
            ignored.write_bytes(b"runtime noise")
            for name in ("same.md", "new.md", adversarial):
                shutil.copy2(source / name, source.parent / name)
            self.assertEqual(
                0,
                run_git(
                    source.parent, "add", "--", "same.md", "new.md", adversarial
                ).returncode,
            )
            self.assertEqual(
                0, run_git(source.parent, "commit", "-qm", "manifest").returncode
            )
            release = fixture / "release"
            initialize_git_repository(release)
            (release / "same.md").write_text("same\n", encoding="utf-8")
            (release / "deleted.md").write_text("delete\n", encoding="utf-8")
            self.assertEqual(
                0, run_git(release, "add", "--", "same.md", "deleted.md").returncode
            )
            self.assertEqual(0, run_git(release, "commit", "-qm", "base").returncode)
            environment = {
                **os.environ,
                "PREVIEW_SOURCE": "preview",
                "RUNNER_TEMP": str(fixture / "runner"),
            }
            (fixture / "runner").mkdir()

            result = subprocess.run(
                ["bash", "-eu", "-o", "pipefail", "-c", fragment],
                cwd=release,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            staged = run_git(release, "diff", "--cached", "--name-status", "-z")
            self.assertEqual(0, staged.returncode, staged.stdout + staged.stderr)
            records = [record for record in staged.stdout.split("\0") if record]
            self.assertIn("A", records)
            self.assertIn("D", records)
            self.assertIn("new.md", records)
            self.assertIn("deleted.md", records)
            self.assertIn(adversarial, records)
            self.assertNotIn("same.md", records)
            # Staging is complete even for adversarial preview bytes. The
            # release proof must reject this cache entry at commit time.
            self.assertIn("__pycache__/noise.pyc", records)

    def test_identical_release_materialization_has_empty_cached_diff(self) -> None:
        fragment = release_staging_fragment()
        with tempfile.TemporaryDirectory() as temp:
            fixture = Path(temp)
            source = fixture / "source/preview"
            initialize_git_repository(source.parent)
            source.mkdir()
            (source / "same.md").write_text("same\n", encoding="utf-8")
            shutil.copy2(source / "same.md", source.parent / "same.md")
            self.assertEqual(
                0, run_git(source.parent, "add", "--", "same.md").returncode
            )
            self.assertEqual(
                0, run_git(source.parent, "commit", "-qm", "manifest").returncode
            )
            release = fixture / "release"
            initialize_git_repository(release)
            (release / "same.md").write_text("same\n", encoding="utf-8")
            self.assertEqual(0, run_git(release, "add", "--", "same.md").returncode)
            self.assertEqual(0, run_git(release, "commit", "-qm", "base").returncode)
            runner = fixture / "runner"
            runner.mkdir()
            result = subprocess.run(
                ["bash", "-eu", "-o", "pipefail", "-c", fragment],
                cwd=release,
                env={
                    **os.environ,
                    "PREVIEW_SOURCE": "preview",
                    "RUNNER_TEMP": str(runner),
                },
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertEqual(
                0, run_git(release, "diff", "--cached", "--quiet").returncode
            )
            self.assertGreater((runner / "release-preview-paths.z").stat().st_size, 0)
            self.assertEqual(0, (runner / "release-deleted-paths.z").stat().st_size)

    def test_release_validation_precedes_publication(self) -> None:
        # The candidate is validated as the commit it publishes: validated
        # uncommitted, lifecycle-transitions reads every state `dev` already
        # reached as a new start against `main`.
        run_text = step_by_name(
            "release-template-pr.yml", "Materialize release branch and open PR"
        )["run"]
        ordered = (
            "rsync -a --delete",
            "git --literal-pathspecs add",
            "git diff --cached --quiet",
            "git commit",
            "bash scripts/ws.sh validate --profile release",
            "git push origin",
        )
        positions = [run_text.index(marker) for marker in ordered]
        self.assertEqual(sorted(positions), positions)

    def test_event_reachability_concurrency_and_metadata_boundaries(self) -> None:
        standard_group = "${{ github.workflow }}-${{ github.event_name }}-${{ github.event.pull_request.number || github.ref }}"
        for name in (
            "ci-global.yml",
            "ci-security.yml",
            "labeler.yml",
            "pr-lint.yml",
        ):
            with self.subTest(name=name):
                self.assertEqual(standard_group, workflow(name)["concurrency"]["group"])

        labeler_on = workflow("labeler.yml").get(
            "on", workflow("labeler.yml").get(True)
        )
        self.assertEqual(
            ["opened", "synchronize", "reopened"], labeler_on["pull_request"]["types"]
        )
        diagnostics = workflow("ai-remediation.yml")
        trigger = diagnostics.get("on", diagnostics.get(True))["workflow_run"]
        self.assertNotIn("branches", trigger)
        job = diagnostics["jobs"]["on-failure"]
        self.assertEqual({}, job["permissions"])
        self.assertFalse(
            any("checkout" in step.get("uses", "") for step in job["steps"])
        )
        payload = "\n".join(step.get("run", "") for step in job["steps"])
        for field in (
            "RUN_ID",
            "EVENT",
            "HEAD_SHA",
            "HEAD_BRANCH",
            "CONCLUSION",
            "RUN_URL",
        ):
            self.assertIn(field, payload)
        for forbidden in ("scripts/", "workflow_run.head_repository", "artifacts"):
            self.assertNotIn(forbidden, payload)

    def test_security_analysis_and_artifact_contracts(self) -> None:
        security = workflow("ci-security.yml")
        jobs = security["jobs"]
        gitleaks = next(
            step
            for step in jobs["security-audit"]["steps"]
            if "gitleaks-action" in step.get("uses", "")
        )
        self.assertEqual("8.30.0", gitleaks["env"]["GITLEAKS_VERSION"])
        self.assertEqual(False, gitleaks["env"]["GITLEAKS_ENABLE_UPLOAD_ARTIFACT"])
        upload = next(
            step
            for step in jobs["security-audit"]["steps"]
            if "upload-artifact" in step.get("uses", "")
        )
        self.assertEqual("${{ always() }}", upload["if"])
        self.assertEqual("gitleaks-results.sarif", upload["with"]["name"])
        self.assertEqual("results.sarif", upload["with"]["path"])
        self.assertEqual("error", upload["with"]["if-no-files-found"])
        self.assertEqual(1, upload["with"]["retention-days"])

        analyze = next(
            step
            for step in jobs["codeql-analyze"]["steps"]
            if "codeql-action/analyze" in step.get("uses", "")
        )
        self.assertNotIn("continue-on-error", analyze)
        self.assertEqual(
            "${{ vars.CODE_SCANNING_REQUIRED == 'true' && 'always' || 'never' }}",
            analyze["with"]["upload"],
        )
        self.assertFalse(
            any(
                step.get("name", "").startswith(("Warn when CodeQL", "Enforce CodeQL"))
                for step in jobs["codeql-analyze"]["steps"]
            )
        )

        for name in ("ai-remediation.yml",):
            with self.subTest(name=name):
                uploads = [
                    step
                    for job in workflow(name)["jobs"].values()
                    for step in job["steps"]
                    if "upload-artifact" in step.get("uses", "")
                ]
                self.assertTrue(uploads)
                self.assertTrue(
                    all(
                        step["with"].get("if-no-files-found") == "error"
                        for step in uploads
                    )
                )

    def test_validator_rejects_delivery_evidence_regressions(self) -> None:
        workflows = {
            Path(".github/workflows") / path.name: yaml.safe_load(
                path.read_text(encoding="utf-8")
            )
            for path in sorted((ROOT / ".github/workflows").glob("*.yml"))
        }
        self.assertEqual([], workflow_roles.validate_workflow_roles(workflows))
        self.assertEqual([], workflow_roles.validate_workflow_identities(workflows))

        def shape_errors(name: str, data: dict) -> list[str]:
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = Path(name)
                (root / path).write_text(yaml.safe_dump(data), encoding="utf-8")
                shutil.copy2(ROOT / ".pre-commit-config.yaml", root)
                with mock.patch.object(
                    workflow_shape,
                    "repository_path",
                    lambda relative, root=root: root / relative,
                ):
                    return workflow_shape.validate_workflow(path)

        dangling = copy.deepcopy(workflows)
        diagnostic = dangling[Path(".github/workflows/ai-remediation.yml")]
        diagnostic.get("on", diagnostic.get(True))["workflow_run"]["workflows"] = [
            "Missing Workflow"
        ]
        self.assertTrue(
            any(
                "unknown upstream workflow" in error
                for error in workflow_roles.validate_workflow_roles(dangling)
            )
        )
        for invalid_upstreams in ([], [{}]):
            with self.subTest(invalid_upstreams=invalid_upstreams):
                invalid = copy.deepcopy(workflows)
                diagnostic = invalid[Path(".github/workflows/ai-remediation.yml")]
                diagnostic.get("on", diagnostic.get(True))["workflow_run"][
                    "workflows"
                ] = invalid_upstreams
                errors = workflow_roles.validate_workflow_roles(invalid)
                self.assertTrue(
                    any("workflow_run.workflows" in error for error in errors), errors
                )

        unapproved_upstream = copy.deepcopy(workflows)
        unapproved_diagnostics = unapproved_upstream[
            Path(".github/workflows/ai-remediation.yml")
        ]
        unapproved_diagnostics.get("on", unapproved_diagnostics.get(True))[
            "workflow_run"
        ]["workflows"] = ["Release Template PR"]
        self.assertTrue(
            any(
                "approved upstream workflows" in error
                for error in workflow_roles.validate_workflow_roles(unapproved_upstream)
            )
        )

        early_publish = copy.deepcopy(workflows)
        release_steps = early_publish[
            Path(".github/workflows/release-template-pr.yml")
        ]["jobs"]["prepare-release-pr"]["steps"]
        materialize = next(
            step
            for step in release_steps
            if step.get("name") == "Materialize release branch and open PR"
        )
        materialize["run"] = materialize["run"].replace(
            "bash scripts/ws.sh validate --profile release", "echo release omitted"
        )
        self.assertTrue(
            any(
                "materialized release" in error
                for error in workflow_roles.validate_workflow_roles(early_publish)
            )
        )

        for command in ("bash scripts/ws.sh validate --profile release",):
            with self.subTest(masked_release_command=command):
                masked_release = copy.deepcopy(workflows)
                masked_steps = masked_release[
                    Path(".github/workflows/release-template-pr.yml")
                ]["jobs"]["prepare-release-pr"]["steps"]
                masked_materialize = next(
                    step
                    for step in masked_steps
                    if step.get("name") == "Materialize release branch and open PR"
                )
                before = masked_materialize["run"]
                masked_materialize["run"] = before.replace(
                    command, f"{command} || true", 1
                )
                self.assertNotEqual(before, masked_materialize["run"])
                errors = workflow_roles.validate_workflow_roles(masked_release)
                self.assertTrue(
                    any("materialized release" in error for error in errors), errors
                )

        validate_before_commit = copy.deepcopy(workflows)
        vbc_steps = validate_before_commit[
            Path(".github/workflows/release-template-pr.yml")
        ]["jobs"]["prepare-release-pr"]["steps"]
        vbc_materialize = next(
            step
            for step in vbc_steps
            if step.get("name") == "Materialize release branch and open PR"
        )
        # Move the commit back behind the release checks, the former order.
        run_text = vbc_materialize["run"]
        commit_start = run_text.index("git commit")
        commit_end = min(
            index
            for marker in (
                "gh auth setup-git",
                "bash scripts/ws.sh validate --profile release",
            )
            if (index := run_text.find(marker, commit_start)) != -1
        )
        commit_block = run_text[commit_start:commit_end]
        without_commit = run_text.replace(commit_block, "", 1)
        push_at = without_commit.index("gh auth setup-git")
        vbc_materialize["run"] = (
            without_commit[:push_at] + commit_block + without_commit[push_at:]
        )
        errors = workflow_roles.validate_workflow_roles(validate_before_commit)
        self.assertTrue(
            any("materialized release" in error for error in errors), errors
        )

        late_exact_release = copy.deepcopy(workflows)
        late_exact_steps = late_exact_release[
            Path(".github/workflows/release-template-pr.yml")
        ]["jobs"]["prepare-release-pr"]["steps"]
        late_exact_materialize = next(
            step
            for step in late_exact_steps
            if step.get("name") == "Materialize release branch and open PR"
        )
        release_checks = ("bash scripts/ws.sh validate --profile release",)
        for command in release_checks:
            late_exact_materialize["run"] = late_exact_materialize["run"].replace(
                command, f"{command} || true", 1
            )
        late_exact_materialize["run"] += "\n" + "\n".join(release_checks)
        errors = workflow_roles.validate_workflow_roles(late_exact_release)
        self.assertTrue(
            any("materialized release" in error for error in errors), errors
        )

        unsafe = copy.deepcopy(workflow("ci-security.yml"))
        unsafe["concurrency"]["group"] = "${{ github.workflow }}-${{ github.head_ref }}"
        self.assertTrue(
            any(
                "concurrency" in error
                for error in workflow_shape.validate_events(
                    Path("ci-security.yml"), unsafe
                )
            )
        )

        labeler = copy.deepcopy(workflow("labeler.yml"))
        labeler.get("on", labeler.get(True))["pull_request"]["types"].remove("reopened")
        self.assertTrue(
            any(
                "activity types" in error
                for error in workflow_shape.validate_events(
                    Path("labeler.yml"), labeler
                )
            )
        )

        diagnostics = copy.deepcopy(workflow("ai-remediation.yml"))
        diagnostics["jobs"]["on-failure"]["steps"].insert(
            0,
            {
                "uses": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
                "with": {"persist-credentials": False},
            },
        )
        diagnostics["jobs"]["on-failure"]["steps"][1]["env"] = {
            "EXTRA_PAYLOAD": "${{ toJSON(github.event.workflow_run) }}"
        }
        security = copy.deepcopy(workflow("ci-security.yml"))
        security_upload = next(
            step
            for step in security["jobs"]["security-audit"]["steps"]
            if "upload-artifact" in step.get("uses", "")
        )
        security_upload["with"]["if-no-files-found"] = "warn"
        codeql = next(
            step
            for step in security["jobs"]["codeql-analyze"]["steps"]
            if "codeql-action/analyze" in step.get("uses", "")
        )
        codeql["continue-on-error"] = True
        codeql["with"]["upload"] = False
        gitleaks = next(
            step
            for step in security["jobs"]["security-audit"]["steps"]
            if "gitleaks-action" in step.get("uses", "")
        )
        gitleaks["env"]["GITLEAKS_VERSION"] = "8.24.3"
        gitleaks["env"].pop("GITLEAKS_ENABLE_UPLOAD_ARTIFACT")

        for name, data, diagnostics_expected in (
            ("ai-remediation.yml", diagnostics, "must not checkout code"),
            ("ci-security.yml", security, "required artifact"),
        ):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = Path(name)
                (root / path).write_text(yaml.safe_dump(data), encoding="utf-8")
                shutil.copy2(ROOT / ".pre-commit-config.yaml", root)
                with mock.patch.object(
                    workflow_shape,
                    "repository_path",
                    lambda relative, root=root: root / relative,
                ):
                    errors = workflow_shape.validate_workflow(path)
                self.assertTrue(
                    any(diagnostics_expected in error for error in errors), errors
                )
                if name == "ai-remediation.yml":
                    for expected in ("fixed metadata", "six-field allowlist"):
                        self.assertTrue(
                            any(expected in error for error in errors), errors
                        )
                if name == "ci-security.yml":
                    for expected in (
                        "CodeQL analysis failures must propagate",
                        "select CodeQL upload",
                        "freeze Gitleaks 8.30.0",
                        "disable built-in artifact upload",
                    ):
                        self.assertTrue(
                            any(expected in error for error in errors), errors
                        )

        for step_index, original, replacement, expected in (
            (
                0,
                "set -euo pipefail",
                "set -euo pipefail; uname -a",
                "metadata collector contains execution outside the allowlist",
            ),
            (
                1,
                'echo "Collected CI failure diagnostics for workflow run',
                'echo "Collected CI failure diagnostics; uname -a; echo "',
                "diagnostics disposition must remain metadata-only reporting",
            ),
        ):
            with self.subTest(metadata_step=step_index):
                command_suffix = copy.deepcopy(workflow("ai-remediation.yml"))
                step = command_suffix["jobs"]["on-failure"]["steps"][step_index]
                before = step["run"]
                step["run"] = before.replace(original, replacement, 1)
                self.assertNotEqual(before, step["run"])
                errors = shape_errors("ai-remediation.yml", command_suffix)
                self.assertTrue(any(expected in error for error in errors), errors)

        for scope, key, value, expected in (
            ("job", "defaults", {"run": {"shell": "bash"}}, "job must keep"),
            ("collector", "shell", "bash", "collector must keep"),
            ("reporter", "working-directory", "/tmp", "disposition must keep"),
        ):
            with self.subTest(diagnostic_execution_scope=scope):
                execution_override = copy.deepcopy(workflow("ai-remediation.yml"))
                job = execution_override["jobs"]["on-failure"]
                target = {
                    "job": job,
                    "collector": job["steps"][0],
                    "reporter": job["steps"][1],
                }[scope]
                target[key] = value
                errors = shape_errors("ai-remediation.yml", execution_override)
                self.assertTrue(any(expected in error for error in errors), errors)

        for label, mutation in (
            ("name", ("name", "other-diagnostics")),
            ("path", ("with", ("path", "/"))),
            ("retention", ("with", ("retention-days", 30))),
            (
                "action",
                (
                    "uses",
                    "actions/upload-artifact@0b7f8abb1508181956e8e162db84b466c27e18ce",
                ),
            ),
            ("extra-field", ("env", {"EXTRA": "value"})),
        ):
            with self.subTest(diagnostic_upload=label):
                upload_target = copy.deepcopy(workflow("ai-remediation.yml"))
                upload = upload_target["jobs"]["on-failure"]["steps"][2]
                field, value = mutation
                if field == "with":
                    nested_field, nested_value = value
                    upload["with"][nested_field] = nested_value
                else:
                    upload[field] = value
                errors = shape_errors("ai-remediation.yml", upload_target)
                self.assertTrue(
                    any("fixed metadata artifact" in error for error in errors), errors
                )

        for name, job_id, step_match in (
            ("ai-remediation.yml", "on-failure", "upload-artifact"),
            ("ci-security.yml", "security-audit", "upload-artifact"),
        ):
            with self.subTest(required_upload_continuation=name):
                continued_upload = copy.deepcopy(workflow(name))
                upload = next(
                    step
                    for step in continued_upload["jobs"][job_id]["steps"]
                    if step_match in step.get("uses", "")
                )
                upload["continue-on-error"] = True
                errors = shape_errors(name, continued_upload)
                self.assertTrue(
                    any(
                        "required artifact failures must propagate" in error
                        for error in errors
                    ),
                    errors,
                )

        required_upload_job_continuation = copy.deepcopy(workflow("ci-security.yml"))
        required_upload_job_continuation["jobs"]["security-audit"][
            "continue-on-error"
        ] = True
        errors = shape_errors("ci-security.yml", required_upload_job_continuation)
        self.assertTrue(
            any(
                "required artifact failures must propagate" in error for error in errors
            ),
            errors,
        )

        integer_upload_flag = copy.deepcopy(workflow("ci-security.yml"))
        integer_gitleaks = next(
            step
            for step in integer_upload_flag["jobs"]["security-audit"]["steps"]
            if "gitleaks-action" in step.get("uses", "")
        )
        integer_gitleaks["env"]["GITLEAKS_ENABLE_UPLOAD_ARTIFACT"] = 0
        errors = shape_errors("ci-security.yml", integer_upload_flag)
        self.assertTrue(
            any("disable built-in artifact upload" in error for error in errors), errors
        )

        job_continuation = copy.deepcopy(workflow("ci-security.yml"))
        job_continuation["jobs"]["codeql-analyze"]["continue-on-error"] = True
        errors = shape_errors("ci-security.yml", job_continuation)
        self.assertTrue(
            any("CodeQL analysis failures must propagate" in error for error in errors),
            errors,
        )

        force_refspec = copy.deepcopy(workflow("release.yml"))
        changelog_job = force_refspec["jobs"]["version-release"]
        publish_step = next(
            step
            for step in changelog_job["steps"]
            if step.get("name") == "Publish changelog review branch"
        )
        before = publish_step["run"]
        publish_step["run"] = before.replace(
            'git push origin "HEAD:refs/heads/${branch}"',
            'git push origin "+HEAD:refs/heads/${branch}"',
            1,
        )
        self.assertNotEqual(before, publish_step["run"])
        errors = shape_errors("release.yml", force_refspec)
        self.assertTrue(any("history rewriting" in error for error in errors), errors)


class HostedJsExecutionTests(unittest.TestCase):
    @staticmethod
    def fixture(root: Path) -> tuple[dict[str, str], list[str], Path]:
        for relative in (
            "scripts/qa/validate-security.sh",
            "scripts/lib/stack-discovery.sh",
            ".github/checks/install-stack-toolchain.sh",
        ):
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, destination)
        (root / "package.json").write_text(
            '{"scripts":{"lint":"fixture-lint"}}', encoding="utf-8"
        )
        (root / "package-lock.json").write_text("{}", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        tools = root / "fake-bin"
        tools.mkdir()
        npm = tools / "npm"
        npm.write_text(
            chr(10).join(
                (
                    "#!/usr/bin/env bash",
                    'echo "$*" >> "$LINT_LOG"',
                    'if [[ "$*" == "ci" ]]; then mkdir -p node_modules; fi',
                    'if [[ "$*" == "run lint" && "${LINT_FAIL:-false}" == true ]]; then exit 19; fi',
                )
            )
            + chr(10),
            encoding="utf-8",
        )
        npm.chmod(0o755)
        lint_log = root / "lint.log"
        environment = {
            **os.environ,
            "CI": "true",
            "PATH": str(tools) + os.pathsep + os.environ["PATH"],
            "LINT_LOG": str(lint_log),
        }
        config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
        application = next(
            hook["entry"]
            for repo in config["repos"]
            for hook in repo["hooks"]
            if hook["id"] == "verify-application"
        )
        return environment, shlex.split(application), lint_log

    @staticmethod
    def security_command(step_name: str) -> list[str]:
        return shlex.split(step_by_name("ci-security.yml", step_name)["run"])

    @staticmethod
    def execute(
        root: Path, environment: dict[str, str], command: list[str]
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            command,
            cwd=root,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    @staticmethod
    def lint_count(log: Path) -> int:
        return log.read_text().splitlines().count("run lint") if log.exists() else 0

    def test_pr_application_verifier_runs_one_lint_and_propagates_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            environment, application, log = self.fixture(root)
            producer = self.execute(root, environment, application)
            self.assertEqual(0, producer.returncode, producer.stderr)
            self.assertEqual(1, self.lint_count(log))
            failed = self.execute(
                root, {**environment, "LINT_FAIL": "true"}, application
            )
            self.assertNotEqual(0, failed.returncode)
            self.assertEqual(2, self.lint_count(log))

    def test_schedule_and_standalone_security_run_lint_and_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            environment, _application, log = self.fixture(root)
            installer = self.execute(
                root,
                environment,
                self.security_command("Prepare active security toolchain"),
            )
            scheduled = self.execute(
                root,
                environment,
                self.security_command("Run full local security checks"),
            )
            self.assertEqual(0, installer.returncode, installer.stderr)
            self.assertEqual(0, scheduled.returncode, scheduled.stderr)
            self.assertEqual(1, self.lint_count(log))
            log.unlink()
            direct = self.execute(
                root,
                environment,
                self.security_command("Run full local security checks"),
            )
            self.assertEqual(0, direct.returncode, direct.stderr)
            self.assertEqual(1, self.lint_count(log))
            failing = self.execute(
                root,
                {**environment, "LINT_FAIL": "true"},
                self.security_command("Run full local security checks"),
            )
            self.assertNotEqual(0, failing.returncode)
            self.assertEqual(2, self.lint_count(log))

    def test_normal_security_setup_rejects_bad_manifest_and_missing_lockfile(
        self,
    ) -> None:
        for change in ("manifest", "lockfile"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                environment, _application, log = self.fixture(root)
                if change == "manifest":
                    (root / "package.json").write_text("{malformed", encoding="utf-8")
                else:
                    (root / "package-lock.json").unlink()
                result = self.execute(
                    root,
                    {**environment, "SECURITY_SKIP_JS_INSTALL": "true"},
                    self.security_command("Prepare active security toolchain"),
                )
                self.assertNotEqual(0, result.returncode)
                self.assertEqual(0, self.lint_count(log))


class StackToolchainTests(unittest.TestCase):
    def test_standalone_security_counts_one_full_target_finding_once(self) -> None:
        cases = (
            "docs/probe.md",
            "docs/package.json",
            "docs/package-lock.json",
            "docs/team.local.md",
            "docs/settings.local.json",
        )
        for relative in cases:
            for changed in (False, True):
                with (
                    self.subTest(relative=relative, changed=changed),
                    tempfile.TemporaryDirectory() as temp,
                ):
                    root = Path(temp)
                    source_relatives = (
                        "scripts/qa/validate-security.sh",
                        "scripts/lib/stack-discovery.sh",
                        ".gitignore",
                    )
                    for source_relative in source_relatives:
                        destination = root / source_relative
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(ROOT / source_relative, destination)
                    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
                    subprocess.run(
                        ["git", "add", "--", *source_relatives], cwd=root, check=True
                    )
                    subprocess.run(
                        [
                            "git",
                            "-c",
                            "user.name=Contract Test",
                            "-c",
                            "user.email=contract@example.invalid",
                            "commit",
                            "-qm",
                            "test: Seed security fixture",
                        ],
                        cwd=root,
                        check=True,
                    )
                    probe = root / relative
                    probe.parent.mkdir(parents=True, exist_ok=True)
                    target_relatives = [relative]
                    if probe.name in {"package.json", "package-lock.json"}:
                        (probe.parent / "package.json").write_text(
                            '{"scripts": {}}\n', encoding="utf-8"
                        )
                        (probe.parent / "package-lock.json").write_text(
                            "{}\n", encoding="utf-8"
                        )
                        target_relatives = [
                            (probe.parent / name).relative_to(root).as_posix()
                            for name in ("package.json", "package-lock.json")
                        ]
                    fixture_name = "_".join(("SERVICE", "TOKEN"))
                    fixture_value = "".join(("abcdefgh", "ijklmnop"))
                    fixture_assignment = "=".join((fixture_name, fixture_value))
                    if probe.suffix == ".json":
                        probe.write_text(
                            json.dumps({"note": fixture_assignment}) + "\n",
                            encoding="utf-8",
                        )
                    else:
                        probe.write_text(fixture_assignment + "\n", encoding="utf-8")
                    if not changed:
                        subprocess.run(
                            ["git", "add", "--", *target_relatives],
                            cwd=root,
                            check=True,
                        )
                        subprocess.run(
                            [
                                "git",
                                "-c",
                                "user.name=Contract Test",
                                "-c",
                                "user.email=contract@example.invalid",
                                "commit",
                                "-qm",
                                "test: Seed security target",
                            ],
                            cwd=root,
                            check=True,
                        )

                    result = subprocess.run(
                        ["bash", "scripts/qa/validate-security.sh"],
                        cwd=root,
                        capture_output=True,
                        text=True,
                        env={**os.environ, "CI": "false"},
                        check=False,
                    )

                    self.assertEqual(
                        1, result.returncode, result.stdout + result.stderr
                    )
                    self.assertEqual(
                        1, result.stdout.count("Potential hardcoded secret")
                    )
                    self.assertIn("FAILED with 1 failure(s)", result.stdout)
                    self.assertNotIn("abcdefghijklmnop", result.stdout + result.stderr)

    def test_standalone_security_keeps_private_and_generated_inputs_out(self) -> None:
        cases = (
            (".claude/settings.local.json", False),
            (".claude/team.local.md", False),
            ("docs/build/probe.md", False),
            ("docs/symlink.local.md", True),
        )
        for relative, is_symlink in cases:
            with (
                self.subTest(relative=relative, is_symlink=is_symlink),
                tempfile.TemporaryDirectory() as temp,
            ):
                root = Path(temp)
                for source_relative in (
                    "scripts/qa/validate-security.sh",
                    "scripts/lib/stack-discovery.sh",
                    ".gitignore",
                ):
                    destination = root / source_relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(ROOT / source_relative, destination)
                subprocess.run(["git", "init", "-q"], cwd=root, check=True)
                probe = root / relative
                probe.parent.mkdir(parents=True, exist_ok=True)
                fixture_name = "_".join(("SERVICE", "TOKEN"))
                fixture_value = "".join(("abcdefgh", "ijklmnop"))
                fixture_assignment = "=".join((fixture_name, fixture_value)) + "\n"
                if is_symlink:
                    private_target = root / "private.txt"
                    private_target.write_text(fixture_assignment, encoding="utf-8")
                    probe.symlink_to(private_target)
                else:
                    probe.write_text(fixture_assignment, encoding="utf-8")

                result = subprocess.run(
                    ["bash", "scripts/qa/validate-security.sh"],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    env={**os.environ, "CI": "false"},
                    check=False,
                )

                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertNotIn("Potential hardcoded secret", result.stdout)

    def test_standalone_security_fails_closed_when_inventory_is_unavailable(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for source_relative in (
                "scripts/qa/validate-security.sh",
                "scripts/lib/stack-discovery.sh",
            ):
                destination = root / source_relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / source_relative, destination)

            result = subprocess.run(
                ["bash", "scripts/qa/validate-security.sh"],
                cwd=root,
                capture_output=True,
                text=True,
                env={**os.environ, "CI": "false"},
                check=False,
            )

            self.assertEqual(1, result.returncode, result.stdout + result.stderr)
            self.assertIn("Secret scan inventory could not be read", result.stdout)

    def test_standalone_security_separates_match_clean_and_scan_error(
        self,
    ) -> None:
        cases = (
            ("clean", "Policy text only.\n", False, 0, None),
            (
                "planted secret",
                # Split so scanners of this source do not flag the fixture token.
                'API_TOKEN = "' + "abcd1234" + 'efgh5678ijkl"\n',
                False,
                1,
                "Potential hardcoded secret assignment found in '.agents'",
            ),
            ("unreadable", "Policy text only.\n", True, 1, "could not complete"),
        )
        for label, payload, unreadable, status, message in cases:
            if unreadable and os.geteuid() == 0:
                continue  # root reads mode-000 files, so grep cannot fail here
            with self.subTest(label=label), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                for relative in (
                    "scripts/qa/validate-security.sh",
                    "scripts/lib/stack-discovery.sh",
                ):
                    destination = root / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(ROOT / relative, destination)
                policy = root / ".agents/policy.md"
                policy.parent.mkdir()
                policy.write_text(payload, encoding="utf-8")
                subprocess.run(["git", "init", "-q"], cwd=root, check=True)
                if unreadable:
                    policy.chmod(0)
                try:
                    result = subprocess.run(
                        ["bash", "scripts/qa/validate-security.sh", "--skip-js-lint"],
                        cwd=root,
                        capture_output=True,
                        text=True,
                        env={**os.environ, "CI": "false"},
                        check=False,
                    )
                finally:
                    policy.chmod(0o644)
                self.assertEqual(
                    status, result.returncode, result.stdout + result.stderr
                )
                if message is not None:
                    self.assertIn(message, result.stdout)

    def test_standalone_security_distinguishes_invalid_manifest_from_no_lint(
        self,
    ) -> None:
        for payload, invalid in (
            ("{malformed", True),
            ("[]", True),
            ('{"scripts":[]}', True),
            ('{"scripts":{"lint":false}}', True),
            ('{"scripts":{"test":"example"}}', False),
        ):
            with self.subTest(payload=payload), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                for relative in (
                    "scripts/qa/validate-security.sh",
                    "scripts/lib/stack-discovery.sh",
                ):
                    destination = root / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(ROOT / relative, destination)
                (root / "package.json").write_text(payload)
                (root / "package-lock.json").write_text("{}")
                subprocess.run(["git", "init", "-q"], cwd=root, check=True)
                result = subprocess.run(
                    ["bash", "scripts/qa/validate-security.sh"],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    env={**os.environ, "CI": "false"},
                )
                self.assertEqual(1 if invalid else 0, result.returncode, result.stdout)
                if invalid:
                    self.assertIn("Invalid package script manifest", result.stderr)
                    self.assertNotIn("no lint script declared", result.stdout)
                    self.assertNotIn("JS SAST: not required", result.stdout)
                else:
                    self.assertIn("no lint script declared", result.stdout)

    def run_installer(
        self,
        root: Path,
        purpose: str,
        *,
        ci: str = "true",
        fail: bool = False,
        skip_js_install: bool = False,
    ):
        tools = root / "fake-bin"
        tools.mkdir(exist_ok=True)
        log = root / "calls.txt"
        python = shutil.which("python3")
        assert python is not None
        for name in ("python3", "npm", "corepack"):
            executable = tools / name
            program = "#!/usr/bin/env bash\nset -e\n"
            if name == "python3":
                program += f'if [[ "$1" != -m ]]; then exec "{python}" "$@"; fi\n'
            program += 'printf "%s|%s|%s\\n" "${0##*/}" "$PWD" "$*" >> "$CALL_LOG"\n'
            program += 'exit "${INSTALL_EXIT:-0}"\n'
            executable.write_text(program)
            executable.chmod(0o755)
        result = subprocess.run(
            ["bash", str(ROOT / ".github/checks/install-stack-toolchain.sh"), purpose],
            cwd=root,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "CI": ci,
                "PATH": str(tools) + os.pathsep + os.environ["PATH"],
                "CALL_LOG": str(log),
                "INSTALL_EXIT": "71" if fail else "0",
                "SECURITY_SKIP_JS_INSTALL": "true" if skip_js_install else "false",
            },
        )
        return result, log.read_text().splitlines() if log.exists() else []

    def test_stack_absent_does_not_install_anything(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            result, calls = self.run_installer(Path(temp), "security")
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual([], calls)

    def test_actual_local_installation_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "requirements.txt").write_text("example==1.0\n")
            result, calls = self.run_installer(root, "security", ci="false")
            self.assertNotEqual(0, result.returncode)
            self.assertIn("restricted to an explicit CI job", result.stderr)
            self.assertEqual([], calls)

    def test_invalid_security_manifest_fails_before_installation(self) -> None:
        for payload in (
            "{malformed",
            "[]",
            '{"scripts":[]}',
            '{"scripts":{"lint":false}}',
        ):
            with self.subTest(payload=payload), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "package.json").write_text(payload)
                (root / "pnpm-lock.yaml").write_text("{}")
                result, calls = self.run_installer(root, "security")
                self.assertNotEqual(0, result.returncode)
                self.assertIn("Invalid package script manifest", result.stderr)
                self.assertEqual([], calls)

    def test_valid_package_without_lint_needs_no_security_installation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "package.json").write_text('{"scripts":{"test":"example"}}')
            (root / "pnpm-lock.yaml").write_text("{}")
            result, calls = self.run_installer(root, "security")
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual([], calls)

    def test_python_scanners_follow_the_consuming_role(self) -> None:
        for purpose, spec in (
            ("validation", "pip-audit==2.9.0"),
            ("security", "bandit==1.9.4"),
        ):
            with self.subTest(purpose=purpose), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "requirements.txt").write_text("example==1.0\n")
                result, calls = self.run_installer(root, purpose)
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual([f"python3|{root}|-m pip install {spec}"], calls)

    def test_normal_security_skips_js_install_but_rejects_missing_lockfile(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "package.json").write_text('{"scripts":{"lint":"example"}}')
            result, calls = self.run_installer(root, "security", skip_js_install=True)
            self.assertNotEqual(0, result.returncode)
            self.assertIn("supported lockfile", result.stderr)
            self.assertEqual([], calls)
            (root / "package-lock.json").write_text("{}")
            result, calls = self.run_installer(root, "security", skip_js_install=True)
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual([], calls)

    def test_security_installs_the_declared_js_lockfile(self) -> None:
        for manager, lock, expected in (
            ("npm", "package-lock.json", "npm|{root}/service|ci"),
            (
                "pnpm",
                "pnpm-lock.yaml",
                "corepack|{root}/service|pnpm install --frozen-lockfile",
            ),
            ("yarn", "yarn.lock", "corepack|{root}/service|yarn install --immutable"),
        ):
            with self.subTest(manager=manager), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                package = root / "service"
                package.mkdir()
                (package / "package.json").write_text('{"scripts":{"lint":"example"}}')
                (package / lock).write_text("{}")
                result, calls = self.run_installer(root, "security")
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertIn(expected.format(root=root), calls)
                if manager != "npm":
                    self.assertEqual(f"npm|{root}|install -g corepack@0.34.6", calls[0])

    def test_installation_failure_propagates(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "requirements.txt").write_text("example==1.0\n")
            result, calls = self.run_installer(root, "security", fail=True)
            self.assertEqual(71, result.returncode)
            self.assertEqual(1, len(calls))


if __name__ == "__main__":
    unittest.main()
