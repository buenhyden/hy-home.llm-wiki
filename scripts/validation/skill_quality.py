"""Validate governed Skill and role adapter quality."""

from __future__ import annotations

import ast
import os
import re
import stat
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime_scan
from document_contracts import (
    load_registry_structure,
    parse_profile_frontmatter,
)
from markdown_links import local_markdown_link_paths
from runtime_scan import (
    display_path,
    filesystem_entry_exists,
    is_markdown_fence_closer,
    markdown_fence_opener,
    strip_nonsemantic_markdown,
)

GOVERNED_SKILL_FORM_DIALECTS = frozenset({"markdown", "md", "mdx"})


REGISTRY_ROUTE = "docs/99.templates/registry.json"


GOVERNED_SKILL_INVENTORY_OWNERS = {
    "job": ".github/workflows/**",
    "workflow": ".github/workflows/**",
    "setting": ".agents/governance/github-repository-governance.md",
    "agent": ".claude/agents/** and .codex/agents/**",
    "adapter": ".claude/agents/** and .codex/agents/**",
    "role": ".agents/roles/**",
    "model": ".agents/governance/model-policy.md",
    "hook": ".pre-commit-config.yaml and provider-native hook configuration",
}


TABLE_DELIMITER_ROW = re.compile(r"\|(?:\s*:?-{3,}:?\s*\|)+")


# A Skill that names a Registry profile beside a quoted document path has
# copied the profile-to-path mapping the Stage 99 Registry owns. The copy is
# always the lossy one: the Registry's targets carry the numbering and archive
# patterns that decide whether a new document resolves to a profile at all, and
# a sentence written for readability drops exactly those. The form and
# inventory checks above cannot see this, because they read fenced blocks and
# table headers rather than prose.
REGISTRY_PROFILE_PATH_CLAIM = re.compile(r"`([a-z][a-z0-9-]*:[a-z0-9:-]+)`")
QUOTED_DOCS_PATH = re.compile(r"`(docs/[^`]+)`")


def registry_profile_ids(registry_path: Path) -> frozenset[str]:
    """Return the profile identifiers the Registry currently declares.

    Read rather than listed here: a profile renamed in the Registry must lose
    its exemption visibly instead of passing because a stale copy of the old
    identifier still sits in this file.
    """

    registry, diagnostics = load_registry_structure(registry_path)
    if registry is None or diagnostics:
        return frozenset()
    return frozenset(profile.id for profile in registry.profiles)


def governed_skill_registry_mapping_findings(
    skill_paths: Iterable[Path],
    *,
    registry_path: Path | None = None,
) -> list[str]:
    """Report Skills that restate a Registry profile's document location."""

    resolved = (
        registry_path
        if registry_path is not None
        else runtime_scan.ROOT / REGISTRY_ROUTE
    )
    profile_ids = registry_profile_ids(resolved)
    if not profile_ids:
        return [
            (
                f"registry profiles could not be read from {REGISTRY_ROUTE}; "
                "the Skill mapping check cannot run and is not a pass"
            )
        ]

    findings: list[str] = []
    for path in skill_paths:
        rel = display_path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for number, line in enumerate(
            strip_nonsemantic_markdown(text).splitlines(), start=1
        ):
            named = [
                candidate
                for candidate in REGISTRY_PROFILE_PATH_CLAIM.findall(line)
                if candidate in profile_ids
            ]
            paths = QUOTED_DOCS_PATH.findall(line)
            if not named or not paths:
                continue
            # Report what was measured: both tokens on one line. Which profile
            # the sentence pairs with which path is a reading, and a finding
            # that asserts the pairing would state more than the check saw.
            findings.append(
                f"{rel}:{number} — a Registry profile ({', '.join(sorted(named))}) "
                f"and a document path ({', '.join(sorted(set(paths)))}) appear on "
                f"one line; profile targets belong to the Stage 99 Registry "
                f"({REGISTRY_ROUTE}). Name the profile and let the reader resolve "
                "its targets there, so the numbering and archive patterns a "
                "readable summary drops stay where they are enforced"
            )
    return findings


def markdown_fence_info(line: str) -> tuple[str, int, str] | None:
    """Return the fence character, length, and info string of an opener."""

    opener = markdown_fence_opener(line)
    if opener is None:
        return None
    match = re.fullmatch(r" {0,3}(?:`{3,}|~{3,})([^\r\n]*)", line)
    info = match.group(1).strip() if match else ""
    return opener[0], opener[1], info


