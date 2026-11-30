#!/usr/bin/env python3
"""Validate tracked references, the selected workspace tree, and Stage 00 topology."""

from __future__ import annotations

from pathlib import Path
import argparse
import ast
import os
import re
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/validation"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from document_content import _section_map  # noqa: E402
from frontmatter_parsing import parse_frontmatter  # noqa: E402

from workspace_constants import (  # noqa: E402
    BARE_ACCESS_KEY_RE,
    COMPLETE_LITERAL_SUFFIXES,
    DIAGNOSTIC_NAME_RE,
    GENERIC_BOUNDARIES,
    OWNERLESS_WORKSPACE_TOKENS,
    GITHUB_TOKEN_RE,
    PATH_ALLOWED_PREFIXES,
    PATH_REQUIREMENTS,
    PRIVATE_KEY_HEADER_RE,
    PYTHON_OUTPUT_CONTRACTS,
    QUOTED_WORKSPACE_PREFIXES,
    REGISTERED_BRANCH_ROOTS,
    REGISTERED_DIAGNOSTICS,
    REGISTERED_SUPPORT,
    ROOT,
    SECRET_CONTENT_PATTERNS,
    SECRET_NAME_RE,
    SHELL_SUFFIXES,
    STAGE00_ALLOWED_ENTRIES,
    SUPPORT_NAME_RE,
    WORKSPACE_INDEX_NAME,
    WORKSPACE_PREFIX,
    contains_unredacted_credential,
)
from workspace_python_statements import analyze_python_statements  # noqa: E402
from workspace_python_values import (  # noqa: E402
    PythonPathValue,
    PythonWorkspaceOccurrence,
    evaluate_python_path,
    structural_python_workspace_tokens,
    top_level_assignment_values,
    validate_declared_python_scope_writes,
)
from workspace_shell_tokens import (  # noqa: E402
    WorkspaceTokenOccurrence,
    display_workspace_path,
    effective_marker_text,
    extract_workspace_tokens,
    normalize_token,
    registered_token,
    shell_case_pattern_workspace_spans,
    shell_logical_lines,
    structural_shell_workspace_token,
    token_matches_allowed_prefix,
)


def python_occurrence_is_structural(
    structural: set[PythonWorkspaceOccurrence],
    line_number: int,
    line: str,
    occurrence: WorkspaceTokenOccurrence,
) -> bool:
    """Bind a source token to the exact AST constant that authorizes it."""

    start_col = len(line[: occurrence.start].encode("utf-8"))
    end_col = len(line[: occurrence.end].encode("utf-8"))
    start = (line_number, start_col)
    end = (line_number, end_col)
    return any(
        item.value == occurrence.value
        and (item.lineno, item.col_offset) <= start
        and end <= (item.end_lineno, item.end_col_offset)
        for item in structural
    )


def defer_python_annotations(tree: ast.Module) -> None:
    annotations_are_deferred = any(
        isinstance(statement, ast.ImportFrom)
        and statement.module == "__future__"
        and any(alias.name == "annotations" for alias in statement.names)
        for statement in tree.body
    )
    if not annotations_are_deferred:
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign):
            node.annotation = ast.Constant(value=None)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for argument in [
                *node.args.posonlyargs,
                *node.args.args,
                *node.args.kwonlyargs,
            ]:
                argument.annotation = None
            if node.args.vararg is not None:
                node.args.vararg.annotation = None
            if node.args.kwarg is not None:
                node.args.kwarg.annotation = None
            node.returns = None


