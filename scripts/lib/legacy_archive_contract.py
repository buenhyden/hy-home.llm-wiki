"""Read original legacy Archive generations and frozen Task identities."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

try:
    from .archive_history import revision_regular_members
    from .frontmatter_parsing import parse_frontmatter
    from .spec_plan_authority import (
        REGISTRY,
        SUPPORTED,
        ContractSelectionError,
        _git,
        _registry,
        _regular_revision_text,
        _source,
    )
except ImportError:  # direct scripts/lib import mode
    from archive_history import revision_regular_members
    from frontmatter_parsing import parse_frontmatter
    from spec_plan_authority import (
        REGISTRY,
        SUPPORTED,
        ContractSelectionError,
        _git,
        _registry,
        _regular_revision_text,
        _source,
    )


def cached_registry_history_available(root: Path, history: str) -> bool:
    """Recheck every Registry blob before reusing a projected ancestry result."""
    revisions = history.splitlines()
    if not revisions:
        return False
    try:
        result = subprocess.run(
            ["git", "cat-file", "--batch-check=%(objecttype)"],
            input="".join(f"{revision}:{REGISTRY}\n" for revision in revisions),
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
            timeout=30.0,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return False
    return result.returncode == 0 and result.stdout.splitlines() == [
        "blob" for _ in revisions
    ]


def retained_legacy_generation(
    root: Path, package: Path, head: str, revision: str | None, identity: str
) -> tuple[str, str] | None:
    """Select an Archive body's first retained Registry when it predates 4."""
    relative = package.relative_to(root).as_posix()
    if not relative.startswith("docs/98.archive/"):
        return None
    history = _git(
        root, "rev-list", "--reverse", "--full-history", head, "--", relative
    )
    if history is None:
        raise ContractSelectionError(
            "AUTH_HISTORY_UNAVAILABLE", relative, "retained-root history unavailable"
        )
    first = None
    for commit in history.splitlines():
        entry = _git(root, "ls-tree", commit, "--", relative)
        if entry is None:
            raise ContractSelectionError(
                "AUTH_HISTORY_UNAVAILABLE", relative, "retained-root tree unavailable"
            )
        if entry.strip():
            first = commit
            break
    if first is None:
        return None
    generation = str(_registry(root, first)["schema_version"])
    if generation not in {"2.0.0", "3.0.0"}:
        return None
    for name, expected_id, expected_type in (
        ("spec.md", identity, "sdlc/spec"),
        ("plan.md", f"{identity}-PLAN-0001", "sdlc/plan"),
    ):
        path = package / name
        member = path.relative_to(root).as_posix()
        retained = _regular_revision_text(root, first, member)
        current = _source(root, path, revision)
        if retained is None or current is None or retained != current:
            raise ContractSelectionError(
                "AUTH_PARENT_CHAIN_INVALID", member, "retained body differs from source"
            )
        parsed, errors = parse_frontmatter(retained, path=member)
        if parsed is None or errors:
            raise ContractSelectionError(
                "AUTH_PARENT_CHAIN_INVALID", member, "retained identity unavailable"
            )
        fields = parsed.fields
        if (
            fields.get("artifact_id") is None
            or fields["artifact_id"].value != expected_id
            or fields.get("type") is None
            or fields["type"].value != expected_type
            or (
                name == "plan.md"
                and (
                    fields.get("spec_id") is None or fields["spec_id"].value != identity
                )
            )
        ):
            raise ContractSelectionError(
                "AUTH_PARENT_CHAIN_INVALID",
                member,
                "retained identity mismatches source",
            )
    return generation, first


def legacy_archive_tasks(
    root: Path, package: Path, revision: str | None, identity: str
) -> tuple[list[Path], tuple[str, ...]]:
    """Read a frozen 2/3 Archive Task chain using its original spec_id form."""
    task_dir = package / "tasks"
    if revision is None and task_dir.is_symlink():
        return [], ("Archive Task directory is unsafe",)
    if revision is not None:
        members = revision_regular_members(
            root, revision, task_dir.relative_to(root).as_posix()
        )
        if members is None:
            return [], ("historical issued Task source is unavailable",)
        paths = sorted(
            root / member
            for member in members
            if Path(member).parent.as_posix() == task_dir.relative_to(root).as_posix()
            and member.endswith(".md")
        )
    else:
        paths = sorted(task_dir.glob("*.md"))
    if not paths:
        return [], ("package has no issued Tasks",)
    seen: set[str] = set()
    for path in paths:
        match = re.fullmatch(r"tsk-([0-9]{4})-[^/]+\.md", path.name)
        source = _source(root, path, revision)
        if match is None or source is None:
            return [], (f"{path.name} has unavailable Task identity",)
        parsed, errors = parse_frontmatter(source, path=path.as_posix())
        expected = f"{identity}-TSK-{match.group(1)}"
        if parsed is None or errors:
            return [], (f"{path.name} has unavailable Task identity",)
        fields = parsed.fields
        if (
            fields.get("type") is None
            or fields["type"].value != "sdlc/task"
            or fields.get("artifact_id") is None
            or fields["artifact_id"].value != expected
            or fields.get("spec_id") is None
            or fields["spec_id"].value != identity
            or expected in seen
        ):
            return [], (f"{path.name} does not resolve to its original Spec",)
        seen.add(expected)
    return paths, ()


def derived_history_unadopted(root: Path, head: str) -> bool:
    if _git(root, "rev-parse", "--is-shallow-repository") != "false\n":
        return False
    history = _git(root, "rev-list", head, "--", REGISTRY)
    if history is None:
        return False
    for commit in history.splitlines():
        source = _regular_revision_text(root, commit, REGISTRY)
        if source is None:
            return False
        try:
            data = json.loads(source)
        except ValueError:
            return False
        if not isinstance(data, dict) or data.get("schema_version") not in SUPPORTED:
            return False
        controls = data.get("lifecycle_controls")
        if isinstance(controls, dict) and "spec_plan_authority_adoption" in controls:
            return False
    return True
