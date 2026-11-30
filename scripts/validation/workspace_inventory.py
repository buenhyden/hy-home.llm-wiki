#!/usr/bin/env python3
"""Hold every tracked script to one inventory row and one retention basis."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = ROOT / "scripts"
README = SCRIPTS_DIR / "README.md"
WS = SCRIPTS_DIR / "ws.sh"
MAX_SCRIPT_LINES = 800
# A file over the limit is named here with the reason it is still one file.
# The check reads this map in both directions: an unlisted file over the limit
# fails, and a listed file that no longer exceeds the limit fails too, so a
# resolved entry is removed rather than left as a standing permission.
SCRIPT_SIZE_EXCEPTIONS: dict[str, str] = {
    "scripts/validation/workspace_python_statements.py": (
        "one statement-kind dispatch whose branches share the walker's "
        "accumulated state; dividing it would rewrite control flow"
    ),
    "scripts/validation/profiles.py": (
        "the canonical leaf registry and the execution form of each leaf; "
        "separating them would put a leaf's declaration and its adapter under "
        "two owners"
    ),
}
FORBIDDEN_ACTIVE_COMMANDS = {
    "architect",
    "autopilot",
    "compactor",
    "cost",
    "fix",
    "monitor",
    "package",
    "pipeline",
    "project-scaffold",
    "propose",
    "quality",
    "scaffold",
}
ENV_FORBIDDEN_PATTERNS = {
    "\\bcp\\b[^\\n]*\\.env": "ws setup must not copy or create .env files",
    ">>\\s*[^\\n]*\\.env": "ws setup must not append to .env files",
    "(?<!>)>\\s*[^\\n]*\\.env": "ws setup must not redirect output into .env files",
    "\\btee\\b[^\\n]*\\.env": "ws setup must not write .env files through tee",
    "\\bsed\\b[^\\n]*-i[^\\n]*\\.env": "ws setup must not edit .env files in place",
    "\\bmv\\b[^\\n]*\\.env": "ws setup must not move or replace .env files",
}
DOC_PATHS = [
    ROOT / "AGENTS.md",
    ROOT / "CLAUDE.md",
    ROOT / ".claude",
    ROOT / ".codex",
    ROOT / ".agents",
    ROOT / "docs/05.operations",
    ROOT / "docs/90.references",
]


def _ws_help_commands(text: str) -> set[str]:
    return set(re.findall('echo "  ([a-z][a-z0-9-]*)\\s+-', text))


def _ws_case_commands(text: str) -> set[str]:
    commands = set(re.findall("^\\s{2}([a-z][a-z0-9-]*)\\)", text, re.MULTILINE))
    commands.add("help")
    return commands


VALID_STATUSES = {
    "active-ws",
    "active-ci",
    "active-direct",
    "reserved-direct",
    "optional-example",
}
RETENTION_MARKERS = {
    "ws consumer",
    "ci consumer",
    "documented direct governance use",
    "reserved direct use",
    "derived-project conditional value",
}
REQUIRED_STATUS_MARKERS = {
    "active-ws": "ws consumer",
    "active-ci": "ci consumer",
    "active-direct": "documented direct governance use",
    "reserved-direct": "reserved direct use",
}
DIRECT_PURPOSE_PATTERN = re.compile("\\bdirect (command|helper)\\b", re.IGNORECASE)


def _inventory_rows(text: str) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for line in text.splitlines():
        match = re.match(
            "\\|\\s*([^|]+?)\\s*\\|\\s*`([^`]+)`\\s*\\|\\s*([^|]+?)\\s*\\|", line
        )
        if match:
            status = match.group(1).strip()
            script = match.group(2).strip()
            purpose = match.group(3).strip()
            if status in VALID_STATUSES:
                rows.append((status, script, purpose))
    return rows


def _retention_markers(purpose: str) -> set[str]:
    purpose_lower = purpose.lower()
    return {marker for marker in RETENTION_MARKERS if marker in purpose_lower}


def _direct_command_scripts(text: str) -> set[str]:
    match = re.search(
        r"^#{2,3} Direct Commands\n(?P<body>.*?)(?=^#{1,3} |\Z)", text, re.M | re.S
    )
    if not match:
        return set()
    return set(
        re.findall("`(?:bash|python3)\\s+scripts/([^`\\s]+)", match.group("body"))
    )


def _script_files() -> set[str]:
    return {
        child.relative_to(SCRIPTS_DIR).as_posix()
        for child in SCRIPTS_DIR.rglob("*")
        if child.is_file()
        and child.suffix in {".sh", ".py"}
        and ("__pycache__" not in child.parts)
    }


def _tracked_generated_script_artifacts() -> list[str]:
    result = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "scripts"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return []
    return sorted(
        (
            path
            for path in result.stdout.splitlines()
            if "/__pycache__/" in path or path.endswith((".pyc", ".pyo"))
        )
    )


def _script_references(text: str, actual_scripts: set[str]) -> set[str]:
    refs: set[str] = set()
    for script in actual_scripts:
        if script == "ws.sh":
            continue
        if script in text or f"scripts/{script}" in text:
            refs.add(script)
            continue
        path = Path(script)
        if path.suffix == ".py":
            module = path.stem
            if re.search(
                f"\\bfrom\\s+{re.escape(module)}\\s+import\\b", text
            ) or re.search(f"\\bimport\\s+{re.escape(module)}\\b", text):
                refs.add(script)
    return refs | _discovered_test_scripts(text, actual_scripts)


def _discovered_test_scripts(text: str, actual_scripts: set[str]) -> set[str]:
    """Return the scripts a `unittest discover` command in `text` executes.

    Discovery reaches a file through its directory, so a caller that only
    matches literal file paths reports every discovered test as unreachable.
    """

    found: set[str] = set()
    for match in re.finditer(
        r'"--start-directory",\s*"(scripts/[^"]+)",'
        r'.*?"--pattern",\s*"([^"]+)"',
        text,
        re.S,
    ):
        start = ROOT / match.group(1)
        if not start.is_dir():
            continue
        for path in start.rglob(match.group(2)):
            if "__pycache__" in path.parts or not path.is_file():
                continue
            relative = path.relative_to(SCRIPTS_DIR).as_posix()
            if relative in actual_scripts:
                found.add(relative)
    return found


def _active_ws_consumers(ws_text: str, actual_scripts: set[str]) -> set[str]:
    consumers = {"ws.sh"} | _script_references(ws_text, actual_scripts)
    changed = True
    while changed:
        changed = False
        for script in sorted(consumers):
            script_path = SCRIPTS_DIR / script
            if not script_path.exists():
                continue
            refs = _script_references(
                script_path.read_text(encoding="utf-8", errors="ignore"), actual_scripts
            )
            new_refs = refs - consumers
            if new_refs:
                consumers.update(new_refs)
                changed = True
    return consumers


def _active_ci_consumers(github_text: str, actual_scripts: set[str]) -> set[str]:
    consumers = _script_references(github_text, actual_scripts)
    changed = True
    while changed:
        changed = False
        for script in sorted(consumers):
            script_path = SCRIPTS_DIR / script
            if not script_path.exists():
                continue
            refs = _script_references(
                script_path.read_text(encoding="utf-8", errors="ignore"), actual_scripts
            )
            new_refs = refs - consumers
            if new_refs:
                consumers.update(new_refs)
                changed = True
    return consumers


def _iter_text_files(path: Path):
    if path.is_file():
        yield path
        return
    for child in path.rglob("*"):
        if child.is_file() and child.suffix in {
            ".md",
            ".sh",
            ".py",
            ".json",
            ".yaml",
            ".yml",
        }:
            yield child


def _scannable_text(text_file: Path) -> str:
    """Skip this validator's own file, whose text is the rules it enforces."""

    if text_file.resolve() == Path(__file__).resolve():
        return ""
    return text_file.read_text(encoding="utf-8", errors="ignore")


