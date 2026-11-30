"""Read-only command adapter for the Task-owned package execution view."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

try:
    from .registry_loading import load_registry
    from .spec_plan_authority import package_execution_view
except ImportError:
    from registry_loading import load_registry
    from spec_plan_authority import package_execution_view


def run_execution(argv, *, script_root, safe_selector, parser_type) -> int:
    parser = parser_type(prog="documents.py execution")
    parser.add_argument("--spec", required=True)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    try:
        args = parser.parse_args(argv)
    except ValueError as error:
        print(f"execution: {error}", file=sys.stderr)
        return 2
    root = Path(os.environ.get("PROJECT_TEMPLATE_ROOT", script_root)).resolve()
    registry, errors = load_registry(
        root / "docs/99.templates/registry.json", repo_root=root
    )
    if registry is None or errors:
        payload = {
            "contract_generation": None,
            "parent_authority_statuses": (None, None),
            "task_paths": [],
            "execution_state": None,
            "complete": False,
            "diagnostics": tuple(item.code for item in errors)
            or ("Registry unavailable",),
        }
        _emit(payload, args.format)
        return 1
    selector = args.spec
    if Path(selector).is_absolute():
        try:
            selector = Path(selector).relative_to(root).as_posix()
        except ValueError:
            print("execution: --spec escapes repository root", file=sys.stderr)
            return 2
    selected, error = safe_selector(root, selector)
    if error == "selector does not exist":
        payload = {
            "contract_generation": None,
            "parent_authority_statuses": (None, None),
            "task_paths": [],
            "execution_state": None,
            "complete": False,
            "diagnostics": ("Spec source unavailable",),
        }
        _emit(payload, args.format)
        return 1
    if error or selected is None or selected.name != "spec.md":
        print(
            f"execution: invalid --spec: {error or 'expected spec.md'}", file=sys.stderr
        )
        return 2
    view = package_execution_view(root, selected.parent)
    payload = {
        "contract_generation": view.contract_generation,
        "parent_authority_statuses": view.parent_authority_statuses,
        "task_paths": [path.relative_to(root).as_posix() for path in view.task_paths],
        "execution_state": view.execution_state,
        "complete": view.complete,
        "diagnostics": view.diagnostics,
    }
    _emit(payload, args.format)
    return 1 if view.execution_state is None else 0


def _emit(payload: dict, output_format: str) -> None:
    if output_format == "json":
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return
    print(
        f"generation={payload['contract_generation'] or 'unavailable'} "
        f"state={payload['execution_state'] or 'unavailable'} "
        f"complete={payload['complete']}"
    )
    for diagnostic in payload["diagnostics"]:
        print(f"- {diagnostic}")