def governed_skill_form_findings(skill_paths: Iterable[Path]) -> list[str]:
    """Report Skills that republish a governed document form owned by Stage 99."""

    findings: list[str] = []
    for path in skill_paths:
        rel = display_path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        fence_character: str | None = None
        fence_length = 0
        for line in text.splitlines():
            if fence_character is None:
                opener = markdown_fence_info(line)
                if opener is None:
                    continue
                fence_character, fence_length, info = opener
                dialect = info.split()[0].lower() if info.split() else ""
                if dialect in GOVERNED_SKILL_FORM_DIALECTS:
                    findings.append(
                        f"{rel} — governed document form belongs to the Stage 99 "
                        f"Registry ({REGISTRY_ROUTE}); replace the '{dialect}' "
                        "block with a route to the owning profile and template"
                    )
                continue
            if is_markdown_fence_closer(line, fence_character, fence_length):
                fence_character = None
                fence_length = 0
    return findings


def markdown_table_header_columns(text: str) -> list[list[str]]:
    """Return the lowercased header columns of every table in unfenced prose."""

    headers: list[list[str]] = []
    lines = text.splitlines()
    for index in range(len(lines) - 1):
        header = lines[index].strip()
        if not header.startswith("|"):
            continue
        if not TABLE_DELIMITER_ROW.fullmatch(lines[index + 1].strip()):
            continue
        headers.append([cell.strip().lower() for cell in header.strip("|").split("|")])
    return headers


def governed_skill_inventory_findings(skill_paths: Iterable[Path]) -> list[str]:
    """Report Skills that republish a runtime inventory owned by a current source."""

    findings: list[str] = []
    for path in skill_paths:
        rel = display_path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for columns in markdown_table_header_columns(strip_nonsemantic_markdown(text)):
            for column in columns:
                owner = GOVERNED_SKILL_INVENTORY_OWNERS.get(column)
                if owner is None:
                    continue
                findings.append(
                    f"{rel} — '{column}' inventory belongs to {owner}; "
                    "route to that owner instead of republishing the list"
                )
                break
    return findings


# Catalog rows own navigation; lifecycle metadata stays in each Skill.
CATALOG_ROW = re.compile(
    r"^\|\s*\[(?P<name>[a-z][a-z0-9-]*)\]\(\./(?P=name)/\)\s*\|[^|]+\|\s*$",
    re.MULTILINE,
)


def governed_skill_catalog_findings(
    skill_paths: Iterable[Path],
    catalog_path: Path,
) -> list[str]:
    """Verify direct catalog entries against canonical native Skill metadata."""
    try:
        catalog = catalog_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return [
            f"{display_path(catalog_path)} could not be read; the catalog check cannot run and is not a pass"
        ]
    registry, diagnostics = load_registry_structure(runtime_scan.ROOT / REGISTRY_ROUTE)
    if registry is None or diagnostics:
        return ["cannot load the Skill profile from the Stage 99 Registry"]
    profiles = [
        profile for profile in registry.profiles if profile.id == "governance:skill"
    ]
    if len(profiles) != 1:
        return ["the governed Skill profile must resolve exactly once"]
    from document_projection import _markdown_section

    names = [
        match.group("name")
        for match in CATALOG_ROW.finditer(
            _markdown_section(strip_nonsemantic_markdown(catalog), "Documents")
        )
    ]
    rows = set(names)
    findings = [
        f"{display_path(catalog_path)} — duplicate '{name}' catalog row"
        for name in sorted(rows)
        if names.count(name) > 1
    ]
    indexed: set[str] = set()
    for path in skill_paths:
        name = path.parent.name
        indexed.add(name)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            findings.append(
                f"{display_path(path)} — Skill could not be read; metadata is unverified"
            )
            continue
        parsed, diagnostics = parse_profile_frontmatter(
            text, path=path.as_posix(), profile=profiles[0]
        )
        if parsed is None or diagnostics or "status" not in parsed.fields:
            findings.append(f"{display_path(path)} — native Skill metadata is invalid")
        elif name in rows and parsed.fields["status"].value != "active":
            findings.append(
                f"{display_path(path)} — catalog offers a Skill whose status is {parsed.fields['status'].value!r}"
            )
        if name not in rows:
            findings.append(
                f"{display_path(catalog_path)} — '{name}' has no catalog row; a Skill the catalog does not offer cannot be reached from it"
            )
    for name in sorted(rows - indexed):
        findings.append(
            f"{display_path(catalog_path)} — '{name}' is listed but has no SKILL.md; the catalog offers a procedure that does not exist"
        )
    return findings


