"""Conservative, read-only impact selection for the opt-in changed profile."""

from __future__ import annotations

import fnmatch
import os
import re
import stat
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import profiles

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from document_path_binding import _posix_glob_match  # noqa: E402
from frontmatter_parsing import parse_frontmatter  # noqa: E402
from index_snapshot import (  # noqa: E402
    ImpactError,
    _clone_index,
    _git,
    _raw_index_checkout,
    _refs,
)
from registry_loading import resolve_profile  # noqa: E402
from registry_parsing import load_registry_structure  # noqa: E402
from stack_discovery import (  # noqa: E402
    active_application_manifests,
    active_stack_manifests,
    is_dockerfile,
)
from task_proof import _origin_github_repository  # noqa: E402

DOCUMENT_MEMBERS = (
    "document-contract-all",
    "cross-links",
    "lifecycle-corpus",
    "lifecycle-transitions",
)
# Commit and PR validation answer corpus and static-contract questions. The
# implementation regression suite belongs to authoring acceptance.
# Keep the set derived from the canonical full profile, so a new static leaf
# cannot silently escape the conservative route.
DEFERRED_MEMBERS = frozenset(
    {
        "contract-tests",
        "archive-contract-tests",
        "document-lifecycle-tests",
        "secret-scan",
        "dependency-audit",
    }
)
STAGES = frozenset({"author", "commit", "pr"})


@dataclass(frozen=True)
class ToolRequirement:
    name: str
    kind: str
    version: str | None = None


@dataclass(frozen=True)
class ImpactPlan:
    base: str
    resolved_base: str | None
    input: str
    changed_paths: tuple[str, ...]
    members: tuple[str, ...]
    reasons: tuple[str, ...]
    fallback: bool
    fallback_profile: str | None
    required_tools: tuple[ToolRequirement, ...]
    stage: str = "author"
    ordinary_document_only: bool = False
    candidate: str | None = None
    application_required: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "base": self.base,
            "resolved_base": self.resolved_base,
            "input": self.input,
            "changed_paths": list(self.changed_paths),
            "members": list(self.members),
            "reasons": list(self.reasons),
            "fallback": self.fallback,
            "fallback_profile": self.fallback_profile,
            "required_tools": [
                {
                    "name": tool.name,
                    "class": tool.kind,
                    **({"version": tool.version} if tool.version is not None else {}),
                }
                for tool in self.required_tools
            ],
            "stage": self.stage,
            "ordinary_document_only": self.ordinary_document_only,
            "candidate": self.candidate,
            "application_required": self.application_required,
        }


def index_candidate(root: Path) -> str:
    """Return a complete stage-zero tree identity without changing the index."""
    entries = _git(root, "ls-files", "--stage", "-z")
    if entries is None:
        raise ImpactError("Git index inventory unavailable")
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        try:
            metadata, path = entry.split(b"\t", 1)
            mode, oid, stage = metadata.split(b" ")
        except ValueError as exc:
            raise ImpactError("Git index entry malformed") from exc
        if stage != b"0" or mode not in {b"100644", b"100755"} or not path:
            raise ImpactError("Git index contains an unmerged or unsafe entry")
        if b"\n" in path or b"\r" in path:
            raise ImpactError("Git index contains an unsupported path")
    with tempfile.TemporaryDirectory(prefix="p05-index-identity-") as temporary:
        tree = _clone_index(root, Path(temporary) / "candidate")
        return tree


def verify_prepared_index(root: Path, candidate: str) -> None:
    """Read-only proof that materialized bytes still equal the selected tree."""
    if _git(root, "diff", "--cached", "--exit-code", candidate, "--") != b"":
        raise ImpactError("prepared index tree differs from selected candidate")
    _raw_index_checkout(root, verify_only=True)
    if _git(root, "ls-files", "--others", "--exclude-standard", "-z") != b"":
        raise ImpactError("prepared candidate has unexpected untracked files")


