#!/usr/bin/env python3
"""Read-only, one-way Project proposal from the selected Spec Package."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys


SCRIPT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SCRIPT_ROOT / "scripts/lib"))

from frontmatter_parsing import parse_frontmatter  # noqa: E402
from spec_plan_authority import package_execution_view  # noqa: E402
from task_effective import effective_task  # noqa: E402
from task_proof import _git_read, _origin_github_repository  # noqa: E402


class ProjectionError(ValueError):
    """A required projection source is unavailable or unsafe."""


def _confined_file(root: Path, selector: str, *, suffix: str) -> Path:
    if Path(selector).is_absolute():
        try:
            selector = Path(selector).relative_to(root).as_posix()
        except ValueError as error:
            raise ProjectionError("selector escapes the repository root") from error
    relative = PurePosixPath(selector)
    if (
        not selector
        or "\\" in selector
        or "//" in selector
        or relative.as_posix() != selector
        or any(part in {".", "..", ""} for part in relative.parts)
        or not selector.endswith(suffix)
    ):
        raise ProjectionError("selector must be a normalized repository-relative path")
    current = root
    for part in relative.parts:
        current /= part
        if current.is_symlink():
            raise ProjectionError("selector contains a symlink")
    if not current.is_file():
        raise ProjectionError("selected source unavailable")
    return current


def _fields(path: Path) -> dict[str, str]:
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ProjectionError("selected document unavailable") from error
    parsed, errors = parse_frontmatter(source, path=path.name)
    if parsed is None or errors:
        raise ProjectionError("selected document frontmatter invalid")
    fields = {name: scalar.value for name, scalar in parsed.fields.items()}
    if any(
        not isinstance(fields.get(name), str)
        or not fields[name].strip()
        or any(char in fields[name] for char in "\r\n\x00")
        for name in ("artifact_id", "title")
    ):
        raise ProjectionError("selected document identity or title unavailable")
    return fields


def _issue_metadata(root: Path, selector: str | None, repository: str) -> dict | None:
    if selector is None:
        return None
    path = _confined_file(root, selector, suffix=".json")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ProjectionError("Issue metadata unavailable or invalid JSON") from error
    if not isinstance(value, dict) or set(value) != {"url", "priority"}:
        raise ProjectionError("Issue metadata must contain only url and priority")
    url, priority = value["url"], value["priority"]
    if (
        not isinstance(url, str)
        or re.fullmatch(re.escape(repository) + r"/issues/[1-9][0-9]*", url) is None
    ):
        raise ProjectionError(
            "Issue URL must identify this repository's canonical issue"
        )
    if (
        not isinstance(priority, str)
        or not priority.strip()
        or priority != priority.strip()
        or len(priority) > 100
        or any(ord(char) < 32 or ord(char) == 127 for char in priority)
    ):
        raise ProjectionError("Issue priority must be a short single-line string")
    return {"url": url, "priority": priority, "provenance": "external_input"}


def _local_head(root: Path) -> str:
    result = _git_read(root, "rev-parse", "--verify", "HEAD^{commit}")
    if result is None or result.returncode:
        raise ProjectionError("local Git HEAD unavailable")
    revision = result.stdout.decode("ascii", errors="ignore").strip()
    if re.fullmatch(r"[0-9a-f]{40,64}", revision) is None:
        raise ProjectionError("local Git HEAD invalid")
    return revision


def _source_reference(root: Path, path: Path, repository: str, revision: str) -> dict:
    relative = path.relative_to(root).as_posix()
    tree = _git_read(
        root,
        "--literal-pathspecs",
        "ls-tree",
        "--full-tree",
        "-r",
        "-z",
        revision,
        "--",
        relative,
    )
    if tree is None or tree.returncode:
        raise ProjectionError("local Git source inventory unavailable")
    if not tree.stdout:
        return {
            "source_path": relative,
            "source_state": "untracked",
            "source_revision": None,
            "url": None,
        }
    records = tree.stdout.split(b"\0")
    if len(records) != 2 or records[1] or b"\t" not in records[0]:
        raise ProjectionError("local Git source inventory invalid")
    metadata, listed_path = records[0].split(b"\t", 1)
    if (
        listed_path != os.fsencode(relative)
        or re.fullmatch(rb"100(644|755) blob [0-9a-f]{40,64}", metadata) is None
    ):
        raise ProjectionError("local Git source entry invalid")
    committed = _git_read(root, "show", f"{revision}:{relative}")
    if committed is None or committed.returncode:
        raise ProjectionError("local Git source blob unavailable")
    try:
        same_bytes = path.read_bytes() == committed.stdout
    except OSError as error:
        raise ProjectionError("local source unavailable") from error
    return {
        "source_path": relative,
        "source_state": "committed" if same_bytes else "modified",
        "source_revision": revision if same_bytes else None,
        "url": f"{repository}/blob/{revision}/{relative}" if same_bytes else None,
    }


def project_view(
    root: Path, spec_selector: str, issue_metadata: str | None = None
) -> dict:
    """Project current local sources without storing or changing Task state."""
    root = root.absolute()
    if root.is_symlink() or not root.is_dir():
        raise ProjectionError("repository root unavailable or redirected")
    spec = _confined_file(root, spec_selector, suffix="/spec.md")
    if not spec_selector.startswith("docs/03.specs/"):
        raise ProjectionError("Spec must be in the active Spec stage")
    _confined_file(root, "docs/99.templates/registry.json", suffix=".json")
    view = package_execution_view(root, spec.parent)
    if (
        view.contract_generation is None
        or view.execution_state is None
        or view.diagnostics
        or not view.task_paths
    ):
        detail = "; ".join(view.diagnostics) or "no selected issued Tasks"
        raise ProjectionError("package execution unavailable: " + detail)
    origin = _origin_github_repository(root)
    if origin is None:
        raise ProjectionError("safe public GitHub origin unavailable")
    repository = f"https://github.com/{origin[0]}/{origin[1]}"
    issue = _issue_metadata(root, issue_metadata, repository)
    revision = _local_head(root)

    spec_fields = _fields(spec)
    expected_spec_id = f"SPEC-{spec.parent.name[:4]}"
    if spec_fields["artifact_id"] != expected_spec_id:
        raise ProjectionError("Spec identity disagrees with selected package")
    tasks = []
    for task_path in view.task_paths:
        relative = task_path.relative_to(root).as_posix()
        task = _confined_file(root, relative, suffix=".md")
        fields = _fields(task)
        if not re.fullmatch(
            re.escape(expected_spec_id) + r"-TSK-[0-9]{4}", fields["artifact_id"]
        ):
            raise ProjectionError("Task identity disagrees with selected package")
        effective = effective_task(
            task.read_text(encoding="utf-8"),
            generation=view.contract_generation,
            root=root,
            path=task,
        )
        if not effective.valid:
            raise ProjectionError("effective Task unavailable")
        tasks.append(
            {
                "artifact_id": fields["artifact_id"],
                "title": fields["title"],
                "execution_state": effective.state,
                **_source_reference(root, task, repository, revision),
            }
        )
    return {
        "contract_generation": view.contract_generation,
        "spec": {
            "artifact_id": spec_fields["artifact_id"],
            "title": spec_fields["title"],
            **_source_reference(root, spec, repository, revision),
        },
        "issue": issue,
        "tasks": tasks,
        "local_head": revision,
        "remote_availability": "unknown",
        "execution_state": view.execution_state,
        "complete": view.complete,
        "diagnostics": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, help="repository-relative spec.md")
    parser.add_argument("--issue-metadata", help="repository-relative JSON capture")
    args = parser.parse_args(argv)
    root = Path(os.environ.get("PROJECT_TEMPLATE_ROOT", SCRIPT_ROOT))
    try:
        payload = project_view(root, args.spec, args.issue_metadata)
    except (ProjectionError, OSError, UnicodeError, ValueError) as error:
        print(
            json.dumps({"diagnostics": [str(error)]}, ensure_ascii=False),
            file=sys.stdout,
        )
        return 1
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