def _script_size_errors() -> list[str]:
    """Hold every tracked Python script to the declared size limit.

    The limit was prose for long enough that four files had already passed it
    while the surface named one exception, so the rule is read from the same
    place that enforces it.
    """

    errors: list[str] = []
    seen: set[str] = set()
    # `_script_files()` yields paths relative to `scripts/`; the map above is
    # keyed from the repository root so a reader can find the file it names.
    for member in sorted(_script_files()):
        if not member.endswith(".py"):
            continue
        relative = f"scripts/{member}"
        path = SCRIPTS_DIR / member
        try:
            lines = len(path.read_text(encoding="utf-8").splitlines())
        except OSError:
            errors.append(f"{relative}: script could not be read for its size")
            continue
        over = lines > MAX_SCRIPT_LINES
        listed = relative in SCRIPT_SIZE_EXCEPTIONS
        if listed:
            seen.add(relative)
        if over and not listed:
            errors.append(
                f"{relative}: {lines} lines exceeds the {MAX_SCRIPT_LINES}-line "
                "limit and names no reason"
            )
        if listed and not over:
            errors.append(
                f"{relative}: {lines} lines no longer exceeds the "
                f"{MAX_SCRIPT_LINES}-line limit; remove its recorded exception"
            )
    for relative in sorted(set(SCRIPT_SIZE_EXCEPTIONS) - seen):
        errors.append(f"{relative}: a recorded size exception names no tracked script")
    return errors


