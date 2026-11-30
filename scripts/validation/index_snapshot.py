"""Isolated, exact Git index projection for commit-stage validation."""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
from contextlib import ExitStack
from pathlib import Path

from task_proof import _origin_github_repository

GIT_TIMEOUT_SECONDS = 10.0


class ImpactError(ValueError):
    """An explicit selection input cannot be resolved safely."""


def _git(root: Path, *args: str) -> bytes | None:
    try:
        result = subprocess.run(
            ("git", *args),
            cwd=root,
            capture_output=True,
            check=False,
            timeout=GIT_TIMEOUT_SECONDS,
            env={
                **{
                    key: value
                    for key, value in os.environ.items()
                    if not key.startswith("GIT_")
                },
                "GIT_NO_REPLACE_OBJECTS": "1",
            },
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def _refs(root: Path) -> dict[bytes, bytes]:
    data = _git(root, "for-each-ref", "--format=%(refname) %(objectname)")
    if data is None:
        raise ImpactError("Git ref inventory unavailable")
    refs: dict[bytes, bytes] = {}
    for line in data.splitlines():
        try:
            name, oid = line.split(b" ", 1)
        except ValueError as exc:
            raise ImpactError("Git ref inventory malformed") from exc
        if (
            not name.startswith(b"refs/")
            or re.fullmatch(rb"[0-9a-f]{40,64}", oid) is None
        ):
            raise ImpactError("Git ref inventory malformed")
        refs[name] = oid
    return refs


def _copy_refs(root: Path, snapshot: Path, source_refs: dict[bytes, bytes]) -> None:
    """Replace clone-synthesized refs with source OIDs, without remote config."""
    clone_refs = _refs(snapshot)
    commands = b"".join(
        b"delete " + name + b"\n" for name in clone_refs if name not in source_refs
    ) + b"".join(
        b"update " + name + b" " + oid + b"\n" for name, oid in source_refs.items()
    )
    try:
        result = subprocess.run(
            ("git", "update-ref", "--stdin"),
            cwd=snapshot,
            input=commands,
            capture_output=True,
            check=False,
            timeout=GIT_TIMEOUT_SECONDS,
            env={
                **{
                    key: value
                    for key, value in os.environ.items()
                    if not key.startswith("GIT_")
                },
                "GIT_NO_REPLACE_OBJECTS": "1",
            },
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ImpactError("Git ref projection unavailable") from exc
    if (
        result.returncode != 0
        or _refs(snapshot) != source_refs
        or _refs(root) != source_refs
    ):
        raise ImpactError("Git ref projection changed during candidate preparation")


def _clone_index(root: Path, snapshot: Path) -> str:
    """Copy index bytes into an isolated object store before writing a tree."""
    original_index = _git(
        root, "rev-parse", "--path-format=absolute", "--git-path", "index"
    )
    if original_index is None:
        raise ImpactError("Git index path unavailable")
    try:
        source_refs = _refs(root)
        source_repository = _origin_github_repository(root)
        index_path = Path(os.fsdecode(original_index.strip()))
        index_bytes = index_path.read_bytes()
        clone = subprocess.run(
            (
                "git",
                "clone",
                "--shared",
                "--no-checkout",
                "--quiet",
                os.fspath(root),
                os.fspath(snapshot),
            ),
            capture_output=True,
            check=False,
            timeout=60,
            env={
                **{
                    key: value
                    for key, value in os.environ.items()
                    if not key.startswith("GIT_")
                },
                "GIT_NO_REPLACE_OBJECTS": "1",
            },
        )
        if clone.returncode != 0:
            raise ImpactError("staged candidate clone unavailable")
        # The local clone replaces origin with a filesystem path. Retained Task
        # proof compares canonical commit links against the source repository,
        # so project only its strictly parsed GitHub identity into the clone.
        if source_repository is None:
            origin_result = _git(
                snapshot, "config", "--local", "--unset-all", "remote.origin.url"
            )
        else:
            owner, name = source_repository
            origin_result = _git(
                snapshot,
                "config",
                "--local",
                "--replace-all",
                "remote.origin.url",
                f"https://github.com/{owner}/{name}.git",
            )
        if origin_result is None:
            raise ImpactError("staged candidate origin identity unavailable")
        # Local clone synthesizes a symbolic origin/HEAD; remove that pointer
        # before projecting the source's exact remote-tracking ref set.
        _git(snapshot, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
        _copy_refs(root, snapshot, source_refs)
        shutil.copyfile(index_path, snapshot / ".git/index")
        tree = _git(snapshot, "write-tree")
        if tree is None or re.fullmatch(rb"[0-9a-f]{40,64}\n", tree) is None:
            raise ImpactError("staged candidate tree unavailable")
        if (
            index_path.read_bytes() != index_bytes
            or _origin_github_repository(root) != source_repository
        ):
            raise ImpactError(
                "Git index or origin identity changed during candidate preparation"
            )
        return tree.decode("ascii").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ImpactError("staged candidate clone unavailable") from exc


def _read_confined_blob(snapshot: Path, path: str) -> tuple[os.stat_result, bytes]:
    """Open a prepared regular blob through confined, non-symlink components."""
    if snapshot.resolve(strict=True) != snapshot.absolute():
        raise ImpactError("materialized candidate root is redirected")
    parts = Path(path).parts
    with ExitStack() as opened:
        directory = os.open(snapshot, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        opened.callback(os.close, directory)
        root_device = os.fstat(directory).st_dev
        current = snapshot
        for part in parts[:-1]:
            current /= part
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
            )
            opened.callback(os.close, child)
            if os.fstat(child).st_dev != root_device or os.path.ismount(current):
                raise ImpactError("materialized candidate directory is a mount")
            directory = child
        destination = current / parts[-1]
        descriptor = os.open(
            parts[-1], os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory
        )
        opened.callback(os.close, descriptor)
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_dev != root_device
            or info.st_nlink != 1
            or os.path.ismount(destination)
        ):
            raise ImpactError("materialized candidate file is unsafe")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            return info, stream.read()


def _raw_index_checkout(snapshot: Path, *, verify_only: bool = False) -> None:
    """Materialize or verify exact blobs without attributes or smudge filters."""
    inventory = _git(snapshot, "ls-files", "--stage", "-z")
    if inventory is None:
        raise ImpactError("staged candidate inventory unavailable")
    entries: list[tuple[str, bytes, bytes]] = []
    seen: set[str] = set()
    for record in inventory.split(b"\0"):
        if not record:
            continue
        try:
            metadata, encoded_path = record.split(b"\t", 1)
            mode, oid, stage = metadata.split(b" ")
            path = os.fsdecode(encoded_path)
        except ValueError as exc:
            raise ImpactError("staged candidate entry malformed") from exc
        parts = Path(path).parts
        if (
            stage != b"0"
            or mode not in {b"100644", b"100755"}
            or not parts
            or Path(path).is_absolute()
            or any(part in {".", "..", ".git"} for part in parts)
            or path in seen
        ):
            raise ImpactError("staged candidate entry unsafe")
        seen.add(path)
        entries.append((path, mode, oid))
    try:
        result = subprocess.run(
            ("git", "cat-file", "--batch"),
            cwd=snapshot,
            input=b"".join(oid + b"\n" for _, _, oid in entries),
            capture_output=True,
            check=False,
            timeout=60,
            env={
                **{
                    key: value
                    for key, value in os.environ.items()
                    if not key.startswith("GIT_")
                },
                "GIT_NO_REPLACE_OBJECTS": "1",
            },
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ImpactError("staged candidate blobs unavailable") from exc
    if result.returncode != 0:
        raise ImpactError("staged candidate blobs unavailable")
    data = result.stdout
    offset = 0
    for path, mode, oid in entries:
        line_end = data.find(b"\n", offset)
        if line_end < 0:
            raise ImpactError("staged candidate blob response malformed")
        header = data[offset:line_end].split(b" ")
        if len(header) != 3 or header[:2] != [oid, b"blob"] or not header[2].isdigit():
            raise ImpactError("staged candidate blob response malformed")
        size = int(header[2])
        start = line_end + 1
        end = start + size
        if end >= len(data) or data[end : end + 1] != b"\n":
            raise ImpactError("staged candidate blob response malformed")
        destination = snapshot / path
        if verify_only:
            try:
                file_info, content = _read_confined_blob(snapshot, path)
            except OSError as exc:
                raise ImpactError("materialized candidate file unavailable") from exc
            if (
                bool(file_info.st_mode & 0o111) != (mode == b"100755")
                or content != data[start:end]
            ):
                raise ImpactError("materialized candidate differs from staged blob")
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data[start:end])
            destination.chmod(0o755 if mode == b"100755" else 0o644)
        offset = end + 1
    if offset != len(data):
        raise ImpactError("staged candidate blob response has extra data")
