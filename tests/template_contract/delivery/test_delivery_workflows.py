#!/usr/bin/env python3
"""Verify workflow identity, purpose, and release evidence boundaries."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from tests.template_contract.support.workspace_support import *  # noqa: F401,F403
from tests.template_contract.support.workspace_support import (  # noqa: F401
    WorkspacePathTestCase,
    _build_workspace,
    _fixture_inventory,
    load_module,
)


WORKFLOW_ROLES = ROOT / "scripts/validation/workflow_roles.py"
WORKFLOW_SHAPE = ROOT / "scripts/validation/workflow_shape.py"
RELEASE_PR_BODY = ROOT / "scripts/lib/release_pr_body.py"
RELEASE_PR_BODY_CLI = ROOT / "scripts/setup/render-release-pr-body.py"
PR_LINT = ROOT / ".github/workflows/pr-lint.yml"
VERSIONED_RELEASE_WORKFLOW = ROOT / ".github/workflows/release.yml"
COMMIT_CONFIG = ROOT / ".cz.toml"


class PhaseOwnerDeliveryTests(unittest.TestCase):
    def test_missing_gitleaks_fails_workflow_cli(self) -> None:
        import delivery

        original = Path.read_text
        path = ROOT / ".github/workflows/ci-security.yml"
        data = yaml.safe_load(original(path, encoding="utf-8"))
        data["jobs"]["security-audit"]["steps"] = [
            item
            for item in data["jobs"]["security-audit"]["steps"]
            if "gitleaks/gitleaks-action@" not in item.get("uses", "")
        ]

        def read_text(candidate, *args, **kwargs):
            if candidate == path:
                return yaml.safe_dump(data)
            return original(candidate, *args, **kwargs)

        with (
            patch.object(Path, "read_text", read_text),
            redirect_stdout(StringIO()) as output,
        ):
            self.assertEqual(1, delivery.run_workflows(), output.getvalue())
            self.assertIn("CI_PHASE_OWNER", output.getvalue())


def commit_schema_accepts(message: str) -> bool:
    """Apply the repository schema without making Commitizen a test prerequisite."""

    import tomllib

    with COMMIT_CONFIG.open("rb") as stream:
        pattern = tomllib.load(stream)["tool"]["commitizen"]["customize"][
            "schema_pattern"
        ]
    return re.fullmatch(pattern, message) is not None


class PullRequestTitleWorkflowTests(unittest.TestCase):
    def workflow(self) -> dict[str, object]:
        return yaml.safe_load(PR_LINT.read_text(encoding="utf-8"))

    def test_title_edits_reach_the_existing_job(self) -> None:
        workflow = self.workflow()
        event = workflow.get("on", workflow.get(True))
        self.assertEqual(
            ["opened", "edited", "synchronize", "reopened"],
            event["pull_request"]["types"],
        )
        self.assertIn("lint-pr", workflow["jobs"])
        self.assertEqual("lint-pr", workflow["jobs"]["lint-pr"]["name"])

    def test_job_reads_only_the_immutable_base_schema(self) -> None:
        job = self.workflow()["jobs"]["lint-pr"]
        self.assertEqual({"contents": "read"}, job["permissions"])
        by_name = {step["name"]: step for step in job["steps"]}

        guard = by_name["Require immutable base revision"]
        self.assertEqual(
            "${{ github.event.pull_request.base.sha }}", guard["env"]["BASE_SHA"]
        )
        self.assertIn('if [ -z "$BASE_SHA" ]', guard["run"])
        self.assertIn("exit 1", guard["run"])

        checkout = by_name["Checkout canonical commit schema"]
        self.assertEqual(
            "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
            checkout["uses"].split()[0],
        )
        self.assertEqual(
            "${{ github.event.pull_request.base.sha }}", checkout["with"]["ref"]
        )
        self.assertEqual(".cz.toml", checkout["with"]["sparse-checkout"])
        self.assertFalse(checkout["with"]["sparse-checkout-cone-mode"])
        self.assertFalse(checkout["with"]["persist-credentials"])

    def test_job_runs_the_exact_title_schema_without_commit_exceptions(self) -> None:
        job = self.workflow()["jobs"]["lint-pr"]
        by_name = {step["name"]: step for step in job["steps"]}
        check = by_name["Check pull request title"]
        self.assertEqual(
            "${{ github.event.pull_request.title }}", check["env"]["PR_TITLE"]
        )
        self.assertEqual(
            'cz --config .cz.toml check --message "$PR_TITLE" --allowed-prefixes',
            check["run"],
        )
        self.assertNotIn("allow-abort", check["run"])
        self.assertTrue(check["run"].endswith("--allowed-prefixes"))

    def test_generated_changelog_messages_match_the_schema(self) -> None:
        source = VERSIONED_RELEASE_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(
            'git commit -m "docs(release): Prepare changelog for ${RELEASE_VERSION}"',
            source,
        )
        self.assertIn('gh pr create --base main --head "$branch"', source)
        self.assertTrue(
            commit_schema_accepts("docs(release): Prepare changelog for v1.2.3")
        )


def workflow_data() -> dict[Path, dict[str, object]]:
    """Load current workflow documents for public role and shape mutations."""
    workflow_paths = sorted(
        {
            *(ROOT / ".github/workflows").glob("*.yml"),
            *(ROOT / ".github/workflows").glob("*.yaml"),
        }
    )
    return {
        path.relative_to(ROOT): yaml.safe_load(path.read_text(encoding="utf-8"))
        for path in workflow_paths
    }


class WorkflowDerivationTests(unittest.TestCase):
    def test_isolated_event_jobs_may_share_setup_and_command(self) -> None:
        """The same command in separate event contexts is separate evidence."""
        import delivery

        path = ROOT / ".github/workflows/pr-lint.yml"
        original = Path.read_text
        data = yaml.safe_load(original(path, encoding="utf-8"))
        for action in ("opened", "edited"):
            data["jobs"][f"event-{action}"] = {
                "name": f"Inspect {action} event",
                "if": f"github.event.action == '{action}'",
                "runs-on": "ubuntu-latest",
                "timeout-minutes": 5,
                "permissions": {"contents": "read"},
                "steps": [
                    {
                        "name": "Checkout event source",
                        "uses": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
                        "with": {"persist-credentials": False},
                    },
                    {
                        "name": "Set up Python",
                        "uses": "actions/setup-python@5fda3b95a4ea91299a34e894583c3862153e4b97",
                        "with": {"python-version": "3.12"},
                    },
                    {
                        "name": "Inspect event workspace",
                        "run": "python3 scripts/validation/workspace.py paths",
                    },
                ],
            }

        def read_text(candidate, *args, **kwargs):
            if candidate == path:
                return yaml.safe_dump(data)
            return original(candidate, *args, **kwargs)

        with (
            patch.object(Path, "read_text", read_text),
            redirect_stdout(StringIO()) as output,
        ):
            self.assertEqual(0, delivery.run_workflows(), output.getvalue())

    def test_safe_workflow_needs_no_validator_inventory_edit(self) -> None:
        workflows = workflow_data()
        workflows[Path(".github/workflows/additional-safe-check.yml")] = {
            "name": "Additional Safe Check",
            "on": "workflow_dispatch",
            "jobs": {
                "additional-safe-check": {
                    "name": "Additional safe check",
                    "runs-on": "ubuntu-latest",
                    "timeout-minutes": 5,
                    "permissions": {"contents": "read"},
                    "steps": [{"name": "Report", "run": "echo safe"}],
                }
            },
        }
        roles = load_module(WORKFLOW_ROLES, "workflow_roles_derivation_under_test")

        self.assertEqual([], roles.validate_workflow_identities(workflows))

    def test_required_evidence_lane_display_name_remains_stable(self) -> None:
        workflows = copy.deepcopy(workflow_data())
        workflows[Path(".github/workflows/ci-global.yml")]["jobs"]["pre-commit"][
            "name"
        ] = "Renamed template check"
        roles = load_module(WORKFLOW_ROLES, "workflow_roles_lane_under_test")

        errors = roles.validate_workflow_identities(workflows)

        self.assertTrue(
            any("display name must stay" in error for error in errors),
            errors,
        )

    def test_generic_shape_checks_reject_seeded_unsafe_workflows(self) -> None:
        shape = load_module(WORKFLOW_SHAPE, "workflow_shape_seeds_under_test")
        cases = {
            "event": (
                "on: pull_request_target",
                "`pull_request_target` is prohibited",
            ),
            "permission": (
                "permissions: write-all",
                "`permissions` must be a least-privilege mapping",
            ),
            "action": (
                "permissions:\n      contents: read\n    steps:\n"
                "      - uses: example/unsafe-action@main",
                "must pin a full SHA",
            ),
            "route": (
                "permissions:\n      contents: read\n    steps:\n"
                "      - run: git push origin main",
                "direct push to protected branch is prohibited",
            ),
        }
        for name, (job_fragment, diagnostic) in cases.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = Path(".github/workflows/unsafe.yml")
                target = root / path
                target.parent.mkdir(parents=True)
                if name == "event":
                    source = f"""\