def main() -> int:
    errors: list[str] = []
    readme_text = README.read_text(encoding="utf-8")
    ws_text = WS.read_text(encoding="utf-8")
    dispatch_text = (SCRIPTS_DIR / "harness/dispatch-subagent.sh").read_text(
        encoding="utf-8", errors="ignore"
    )
    setup_text = (SCRIPTS_DIR / "setup/setup-environment.sh").read_text(
        encoding="utf-8", errors="ignore"
    )
    github_text = "\n".join(
        (
            path.read_text(encoding="utf-8", errors="ignore")
            for path in (ROOT / ".github").rglob("*")
            if path.is_file()
            and path.suffix in {".md", ".sh", ".py", ".json", ".yaml", ".yml", ""}
        )
    )
    help_commands = _ws_help_commands(ws_text)
    case_commands = _ws_case_commands(ws_text)
    if help_commands != case_commands:
        errors.append(
            "scripts/ws.sh help/case command drift: "
            f"help={sorted(help_commands)}, case={sorted(case_commands)}"
        )
    active_ws_commands = help_commands & case_commands
    forbidden_exposed = (help_commands | case_commands) & FORBIDDEN_ACTIVE_COMMANDS
    if forbidden_exposed:
        errors.append(f"forbidden ws commands exposed: {sorted(forbidden_exposed)}")
    rows = _inventory_rows(readme_text)
    direct_commands = _direct_command_scripts(readme_text)
    if not rows:
        errors.append("scripts/README.md does not contain a validated script inventory")
    for status in sorted(VALID_STATUSES):
        if status not in readme_text:
            errors.append(
                f"scripts/README.md does not document `{status}` script retention"
            )
    direct_inventory = {
        script for status, script, _purpose in rows if status != "optional-example"
    }
    actual_scripts = _script_files()
    ws_consumers = _active_ws_consumers(ws_text, actual_scripts)
    ci_consumers = _active_ci_consumers(github_text, actual_scripts)
    missing_inventory = actual_scripts - direct_inventory
    stale_inventory = direct_inventory - actual_scripts
    unexpected_root_scripts = {
        script
        for script in actual_scripts
        if "/" not in script and script not in {"ws.sh"}
    }
    if missing_inventory:
        errors.append(
            f"scripts missing from scripts/README.md inventory: {sorted(missing_inventory)}"
        )
    if stale_inventory:
        errors.append(
            f"scripts/README.md lists removed scripts: {sorted(stale_inventory)}"
        )
    if unexpected_root_scripts:
        errors.append(
            f"root scripts/ may contain only ws.sh and README.md; move these scripts into a purpose folder: {sorted(unexpected_root_scripts)}"
        )
    generated_artifacts = _tracked_generated_script_artifacts()
    if generated_artifacts:
        errors.append(
            f"tracked generated Python cache artifacts must not live under scripts/: {generated_artifacts}"
        )
    nested_script_basenames = {
        Path(script).name for script in actual_scripts if "/" in script
    }
    seen_scripts: set[str] = set()
    for status, script, purpose in rows:
        if script in seen_scripts:
            errors.append(f"scripts/README.md lists duplicate script `{script}`")
        seen_scripts.add(script)
        markers = _retention_markers(purpose)
        if status in REQUIRED_STATUS_MARKERS and (not markers):
            errors.append(
                f"scripts/README.md lists `{script}` without a `Basis:` retention marker"
            )
        required_marker = REQUIRED_STATUS_MARKERS.get(status)
        if required_marker and required_marker not in markers:
            errors.append(
                f"scripts/README.md lists `{script}` as {status} without `Basis: {required_marker}`"
            )
        if status == "active-direct" and (not DIRECT_PURPOSE_PATTERN.search(purpose)):
            errors.append(
                f"scripts/README.md lists `{script}` as active-direct without a concrete direct-command purpose"
            )
        script_path = SCRIPTS_DIR / script
        if status != "optional-example" and (not script_path.exists()):
            errors.append(f"scripts/README.md lists missing {status} script `{script}`")
            continue
        if status == "active-ws" and script not in ws_consumers:
            errors.append(
                f"scripts/README.md lists `{script}` as active-ws but scripts/ws.sh does not invoke it"
            )
        if status == "active-ci" and script not in ci_consumers:
            errors.append(
                f"scripts/README.md lists `{script}` as active-ci but .github/** does not invoke it directly or through a tracked script consumer"
            )
        if status == "active-direct" and script not in direct_commands:
            errors.append(
                f"scripts/README.md lists `{script}` as active-direct without a Direct Commands entry"
            )
        if status == "reserved-direct" and (not purpose.startswith("Reserved")):
            errors.append(
                f"scripts/README.md lists `{script}` as reserved-direct without a Reserved purpose"
            )
        if status == "optional-example":
            if script.startswith("examples/"):
                if not (ROOT / script).exists():
                    errors.append(f"optional example script `{script}` is missing")
                if script in ws_text or script in github_text:
                    errors.append(
                        f"optional example script `{script}` is required by active automation"
                    )
            elif (SCRIPTS_DIR / script).exists():
                errors.append(
                    f"optional-example `{script}` must not live in active scripts/"
                )
    active_script_refs = []
    for path in [ROOT / ".github", ROOT / "scripts", ROOT / "README.md", *DOC_PATHS]:
        if not path.exists():
            continue
        for text_file in _iter_text_files(path):
            text = _scannable_text(text_file)
            for root_script_ref in re.findall(
                "\\bscripts/([A-Za-z0-9_.-]+\\.(?:sh|py))", text
            ):
                if root_script_ref in nested_script_basenames:
                    active_script_refs.append(
                        f"{text_file.relative_to(ROOT)} references stale root script path `scripts/{root_script_ref}`"
                    )
            for command in re.findall("\\bws\\s+([a-z][a-z0-9-]*)", text):
                if command not in active_ws_commands and command not in {
                    "command",
                    "consumer",
                }:
                    errors.append(
                        f"{text_file.relative_to(ROOT)} references inactive `ws {command}`"
                    )
    errors.extend(active_script_refs)
    forbidden_dispatch_patterns = {
        "git checkout -b": "dispatch must not create branches",
        "".join(
            ("file", "://")
        ): "dispatch must not emit machine-specific absolute links",
        "s/<string>": "dispatch must not broad-replace template placeholders",
        "sed -i": "dispatch must not mutate task files",
        'cp "$TEMPLATE_FILE"': "dispatch must not scaffold authoritative task documents",
    }
    for pattern, reason in forbidden_dispatch_patterns.items():
        if pattern in dispatch_text:
            errors.append(
                f"scripts/harness/dispatch-subagent.sh contains forbidden pattern `{pattern}` ({reason})"
            )
    for pattern, reason in ENV_FORBIDDEN_PATTERNS.items():
        if re.search(pattern, setup_text):
            errors.append(
                f"scripts/setup/setup-environment.sh contains forbidden mutating pattern `{pattern}` ({reason})"
            )
    errors.extend(_script_size_errors())
    if errors:
        print("Script inventory validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Script inventory validation passed.")
    return 0
