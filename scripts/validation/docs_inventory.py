#!/usr/bin/env python3
"""Validate README indexes, Documents tables, and template inventories."""

from __future__ import annotations

from pathlib import Path
from pathlib import PurePosixPath
import json
import os
import posixpath
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from document_contracts import (  # noqa: E402
    _posix_glob_match,
    load_registry,
    resolve_profile,
)
from docs_scan import (  # noqa: E402
    DOCUMENT_CONTRACT_REGISTRY,
    ROOT,
    vendored_readmes,
)
from readme_index import EMPTY_DOCUMENTS_ROW, direct_members  # noqa: E402
from workspace_constants import WORKSPACE_PREFIX  # noqa: E402


def load_readme_readme_contracts() -> dict[str, bool]:
    """Map each registry-recognized README to whether it owns a Documents index.

    The map used to carry the resolved type, profile, and required keys as
    well. Only the index flag was ever read, and the three unread members were
    the last consumers of the retired `type`/`profile` metadata pair.
    """

    registry, diagnostics = load_registry(DOCUMENT_CONTRACT_REGISTRY, repo_root=ROOT)
    if registry is None or diagnostics:
        return {}
    readmes = [ROOT / "README.md"]
    for directory in ("docs", ".agents", ".claude", ".codex"):
        readmes.extend(sorted((ROOT / directory).rglob("README.md")))
    contracts: dict[str, bool] = {}
    for readme in readmes:
        if not readme.is_file():
            continue
        path = readme.relative_to(ROOT).as_posix()
        text = readme.read_text(encoding="utf-8", errors="ignore")
        type_match = re.search(r"^type:\s*['\"]?([^'\"\n]+)", text, re.M)
        if type_match is None:
            continue
        profile, profile_diagnostics = resolve_profile(
            registry,
            path=path,
            fields={"type": type_match.group(1).strip()},
        )
        if profile is None or profile_diagnostics or profile.readme is None:
            continue
        contracts[path] = bool(profile.readme["documents_table"])
    return contracts


README_README_CONTRACTS = load_readme_readme_contracts()


def validate_readme_boundaries() -> list[str]:
    """Fail closed when registry-derived README routes are unavailable."""

    errors: list[str] = []
    if not README_README_CONTRACTS:
        errors.append("registry-derived README contract boundary is unavailable")
    return errors


UNINITIALIZED_TEMPLATE_INVENTORY_CELLS = {"<string>", "YYYY-MM-DD"}


