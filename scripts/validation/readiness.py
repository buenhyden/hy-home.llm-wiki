#!/usr/bin/env python3
"""Own the readiness members and compose the checks their modules provide."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import docs_inventory  # noqa: E402
import docs_links  # noqa: E402
import docs_prose  # noqa: E402
import docs_topology  # noqa: E402
import spec_evidence  # noqa: E402
from docs_scan import ROOT  # noqa: E402
from project_template_identity import load_identity  # noqa: E402
from spec_plan_authority import selector_invocation  # noqa: E402


def changed_spec_packages(base: str, root: Path = ROOT) -> set[str] | None:
    """Return the names of Spec package directories changed since `base`, or None.

    Tracked changes against the working tree and untracked files both count.
    None means the change could not be computed, so the caller checks all.
    """

    try:
        tracked = subprocess.run(
            ["git", "diff", "--name-only", base, "--"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if tracked.returncode or untracked.returncode:
        return None
    return {
        parts[2]
        for path in (tracked.stdout + untracked.stdout).splitlines()
        if len(parts := path.split("/")) > 3 and parts[:2] == ["docs", "03.specs"]
    }


def main(packages: set[str] | None = None) -> int:
    """Run readiness; `packages` limits the per-package Spec checks."""
    errors: list[str] = []
    errors.extend(docs_inventory.validate_readme_boundaries())
    errors.extend(docs_topology.validate_top_level_docs_structure())
    errors.extend(docs_links.validate_archive_recovery_links())
    errors.extend(docs_topology.validate_design_contract_exception())
    errors.extend(docs_topology.validate_stage90_audit_research_package_naming())
    errors.extend(spec_evidence.validate_task_tdd_evidence())
    errors.extend(docs_prose.validate_stage00_metadata_policy())
    errors.extend(docs_inventory.validate_readme_indexes())
    errors.extend(docs_inventory.validate_readme_descendant_listings())
    errors.extend(docs_prose.validate_korean_first_prose())
    errors.extend(docs_prose.validate_form_languages())
    errors.extend(docs_inventory.validate_readme_identifiers())
    errors.extend(docs_inventory.validate_template_inventory())
    errors.extend(docs_inventory.validate_template_inventory_cells())
    errors.extend(docs_prose.validate_policy_markdown_tables())
    errors.extend(docs_links.validate_path_label_href_alignment())
    errors.extend(docs_links.validate_generated_doc_pseudo_links())
    errors.extend(docs_topology.validate_numbered_stage_targets())
    errors.extend(spec_evidence.validate_stage03_package_completeness())
    errors.extend(spec_evidence.validate_spec_traceability_coherence(packages))
    errors.extend(spec_evidence.validate_spec_package_promotion(packages))
    errors.extend(docs_topology.validate_docs_subfolder_registry())
    errors.extend(docs_links.validate_hardcoded_doc_paths())
    errors.extend(docs_links.validate_at_imports())
    errors.extend(docs_links.docs_stage_link_findings())
    errors.extend(docs_prose.validate_overview_heading_language_suffixes())

    if errors:
        print("Template readiness validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print("Template readiness validation passed.")
    return 0


def design_initialization() -> int:
    """Preserve the root DESIGN.md initialization hard stop."""

    print("=== Design Initialization Validation ===")
    print(f"Repo: {ROOT}")
    print()

    design_path = ROOT / "DESIGN.md"
    if not design_path.is_file():
        print("❌ FAIL: DESIGN.md missing from root")
        return 2

    try:
        workspace_mode = load_identity(ROOT).workspace_mode
    except (OSError, ValueError):
        print("❌ FAIL: Workspace identity manifest is missing or invalid.")
        return 2

    if workspace_mode == "template":
        print(
            "✅ Skipping DESIGN.md initialization check for Project-Template base template."
        )
        return 0

    specs_root = ROOT / "docs/03.specs"
    frontend_specs: list[Path] = []
    if specs_root.is_dir():
        for path in sorted(specs_root.rglob("*.md")):
            try:
                if "## Frontend Design Contract" in path.read_text(
                    encoding="utf-8", errors="ignore"
                ):
                    frontend_specs.append(path)
            except OSError:
                continue

    if not frontend_specs:
        print("✅ No frontend specs detected. Skipping DESIGN.md initialization check.")
        return 0

    print("Detected frontend specs:")
    for path in frontend_specs:
        print(f"  - {path}")
    print()

    try:
        design_content = design_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        print("❌ FAIL: DESIGN.md could not be read")
        return 2

    failures = 0
    if re.search(r"^version:[ \t]+<string>", design_content, re.MULTILINE):
        print("❌ FAIL: DESIGN.md is NOT initialized (version is still <string>)")
        failures += 1
    if re.search(r"^name:[ \t]+<string>", design_content, re.MULTILINE):
        print("❌ FAIL: DESIGN.md is NOT initialized (name is still <string>)")
        failures += 1

    for required_token in (
        "primary-base",
        "surface-base",
        "text-primary",
        "body-md",
        "heading-md",
        "button-primary",
    ):
        if required_token not in design_content:
            print(
                f"❌ FAIL: DESIGN.md is missing required token group '{required_token}'"
            )
            failures += 1

    if re.search(
        r"<Color>|<Dimension>|fontFamily:[ \t]+<string>",
        design_content,
    ):
        print("❌ FAIL: DESIGN.md still contains placeholder design token values.")
        failures += 1

    if failures:
        print()
        print(
            "❌ Error: Frontend work detected but DESIGN.md UI tokens are in placeholder state."
        )
        print("Please initialize DESIGN.md UI metadata and token values.")
        return 2

    print("✅ DESIGN.md is initialized for frontend specs.")
    return 0


def cli(argv: list[str] | None = None) -> int:
    """Dispatch the three readiness members without owning profile composition."""

    with selector_invocation():
        return _cli(argv)


def _cli(argv: list[str] | None = None) -> int:
    """Dispatch a readiness command within its bounded authority scan."""

    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    readiness_parser = commands.add_parser("doc-readiness")
    readiness_parser.add_argument(
        "--base",
        help="check per-package Spec rules only for packages changed since this commit",
    )
    commands.add_parser("design-initialization")
    tdd_parser = commands.add_parser("tdd-coverage")
    tdd_parser.add_argument("--fail-on-missing", action="store_true")
    tdd_parser.add_argument(
        "--tasks-dir",
        type=Path,
        default=ROOT / "docs/03.specs",
        metavar="PATH",
    )
    arguments = parser.parse_args(argv)

    if arguments.command == "doc-readiness":
        if arguments.base is None:
            return main()
        packages = changed_spec_packages(arguments.base)
        if packages is None:
            print("ℹ️  Changed Spec packages unavailable; checking every package.")
        return main(packages)
    if arguments.command == "design-initialization":
        return design_initialization()
    return spec_evidence.tdd_coverage(
        arguments.tasks_dir,
        fail_on_missing=arguments.fail_on_missing,
    )


if __name__ == "__main__":
    raise SystemExit(cli())
