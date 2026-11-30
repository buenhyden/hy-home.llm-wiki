#!/usr/bin/env python3
"""Validate document link targets, path labels, and import routes."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote_to_bytes
import fnmatch
import json
import tomllib

import yaml
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from markdown_links import markdown_link_destinations, markdown_link_occurrences  # noqa: E402
from archive_citations import assess_archive_citation  # noqa: E402
from docs_scan import (  # noqa: E402
    ROOT,
    git_ignored_paths,
    iter_text_files,
)
from document_contracts import (  # noqa: E402
    README_ARCHIVE_INDEX,
    load_registry_structure,
)

CANONICAL_STAGE_DIRS = [
    "01.requirements",
    "02.architecture/descriptions",
    "02.architecture/decisions",
    "03.specs",
    "05.operations/guides",
    "05.operations/policies",
    "05.operations/runbooks",
    "05.operations/incidents",
    "90.references",
]


PROJECT_CONTENT_DOC_ROOTS = (
    "docs/01.requirements/",
    "docs/02.architecture/",
    "docs/03.specs/",
    "docs/05.operations/",
    "docs/90.references/",
)


AT_IMPORT_SCAN_PATHS = [
    ROOT / "AGENTS.md",
    ROOT / "CLAUDE.md",
    ROOT / ".agents",
]


PATH_LABEL_SUFFIXES = (
    ".md",
    ".yaml",
    ".yml",
    ".graphql",
    ".proto",
    ".sh",
    ".py",
    ".toml",
    ".json",
)


def resolve_doc_link(source: Path, link: str) -> str | None:
    link = link.strip()
    if link.startswith("<") and link.endswith(">"):
        link = link[1:-1].strip()
    if (
        not link
        or link.startswith(("#", "//"))
        or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", link)
    ):
        return None
    encoded = link.split("#", 1)[0].split("?", 1)[0].strip()
    try:
        path_part = unquote_to_bytes(encoded).decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise ValueError("link path contains invalid percent-encoded UTF-8") from error
    if any(ord(character) < 0x20 or ord(character) == 0x7F for character in path_part):
        raise ValueError("link path contains a percent-encoded control character")
    if not path_part:
        return None
    resolved = (
        ROOT / path_part.lstrip("/")
        if path_part.startswith("/")
        else (source.parent / path_part)
    ).resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return None


LINKABLE_ARCHIVE_CLASSES = ("completed",)


LINKABLE_ARCHIVE_PROFILES = ("operation:incident", "operation:postmortem")


# Resolved from the repository rather than from the root under audit. The
# admitted profiles are a property of this repository's contract, so a caller
# that redirects ROOT to inspect another tree still measures against the same
# declaration.
REGISTRY_PATH = Path(__file__).resolve().parents[2] / "docs/99.templates/registry.json"


@lru_cache(maxsize=1)
def _admitted_profile_targets() -> tuple[str, ...]:
    """Return every path the admitted incident profiles declare.

    The exceptions are derived from the Registry instead of being written here
    as a path shape. A second copy of that shape would drift the first time an
    incident record moves, and the drift would open a citation route rather
    than close one. An unreadable Registry yields no targets, so both exceptions
    disappear and the citation is refused: the safe direction for a rule whose
    purpose is to keep non-current material out of current authority.
    """

    registry, diagnostics = load_registry_structure(REGISTRY_PATH)
    if registry is None or diagnostics:
        return ()
    return tuple(
        target
        for profile in registry.profiles
        if profile.id in LINKABLE_ARCHIVE_PROFILES
        for target in profile.targets
    )


def linkable_archive_profile_targets() -> tuple[str, ...]:
    """Return the Archive paths the admitted profiles declare for themselves."""
    return tuple(
        target
        for target in _admitted_profile_targets()
        if target.startswith("docs/98.archive/")
    )


def archive_citing_source_patterns() -> tuple[str, ...]:
    """Return the active paths whose records may cite any Stage 98 path.

    An incident record and its postmortem often rest on the archived record
    itself, so the account may cite it directly. The exception follows the
    form: a runbook or a stray file beside the record is an ordinary source.
    """
    return tuple(
        target
        for target in _admitted_profile_targets()
        if not target.startswith("docs/98.archive/")
    )


def archive_class_is_linkable(target: str) -> bool:
    """Report whether an active stage may cite this Stage 98 path.

    The index is open: a current document names a frozen record by identifier
    and the index is how a reader reaches it. Only `completed/` is open by
    class. A retained package under it has run its course and its facts were
    promoted before it was closed, so citing one adds no authority that is not
    already current somewhere else.

    Everything else is closed by class, including `superseded/`. Citing a
    superseded rule is how a superseded rule returns, and the successor that
    replaced it is the thing worth citing instead.

    The one exception is scoped to a document form rather than to a class: a
    resolved incident record and its postmortem stay citable, because a
    postmortem is the record of what a service actually did and a runbook that
    cannot point at it has to restate it. The exception admits exactly the paths
    the owning profiles declare, so it cannot widen into the rest of `resolved/`.
    """

    if target == README_ARCHIVE_INDEX:
        return True
    if any(
        target.startswith(f"docs/98.archive/{name}/")
        for name in LINKABLE_ARCHIVE_CLASSES
    ):
        return True
    return any(
        fnmatch.fnmatch(target, pattern)
        for pattern in linkable_archive_profile_targets()
    )


def validate_archive_recovery_links() -> list[str]:
    """Reject links into a Stage 98 class that active stages may not cite."""
    errors: list[str] = []
    scan_roots = [
        ROOT / ".agents",
        ROOT / "docs/01.requirements",
        ROOT / "docs/02.architecture",
        ROOT / "docs/03.specs",
        ROOT / "docs/05.operations",
        ROOT / "docs/90.references",
        # Maintenance discovery surfaces reach Stage 98 through its index too.
        ROOT / "docs/README.md",
        ROOT / "docs/99.templates",
    ]
    registry, diagnostics = load_registry_structure(REGISTRY_PATH)
    if registry is None or diagnostics:
        return ["Archive citation Registry is unavailable"]
    for root in scan_roots:
        for path in iter_text_files(root):
            if path.suffix.lower() != ".md":
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("docs/98.archive/"):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for offset, destination in markdown_link_occurrences(text):
                try:
                    target = resolve_doc_link(path, destination)
                except ValueError as error:
                    errors.append(f"{rel}: Archive citation path is invalid: {error}")
                    continue
                if not target or not target.startswith("docs/98.archive/"):
                    continue
                result = assess_archive_citation(
                    root=ROOT,
                    registry=registry,
                    source=rel,
                    target=target,
                    source_text=text,
                    destination=destination,
                    source_offset=offset,
                )
                if result.allowed:
                    continue
                errors.append(
                    f"{rel}: Archive citation `{target}` is blocked: {result.reason}"
                )
    return errors


def markdown_paths_for_path_label_validation() -> list[Path]:
    tracked_readmes = subprocess.run(
        ["git", "ls-files", "-z", "--", "README.md", "**/README.md"],
        cwd=ROOT,
        check=False,
        capture_output=True,
    ).stdout.decode("utf-8", errors="replace")
    paths = {ROOT / name for name in tracked_readmes.split("\0") if name}
    paths.update((ROOT / "docs").rglob("*.md"))
    paths.update((ROOT / ".agents").rglob("*.md"))
    return sorted(path for path in paths if path.exists())


def strip_code_fences(text: str) -> str:
    lines: list[str] = []
    fence_character: str | None = None
    fence_length = 0
    for line in text.splitlines():
        if fence_character is None:
            opening = re.match(r"^[ ]{0,3}(`{3,}|~{3,})", line)
            if opening is not None:
                marker = opening.group(1)
                fence_character = marker[0]
                fence_length = len(marker)
                lines.append("")
                continue
            lines.append(line)
            continue
        closing = re.match(
            rf"^[ ]{{0,3}}{re.escape(fence_character)}{{{fence_length},}}[ \t]*$",
            line,
        )
        if closing is not None:
            fence_character = None
            fence_length = 0
            lines.append("")
            continue
        lines.append("")
    return "\n".join(lines)


def is_relative_href(href: str) -> bool:
    if not href or href.startswith("#"):
        return False
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", href):
        return False
    return True


def link_label_looks_like_relative_path(label: str) -> bool:
    label = label.strip().strip("`")
    if any(marker in label for marker in ("<", ">", "*", "{", "}")):
        return False
    if label.startswith(("./", "../", "docs/")):
        return True
    return "/" in label and label.endswith(PATH_LABEL_SUFFIXES)


def normalized_markdown_link_target(value: str) -> str:
    value = value.strip().strip("`").split("#", 1)[0].rstrip("/")
    return value.removeprefix("./")


def validate_path_label_href_alignment() -> list[str]:
    """Validate only links whose visible label is itself a relative path."""
    errors: list[str] = []
    link_pattern = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
    for path in markdown_paths_for_path_label_validation():
        text = strip_code_fences(path.read_text(encoding="utf-8", errors="ignore"))
        for line_number, line in enumerate(text.splitlines(), start=1):
            for match in link_pattern.finditer(line):
                label = match.group(1).strip()
                href = match.group(2).strip()
                if not is_relative_href(href):
                    continue
                if not link_label_looks_like_relative_path(label):
                    continue
                if any(marker in href for marker in ("<", ">", "*", "{", "}")):
                    continue
                if normalized_markdown_link_target(
                    label
                ) != normalized_markdown_link_target(href):
                    errors.append(
                        f"{path.relative_to(ROOT)}:{line_number}: visible path label "
                        f"`{label}` disagrees with href `{href}`"
                    )
    return errors


def validate_generated_doc_pseudo_links() -> list[str]:
    """Reject code-span pseudo-links in generated Inputs/Related Documents sections."""
    errors: list[str] = []
    section_pattern = re.compile(
        r"^## (?P<section>Inputs|Related Documents)\n(?P<body>.*?)(?=^## |\Z)",
        re.M | re.S,
    )
    pseudo_link_pattern = re.compile(
        r"`(?P<path>(?:(?:\.\.?/)|docs/|[^`/\s]+/)[^`]*\.md(?:#[^`]*)?)`"
    )
    explicit_absence_markers = (
        "not yet created",
        "not present",
        "planned downstream artifact",
        "spec not yet created",
        "archive purged",
        "purged",
        "historical context",
    )
    for stage in CANONICAL_STAGE_DIRS:
        stage_dir = ROOT / "docs" / stage
        if not stage_dir.exists():
            continue
        for path in sorted(stage_dir.rglob("*.md")):
            if path.name == "README.md":
                continue
            rel = path.relative_to(ROOT).as_posix()
            text = strip_code_fences(path.read_text(encoding="utf-8", errors="ignore"))
            for section_match in section_pattern.finditer(text):
                section_start_line = text[: section_match.start("body")].count("\n") + 1
                for offset, line in enumerate(
                    section_match.group("body").splitlines(), start=0
                ):
                    if not pseudo_link_pattern.search(line):
                        continue
                    if any(
                        marker in line.lower() for marker in explicit_absence_markers
                    ):
                        continue
                    errors.append(
                        f"{rel}:{section_start_line + offset}: "
                        f"`{section_match.group('section')}` contains a code-span "
                        "pseudo-link; use a live Markdown link or an explicit absence note"
                    )
    return errors


def should_validate_hardcoded_doc_path(path_text: str) -> bool:
    if not path_text.startswith(("docs/", ".agents/")):
        return False
    if any(
        marker in path_text
        for marker in ("<", ">", "[", "]", "*", "~", "$", "{", "}", "YYYY", "0N", "...")
    ):
        return False
    if path_text.endswith("/**"):
        return False
    return True


def is_project_content_doc_path(path_text: str) -> bool:
    return path_text.startswith(PROJECT_CONTENT_DOC_ROOTS)


def is_release_template_skeleton() -> bool:
    roots = [
        ROOT / "docs/01.requirements",
        ROOT / "docs/02.architecture",
        ROOT / "docs/03.specs",
        ROOT / "docs/03.specs",
        ROOT / "docs/05.operations",
        ROOT / "docs/90.references",
    ]
    if not all(root.exists() for root in roots):
        return False
    for root in roots:
        for path in root.rglob("*"):
            if path.is_file() and path.name != "README.md":
                return False
    return True


def validate_hardcoded_doc_paths() -> list[str]:
    errors: list[str] = []
    target_roots = [
        ROOT / "AGENTS.md",
        ROOT / "CLAUDE.md",
        ROOT / ".claude",
        ROOT / ".agents",
    ]
    pattern = re.compile(r"`((?:docs/|\.agents/)[^`\s)]+)`")
    release_skeleton = is_release_template_skeleton()
    for root in target_roots:
        for path in iter_text_files(root):
            text = path.read_text(encoding="utf-8", errors="ignore")
            for match in pattern.finditer(text):
                candidate = match.group(1).rstrip(".,;:")
                if not should_validate_hardcoded_doc_path(candidate):
                    continue
                if (
                    release_skeleton
                    and path.relative_to(ROOT).as_posix().startswith(".agents/")
                    and is_project_content_doc_path(candidate)
                ):
                    continue
                if not (ROOT / candidate).exists():
                    errors.append(
                        f"{path.relative_to(ROOT)}: hardcoded doc path does not exist `{candidate}`"
                    )
    return errors


def validate_at_imports() -> list[str]:
    """Validate root/provider @ imports that local agent runtimes expand."""
    errors: list[str] = []
    for root in AT_IMPORT_SCAN_PATHS:
        for path in iter_text_files(root):
            if path.suffix != ".md":
                continue
            rel = path.relative_to(ROOT).as_posix()
            for line_number, line in enumerate(
                path.read_text(encoding="utf-8", errors="ignore").splitlines(),
                start=1,
            ):
                stripped = line.strip()
                if not stripped.startswith("@"):
                    continue
                target = stripped[1:].strip().split()[0].rstrip(".,;:")
                if not target or "*" in target:
                    continue
                if target.startswith("/"):
                    errors.append(
                        f"{rel}:{line_number}: @ import must be repository-relative, not absolute `{target}`"
                    )
                    continue
                if target.startswith(("./", "../")):
                    resolved = (path.parent / target).resolve()
                else:
                    resolved = (ROOT / target).resolve()
                try:
                    resolved.relative_to(ROOT)
                except ValueError:
                    errors.append(
                        f"{rel}:{line_number}: @ import escapes repository root `{target}`"
                    )
                    continue
                if not resolved.exists():
                    errors.append(
                        f"{rel}:{line_number}: @ import target does not exist `{target}`"
                    )
    return errors


# --- Runtime document authority --------------------------------------------
# Navigation is permitted; individual numbered-stage documents cannot become
# runtime authority outside docs/. Plain prose/ID substitutions require review.
DOCS_STAGE_PATH = re.compile(r"^docs/[0-9]{2}\.", re.I)
LINK_DIRECTION_SCAN_ROOTS: tuple[str, ...] = (
    "AGENTS.md",
    "CLAUDE.md",
    "CONTRIBUTING.md",
    "DESIGN.md",
    "README.md",
    ".agents",
    ".claude",
    ".codex",
    ".github",
    "scripts",
    "tests",
    "docs/99.templates/templates/runtime",
)
DIRECTION_SUFFIXES = frozenset({".md", ".yaml", ".yml", ".toml", ".json"})
RUNTIME_TEMPLATES = {
    ("claude", "role"): "docs/99.templates/templates/runtime/claude-agent.template.md",
    ("codex", "role"): "docs/99.templates/templates/runtime/codex-agent.template.toml",
    ("claude", "skill"): "docs/99.templates/templates/runtime/claude-skill.template.md",
    ("codex", "skill"): "docs/99.templates/templates/runtime/codex-skill.template.yaml",
}
MANIFEST_INPUTS = {
    ".agents/roles/role-projections.json": {
        (
            "$schema",
        ): "docs/99.templates/contracts/provider-role-projections.schema.json",
    },
    **{
        f".{provider}/role-projections.json": {
            (
                "$schema",
            ): f"docs/99.templates/contracts/{provider}-role-projections.schema.json",
            **{
                ("templates", kind): destination
                for (owner, kind), destination in RUNTIME_TEMPLATES.items()
                if owner == provider
            },
        }
        for provider in ("claude", "codex")
    },
}
SAME_REPO_BLOB = re.compile(
    r"^https?://(?:www\.)?github\.com/(?P<slug>[^/]+/[^/]+)"
    r"/(?:blob|tree|raw)/.+?/(?P<path>docs/[0-9]{2}\..+)$",
    re.I,
)
SAME_REPO_RAW = re.compile(
    r"^https?://raw\.githubusercontent\.com/(?P<slug>[^/]+/[^/]+)"
    r"/.+?/(?P<path>docs/[0-9]{2}\..+)$",
    re.I,
)
DEFAULT_REPOSITORY_SLUGS = frozenset({"buenhyden/project-template"})
STRUCTURED_TARGET = re.compile(
    r"https?://[^\s\"')]+|(?:(?:\.\.?[/\\])+|[/\\])?docs[/\\][^\s\"'<>`),]+",
    re.I,
)


def repository_slugs(root: Path) -> frozenset[str]:
    """Read repository identity without exposing a credential-bearing URL."""
    result = subprocess.run(
        ["git", "-C", str(root), "config", "--get", "remote.origin.url"],
        check=False,
        capture_output=True,
    )
    match = re.search(
        r"(?:[/:])([^/:]+/[^/]+?)(?:\.git)?/?$",
        result.stdout.decode("utf-8", errors="replace").strip(),
    )
    return DEFAULT_REPOSITORY_SLUGS | ({match.group(1).casefold()} if match else set())


def _stage_relative_target(
    source: Path, destination: str, *, root: Path, slugs: frozenset[str]
) -> str | None:
    """Normalize link spelling before checking the current authority boundary."""
    destination = destination.removeprefix("<").removesuffix(">")
    try:
        destination = unquote_to_bytes(destination).decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise ValueError("invalid percent-encoded UTF-8") from error
    if any(ord(c) < 32 or ord(c) == 127 for c in destination):
        raise ValueError("control character in document target")
    destination = destination.replace("\\", "/")
    root_relative = False
    for pattern in (SAME_REPO_BLOB, SAME_REPO_RAW):
        forge = pattern.match(destination)
        if forge:
            if forge.group("slug").casefold() not in slugs | {"<org>/<repo>"}:
                return None
            destination = forge.group("path")
            root_relative = True
            break
    else:
        if re.match(r"^[a-z][a-z0-9+.-]*:", destination, re.I):
            return None
    candidate = destination.split("#", 1)[0].split("?", 1)[0]
    if not candidate:
        return None
    resolved = (
        (root / candidate.lstrip("/"))
        if root_relative or candidate.startswith("/")
        else source.parent / candidate
    ).resolve()
    try:
        relative = resolved.relative_to(root.resolve()).as_posix()
    except ValueError:
        return None
    if not DOCS_STAGE_PATH.match(relative):
        return None
    # An existing folder is navigation, not an individual authority document.
    if (
        resolved.is_dir()
        or candidate.endswith("/")
        or resolved.name.casefold() == "readme.md"
    ):
        return None
    return relative


def _line_of(text: str, needle: str) -> int | None:
    return next(
        (n for n, line in enumerate(text.splitlines(), 1) if needle in line), None
    )


def _structured_strings(path: Path, text: str):
    """Yield scalar locations; cycle-safe for YAML aliases, with no code execution."""
    if path.suffix.lower() == ".md":
        if not text.startswith("---\n"):
            return
        parts = text.split("---", 2)
        if len(parts) != 3:
            raise ValueError("unterminated frontmatter")
        value = yaml.safe_load(parts[1])
    elif path.suffix.lower() == ".json":
        value = json.loads(text)
    elif path.suffix.lower() == ".toml":
        value = tomllib.loads(text)
    else:
        value = yaml.safe_load(text)
    pending = [((), value)]
    seen = set()
    while pending:
        keys, value = pending.pop()
        if isinstance(value, str):
            yield keys, value
        elif isinstance(value, (dict, list)) and id(value) not in seen:
            seen.add(id(value))
            items = value.items() if isinstance(value, dict) else enumerate(value)
            pending.extend((keys + (str(key),), item) for key, item in items)


def _machine_input_allowed(
    root: Path, relative: str, keys: tuple[str, ...], target: str
) -> bool:
    """Admit the renderer's exact manifest fields, never a sibling or prose link."""
    if MANIFEST_INPUTS.get(relative, {}).get(keys) != target:
        return False
    for name in ("scripts/harness/render-provider-projections.py", target):
        path = root / name
        if not path.is_file() or not path.resolve().is_relative_to(root):
            return False
    return True