@contextmanager
def prepared_index(root: Path):
    """Share one exact staged candidate within an invocation."""
    raw_path = _git(root, "rev-parse", "--path-format=absolute", "--git-path", "index")
    if raw_path is None:
        raise ImpactError("Git index path unavailable")
    source_index = Path(os.fsdecode(raw_path.strip()))
    try:
        before_index = source_index.read_bytes()
    except OSError as exc:
        raise ImpactError("Git index bytes unavailable") from exc
    before_refs = _refs(root)
    before_repository = _origin_github_repository(root)
    with tempfile.TemporaryDirectory(prefix="p05-index-") as temporary:
        snapshot = Path(temporary) / "candidate"
        candidate = _clone_index(root, snapshot)
        _raw_index_checkout(snapshot)
        try:
            yield candidate, snapshot
        finally:
            try:
                if (
                    source_index.read_bytes() != before_index
                    or _refs(root) != before_refs
                    or _origin_github_repository(root) != before_repository
                ):
                    raise ImpactError(
                        "source index, refs, or origin identity changed during candidate validation"
                    )
            except OSError as exc:
                raise ImpactError(
                    "source index unavailable after candidate validation"
                ) from exc


@contextmanager
def index_snapshot(root: Path, candidate: str):
    """Expose exact staged bytes for independent standalone callers."""
    with prepared_index(root) as (actual, snapshot):
        if actual != candidate:
            raise ImpactError("Git index changed after candidate selection")
        yield snapshot


def _paths_from_diff(data: bytes) -> tuple[set[str], set[str]]:
    """Decode NUL statuses and identify paths removed from the worktree."""
    fields = data.split(b"\0")
    if fields[-1:] == [b""]:
        fields.pop()
    paths: set[str] = set()
    deletions: set[str] = set()
    index = 0
    while index < len(fields):
        status = fields[index]
        index += 1
        if re.fullmatch(rb"[RC][0-9]{1,3}", status):
            count = 2
        elif re.fullmatch(rb"(?:A|D|M[0-9]{0,3}|T)", status):
            count = 1
        else:
            raise ImpactError("Git returned an unsupported change status")
        if index + count > len(fields) or any(
            not name or name.startswith(b"/") or b"\n" in name
            for name in fields[index : index + count]
        ):
            raise ImpactError("Git returned malformed changed-path data")
        names = tuple(os.fsdecode(encoded) for encoded in fields[index : index + count])
        paths.update(names)
        if status == b"D" or status.startswith(b"R"):
            deletions.add(names[0])
        index += count
    return paths, deletions