# Skill resources form a bounded graph rooted at the native entry.
BUNDLED_DIRECTORIES = ("scripts", "references", "assets")
RESOURCE_TOKEN = re.compile(r"(?<![\w/])(?:\./)?(?:scripts|references|assets)/[\w./-]+")
SHELL_SOURCE = re.compile(r"^\s*(?:source|\.)\s+(['\"]?)([^\s'\"]+)\1", re.MULTILINE)
TEXT_RESOURCES = (".md", ".py", ".sh", ".yaml", ".yml", ".json", ".txt", ".toml")


def skill_package_graph(
    entry: Path, *, root: Path | None = None
) -> tuple[list[str], list[str], set[Path]]:
    """Return invalid, uninspectable, and reachable resources without execution."""

    entry = entry.absolute()
    package = entry.parent
    repository = (root or runtime_scan.ROOT).absolute()
    if not package.is_relative_to(repository):
        if root is not None:
            return [f"{display_path(entry)} — Skill escapes repository root"], [], set()
        repository = package.parent
    invalid: list[str] = []
    incomplete: list[str] = []
    resources = set(regular_skill_resources(package, invalid.append, root=repository))
    if entry not in resources:
        invalid.append(
            f"{display_path(entry)} — Skill entry is not a regular local file"
        )
        return sorted(set(invalid)), [], set()
    reachable: set[Path] = set()
    pending = [entry]

    def add(source: Path, target: str) -> None:
        candidate = source.parent / target
        # Normalize dot components lexically, then inspect each real component.
        normalized = Path(os.path.abspath(candidate))
        if not normalized.is_relative_to(repository):
            invalid.append(
                f"{display_path(source)} — resource escapes repository root: {target}"
            )
            return
        current = repository
        for part in normalized.relative_to(repository).parts:
            current /= part
            try:
                mode = current.lstat().st_mode
            except OSError:
                invalid.append(
                    f"{display_path(source)} — resource does not resolve: {target}"
                )
                return
            if stat.S_ISLNK(mode) or current.is_mount():
                invalid.append(
                    f"{display_path(source)} — resource uses symlink or mount: {target}"
                )
                return
        if not stat.S_ISREG(mode):
            invalid.append(
                f"{display_path(source)} — resource is not a regular file: {target}"
            )
        elif normalized.is_relative_to(package):
            pending.append(normalized)

    while pending:
        path = pending.pop()
        if path in reachable:
            continue
        reachable.add(path)
        if path.suffix.lower() not in TEXT_RESOURCES and path.name != "SKILL.md":
            continue
        try:
            body = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            incomplete.append(
                f"{display_path(path)} — unable to inspect resource: {exc}"
            )
            continue
        if path.suffix.lower() == ".md":
            try:
                links = local_markdown_link_paths(body)
            except ValueError as exc:
                incomplete.append(
                    f"{display_path(path)} — unable to inspect links: {exc}"
                )
                links = []
            for target in links:
                add(path, target)
            for match in RESOURCE_TOKEN.finditer(body):
                target = match.group().rstrip(".,;:")
                if target.startswith("./") or (path.parent / target).exists():
                    add(path, target)
            for resource in resources:
                if (
                    resource.is_relative_to(package)
                    and resource.relative_to(repository).as_posix() in body
                ):
                    pending.append(resource)
        elif path.suffix.lower() == ".py":
            try:
                tree = ast.parse(body, filename=str(path))
            except SyntaxError as exc:
                incomplete.append(
                    f"{display_path(path)} — unable to parse static imports: {exc}"
                )
                continue
            for node in ast.walk(tree):
                modules: list[Path] = []
                if isinstance(node, ast.ImportFrom):
                    base = path.parents[max(node.level - 1, 0)]
                    modules = (
                        [base / Path(*node.module.split("."))]
                        if node.module
                        else [base / alias.name for alias in node.names]
                    )
                elif isinstance(node, ast.Import):
                    modules = [
                        path.parent / Path(*alias.name.split("."))
                        for alias in node.names
                    ]
                for module in modules:
                    for target in (module.with_suffix(".py"), module / "__init__.py"):
                        if target.exists():
                            add(path, os.path.relpath(target, path.parent))
                            break
                    else:
                        if isinstance(node, ast.ImportFrom) and node.level:
                            invalid.append(
                                f"{display_path(path)} — relative import does not resolve: {module}"
                            )
                if isinstance(node, ast.Call) and (
                    isinstance(node.func, ast.Name)
                    and node.func.id == "__import__"
                    or isinstance(node.func, ast.Attribute)
                    and node.func.attr == "import_module"
                ):
                    incomplete.append(
                        f"{display_path(path)} — dynamic import is unverified"
                    )
        elif path.suffix.lower() == ".sh":
            for match in SHELL_SOURCE.finditer(body):
                target = match.group(2)
                if "$" in target or chr(96) in target:
                    incomplete.append(
                        f"{display_path(path)} — dynamic shell source cannot be resolved statically"
                    )
                else:
                    add(path, target)

    for directory in BUNDLED_DIRECTORIES:
        bundled = package / directory
        if bundled.is_dir() and not any(
            item.is_relative_to(bundled) for item in resources
        ):
            invalid.append(f"{display_path(bundled)} exists with no file")
    for item in sorted(resources - reachable):
        if any(
            item.is_relative_to(package / directory)
            for directory in BUNDLED_DIRECTORIES
        ):
            invalid.append(
                f"{display_path(item)} is not reachable from {display_path(entry)}"
            )
    return sorted(set(invalid)), sorted(set(incomplete)), reachable


