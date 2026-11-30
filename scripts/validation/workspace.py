#!/usr/bin/env python3
"""Own workspace path, publication, inventory, drift, and release safety."""

from __future__ import annotations

from pathlib import Path
import argparse
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/validation"))

from workspace_constants import ROOT  # noqa: E402
from workspace_containers import _containers  # noqa: E402
from workspace_distribution import _template_distribution  # noqa: E402
from workspace_examples import main as examples_main  # noqa: E402
from workspace_inventory import main as inventory_main  # noqa: E402
from workspace_paths import _paths_main  # noqa: E402
from workspace_portability import main as portability_main  # noqa: E402
from workspace_version_drift import main as version_drift_main  # noqa: E402


def cli(argv: list[str] | None = None) -> int:
    raw_arguments = list(sys.argv[1:] if argv is None else argv)
    if raw_arguments[:1] == ["example-admissions"]:
        return examples_main(raw_arguments[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    paths = commands.add_parser("paths")
    paths.add_argument("--repo-root", type=Path, default=ROOT)
    paths.add_argument("--workspace-root", type=Path)
    commands.add_parser("path-portability")
    commands.add_parser("script-inventory")
    commands.add_parser("version-drift")
    commands.add_parser("containers")
    distribution = commands.add_parser("template-distribution")
    distribution_mode = distribution.add_mutually_exclusive_group()
    distribution_mode.add_argument("--strict", action="store_true")
    distribution_mode.add_argument("--warn-only", action="store_true")
    commands.add_parser("example-admissions")
    arguments = parser.parse_args(raw_arguments)

    if arguments.command == "paths":
        path_arguments = ["--repo-root", str(arguments.repo_root)]
        if arguments.workspace_root is not None:
            path_arguments.extend(("--workspace-root", str(arguments.workspace_root)))
        return _paths_main(path_arguments)
    if arguments.command == "path-portability":
        return portability_main()
    if arguments.command == "script-inventory":
        return inventory_main()
    if arguments.command == "version-drift":
        return version_drift_main()
    if arguments.command == "containers":
        return _containers()
    if arguments.command == "template-distribution":
        mode = (
            "strict"
            if arguments.strict
            else "warn-only"
            if arguments.warn_only
            else "branch-aware"
        )
        return _template_distribution(mode)
    return examples_main([])


if __name__ == "__main__":
    raise SystemExit(cli())