def _tools(
    members: tuple[str, ...], *, mode: str, root: Path, paths: set[str] | None = None
) -> tuple[ToolRequirement, ...]:
    paths = set() if paths is None else paths
    declarations = {
        (binary, "required")
        for member in members
        if mode != "derived" or not profiles.LEAVES[member].template_only
        for binary in profiles.LEAVES[member].required_binaries
    } | {
        (binary, "required")
        for member in members
        if mode != "derived" or not profiles.LEAVES[member].template_only
        for binary in profiles.LEAVES[member].optional_binaries
    }
    tools = [ToolRequirement(name, category) for name, category in sorted(declarations)]
    if mode == "template" and "contract-tests" in members:
        tools.append(
            ToolRequirement("jsonschema", "required", profiles.JSONSCHEMA_VERSION)
        )
    if any(member in profiles.PYYAML_MEMBERS for member in members):
        tools.append(ToolRequirement("PyYAML", "required", profiles.PYYAML_VERSION))
    if "prettier-format-check" in members:
        tools = [tool for tool in tools if tool.name != "prettier"]
        tools.append(
            ToolRequirement(
                "prettier",
                "required",
                profiles.validation_prettier.pinned_version(root),
            )
        )
    if "final-index-style" in members:
        config = {
            ".pre-commit-config.yaml",
            ".ruff.toml",
            ".prettierrc.json",
            ".prettierignore",
            ".editorconfig",
            ".gitattributes",
        }
        inventory = _git(root, "ls-files", "-z") if paths & config else None
        if paths & config and inventory is None:
            raise ImpactError("staged formatter corpus unavailable")
        all_paths = (
            {os.fsdecode(raw) for raw in inventory.split(b"\0") if raw}
            if inventory is not None
            else paths
        )
        python_scope = (
            all_paths
            if paths & {".pre-commit-config.yaml", ".ruff.toml", ".editorconfig"}
            else paths
        )
        prettier_scope = (
            all_paths
            if paths
            & {
                ".pre-commit-config.yaml",
                ".prettierrc.json",
                ".prettierignore",
                ".editorconfig",
            }
            else paths
        )
        if any(
            path.endswith(".py") and not path.startswith("docs/98.archive/")
            for path in python_scope
        ):
            version = profiles._pinned_ruff_version(root)
            if version is None:
                raise ImpactError("staged Ruff pin unavailable")
            tools.append(ToolRequirement("ruff", "required", version))
        if any(
            not path.startswith("docs/98.archive/")
            and any(
                fnmatch.fnmatch(path, pattern)
                for pattern in profiles.validation_prettier.FORMATTABLE_PATTERNS
            )
            for path in prettier_scope
        ):
            version = profiles.validation_prettier.pinned_version(root)
            if version is None:
                raise ImpactError("staged Prettier pin unavailable")
            tools.append(ToolRequirement("prettier", "required", version))
    manifests = active_stack_manifests(root)
    names = {path.name for path in manifests}
    if "container-validation" in members and (
        any(is_dockerfile(path) for path in manifests)
        or bool(os.environ.get("CONTAINER_IMAGES", "").split())
    ):
        tools.append(ToolRequirement("trivy", "required"))
    if "dependency-audit" in members:
        if names & {"requirements.txt", "pyproject.toml"}:
            tools.append(ToolRequirement("pip-audit", "required", "2.9.0"))
        if "package.json" in names:
            if "package-lock.json" in names:
                tools.append(ToolRequirement("npm", "required"))
            if names & {"pnpm-lock.yaml", "yarn.lock"}:
                tools.append(ToolRequirement("corepack", "required", "0.34.6"))
    return tuple(tools)


def _plan(
    base: str,
    resolved_base: str | None,
    paths: set[str],
    members: tuple[str, ...],
    reasons: tuple[str, ...],
    fallback_profile: str | None,
    mode: str,
    stage: str,
    ordinary_document_only: bool = False,
    candidate: str | None = None,
    application_required: bool = False,
    content_root: Path = profiles.ROOT,
) -> ImpactPlan:
    if stage == "commit":
        # The staged candidate has one format/style owner. The final-index
        # leaf checks the exact affected blobs and staged formatter config.
        replaced = {"code-style", "python-format-check", "prettier-format-check"}
        members = tuple(member for member in members if member not in replaced)
        members = tuple(dict.fromkeys((*members, "final-index-style")))
    return ImpactPlan(
        base=base,
        resolved_base=resolved_base,
        input="index" if stage == "commit" else "worktree",
        changed_paths=tuple(sorted(paths)),
        members=members,
        reasons=reasons,
        fallback=fallback_profile is not None,
        fallback_profile=fallback_profile,
        required_tools=_tools(members, mode=mode, root=content_root, paths=paths),
        stage=stage,
        ordinary_document_only=ordinary_document_only,
        candidate=candidate,
        application_required=application_required,
    )


def _fallback_members(profile: str, stage: str) -> tuple[str, ...]:
    """Return complete stage-owned leaves for uncertain or global impact."""
    members = profiles.PROFILES[profile]
    if stage == "author":
        return tuple(dict.fromkeys((*members, *profiles.PROFILES["regression"])))
    return tuple(member for member in members if member not in DEFERRED_MEMBERS)