def validate_python_output_contract(relative: str, text: str) -> list[str]:
    contract = PYTHON_OUTPUT_CONTRACTS.get(relative)
    if contract is None:
        return []
    variable, expected_base, expected_parts = contract
    try:
        tree = ast.parse(text, filename=relative)
    except SyntaxError:
        return [f"[PATH_AGREEMENT] {relative}: Python output contract is not parseable"]

    errors = validate_declared_python_scope_writes(relative, tree)
    defer_python_annotations(tree)
    seed_environment: dict[str, PythonPathValue] = {expected_base: (expected_base, ())}
    assignments = top_level_assignment_values(tree, variable)
    if len(assignments) != 1 or evaluate_python_path(
        assignments[0], seed_environment
    ) != (expected_base, expected_parts):
        errors.append(
            f"[PATH_AGREEMENT] {relative}: {variable} must be assigned exactly once "
            "at module scope to its registered output path"
        )

    prefixes = PATH_ALLOWED_PREFIXES[relative]
    environment = dict(seed_environment)
    errors.extend(
        analyze_python_statements(
            relative,
            tree.body,
            environment,
            prefixes,
            expected_base,
        )
    )
    return list(dict.fromkeys(errors))


def tracked_paths(repo_root: Path) -> tuple[list[Path], list[str]]:
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=repo_root,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return [], ["[TRACKED_INVENTORY] .: cannot enumerate tracked paths"]
    paths = [Path(os.fsdecode(raw)) for raw in result.stdout.split(b"\0") if raw]
    try:
        candidates = subprocess.run(
            [
                "git",
                "ls-files",
                "--others",
                "--exclude-standard",
                "-z",
                "--",
                ".agents",
            ],
            cwd=repo_root,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return [], ["[TRACKED_INVENTORY] .agents: cannot enumerate candidate authority"]
    paths.extend(
        Path(os.fsdecode(raw)) for raw in candidates.stdout.split(b"\0") if raw
    )
    return sorted(set(paths), key=lambda path: path.as_posix()), []


def task_evidence_rows(relative: str, text: str) -> frozenset[int]:
    """Locate recorded observations in one typed Task's evidence table."""

    if not re.fullmatch(
        r"docs/03\.specs/[0-9]{4}-[^/]+/tasks/tsk-[0-9]{4}-[^/]+\.md", relative
    ):
        return frozenset()
    parsed, errors = parse_frontmatter(text, path=relative)
    if errors or parsed is None or parsed.fields.get("type") is None:
        return frozenset()
    if parsed.fields["type"].value != "sdlc/task":
        return frozenset()
    sections, duplicates = _section_map(parsed.body)
    if "Verification Evidence" not in sections or "Verification Evidence" in duplicates:
        return frozenset()

    lines = parsed.body.splitlines()
    headings = [
        index for index, line in enumerate(lines) if line == "## Verification Evidence"
    ]
    if len(headings) != 1:
        return frozenset()
    start = headings[0] + 1
    end = next(
        (index for index in range(start, len(lines)) if lines[index].startswith("## ")),
        len(lines),
    )
    header = "| Check | Command or review | Result | Evidence |"
    for index in range(start, end - 1):
        if lines[index].strip() != header:
            continue
        separator = [cell.strip() for cell in lines[index + 1].strip("| ").split("|")]
        if len(separator) != 4 or not all(
            "-" in cell and set(cell) <= {"-", ":"} for cell in separator
        ):
            continue
        rows: set[int] = set()
        for row_index in range(index + 2, end):
            line = lines[row_index].strip()
            if not line.startswith("|") or not line.endswith("|"):
                break
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) != 4 or not cells[2]:
                break
            rows.add(parsed.frontmatter_end_line + row_index + 1)
        return frozenset(rows)
    return frozenset()