name: Unsafe {name}
{job_fragment}
jobs:
  unsafe-{name}:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      contents: read
    steps:
      - run: echo unsafe
"""
                else:
                    source = f"""\
name: Unsafe {name}
on: workflow_dispatch
jobs:
  unsafe-{name}:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    {job_fragment}
"""
                target.write_text(source, encoding="utf-8")
                shape.repository_path = lambda relative, root=root: root / relative

                errors = shape.validate_workflow(path)

                self.assertTrue(
                    any(diagnostic in error for error in errors),
                    errors,
                )


class ReleaseTemplatePullRequestBodyTests(unittest.TestCase):
    @staticmethod
    def module():
        if not RELEASE_PR_BODY.is_file():
            raise AssertionError(f"missing pure release body owner: {RELEASE_PR_BODY}")
        return load_module(RELEASE_PR_BODY, "release_pr_body_under_test")

    def context(self):
        module = self.module()
        return module, module.PullRequestContext(
            spec_path="docs/03.specs/0077-governance-qa-ci-consolidation/spec.md",
            summary=("Materialize the selected release-template preview.",),
            verification=("bash scripts/ws.sh validate",),
            risks=("Review the generated branch diff before integration.",),
            rollback=("Close the pull request or delete the generated branch.",),
        )

    def test_generated_body_tracks_pull_request_template_contract(self) -> None:
        template = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(
            encoding="utf-8"
        )
        module, context = self.context()
        body = module.render_pull_request_body(template, context)

        for line in template.splitlines():
            if line.startswith("## "):
                self.assertIn(line, body)
        for item in (
            *context.summary,
            *context.verification,
            *context.risks,
            *context.rollback,
        ):
            self.assertIn(item, body)

    def test_generated_body_excludes_unobserved_historical_claims(self) -> None:
        template = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(
            encoding="utf-8"
        )
        module, context = self.context()
        body = module.render_pull_request_body(template, context)

        for literal in (
            "SPEC-0076",
            "PR #40",
            "v0.3.0",
            "approved",
            "merged",
            "deployed",
            "released",
        ):
            with self.subTest(literal=literal):
                self.assertNotIn(literal.casefold(), body.casefold())

    def test_explicit_context_is_the_only_source_of_historical_literals(self) -> None:
        template = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(
            encoding="utf-8"
        )
        module, context = self.context()

        for literal in (
            "SPEC-0076",
            "PR #40",
            "v0.3.0",
            "approved",
            "merged",
            "deployed",
            "released",
        ):
            with self.subTest(literal=literal):
                explicit = module.PullRequestContext(
                    spec_path=context.spec_path,
                    summary=(literal,),
                    verification=context.verification,
                    risks=context.risks,
                    rollback=context.rollback,
                )
                body = module.render_pull_request_body(template, explicit)
                self.assertIn(literal, body)

    def test_release_workflow_uses_current_context_renderer(self) -> None:
        workflow = (ROOT / ".github/workflows/release-template-pr.yml").read_text(
            encoding="utf-8"
        )

        self.assertIn("scripts/setup/render-release-pr-body.py", workflow)
        self.assertIn("${RUNNER_TEMP}", workflow)
        self.assertNotIn("<<'PR_BODY'", workflow)
        for literal in ("SPEC-0076", "PR #40", "v0.3.0"):
            self.assertNotIn(literal, workflow)

    def test_output_command_writes_only_the_selected_body_path(self) -> None:
        template = ROOT / ".github/PULL_REQUEST_TEMPLATE.md"
        before = template.read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "nested/release-body.md"
            result = run(
                [
                    sys.executable,
                    str(RELEASE_PR_BODY_CLI),
                    "--template",
                    str(template),
                    "--output",
                    str(output),
                    "--spec-path",
                    "docs/03.specs/0077-governance-qa-ci-consolidation/spec.md",
                    "--summary",
                    "Current release-template proposal.",
                    "--verification",
                    "bash scripts/ws.sh validate",
                    "--risk",
                    "Review the generated diff.",
                    "--rollback",
                    "Close the pull request.",
                ],
                cwd=ROOT,
            )

            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertTrue(output.is_file())
            self.assertIn("Current release-template proposal.", output.read_text())
            self.assertEqual(before, template.read_bytes())


if __name__ == "__main__":
    unittest.main()