def governed_skill_bundle_findings(skill_paths: Iterable[Path]) -> list[str]:
    """Report graph and inspection failures for bundled resources."""

    findings: list[str] = []
    for path in skill_paths:
        invalid, incomplete, _reachable = skill_package_graph(path)
        findings.extend(invalid + incomplete)
    return findings


RELATED_DOCUMENTS_HEADING = "## Related Documents"


MARKDOWN_LINK = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")


# A numbered `docs/` stage may not be reached by a clickable link from outside
# `docs/`; `docs_links.docs_stage_link_findings` owns that direction rule. A
# Related Documents entry therefore names such a document by its path in a code
# span instead. The path is still resolved, because dropping the link must not
# drop rot detection with it.
STAGE_CODE_SPAN = re.compile(r"`(?P<path>docs/[0-9]{2}\.[^`]*)`")


def related_documents_lines(text: str) -> list[str]:
    """Return the lines of the Related Documents section in unfenced prose."""

    collected: list[str] = []
    inside = False
    for line in strip_nonsemantic_markdown(text).splitlines():
        if line.strip() == RELATED_DOCUMENTS_HEADING:
            inside = True
            continue
        if inside and line.startswith("## "):
            break
        if inside:
            collected.append(line)
    return collected


def governed_skill_reference_findings(
    skill_paths: Iterable[Path], *, root: Path | None = None
) -> list[str]:
    """Report Related Documents entries that are unlinked, unresolved, or repeated."""

    findings: list[str] = []
    for path in skill_paths:
        rel = display_path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        seen: set[str] = set()
        for line in related_documents_lines(text):
            stripped = line.strip()
            if stripped.startswith("#"):
                findings.append(
                    f"{rel} — Related Documents must carry no nested heading; "
                    f"remove {stripped!r}"
                )
                continue
            if not stripped.startswith(("-", "*", "+")):
                continue
            entry = stripped[1:].strip()
            match = MARKDOWN_LINK.fullmatch(entry)
            stage = None if match is not None else STAGE_CODE_SPAN.search(entry)
            if match is None and stage is None:
                findings.append(
                    f"{rel} — Related Documents entry must be a Markdown link "
                    "or a repository-relative Stage path in a code span: "
                    f"{entry!r}"
                )
                continue
            if stage is not None:
                target = stage.group("path")
                # A Stage path is written from the repository root, so it
                # resolves there whether or not the caller named a root.
                base = root if root is not None else runtime_scan.ROOT
            else:
                target = match.group(1)
                base = path.parent
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            if target in seen:
                findings.append(
                    f"{rel} — Related Documents target is listed more than once: "
                    f"{target}"
                )
                continue
            seen.add(target)
            resolved = (base / target.split("#", 1)[0]).resolve()
            if root is not None and not resolved.is_relative_to(root.resolve()):
                findings.append(
                    f"{rel} — Related Documents target escapes repository root: {target}"
                )
                continue
            if not filesystem_entry_exists(resolved):
                findings.append(
                    f"{rel} — Related Documents target does not resolve: {target}"
                )
    return findings


