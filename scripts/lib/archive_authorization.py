"""Read scoped Archive authorization from an immutable, reachable Task snapshot."""

from __future__ import annotations

import fnmatch
import json
import re
from pathlib import Path
from pathlib import PurePosixPath

try:
    from .archive_history import revision_regular_text
    from .identity_history import _git_read
    from .markdown_links import visible_markdown
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from archive_history import revision_regular_text
    from identity_history import _git_read
    from markdown_links import visible_markdown


_REFERENCE = re.compile(
    r"^(?P<commit>[0-9a-f]{40}(?:[0-9a-f]{24})?):(?P<path>docs/[^\s:]+\.md)$"
)
_TASK_ID = re.compile(r'^artifact_id: "(SPEC-\d{4}-TSK-\d{4})"$', re.MULTILINE)
_SPEC_ID = re.compile(r'^spec_id: "(SPEC-\d{4})"$', re.MULTILINE)
_TYPE = re.compile(r'^type: "?([^"\n]+)"?$', re.MULTILINE)
_STATUS = re.compile(r'^status: "?([^"\n]+)"?$', re.MULTILINE)
_REQUIRED = (
    "Unit",
    "Action",
    "Before",
    "After",
    "Actor",
    "Scope",
    "Approving instruction",
    "Authority",
)


def _header(text: str) -> str:
    """Return only the authored frontmatter, never examples in the body."""

    lines = text.splitlines()
    if not lines or lines[0] != "---":
        return ""
    end = next((index for index in range(1, len(lines)) if lines[index] == "---"), None)
    return "\n".join(lines[1:end]) if end is not None else ""


def _section(text: str, heading: str) -> str | None:
    marker = f"## {heading}"
    lines = visible_markdown(text, preserve_inline_code=True).splitlines()
    if lines.count(marker) != 1:
        return None
    start = lines.index(marker) + 1
    end = next(
        (i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines)
    )
    return "\n".join(lines[start:end])


def _key_values(
    text: str, heading: str, required: tuple[str, ...]
) -> dict[str, str] | None:
    body = _section(text, heading)
    if body is None:
        return None
    values: dict[str, str] = {}
    for line in body.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip().strip("`") for cell in line.strip().strip("|").split("|")]
        if len(cells) != 2 or cells[0] not in required:
            continue
        if cells[0] in values:
            return None
        values[cells[0]] = cells[1]
    return values if all(values.get(field) for field in required) else None


def _authorization_record(
    text: str, heading: str, required: tuple[str, ...], unit: str
) -> dict[str, str] | None:
    """Select one scoped receipt, rejecting malformed records anywhere in a batch."""

    body = _section(text, heading)
    if body is None:
        return None
    if not any(line.startswith("###") for line in body.splitlines()):
        return _key_values(text, heading, required)

    records: dict[str, dict[str, str]] = {}
    current: str | None = None
    phase = 0
    for line in body.splitlines():
        if not line.strip():
            continue
        if line.startswith("### "):
            current = line[4:].strip()
            if (
                not current.startswith("docs/98.archive/")
                or not _canonical_path(current)
                or current in records
            ):
                return None
            records[current] = {}
            phase = 0
            continue
        if current is None or not line.startswith("|"):
            return None
        cells = [cell.strip().strip("`") for cell in line.strip().strip("|").split("|")]
        if len(cells) != 2:
            return None
        if phase == 0:
            if cells != ["Field", "Value"]:
                return None
            phase = 1
        elif phase == 1:
            if cells != ["---", "---"]:
                return None
            phase = 2
        else:
            key, value = cells
            if key not in required or not value or key in records[current]:
                return None
            records[current][key] = value

    for name, values in records.items():
        if (
            not all(values.get(field) for field in required)
            or values["Unit"] != name
            or name not in values["Scope"].split()
            or values["Action"] not in values["Scope"].split()
            or any(
                token.startswith("docs/98.archive/") and token != name
                for token in values["Scope"].split()
            )
        ):
            return None
    return records.get(unit)


def _canonical_path(path: str) -> bool:
    return (
        not path.startswith("/")
        and all(part not in {"", ".", ".."} for part in path.split("/"))
        and PurePosixPath(path).as_posix() == path
    )