def _ordinary_document(
    path: str, registry: object, *, root: Path, allow_missing: bool
) -> bool:
    if not path.endswith((".md", ".mdx")):
        return False
    if path.startswith((".agents/", "docs/99.templates/", "docs/98.archive/")):
        return False
    matches = [
        profile
        for profile in registry.profiles
        if any(_posix_glob_match(target, path) for target in profile.targets)
    ]
    if len(matches) != 1 or matches[0].exception_class == "native-format":
        return False
    candidate = root / path
    current = root
    for segment in Path(path).parts:
        current /= segment
        if current.is_symlink():
            return False
    try:
        metadata = candidate.lstat()
    except FileNotFoundError:
        return allow_missing
    except OSError:
        return False
    if not stat.S_ISREG(metadata.st_mode):
        return False
    try:
        text = candidate.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return False
    parsed, diagnostics = parse_frontmatter(text, path=path)
    if parsed is None or diagnostics:
        return False
    profile, diagnostics = resolve_profile(registry, path=path, fields=parsed.fields)
    return profile is not None and not diagnostics and profile.id == matches[0].id


def select_impact(
    base: str,
    *,
    root: Path = profiles.ROOT,
    stage: str = "author",
    prepared: tuple[str, Path] | None = None,
) -> ImpactPlan:
    """Select exact leaves from commit-to-worktree changes, failing closed."""
    if not base or base.startswith("-") or any(ord(char) < 32 for char in base):
        raise ImpactError("--base requires a commit revision")
    if stage not in STAGES:
        raise ImpactError("--stage must be author, commit, or pr")
    candidate = prepared[0] if stage == "commit" and prepared is not None else None
    if stage == "pr":
        head = _git(root, "rev-parse", "--verify", "HEAD^{commit}")
        if head is None or re.fullmatch(rb"[0-9a-f]{40,64}\n", head) is None:
            raise ImpactError("PR candidate commit unavailable")
        candidate = head.decode("ascii").strip()
    if stage == "commit":
        if prepared is not None:
            return _select_impact(
                base,
                root=root,
                content_root=prepared[1],
                stage=stage,
                candidate=candidate,
            )
        with prepared_index(root) as (candidate, snapshot):
            return _select_impact(
                base, root=root, content_root=snapshot, stage=stage, candidate=candidate
            )
    return _select_impact(
        base, root=root, content_root=root, stage=stage, candidate=candidate
    )