def validate_tracked_references(repo_root: Path) -> list[str]:
    paths, errors = tracked_paths(repo_root)
    for relative in sorted(set(PATH_REQUIREMENTS) - set(PATH_ALLOWED_PREFIXES)):
        errors.append(
            f"[PATH_CONTRACT] {relative}: marker and allowed-prefix ownership must agree"
        )
    for relative_path in paths:
        relative = relative_path.as_posix()
        if relative.startswith(f"{WORKSPACE_PREFIX}/") or relative.startswith(
            "tests/template_contract/"
        ):
            continue
        path = repo_root / relative_path
        if not path.is_file() or path.is_symlink():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        except OSError:
            errors.append(f"[TRACKED_READ] {relative}: cannot inspect tracked file")
            continue
        errors.extend(validate_python_output_contract(relative, text))
        evidence_rows = task_evidence_rows(relative, text)
        physical_lines = text.splitlines()
        python_structural_tokens = (
            structural_python_workspace_tokens(relative, text)
            if path.suffix.lower() == ".py"
            else set()
        )
        if path.suffix.lower() in SHELL_SUFFIXES:
            source_lines = shell_logical_lines(physical_lines, set())
            case_pattern_spans = shell_case_pattern_workspace_spans(source_lines)
        else:
            source_lines = [
                (line_number, line)
                for line_number, line in enumerate(physical_lines, start=1)
            ]
            case_pattern_spans = set()
        for line_number, line in source_lines:
            for occurrence in extract_workspace_tokens(
                line,
                complete_quoted_literals=path.suffix.lower()
                in COMPLETE_LITERAL_SUFFIXES,
                allowed_quoted_prefixes=QUOTED_WORKSPACE_PREFIXES.get(relative, ()),
            ):
                if structural_shell_workspace_token(
                    relative,
                    line,
                    occurrence,
                    case_pattern_spans={
                        (start, end)
                        for span_line, start, end in case_pattern_spans
                        if span_line == line_number
                    },
                ):
                    continue
                token = normalize_token(occurrence.value)
                if python_occurrence_is_structural(
                    python_structural_tokens,
                    line_number,
                    line,
                    occurrence,
                ):
                    continue
                if token in {WORKSPACE_PREFIX, f"{WORKSPACE_PREFIX}/"}:
                    errors.append(
                        f"[TRACKED_TOPOLOGY] {relative}:{line_number}: "
                        "plain workspace root is prohibited; use a registered "
                        "leaf or wildcard policy notation"
                    )
                    continue
                if registered_token(token):
                    if line_number in evidence_rows:
                        continue
                    prefixes = PATH_ALLOWED_PREFIXES.get(relative)
                    if prefixes is None and token not in OWNERLESS_WORKSPACE_TOKENS:
                        errors.append(
                            f"[PATH_OWNERSHIP] {relative}:{line_number}: "
                            "concrete output has no exact ownership contract"
                        )
                        continue
                    if (
                        prefixes
                        and token not in OWNERLESS_WORKSPACE_TOKENS
                        and not token_matches_allowed_prefix(token, prefixes)
                    ):
                        errors.append(
                            f"[PATH_AGREEMENT] {relative}:{line_number}: "
                            "registered output disagrees with owning contract"
                        )
                    continue
                errors.append(
                    f"[TRACKED_TOPOLOGY] {relative}:{line_number}: unregistered workspace path"
                )
        markers = (
            None
            if relative in PYTHON_OUTPUT_CONTRACTS
            else PATH_REQUIREMENTS.get(relative)
        )
        if markers:
            marker_text = effective_marker_text(relative, text)
            for marker in markers:
                if marker not in marker_text:
                    errors.append(
                        f"[PATH_AGREEMENT] {relative}: missing registered output marker"
                    )
    return errors


MAX_INSPECTABLE_BYTES = 2 * 1024 * 1024


def classify_secret_inspection(path: Path) -> str | None:
    """Say why a support-tree file cannot be cleared, or None when it is clean.

    Three outcomes are kept apart because they are different facts. `content`
    means the file was read and something in it matched. `size` and `unreadable`
    mean it was never read at all. Collapsing them reports a file nobody opened
    as a secret finding, which sends a reader looking for a credential that the
    validator never claimed to have seen.

    An uninspected file is still refused. Failing closed is the point; naming
    the reason honestly is what changes here.
    """

    try:
        if path.stat().st_size > MAX_INSPECTABLE_BYTES:
            return "size"
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "unreadable"
    if PRIVATE_KEY_HEADER_RE.search(text):
        return "content"
    if BARE_ACCESS_KEY_RE.search(text):
        return "content"
    if GITHUB_TOKEN_RE.search(text):
        return "content"
    if contains_unredacted_credential(text):
        return "content"
    for pattern in SECRET_CONTENT_PATTERNS:
        for match in pattern.finditer(text):
            value = match.group("value")
            if value.upper().strip("[]") != "REDACTED":
                return "content"
    return None