def _historical_registry(history_root: Path, revision: str) -> dict | None:
    content = revision_regular_text(
        history_root, revision, "docs/99.templates/registry.json"
    )
    if content is None:
        return None
    try:
        registry = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return None
    try:
        from .registry_parsing import _parse_registry_text
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from registry_parsing import _parse_registry_text
    parsed, errors = _parse_registry_text(
        content, source_path="docs/99.templates/registry.json", historical=True
    )
    return (
        registry
        if parsed is not None and not errors and isinstance(registry, dict)
        else None
    )


def historical_task_source(
    history_root: Path, revision: str, identity: str
) -> str | None:
    """Resolve a unique governed decision Task in the action's own snapshot."""

    registry = _historical_registry(history_root, revision)
    if registry is None:
        return None
    profiles = [
        profile for profile in registry["profiles"] if profile.get("id") == "sdlc:task"
    ]
    if len(profiles) != 1:
        return None
    listing = _git_read(
        history_root, "ls-tree", "-r", "--name-only", revision, "--", "docs"
    )
    if listing is None:
        return None
    matches: list[str] = []
    for path in listing.stdout.splitlines():
        if not any(
            fnmatch.fnmatchcase(path, target) for target in profiles[0]["targets"]
        ):
            continue
        source = revision_regular_text(history_root, revision, path)
        if source is None:
            return None
        header = _header(source)
        found = _TASK_ID.search(header)
        declared_type = _TYPE.search(header)
        if (
            found
            and found.group(1) == identity
            and declared_type
            and declared_type.group(1) == "sdlc/task"
        ):
            matches.append(source)
    return matches[0] if len(matches) == 1 else None


def _registered_authority(
    history_root: Path, revision: str, path: str, registry: dict
) -> bool | None:
    if not _canonical_path(path):
        return False
    profiles = [
        profile
        for profile in registry["profiles"]
        if isinstance(profile, dict)
        and any(
            fnmatch.fnmatchcase(path, target)
            for target in profile.get("targets", ())
            if isinstance(target, str)
        )
    ]
    if len(profiles) != 1:
        return False
    content = _git_read(history_root, "show", f"{revision}:{path}")
    if content is None:
        return None
    status = _STATUS.search(_header(content.stdout))
    if status is None:
        return False
    if profiles[0].get("id") == "sdlc:architecture-decision":
        return status.group(1) == "accepted"
    if path == ".agents/governance/approval-boundaries.md":
        return status.group(1) == "active"
    return False


def _decision_rows(text: str, heading: str) -> list[tuple[str, ...]] | None:
    body = _section(text, heading)
    if body is None:
        return None
    rows: list[tuple[str, ...]] = []
    for line in body.splitlines():
        if not line.startswith("|"):
            continue
        cells = tuple(
            cell.strip().strip("`") for cell in line.strip().strip("|").split("|")
        )
        if (
            len(cells) == 7
            and cells[0] not in ("Unit", "---")
            and not cells[0].startswith("---")
        ):
            rows.append(cells)
    return rows


def _unique_task_at_revision(
    history_root: Path, revision: str, identity: str, path: str
) -> bool | None:
    listing = _git_read(
        history_root,
        "ls-tree",
        "-r",
        "--name-only",
        revision,
        "--",
        "docs/03.specs",
        "docs/98.archive/completed",
        "docs/98.archive/retired",
    )
    if listing is None:
        return None
    found: list[str] = []
    for candidate in listing.stdout.splitlines():
        if not candidate.endswith(".md") or "/tasks/" not in candidate:
            continue
        content = revision_regular_text(history_root, revision, candidate)
        if content is None:
            return None
        match = _TASK_ID.search(_header(content))
        if match and match.group(1) == identity:
            found.append(candidate)
            if len(found) > 1:
                return False
    return found == [path]


