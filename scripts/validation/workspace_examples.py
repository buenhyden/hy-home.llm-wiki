#!/usr/bin/env python3
"""Hold the example surface to its admissions ledger."""

from __future__ import annotations

from pathlib import Path
from pathlib import PurePosixPath
from typing import Any
import argparse
import json
import math
import os
import re
import stat
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
LEDGER = Path(".agents/governance/example-admissions.json")
LEDGER_KEYS = ("schema_version", "admissions")
ADMISSION_KEYS = (
    "path",
    "status",
    "stack_scope",
    "validation_boundary",
    "release_behavior",
    "active_project_discovery",
)
SEGMENT_RE = re.compile("^[a-z0-9][a-z0-9._-]*$")
SCOPE_RE = re.compile("^[a-z0-9][a-z0-9+._-]*$")


class DuplicateKeyError(ValueError):
    """Raised when strict JSON parsing observes a duplicate object key."""


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError(f"duplicate key: {key}")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> None:
    if not math.isfinite(float(value)):
        raise ValueError(f"non-finite JSON value: {value}")
    raise ValueError(f"unsupported JSON constant: {value}")


def _load_ledger(root: Path) -> tuple[list[dict[str, Any]], list[str]]:
    path = root / LEDGER
    errors = _validate_canonical_regular_path(root, LEDGER)
    if errors:
        return ([], errors)
    try:
        raw = path.read_text(encoding="utf-8")
        payload = json.loads(
            raw,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_nonfinite,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        return ([], [f"[LEDGER_PARSE] {LEDGER.as_posix()}: {error}"])
    if not isinstance(payload, dict):
        return ([], [f"[LEDGER_SCHEMA] {LEDGER.as_posix()}: root must be an object"])
    if tuple(payload) != LEDGER_KEYS:
        errors.append(
            f"[LEDGER_SCHEMA] {LEDGER.as_posix()}: keys must be {list(LEDGER_KEYS)} in canonical order"
        )
    if payload.get("schema_version") != 1 or isinstance(
        payload.get("schema_version"), bool
    ):
        errors.append(f"[LEDGER_SCHEMA] {LEDGER.as_posix()}: schema_version must be 1")
    admissions_value = payload.get("admissions")
    if not isinstance(admissions_value, list):
        errors.append(
            f"[LEDGER_SCHEMA] {LEDGER.as_posix()}: admissions must be an array"
        )
        return ([], errors)
    admissions: list[dict[str, Any]] = []
    paths: list[str] = []
    for index, admission in enumerate(admissions_value):
        prefix = f"[LEDGER_ENTRY] {LEDGER.as_posix()} admissions[{index}]"
        if not isinstance(admission, dict):
            errors.append(f"{prefix}: entry must be an object")
            continue
        if tuple(admission) != ADMISSION_KEYS:
            errors.append(
                f"{prefix}: keys must be {list(ADMISSION_KEYS)} in canonical order"
            )
            continue
        entry_errors = _validate_admission(admission, prefix)
        errors.extend(entry_errors)
        if not entry_errors:
            admissions.append(admission)
            paths.append(admission["path"])
    for index, left in enumerate(paths):
        left_path = PurePosixPath(left)
        for right in paths[index + 1 :]:
            right_path = PurePosixPath(right)
            if (
                left_path == right_path
                or left_path in right_path.parents
                or right_path in left_path.parents
            ):
                errors.append(
                    f"[LEDGER_OVERLAP] {LEDGER.as_posix()}: admission roots must not duplicate or overlap: {left!r}, {right!r}"
                )
    return (admissions, errors)


def _validate_admission(admission: dict[str, Any], prefix: str) -> list[str]:
    errors: list[str] = []
    raw_path = admission["path"]
    if not isinstance(raw_path, str):
        errors.append(f"{prefix}: path must be a string")
    else:
        parsed = PurePosixPath(raw_path)
        parts = parsed.parts
        normalized = parsed.as_posix()
        if (
            raw_path != normalized
            or raw_path.endswith("/")
            or "\\" in raw_path
            or (len(parts) < 2)
            or (parts[0] != "examples")
            or any((part in {"", ".", ".."} for part in parts))
            or any((not SEGMENT_RE.fullmatch(part) for part in parts[1:]))
        ):
            errors.append(
                f"{prefix}: path must be a normalized examples/<root> POSIX path"
            )
    if admission["status"] != "non-authoritative":
        errors.append(f"{prefix}: status must be 'non-authoritative'")
    scopes = admission["stack_scope"]
    if (
        not isinstance(scopes, list)
        or not scopes
        or any(
            (
                not isinstance(scope, str) or not SCOPE_RE.fullmatch(scope)
                for scope in scopes
            )
        )
        or (len(set(scopes)) != len(scopes))
    ):
        errors.append(
            f"{prefix}: stack_scope must be a non-empty array of unique normalized labels"
        )
    if admission["validation_boundary"] != "admission-contract-only":
        errors.append(f"{prefix}: validation_boundary must be admission-contract-only")
    if admission["release_behavior"] not in {"include", "omit"}:
        errors.append(f"{prefix}: release_behavior must be include or omit")
    if admission["active_project_discovery"] is not False:
        errors.append(f"{prefix}: active_project_discovery must be false")
    return errors


def _validate_canonical_regular_path(root: Path, relative: Path) -> list[str]:
    errors: list[str] = []
    current = root
    for part in relative.parts[:-1]:
        current /= part
        try:
            mode = current.lstat().st_mode
        except OSError as error:
            errors.append(
                f"[LEDGER_PATH] {relative.as_posix()}: cannot inspect ancestor {current.relative_to(root)}: {error}"
            )
            return errors
        if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
            errors.append(
                f"[LEDGER_PATH] {relative.as_posix()}: ancestor {current.relative_to(root)} must be a real directory"
            )
            return errors
    target = root / relative
    try:
        mode = target.lstat().st_mode
    except OSError as error:
        return [f"[LEDGER_PATH] {relative.as_posix()}: {error}"]
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        errors.append(
            f"[LEDGER_PATH] {relative.as_posix()}: ledger must be a regular non-symlink file"
        )
    return errors


def _tracked_git_mode(root: Path, relative: Path) -> tuple[str | None, str | None]:
    result = subprocess.run(
        ["git", "ls-files", "--stage", "-z", "--", relative.as_posix()],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return (None, result.stderr.decode(errors="replace").strip())
    records = [record for record in result.stdout.split(b"\x00") if record]
    if len(records) != 1 or b"\t" not in records[0]:
        return (None, "path is not represented by exactly one Git index entry")
    metadata, raw_path = records[0].split(b"\t", 1)
    if Path(os.fsdecode(raw_path)) != relative:
        return (None, "Git index returned a different path")
    return (metadata.split(b" ", 1)[0].decode(errors="replace"), None)


def _tracked_example_paths(root: Path) -> tuple[list[Path], list[str]]:
    result = subprocess.run(
        ["git", "ls-files", "--stage", "-z", "--", "examples"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return (
            [],
            [
                "[TRACKED_INVENTORY] examples: git ls-files failed: "
                + result.stderr.decode(errors="replace").strip()
            ],
        )
    paths: list[Path] = []
    errors: list[str] = []
    for record in result.stdout.split(b"\x00"):
        if not record:
            continue
        if b"\t" not in record:
            errors.append("[GIT_MODE] examples: malformed Git index record")
            continue
        metadata, raw_path = record.split(b"\t", 1)
        mode = metadata.split(b" ", 1)[0].decode(errors="replace")
        relative = Path(os.fsdecode(raw_path))
        paths.append(relative)
        if mode not in {"100644", "100755"}:
            errors.append(
                f"[GIT_MODE] {relative.as_posix()}: tracked example mode must be 100644 or 100755, observed {mode}"
            )
    return (paths, errors)


def _filesystem_example_paths(root: Path) -> tuple[list[Path], list[str]]:
    examples = root / "examples"
    if not examples.exists() and (not examples.is_symlink()):
        return ([], [])
    if examples.is_symlink():
        return ([Path("examples")], [])
    try:
        return ([path.relative_to(root) for path in examples.rglob("*")], [])
    except OSError as error:
        return ([], [f"[INVENTORY] examples: cannot enumerate surface: {error}"])


def _owning_admission(
    relative: Path, admissions: list[dict[str, Any]]
) -> dict[str, Any] | None:
    candidate = PurePosixPath(relative.as_posix())
    for admission in admissions:
        root = PurePosixPath(admission["path"])
        if candidate == root or root in candidate.parents:
            return admission
    return None


def _validate_surface(
    root: Path,
    admissions: list[dict[str, Any]],
    paths: list[Path],
    *,
    tracked: bool,
    release_surface: bool,
) -> list[str]:
    errors: list[str] = []
    file_counts = {admission["path"]: 0 for admission in admissions}
    for relative in paths:
        absolute = root / relative
        current = root
        unsafe_ancestor = False
        for part in relative.parts[:-1]:
            current /= part
            try:
                ancestor_mode = current.lstat().st_mode
            except OSError as error:
                errors.append(
                    f"[ANCESTOR] {relative.as_posix()}: cannot inspect {current.relative_to(root)}: {error}"
                )
                unsafe_ancestor = True
                break
            if stat.S_ISLNK(ancestor_mode) or not stat.S_ISDIR(ancestor_mode):
                errors.append(
                    f"[ANCESTOR] {relative.as_posix()}: {current.relative_to(root)} must be a real directory"
                )
                unsafe_ancestor = True
                break
        if unsafe_ancestor:
            continue
        try:
            mode = absolute.lstat().st_mode
        except OSError as error:
            errors.append(f"[MISSING] {relative.as_posix()}: {error}")
            continue
        admission = _owning_admission(relative, admissions)
        if admission is None:
            errors.append(
                f"[UNADMITTED] {relative.as_posix()}: no normalized admission root owns this path"
            )
        if stat.S_ISLNK(mode):
            errors.append(
                f"[SYMLINK] {relative.as_posix()}: examples must contain tracked regular files only"
            )
            continue
        if stat.S_ISDIR(mode):
            if tracked:
                errors.append(
                    f"[NONREGULAR] {relative.as_posix()}: tracked examples must be regular files"
                )
            continue
        if not stat.S_ISREG(mode):
            errors.append(
                f"[NONREGULAR] {relative.as_posix()}: examples must contain regular files only"
            )
            continue
        if admission is not None:
            file_counts[admission["path"]] += 1
    for admission in admissions:
        path = admission["path"]
        count = file_counts[path]
        if tracked and count == 0:
            errors.append(
                f"[LEDGER_DORMANT] {path}: tracked admission must own at least one regular file"
            )
        if release_surface:
            behavior = admission["release_behavior"]
            if behavior == "include" and count == 0:
                errors.append(
                    f"[RELEASE_INCLUDE] {path}: included admission is absent from release surface"
                )
            if behavior == "omit" and count != 0:
                errors.append(
                    f"[RELEASE_OMIT] {path}: omitted admission remains on release surface"
                )
    return errors


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--surface", choices=("tracked", "filesystem"), default="tracked"
    )
    parser.add_argument("--release-surface", action="store_true")
    parser.add_argument("--print-release-omissions", action="store_true")
    parser.add_argument(
        "--check-path",
        help="Check whether one prospective examples/** path has an admission root.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    root = args.root.resolve()
    admissions, errors = _load_ledger(root)
    ledger_valid = not errors
    if args.surface == "tracked":
        ledger_mode, ledger_mode_error = _tracked_git_mode(root, LEDGER)
        if ledger_mode_error is not None:
            errors.append(f"[LEDGER_TRACKING] {LEDGER.as_posix()}: {ledger_mode_error}")
        elif ledger_mode not in {"100644", "100755"}:
            errors.append(
                f"[LEDGER_TRACKING] {LEDGER.as_posix()}: Git mode must be 100644 or 100755, observed {ledger_mode}"
            )
    if args.check_path is not None:
        candidate = Path(args.check_path)
        if candidate.is_absolute():
            try:
                candidate = candidate.relative_to(root)
            except ValueError:
                errors.append(
                    f"[UNADMITTED] {args.check_path}: path is outside the repository"
                )
        candidate_text = candidate.as_posix()
        if (
            candidate.is_absolute()
            or "\\" in args.check_path
            or any((part in {"", ".", ".."} for part in candidate.parts))
            or (candidate_text != args.check_path.rstrip("/"))
        ):
            errors.append(
                f"[UNADMITTED] {args.check_path}: prospective path must be a normalized repository-relative POSIX path"
            )
        if not errors and (
            candidate.parts[:1] != ("examples",)
            or _owning_admission(candidate, admissions) is None
        ):
            errors.append(
                f"[UNADMITTED] {candidate.as_posix()}: no normalized admission root owns this path"
            )
    else:
        if args.surface == "tracked":
            paths, inventory_errors = _tracked_example_paths(root)
        else:
            paths, inventory_errors = _filesystem_example_paths(root)
        errors.extend(inventory_errors)
    if ledger_valid and args.check_path is None:
        errors.extend(
            _validate_surface(
                root,
                admissions,
                paths,
                tracked=args.surface == "tracked",
                release_surface=args.release_surface,
            )
        )
    if errors:
        print("Example admission validation failed:", file=sys.stderr)
        for error in sorted(set(errors)):
            print(f"- {error}", file=sys.stderr)
        return 1
    if args.check_path is not None:
        print(f"Example path admission passed: {args.check_path}")
    elif args.print_release_omissions:
        for admission in admissions:
            if admission["release_behavior"] == "omit":
                print(admission["path"])
    else:
        print(
            f"Example admission validation passed: admissions={len(admissions)} surface={args.surface}."
        )
    return 0