def tracked_repository_paths() -> frozenset[str]:
    """Return the exact tracked-path inventory used by generated README tables."""

    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"git ls-files failed while loading README inventory: {detail}"
        )
    try:
        paths = result.stdout.decode("utf-8").split("\0")
    except UnicodeDecodeError as exc:
        raise RuntimeError(
            "tracked README inventory contains a non-UTF-8 path"
        ) from exc
    tracked = {path for path in paths if path and (ROOT / path).exists()}
    existing_docs = {
        path.relative_to(ROOT).as_posix()
        for directory in ("docs", ".agents")
        for path in (ROOT / directory).rglob("*")
        if path.is_file()
    }
    registry, diagnostics = load_registry(DOCUMENT_CONTRACT_REGISTRY, repo_root=ROOT)
    if registry is None or diagnostics:
        raise RuntimeError("registered native README inventory is unavailable")
    native_result = subprocess.run(
        [
            "git",
            "ls-files",
            "--others",
            "--exclude-standard",
            "-z",
            "--",
            ".claude",
            ".codex",
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )
    if native_result.returncode:
        raise RuntimeError("cannot enumerate candidate native README inventory")
    native_candidates = {
        relative
        for relative in native_result.stdout.decode("utf-8").split("\0")
        if relative
        and (ROOT / relative).is_file()
        and any(
            _posix_glob_match(target, relative)
            for profile in registry.profiles
            for target in profile.targets
        )
    }
    return frozenset(tracked | existing_docs | native_candidates)


def expected_tracked_readme_links(
    readme_path: str,
    tracked_paths: frozenset[str],
) -> set[str]:
    """Resolve one README's direct inventory from tracked repository paths."""

    parent = PurePosixPath(readme_path).parent.as_posix()
    return {f"./{member}" for member in direct_members(parent, tracked_paths)}


def readme_inventory_issues(
    readme_path: str,
    text: str,
    tracked_paths: frozenset[str],
) -> list[str]:
    """Validate an exact, duplicate-free tracked-path Documents inventory."""

    # A README that owns a document does not index a directory, so it carries no
    # Documents table. The registry is the authority on which is which — the
    # profile's `readme.documents_table` — and a Requirement Package is now a
    # flat document, so no Stage 01 README can be a package owner.
    owns_index = README_README_CONTRACTS.get(readme_path)
    if owns_index is not None and not owns_index:
        return []

    match = re.search(r"^## Documents\n(?P<body>.*?)(?=^## |\Z)", text, re.M | re.S)
    if match is None:
        return [f"{readme_path}: DOC_README_DOCUMENTS_TABLE missing Documents section"]
    header = [
        line.strip()
        for line in match.group("body").splitlines()
        if line.startswith("|")
    ][:2]
    if header not in (
        ["| Path | Purpose |", "| --- | --- |"],
        ["| Path | Purpose | Owner |", "| --- | --- | --- |"],
    ):
        return [
            f"{readme_path}: DOC_README_DOCUMENTS_TABLE requires Path, Purpose and optional Owner columns"
        ]
    # Any relative link is a row, whether or not it starts with `./`, so a
    # descendant cannot hide behind the other spelling.
    actual_rows = []
    for line in match.group("body").splitlines()[2:]:
        if not line.startswith("|"):
            continue
        path_cell = line.strip().strip("|").split("|", 1)[0]
        target = re.search(
            r"\]\(((?![a-z][a-z0-9+.-]*:|/|#)[^)#\s]+)(?:#[^)]*)?\)", path_cell
        )
        if target:
            link = target.group(1)
            actual_rows.append(link if link.startswith(("./", "../")) else f"./{link}")
    actual = {re.sub(r"/README\.md$", "/", row) for row in actual_rows}
    required = expected_tracked_readme_links(readme_path, tracked_paths)
    # A README indexes its direct members only. A child directory is one row;
    # the files inside it belong to that directory, not to this index.
    missing_links = [link for link in required if link not in actual]
    allowed = set(required)
    missing = sorted(missing_links)
    stale = sorted(actual - allowed)
    duplicates = sorted(link for link in actual if actual_rows.count(link) > 1)
    errors: list[str] = []
    if missing or stale or duplicates:
        errors.append(
            f"{readme_path}: DOC_README_DOCUMENTS_TABLE "
            f"missing={missing} stale={stale} duplicates={duplicates}"
        )
    table_rows = [
        line for line in match.group("body").splitlines() if line.startswith("|")
    ][2:]
    unlinked = [row for row in table_rows if "](" not in row]
    if (not required and table_rows != [EMPTY_DOCUMENTS_ROW]) or (
        required and unlinked
    ):
        errors.append(
            f"{readme_path}: DOC_README_EMPTY_ROW an empty Documents table holds "
            f"exactly the shared empty row and nothing else: {unlinked}; "
            f"{empty_row_repair(readme_path)}"
        )
    expected_columns = 3 if "Owner" in header[0] else 2
    if any(
        len(row.strip().strip("|").split("|")) != expected_columns for row in table_rows
    ):
        errors.append(
            f"{readme_path}: DOC_README_DOCUMENTS_TABLE row column count differs from header"
        )
    return errors


FENCE = re.compile(r"^ {0,3}(```|~~~).*?^ {0,3}\1[^\n]*$", re.M | re.S)
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
REFERENCE_DEFINITION = re.compile(r"^ {0,3}\[[^\]]+\]:\s*(\S+)", re.M)
BLOCK_TARGETS = re.compile(
    r"\]\(<([^>\s]+)>[^)]*\)|\]\(([^)\s<][^)\s]*)[^)]*\)|href=\"([^\"]+)\""
)
TREE_BRANCH = re.compile(r"(?:[├└]──|[|`]--) (\S+)")
TABLE_DELIMITER = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")
ARCHIVE_PAYLOAD = re.compile(r"^docs/98\.archive/[^/]+/")


def markdown_blocks(text: str) -> list[str]:
    """Split unfenced Markdown into the blocks a listing can hide in.

    A block is a run of table rows, a run of list items with their
    continuation lines, an HTML block up to the next blank line, or every
    reference definition in the document together. Prose paragraphs are not
    blocks: a paragraph may cite files as evidence.
    """

    blocks: list[str] = []
    current: list[str] = []
    kind = ""
    unfenced = FENCE.sub("", text)
    definitions = REFERENCE_DEFINITION.findall(unfenced)
    lines = unfenced.splitlines()
    # A run of pipe lines is a table when one of them is a delimiter row, even
    # when the rows carry no leading pipe.
    table_lines: set[int] = set()
    run: list[int] = []
    for index, line in enumerate([*lines, ""]):
        if "|" in line and line.strip():
            run.append(index)
            continue
        if any(TABLE_DELIMITER.match(lines[number]) for number in run):
            table_lines.update(run)
        run = []
    for index, line in enumerate(lines):
        if REFERENCE_DEFINITION.match(line):
            line_kind = ""
        elif line.startswith("|") or index in table_lines:
            line_kind = "table"
        elif LIST_ITEM.match(line):
            line_kind = "list"
        elif line.startswith("<") or (kind == "html" and line.strip()):
            line_kind = "html"
        elif kind == "list" and line.strip() and line[:1].isspace():
            line_kind = "list"
        elif kind == "list" and not line.strip():
            following = next((rest for rest in lines[index + 1 :] if rest.strip()), "")
            line_kind = "list" if LIST_ITEM.match(following) else ""
        else:
            line_kind = ""
        if line_kind != kind and current:
            blocks.append("\n".join(current))
            current = []
        kind = line_kind
        if kind:
            current.append(line)
    if current:
        blocks.append("\n".join(current))
    if definitions:
        blocks.append("\n".join(f"[r]: {target}" for target in definitions))
    return blocks


def block_link_targets(block: str) -> set[str]:
    """Return the relative targets a block links inline, by `href`, or by reference."""

    targets = [
        angled or inline or href
        for angled, inline, href in BLOCK_TARGETS.findall(block)
    ] + REFERENCE_DEFINITION.findall(block)
    return {
        target.split("#", 1)[0]
        for target in targets
        if target and not re.match(r"[a-z][a-z0-9+.-]*:|/|#", target)
    }


def tree_descendant_files(readme_path: str, text: str) -> list[str]:
    """Report every non-README file a fenced code tree names below a child.

    Depth is the rank of the branch column within the fence, so any indent
    width reads the same. An entry is a file only when no deeper entry follows
    it and its name has a dot; an extensionless leaf reads as a directory.
    """

    parent = PurePosixPath(readme_path).parent
    found: list[str] = []
    for fence in FENCE.finditer(text):
        branches = [
            (match.start(), match.group(1))
            for line in fence.group(0).splitlines()
            if (match := TREE_BRANCH.search(line)) is not None
        ]
        columns = sorted({column for column, _name in branches})
        entries = [(columns.index(column) + 1, name) for column, name in branches]
        stack: list[str] = []
        for index, (depth, name) in enumerate(entries):
            del stack[depth - 1 :]
            stack.append(name.rstrip("/"))
            has_children = index + 1 < len(entries) and entries[index + 1][0] > depth
            is_file = not name.endswith("/") and "." in name and not has_children
            if depth >= 2 and is_file and name != "README.md":
                found.append((parent / "/".join(stack)).as_posix())
    return found


def readme_descendant_listing_issues(readme_path: str, text: str) -> list[str]:
    """Reject a block that lists two or more files of one descendant directory."""

    parent = PurePosixPath(readme_path).parent
    errors: list[str] = []
    for block in markdown_blocks(text):
        members: dict[str, set[str]] = {}
        for target in block_link_targets(block):
            resolved = PurePosixPath(posixpath.normpath((parent / target).as_posix()))
            # A README link routes to its directory, so both spellings of a
            # folder link count as that folder.
            if resolved.name == "README.md":
                resolved = resolved.parent
            try:
                relative = resolved.relative_to(parent)
            except ValueError:
                continue
            if len(relative.parts) < 2:
                continue
            members.setdefault(resolved.parent.as_posix(), set()).add(
                resolved.as_posix()
            )
        errors.extend(
            f"{readme_path}: DOC_README_DESCENDANT_LISTING {directory} "
            f"listed={sorted(files)}"
            for directory, files in sorted(members.items())
            if len(files) >= 2
        )
    errors.extend(
        f"{readme_path}: DOC_README_DESCENDANT_LISTING code tree names {path}"
        for path in tree_descendant_files(readme_path, text)
    )
    return errors


def descendant_check_readme_paths(
    tracked_paths: frozenset[str], root: Path = ROOT
) -> list[str]:
    """Return every tracked README except frozen Archive payloads and vendored ones."""

    readmes = frozenset(
        path
        for path in tracked_paths
        if PurePosixPath(path).name == "README.md" and not ARCHIVE_PAYLOAD.match(path)
    )
    registry = _registry_or_none(ROOT)
    governed = readme_targets(registry) if registry is not None else ()
    return sorted(readmes - vendored_readmes(root, readmes, governed))


def readme_targets(registry) -> tuple[str, ...]:
    """Return every Registry target of a README-role profile."""

    return tuple(
        target
        for profile in registry.profiles
        if profile.readme.get("index")
        for target in profile.targets
    )


def validate_readme_descendant_listings(
    tracked_paths: frozenset[str] | None = None,
) -> list[str]:
    if tracked_paths is None:
        try:
            tracked_paths = tracked_repository_paths()
        except RuntimeError as exc:
            return [str(exc)]
    try:
        readmes = descendant_check_readme_paths(tracked_paths)
    except RuntimeError as exc:
        return [str(exc)]
    errors: list[str] = []
    for relative in readmes:
        readme = ROOT / relative
        if readme.is_file():
            errors.extend(
                readme_descendant_listing_issues(
                    relative, readme.read_text(encoding="utf-8", errors="ignore")
                )
            )
    return errors


IDENTITY_SKIPPED_PARTS = {".git", "node_modules", ".venv", "site"}


def _registry_or_none(root: Path):
    registry, diagnostics = load_registry(
        root / "docs/99.templates/registry.json", repo_root=root
    )
    return None if registry is None or diagnostics else registry


def identifier_pattern(registry) -> re.Pattern[str]:
    """Match a citation of any Registry-issued artifact prefix."""

    prefixes = sorted(
        {
            prefix
            for profile in registry.profiles
            for prefix in profile.stable_identity.prefixes.values()
        },
        key=len,
        reverse=True,
    )
    return re.compile(rf"(?<![\w-])(?:{'|'.join(prefixes)})-[0-9]{{4}}(?![0-9])")


def known_artifact_identifiers(root: Path) -> frozenset[str]:
    """Collect every `artifact_id` declared under `docs/`, the Archive included."""

    found: set[str] = set()
    for path in (root / "docs").rglob("*.md"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        head = text.split("\n---\n", 1)[0] if text.startswith("---\n") else ""
        match = re.search(r'^artifact_id:\s*"?([A-Z][A-Z0-9-]*[0-9])"?\s*$', head, re.M)
        if match is not None:
            found.add(match.group(1))
    return frozenset(found)


def unresolved_identifier_issues(
    readme_path: str,
    text: str,
    known: frozenset[str],
    pattern: re.Pattern[str] | None = None,
) -> list[str]:
    """Report each cited identifier whose body is absent from this surface."""

    if pattern is None:
        registry = _registry_or_none(ROOT)
        if registry is None:
            return [f"{readme_path}: identifier check requires a valid Registry"]
        pattern = identifier_pattern(registry)
    prose = re.sub(r"`[^`]*`", "", FENCE.sub("", text))
    cited = sorted(set(pattern.findall(prose)))
    return [
        f"{readme_path}: DOC_README_UNRESOLVED_IDENTIFIER {identifier} has no "
        "document on this surface; cite a present authority instead"
        for identifier in cited
        if not any(
            known_id == identifier or known_id.startswith(f"{identifier}-")
            for known_id in known
        )
    ]


def readme_role_paths(root: Path, registry) -> list[Path]:
    """Return every README-role document under a root, frozen payloads excluded."""

    fixed_targets = {
        target
        for profile in registry.profiles
        if profile.readme.get("index")
        for target in profile.targets
        if not any(character in target for character in "*?[")
    }
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"], check=False, capture_output=True
    )
    if listed.returncode == 0:
        names = frozenset(
            name
            for name in listed.stdout.decode("utf-8").split("\0")
            if PurePosixPath(name).name == "README.md"
        )
        vendored = vendored_readmes(root, names, readme_targets(registry))
        candidates = {root / name for name in names - vendored}
    else:
        # A release preview is not a Git checkout, so walk it, pruning trees
        # that hold no governed document.
        candidates = set()
        for current, directories, filenames in os.walk(root):
            relative = Path(current).relative_to(root).parts
            directories[:] = [
                name
                for name in directories
                if name not in IDENTITY_SKIPPED_PARTS
                and not (not relative and name == WORKSPACE_PREFIX)
            ]
            candidates.update(Path(current) / name for name in filenames)
        candidates.add(root / WORKSPACE_PREFIX / "README.md")
    paths = {path for path in candidates if path.name == "README.md" and path.is_file()}
    paths.update(root / target for target in fixed_targets if (root / target).is_file())
    return sorted(
        path
        for path in paths
        if not ARCHIVE_PAYLOAD.match(path.relative_to(root).as_posix())
    )


def validate_readme_identifiers(root: Path = ROOT) -> list[str]:
    registry = _registry_or_none(root)
    if registry is None:
        return ["README identifier check requires a valid Registry"]
    pattern = identifier_pattern(registry)
    known = known_artifact_identifiers(root)
    try:
        readmes = readme_role_paths(root, registry)
    except RuntimeError as exc:
        return [str(exc)]
    errors: list[str] = []
    for path in readmes:
        errors.extend(
            unresolved_identifier_issues(
                path.relative_to(root).as_posix(),
                path.read_text(encoding="utf-8", errors="ignore"),
                known,
                pattern,
            )
        )
    return errors


def empty_row_repair(readme_path: str) -> str:
    directory = PurePosixPath(readme_path).parent
    if directory.parts[:1] == ("docs",) and len(directory.parts) > 1:
        relative = directory.relative_to("docs").as_posix()
        return f"run scripts/docs/update-doc-readme-index.sh {relative}"
    return "write the shared empty row from scripts/validation/readme_index.py"


def registered_lifecycle_statuses() -> frozenset[str]:
    """Report every status any registered profile allows.

    The Status column is only comparable when the row claims a lifecycle state.
    Some rows instead carry a hand-maintained ownership label, so the set of
    real statuses has to come from the registry rather than from a second list
    kept here, which would become a competing authority the moment it drifted.
    """
    try:
        registry = json.loads(DOCUMENT_CONTRACT_REGISTRY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset()
    return frozenset(
        status
        for profile in registry.get("profiles", [])
        for status in profile.get("allowed_statuses", [])
    )


def documents_table_row_drift(readme_path: str, body: str) -> list[str]:
    """Reject an index row that disagrees with the document it names.

    Nothing compared a generated row against its document, so a row could keep
    a status or date the document no longer carries. The index is regenerated
    only for the directory a change touches, which is exactly when a sibling
    row goes stale without anything noticing.

    Both generated columns are compared. Checking only the date left the same
    defect reachable through the other column, and a status is the column a
    reader actually acts on: an index that still says `draft` for a completed
    package misreports the state of the work, and it does so silently whenever
    the date happens to agree.
    """
    errors: list[str] = []
    base = (ROOT / readme_path).parent
    lifecycle_statuses = registered_lifecycle_statuses()
    row_pattern = re.compile(
        r"^\|\s*\[[^\]]+\]\((?P<link>(?![a-z][a-z0-9+.-]*:|/|#)[^)#\s]+?)\)"
        r"\s*\|[^|]*\|[^|]*\|"
        r"\s*(?P<status>[^|]*?)\s*\|\s*(?P<updated>[^|]*?)\s*\|\s*$",
        re.M,
    )
    for row in row_pattern.finditer(body):
        link = row.group("link")
        recorded = row.group("updated")
        if recorded in {"-", "—", ""}:
            continue
        target = (base / link).resolve()
        if target.is_dir():
            owner = directory_row_owner(target)
            if owner is None:
                continue
            target = owner
        if not target.is_file() or target.suffix != ".md":
            continue
        text = target.read_text(encoding="utf-8", errors="ignore")
        # Only Frontmatter declares a status; a document without it declares none.
        head = text.split("\n---\n", 1)[0] if text.startswith("---\n") else ""
        recorded_status = row.group("status")
        # A Skill nests its lifecycle keys under `metadata` as `governance.*`.
        declared_status = re.search(
            r"""^(?:\s+governance\.)?status:\s*["']?([A-Za-z][A-Za-z-]*)["']?\s*$""",
            head,
            re.M,
        )
        if (
            declared_status is not None
            and recorded_status in lifecycle_statuses
            and declared_status.group(1) != recorded_status
        ):
            errors.append(
                f"{readme_path}: DOC_README_ROW_DRIFT {link} row status says "
                f"`{recorded_status}` but the document declares "
                f"`{declared_status.group(1)}`"
            )
        declared = re.search(
            r'^(?:\s+governance\.)?updated:\s*"?([0-9]{4}-[0-9]{2}-[0-9]{2})"?',
            head,
            re.M,
        )
        if declared is None:
            continue
        if declared.group(1) != recorded:
            errors.append(
                f"{readme_path}: DOC_README_ROW_DRIFT {link} row says "
                f"`{recorded}` but the document declares `{declared.group(1)}`"
            )
    return errors


def directory_row_owner(directory: Path) -> Path | None:
    """Return the file a directory row reports: README.md, spec.md, then SKILL.md.

    The generator reads the first two. SKILL.md serves the hand-maintained Skills
    index, whose rows the generator does not write.
    """

    for name in ("README.md", "spec.md", "SKILL.md"):
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None


def inventory_validated_readme_paths() -> list[str]:
    """Return every README the Registry marks as owning a Documents table.

    The Registry already declares which READMEs carry an index, so it is the
    one authority this coverage reads. The Archive README is one of them: it
    indexes its class directories, and provenance stays in its envelopes.
    """

    return sorted(
        path for path, owns_index in README_README_CONTRACTS.items() if owns_index
    )


def validate_readme_indexes(
    tracked_paths: frozenset[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    if tracked_paths is None:
        try:
            tracked_paths = tracked_repository_paths()
        except RuntimeError as exc:
            return [str(exc)]
    for relative in inventory_validated_readme_paths():
        readme = ROOT / relative
        if not readme.exists():
            continue
        errors.extend(
            readme_inventory_issues(
                relative,
                readme.read_text(encoding="utf-8", errors="ignore"),
                tracked_paths,
            )
        )
    return errors


def validate_template_inventory() -> list[str]:
    """Check physical forms against Registry bindings, their only owner."""

    registry, diagnostics = load_registry(DOCUMENT_CONTRACT_REGISTRY, repo_root=ROOT)
    if registry is None or diagnostics:
        return ["template inventory requires a valid Stage 99 registry"]
    bindings: dict[str, set[str]] = {}
    for profile in registry.profiles:
        bindings.setdefault(profile.template, set()).add(
            profile.authored_type or f"{profile.document_type}/{profile.profile}"
        )
    template_root = ROOT / "docs/99.templates/templates"
    present = {
        path.relative_to(ROOT).as_posix()
        for path in template_root.rglob("*")
        if path.is_file() and path != template_root / "README.md"
    }
    errors = [
        f"registered template is missing: {path}"
        for path in sorted(bindings.keys() - present)
    ]
    errors.extend(
        f"orphan template asset: {path}" for path in sorted(present - bindings.keys())
    )
    return errors


def template_inventory_readmes() -> list[Path]:
    template_root = ROOT / "docs/99.templates"
    if not template_root.exists():
        return []
    return sorted(path for path in template_root.rglob("README.md") if path.is_file())


def documents_table_rows_with_line_numbers(readme: Path) -> list[tuple[int, str]]:
    text = readme.read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"^## Documents\n(?P<body>.*?)(?=^## |\Z)", text, re.M | re.S)
    if not match:
        return []
    start_line = text[: match.start("body")].count("\n") + 1
    return [
        (start_line + offset, line)
        for offset, line in enumerate(match.group("body").splitlines())
        if line.startswith("|")
    ]


def validate_template_inventory_cells() -> list[str]:
    """Reject placeholder leakage only in template README Documents tables."""
    errors: list[str] = []
    for readme in template_inventory_readmes():
        for line_number, line in documents_table_rows_with_line_numbers(readme):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            for cell in cells:
                if cell in UNINITIALIZED_TEMPLATE_INVENTORY_CELLS:
                    errors.append(
                        f"{readme.relative_to(ROOT)}:{line_number}: Documents table "
                        f"contains uninitialized inventory cell `{cell}`"
                    )
    return errors
