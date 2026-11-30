#!/usr/bin/env python3
"""Own the delivery members and compose the checks their modules provide."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import delivery_scan  # noqa: E402
import repo_metadata  # noqa: E402
import workflow_roles  # noqa: E402
import workflow_shape  # noqa: E402


def run_workflows() -> int:
    workflow_root = delivery_scan.repository_path(delivery_scan.WORKFLOW_DIR)
    workflows = sorted(
        {
            *(
                delivery_scan.WORKFLOW_DIR / path.name
                for path in workflow_root.glob("*.yml")
            ),
            *(
                delivery_scan.WORKFLOW_DIR / path.name
                for path in workflow_root.glob("*.yaml")
            ),
        }
    )
    if not workflows:
        print("No GitHub Actions workflows found.", file=sys.stderr)
        return 1

    errors: list[str] = []
    workflow_data: dict[Path, dict[str, Any]] = {}
    for path in workflows:
        errors.extend(workflow_shape.validate_workflow(path))
        try:
            data = yaml.safe_load(
                delivery_scan.repository_path(path).read_text(encoding="utf-8")
            )
        except (OSError, UnicodeError, yaml.YAMLError):
            # `validate_workflow` above already reported the read or parse
            # detail for this path, so this does not report it twice. The file
            # is left out of `workflow_data`, which keeps the checks below from
            # reading a half-parsed workflow; the fault still fails the run
            # through the diagnostic that call produced.
            data = None
        if isinstance(data, dict):
            workflow_data[path] = data
    errors.extend(workflow_roles.validate_workflow_roles(workflow_data))
    errors.extend(workflow_roles.validate_workflow_identities(workflow_data))
    errors.extend(
        workflow_roles.validate_ci_skip_substitutes(
            workflow_data, root=delivery_scan.repository_path(Path("."))
        )
    )
    errors.extend(workflow_roles.validate_coverage_check_contract())

    if errors:
        print("GitHub workflow governance validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"GitHub workflow governance validation passed ({len(workflows)} workflows).")
    return 0


def run_metadata(*, strict_derived: bool = False) -> int:
    if not delivery_scan.GITHUB_DIR.exists():
        print(".github directory is missing.", file=sys.stderr)
        return 1

    errors: list[str] = []
    errors.extend(repo_metadata.validate_text_drift())
    errors.extend(repo_metadata.validate_labeler())
    errors.extend(repo_metadata.validate_pr_template())
    errors.extend(repo_metadata.validate_coverage_check())
    errors.extend(repo_metadata.validate_codeowners())
    errors.extend(repo_metadata.validate_about_workflow_coverage())
    errors.extend(repo_metadata.validate_security_branch_policy())
    errors.extend(repo_metadata.validate_duplicate_github_surfaces())
    errors.extend(repo_metadata.validate_no_github_native_instruction_layer())
    if strict_derived:
        errors.extend(repo_metadata.validate_derived_placeholders())

    if errors:
        print("GitHub metadata validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print("GitHub metadata validation passed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("workflows", help="validate GitHub Actions workflows")
    metadata_parser = subparsers.add_parser(
        "metadata", help="validate non-workflow GitHub metadata"
    )
    metadata_parser.add_argument(
        "--strict-derived",
        action="store_true",
        help="fail unresolved owner/repo/security/CODEOWNERS placeholders after bootstrap",
    )
    args = parser.parse_args(argv)

    if args.command == "workflows":
        return run_workflows()
    if args.command == "metadata":
        return run_metadata(strict_derived=args.strict_derived)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
