"""Root-bound Archive Git preflight for one validation invocation."""

from __future__ import annotations

import atexit
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable

try:
    from .document_contract_types import DocumentProfile, DocumentRegistry
    from .document_path_binding import _retained_root_profiles
    from .identity_history import _git_read
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import DocumentProfile, DocumentRegistry
    from document_path_binding import _retained_root_profiles
    from identity_history import _git_read


GitContext = tuple[Path, bool] | None
Preflight = Callable[[Path], GitContext]


@dataclass(frozen=True)
class ArchiveInvocationContext:
    """A preflight result scoped to one root and one observed Git state."""

    root: Path
    git_state: tuple[str, str, str, str] | None
    git_context: GitContext


def _archive_git_state(root: Path) -> tuple[str, str, str, str] | None:
    """Capture the cheap inputs whose change invalidates a shared preflight."""

    result = _git_read(
        root,
        "rev-parse",
        "--is-inside-work-tree",
        "--is-shallow-repository",
        "--show-toplevel",
        "--verify",
        "HEAD",
    )
    if result is None:
        return None
    lines = tuple(result.stdout.splitlines())
    if len(lines) != 4 or lines[0] != "true" or lines[1] not in {"true", "false"}:
        return None
    return lines


def archive_invocation_context(root: Path) -> ArchiveInvocationContext:
    """Run one Archive preflight for a single document-contract invocation."""

    try:
        from .archive_history import _archive_git_context
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from archive_history import _archive_git_context

    state = _archive_git_state(root)
    return ArchiveInvocationContext(root.resolve(), state, _archive_git_context(root))


def resolved_archive_context(
    root: Path, invocation: ArchiveInvocationContext | None, preflight: Preflight
) -> GitContext:
    """Reuse a supplied result only while its root and Git inputs still match."""

    if invocation is not None and invocation.git_state is not None:
        try:
            same_root = root.resolve() == invocation.root
        except OSError:
            same_root = False
        if same_root and _archive_git_state(root) == invocation.git_state:
            return invocation.git_context
    return preflight(root)


def known_archive_roots(
    registry: DocumentRegistry,
    paths: tuple[str, ...],
    root: Path,
    invocation: ArchiveInvocationContext | None,
    preflight: Preflight,
) -> tuple[set[str], Path] | None:
    """Combine retained roots in the tree and its complete history."""

    try:
        from .archive_history import _committed_archive_roots, _frozen_archive_roots
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from archive_history import _committed_archive_roots, _frozen_archive_roots

    context = resolved_archive_context(root, invocation, preflight)
    committed = (
        _committed_archive_roots(registry, context[0])
        if context and context[1]
        else None
    )
    if context is None or not isinstance(committed, set):
        return None
    return set(_frozen_archive_roots(registry, paths)) | committed, context[0]


def removed_root_profiles(
    registry: DocumentRegistry,
    root: Path,
    removed: set[str],
    invocation: ArchiveInvocationContext | None,
    preflight: Preflight,
    git_status: Callable,
) -> dict[str, tuple[tuple[DocumentProfile, ...], str]] | None:
    """Resolve admitted removed roots from their first retained snapshot."""

    try:
        from .archive_history import _first_retained_commit
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from archive_history import _first_retained_commit

    context = resolved_archive_context(root, invocation, preflight)
    if context is None:
        return None if removed else {}
    found: dict[str, tuple[tuple[DocumentProfile, ...], str]] = {}
    for retained_root in sorted(removed):
        first_commit = _first_retained_commit(context[0], retained_root)
        listing = (
            git_status(
                context[0],
                "ls-tree",
                "-r",
                "-z",
                "--name-only",
                first_commit,
                "--",
                retained_root,
            )
            if first_commit
            else None
        )
        if listing is None or listing.returncode != 0:
            return None
        members = tuple(listing.stdout.removesuffix("\0").split("\0"))
        profiles = _retained_root_profiles(registry, members)
        if retained_root in profiles:
            found[retained_root] = profiles[retained_root]
    return found


_EXACT_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def revision_regular_text(root: Path, revision: str, relative: str) -> str | None:
    """Read one regular blob from an exact retained revision."""

    if not _EXACT_COMMIT.fullmatch(revision):
        return _read_revision_text(root, revision, relative)
    # A full commit ID names immutable content, so its text is read once per
    # process; each reuse still resolves the commit, tree and blob, so a
    # history object lost during the run is reported. A moving name is read
    # every time.
    key = (os.fspath(root), revision, relative)
    text = _EXACT_READS.get(key)
    if text is None:
        text = _read_revision_text(root, revision, relative)
        if text is not None:
            _EXACT_READS[key] = text
        return text
    return text if _blob_present(root, f"{revision}:{relative}") else None


_EXACT_READS: dict[tuple[str, str, str], str] = {}
_CHECKERS: dict[str, subprocess.Popen[bytes]] = {}


@atexit.register
def _close_checkers() -> None:
    for checker in _CHECKERS.values():
        with checker:  # closes the pipes and waits for Git to exit
            pass


def _blob_present(root: Path, name: str) -> bool:
    """Resolve `<commit>:<path>` to a present blob through one Git process."""

    # ponytail: the long-lived checker keeps pack files it has mapped, so a
    # packed object lost mid-run is still served until the process restarts;
    # a lost loose commit, tree or blob is reported. Use one `git cat-file -e`
    # per call if packed history loss must be caught.
    if "\n" in name:
        return False
    key = os.fspath(root)
    checker = _CHECKERS.get(key)
    if checker is None or checker.poll() is not None:
        if checker is not None:
            with checker:  # close the dead checker's pipes before replacing it
                pass
        checker = subprocess.Popen(
            ["git", "cat-file", "--batch-check"],
            cwd=root,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        _CHECKERS[key] = checker
    assert checker.stdin is not None and checker.stdout is not None
    try:
        checker.stdin.write(name.encode("utf-8") + b"\n")
        checker.stdin.flush()
        parts = checker.stdout.readline().split()
    except OSError:
        return False
    # A present reply is exactly `<oid> blob <size>`; any other echoes the name.
    return (
        len(parts) == 3
        and _EXACT_COMMIT.fullmatch(parts[0].decode("ascii", "replace")) is not None
        and parts[1] == b"blob"
        and parts[2].isdigit()
    )


def _read_revision_text(root: Path, revision: str, relative: str) -> str | None:
    if PurePosixPath(relative).is_absolute() or ".." in PurePosixPath(relative).parts:
        return None
    listing = subprocess.run(
        ["git", "ls-tree", "-z", "--full-tree", revision, "--", relative],
        cwd=root,
        capture_output=True,
        check=False,
    )
    rows = [row for row in listing.stdout.split(b"\0") if row]
    if listing.returncode or len(rows) != 1:
        return None
    try:
        metadata, path = rows[0].split(b"\t", 1)
        mode, kind, _object = metadata.split(b" ", 2)
    except ValueError:
        return None
    if (
        path.decode("utf-8", errors="replace") != relative
        or mode not in {b"100644", b"100755"}
        or kind != b"blob"
    ):
        return None
    source = subprocess.run(
        ["git", "show", f"{revision}:{relative}"],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    return source.stdout if source.returncode == 0 else None
