#!/usr/bin/env python3
"""Query or atomically transition the workspace identity manifest."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from project_template_identity import (  # noqa: E402
    load_identity,
    transition_identity,
    validate_project_name,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    mode_parser = subparsers.add_parser(
        "mode", help="print the validated workspace mode"
    )
    mode_parser.add_argument("root", type=Path)
    name_parser = subparsers.add_parser(
        "validate-name", help="validate a project name without mutating identity"
    )
    name_parser.add_argument("project_name")
    transition_parser = subparsers.add_parser(
        "transition", help="atomically transition workspace identity"
    )
    transition_parser.add_argument("root", type=Path)
    transition_parser.add_argument("--expected-mode", required=True)
    transition_parser.add_argument("--new-mode", required=True)
    transition_parser.add_argument("--project-name", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if arguments.command == "mode":
        print(load_identity(arguments.root).workspace_mode)
        return 0
    if arguments.command == "validate-name":
        validate_project_name(arguments.project_name)
        return 0
    transition_identity(
        arguments.root,
        expected_mode=arguments.expected_mode,
        new_mode=arguments.new_mode,
        project_name=arguments.project_name,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