def tracked_paths_under(repo_root: Path) -> frozenset[str]:
    """Every tracked path, or nothing when Git cannot be asked."""

    # ponytail: one `git ls-files` per scan; a preview copy is checked against it.
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "-z"],
            capture_output=True,
            check=False,
        )
    except OSError:
        return frozenset()
    if result.returncode != 0:
        return frozenset()
    return frozenset(
        path
        for path in result.stdout.decode("utf-8", errors="replace").split("\0")
        if path
    )


def is_tracked_preview_copy(
    parts: tuple[str, ...], path: Path, repo_root: Path, tracked: frozenset[str]
) -> bool:
    """A preview file whose bytes equal the working-tree file of the same
    tracked path. The repository secret scan reads those same bytes."""

    if parts[:2] != ("repo-support", "previews") or len(parts) < 4:
        return False
    relative = "/".join(parts[3:])
    if relative not in tracked:
        return False
    source = repo_root / relative
    try:
        if source.is_symlink() or path.stat().st_size > MAX_INSPECTABLE_BYTES:
            return False
        return path.read_bytes() == source.read_bytes()
    except OSError:
        return False


def validate_actual_entry(
    workspace_root: Path, path: Path, tracked: frozenset[str] = frozenset()
) -> list[str]:
    errors: list[str] = []
    display = display_workspace_path(workspace_root, path)
    relative = path.relative_to(workspace_root)
    parts = relative.parts
    try:
        mode = path.lstat().st_mode
    except OSError:
        return [f"[UNSAFE_ENTRY] {display}: cannot inspect entry"]
    if stat.S_ISLNK(mode):
        return [f"[UNSAFE_ENTRY] {display}: symlink is prohibited"]
    if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
        return [f"[UNSAFE_ENTRY] {display}: non-regular artifact is prohibited"]
    if not parts:
        return errors
    if parts[0] == WORKSPACE_INDEX_NAME:
        # The tree's own index is the one tracked file admitted here. Everything
        # else under this root is transient and ignored, which is what the index
        # exists to say.
        if len(parts) > 1 or not stat.S_ISREG(mode):
            errors.append(
                f"[ACTUAL_TOPOLOGY] {display}: the workspace index must be a file"
            )
    elif parts[0] not in REGISTERED_BRANCH_ROOTS:
        errors.append(f"[ACTUAL_TOPOLOGY] {display}: unregistered root entry")
    elif len(parts) >= 2:
        registered = (
            parts[1] in REGISTERED_SUPPORT
            if parts[0] == "repo-support"
            else parts[1] in REGISTERED_DIAGNOSTICS
        )
        if not registered:
            errors.append(f"[ACTUAL_TOPOLOGY] {display}: unregistered leaf")
    elif stat.S_ISREG(mode):
        errors.append(f"[ACTUAL_TOPOLOGY] {display}: branch root cannot be a file")
    tracked_copy = stat.S_ISREG(mode) and is_tracked_preview_copy(
        parts, path, workspace_root.parent, tracked
    )
    if SECRET_NAME_RE.search(path.name) and not tracked_copy:
        errors.append(f"[SECRET_NAME] {display}: prohibited sensitive artifact name")
    if stat.S_ISREG(mode):
        in_diagnostics = len(parts) >= 2 and parts[0] == "diagnostics"
        in_support = len(parts) >= 2 and parts[0] == "repo-support"
        if path.suffix.lower() == ".log" and not in_diagnostics:
            errors.append(f"[LOG_PLACEMENT] {display}: logs require diagnostics")
        if in_diagnostics and SUPPORT_NAME_RE.search(path.name):
            errors.append(
                f"[OUTPUT_KIND] {display}: support output is under diagnostics"
            )
        if in_support and DIAGNOSTIC_NAME_RE.search(path.name):
            errors.append(
                f"[OUTPUT_KIND] {display}: diagnostic output is under support"
            )
        reason = None if tracked_copy else classify_secret_inspection(path)
        if reason == "content":
            code = "UNREDACTED_DIAGNOSTIC" if in_diagnostics else "SECRET_CONTENT"
            errors.append(f"[{code}] {display}: redaction required")
        elif reason is not None:
            errors.append(
                f"[UNINSPECTABLE_CONTENT] {display}: refused without inspection "
                f"({reason}); the limit is {MAX_INSPECTABLE_BYTES} bytes and no "
                "credential was observed in this file"
            )
    return errors