def _structured_targets(text: str):
    # Normalize before extracting paths embedded in prose, as for whole links.
    try:
        normalized = unquote_to_bytes(text).decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise ValueError("invalid percent-encoded UTF-8") from error
    normalized = normalized.replace("\\", "/")
    for match in STRUCTURED_TARGET.finditer(normalized):
        destination = match.group().rstrip(".;:")
        if destination.casefold().startswith("docs/"):
            destination = "/" + destination
        # The common destination parser decodes once; preserve literal percent signs.
        yield destination.replace("%", "%25")


def _direction_destinations(path: Path, text: str, relative: str):
    for destination in markdown_link_destinations(text, include_code=True):
        yield (), destination
    # Template tokens are not valid TOML/YAML until the existing renderer runs.
    # Inspect their literal routes now; actual generated outputs are parsed too.
    if relative in RUNTIME_TEMPLATES.values():
        yield from (((), target) for target in _structured_targets(text))
        return
    for keys, value in _structured_strings(path, text):
        if relative == ".github/labeler.yml" and keys[-1:] == ("any-glob-to-any-file",):
            consumer = path.parents[0] / "workflows/labeler.yml"
            if (
                value == "docs/99.templates/**"
                and consumer.is_file()
                and consumer.resolve().is_relative_to(path.parents[1])
                and "uses: actions/labeler@" in consumer.read_text(encoding="utf-8")
            ):
                continue  # A changed-file classification glob reads no document authority.
        yield from ((keys, target) for target in _structured_targets(value))


