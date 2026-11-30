"""Project omitted nonsecret baseline findings into a release preview only."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

try:
    from .detect_secrets_policy import (
        load_strict_json_bytes,
        validate_baseline_contract,
    )
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from detect_secrets_policy import load_strict_json_bytes, validate_baseline_contract


_FINDING_KEYS = {
    "filename",
    "hashed_secret",
    "is_secret",
    "is_verified",
    "line_number",
    "type",
}
_HASH = re.compile(r"[0-9a-f]{40}\Z")


def _canonical_file(relative: object) -> bool:
    if not isinstance(relative, str) or not relative or relative.startswith("/"):
        return False
    if "\\" in relative or any(
        ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF or ord(char) == 127
        for char in relative
    ):
        return False
    return all(component not in {"", ".", ".."} for component in relative.split("/"))


def _regular_beneath(root: Path, relative: str) -> bool:
    cursor = root
    components = relative.split("/")
    for component in components[:-1]:
        cursor /= component
        try:
            if not stat.S_ISDIR(cursor.lstat().st_mode):
                return False
        except OSError:
            return False
    try:
        return stat.S_ISREG((cursor / components[-1]).lstat().st_mode)
    except OSError:
        return False


def _absent_beneath(root: Path, relative: str) -> bool:
    cursor = root
    for component in relative.split("/"):
        cursor /= component
        try:
            mode = cursor.lstat().st_mode
        except FileNotFoundError:
            return True
        except OSError:
            return False
        if stat.S_ISLNK(mode):
            return False
    return False


def _tracked_regular(root: Path, relative: str) -> bool:
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    try:
        result = subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "--no-optional-locks",
                "ls-files",
                "--stage",
                "-z",
                "--",
                relative,
            ],
            env=environment,
            capture_output=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if result.returncode:
        return False
    records = [record for record in result.stdout.split(b"\0") if record]
    if len(records) != 1:
        return False
    try:
        metadata, name = records[0].split(b"\t", 1)
        mode, _oid, stage = metadata.split(b" ", 2)
    except ValueError:
        return False
    return (
        name == os.fsencode(relative)
        and mode in {b"100644", b"100755"}
        and stage == b"0"
        and _regular_beneath(root, relative)
    )


def _nonsecret_finding(record: object, relative: str) -> bool:
    return bool(
        isinstance(record, dict)
        and set(record) == _FINDING_KEYS
        and record["filename"] == relative
        and isinstance(record["hashed_secret"], str)
        and _HASH.fullmatch(record["hashed_secret"])
        and isinstance(record["type"], str)
        and record["type"].strip()
        and type(record["line_number"]) is int
        and record["line_number"] > 0
        and type(record["is_verified"]) is bool
        and record["is_secret"] is False
    )


def project_release_secret_baseline(
    source_root: Path, preview_root: Path, omitted_paths: set[str]
) -> int:
    """Remove only proven omitted, nonsecret findings from the copied preview."""
    if (
        type(omitted_paths) is not set
        or any(not _canonical_file(path) for path in omitted_paths)
        or source_root.is_symlink()
        or preview_root.is_symlink()
        or source_root.resolve() == preview_root.resolve()
        or not source_root.is_dir()
        or not preview_root.is_dir()
        or not _tracked_regular(source_root, ".secrets.baseline")
        or not _regular_beneath(preview_root, ".secrets.baseline")
    ):
        raise ValueError("release baseline projection input is unsafe")

    source_baseline = source_root / ".secrets.baseline"
    preview_baseline = preview_root / ".secrets.baseline"
    try:
        source_bytes = source_baseline.read_bytes()
        if preview_baseline.read_bytes() != source_bytes:
            raise ValueError
        payload = load_strict_json_bytes(source_bytes)
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError):
        raise ValueError("release baseline source or copy is invalid") from None

    if not isinstance(payload, dict) or not isinstance(payload.get("results"), dict):
        raise ValueError("release baseline results shape is invalid")
    projected = {**payload, "results": {}}
    if validate_baseline_contract(projected):
        raise ValueError("release baseline configuration is invalid")

    count = 0
    for relative, findings in payload["results"].items():
        if (
            not _canonical_file(relative)
            or relative not in omitted_paths
            or not _tracked_regular(source_root, relative)
            or not _absent_beneath(preview_root, relative)
            or not isinstance(findings, list)
            or not findings
            or any(not _nonsecret_finding(item, relative) for item in findings)
        ):
            raise ValueError("release baseline has an unprojectable finding")
        count += len(findings)

    if count:
        content = (json.dumps(projected, indent=2, ensure_ascii=False) + "\n").encode(
            "utf-8"
        )
        temporary: Path | None = None
        try:
            mode = stat.S_IMODE(preview_baseline.stat().st_mode)
            with tempfile.NamedTemporaryFile(
                mode="wb", prefix=".secrets.baseline.", dir=preview_root, delete=False
            ) as handle:
                temporary = Path(handle.name)
                os.fchmod(handle.fileno(), mode)
                handle.write(content)
            os.replace(temporary, preview_baseline)
        except OSError:
            raise ValueError("release baseline preview cannot be projected") from None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return count
