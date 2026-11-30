#!/usr/bin/env python3
"""Strict query and atomic transition support for workspace identity."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import json
import os
from pathlib import Path
import stat
import tempfile
from typing import Iterator, Literal
import unicodedata


MANIFEST_NAME = ".project-template.json"
SCHEMA_VERSION = 1
VALID_MODES = frozenset({"template", "derived"})
EXACT_KEYS = frozenset({"schema_version", "workspace_mode", "project_name"})
# Keep bootstrap's project-wide literal personalization from rewriting the
# identity contract before the manifest transition has completed.
CANONICAL_TEMPLATE_NAME = "-".join(("Project", "Template"))


@dataclass(frozen=True)
class WorkspaceIdentity:
    schema_version: int
    workspace_mode: Literal["template", "derived"]
    project_name: str


@dataclass(frozen=True)
class _ManifestSnapshot:
    content: bytes
    mode: int
    device: int
    inode: int


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate identity field: {key}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> object:
    raise ValueError(f"invalid JSON constant: {value}")


def _validate_mode(value: object, *, field: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field} must be a string")
    if value not in VALID_MODES:
        allowed = ", ".join(sorted(VALID_MODES))
        raise ValueError(f"{field} must be one of: {allowed}")
    return value


def validate_project_name(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("project_name must be a string")
    if not value or value != value.strip():
        raise ValueError("project_name must be non-empty without edge whitespace")
    if any(unicodedata.category(character) == "Cc" for character in value):
        raise ValueError("project_name must not contain control characters")
    return value


def _validate_identity_pair(*, mode: str, project_name: str) -> None:
    if mode == "template" and project_name != CANONICAL_TEMPLATE_NAME:
        raise ValueError(
            "template workspace identity requires project_name "
            f"{CANONICAL_TEMPLATE_NAME!r}"
        )


def _absolute_root_without_symlinks(root: Path) -> Path:
    raw_directory = Path(root)
    if os.pardir in raw_directory.parts:
        raise ValueError("workspace root must not contain parent traversal components")
    directory = Path(os.path.abspath(os.fspath(raw_directory)))
    current = Path(directory.anchor)
    for component in directory.parts[1:]:
        current /= component
        metadata = current.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ValueError(
                f"workspace root must not contain symlink components: {current}"
            )
    if not stat.S_ISDIR(directory.lstat().st_mode):
        raise ValueError(f"workspace root must be a directory: {directory}")
    return directory


def _same_inode(left: os.stat_result, right: os.stat_result) -> bool:
    return left.st_dev == right.st_dev and left.st_ino == right.st_ino


def _revalidate_root_directory(directory: Path, descriptor: int) -> None:
    path_metadata = directory.lstat()
    descriptor_metadata = os.fstat(descriptor)
    if not stat.S_ISDIR(path_metadata.st_mode) or not _same_inode(
        path_metadata, descriptor_metadata
    ):
        raise ValueError("workspace root changed while accessing identity")


@contextmanager
def _open_root_directory(root: Path, *, lock: bool) -> Iterator[tuple[Path, int]]:
    directory = _absolute_root_without_symlinks(root)
    flags = os.O_RDONLY
    flags |= getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_DIRECTORY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(directory, flags)
    try:
        if lock:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
        _revalidate_root_directory(directory, descriptor)
        yield directory, descriptor
    finally:
        os.close(descriptor)


def _read_manifest_snapshot(root_descriptor: int, *, path: Path) -> _ManifestSnapshot:
    flags = os.O_RDONLY
    flags |= getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    descriptor = os.open(MANIFEST_NAME, flags, dir_fd=root_descriptor)
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError(
                f"identity manifest must be a regular non-symlink file: {path}"
            )
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            content = stream.read()
        current_metadata = os.stat(
            MANIFEST_NAME,
            dir_fd=root_descriptor,
            follow_symlinks=False,
        )
        if not _same_inode(metadata, current_metadata):
            raise ValueError("identity manifest changed while it was being read")
        return _ManifestSnapshot(
            content=content,
            mode=stat.S_IMODE(metadata.st_mode),
            device=metadata.st_dev,
            inode=metadata.st_ino,
        )
    finally:
        os.close(descriptor)


def _same_manifest(left: _ManifestSnapshot, right: _ManifestSnapshot) -> bool:
    return (
        left.device == right.device
        and left.inode == right.inode
        and left.content == right.content
    )


def _parse_identity(content: bytes, *, path: Path) -> WorkspaceIdentity:
    try:
        text = content.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError(f"identity manifest is not UTF-8: {path}") from exc
    try:
        payload = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_json_constant,
        )
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise ValueError(f"identity manifest is malformed: {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("identity manifest root must be a JSON object")
    actual_keys = frozenset(payload)
    if actual_keys != EXACT_KEYS:
        missing = sorted(EXACT_KEYS - actual_keys)
        extra = sorted(actual_keys - EXACT_KEYS)
        raise ValueError(
            f"identity manifest fields must be exact; missing={missing}, extra={extra}"
        )

    schema_version = payload["schema_version"]
    if type(schema_version) is not int or schema_version != SCHEMA_VERSION:
        raise ValueError(f"schema_version must be integer {SCHEMA_VERSION}")
    try:
        workspace_mode = _validate_mode(
            payload["workspace_mode"], field="workspace_mode"
        )
        project_name = validate_project_name(payload["project_name"])
    except TypeError as exc:
        raise ValueError(f"identity manifest has an invalid field type: {exc}") from exc
    _validate_identity_pair(mode=workspace_mode, project_name=project_name)
    return WorkspaceIdentity(
        schema_version=schema_version,
        workspace_mode=workspace_mode,  # type: ignore[arg-type]
        project_name=project_name,
    )


def load_identity(root: Path) -> WorkspaceIdentity:
    """Load and strictly validate the workspace identity at *root*."""

    with _open_root_directory(root, lock=False) as (directory, descriptor):
        manifest = directory / MANIFEST_NAME
        snapshot = _read_manifest_snapshot(descriptor, path=manifest)
    return _parse_identity(snapshot.content, path=manifest)


def _canonical_bytes(*, mode: str, project_name: str) -> bytes:
    payload = {
        "schema_version": SCHEMA_VERSION,
        "workspace_mode": mode,
        "project_name": project_name,
    }
    return (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _fsync_directory(directory: Path) -> None:
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _write_temporary(
    directory: Path,
    *,
    prefix: str,
    content: bytes,
    mode: int,
) -> Path:
    descriptor, raw_path = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=directory)
    path = Path(raw_path)
    try:
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = -1
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        if descriptor >= 0:
            os.close(descriptor)
        path.unlink(missing_ok=True)
        raise
    return path


def transition_identity(
    root: Path,
    *,
    expected_mode: str,
    new_mode: str,
    project_name: str,
) -> None:
    """Perform a serialized atomic compare-and-swap of the identity manifest."""

    expected = _validate_mode(expected_mode, field="expected_mode")
    replacement = _validate_mode(new_mode, field="new_mode")
    name = validate_project_name(project_name)
    if expected == replacement:
        raise ValueError("identity transition must change workspace_mode")
    _validate_identity_pair(mode=replacement, project_name=name)

    with _open_root_directory(root, lock=True) as (directory, root_descriptor):
        manifest = directory / MANIFEST_NAME
        original = _read_manifest_snapshot(root_descriptor, path=manifest)
        current = _parse_identity(original.content, path=manifest)
        if current.workspace_mode != expected:
            raise ValueError(
                "workspace identity compare-and-swap failed: "
                f"expected {expected!r}, found {current.workspace_mode!r}"
            )

        replacement_bytes = _canonical_bytes(mode=replacement, project_name=name)
        temporary: Path | None = None
        rollback: Path | None = None
        prepared: _ManifestSnapshot | None = None
        installed: _ManifestSnapshot | None = None
        replaced = False
        try:
            _revalidate_root_directory(directory, root_descriptor)
            temporary = _write_temporary(
                directory,
                prefix=f"{MANIFEST_NAME}.",
                content=replacement_bytes,
                mode=original.mode,
            )
            _revalidate_root_directory(directory, root_descriptor)
            temporary_metadata = temporary.lstat()
            if not stat.S_ISREG(temporary_metadata.st_mode):
                raise ValueError("identity replacement temporary is not a regular file")
            prepared = _ManifestSnapshot(
                content=replacement_bytes,
                mode=stat.S_IMODE(temporary_metadata.st_mode),
                device=temporary_metadata.st_dev,
                inode=temporary_metadata.st_ino,
            )
            revalidated = _read_manifest_snapshot(root_descriptor, path=manifest)
            if not _same_manifest(original, revalidated):
                raise ValueError("workspace identity changed during transition")
            _revalidate_root_directory(directory, root_descriptor)
            os.replace(temporary, manifest)
            replaced = True
            temporary = None
            candidate = _read_manifest_snapshot(root_descriptor, path=manifest)
            if not _same_manifest(prepared, candidate):
                raise ValueError("workspace identity replacement could not be verified")
            installed = candidate
            _revalidate_root_directory(directory, root_descriptor)
            _fsync_directory(directory)
        except BaseException as transition_error:
            if not replaced and prepared is not None:
                try:
                    observed = _read_manifest_snapshot(root_descriptor, path=manifest)
                except BaseException:
                    observed = None
                if observed is not None and _same_manifest(prepared, observed):
                    replaced = True
                    installed = observed
                    temporary = None
                elif observed is not None and not _same_manifest(original, observed):
                    raise RuntimeError(
                        "identity transition failed and manifest ownership was lost"
                    ) from transition_error
            if replaced:
                if installed is None:
                    raise RuntimeError(
                        "identity transition failed after replacement; rollback ownership "
                        "could not be established"
                    ) from transition_error
                try:
                    owned = _read_manifest_snapshot(root_descriptor, path=manifest)
                    if not _same_manifest(installed, owned):
                        raise RuntimeError(
                            "identity transition failed after replacement; rollback skipped "
                            "because the manifest is no longer owned by this transition"
                        ) from transition_error
                    _revalidate_root_directory(directory, root_descriptor)
                    rollback = _write_temporary(
                        directory,
                        prefix=f"{MANIFEST_NAME}.rollback.",
                        content=original.content,
                        mode=original.mode,
                    )
                    _revalidate_root_directory(directory, root_descriptor)
                    still_owned = _read_manifest_snapshot(
                        root_descriptor, path=manifest
                    )
                    if not _same_manifest(installed, still_owned):
                        raise RuntimeError(
                            "identity transition failed after replacement; rollback skipped "
                            "because the manifest is no longer owned by this transition"
                        ) from transition_error
                    _revalidate_root_directory(directory, root_descriptor)
                    os.replace(rollback, manifest)
                    rollback = None
                    _revalidate_root_directory(directory, root_descriptor)
                    _fsync_directory(directory)
                except RuntimeError:
                    raise
                except BaseException as rollback_error:
                    raise RuntimeError(
                        "identity transition failed and original manifest could not be restored"
                    ) from rollback_error
            raise transition_error
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            if rollback is not None:
                rollback.unlink(missing_ok=True)