def docs_stage_link_findings(
    *,
    root: Path | None = None,
    scan_roots: tuple[str, ...] = LINK_DIRECTION_SCAN_ROOTS,
) -> list[str]:
    """Report individual-document authority routes, including generated fields."""
    base = (root or ROOT).resolve()
    slugs = repository_slugs(base)
    ignored = git_ignored_paths() if root is None else frozenset()
    findings: set[str] = set()
    for entry in scan_roots:
        start = base / entry
        candidates = [start] if start.is_file() else sorted(start.rglob("*"))
        for path in candidates:
            if (
                path in ignored
                or path.suffix.lower() not in DIRECTION_SUFFIXES
                or not path.is_file()
            ):
                continue
            relative = path.relative_to(base).as_posix()
            if Path("tests/template_contract/fixtures") in Path(relative).parents:
                continue  # Contract fixtures are input samples, not runtime authority.
            if (
                relative.startswith("docs/")
                and relative not in RUNTIME_TEMPLATES.values()
            ):
                continue
            try:
                if not path.resolve().is_relative_to(base):
                    raise ValueError("source escapes repository root")
                text = path.read_text(encoding="utf-8")
                for keys, destination in _direction_destinations(path, text, relative):
                    target = _stage_relative_target(
                        path, destination, root=base, slugs=slugs
                    )
                    if target is None or _machine_input_allowed(
                        base, relative, keys, target
                    ):
                        continue
                    line = _line_of(text, destination)
                    location = f"{relative}:{line}" if line else relative
                    findings.add(
                        f"{location}: individual Stage document `{target}` cannot be "
                        "runtime authority; use current policy or README navigation"
                    )
            except (OSError, UnicodeError, ValueError, yaml.YAMLError) as error:
                findings.add(
                    f"{relative}: document authority input cannot be inspected "
                    f"({type(error).__name__})"
                )
    return sorted(findings)