def historical_authorization(
    history_root: Path,
    *,
    task_id: str,
    decision_text: str,
    unit: str,
    action: str,
    before: str,
    after: str,
    action_commit: str | None,
    heading: str = "Archive Decisions",
    approval_heading: str = "Archive Authorization",
    approval_fields: tuple[str, ...] = _REQUIRED,
    task_profile: str = "sdlc:task",
) -> str | None:
    """Return a structural blocker; external approval authenticity stays human-owned."""

    rows = _decision_rows(decision_text, heading)
    if rows is None:
        return "the owning Task has no Archive Decisions section"
    candidates = [row for row in rows if row[:4] == (unit, action, before, after)]
    if len(candidates) != 1:
        return "the owning Task has no unique decision for the unit, action, and states"
    _unit, _action, _before, _after, reference, authority, reason = candidates[0]
    if not reason:
        return "the Archive decision has no reason"
    match = _REFERENCE.fullmatch(reference)
    if match is None:
        return "the authorization reference is not a full commit:path"
    commit, path = match.group("commit", "path")
    object_format = _git_read(history_root, "rev-parse", "--show-object-format")
    if object_format is None or object_format.stdout.strip() not in {"sha1", "sha256"}:
        return "the Git object format is unavailable or unsupported"
    if len(commit) != (40 if object_format.stdout.strip() == "sha1" else 64):
        return "the authorization reference has the wrong object-ID length"
    if not _canonical_path(path) or "/tasks/" not in path:
        return "the authorization reference does not name a Task"
    reachable = _git_read(history_root, "merge-base", "--is-ancestor", commit, "HEAD")
    if reachable is None:
        return "the authorization commit is unavailable from the inspected history"
    if action_commit is not None:
        prior = _git_read(
            history_root, "merge-base", "--is-ancestor", commit, action_commit
        )
        if prior is None or commit == action_commit:
            return "the authorization does not predate the action"
    snapshot_text = revision_regular_text(history_root, commit, path)
    snapshot = (
        _git_read(history_root, "show", f"{commit}:{path}")
        if snapshot_text is not None
        else None
    )
    if snapshot is None:
        return "the historical authorization Task is unavailable"
    header = _header(snapshot.stdout)
    historical_id = _TASK_ID.search(header)
    if historical_id is None or historical_id.group(1) != task_id:
        return "the historical Task has a different stable identity"
    registry = _historical_registry(history_root, commit)
    if registry is None:
        return "the historical Registry is unavailable"
    profiles = [
        profile
        for profile in registry["profiles"]
        if isinstance(profile, dict) and profile.get("id") == task_profile
    ]
    if len(profiles) != 1:
        return "the historical Task profile is unavailable or ambiguous"
    task_contract = profiles[0]
    if not any(
        fnmatch.fnmatchcase(path, target)
        for target in task_contract.get("targets", ())
        if isinstance(target, str)
    ):
        return "the historical approval path was not a governed Task target"
    try:
        from .spec_plan_authority import select_contract_generation
    except ImportError:
        from spec_plan_authority import select_contract_generation
    try:
        selected_generation = select_contract_generation(
            history_root, history_root / path, commit
        )
    except ValueError:
        return "the historical Task contract generation is unavailable"
    spec_id = _SPEC_ID.search(header)
    declared_type = _TYPE.search(header)
    identity = re.fullmatch(r"SPEC-(\d{4})-TSK-(\d{4})", task_id)
    if (
        identity is None
        or (
            selected_generation not in {"4.0.0", "6.0.0"}
            and (spec_id is None or spec_id.group(1) != f"SPEC-{identity.group(1)}")
        )
        or declared_type is None
        or declared_type.group(1)
        != f"{task_contract.get('type')}/{task_contract.get('profile')}"
        or not re.search(
            rf"/(?:{identity.group(1)})-[^/]+/tasks/tsk-{identity.group(2)}-[^/]+\.md$",
            path,
        )
    ):
        return "the historical Task path, type, and stable identity disagree"
    if selected_generation in {"4.0.0", "6.0.0"}:
        try:
            from .frontmatter_parsing import parse_frontmatter
            from .task_effective import historical_regular_blob
        except ImportError:  # pragma: no cover - direct scripts/lib import mode
            from frontmatter_parsing import parse_frontmatter
            from task_effective import historical_regular_blob
        task_parsed, errors = parse_frontmatter(snapshot.stdout, path=path)
        package_path = path.rsplit("/tasks/", 1)[0]
        plan_path, spec_path = (
            f"{package_path}/{name}" for name in ("plan.md", "spec.md")
        )
        if not all(
            historical_regular_blob(history_root, commit, member)
            for member in (path, plan_path, spec_path)
        ):
            return "the historical Task parent chain is not regular files"
        plan_blob = _git_read(history_root, "show", f"{commit}:{plan_path}")
        spec_blob = _git_read(history_root, "show", f"{commit}:{spec_path}")
        plan_parsed, plan_errors = (
            parse_frontmatter(plan_blob.stdout, path=plan_path)
            if plan_blob
            else (None, ())
        )
        spec_parsed, spec_errors = (
            parse_frontmatter(spec_blob.stdout, path=spec_path)
            if spec_blob
            else (None, ())
        )
        if (
            task_parsed is None
            or plan_parsed is None
            or spec_parsed is None
            or errors
            or plan_errors
            or spec_errors
        ):
            return "the historical Task parent chain is unavailable"
        plan_id = plan_parsed.fields.get("artifact_id")
        spec_id_field = spec_parsed.fields.get("artifact_id")
        try:
            task_parents = json.loads(task_parsed.fields["parent_ids"].value)
            plan_parents = json.loads(plan_parsed.fields["parent_ids"].value)
        except (KeyError, ValueError):
            return "the historical Task parent chain is malformed"
        if (
            plan_id is None
            or spec_id_field is None
            or plan_id.value != f"SPEC-{identity.group(1)}-PLAN-0001"
            or spec_id_field.value != f"SPEC-{identity.group(1)}"
            or task_parents != [plan_id.value]
            or plan_parents != [spec_id_field.value]
            or plan_parsed.fields.get("type") is None
            or plan_parsed.fields["type"].value != "sdlc/plan"
            or spec_parsed.fields.get("type") is None
            or spec_parsed.fields["type"].value != "sdlc/spec"
        ):
            return "the historical Task parent chain disagrees with its identities"
    try:
        from .task_effective import effective_task
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from task_effective import effective_task
    task = effective_task(
        snapshot.stdout,
        generation=selected_generation,
        root=history_root,
        path=history_root / path,
        revision=commit if selected_generation in {"4.0.0", "6.0.0"} else None,
        task_targets=tuple(
            target
            for target in task_contract.get("targets", ())
            if isinstance(target, str)
        ),
    )
    if (
        not task.valid
        or task.state not in {"in-progress", "completed"}
        or (
            selected_generation in {"4.0.0", "6.0.0"}
            and task.state == "completed"
            and not task.complete
        )
    ):
        return "the historical Task had no approved execution state"
    unique = _unique_task_at_revision(history_root, commit, task_id, path)
    if unique is not True:
        return "the historical Task identity is unavailable or ambiguous"
    approval = _authorization_record(
        snapshot.stdout, approval_heading, approval_fields, unit
    )
    if approval is None:
        return "the historical Task has no complete Archive Authorization record"
    if action_commit is None:
        current_approval = _authorization_record(
            decision_text, approval_heading, approval_fields, unit
        )
        if current_approval is None:
            return "the current Task has no complete Archive Authorization record"
        if current_approval != approval:
            return "the current Archive Authorization differs from the prior approval"
    for field, expected in (
        ("Unit", unit),
        ("Action", action),
        ("Before", before),
        ("After", after),
        ("Authority", authority),
    ):
        if approval[field] != expected:
            return (
                f"historical authorization {field.lower()} does not match the decision"
            )
    if approval["Actor"].lower() in {"self", "unknown", "none"}:
        return "the authorization names no accountable actor"
    scope_tokens = approval["Scope"].split()
    if unit not in scope_tokens or action not in scope_tokens:
        return "the historical execution scope does not cover the unit and action"
    if approval["Approving instruction"].lower() in {
        "self-approved",
        "approved",
        "none",
    }:
        return "the record has no approving instruction or verifiable reference"
    authority_state = _registered_authority(history_root, commit, authority, registry)
    if authority_state is not True:
        return "the historical authority is unavailable or not active at approval"
    return None