def safe_skill_directory(
    skill_dir: Path, root: Path, report_failure: Callable[[str], None]
) -> bool:
    """Check each lexical ancestor before any Skill metadata or content read."""
    try:
        relative = skill_dir.absolute().relative_to(root.absolute())
        if ".." in relative.parts:
            raise ValueError("Skill directory must not contain parent traversal")
        current = root.absolute()
        for component in (None, *relative.parts):
            if component is not None:
                current /= component
            mode = current.lstat().st_mode
            if not stat.S_ISDIR(mode) or current.is_mount():
                report_failure(
                    f"{display_path(current)} — expected a regular local Skill directory without symlinks or mounts"
                )
                return False
    except (OSError, ValueError) as exc:
        report_failure(f"unable to inspect Skill directory boundary: {exc}")
        return False
    return True


def regular_skill_resources(
    skill_dir: Path, report_failure: Callable[[str], None], *, root: Path
) -> list[Path]:
    """Enumerate only local regular resources, refusing links and mounts."""

    if not safe_skill_directory(skill_dir, root, report_failure):
        return []
    resources: list[Path] = []

    def failed_walk(exc: OSError) -> None:
        report_failure(f"unable to inspect governed Skills: {exc}")

    for current, directories, filenames in os.walk(
        skill_dir, onerror=failed_walk, followlinks=False
    ):
        base = Path(current)
        for entry in tuple(directories):
            child = base / entry
            if child.is_symlink() or child.is_mount():
                report_failure(
                    f"{display_path(child)} — Skill directories must not be symlinks or mounts"
                )
                directories.remove(entry)
        for filename in filenames:
            path = base / filename
            try:
                mode = path.lstat().st_mode
                if not stat.S_ISREG(mode) or path.is_mount():
                    report_failure(
                        f"{display_path(path)} — Skill resources must be regular files, not symlinks or mounts"
                    )
                else:
                    resources.append(path)
            except OSError as exc:
                report_failure(
                    f"{display_path(path)} — unable to inspect Skill entry: {exc}"
                )
    return sorted(resources)


def unreadable_skill_content_findings(
    search_roots: Iterable[Path], *, root: Path | None = None
) -> list[str]:
    """Report Skill resources that are not readable UTF-8; retired terms are
    `docs_prose`'s."""

    findings: list[str] = []
    for base in search_roots:
        for path in regular_skill_resources(
            base, findings.append, root=runtime_scan.ROOT if root is None else root
        ):
            try:
                path.read_text(encoding="utf-8")
            except UnicodeError:
                findings.append(
                    f"{display_path(path)} — governed content must be valid UTF-8"
                )
                continue
            except OSError as exc:
                findings.append(
                    f"{display_path(path)} — unable to inspect governed content: {exc}"
                )
                continue
    return findings


def top_level_governed_skill_names(skill_dir: Path) -> list[str]:
    """Return the exact direct-child skill inventory, excluding nested documents."""

    return sorted(
        path.parent.name for path in skill_dir.glob("*/SKILL.md") if path.is_file()
    )


