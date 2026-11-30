"""Repository-safe path normalization and Registry target binding."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
import json
import posixpath
import re
import subprocess

try:
    from .document_contract_types import (
        DocumentProfile,
        DocumentRegistry,
        README_ARCHIVE_INDEX,
    )
    from .frontmatter_parsing import parse_frontmatter
    from .lifecycle_types import ACCEPTANCE_ID
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import (
        DocumentProfile,
        DocumentRegistry,
        README_ARCHIVE_INDEX,
    )
    from frontmatter_parsing import parse_frontmatter
    from lifecycle_types import ACCEPTANCE_ID


def _normalized_repo_path(value: str) -> PurePosixPath | None:
    """Return a normalized repository-relative POSIX path, or None."""

    if (
        not value
        or "\\" in value
        or value.startswith("/")
        or re.match(r"^[A-Za-z]:", value)
        or "//" in value
    ):
        return None
    path = PurePosixPath(value)
    if path.as_posix() != value or any(part in {"", ".", ".."} for part in path.parts):
        return None
    return path


def _contained_without_symlinks(
    repo_root: Path,
    relative: PurePosixPath,
) -> bool:
    root = repo_root.resolve()
    candidate = root
    for part in relative.parts:
        candidate /= part
        if candidate.is_symlink():
            return False
    try:
        candidate.resolve(strict=False).relative_to(root)
    except ValueError:
        return False
    return True


def _lexical_root_without_symlinks(repo_root: Path) -> bool:
    lexical_root = repo_root.absolute()
    candidate = Path(lexical_root.anchor)
    for part in lexical_root.parts[1:]:
        candidate /= part
        if candidate.is_symlink():
            return False
    return True


def _target_static_root(target: str) -> PurePosixPath:
    glob_positions = [
        position for marker in "*?[" if (position := target.find(marker)) >= 0
    ]
    if not glob_positions:
        return PurePosixPath(target).parent
    prefix = target[: min(glob_positions)]
    prefix_path = PurePosixPath(prefix.rstrip("/"))
    return prefix_path if prefix.endswith("/") else prefix_path.parent


def _target_static_prefix(target: str) -> PurePosixPath:
    glob_positions = [
        position for marker in "*?[" if (position := target.find(marker)) >= 0
    ]
    if not glob_positions:
        return PurePosixPath(target)
    return PurePosixPath(target[: min(glob_positions)].rstrip("/"))


def _target_patterns_overlap(first: str, second: str) -> bool:
    if first == second:
        return True
    first_has_glob = any(marker in first for marker in "*?[")
    second_has_glob = any(marker in second for marker in "*?[")
    if not first_has_glob and not second_has_glob:
        return False
    if not first_has_glob:
        return _posix_glob_match(second, first)
    if not second_has_glob:
        return _posix_glob_match(first, second)
    first_root = _target_static_root(first)
    second_root = _target_static_root(second)
    return (
        first_root == second_root
        or first_root in second_root.parents
        or second_root in first_root.parents
    )


def _valid_double_star_segments(pattern: str) -> bool:
    return all("**" not in segment or segment == "**" for segment in pattern.split("/"))


def _segment_glob_match(pattern: str, value: str) -> bool:
    expression: list[str] = []
    index = 0
    while index < len(pattern):
        character = pattern[index]
        if character == "*":
            expression.append("[^/]*")
        elif character == "?":
            expression.append("[^/]")
        elif character == "[":
            closing = pattern.find("]", index + 1)
            if closing < 0:
                expression.append(r"\[")
            else:
                content = pattern[index + 1 : closing]
                negated = content.startswith("!")
                if negated:
                    content = content[1:]
                if not content:
                    expression.append(r"\[\]")
                else:
                    content = content.replace("\\", r"\\")
                    if content.startswith("^"):
                        content = "\\" + content
                    expression.append("[" + ("^" if negated else "") + content + "]")
                index = closing
        else:
            expression.append(re.escape(character))
        index += 1
    try:
        return re.fullmatch("".join(expression), value) is not None
    except re.error:
        return False


def _posix_glob_match(pattern: str, path: str) -> bool:
    normalized_path = _normalized_repo_path(path)
    if normalized_path is None or not _valid_double_star_segments(pattern):
        return False
    if pattern == "docs/98.archive/**/*.md" and path == README_ARCHIVE_INDEX:
        return False
    pattern_segments = pattern.split("/")
    path_segments = list(normalized_path.parts)
    memo: dict[tuple[int, int], bool] = {}

    def match(pattern_index: int, path_index: int) -> bool:
        state = (pattern_index, path_index)
        if state in memo:
            return memo[state]
        if pattern_index == len(pattern_segments):
            result = path_index == len(path_segments)
        elif pattern_segments[pattern_index] == "**":
            result = match(pattern_index + 1, path_index) or (
                path_index < len(path_segments) and match(pattern_index, path_index + 1)
            )
        else:
            result = (
                path_index < len(path_segments)
                and _segment_glob_match(
                    pattern_segments[pattern_index], path_segments[path_index]
                )
                and match(pattern_index + 1, path_index + 1)
            )
        memo[state] = result
        return result

    return match(0, 0)


_PATH_IDENTITY_NUMBER = re.compile(r"(?<![0-9])(?P<number>[0-9]{4})(?![0-9])")
_PATH_NUMBER_GLOB = "[0-9]" * 4


def _profile_path_binding(
    profile: DocumentProfile,
    path: str,
) -> tuple[str | None, str | None]:
    """Return the Registry-selected path number and its package parent.

    The stable-identity control selects the filename or the target's numbered
    slug directory. Bare numbered directories are classifications, not package
    owners. The second value is only meaningful for directory ownership.
    """

    normalized = _normalized_repo_path(path)
    source = profile.stable_identity.path_number_source
    if normalized is None or source not in {"filename", "directory"}:
        return None, None

    parts = normalized.parts
    path_indexes = (len(parts) - 1,) if source == "filename" else range(len(parts) - 1)
    bindings: set[tuple[str, str | None]] = set()
    for target in profile.targets:
        if not _posix_glob_match(target, path):
            continue
        target_parts = target.split("/")
        literal_numbers = {
            index: tuple(
                match.group("number")
                for match in _PATH_IDENTITY_NUMBER.finditer(segment)
                if segment[match.end() :].startswith("-")
            )
            for index, segment in enumerate(target_parts)
        }
        target_indexes = (
            (len(target_parts) - 1,)
            if source == "filename"
            else tuple(
                index
                for index, segment in enumerate(target_parts[:-1])
                if f"{_PATH_NUMBER_GLOB}-" in segment
            )
        )
        if source == "directory" and not target_indexes:
            target_indexes = tuple(
                index
                for index in range(len(target_parts) - 1)
                if literal_numbers[index]
            )
        for target_index in target_indexes:
            segment = target_parts[target_index]
            slot_count = segment.count(_PATH_NUMBER_GLOB)
            if slot_count > 1 or (
                slot_count == 0 and len(literal_numbers[target_index]) != 1
            ):
                continue
            prefix = "/".join(target_parts[: target_index + 1])
            suffix = "/".join(target_parts[target_index + 1 :])
            for path_index in path_indexes:
                parent = PurePosixPath(*parts[: path_index + 1]).as_posix()
                remainder = PurePosixPath(*parts[path_index + 1 :]).as_posix()
                if not _posix_glob_match(prefix, parent) or (
                    suffix and not _posix_glob_match(suffix, remainder)
                ):
                    continue
                if slot_count == 0:
                    bindings.add(
                        (
                            literal_numbers[target_index][0],
                            parent if source == "directory" else None,
                        )
                    )
                    continue
                for match in _PATH_IDENTITY_NUMBER.finditer(parts[path_index]):
                    number = match.group("number")
                    if _segment_glob_match(
                        segment.replace(_PATH_NUMBER_GLOB, number), parts[path_index]
                    ):
                        bindings.add(
                            (number, parent if source == "directory" else None)
                        )
    return next(iter(bindings)) if len(bindings) == 1 else (None, None)


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)


def execution_profiles_compatible(
    source: DocumentRegistry, retained: DocumentRegistry
) -> bool:
    """Compare only the execution contract the source Tasks were authored under."""

    fields = (
        "document_type",
        "profile",
        "targets",
        "required_keys",
        "optional_keys",
        "forbidden_keys",
        "scalar_formats",
        "allowed_statuses",
        "transitions",
        "required_sections",
        "optional_sections",
        "forbidden_sections",
        "required_keys_by_status",
        "stable_identity",
        "authorized_initial_statuses",
    )
    source_profiles = {profile.id: profile for profile in source.profiles}
    retained_profiles = {profile.id: profile for profile in retained.profiles}
    return all(
        key in source_profiles
        and key in retained_profiles
        and all(
            getattr(source_profiles[key], field)
            == getattr(retained_profiles[key], field)
            for field in fields
        )
        for key in ("sdlc:spec", "sdlc:plan", "sdlc:task")
    )


def bound_reassignment_target(
    root: Path,
    package: Path,
    source_id: str,
    criterion: str,
    disposition: str,
    work_units: list[list[str]],
    revision: str | None = None,
) -> Path | None:
    """Bind one withdrawn AC to an exact different Task and Plan Work Unit."""

    markers = list(ACCEPTANCE_ID.finditer(disposition))
    targets = []
    for index, marker in enumerate(markers):
        if marker.group() == criterion:
            ending = (
                markers[index + 1].start()
                if index + 1 < len(markers)
                else len(disposition)
            )
            targets.extend(
                re.findall(
                    r"\bSPEC-[0-9]{4}-TSK-[0-9]{4}\b",
                    disposition[marker.end() : ending],
                )
            )
    if len(targets) != 1 or targets[0] == source_id:
        return None
    match = re.fullmatch(r"SPEC-([0-9]{4})-TSK-([0-9]{4})", targets[0])
    if match is None:
        return None
    spec_number, task_number = match.groups()
    try:
        from .archive_history import revision_regular_members, revision_regular_text
    except ImportError:  # direct scripts/lib import mode
        from archive_history import revision_regular_members, revision_regular_text
    if revision:
        members = revision_regular_members(root, revision, "docs/03.specs")
        target_packages = {
            root / str(PurePosixPath(member).parent)
            for member in members or ()
            if re.fullmatch(rf"docs/03\.specs/{spec_number}-[^/]+/spec\.md", member)
        }
    else:
        target_packages = {
            path
            for path in (root / "docs/03.specs").glob(f"{spec_number}-*")
            if path.is_dir() and not path.is_symlink()
        }
    if len(target_packages) != 1:
        return None
    target_package = target_packages.pop()
    issued, issues = _package_structure(root, target_package, revision)
    if issues:
        return None
    for parent_name in ("spec.md", "plan.md"):
        parent_path = target_package / parent_name
        parent_text = (
            revision_regular_text(
                root, revision, parent_path.relative_to(root).as_posix()
            )
            if revision
            else parent_path.read_text(encoding="utf-8")
        )
        parent, parent_errors = (
            parse_frontmatter(parent_text, path=parent_path.as_posix())
            if parent_text
            else (None, ())
        )
        status = parent.fields.get("status") if parent and not parent_errors else None
        if status is None or status.value not in {
            "approved",
            "in-progress",
            "blocked",
            "completed",
        }:
            return None
    candidates = [
        path
        for path in issued
        if re.fullmatch(rf"tsk-{task_number}-[^/]+\.md", path.name)
    ]
    if len(candidates) != 1:
        return None
    sibling = candidates[0]
    label = (
        rf"(?:{re.escape(targets[0])}|TSK-{task_number})"
        if target_package == package
        else re.escape(targets[0])
    )
    href = posixpath.relpath(
        sibling.relative_to(root).as_posix(), package.relative_to(root).as_posix()
    )
    link = rf"\[{label}\]\({re.escape(href)}\)"
    if not any(
        criterion in ACCEPTANCE_ID.findall(row[1])
        and re.fullmatch(link, row[4].strip())
        for row in work_units
        if len(row) == 6
    ):
        return None
    text = (
        revision_regular_text(root, revision, sibling.relative_to(root).as_posix())
        if revision
        else sibling.read_text(encoding="utf-8")
    )
    parsed, errors = (
        parse_frontmatter(text, path=sibling.as_posix()) if text else (None, ())
    )
    if parsed is None or errors:
        return None
    fields = {key: value.value for key, value in parsed.fields.items()}
    try:
        parents = json.loads(fields["parent_ids"])
    except (KeyError, ValueError):
        return None
    return (
        sibling
        if fields.get("type") == "sdlc/task"
        and fields.get("artifact_id") == targets[0]
        and parents == [f"SPEC-{spec_number}-PLAN-0001"]
        else None
    )


def _package_structure(
    root: Path, package: Path, revision: str | None = None
) -> tuple[list[Path], tuple[str, ...]]:
    """Validate the current direct parent chain and retained issued membership."""

    try:
        relative = package.relative_to(root).as_posix()
    except ValueError:
        return [], ("package escapes repository",)
    try:
        from .archive_history import revision_regular_text, revision_regular_members
    except ImportError:
        from archive_history import revision_regular_text, revision_regular_members
    match = re.fullmatch(r"docs/03\.specs/([0-9]{4})-[^/]+", relative)
    if match is None or (
        revision is None
        and any(
            parent.is_symlink()
            for parent in (
                package,
                package.parent,
                package.parent.parent,
                package / "tasks",
            )
        )
    ):
        return [], ("package path or Task directory is unsafe",)
    number = match.group(1)
    parsed = {}
    for name in ("spec", "plan"):
        path = package / f"{name}.md"
        source = (
            revision_regular_text(root, revision, path.relative_to(root).as_posix())
            if revision
            else (
                path.read_text(encoding="utf-8")
                if path.is_file() and not path.is_symlink()
                else None
            )
        )
        if source is None:
            return [], (f"missing regular {name}.md",)
        document, errors = parse_frontmatter(source, path=path.as_posix())
        if document is None or errors:
            return [], (f"{name}.md frontmatter is unavailable",)
        parsed[name] = {key: value.value for key, value in document.fields.items()}
    if (
        parsed["spec"].get("type") != "sdlc/spec"
        or parsed["spec"].get("artifact_id") != f"SPEC-{number}"
        or parsed["plan"].get("type") != "sdlc/plan"
        or parsed["plan"].get("artifact_id") != f"SPEC-{number}-PLAN-0001"
    ):
        return [], ("Spec/Plan type or stable identity disagrees with package path",)
    try:
        plan_parents = json.loads(parsed["plan"]["parent_ids"])
    except (KeyError, ValueError):
        return [], ("Plan parent_ids is unavailable",)
    if plan_parents != [parsed["spec"]["artifact_id"]]:
        return [], ("Plan does not name its direct Spec parent",)
    if revision:
        members = revision_regular_members(
            root, revision, (package / "tasks").relative_to(root).as_posix()
        )
        if members is None:
            return [], ("historical issued Task source is unavailable",)
        paths = [root / member for member in members if member.endswith(".md")]
    else:
        paths = sorted((package / "tasks").glob("*.md"))
    if not paths:
        return [], ("package has no issued Tasks",)
    identities: set[str] = set()
    for path in paths:
        source = (
            revision_regular_text(root, revision, path.relative_to(root).as_posix())
            if revision
            else (
                path.read_text(encoding="utf-8")
                if path.is_file() and not path.is_symlink()
                else None
            )
        )
        if source is None:
            return [], ("issued Task path is not a regular file",)
        task_match = re.fullmatch(r"tsk-([0-9]{4})-[^/]+\.md", path.name)
        document, errors = parse_frontmatter(source, path=path.as_posix())
        if task_match is None or document is None or errors:
            return [], (f"{path.name} has unavailable Task identity",)
        fields = {key: value.value for key, value in document.fields.items()}
        identity = f"SPEC-{number}-TSK-{task_match.group(1)}"
        try:
            parents = json.loads(fields["parent_ids"])
        except (KeyError, ValueError):
            return [], (f"{path.name} parent_ids is unavailable",)
        if (
            fields.get("type") != "sdlc/task"
            or fields.get("artifact_id") != identity
            or parents != [parsed["plan"]["artifact_id"]]
            or identity in identities
        ):
            return [], (f"{path.name} does not resolve to its direct Plan parent",)
        identities.add(identity)
    issued_scope = f":(glob)docs/03.specs/{number}-*/tasks/*.md"
    if revision:
        deleted = subprocess.run(
            [
                "git",
                "log",
                "--diff-filter=D",
                "--name-only",
                "--format=",
                revision,
                "--",
                issued_scope,
            ],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        if deleted.returncode:
            return [], ("issued Task history is unavailable",)
        observed = set(filter(None, deleted.stdout.splitlines()))
    else:
        historical = subprocess.run(
            [
                "git",
                "ls-tree",
                "-r",
                "--name-only",
                "HEAD",
                "--",
                "docs/03.specs",
            ],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
        )
        if historical.returncode:
            return [], ("issued Task history is unavailable",)
        observed = {
            name
            for name in historical.stdout.splitlines()
            if re.match(rf"docs/03\.specs/{number}-[^/]+/tasks/", name)
        }
        if len({PurePosixPath(name).parent.parent for name in observed}) > 1:
            return [], ("issued Task history has ambiguous package owners",)
    missing = []
    for name in sorted(observed):
        historical_task = re.fullmatch(
            rf"docs/03\.specs/{number}-[^/]+/tasks/tsk-([0-9]{{4}})-[^/]+\.md", name
        )
        if historical_task is None:
            return [], ("issued Task history has malformed identity",)
        if f"SPEC-{number}-TSK-{historical_task.group(1)}" not in identities:
            missing.append(name)
    return (
        ([], (f"issued Task was removed: {', '.join(missing)}",))
        if missing
        else (paths, ())
    )


def current_execution_spec(root: Path, spec: Path) -> tuple[str, tuple[str, ...]]:
    """Read the current Spec's execution phase from its safe, bound header."""

    try:
        relative = spec.relative_to(root).as_posix()
    except ValueError:
        return "", ("Spec path escapes the repository",)
    match = re.fullmatch(r"docs/03\.specs/([0-9]{4})-[^/]+/spec\.md", relative)
    if (
        match is None
        or any(
            path.is_symlink()
            for path in (
                spec,
                spec.parent,
                spec.parent.parent,
                spec.parent.parent.parent,
            )
        )
        or not spec.is_file()
    ):
        return "", ("current Spec is not a regular registered package source",)
    parsed, errors = parse_frontmatter(spec.read_text(encoding="utf-8"), path=relative)
    if parsed is None or errors:
        return "", ("current Spec frontmatter is unavailable",)
    fields = {key: value.value for key, value in parsed.fields.items()}
    if (
        fields.get("type") != "sdlc/spec"
        or fields.get("artifact_id") != f"SPEC-{match.group(1)}"
    ):
        return "", ("Spec type or stable identity disagrees with package path",)
    status = fields.get("status", "")
    if status in {"approved", "in-progress", "blocked", "completed"}:
        return status, ()
    return (
        ("", ())
        if status in {"draft", "in-review", "cancelled", "superseded"}
        else ("", ("Spec status is unavailable",))
    )