def validate_workspace_tree(workspace_root: Path) -> list[str]:
    # Check the directory entry before existence because Path.exists() follows
    # links and returns False for a broken workspace-root symlink.
    if workspace_root.is_symlink():
        return [
            f"[UNSAFE_ROOT] {WORKSPACE_PREFIX}: workspace root must be a real directory"
        ]
    if not workspace_root.exists():
        return []
    if not workspace_root.is_dir():
        return [
            f"[UNSAFE_ROOT] {WORKSPACE_PREFIX}: workspace root must be a real directory"
        ]
    errors: list[str] = []
    tracked = tracked_paths_under(workspace_root.parent)
    pending = [workspace_root]
    while pending:
        directory = pending.pop()
        try:
            entries = sorted(os.scandir(directory), key=lambda entry: entry.name)
        except OSError:
            errors.append(
                f"[UNSAFE_ENTRY] {display_workspace_path(workspace_root, directory)}: "
                "cannot inspect directory"
            )
            continue
        for entry in entries:
            path = Path(entry.path)
            errors.extend(validate_actual_entry(workspace_root, path, tracked))
            try:
                mode = path.lstat().st_mode
            except OSError:
                continue
            if stat.S_ISDIR(mode):
                pending.append(path)
    return errors


def validate_stage00_governance_topology(repo_root: Path) -> list[str]:
    """Reject unregistered common-authority siblings; retired roots are the
    harness contract's."""

    errors: list[str] = []
    stage00 = repo_root / ".agents"
    if stage00.is_symlink():
        errors.append(
            "[STAGE00_TOPOLOGY] .agents: authority root must be a real directory"
        )
        return errors
    if not stage00.is_dir():
        return errors
    for path in stage00.iterdir():
        if path.name not in STAGE00_ALLOWED_ENTRIES:
            errors.append(
                f"[STAGE00_TOPOLOGY] .agents/{path.name}: unregistered Stage 00 entry"
            )
    return errors


def _paths_parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    parser.add_argument(
        "--workspace-root",
        type=Path,
        help=f"Explicit path to REPO_ROOT/{WORKSPACE_PREFIX}; other paths are rejected.",
    )
    return parser.parse_args(argv)


def _paths_main(argv: list[str] | None = None) -> int:
    args = _paths_parse_args(argv or sys.argv[1:])
    repo_root = args.repo_root.resolve()
    expected_workspace_root = repo_root / WORKSPACE_PREFIX
    if args.workspace_root is None:
        workspace_root = expected_workspace_root
    elif args.workspace_root.is_absolute():
        workspace_root = args.workspace_root
    else:
        workspace_root = repo_root / args.workspace_root
    workspace_root = Path(os.path.abspath(workspace_root))
    if workspace_root != expected_workspace_root:
        print(
            "Workspace path validation failed:\n"
            f"- [WORKSPACE_ROOT_SCOPE] {WORKSPACE_PREFIX}: selected root must be the "
            f"repository {WORKSPACE_PREFIX} directory"
        )
        return 1
    errors = validate_tracked_references(repo_root)
    errors.extend(validate_workspace_tree(workspace_root))
    errors.extend(validate_stage00_governance_topology(repo_root))
    errors = sorted(set(errors))
    if errors:
        print("Workspace path validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Workspace path validation passed.")
    return 0
