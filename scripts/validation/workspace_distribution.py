#!/usr/bin/env python3
"""Hold the release template surface to its allowed distribution files."""

from __future__ import annotations

from pathlib import Path
import json
import os
import re
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/validation"))

from workspace_constants import ROOT  # noqa: E402
from workspace_examples import main as examples_main  # noqa: E402
from runtime_scan import validate_common_authority  # noqa: E402


_DISTRIBUTION_ALLOWED_FILES = (
    "docs/01.requirements/README.md",
    "docs/02.architecture/README.md",
    "docs/03.specs/README.md",
    "docs/05.operations/README.md",
    "docs/05.operations/incidents/README.md",
    "docs/90.references/README.md",
    "docs/90.references/audits/README.md",
    "docs/90.references/data/README.md",
    "docs/90.references/research/README.md",
    "docs/98.archive/README.md",
)


# The directories whose project content a release preview and a bootstrap
# reset remove, keeping only the skeleton READMEs above. Each collection is
# its own entry so the reset keeps the folder that governed documents name.
DISTRIBUTION_CONTENT_DIRS = (
    "docs/01.requirements",
    "docs/02.architecture/descriptions",
    "docs/02.architecture/decisions",
    "docs/03.specs",
    "docs/05.operations/guides",
    "docs/05.operations/incidents",
    "docs/05.operations/policies",
    "docs/05.operations/runbooks",
    "docs/90.references",
    "docs/98.archive",
)

# Maintainer-only bytes a generated skeleton must never carry: an absolute
# home path in any file, or a shared-memory runtime file. Spec Task files are
# already removed by DISTRIBUTION_CONTENT_DIRS.
_HOME_PATH = re.compile(rb"/(?:home|Users)/[A-Za-z0-9_.-]+/")
_MEMORY_RUNTIME = re.compile(
    r"(?:^|/)\.workspace-memory(?:/|$)|\.sqlite3(?:-journal)?$"
)

CHANGELOG_HEADING = re.compile(
    r"## \[v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?\] - "
    r"\d{4}-\d{2}-\d{2}"
)
CHANGELOG_SOURCE = re.compile(
    r"<!-- release-source: [0-9a-f]{40}; "
    r"previous-tag: (?:none|v[^ >]+) -->"
)


def _changelog_errors(path: Path) -> list[str]:
    """Check the visible versioned-release shape beyond native path admission."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return ["CHANGELOG.md cannot be read as UTF-8"]
    if len(lines) < 3 or lines[:2] != ["# Changelog", ""]:
        return ["CHANGELOG.md requires the canonical heading and blank line"]
    headings = [index for index, line in enumerate(lines) if line.startswith("## ")]
    if not headings:
        return ["CHANGELOG.md requires a versioned release section"]
    errors: list[str] = []
    if any(line.strip() for line in lines[2 : headings[0]]):
        errors.append("CHANGELOG.md has content before its first version")
    for index in headings:
        if not CHANGELOG_HEADING.fullmatch(lines[index]):
            errors.append(
                f"CHANGELOG.md has invalid version heading at line {index + 1}"
            )
        if index + 1 >= len(lines) or not CHANGELOG_SOURCE.fullmatch(lines[index + 1]):
            errors.append(f"CHANGELOG.md lacks source provenance at line {index + 2}")
    return errors


def distribution_stage_roots() -> tuple[str, ...]:
    """Return the stage directories the distribution scan reads."""

    return tuple(
        dict.fromkeys(
            "/".join(path.split("/")[:2]) for path in DISTRIBUTION_CONTENT_DIRS
        )
    )


def _distribution_files(root: Path) -> list[Path]:
    search_roots = [root / directory for directory in distribution_stage_roots()]
    files: list[Path] = []
    for search_root in search_roots:
        try:
            root_mode = search_root.lstat().st_mode
        except OSError:
            continue
        if not stat.S_ISDIR(root_mode):
            continue
        for current, directories, filenames in os.walk(search_root, followlinks=False):
            directories[:] = sorted(directories)
            for filename in sorted(filenames):
                candidate = Path(current) / filename
                try:
                    mode = candidate.lstat().st_mode
                except OSError:
                    continue
                if stat.S_ISREG(mode):
                    files.append(candidate)
    return files


def _carried_paths(root: Path) -> list[str]:
    """List the paths a release carries: tracked or not ignored in a checkout."""

    if (root / ".git").exists():
        # Ignored build caches such as `__pycache__` never ship, so only
        # tracked and committable untracked files are scanned.
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root,
            capture_output=True,
            check=True,
        ).stdout
        return sorted({os.fsdecode(item) for item in listed.split(b"\0") if item})
    paths: list[str] = []
    for current, directories, filenames in os.walk(root, followlinks=False):
        directories[:] = sorted(d for d in directories if d != ".git")
        for name in sorted(directories + filenames):
            paths.append((Path(current) / name).relative_to(root).as_posix())
    return paths


def _maintainer_content_errors(root: Path) -> list[str]:
    """Scan every carried file's path and bytes for maintainer-only content."""
    errors: list[str] = []
    try:
        carried = _carried_paths(root)
    except (OSError, subprocess.CalledProcessError) as error:
        return [f"Release skeleton file list cannot be read: {error}"]
    for relative in carried:
        if _MEMORY_RUNTIME.search(relative):
            errors.append(f"Shared-memory runtime path in release skeleton: {relative}")
        path = root / relative
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                continue
            data = path.read_bytes()
        except OSError as error:
            errors.append(f"Release skeleton file cannot be read: {error}")
            continue
        if _HOME_PATH.search(data):
            errors.append(f"Absolute home path in release skeleton: {relative}")
    return errors


