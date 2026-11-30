#!/usr/bin/env python3
"""Own dependency provenance and repository secret validation."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/lib"))

from detect_secrets_policy import (  # noqa: E402
    DETECT_SECRETS_EXCLUDE,
    DETECT_SECRETS_VERSION,
    STANDALONE_SECRET_SCAN_EXCLUDE,
    load_strict_json_bytes,
    validate_baseline_contract,
)
from diagnostic_secrets import redact_repository_path  # noqa: E402
from stack_discovery import is_excluded  # noqa: E402


CommandRunner = Callable[..., subprocess.CompletedProcess[str]]
ToolLookup = Callable[[str], str | None]
FileInventory = Callable[[Path], list[str]]

AUDIT_TIMEOUT_SECONDS = 300.0
SECRET_TIMEOUT_SECONDS = 600.0
DEPENDENCY_NODE_NAMES = frozenset(
    {
        "package.json",
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "requirements.txt",
        "pyproject.toml",
    }
)


def _run_audit_command(
    command: list[str],
    *,
    cwd: Path | None = None,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        check=False,
        text=True,
        timeout=timeout,
    )


def _run_secret_command(
    command: list[str],
    *,
    cwd: Path | None = None,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        check=False,
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def _repo_relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix() or "."


def _display_path(relative: str) -> str:
    return redact_repository_path(relative)


def _resolved_tool(tool: str, tool_lookup: ToolLookup) -> str | None:
    candidate = tool_lookup(tool)
    if candidate is None:
        return None
    path = Path(candidate)
    if not path.is_absolute():
        return None
    try:
        resolved = path.resolve(strict=True)
        metadata = resolved.stat()
    except OSError:
        return None
    if not stat.S_ISREG(metadata.st_mode) or not os.access(resolved, os.X_OK):
        return None
    return str(resolved)


def _regular_single_link_node(path: Path, root: Path) -> bool:
    try:
        metadata = path.lstat()
        resolved = path.resolve(strict=True)
    except OSError:
        return False
    return (
        stat.S_ISREG(metadata.st_mode)
        and not stat.S_ISLNK(metadata.st_mode)
        and metadata.st_nlink == 1
        and resolved == path.absolute()
        and resolved.is_relative_to(root)
    )


def _dependency_nodes(root: Path) -> tuple[dict[str, list[Path]], list[str]]:
    nodes: dict[str, list[Path]] = {name: [] for name in DEPENDENCY_NODE_NAMES}
    errors: list[str] = []
    try:
        candidates = sorted(
            path
            for path in root.rglob("*")
            if path.name in DEPENDENCY_NODE_NAMES and not is_excluded(path, root)
        )
    except OSError:
        return nodes, ["[DEPENDENCY_PATH] dependency manifest discovery failed"]
    for path in candidates:
        relative = _repo_relative(path, root)
        if not _regular_single_link_node(path, root):
            errors.append(
                f"[DEPENDENCY_PATH] {_display_path(relative)}: "
                "regular single-link file required"
            )
            continue
        nodes[path.name].append(path)
    return nodes, sorted(set(errors))


def _package_manager(package_root: Path, nodes: dict[str, list[Path]]) -> str | None:
    for lockfile, manager in (
        ("package-lock.json", "npm"),
        ("pnpm-lock.yaml", "pnpm"),
        ("yarn.lock", "yarn"),
    ):
        if package_root / lockfile in nodes[lockfile]:
            return manager
    return None


def _execute_audit(
    command: list[str],
    *,
    cwd: Path | None,
    command_runner: CommandRunner,
) -> tuple[bool, bool]:
    try:
        result = command_runner(
            command,
            cwd=cwd,
            timeout=AUDIT_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return False, True
    except OSError:
        return False, False
    return result.returncode == 0, False


def run_dependency_audit(
    *,
    root: Path = ROOT,
    command_runner: CommandRunner = _run_audit_command,
    tool_lookup: ToolLookup = shutil.which,
    environment: Mapping[str, str] | None = None,
) -> int:
    """Audit active dependency manifests with the established tool semantics."""
    root = root.resolve()
    environment = os.environ if environment is None else environment
    failures = 0
    nodes, node_errors = _dependency_nodes(root)

    print("=== Dependency Security Audit ===")
    if node_errors:
        for error in node_errors:
            print(f"  ❌ FAIL: {error}")
        print()
        print(f"❌ Dependency audit FAILED with {len(node_errors)} issues.")
        return 1

    print("[ Audit 1 ] JavaScript dependencies...")
    js_audit_count = 0
    for package_json in nodes["package.json"]:
        package_root = package_json.parent
        package_relative = _display_path(_repo_relative(package_root, root))
        package_path = _display_path(_repo_relative(package_json, root))
        manager = _package_manager(package_root, nodes)
        if manager is None:
            print(f"  ❌ FAIL: {package_path} exists without a supported lockfile.")
            failures += 1
            continue
        js_audit_count += 1

        if manager == "npm":
            executable = _resolved_tool("npm", tool_lookup)
            if executable is None:
                print(f"  ❌ FAIL: npm is required to audit {package_relative}.")
                failures += 1
                continue
            command = [executable, "audit", "--audit-level=high"]
        else:
            executable = _resolved_tool("corepack", tool_lookup)
            if executable is None:
                print(
                    f"  ❌ FAIL: corepack is required to audit {package_relative} "
                    f"with {manager}."
                )
                failures += 1
                continue
            if manager == "pnpm":
                command = [
                    executable,
                    "pnpm",
                    "audit",
                    "--audit-level",
                    "high",
                ]
            else:
                command = [
                    executable,
                    "yarn",
                    "npm",
                    "audit",
                    "--severity",
                    "high",
                ]

        passed, timed_out = _execute_audit(
            command,
            cwd=package_root,
            command_runner=command_runner,
        )
        if passed:
            print(f"  ✅ JavaScript security audit: OK for {package_relative}")
        elif timed_out:
            print(f"  ❌ FAIL: Dependency audit timed out for {package_relative}.")
            failures += 1
        else:
            print(
                "  ❌ FAIL: High-severity vulnerabilities found in "
                f"{package_relative} dependencies."
            )
            failures += 1
    if js_audit_count == 0:
        print("  ✅ JavaScript audit: not required; no active package manifests.")

    print("[ Audit 2 ] Python (pip) dependencies...")
    pip_audit = _resolved_tool("pip-audit", tool_lookup)
    ci = environment.get("CI", "false") == "true"
    python_audit_count = 0
    for requirements_file in nodes["requirements.txt"]:
        python_audit_count += 1
        relative = _display_path(_repo_relative(requirements_file, root))
        if pip_audit is not None:
            passed, timed_out = _execute_audit(
                [pip_audit, "-r", str(requirements_file)],
                cwd=None,
                command_runner=command_runner,
            )
            if passed:
                print(f"  ✅ Python security audit: OK for {relative}")
            elif timed_out:
                print(f"  ❌ FAIL: Python audit timed out for {relative}.")
                failures += 1
            else:
                print(f"  ❌ FAIL: Vulnerabilities found in {relative}.")
                failures += 1
        else:
            if ci:
                print(f"  ❌ FAIL: pip-audit is required in CI for {relative}.")
            else:
                print(
                    f"  ❌ FAIL: pip-audit is unavailable and required to audit {relative}."
                )
            failures += 1

    pyproject_count = 0
    for pyproject_file in nodes["pyproject.toml"]:
        pyproject_count += 1
        relative = _display_path(_repo_relative(pyproject_file, root))
        if pip_audit is not None:
            passed, timed_out = _execute_audit(
                [pip_audit, str(pyproject_file.parent)],
                cwd=None,
                command_runner=command_runner,
            )
            if passed:
                print(f"  ✅ Python project audit: OK for {relative}")
            elif timed_out:
                print(f"  ❌ FAIL: Python project audit timed out for {relative}.")
                failures += 1
            else:
                print(f"  ❌ FAIL: Vulnerabilities found for {relative}.")
                failures += 1
        else:
            if ci:
                print(f"  ❌ FAIL: pip-audit is required in CI for {relative}.")
            else:
                print(
                    f"  ❌ FAIL: pip-audit is unavailable and required to audit {relative}."
                )
            failures += 1
    if python_audit_count == 0 and pyproject_count == 0:
        print("  ✅ Python audit: not required; no active Python dependency manifests.")

    print()
    if failures:
        print(f"❌ Dependency audit FAILED with {failures} issues.")
        return 1
    print("✅ All dependency audits passed.")
    return 0


def _git_file_inventory(root: Path) -> list[str]:
    git = _resolved_tool("git", shutil.which)
    if git is None:
        raise OSError("git inventory tool unavailable")
    result = subprocess.run(
        [git, "-C", str(root), "ls-files", "-co", "--exclude-standard", "-z"],
        check=False,
        capture_output=True,
        timeout=SECRET_TIMEOUT_SECONDS,
    )
    if result.returncode != 0:
        raise OSError("git inventory failed")
    deleted = subprocess.run(
        [git, "-C", str(root), "ls-files", "--deleted", "-z"],
        check=False,
        capture_output=True,
        timeout=SECRET_TIMEOUT_SECONDS,
    )
    if deleted.returncode != 0:
        raise OSError("git deleted-file inventory failed")
    try:
        entries = result.stdout.decode("utf-8").split("\0")
        deleted_entries = set(deleted.stdout.decode("utf-8").split("\0"))
    except UnicodeDecodeError as error:
        raise OSError("git inventory is not valid UTF-8") from error
    return sorted(
        {entry for entry in entries if entry and entry not in deleted_entries}
    )


def _valid_relative_path(relative: str) -> PurePosixPath | None:
    pure = PurePosixPath(relative)
    if (
        pure.is_absolute()
        or ".." in pure.parts
        or pure.as_posix() != relative
        or not pure.parts
        or any(ord(character) < 32 or ord(character) == 127 for character in relative)
    ):
        return None
    return pure


def _safe_inventory(root: Path, entries: Sequence[str]) -> tuple[list[str], list[str]]:
    files: list[str] = []
    errors: list[str] = []
    generated_exclude = re.compile(STANDALONE_SECRET_SCAN_EXCLUDE)
    for relative in entries:
        if generated_exclude.search(relative):
            continue
        pure = _valid_relative_path(relative)
        if pure is None:
            errors.append("[SECRET_SCAN_PATH] unsafe repository path")
            continue
        target = root.joinpath(*pure.parts)
        if not _regular_single_link_node(target, root):
            errors.append(
                f"[SECRET_SCAN_PATH] {_display_path(relative)}: "
                "regular single-link file required"
            )
            continue
        files.append(relative)
    return files, sorted(set(errors))


def _stable_signature(metadata: os.stat_result) -> tuple[int, ...]:
    return (
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_mode,
        metadata.st_nlink,
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def _secure_read_relative(root: Path, relative: str) -> bytes:
    pure = _valid_relative_path(relative)
    if pure is None:
        raise OSError("unsafe repository path")
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | nofollow
    file_flags = os.O_RDONLY | os.O_NONBLOCK | nofollow
    root_fd = os.open(root, directory_flags)
    directory_fd = root_fd
    opened_directories: list[int] = []
    file_fd: int | None = None
    try:
        for part in pure.parts[:-1]:
            next_fd = os.open(part, directory_flags, dir_fd=directory_fd)
            opened_directories.append(next_fd)
            directory_fd = next_fd
        file_fd = os.open(pure.parts[-1], file_flags, dir_fd=directory_fd)
        before = os.fstat(file_fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise OSError("regular single-link file required")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(file_fd, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(file_fd)
        raw = b"".join(chunks)
        if (
            _stable_signature(before) != _stable_signature(after)
            or len(raw) != after.st_size
        ):
            raise OSError("repository file changed during snapshot")
        return raw
    finally:
        if file_fd is not None:
            os.close(file_fd)
        for opened in reversed(opened_directories):
            os.close(opened)
        os.close(root_fd)


def _finding_paths(stdout: str, allowed_files: set[str]) -> list[str] | None:
    try:
        payload = load_strict_json_bytes(stdout.encode("utf-8"))
    except (UnicodeEncodeError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, dict):
        return None
    paths: list[str] = []
    for path, findings in results.items():
        if not isinstance(path, str) or path not in allowed_files:
            return None
        if not isinstance(findings, list) or not findings:
            return None
        paths.append(path)
    return sorted(set(paths))


def _prepare_snapshot_repository(snapshot: Path, tool_lookup: ToolLookup) -> bool:
    git = _resolved_tool("git", tool_lookup)
    if git is None:
        return False
    for command in (
        [git, "init", "--quiet", str(snapshot)],
        [git, "-C", str(snapshot), "add", "--", ".secrets.baseline"],
    ):
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=SECRET_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        if result.returncode != 0:
            return False
    return True


def run_secret_scan(
    *,
    root: Path = ROOT,
    command_runner: CommandRunner = _run_secret_command,
    tool_lookup: ToolLookup = shutil.which,
    file_inventory: FileInventory = _git_file_inventory,
) -> int:
    """Run the governed scanner against a stable repository snapshot."""
    root = root.resolve()
    tool = _resolved_tool("detect-secrets-hook", tool_lookup)
    if tool is None:
        print("[SECRET_SCAN_TOOL] detect-secrets-hook 1.5.0 is required")
        return 2
    try:
        version = command_runner(
            [tool, "--version"],
            cwd=root,
            timeout=SECRET_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        print("[SECRET_SCAN_TOOL] detect-secrets-hook execution timed out")
        return 2
    except OSError:
        print("[SECRET_SCAN_TOOL] detect-secrets-hook 1.5.0 is required")
        return 2
    if version.returncode != 0 or version.stdout.strip() != DETECT_SECRETS_VERSION:
        print("[SECRET_SCAN_TOOL] detect-secrets-hook 1.5.0 is required")
        return 2

    try:
        baseline_bytes = _secure_read_relative(root, ".secrets.baseline")
        baseline_payload = load_strict_json_bytes(baseline_bytes)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        print("[SECRET_SCAN_POLICY] .secrets.baseline is missing or invalid")
        return 2
    baseline_errors = validate_baseline_contract(baseline_payload)
    if baseline_errors:
        print(
            "[SECRET_SCAN_POLICY] baseline configuration is invalid "
            "or contains allowlisted results"
        )
        return 2
    snapshots = {".secrets.baseline": baseline_bytes}

    try:
        candidates = file_inventory(root)
    except (OSError, subprocess.TimeoutExpired):
        print("[SECRET_SCAN_INVENTORY] repository file inventory failed")
        return 2
    files, inventory_errors = _safe_inventory(root, candidates)
    if inventory_errors:
        for error in inventory_errors:
            print(error)
        return 1

    with tempfile.TemporaryDirectory(prefix="project-template-secret-scan-") as temp:
        snapshot = Path(temp) / "repo"
        snapshot.mkdir()
        snapshot_errors: list[str] = []
        for relative in files:
            raw = snapshots.get(relative)
            if raw is None:
                try:
                    raw = _secure_read_relative(root, relative)
                except OSError:
                    snapshot_errors.append(
                        f"[SECRET_SCAN_PATH] {_display_path(relative)}: "
                        "stable regular single-link snapshot required"
                    )
                    continue
                snapshots[relative] = raw
            target = snapshot.joinpath(*PurePosixPath(relative).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        if snapshot_errors:
            for error in sorted(set(snapshot_errors)):
                print(error)
            return 1
        temporary_baseline = snapshot / ".secrets.baseline"
        temporary_baseline.write_bytes(baseline_bytes)
        if not _prepare_snapshot_repository(snapshot, tool_lookup):
            print("[SECRET_SCAN_SNAPSHOT] temporary repository setup failed")
            return 2
        command = [
            tool,
            "--json",
            "--baseline",
            ".secrets.baseline",
            "--exclude-files",
            DETECT_SECRETS_EXCLUDE,
            "--",
            *files,
        ]
        try:
            result = command_runner(
                command,
                cwd=snapshot,
                timeout=SECRET_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            print("[SECRET_SCAN_TOOL] detect-secrets-hook execution timed out")
            return 2
        except OSError:
            print("[SECRET_SCAN_TOOL] detect-secrets-hook execution failed")
            return 2

    if result.returncode == 0:
        print(f"Secret scan passed ({len(files)} repository files).")
        return 0
    if result.returncode == 1:
        paths = _finding_paths(result.stdout, set(files))
        if paths is None:
            print("[SECRET_SCAN_OUTPUT] scanner returned invalid redacted results")
            return 2
        print("Secret scan failed:")
        for path in paths:
            print(f"- [SECRET_SCAN] {_display_path(path)}: potential secret detected")
        return 1
    if result.returncode == 3:
        print("[SECRET_SCAN_BASELINE] governed baseline locations require refresh")
        return 1
    print("[SECRET_SCAN_TOOL] detect-secrets-hook execution failed")
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("dependency-audit")
    commands.add_parser("secret-scan")
    arguments = parser.parse_args(argv)
    if arguments.command == "dependency-audit":
        return run_dependency_audit()
    if arguments.command == "secret-scan":
        return run_secret_scan()
    parser.error(f"unknown command: {arguments.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