def bound_work_unit_task(root: Path, plan: Path, task_cell: str) -> Path | None:
    """Bind a six-column Work Unit's Task link to a regular direct-parent Task."""

    link = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", task_cell.strip())
    if link is None or "\\" in link.group(2) or link.group(2).startswith("/"):
        return None
    try:
        relative = plan.parent.relative_to(root).as_posix()
    except ValueError:
        return None
    target = posixpath.normpath(f"{relative}/{link.group(2)}")
    match = re.fullmatch(
        r"docs/03\.specs/([0-9]{4})-[^/]+/tasks/tsk-([0-9]{4})-[^/]+\.md", target
    )
    if match is None:
        return None
    number, task_number = match.groups()
    target_id = f"SPEC-{number}-TSK-{task_number}"
    local_label = f"TSK-{task_number}"
    source = re.fullmatch(r"docs/03\.specs/([0-9]{4})-[^/]+", relative)
    if source is None or link.group(1) not in (
        {target_id, local_label, f"Task {int(task_number)}"}
        if number == source.group(1)
        else {target_id}
    ):
        return None
    task_path = root / target
    issued, issues = _package_structure(root, task_path.parent.parent)
    status, status_issues = current_execution_spec(
        root, task_path.parent.parent / "spec.md"
    )
    target_plan = task_path.parent.parent / "plan.md"
    plan_header, plan_errors = (
        parse_frontmatter(
            target_plan.read_text(encoding="utf-8"), path=target_plan.as_posix()
        )
        if not issues
        else (None, ())
    )
    plan_status = (
        plan_header.fields.get("status") if plan_header and not plan_errors else None
    )
    return (
        task_path
        if (
            not issues
            and not status_issues
            and status
            and task_path in issued
            and plan_status is not None
            and plan_status.value in {"approved", "in-progress", "blocked", "completed"}
        )
        else None
    )


