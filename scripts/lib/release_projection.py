"""Prove the release candidate from current dev and exact existing main history.

This is a read-only check of the invoking repository. The only writes are in a
disposable local clone; no worktree registration, index update, or ref update is
performed in the candidate repository. Human approval and source QA are
separate release checks.
"""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

try:
    from .registry_parsing import _parse_registry_text
except ImportError:  # direct scripts/lib import mode
    from registry_parsing import _parse_registry_text

_OID = re.compile(r"[0-9a-f]{40}\Z")
_SUPPORTED = frozenset({"2.0.0", "3.0.0", "4.0.0", "6.0.0"})
_REGISTRY = "docs/99.templates/registry.json"
_PREVIEW = "_workspace/repo-support/previews/release-template"


@dataclass(frozen=True)
class ReleaseProjectionProof:
    """Typed provenance result; a failure always carries a reason and code."""

    valid: bool
    code: str
    message: str
    source_oid: str | None = None
    main_oid: str | None = None
    index_entries: int | None = None


class _ProofError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def _fail(code: str, message: str) -> None:
    raise _ProofError(code, message)


def _command(
    root: Path,
    *args: str,
    timeout: float = 30.0,
    input_bytes: bytes | None = None,
    env: dict[str, str] | None = None,
) -> bytes:
    try:
        result = subprocess.run(
            args,
            cwd=root,
            input=input_bytes,
            capture_output=True,
            check=False,
            timeout=timeout,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        _fail(
            "RELEASE_PROJECTION_COMMAND", f"{args[0]} unavailable or timed out: {error}"
        )
    if result.returncode:
        detail = os.fsdecode(result.stderr).strip()[:300]
        _fail("RELEASE_PROJECTION_COMMAND", f"{args[0]} failed: {detail}")
    return result.stdout


def _isolated_env() -> dict[str, str]:
    """Keep original hook Git overrides out of every disposable operation."""

    return {
        **{
            key: value
            for key, value in os.environ.items()
            if not key.startswith("GIT_")
            and key not in {"PROJECT_TEMPLATE_RELEASE_SOURCE", "PROJECT_TEMPLATE_ROOT"}
        },
        "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
    }


def _git(
    root: Path, *args: str, timeout: float = 30.0, isolated: bool = False
) -> bytes:
    environment = (
        _isolated_env() if isolated else {**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"}
    )
    return _command(
        root,
        "git",
        "--no-optional-locks",
        *args,
        timeout=timeout,
        env=environment,
    )


def _revision(root: Path, name: str) -> str:
    value = _git(root, "rev-parse", "--verify", f"{name}^{{commit}}")
    oid = value.decode("ascii", errors="replace").strip()
    if not _OID.fullmatch(oid):
        _fail("RELEASE_PROJECTION_REF", f"{name} has no full commit OID")
    return oid


def _generation(root: Path, oid: str, *, historical: bool) -> str:
    raw = _git(root, "show", f"{oid}:{_REGISTRY}")
    try:
        text = raw.decode("utf-8")
        data = json.loads(text)
    except (ValueError, UnicodeError):
        _fail("RELEASE_PROJECTION_REGISTRY", f"{oid} Registry is unreadable")
    generation = data.get("schema_version") if isinstance(data, dict) else None
    if generation not in _SUPPORTED:
        _fail("RELEASE_PROJECTION_GENERATION", f"{oid} generation is unsupported")
    registry, diagnostics = _parse_registry_text(
        text, source_path=_REGISTRY, historical=historical
    )
    if registry is None or diagnostics:
        _fail("RELEASE_PROJECTION_REGISTRY", f"{oid} Registry contract is invalid")
    return generation


def _complete_history(root: Path, source_oid: str, main_oid: str) -> None:
    if _git(root, "rev-parse", "--is-shallow-repository").strip() != b"false":
        _fail("RELEASE_PROJECTION_HISTORY", "shallow Git history is insufficient")
    objects = _git(
        root,
        "rev-list",
        "--objects",
        "--missing=print",
        source_oid,
        main_oid,
        timeout=90.0,
    )
    if any(line.startswith(b"?") for line in objects.splitlines()):
        _fail("RELEASE_PROJECTION_HISTORY", "reachable Git object is missing")


def _generated_cache(path: str) -> bool:
    parts = path.split("/")
    return "__pycache__" in parts and path.endswith((".pyc", ".pyo"))


def _index(root: Path) -> dict[str, tuple[int, bytes]]:
    """Read stage-zero index blobs without `write-tree` or any index mutation."""

    entries: dict[str, tuple[int, bytes]] = {}
    for record in _git(root, "ls-files", "--stage", "-z").split(b"\0"):
        if not record:
            continue
        try:
            metadata, raw_path = record.split(b"\t", 1)
            raw_mode, raw_oid, stage = metadata.split(b" ")
            path = os.fsdecode(raw_path)
            mode = int(raw_mode, 8)
        except (ValueError, UnicodeError):
            _fail("RELEASE_PROJECTION_INDEX", "malformed index record")
        if stage != b"0" or mode not in {0o100644, 0o100755, 0o120000}:
            _fail(
                "RELEASE_PROJECTION_INDEX", f"unsupported index stage or mode: {path}"
            )
        if path in entries or _generated_cache(path):
            _fail("RELEASE_PROJECTION_INDEX", f"duplicate or generated cache: {path}")
        content = _git(root, "cat-file", "blob", raw_oid.decode("ascii"))
        entries[path] = mode, content
    return entries


def _preview_tree(root: Path) -> dict[str, tuple[int, bytes]]:
    entries: dict[str, tuple[int, bytes]] = {}
    if not root.is_dir() or root.is_symlink():
        _fail("RELEASE_PROJECTION_PREVIEW", "generated preview root is unavailable")
    for current, directories, files in os.walk(root, followlinks=False):
        base = Path(current)
        for name in list(directories):
            leaf = base / name
            if leaf.is_symlink():
                directories.remove(name)
                files.append(name)
        for name in files:
            leaf = base / name
            relative = leaf.relative_to(root).as_posix()
            if _generated_cache(relative):
                continue
            mode = leaf.lstat().st_mode
            if stat.S_ISLNK(mode):
                entries[relative] = 0o120000, os.fsencode(os.readlink(leaf))
            elif stat.S_ISREG(mode):
                git_mode = 0o100755 if mode & 0o111 else 0o100644
                entries[relative] = git_mode, leaf.read_bytes()
            else:
                _fail(
                    "RELEASE_PROJECTION_PREVIEW",
                    f"unsupported generated entry: {relative}",
                )
    return entries


def _check_worktree(root: Path, index: dict[str, tuple[int, bytes]]) -> None:
    """Detect unstaged bytes even when Git's skip-worktree flag hides a path."""

    for relative, expected in index.items():
        leaf = root
        parts = Path(relative).parts
        for part in parts[:-1]:
            leaf /= part
            if not stat.S_ISDIR(leaf.lstat().st_mode):
                _fail("RELEASE_PROJECTION_DIRTY", f"non-directory ancestor: {relative}")
        leaf /= parts[-1]
        mode = leaf.lstat().st_mode
        if stat.S_ISLNK(mode):
            observed = 0o120000, os.fsencode(os.readlink(leaf))
        elif stat.S_ISREG(mode):
            observed = (0o100755 if mode & 0o111 else 0o100644), leaf.read_bytes()
        else:
            _fail("RELEASE_PROJECTION_DIRTY", f"missing or special entry: {relative}")
        if observed != expected:
            _fail("RELEASE_PROJECTION_DIRTY", f"unstaged content or mode: {relative}")


def _generate_preview(source_root: Path, main_oid: str) -> Path:
    """Run the exact committed generator in the isolated source clone."""

    _command(
        source_root,
        "bash",
        "scripts/ws.sh",
        "release-prep",
        "--output-dir",
        _PREVIEW,
        "--changelog-ref",
        main_oid,
        timeout=180.0,
        env=_isolated_env(),
    )
    return source_root / _PREVIEW


def _check_candidate_git_paths(root: Path) -> Path:
    """Bind hook Git overrides to this checkout and its real index."""

    git_marker = root / ".git"
    if git_marker.is_dir() and not git_marker.is_symlink():
        expected_git_dir = git_marker.resolve()
    elif git_marker.is_file() and not git_marker.is_symlink():
        declaration = git_marker.read_text(encoding="utf-8").strip()
        if not declaration.startswith("gitdir: "):
            _fail("RELEASE_PROJECTION_GIT_DIR", "invalid linked-worktree Git marker")
        expected_git_dir = (root / declaration.removeprefix("gitdir: ")).resolve()
    else:
        _fail("RELEASE_PROJECTION_GIT_DIR", "candidate Git marker is unavailable")
    actual_git_dir = Path(
        os.fsdecode(_git(root, "rev-parse", "--absolute-git-dir")).strip()
    ).resolve()
    if actual_git_dir != expected_git_dir:
        _fail("RELEASE_PROJECTION_GIT_DIR", "Git environment selects another Git dir")
    common_marker = expected_git_dir / "commondir"
    expected_common = (
        (expected_git_dir / common_marker.read_text(encoding="utf-8").strip()).resolve()
        if common_marker.is_file()
        else expected_git_dir
    )
    active_common = Path(
        os.fsdecode(
            _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
        ).strip()
    ).resolve()
    if active_common != expected_common:
        _fail(
            "RELEASE_PROJECTION_GIT_DIR", "Git environment selects another common dir"
        )
    override = os.environ.get("GIT_INDEX_FILE")
    if override is not None:
        index = Path(override)
        actual_index = (index if index.is_absolute() else root / index).resolve()
        if actual_index != expected_git_dir / "index":
            _fail("RELEASE_PROJECTION_INDEX", "Git environment selects another index")
    return expected_common


def _prove(root: Path, source_oid: str) -> ReleaseProjectionProof:
    if not _OID.fullmatch(source_oid):
        _fail("RELEASE_PROJECTION_SOURCE", "source must be a full 40-hex commit OID")
    observed_root = Path(
        os.fsdecode(_git(root, "rev-parse", "--show-toplevel")).strip()
    ).resolve()
    if observed_root != root:
        _fail("RELEASE_PROJECTION_ROOT", "Git environment selects another repository")
    common = _check_candidate_git_paths(root)
    branch = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD").strip()
    if not branch.startswith(b"release/"):
        _fail("RELEASE_PROJECTION_BRANCH", "candidate must be on a release branch")
    main_oid = _revision(root, "refs/remotes/origin/main")
    if _revision(root, "HEAD") != main_oid:
        _fail("RELEASE_PROJECTION_MAIN", "candidate HEAD differs from origin/main")
    if _revision(root, "refs/remotes/origin/dev") != source_oid:
        _fail("RELEASE_PROJECTION_SOURCE", "source differs from origin/dev")
    _complete_history(root, source_oid, main_oid)
    if _generation(root, source_oid, historical=False) != "6.0.0":
        _fail("RELEASE_PROJECTION_GENERATION", "source must use current generation 6")
    _generation(root, main_oid, historical=True)
    if _git(root, "diff", "--name-only", "-z"):
        _fail("RELEASE_PROJECTION_DIRTY", "candidate has unstaged tracked changes")
    for kind in ((), ("--ignored",)):
        extras = _git(root, "ls-files", "--others", *kind, "--exclude-standard", "-z")
        if any(
            not _generated_cache(os.fsdecode(item))
            for item in extras.split(b"\0")
            if item
        ):
            _fail("RELEASE_PROJECTION_EXTRA", "candidate has untracked non-cache files")
    index = _index(root)
    _check_worktree(root, index)
    with tempfile.TemporaryDirectory(prefix="release-projection-") as temporary:
        clone = Path(temporary) / "source"
        _command(
            Path(temporary),
            "git",
            "clone",
            "--local",
            "--no-hardlinks",
            "--no-checkout",
            "--",
            os.fspath(common),
            os.fspath(clone),
            timeout=180.0,
            env=_isolated_env(),
        )
        _git(clone, "checkout", "--detach", source_oid, timeout=90.0, isolated=True)
        # The disposable clone may not copy remote-tracking refs from the
        # candidate. Bind the generator's required origin/main to the exact
        # main commit already proven in this candidate repository.
        _git(
            clone,
            "update-ref",
            "refs/remotes/origin/main",
            main_oid,
            isolated=True,
        )
        if _git(clone, "status", "--porcelain", "-z", isolated=True):
            _fail(
                "RELEASE_PROJECTION_SOURCE_DIRTY",
                "disposable source checkout is not clean",
            )
        preview = _generate_preview(clone, main_oid)
        generated = _preview_tree(preview)
    if generated != index:
        missing = sorted(generated.keys() - index.keys())
        extra = sorted(index.keys() - generated.keys())
        changed = sorted(
            path
            for path in generated.keys() & index.keys()
            if generated[path] != index[path]
        )
        _fail(
            "RELEASE_PROJECTION_TREE",
            f"candidate index differs from generated preview: missing={missing[:3]}, "
            f"extra={extra[:3]}, changed={changed[:3]}",
        )
    return ReleaseProjectionProof(
        True,
        "RELEASE_PROJECTION_PROVEN",
        "exact generated release projection",
        source_oid,
        main_oid,
        len(index),
    )


def prove_release_projection(root: Path, source_oid: str) -> ReleaseProjectionProof:
    """Prove exact generated bytes and provenance; never infer human approval."""

    try:
        return _prove(root.resolve(), source_oid)
    except _ProofError as error:
        return ReleaseProjectionProof(False, error.code, str(error))
    except Exception as error:  # noqa: BLE001 - fail closed on generator/tool failures
        return ReleaseProjectionProof(
            False, "RELEASE_PROJECTION_UNAVAILABLE", str(error)
        )


__all__ = ("ReleaseProjectionProof", "prove_release_projection")