def validate_skill_metadata(
    skill_dir: Path,
    report_failure: Callable[[str], None],
    report_warning: Callable[[str], None],
    *,
    root: Path | None = None,
) -> list[Path]:
    """Validate native Skill entries through their registered envelope."""

    repository = runtime_scan.ROOT if root is None else root
    if not safe_skill_directory(skill_dir, repository, report_failure):
        return []
    registry, diagnostics = load_registry_structure(runtime_scan.ROOT / REGISTRY_ROUTE)
    if registry is None or diagnostics:
        report_failure("cannot load the Skill profile from the Stage 99 Registry")
        return []
    profiles = [
        profile for profile in registry.profiles if profile.id == "governance:skill"
    ]
    if len(profiles) != 1:
        report_failure("the governed Skill profile must resolve exactly once")
        return []
    governed_skills: list[Path] = []
    names: set[str] = set()
    for path in regular_skill_resources(skill_dir, report_failure, root=repository):
        if path.name.lower() == "skill.md":
            if path.name != "SKILL.md":
                report_failure(
                    f"{display_path(path)} — native entry must be exactly SKILL.md"
                )
            else:
                governed_skills.append(path)
    try:
        packages = tuple(skill_dir.iterdir())
    except OSError as exc:
        report_failure(f"unable to inspect Skill packages: {exc}")
        return governed_skills
    for child in packages:
        if (
            child.is_dir()
            and not child.is_symlink()
            and not child.is_mount()
            and not (child / "SKILL.md").is_file()
        ):
            report_failure(
                f"{display_path(child)} — direct Skill package is missing SKILL.md"
            )
    governed_skills.sort()
    for path in governed_skills:
        rel = display_path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeError:
            report_failure(f"{rel} — governed skill must be valid UTF-8")
            continue
        except OSError as exc:
            report_failure(f"{rel} — unable to read governed skill: {exc}")
            continue
        if path.parent.parent != skill_dir:
            report_failure(f"{rel} — SKILL.md must be a direct Skill package entry")
        parsed, diagnostics = parse_profile_frontmatter(
            text, path=rel, profile=profiles[0]
        )
        for diagnostic in diagnostics:
            report_failure(f"{rel} — {diagnostic.code}: {diagnostic.message}")
        if parsed is not None:
            name = parsed.fields.get("name")
            if name is not None:
                if name.value in names:
                    report_failure(f"{rel} — duplicate Skill name: {name.value}")
                names.add(name.value)
        if "## Purpose" not in text.splitlines():
            report_failure(f"{rel} — missing topic-specific '## Purpose' section")
        line_count = len(text.splitlines())
        if line_count > 500:
            report_warning(
                f"{rel} — {line_count} lines "
                "(target <500, move heavy content to references/)"
            )
    return governed_skills


def validate_skill_quality() -> int:
    failures = 0
    warnings = 0

    def fail(message: str) -> None:
        nonlocal failures
        print(f"[SKILL_CONTRACT] {message}")
        failures += 1

    def warn(message: str) -> None:
        nonlocal warnings
        print(f"[SKILL_WARNING] {message}")
        warnings += 1

    print("=== Skill & Agent Quality Validation ===")
    print("[ Check 1 ] Governed skill frontmatter...")
    skill_dir = runtime_scan.ROOT / ".agents/skills"
    if not safe_skill_directory(skill_dir, runtime_scan.ROOT, fail):
        return 2
    governed_skills = validate_skill_metadata(skill_dir, fail, warn)
    print("  ✅ Governed skill frontmatter check: done")

    print("[ Check 1.1 ] Skill authority boundary...")
    for finding in governed_skill_form_findings(governed_skills):
        fail(finding)
    for finding in governed_skill_inventory_findings(governed_skills):
        fail(finding)
    for finding in governed_skill_registry_mapping_findings(governed_skills):
        fail(finding)
    for finding in governed_skill_catalog_findings(
        governed_skills, skill_dir / "README.md"
    ):
        fail(finding)
    for finding in governed_skill_bundle_findings(governed_skills):
        fail(finding)
    for finding in governed_skill_reference_findings(
        governed_skills, root=runtime_scan.ROOT
    ):
        fail(finding)
    for finding in unreadable_skill_content_findings((skill_dir,)):
        fail(finding)
    print("  ✅ Skill authority boundary check: done")

    print("[ Check 7 ] Core governed Skills...")
    # The Skills whose absence this repository treats as a defect. Debugging
    # left this set on 2026-09-10 when its package was removed in favour of a
    # provider plugin; nothing tracked here guarantees a debugging procedure
    # any more, so nothing here can require one. Governance audit and the Spec
    # lifecycle stay because no plugin owns them.
    core_skills = {
        "governance-audit",
        "spec-driven-sdlc",
    }
    actual_skills = set(top_level_governed_skill_names(skill_dir))
    for missing in sorted(core_skills - actual_skills):
        fail(f".agents/skills/{missing}/SKILL.md missing")
    print("  ✅ Core governed Skill check: done")

    print("\n=== Summary ===")
    print(f"Failures: {failures} | Warnings: {warnings}")
    if failures:
        return 2
    if warnings:
        return 1
    print("✅ All skill/agent quality checks passed.")
    return 0
