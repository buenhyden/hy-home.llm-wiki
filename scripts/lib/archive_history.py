"""Compare frozen Archive bodies against the retained snapshots Git holds."""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
import tempfile

try:
    from .archive_invocation import ArchiveInvocationContext, archive_invocation_context
    from .archive_invocation import resolved_archive_context, revision_regular_text
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from archive_invocation import ArchiveInvocationContext, archive_invocation_context
    from archive_invocation import resolved_archive_context, revision_regular_text

_resolved_archive_context = resolved_archive_context


def revision_regular_members(
    root: Path, revision: str, prefix: str
) -> list[str] | None:
    """List only safe regular descendants under a revision's source prefix."""

    listing = subprocess.run(
        ["git", "ls-tree", "-r", "-z", "--full-tree", revision, "--", prefix],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if listing.returncode:
        return None
    members = []
    for row in filter(None, listing.stdout.split(b"\0")):
        try:
            metadata, path = row.split(b"\t", 1)
            mode, kind, _object = metadata.split(b" ", 2)
            relative = path.decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None
        if (
            mode not in {b"100644", b"100755"}
            or kind != b"blob"
            or not relative.startswith(prefix.rstrip("/") + "/")
        ):
            return None
        members.append(relative)
    return members


def revision_promotion_valid(root: Path, revision: str, plan_relative: str) -> bool:
    """Run the existing Promotion validator on exact historical source blobs."""

    try:
        from scripts.validation import spec_evidence
    except ImportError:  # direct CLI import mode
        import spec_evidence
    plan = revision_regular_text(root, revision, plan_relative)
    if plan is None:
        return False
    with tempfile.TemporaryDirectory(prefix="archive-promotion-") as directory:
        projection = Path(directory)
        names = {plan_relative}
        for stage in ("docs/01.requirements", "docs/02.architecture"):
            members = revision_regular_members(root, revision, stage)
            if members is None:
                return False
            names.update(member for member in members if member.endswith(".md"))
        for row in spec_evidence.promotion_rows(plan):
            if len(row) < 2 or row[0].casefold() == spec_evidence.PROMOTION_NONE:
                continue
            target = spec_evidence.BACKTICKED_PATH.search(row[1])
            if target is None:
                return False
            names.add(target.group(1))
        for relative in names:
            path = PurePosixPath(relative)
            if path.is_absolute() or ".." in path.parts:
                return False
            source = revision_regular_text(root, revision, relative)
            if source is None:
                return False
            target = projection / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf-8")
        return not spec_evidence.promotion_findings(
            projection / plan_relative,
            spec_evidence.stage12_declared_identifiers(root=projection),
            root=projection,
        )


try:
    from .document_contract_types import *
    from .document_path_binding import *
    from .document_path_binding import (
        _coalesced_archive_roots,
        _retained_root_profiles,
        _ls_tree_records,
    )
    from .registry_parsing import _parse_registry_text
    from .document_diagnostics import *
    from .identity_history import _REGISTRY_HISTORY_PATH, _git_read
    from .frontmatter_parsing import parse_frontmatter
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *
    from document_path_binding import *
    from document_path_binding import (
        _coalesced_archive_roots,
        _retained_root_profiles,
        _ls_tree_records,
    )
    from registry_parsing import _parse_registry_text
    from document_diagnostics import *
    from identity_history import _REGISTRY_HISTORY_PATH, _git_read
    from frontmatter_parsing import parse_frontmatter


def _frozen_archive_roots(
    registry: DocumentRegistry, paths: tuple[str, ...]
) -> tuple[str, ...]:
    """Resolve retained file and package boundaries from Registry ownership."""

    return _coalesced_archive_roots(set(_retained_root_profiles(registry, paths)))


def _archive_history_diagnostic(
    registry: DocumentRegistry,
    code: str,
    *,
    path: str,
    actual: object,
    message: str,
    expected: object = "the first committed snapshot at the retained Archive path",
) -> Diagnostic:
    return Diagnostic(
        code=code,
        path=path,
        profile=None,
        actual=actual,
        expected=expected,
        contract=registry.human_contract,
        template=None,
        fixable=False,
        message=message,
    )


def _archive_git_context(root: Path) -> tuple[Path, bool] | None:
    """Return the complete history root and whether validation owns that root."""

    inside = _git_read(root, "rev-parse", "--is-inside-work-tree")
    shallow = _git_read(root, "rev-parse", "--is-shallow-repository")
    head = _git_read(root, "rev-parse", "--verify", "HEAD")
    top_level = _git_read(root, "rev-parse", "--show-toplevel")
    if (
        inside is None
        or inside.stdout.strip() != "true"
        or shallow is None
        or shallow.stdout.strip() != "false"
        or head is None
        or top_level is None
        or not top_level.stdout.strip()
    ):
        return None
    history_root = Path(top_level.stdout.strip())
    try:
        owns_history_root = root.resolve() == history_root.resolve()
    except OSError:
        return None
    reachable = _git_read(
        history_root,
        "rev-list",
        "--objects",
        "--missing=print",
        "HEAD",
        "--",
        "docs/98.archive",
    )
    if reachable is None or any(
        line.startswith("?") for line in reachable.stdout.splitlines()
    ):
        return None
    return history_root, owns_history_root


def _archive_current_entries(
    root: Path, retained_root: str
) -> tuple[dict[str, Path], str | None]:
    """List members without following an unsafe retained-root path component."""

    candidate = root
    parts = PurePosixPath(retained_root).parts
    mode = 0
    for index, part in enumerate(parts):
        candidate = candidate / part
        try:
            mode = candidate.lstat().st_mode
        except FileNotFoundError:
            return {}, None
        except OSError:
            return {}, candidate.relative_to(root).as_posix()
        if stat.S_ISLNK(mode) or (index < len(parts) - 1 and not stat.S_ISDIR(mode)):
            return {}, candidate.relative_to(root).as_posix()
    if stat.S_ISREG(mode):
        return {retained_root: candidate}, None
    if not stat.S_ISDIR(mode):
        return {retained_root: candidate}, None

    entries: dict[str, Path] = {}
    for current, directories, files in os.walk(
        candidate, topdown=True, followlinks=False
    ):
        current_path = Path(current)
        retained_directories: list[str] = []
        for name in sorted(directories):
            path = current_path / name
            if path.is_symlink():
                entries[path.relative_to(root).as_posix()] = path
            else:
                retained_directories.append(name)
        directories[:] = retained_directories
        for name in sorted(files):
            path = current_path / name
            entries[path.relative_to(root).as_posix()] = path
    return entries, None


def _history_archive_paths(history_root: Path) -> tuple[str, ...] | None:
    """List every Stage 98 path first-parent history of HEAD ever added.

    A merge is read against its first parent, so a unit that entered through a
    merge is seen at that merge rather than lost with its side branch. Rename
    detection is off, so an addition paired with a deletion stays an addition.
    """

    log = _git_read(
        history_root,
        "log",
        "--first-parent",
        "--diff-merges=first-parent",
        "--diff-filter=A",
        "--no-renames",
        "--name-only",
        "-z",
        "--format=",
        "HEAD",
        "--",
        "docs/98.archive",
    )
    if log is None:
        return None
    return tuple(
        sorted({path.strip() for path in log.stdout.split("\0") if path.strip()})
    )


def _first_retained_commit(history_root: Path, retained_root: str) -> str | None:
    """Find the first reachable commit whose tree contains the retained root."""

    history = _git_read(
        history_root,
        "rev-list",
        "--reverse",
        "--full-history",
        "HEAD",
        "--",
        retained_root,
    )
    if history is None:
        return None
    for commit in history.stdout.split():
        entry = _git_read(history_root, "ls-tree", "-z", commit, "--", retained_root)
        if entry is None:
            return None
        if entry.stdout:
            return commit
    return ""


def _retained_tree_entries(
    history_root: Path, commit: str, retained_root: str
) -> dict[str, tuple[str, str, str]] | None:
    tree = _git_read(
        history_root,
        "ls-tree",
        "-r",
        "-z",
        "--full-tree",
        commit,
        "--",
        retained_root,
    )
    records = None if tree is None else _ls_tree_records(tree.stdout)
    if records is None:
        return None
    return {
        path: (mode, object_type, object_id)
        for mode, object_type, object_id, path in records
    }


def _retained_index_entries(
    history_root: Path, retained_root: str
) -> dict[str, tuple[str, str, str]] | None:
    """Read raw index modes and object IDs without checkout filters."""

    listing = _git_read(
        history_root, "ls-files", "--stage", "-z", "--full-name", "--", retained_root
    )
    if listing is None:
        return None
    entries: dict[str, tuple[str, str, str]] = {}
    for record in (
        listing.stdout.removesuffix("\0").split("\0") if listing.stdout else ()
    ):
        metadata, separator, path = record.partition("\t")
        parts = metadata.split()
        if separator != "\t" or len(parts) != 3:
            return None
        entries.setdefault(path, (parts[0], parts[1], parts[2]))
    return entries


def _current_archive_object(
    history_root: Path,
    path: Path,
    expected_mode: str,
    expected_type: str,
    expected_object: str | None = None,
) -> tuple[str, str] | None:
    try:
        current_mode = path.lstat().st_mode
    except OSError:
        return None
    if stat.S_ISLNK(current_mode):
        mode = "120000"
    elif stat.S_ISREG(current_mode):
        mode = "100755" if current_mode & 0o111 else "100644"
    else:
        return "unsupported", ""
    if mode != expected_mode or expected_type != "blob":
        return mode, ""
    try:
        relative = path.relative_to(history_root).as_posix()
    except ValueError:
        return None

    def read_attributes(cached: bool) -> dict[str, str] | None:
        arguments = ["check-attr", "-z"]
        if cached:
            arguments.append("--cached")
        attributes = _git_read(
            history_root,
            *arguments,
            "text",
            "eol",
            "filter",
            "working-tree-encoding",
            "ident",
            "--",
            relative,
        )
        if attributes is None:
            return None
        fields = attributes.stdout.split("\0")
        if fields and fields[-1] == "":
            fields.pop()
        if len(fields) != 15:
            return None
        return {fields[i + 1]: fields[i + 2] for i in range(0, len(fields), 3)}

    values = read_attributes(True)
    if values is None or read_attributes(False) != values:
        return None
    if (
        values.get("filter") not in {"unspecified", "unset"}
        or values.get("working-tree-encoding") not in {"unspecified", "unset"}
        or values.get("ident") not in {"unspecified", "unset"}
    ):
        return None
    if mode == "120000":
        try:
            object_id = subprocess.run(
                ["git", "hash-object", "--stdin"],
                cwd=history_root,
                input=os.readlink(path),
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            return None
        if object_id.returncode != 0 or not object_id.stdout.strip():
            return None
        return mode, object_id.stdout.strip()
    object_id = _git_read(history_root, "hash-object", "--no-filters", "--", str(path))
    if object_id is None or not object_id.stdout.strip():
        return None
    if (
        expected_object is not None
        and object_id.stdout.strip() != expected_object
        and values.get("eol") == "crlf"
    ):
        try:
            canonical = subprocess.run(
                ["git", "cat-file", "blob", expected_object],
                cwd=history_root,
                capture_output=True,
                check=False,
                timeout=30,
            )
            checkout = path.read_bytes()
        except (OSError, subprocess.TimeoutExpired):
            return None
        if (
            canonical.returncode == 0
            and b"\r\n" not in canonical.stdout
            and checkout == canonical.stdout.replace(b"\n", b"\r\n")
        ):
            return mode, expected_object
    return mode, object_id.stdout.strip()


def _committed_registry(
    registry: DocumentRegistry, history_root: Path
) -> DocumentRegistry | Diagnostic:
    """Parse the Registry HEAD holds, which owned the committed Archive paths."""

    text = _git_read(history_root, "show", f"HEAD:{_REGISTRY_HISTORY_PATH}")
    committed, diagnostics = (
        (None, ())
        if text is None
        else _parse_registry_text(
            text.stdout,
            source_path=f"HEAD:{_REGISTRY_HISTORY_PATH}",
            historical=True,
        )
    )
    if committed is not None and not diagnostics:
        return committed
    return _archive_history_diagnostic(
        registry,
        "DOC_FROZEN_HISTORY_UNAVAILABLE",
        path=_REGISTRY_HISTORY_PATH,
        actual="unavailable" if text is None else "invalid committed Registry",
        message=(
            "Committed Archive ownership could not be read."
            if text is None
            else "Committed Archive ownership could not be resolved."
        ),
    )


_COMMITTED_ROOTS: dict[tuple[str, str], tuple[DocumentRegistry, frozenset[str]]] = {}


def _committed_archive_roots(
    registry: DocumentRegistry, history_root: Path
) -> set[str] | Diagnostic:
    """Resolve retained roots in HEAD and every root first-parent history added.

    One validation run asks for these roots from several checks, so a result is
    reused for the same Registry object, history root, and HEAD commit.
    """

    head = _git_read(history_root, "rev-parse", "--verify", "HEAD")
    key = (str(history_root), head.stdout.strip() if head else "")
    cached = _COMMITTED_ROOTS.get(key)
    if head is not None and cached is not None and cached[0] is registry:
        return set(cached[1])
    roots = _read_committed_archive_roots(registry, history_root)
    if head is not None and isinstance(roots, set):
        _COMMITTED_ROOTS[key] = (registry, frozenset(roots))
    return roots


def _read_committed_archive_roots(
    registry: DocumentRegistry, history_root: Path
) -> set[str] | Diagnostic:

    def unavailable(path: str, actual: str, message: str) -> Diagnostic:
        return _archive_history_diagnostic(
            registry,
            "DOC_FROZEN_HISTORY_UNAVAILABLE",
            path=path,
            actual=actual,
            message=message,
        )

    head_paths = _git_read(
        history_root,
        "ls-tree",
        "-r",
        "-z",
        "--name-only",
        "HEAD",
        "--",
        "docs/98.archive",
    )
    if head_paths is None:
        return unavailable(
            ".git",
            "unavailable",
            "Frozen Archive history could not enumerate the retained tree.",
        )
    added_paths = _history_archive_paths(history_root)
    if added_paths is None:
        return unavailable(
            ".git",
            "unavailable",
            "Frozen Archive history could not list retained additions.",
        )
    committed_paths = (
        tuple(head_paths.stdout.removesuffix("\0").split("\0"))
        if head_paths.stdout
        else ()
    )
    if not committed_paths and not added_paths:
        return set()
    committed_registry = _committed_registry(registry, history_root)
    if isinstance(committed_registry, Diagnostic):
        return committed_registry
    roots = set(_frozen_archive_roots(committed_registry, committed_paths))
    owners = (
        (registry,)
        if committed_registry == registry
        else (registry, committed_registry)
    )
    for owner in owners:
        roots.update(_frozen_archive_roots(owner, added_paths))
    return roots


def validate_frozen_archive_history(
    registry: DocumentRegistry,
    *,
    paths: tuple[str, ...],
    root: Path,
    admitted_removals: frozenset[str] = frozenset(),
    archive_context: ArchiveInvocationContext | None = None,
) -> tuple[Diagnostic, ...]:
    """Reject changes after the first commit at each Registry-owned frozen root.

    A root with no working-tree member is removed; it passes only when the
    catalog's assessments admit that removal.
    """

    roots = set(_frozen_archive_roots(registry, paths))
    context = resolved_archive_context(root, archive_context, _archive_git_context)
    if context is None:
        shallow = _git_read(root, "rev-parse", "--is-shallow-repository")
        if not roots and (shallow is None or shallow.stdout.strip() != "true"):
            return ()
        return (
            _archive_history_diagnostic(
                registry,
                "DOC_FROZEN_HISTORY_UNAVAILABLE",
                path=".git",
                actual="unavailable",
                message="Frozen Archive history is unavailable or incomplete.",
            ),
        )
    history_root, owns_history_root = context
    if owns_history_root:
        committed = _committed_archive_roots(registry, history_root)
        if isinstance(committed, Diagnostic):
            return (committed,)
        roots.update(committed)
    if not roots:
        return ()

    diagnostics: list[Diagnostic] = []
    for retained_root in _coalesced_archive_roots(roots):
        first_commit = _first_retained_commit(history_root, retained_root)
        if first_commit is None:
            diagnostics.append(
                _archive_history_diagnostic(
                    registry,
                    "DOC_FROZEN_HISTORY_UNAVAILABLE",
                    path=retained_root,
                    actual="unavailable",
                    message="The first retained-path commit could not be determined.",
                )
            )
            continue
        if not first_commit:
            continue
        current, unsafe_component = _archive_current_entries(root, retained_root)
        if unsafe_component is not None:
            diagnostics.append(
                _archive_history_diagnostic(
                    registry,
                    "DOC_FROZEN_BODY_MUTATED",
                    path=unsafe_component,
                    actual="unsafe retained-path component",
                    message="A frozen Archive path crosses a symlink or non-directory.",
                )
            )
            continue
        baseline = _retained_tree_entries(history_root, first_commit, retained_root)
        if baseline is None:
            diagnostics.append(
                _archive_history_diagnostic(
                    registry,
                    "DOC_FROZEN_HISTORY_UNAVAILABLE",
                    path=retained_root,
                    actual="unavailable",
                    message="The first retained-path snapshot could not be read.",
                )
            )
            continue
        if any(object_type != "blob" for _mode, object_type, _oid in baseline.values()):
            diagnostics.append(
                _archive_history_diagnostic(
                    registry,
                    "DOC_FROZEN_HISTORY_UNAVAILABLE",
                    path=retained_root,
                    actual="unsupported non-blob retained object",
                    message="Frozen Archive recovery does not support Git links or nested repositories.",
                )
            )
            continue

        if owns_history_root:
            index = _retained_index_entries(history_root, retained_root)
            if index is None:
                diagnostics.append(
                    _archive_history_diagnostic(
                        registry,
                        "DOC_FROZEN_HISTORY_UNAVAILABLE",
                        path=retained_root,
                        actual="unavailable",
                        message="The retained index entries could not be read.",
                    )
                )
                continue
            if not index and current:
                diagnostics.append(
                    _archive_history_diagnostic(
                        registry,
                        "DOC_ARCHIVE_UNIT_REMOVED",
                        path=retained_root,
                        actual="whole retained unit absent from the index",
                        expected="the retained unit, or an admitted removal decision",
                        message="A retained Archive unit left the index without an admitted decision.",
                    )
                )
            for path in sorted(set(index) - set(baseline)):
                diagnostics.append(
                    _archive_history_diagnostic(
                        registry,
                        "DOC_FROZEN_BODY_MUTATED",
                        path=path,
                        actual="path added to the index after freeze",
                        message="A path was added beneath a frozen Archive body.",
                    )
                )
            for path in sorted(set(baseline) - set(index)) if index else ():
                diagnostics.append(
                    _archive_history_diagnostic(
                        registry,
                        "DOC_FROZEN_BODY_MUTATED",
                        path=path,
                        actual="path removed from the index after freeze",
                        message="A path was removed from a frozen Archive body.",
                    )
                )
            for path in sorted(set(index) & set(baseline)):
                mode, object_id, stage = index[path]
                expected_mode, expected_type, expected_object = baseline[path]
                if (
                    stage != "0"
                    or expected_type != "blob"
                    or (mode, object_id) != (expected_mode, expected_object)
                ):
                    diagnostics.append(
                        _archive_history_diagnostic(
                            registry,
                            "DOC_FROZEN_BODY_MUTATED",
                            path=path,
                            actual="index content, mode, or merge stage changed after freeze",
                            message="A frozen Archive index entry differs from its retained snapshot.",
                        )
                    )
        if not current and retained_root in admitted_removals:
            continue
        if not current:
            diagnostics.append(
                _archive_history_diagnostic(
                    registry,
                    "DOC_ARCHIVE_UNIT_REMOVED",
                    path=retained_root,
                    actual="whole retained unit absent from the working tree",
                    expected="the retained unit, or an admitted removal decision",
                    message="A retained Archive unit left the tree without an admitted decision.",
                )
            )
            continue

        for path in sorted(set(current) - set(baseline)):
            diagnostics.append(
                _archive_history_diagnostic(
                    registry,
                    "DOC_FROZEN_BODY_MUTATED",
                    path=path,
                    actual="path added after freeze",
                    message="A path was added beneath a frozen Archive body.",
                )
            )
        for path in sorted(set(baseline) - set(current)):
            diagnostics.append(
                _archive_history_diagnostic(
                    registry,
                    "DOC_FROZEN_BODY_MUTATED",
                    path=path,
                    actual="path removed after freeze",
                    message="A path was removed from a frozen Archive body.",
                )
            )
        for path in sorted(set(current) & set(baseline)):
            expected_mode, expected_type, expected_object = baseline[path]
            actual = _current_archive_object(
                history_root,
                current[path],
                expected_mode,
                expected_type,
                expected_object,
            )
            if actual is None:
                diagnostics.append(
                    _archive_history_diagnostic(
                        registry,
                        "DOC_FROZEN_HISTORY_UNAVAILABLE",
                        path=path,
                        actual="unavailable",
                        message="A retained path could not be compared with its frozen snapshot.",
                    )
                )
                continue
            actual_mode, actual_object = actual
            if actual_mode != expected_mode or actual_object != expected_object:
                diagnostics.append(
                    _archive_history_diagnostic(
                        registry,
                        "DOC_FROZEN_BODY_MUTATED",
                        path=path,
                        actual="content or mode changed after freeze",
                        message="A frozen Archive body differs from its retained snapshot.",
                    )
                )
    unique = {(item.code, item.path): item for item in reversed(diagnostics)}
    return tuple(sorted(unique.values(), key=diagnostic_sort_key))


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)