def _select_impact(
    base: str, *, root: Path, content_root: Path, stage: str, candidate: str | None
) -> ImpactPlan:
    try:
        mode = profiles.load_identity(content_root).workspace_mode
    except (OSError, ValueError, TypeError) as exc:
        raise ImpactError("workspace identity is unavailable") from exc
    branch_bytes = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    if branch_bytes is None or not branch_bytes.strip():
        # Actions checks out PR heads detached. Its event/base pair identifies
        # the governed target; accepting only those two values prevents a
        # local detached checkout from claiming a cheaper branch profile.
        target = os.environ.get("GITHUB_BASE_REF", "")
        if (
            stage != "pr"
            or os.environ.get("GITHUB_EVENT_NAME") != "pull_request"
            or target not in {"dev", "main"}
        ):
            raise ImpactError("current branch is unavailable")
        branch = target
    else:
        branch = os.fsdecode(branch_bytes.strip())
    fallback_profile = "release" if mode == "template" and branch == "main" else "full"
    # A missing Git executable or repository cannot establish an empty diff.
    head = _git(root, "rev-parse", "--is-inside-work-tree")
    if head != b"true\n":
        raise ImpactError("Git worktree inventory unavailable")
    resolved = _git(
        root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}"
    )
    if resolved is None or not resolved.strip():
        raise ImpactError("--base must resolve to an existing commit")
    resolved_base = os.fsdecode(resolved.strip())
    if stage == "commit":
        changed = _git(
            root, "diff", "--cached", "--name-status", "-z", "-M", resolved_base, "--"
        )
        untracked = b""
    else:
        changed = _git(root, "diff", "--name-status", "-z", "-M", resolved_base, "--")
        untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    if changed is None or untracked is None:
        raise ImpactError("Git changed-path inventory unavailable")
    try:
        paths, deletions = _paths_from_diff(changed)
    except ImpactError as exc:
        raise ImpactError("Git changed-path inventory malformed") from exc
    paths.update(os.fsdecode(value) for value in untracked.split(b"\0") if value)
    if paths:
        current_registry, registry_diagnostics = load_registry_structure(
            content_root / "docs/99.templates/registry.json"
        )
        if (
            current_registry is not None
            and not registry_diagnostics
            and all(
                _ordinary_document(
                    path,
                    current_registry,
                    root=content_root,
                    allow_missing=path in deletions,
                )
                for path in paths
            )
        ):
            content_members = (
                (*DOCUMENT_MEMBERS, "code-style")
                if stage == "author"
                else (*DOCUMENT_MEMBERS, "code-style", "tracked-markdown-lint")
                if stage == "pr"
                else DOCUMENT_MEMBERS
            )
            return _plan(
                base,
                resolved_base,
                paths,
                content_members,
                (
                    f"{stage} stage: every changed path uniquely resolves to a "
                    "current ordinary Markdown profile",
                ),
                None,
                mode,
                stage,
                ordinary_document_only=True,
                candidate=candidate,
                content_root=content_root,
            )
    if mode == "derived":
        return _plan(
            base,
            resolved_base,
            paths,
            _fallback_members("full", stage),
            (f"{stage} stage: derived workspace requires conservative validation",),
            "full",
            mode,
            stage,
            candidate=candidate,
            application_required=_active_application(content_root),
            content_root=content_root,
        )
    if mode == "template" and branch == "main":
        return _plan(
            base,
            resolved_base,
            paths,
            _fallback_members("release", stage),
            (f"{stage} stage: template main branch requires release scope",),
            "release",
            mode,
            stage,
            candidate=candidate,
            application_required=_active_application(content_root),
            content_root=content_root,
        )
    registry, diagnostics = load_registry_structure(
        content_root / "docs/99.templates/registry.json"
    )
    if registry is None or diagnostics:
        return _plan(
            base,
            resolved_base,
            paths,
            _fallback_members(fallback_profile, stage),
            (f"{stage} stage: current document Registry unavailable",),
            fallback_profile,
            mode,
            stage,
            candidate=candidate,
            application_required=_active_application(content_root),
            content_root=content_root,
        )
    unknown = tuple(
        sorted(
            path
            for path in paths
            if not _ordinary_document(
                path, registry, root=content_root, allow_missing=path in deletions
            )
        )
    )
    if unknown:
        return _plan(
            base,
            resolved_base,
            paths,
            _fallback_members(fallback_profile, stage),
            (
                f"{stage} stage: non-document or global-impact path: "
                + ", ".join(repr(path) for path in unknown),
            ),
            fallback_profile,
            mode,
            stage,
            candidate=candidate,
            application_required=_active_application(content_root),
            content_root=content_root,
        )
    members = (
        (*DOCUMENT_MEMBERS, "code-style")
        if paths and stage == "author"
        else (*DOCUMENT_MEMBERS, "code-style", "tracked-markdown-lint")
        if paths and stage == "pr"
        else DOCUMENT_MEMBERS
        if paths
        else ()
    )
    reasons = (
        (
            f"{stage} stage: all changed paths uniquely resolve to current ordinary Markdown profiles",
        )
        if paths
        else (f"{stage} stage: no changed paths",)
    )
    return _plan(
        base,
        resolved_base,
        paths,
        members,
        reasons,
        None,
        mode,
        stage,
        candidate=candidate,
        content_root=content_root,
    )


def _active_application(root: Path) -> bool:
    """Use the active stack manifest contract, excluding template examples."""
    return bool(active_application_manifests(root))