def _template_distribution(mode: str) -> int:
    from project_template_identity import load_identity

    root = Path(os.environ.get("PROJECT_TEMPLATE_ROOT", ROOT)).resolve()
    print("=== Template Distribution Validation ===")
    try:
        if load_identity(root).workspace_mode != "template":
            raise ValueError("not a template workspace")
    except (OSError, TypeError, ValueError):
        print(
            "❌ Release-template distribution requires a valid template workspace identity."
        )
        return 1

    retirement_errors: list[str] = []
    validate_common_authority(retirement_errors, root=root)
    if retirement_errors:
        for error in retirement_errors:
            print(f"[DISTRIBUTION_RETIRED] {error}")
        return 1

    example_result = examples_main(
        ["--root", str(root), "--surface", "filesystem", "--release-surface"]
    )
    if example_result:
        return example_result
    branch_result = subprocess.run(
        ["git", "-C", str(root), "branch", "--show-current"],
        capture_output=True,
        text=True,
        check=False,
    )
    branch = branch_result.stdout.strip() if branch_result.returncode == 0 else ""
    if mode == "strict":
        print("ℹ️  Mode: strict. Forbidden project-content files fail validation.")
        warn_only = False
        registry_path = root / "docs/99.templates/registry.json"
        try:
            registry_data = json.loads(registry_path.read_text(encoding="utf-8"))
            controls = registry_data["lifecycle_controls"]
            if not isinstance(controls, dict):
                raise ValueError("lifecycle_controls is not an object")
        except (OSError, UnicodeError, ValueError, KeyError, TypeError) as error:
            print(f"❌ Release Registry cannot be read: {error}")
            return 1
        if "profile_migrations" in controls:
            print("❌ Release Registry retains development-only profile_migrations.")
            return 1
        if "spec_plan_authority_adoption" in controls:
            print(
                "❌ Release Registry retains development-only spec_plan_authority_adoption."
            )
            return 1
    elif mode == "warn-only":
        print(
            "ℹ️  Mode: warn-only. Forbidden project-content files are listed but do not fail."
        )
        warn_only = True
    elif branch != "main":
        print(
            f"ℹ️  Branch: '{branch}' (not 'main'). Forbidden-file check runs in "
            "warn-only mode."
        )
        print(
            "ℹ️  Skeleton README checks still enforced. Forbidden files will be "
            "listed but will not fail."
        )
        print()
        warn_only = True
    else:
        warn_only = False

    failures = 0
    contract_command = [
        sys.executable,
        str(root / "scripts/validation/documents.py"),
        "contracts",
        "--root",
        str(root),
        "--mode",
        "paths",
    ]
    for relative in _DISTRIBUTION_ALLOWED_FILES:
        readme = root / relative
        if not readme.is_file() or readme.is_symlink():
            print(f"  ❌ Missing release skeleton README: {relative}")
            failures += 1
        else:
            contract_command.extend(("--path", relative))
    # A versioned main release may carry its retained changelog at the root.
    # Admit that one file only through the current Registry contract; no
    # release-specific Markdown parser or broader project-content exception.
    changelog = root / "CHANGELOG.md"
    if mode == "strict" and (changelog.exists() or changelog.is_symlink()):
        if not changelog.is_file() or changelog.is_symlink():
            print("  ❌ Release changelog must be a regular file: CHANGELOG.md")
            failures += 1
        else:
            contract_command.extend(("--path", "CHANGELOG.md"))
            for error in _changelog_errors(changelog):
                print(f"  ❌ {error}")
                failures += 1
    if failures == 0:
        print(
            "Checking release-surface README documents through the canonical registry..."
        )
        failures += int(subprocess.run(contract_command, check=False).returncode != 0)

    allowed = set(_DISTRIBUTION_ALLOWED_FILES)
    forbidden_count = 0
    for path in _distribution_files(root):
        relative = path.relative_to(root).as_posix()
        if relative in allowed:
            continue
        if warn_only:
            print(f"  ⚠️  Would be forbidden on main: {relative}")
            forbidden_count += 1
        else:
            print(
                f"  ❌ Forbidden project-content document in release skeleton: {relative}"
            )
            failures += 1
    if not warn_only:
        from docs_inventory import validate_readme_identifiers

        # A README on this surface cites only what this surface still carries.
        for issue in validate_readme_identifiers(root):
            print(f"  ❌ {issue}")
            failures += 1
    if mode == "strict":
        for issue in _maintainer_content_errors(root):
            print(f"  ❌ {issue}")
            failures += 1
    if warn_only and forbidden_count:
        print()
        print(
            f"⚠️  {forbidden_count} file(s) would be forbidden in strict "
            "release-template mode."
        )
    if failures:
        print("❌ Template distribution validation failed.")
        return 1
    if warn_only:
        print(
            "✅ Skeleton README checks passed (warn-only mode; run with --strict "
            "for full enforcement)."
        )
    else:
        print("✅ Release skeleton contains only allowed README guides.")
    return 0


if __name__ == "__main__":
    # Shell callers read the release skeleton and its content directories here.
    listing = {
        "allowed-files": _DISTRIBUTION_ALLOWED_FILES,
        "content-dirs": DISTRIBUTION_CONTENT_DIRS,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in listing:
        raise SystemExit(f"usage: {sys.argv[0]} {{{'|'.join(listing)}}}")
    print("\n".join(listing[sys.argv[1]]))
