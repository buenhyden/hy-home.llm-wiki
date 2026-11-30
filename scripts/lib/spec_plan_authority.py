"""Select the Spec/Plan contract and project Task-owned execution state.

The adoption marker is a declaration, never a substitute for Git ancestry.
Historical packages keep the contract under which their direct parent chain
was issued, including after a later Archive move.
"""

from __future__ import annotations

import json
import re
import subprocess
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

try:
    from .archive_history import revision_regular_text
    from .document_path_binding import _package_structure
    from .frontmatter_parsing import parse_frontmatter
    from .task_evidence import effective_task
except ImportError:  # direct scripts/lib import mode
    from archive_history import revision_regular_text
    from document_path_binding import _package_structure
    from frontmatter_parsing import parse_frontmatter
    from task_evidence import effective_task


REGISTRY = "docs/99.templates/registry.json"
ADOPTION = {
    "from_schema_version": "4.0.0",
    "cutover": "first-spec-plan-authority-only-commit",
}
SUPPORTED = frozenset({"2.0.0", "3.0.0", "4.0.0", "6.0.0"})
_INVOCATION_CACHE: ContextVar[dict[tuple[object, ...], object] | None] = ContextVar(
    "spec_plan_selector_invocation", default=None
)


@contextmanager
def selector_invocation():
    """Scope Git ancestry reuse to one validation invocation."""
    token = _INVOCATION_CACHE.set({})
    try:
        yield
    finally:
        _INVOCATION_CACHE.reset(token)


class ContractSelectionError(ValueError):
    """A typed, fail-closed selector finding for CLI and validators."""

    def __init__(self, code: str, path: str, message: str):
        self.code, self.path, self.message = code, path, message
        super().__init__(f"{code}: {path}: {message}")


@dataclass(frozen=True)
class PackageExecutionView:
    contract_generation: str | None
    parent_authority_statuses: tuple[str | None, str | None]
    task_paths: tuple[Path, ...]
    execution_state: str | None
    complete: bool
    diagnostics: tuple[str, ...]