def bound_work_unit_acceptance(
    criteria: set[str], verification: str, local_acceptance: tuple[str, ...]
) -> bool:
    """Bind Spec criteria to the Task's distinct local acceptance namespace."""

    if not criteria or not local_acceptance:
        return False
    marker = re.search(r"(?:^|;)\s*Task acceptance:\s*([^;]+)\s*$", verification)
    if marker is None:
        return criteria.issubset(set(local_acceptance))
    references = [part.strip() for part in marker.group(1).split(",")]
    return bool(verification[: marker.start()].strip(" ;")) and all(
        ACCEPTANCE_ID.fullmatch(reference) and reference in local_acceptance
        for reference in references
    )


def current_completion_candidate(root: Path, package: Path) -> bool:
    """Select terminal Task packages for diagnostics, without granting closure."""

    status, status_issues = current_execution_spec(root, package / "spec.md")
    if status_issues or not status:
        return False
    issued, issues = _package_structure(root, package)
    if issues:
        return False
    try:
        from .task_effective import effective_task
    except ImportError:  # direct scripts/lib import mode
        from task_effective import effective_task
    tasks = [
        effective_task(path.read_text(encoding="utf-8"), root=root, path=path)
        for path in issued
    ]
    return status == "completed" or (
        any(task.state == "completed" for task in tasks)
        and all(
            task.valid and task.state in {"completed", "cancelled"} for task in tasks
        )
    )


