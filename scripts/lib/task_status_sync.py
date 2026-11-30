"""Bounded preview and explicit write of Task-derived Spec/Plan status fields."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path, PurePosixPath

try:
    from .document_contracts import DocumentRegistry, load_registry, parse_frontmatter
    from .registry_loading import resolve_profile
    from .task_effective import effective_task, parent_summary, _rows, _section
    from .document_projection import _visible_markdown
except ImportError:  # direct documents.py entry point
    from document_contracts import DocumentRegistry, load_registry, parse_frontmatter
    from registry_loading import resolve_profile
    from task_effective import effective_task, parent_summary, _rows, _section
    from document_projection import _visible_markdown


class _UsageError(ValueError):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise _UsageError(message)


def _header_status_update(source: str, old: str, new: str) -> str | None:
    """Replace the sole canonical status in frontmatter; retain body bytes."""

    header, separator, body = source.partition("\n---\n")
    old_line = f'status: "{old}"'
    if (
        not source.startswith("---\n")
        or not separator
        or len(re.findall(rf"(?m)^{re.escape(old_line)}$", header)) != 1
    ):
        return None
    return header.replace(old_line, f'status: "{new}"', 1) + separator + body


def _regular(root: Path, relative: str) -> Path | None:
    parts = PurePosixPath(relative).parts
    if (
        not parts
        or any(part in {"", ".", ".."} for part in parts)
        or relative.startswith("/")
    ):
        return None
    current = root
    for part in parts:
        current = current / part
        if current.is_symlink():
            return None
    try:
        metadata = current.stat()
    except OSError:
        return None
    return (
        current if stat.S_ISREG(metadata.st_mode) and metadata.st_nlink == 1 else None
    )


def _context(
    root: Path, relative: str, registry: DocumentRegistry
) -> tuple[Path, Path, Path, dict[str, str]] | None:
    match = re.fullmatch(
        r"docs/03\.specs/([0-9]{4})-[^/]+/tasks/tsk-([0-9]{4})-[^/]+\.md", relative
    )
    if match is None:
        return None
    task = _regular(root, relative)
    package = root / PurePosixPath(relative).parent.parent
    spec = _regular(root, (package / "spec.md").relative_to(root).as_posix())
    plan = _regular(root, (package / "plan.md").relative_to(root).as_posix())
    if task is None or spec is None or plan is None:
        return None
    parsed = {}
    for name, path in (("task", task), ("plan", plan), ("spec", spec)):
        document, errors = parse_frontmatter(
            path.read_text(encoding="utf-8"), path=path.relative_to(root).as_posix()
        )
        if document is None or errors:
            return None
        parsed[name] = {key: value.value for key, value in document.fields.items()}
        profile, profile_errors = resolve_profile(
            registry, path=path.relative_to(root).as_posix(), fields=parsed[name]
        )
        if profile is None or profile_errors or profile.id != f"sdlc:{name}":
            return None
    number = match.group(1)
    if any(parsed[name].get("type") != f"sdlc/{name}" for name in parsed):
        return None
    if (
        parsed["spec"].get("artifact_id") != f"SPEC-{number}"
        or parsed["plan"].get("artifact_id") != f"SPEC-{number}-PLAN-0001"
        or parsed["task"].get("artifact_id") != f"SPEC-{number}-TSK-{match.group(2)}"
    ):
        return None
    try:
        parents = (
            json.loads(parsed["plan"]["parent_ids"]),
            json.loads(parsed["task"]["parent_ids"]),
        )
    except (KeyError, ValueError):
        return None
    if parents != ([parsed["spec"]["artifact_id"]], [parsed["plan"]["artifact_id"]]):
        return None
    return (
        spec,
        plan,
        task,
        {name: parsed[name].get("status", "") for name in ("spec", "plan")},
    )


def _bounded_scope(body: str, expected: set[str]) -> bool:
    """Require one live owning-Task row naming exactly the two output paths."""

    visible = _visible_markdown(body)
    if len(re.findall(r"(?m)^## Authorization and Inputs[ \t]*$", visible)) != 1:
        return False
    rows, valid = _rows(
        _section(visible, "Authorization and Inputs"),
        ("Input", "Required state", "Source"),
        allow_other_tables=True,
    )
    scopes = [row[1] for row in rows if row[0] == "Status synchronization"]
    return (
        valid
        and len(scopes) == 1
        and {
            path.rstrip(".")
            for path in re.findall(r"docs/03\.specs/[^\s`|,;]+", scopes[0])
        }
        == expected
    )


def run_sync_status(
    arguments: list[str], *, script_root: Path, registry_path: str
) -> int:
    """Show the bounded projection; change only two status fields with --write."""

    parser = _Parser(prog="documents.py sync-status")
    parser.add_argument("--task", required=True)
    parser.add_argument("--write", action="store_true")
    try:
        options = parser.parse_args(arguments)
    except _UsageError as error:
        print(f"sync-status: {error}", file=sys.stderr)
        return 2
    root = Path(os.environ.get("PROJECT_TEMPLATE_ROOT", script_root)).resolve()
    registry, diagnostics = load_registry(root / registry_path, repo_root=root)
    if registry is None or diagnostics:
        print("sync-status: current Registry is unavailable", file=sys.stderr)
        return 1
    try:
        from .spec_plan_authority import (
            select_contract_generation,
            package_execution_view,
        )
    except ImportError:  # direct scripts/lib import mode
        from spec_plan_authority import (
            select_contract_generation,
            package_execution_view,
        )
    if (
        not re.fullmatch(
            r"docs/03\.specs/[0-9]{4}-[^/]+/tasks/tsk-[0-9]{4}-[^/]+\.md", options.task
        )
        or _regular(root, options.task) is None
    ):
        print("sync-status: Task selector is unsafe or unavailable", file=sys.stderr)
        return 1
    try:
        selected_generation = select_contract_generation(root, root / options.task)
    except ValueError as error:
        print(f"sync-status: {error}", file=sys.stderr)
        return 1
    if selected_generation == "6.0.0":
        if options.write:
            print(
                "sync-status: generation-6 authority cannot be written from Task state",
                file=sys.stderr,
            )
            return 1
        view = package_execution_view(root, (root / options.task).parent.parent)
        print(
            f"execution={view.execution_state or 'unavailable'} complete={view.complete}"
        )
        for issue in view.diagnostics:
            print(f"sync-status: {issue}", file=sys.stderr)
        return 1 if view.execution_state is None else 0
    context = _context(root, options.task, registry)
    if context is None:
        print(
            "sync-status: Task or direct parent chain is unsafe or invalid",
            file=sys.stderr,
        )
        return 1
    spec, plan, task, old = context
    task_text = task.read_text(encoding="utf-8")
    task_state = effective_task(task_text, root=root, path=task)
    if not task_state.valid:
        print("sync-status: owning Task evidence is unavailable", file=sys.stderr)
        return 1
    parsed_task, _ = parse_frontmatter(task_text, path=options.task)
    assert parsed_task is not None
    expected = {spec.relative_to(root).as_posix(), plan.relative_to(root).as_posix()}
    if not _bounded_scope(parsed_task.body, expected):
        print(
            "sync-status: owning Task has no exact bounded synchronization scope",
            file=sys.stderr,
        )
        return 1
    try:
        import spec_evidence
    except ImportError:  # package import in focused tests
        from scripts.validation import spec_evidence

    valid_promotion = not spec_evidence.promotion_findings(
        plan, spec_evidence.stage12_declared_identifiers(root=root), root=root
    )
    new, issues = parent_summary(
        root,
        spec.parent,
        current=(old["spec"], old["plan"]),
        promotion_valid=valid_promotion,
    )
    if new is None:
        for issue in issues:
            print(f"sync-status: {issue}", file=sys.stderr)
        return 1
    for name, path in (("spec", spec), ("plan", plan)):
        print(f"{path.relative_to(root).as_posix()}: {old[name]} -> {new}")
    if not options.write:
        return 0
    updates: dict[Path, str] = {}
    for name, path in (("spec", spec), ("plan", plan)):
        if old[name] == new:
            continue
        source = path.read_text(encoding="utf-8")
        updated = _header_status_update(source, old[name], new)
        if updated is None:
            print("sync-status: parent status field is not canonical", file=sys.stderr)
            return 1
        updates[path] = updated
    for path, updated in updates.items():
        path.write_text(updated, encoding="utf-8")
    return 0