def _git(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
            timeout=30.0,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return None
    return result.stdout if result.returncode == 0 else None


def _regular_revision_text(root: Path, revision: str, relative: str) -> str | None:
    return revision_regular_text(root, revision, relative)


def _registry(root: Path, revision: str | None) -> dict[str, object]:
    relative = REGISTRY
    if revision is not None:
        resolved = _git(root, "rev-parse", "--verify", revision)
        if resolved is None:
            raise ContractSelectionError(
                "AUTH_HISTORY_UNAVAILABLE", relative, "Registry revision unavailable"
            )
        return _registry_at_revision(root, resolved.strip())
    try:
        source = (
            (root / relative).read_text(encoding="utf-8")
            if (root / relative).is_file() and not (root / relative).is_symlink()
            else None
        )
    except (OSError, UnicodeError) as error:
        raise ContractSelectionError(
            "AUTH_REGISTRY_UNAVAILABLE", relative, "Registry source unreadable"
        ) from error
    if source is None:
        raise ContractSelectionError(
            "AUTH_REGISTRY_UNAVAILABLE", relative, "regular Registry source unavailable"
        )
    return _checked_registry_json(source, historical=False)


@lru_cache(maxsize=16)
def _checked_registry_json(source: str, *, historical: bool) -> dict[str, object]:
    try:
        from .registry_parsing import _parse_registry_text
    except ImportError:
        from registry_parsing import _parse_registry_text
    parsed, diagnostics = _parse_registry_text(
        source, source_path=REGISTRY, historical=historical
    )
    if parsed is None or diagnostics:
        code = diagnostics[0].code if diagnostics else "AUTH_REGISTRY_INVALID"
        raise ContractSelectionError(
            code, REGISTRY, "Registry closed structure invalid"
        )
    data = json.loads(source)
    if parsed.schema_version not in SUPPORTED:
        raise ContractSelectionError(
            "AUTH_GENERATION_UNSUPPORTED", REGISTRY, "Registry generation unsupported"
        )
    return data


def _registry_at_revision(root: Path, revision: str) -> dict[str, object]:
    source = _regular_revision_text(root, revision, REGISTRY)
    if source is None:
        raise ContractSelectionError(
            "AUTH_REGISTRY_UNAVAILABLE",
            REGISTRY,
            "regular historical Registry unavailable",
        )
    return _checked_registry_json(source, historical=True)


def _fresh_output_without_marker(root: Path) -> bool:
    """Derived output may omit control only without maintained adoption ancestry."""
    repository = _git(root, "rev-parse", "--show-toplevel")
    try:
        from .project_template_identity import load_identity
    except ImportError:  # direct scripts/lib import mode
        from project_template_identity import load_identity
    try:
        mode = load_identity(root).workspace_mode
    except (OSError, ValueError):
        return False
    if repository is None or Path(repository.strip()).resolve() != root:
        return mode in {"template", "derived"}
    if mode != "derived":
        return False
    head = _git(root, "rev-parse", "HEAD")
    return bool(head and _derived_history_unadopted(root, head.strip()))


def _derived_history_unadopted(root: Path, head: str) -> bool:
    try:
        from .legacy_archive_contract import derived_history_unadopted
    except ImportError:  # direct scripts/lib import mode
        from legacy_archive_contract import derived_history_unadopted
    return derived_history_unadopted(root, head)


def _adoption_parent(root: Path, head: str) -> str | None:
    resolved = _git(root, "rev-parse", "--verify", head)
    if resolved is None:
        raise ContractSelectionError(
            "AUTH_HISTORY_UNAVAILABLE", REGISTRY, "history revision unavailable"
        )
    commit = resolved.strip()
    if _git(root, "rev-parse", "--is-shallow-repository") != "false\n":
        raise ContractSelectionError(
            "AUTH_HISTORY_UNAVAILABLE", REGISTRY, "complete history required"
        )
    history = _git(
        root,
        "rev-list",
        "--full-history",
        "--topo-order",
        "--reverse",
        commit,
        "--",
        REGISTRY,
    )
    if history is None:
        raise ContractSelectionError(
            "AUTH_HISTORY_UNAVAILABLE", REGISTRY, "Registry ancestry unavailable"
        )
    return _adoption_parent_at_commit(root, commit, history)


def _ancestry_declaration(root: Path, commit: str) -> tuple[str, object]:
    """Read only the historical generation and marker needed for ancestry."""
    source = _regular_revision_text(root, commit, REGISTRY)
    if source is None:
        raise ContractSelectionError(
            "AUTH_HISTORY_UNAVAILABLE",
            REGISTRY,
            "regular Registry ancestry unavailable",
        )

    def unique_pairs(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate Registry key")
            value[key] = item
        return value

    try:
        data = json.loads(source, object_pairs_hook=unique_pairs)
    except ValueError as error:
        raise ContractSelectionError(
            "AUTH_REGISTRY_INVALID", REGISTRY, "Registry ancestry JSON invalid"
        ) from error
    if not isinstance(data, dict) or data.get("schema_version") not in SUPPORTED:
        raise ContractSelectionError(
            "AUTH_GENERATION_UNSUPPORTED",
            REGISTRY,
            "Registry ancestry generation unsupported",
        )
    controls = data.get("lifecycle_controls")
    if controls is not None and not isinstance(controls, dict):
        raise ContractSelectionError(
            "AUTH_REGISTRY_INVALID", REGISTRY, "Registry ancestry controls invalid"
        )
    return data["schema_version"], (
        controls.get("spec_plan_authority_adoption") if controls else None
    )


def _adoption_parent_at_commit(root: Path, head: str, history: str) -> str | None:
    """Project ancestry, reusing it only inside the active invocation."""
    cache = _INVOCATION_CACHE.get()
    key = (root, head, history)
    if cache is not None and key in cache:
        try:
            from .legacy_archive_contract import cached_registry_history_available
        except ImportError:
            from legacy_archive_contract import cached_registry_history_available
        if not cached_registry_history_available(root, history):
            raise ContractSelectionError(
                "AUTH_HISTORY_UNAVAILABLE", REGISTRY, "Registry ancestry unavailable"
            )
        return cache[key]
    boundary: str | None = None
    for commit in history.splitlines():
        generation, marker = _ancestry_declaration(root, commit)
        if generation == "6.0.0":
            _registry(root, commit)  # full closed shape at and after cutover
            if marker != ADOPTION:
                raise ContractSelectionError(
                    "AUTH_MARKER_INVALID",
                    REGISTRY,
                    "adoption marker missing or changed",
                )
            parents = (
                _git(root, "rev-list", "--parents", "-n", "1", commit) or ""
            ).split()[1:]
            parent_generations = [
                _ancestry_declaration(root, parent)[0] for parent in parents
            ]
            if parent_generations == ["4.0.0"]:
                try:
                    _registry(root, parents[0])  # cutover parent needs full shape
                except ContractSelectionError as error:
                    raise ContractSelectionError(
                        "AUTH_REGISTRY_INVALID",
                        REGISTRY,
                        "generation-4 cutover parent Registry invalid",
                    ) from error
                if boundary is not None:
                    raise ContractSelectionError(
                        "AUTH_CUTOVER_AMBIGUOUS",
                        REGISTRY,
                        "parallel generation-6 adoption boundaries",
                    )
                boundary = parents[0]
            elif not parent_generations or any(
                value != "6.0.0" for value in parent_generations
            ):
                raise ContractSelectionError(
                    "AUTH_CUTOVER_AMBIGUOUS",
                    REGISTRY,
                    "generation-6 commit lacks a single generation-4 adoption parent",
                )
        elif marker is not None:
            raise ContractSelectionError(
                "AUTH_MARKER_INVALID",
                REGISTRY,
                "adoption marker before generation 6",
            )
    head_generation, _ = _ancestry_declaration(root, head)
    if boundary is not None and head_generation != "6.0.0":
        raise ContractSelectionError(
            "AUTH_MARKER_INVALID", REGISTRY, "generation regressed after adoption"
        )
    if cache is not None:
        cache[key] = boundary
    return boundary


def _package(path: Path) -> Path:
    if path.name in {"spec.md", "plan.md"}:
        return path.parent
    if path.parent.name == "tasks":
        return path.parent.parent
    return path


def _safe_package(root: Path, path: Path, revision: str | None = None) -> Path:
    candidate = _package(path if path.is_absolute() else root / path)
    try:
        relative = candidate.relative_to(root)
    except ValueError as error:
        raise ContractSelectionError(
            "AUTH_PATH_INVALID", str(path), "path outside root"
        ) from error
    if any(part in {"", ".", ".."} for part in relative.parts):
        raise ContractSelectionError(
            "AUTH_PATH_INVALID", str(path), "unsafe path segments"
        )
    cursor = root
    for part in relative.parts:
        cursor /= part
        if revision is None and cursor.is_symlink():
            raise ContractSelectionError(
                "AUTH_PATH_INVALID", str(path), "symlink package source"
            )
    return candidate


def _identity(
    root: Path, package: Path, revision: str | None, *, required: bool = False
) -> str | None:
    spec_path = package / "spec.md"
    relative = spec_path.relative_to(root).as_posix()
    source = (
        _regular_revision_text(root, revision, relative)
        if revision is not None
        else spec_path.read_text(encoding="utf-8")
        if spec_path.is_file() and not spec_path.is_symlink()
        else None
    )
    if source is None:
        if required:
            raise ContractSelectionError(
                "AUTH_HISTORY_UNAVAILABLE", relative, "Spec unavailable"
            )
        return None
    parsed, errors = parse_frontmatter(source, path=relative)
    if (
        parsed is None
        or errors
        or parsed.fields.get("type") is None
        or parsed.fields["type"].value != "sdlc/spec"
    ):
        return None
    return (
        parsed.fields.get("artifact_id").value
        if parsed.fields.get("artifact_id")
        else None
    )


def _issued_before(root: Path, package: Path, parent: str, identity: str) -> bool:
    if _git(root, "cat-file", "-e", f"{parent}^{{tree}}") is None:
        raise ContractSelectionError(
            "AUTH_HISTORY_UNAVAILABLE", REGISTRY, "cutover tree unavailable"
        )
    return _issued_before_at_tree(root, package, parent, identity)


def _issued_before_at_tree(
    root: Path, package: Path, parent: str, identity: str
) -> bool:
    """Match issued identity and its direct Plan/Task chain in the cutover parent."""
    relative = package.relative_to(root).as_posix()
    listing = _git(
        root,
        "ls-tree",
        "-r",
        "--name-only",
        parent,
        "--",
        "docs/03.specs",
        "docs/98.archive",
    )
    if listing is None:
        raise ContractSelectionError(
            "AUTH_HISTORY_UNAVAILABLE", relative, "cutover tree unavailable"
        )
    direct = (package / "spec.md").relative_to(root).as_posix()
    members = listing.splitlines()
    candidates = sorted(members, key=lambda member: member != direct)
    for candidate in candidates:
        if not candidate.endswith("/spec.md"):
            continue
        old_package = root / candidate.removesuffix("/spec.md")
        if _identity(root, old_package, parent, required=True) != identity:
            continue
        plan = _regular_revision_text(
            root, parent, (old_package / "plan.md").relative_to(root).as_posix()
        )
        parsed, errors = parse_frontmatter(plan, path=candidate) if plan else (None, ())
        if parsed is None or errors or parsed.fields.get("parent_ids") is None:
            raise ContractSelectionError(
                "AUTH_PARENT_CHAIN_INVALID", candidate, "historical Plan unavailable"
            )
        try:
            parents = json.loads(parsed.fields["parent_ids"].value)
        except ValueError as error:
            raise ContractSelectionError(
                "AUTH_PARENT_CHAIN_INVALID", candidate, "historical Plan parent invalid"
            ) from error
        if parents != [identity]:
            raise ContractSelectionError(
                "AUTH_PARENT_CHAIN_INVALID",
                candidate,
                "historical Plan parent mismatch",
            )
        plan_id = f"{identity}-PLAN-0001"
        if (
            parsed.fields.get("type") is None
            or parsed.fields["type"].value != "sdlc/plan"
            or parsed.fields.get("artifact_id") is None
            or parsed.fields["artifact_id"].value != plan_id
        ):
            raise ContractSelectionError(
                "AUTH_PARENT_CHAIN_INVALID",
                candidate,
                "historical Plan identity mismatch",
            )
        task_prefix = (old_package / "tasks").relative_to(root).as_posix() + "/"
        for task_relative in listing.splitlines():
            if not task_relative.startswith(task_prefix) or not task_relative.endswith(
                ".md"
            ):
                continue
            task_text = _regular_revision_text(root, parent, task_relative)
            task_doc, task_errors = (
                parse_frontmatter(task_text, path=task_relative)
                if task_text
                else (None, ())
            )
            match = re.fullmatch(r"tsk-([0-9]{4})-[^/]+\.md", Path(task_relative).name)
            if task_doc is None or task_errors or match is None:
                raise ContractSelectionError(
                    "AUTH_PARENT_CHAIN_INVALID",
                    task_relative,
                    "historical Task unavailable",
                )
            task_fields = task_doc.fields
            try:
                task_parents = json.loads(task_fields["parent_ids"].value)
            except (KeyError, ValueError) as error:
                raise ContractSelectionError(
                    "AUTH_PARENT_CHAIN_INVALID",
                    task_relative,
                    "historical Task parent invalid",
                ) from error
            expected_id = f"{identity}-TSK-{match.group(1)}"
            if (
                task_parents != [plan_id]
                or task_fields.get("type") is None
                or task_fields["type"].value != "sdlc/task"
                or task_fields.get("artifact_id") is None
                or task_fields["artifact_id"].value != expected_id
            ):
                raise ContractSelectionError(
                    "AUTH_PARENT_CHAIN_INVALID",
                    task_relative,
                    "historical Task chain mismatch",
                )
        return True
    return False


def _retained_legacy_generation(
    root: Path, package: Path, head: str, revision: str | None, identity: str
) -> tuple[str, str] | None:
    try:
        from .legacy_archive_contract import retained_legacy_generation
    except ImportError:  # direct scripts/lib import mode
        from legacy_archive_contract import retained_legacy_generation
    return retained_legacy_generation(root, package, head, revision, identity)


def select_contract_generation(
    root: Path, path: Path, revision: str | None = None
) -> str:
    """Return exactly one supported contract generation for a package source."""
    root = root.resolve()
    package = _safe_package(root, path, revision)
    current = _registry(root, revision)
    generation = str(current["schema_version"])
    if generation != "6.0.0":
        if revision is None:
            head = _registry(root, "HEAD")
            if head["schema_version"] == "6.0.0":
                raise ContractSelectionError(
                    "AUTH_MARKER_INVALID", REGISTRY, "maintained Registry lost adoption"
                )
            if generation == "4.0.0":
                identity = _identity(root, package, None)
                if identity and _identity(root, package, "HEAD") == identity:
                    return "4.0.0"
        return generation
    marker = current.get("lifecycle_controls", {}).get("spec_plan_authority_adoption")
    if marker != ADOPTION:
        if revision is None and marker is None and _fresh_output_without_marker(root):
            return "6.0.0"
        raise ContractSelectionError(
            "AUTH_MARKER_INVALID", REGISTRY, "generation-6 marker invalid"
        )
    head = revision or "HEAD"
    head_registry = _registry(root, head)
    if revision is None and head_registry["schema_version"] == "4.0.0":
        # The uncommitted candidate still needs complete, monotone ancestry.
        if _adoption_parent(root, head) is not None:
            raise ContractSelectionError(
                "AUTH_MARKER_INVALID", REGISTRY, "generation regressed after adoption"
            )
        parent = (_git(root, "rev-parse", "HEAD") or "").strip()
    else:
        parent = _adoption_parent(root, head)
    if parent is None:
        raise ContractSelectionError(
            "AUTH_CUTOVER_UNAVAILABLE", REGISTRY, "generation-6 boundary unavailable"
        )
    identity = _identity(root, package, revision)
    if identity is None:
        raise ContractSelectionError(
            "AUTH_PARENT_CHAIN_INVALID", package.as_posix(), "Spec identity unavailable"
        )
    retained_generation = _retained_legacy_generation(
        root, package, head, revision, identity
    )
    if retained_generation is not None:
        return retained_generation[0]
    return "4.0.0" if _issued_before(root, package, parent, identity) else "6.0.0"


def selected_package_registry(root: Path, path: Path, revision: str | None = None):
    """Return the exact parsed Registry reader selected for this package."""
    generation = select_contract_generation(root, path, revision)
    current = _registry(root, revision)
    source_revision = revision
    if generation != current["schema_version"]:
        if generation in {"2.0.0", "3.0.0"}:
            package = _safe_package(root.resolve(), path, revision)
            identity = _identity(root.resolve(), package, revision)
            if identity is None:
                raise ContractSelectionError(
                    "AUTH_PARENT_CHAIN_INVALID", str(path), "Spec identity unavailable"
                )
            retained = _retained_legacy_generation(
                root.resolve(), package, revision or "HEAD", revision, identity
            )
            if retained is None or retained[0] != generation:
                raise ContractSelectionError(
                    "AUTH_REGISTRY_UNAVAILABLE",
                    REGISTRY,
                    "retained Registry unavailable",
                )
            source_revision = retained[1]
        else:
            head_registry = _registry(root, revision or "HEAD")
            if revision is None and head_registry["schema_version"] == "4.0.0":
                if _adoption_parent(root, "HEAD") is not None:
                    raise ContractSelectionError(
                        "AUTH_MARKER_INVALID",
                        REGISTRY,
                        "generation regressed after adoption",
                    )
                source_revision = "HEAD"
            else:
                source_revision = _adoption_parent(root, revision or "HEAD")
    source = (
        _regular_revision_text(root, source_revision, REGISTRY)
        if source_revision
        else (root / REGISTRY).read_text(encoding="utf-8")
    )
    if source is None:
        raise ContractSelectionError(
            "AUTH_REGISTRY_UNAVAILABLE", REGISTRY, "selected Registry unavailable"
        )
    selected, diagnostics = _selected_registry_source(source)
    if selected is None or diagnostics or selected.schema_version != generation:
        raise ContractSelectionError(
            "AUTH_REGISTRY_INVALID", REGISTRY, "selected Registry could not be parsed"
        )
    return selected


@lru_cache(maxsize=16)
def _selected_registry_source(source: str):
    try:
        from .registry_parsing import _parse_registry_text
    except ImportError:
        from registry_parsing import _parse_registry_text
    return _parse_registry_text(source, source_path=REGISTRY, historical=True)


def _source(root: Path, path: Path, revision: str | None) -> str | None:
    if revision is not None:
        return _regular_revision_text(root, revision, path.relative_to(root).as_posix())
    return (
        path.read_text(encoding="utf-8")
        if path.is_file() and not path.is_symlink()
        else None
    )


def _legacy_archive_tasks(
    root: Path, package: Path, revision: str | None, identity: str
) -> tuple[list[Path], tuple[str, ...]]:
    try:
        from .legacy_archive_contract import legacy_archive_tasks
    except ImportError:  # direct scripts/lib import mode
        from legacy_archive_contract import legacy_archive_tasks
    return legacy_archive_tasks(root, package, revision, identity)


def package_execution_view(
    root: Path, package: Path, revision: str | None = None
) -> PackageExecutionView:
    """Project authority and Task evidence without writing parent status."""
    root = root.resolve()
    diagnostics: list[str] = []
    try:
        package = _safe_package(root, package, revision)
        generation = select_contract_generation(root, package, revision)
        registry = selected_package_registry(root, package, revision)
    except (ContractSelectionError, OSError) as error:
        return PackageExecutionView(None, (None, None), (), None, False, (str(error),))
    statuses: list[str | None] = []
    for name, profile_id in (("spec.md", "sdlc:spec"), ("plan.md", "sdlc:plan")):
        source = _source(root, package / name, revision)
        parsed, errors = parse_frontmatter(source, path=name) if source else (None, ())
        status = (
            parsed.fields.get("status").value
            if parsed and not errors and parsed.fields.get("status")
            else None
        )
        statuses.append(status)
        profile = next(
            (item for item in registry.profiles if item.id == profile_id), None
        )
        if status is None:
            diagnostics.append(f"{name} authority unavailable")
        elif profile is None or status not in profile.allowed_statuses:
            diagnostics.append(f"{name} authority status invalid")
        if parsed and not errors:
            expected_id = f"SPEC-{package.name[:4]}"
            fields = parsed.fields
            if name == "plan.md":
                expected_id += "-PLAN-0001"
            if name == "plan.md" and generation in {"2.0.0", "3.0.0"}:
                parents = [fields["spec_id"].value] if fields.get("spec_id") else None
            else:
                try:
                    parents = (
                        json.loads(fields["parent_ids"].value)
                        if name == "plan.md"
                        else []
                    )
                except (KeyError, ValueError):
                    parents = None
            if (
                fields.get("type") is None
                or fields["type"].value != profile_id.replace(":", "/")
                or fields.get("artifact_id") is None
                or fields["artifact_id"].value != expected_id
                or parents
                != ([f"SPEC-{package.name[:4]}"] if name == "plan.md" else [])
            ):
                diagnostics.append(f"{name} authority identity invalid")
    if generation in {"2.0.0", "3.0.0"} and package.relative_to(
        root
    ).as_posix().startswith("docs/98.archive/"):
        paths, structure = _legacy_archive_tasks(
            root, package, revision, f"SPEC-{package.name[:4]}"
        )
    else:
        paths, structure = _package_structure(root, package, revision)
    if structure != ("package has no issued Tasks",):
        diagnostics.extend(structure)
    tasks = []
    for path in paths:
        source = _source(root, path, revision)
        task = (
            effective_task(
                source, generation=generation, root=root, path=path, revision=revision
            )
            if source
            else None
        )
        if task is None or not task.valid:
            diagnostics.extend(task.issues if task else (f"{path.name} unavailable",))
        # Unfinished acceptance is a valid incomplete query. Structural
        # invalidity alone makes the view unavailable.
        tasks.append(task)
    states = [task.state for task in tasks if task is not None]
    if (
        any(status is None for status in statuses)
        or diagnostics
        or (structure and structure != ("package has no issued Tasks",))
    ):
        state = None
    elif not paths:
        state = "not-started"
    elif any(task is None or not task.valid for task in tasks):
        state = None
    elif any(value == "blocked" for value in states):
        state = "blocked"
    elif any(value == "in-progress" for value in states):
        state = "in-progress"
    elif all(value == "cancelled" for value in states):
        state = "cancelled"
    elif all(value in {"completed", "cancelled"} for value in states):
        state = "completed"
    elif any(value == "completed" for value in states):
        state = "in-progress"
    else:
        if generation == "6.0.0":
            try:
                from .task_history import retained_execution_start
            except ImportError:
                from task_history import retained_execution_start
            starts = [retained_execution_start(root, path, revision) for path in paths]
            if any(value is None for value in starts):
                diagnostics.append("retained Task execution history unavailable")
                state = None
            else:
                state = "in-progress" if any(starts) else "not-started"
        else:
            state = "not-started"
    if (
        generation == "6.0.0"
        and states
        and any(value in {"in-progress", "completed"} for value in states)
        and statuses != ["approved", "approved"]
    ):
        diagnostics.append("approved Spec and Plan required for Task execution")
        state = None
    complete = False
    if (
        state == "completed"
        and paths
        and any(value == "completed" for value in states)
        and not diagnostics
        and generation in {"4.0.0", "6.0.0"}
    ):
        try:
            from .task_effective import effective_package
        except ImportError:  # direct scripts/lib import mode
            from task_effective import effective_package
        if revision is None:
            try:
                from scripts.validation import spec_evidence
            except ImportError:  # scripts run directly from repository root
                import spec_evidence
            promotion_valid = not spec_evidence.promotion_findings(
                package / "plan.md",
                spec_evidence.stage12_declared_identifiers(root=root),
                root=root,
            )
        else:
            try:
                from .archive_envelopes import revision_promotion_valid
            except ImportError:
                from archive_envelopes import revision_promotion_valid
            promotion_valid = revision_promotion_valid(
                root, revision, (package / "plan.md").relative_to(root).as_posix()
            )
        complete, completion_issues = effective_package(
            root,
            package,
            revision=revision,
            promotion_valid=promotion_valid,
            generation=generation,
        )
        diagnostics.extend(completion_issues)
        if completion_issues:
            state = None
    return PackageExecutionView(
        generation, tuple(statuses), tuple(paths), state, complete, tuple(diagnostics)
    )