def _coalesced_archive_roots(roots: set[str]) -> tuple[str, ...]:
    """Remove retained roots already covered by an owning package root."""

    selected: list[str] = []
    for candidate in sorted(roots, key=lambda value: (value.count("/"), value)):
        parts = PurePosixPath(candidate).parts
        if any(
            parts[: len(PurePosixPath(root).parts)] == PurePosixPath(root).parts
            for root in selected
        ):
            continue
        selected.append(candidate)
    return tuple(selected)


def _retained_root_profiles(
    registry: DocumentRegistry, paths: tuple[str, ...]
) -> dict[str, tuple[tuple[DocumentProfile, ...], str]]:
    """Map each retained root to every profile owning a member, and its kind."""

    found: dict[str, tuple[tuple[DocumentProfile, ...], str]] = {}
    for path in paths:
        if not path.startswith("docs/98.archive/"):
            continue
        for profile in registry.profiles:
            if profile.retention_mode != "move-frozen-body" or not any(
                _posix_glob_match(target, path) for target in profile.targets
            ):
                continue
            _number, owner = _profile_path_binding(profile, path)
            kind = "tree" if owner else "blob"
            profiles, _kind = found.get(owner or path, ((), kind))
            if all(item.id != profile.id for item in profiles):
                found[owner or path] = ((*profiles, profile), kind)
    roots = set(_coalesced_archive_roots(set(found)))
    return {root: value for root, value in found.items() if root in roots}


def _ls_tree_records(stdout: str) -> list[tuple[str, str, str, str]] | None:
    """Parse NUL-terminated `ls-tree` output into mode, type, object, and path."""

    records: list[tuple[str, str, str, str]] = []
    for record in stdout.removesuffix("\0").split("\0") if stdout else ():
        metadata, separator, path = record.partition("\t")
        parts = metadata.split()
        if separator != "\t" or len(parts) != 3:
            return None
        records.append((parts[0], parts[1], parts[2], path))
    return records
