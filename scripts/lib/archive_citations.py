"""One ordered Archive citation decision for current Markdown consumers."""

from __future__ import annotations

import posixpath
import re
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

try:
    from .archive_assessments import assessment_for_unit
    from .archive_envelopes import (
        _catalog_text,
        _envelope_rows,
        assess_archive_envelopes,
    )
    from .archive_history import (
        _archive_git_context,
        _first_retained_commit,
        _frozen_archive_roots,
    )
    from .document_path_binding import _posix_glob_match, _profile_path_binding
    from .markdown_links import (
        local_markdown_link_paths,
        local_markdown_links,
        visible_markdown,
    )
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from archive_assessments import assessment_for_unit
    from archive_envelopes import (
        _catalog_text,
        _envelope_rows,
        assess_archive_envelopes,
    )
    from archive_history import (
        _archive_git_context,
        _first_retained_commit,
        _frozen_archive_roots,
    )
    from document_path_binding import _posix_glob_match, _profile_path_binding
    from markdown_links import (
        local_markdown_link_paths,
        local_markdown_links,
        visible_markdown,
    )


ARCHIVE_PREFIX = "docs/98.archive/"


@dataclass(frozen=True)
class CitationResult:
    allowed: bool
    reason: str = ""
    unit: str | None = None


def _unique_profile(registry: object, path: str) -> object:
    matches = [
        profile
        for profile in registry.profiles
        if any(_posix_glob_match(pattern, path) for pattern in profile.targets)
    ]
    if len(matches) != 1:
        raise ValueError(f"Archive path resolves to {len(matches)} profiles: {path}")
    return matches[0]


def _unit(profile: object, target: str) -> str:
    _number, package = _profile_path_binding(profile, target)
    return package or target


def _source_profile(registry: object, source: str) -> str | None:
    matches = [
        profile.id
        for profile in registry.profiles
        if any(_posix_glob_match(pattern, source) for pattern in profile.targets)
    ]
    return matches[0] if len(matches) == 1 else None


def _section(text: str, destination: str, offset: int | None = None) -> str:
    """Return the heading section containing a destination, including wrapped lines."""
    matches = (
        [match.start() for match in re.finditer(re.escape(destination), text)]
        if destination
        else []
    )
    index = offset if offset is not None else matches[0] if len(matches) == 1 else -1
    if index < 0 or index > len(text):
        return ""
    before = text.rfind("\n## ", 0, index)
    after = text.find("\n## ", index)
    return text[before + 1 if before >= 0 else 0 : after if after >= 0 else None]


def _owner_context(
    root: Path,
    registry: object,
    source: str,
    target: str,
    text: str,
    destination: str,
    source_offset: int | None,
    row: object | None,
) -> bool:
    section = _section(visible_markdown(text), destination, source_offset)
    lowered = section.casefold()
    if not any(
        token in lowered
        for token in (
            "historical",
            "evidence",
            "current owner",
            "owned now",
            "현재 소유자",
            "역사",
            "당시",
            "과거 증거",
        )
    ):
        return False
    catalog = _catalog_text(root) or ""
    owner_cells: list[str] = []
    if row is not None and row.owner != "none":
        owner_cells.append(row.owner)
    elif row is not None:
        return False
    else:
        for line in catalog.splitlines():
            if line.startswith("| `" + target.removeprefix(ARCHIVE_PREFIX)) or (
                target.startswith(ARCHIVE_PREFIX)
                and line.startswith(
                    "| `"
                    + _unit(_unique_profile(registry, target), target).removeprefix(
                        ARCHIVE_PREFIX
                    )
                )
            ):
                owner_cells.append(line.rsplit("|", 2)[-2])
                break
    declared: set[str] = set()
    for cell in owner_cells:
        for path in local_markdown_link_paths(cell):
            declared.add(posixpath.normpath(posixpath.join("docs/98.archive", path)))
        if cell.startswith("docs/"):
            declared.add(cell.strip("` "))
        identity = cell.strip("` ")
        if re.fullmatch(r"(?:SPEC|REQ|ADR|AD|RES)-\d{4}", identity):
            matches: list[str] = []
            for candidate in (root / "docs").rglob("*.md"):
                relative = candidate.relative_to(root).as_posix()
                if relative.startswith(ARCHIVE_PREFIX):
                    continue
                if not any(
                    _posix_glob_match(pattern, relative)
                    for profile in registry.profiles
                    for pattern in profile.targets
                ):
                    continue
                try:
                    frontmatter = candidate.read_text(encoding="utf-8").split(
                        "\n---", 1
                    )[0]
                except (OSError, UnicodeError):
                    continue
                if re.search(
                    rf'^artifact_id:\s*["\']?{re.escape(identity)}["\']?\s*$',
                    frontmatter,
                    re.MULTILINE,
                ):
                    matches.append(relative)
            if len(matches) != 1:
                return False
            declared.add(matches[0])
    if not declared and not any(
        token in lowered
        for token in ("current owner", "owned now", "현재 소유자", "현재 규칙")
    ):
        return False
    source_path = Path(source)
    for path in local_markdown_link_paths(section):
        candidate = (source_path.parent / path).as_posix()
        normalized = posixpath.normpath(candidate)
        if normalized.startswith(ARCHIVE_PREFIX) or normalized == target:
            continue
        profiles = [
            profile
            for profile in registry.profiles
            if any(
                _posix_glob_match(pattern, normalized) for pattern in profile.targets
            )
        ]
        if (
            len(profiles) == 1
            and (not declared or normalized in declared)
            and (root / normalized).is_file()
        ):
            return True
    return False


def assess_archive_citation(
    *,
    root: Path,
    registry: object,
    source: str,
    target: str,
    source_text: str = "",
    destination: str = "",
    source_offset: int | None = None,
) -> CitationResult:
    """Apply ADR-0025's stages before any source-profile exception."""
    controls = getattr(registry, "archive_controls", None)
    citation: Mapping[str, object] | None = (
        controls.get("citation") if controls else None
    )
    if citation is None:
        return CitationResult(False, "Archive citation declaration is unavailable")
    if target == citation["root_index"]:
        return CitationResult(True)
    if not target.startswith(ARCHIVE_PREFIX):
        return CitationResult(True)
    section_lines = _section(source_text, destination, source_offset).splitlines()
    management_headings = {
        "## Documents",
        "## " + controls["assessment"]["heading"],
        "## " + controls["source"]["capture_heading"],
    }
    management_line = (
        source_text[
            source_text.rfind("\n", 0, source_offset) + 1 : source_text.find(
                "\n", source_offset
            )
            if source_text.find("\n", source_offset) >= 0
            else None
        ]
        if source_offset is not None
        else next(
            (
                line
                for line in source_text.splitlines()
                if destination and destination in line
            ),
            "",
        )
    )
    if (
        source == citation["root_index"]
        and section_lines
        and section_lines[0].strip() in management_headings
        and management_line.lstrip().startswith("|")
    ):
        # Catalog navigation and capture tables are management references.
        # The caller still checks whether the referenced path exists.
        return CitationResult(True)
    try:
        profile = _unique_profile(registry, target)
        unit = _unit(profile, target)
        row = assessment_for_unit(root, unit, registry=registry)
    except (ValueError, OSError) as error:
        return CitationResult(
            False, f"Archive assessment or profile unavailable: {error}"
        )
    defaults = controls["assessment"]["no_row"]
    assessment = row.assessment if row is not None else defaults["assessment"]
    availability = row.availability if row is not None else defaults["availability"]
    if assessment in citation["blocked_assessments"]:
        return CitationResult(
            False, f"{assessment} assessment blocks direct citation", unit
        )
    if availability in citation["blocked_availability"]:
        return CitationResult(
            False, f"{availability} availability blocks direct citation", unit
        )
    if profile.id in citation["route_profiles"]:
        return CitationResult(False, "route records cannot be cited directly", unit)
    source_profile = _source_profile(registry, source)
    incident = source_profile in citation[
        "incident_source_profiles"
    ] and not source.startswith(ARCHIVE_PREFIX)
    archive_class = target[len(ARCHIVE_PREFIX) :].split("/", 1)[0]
    allowed_classes = (
        citation["incident_target_classes"]
        if incident
        else citation["ordinary_target_classes"]
    )
    if archive_class not in allowed_classes:
        return CitationResult(
            False, f"{archive_class} is not a permitted citation class", unit
        )
    if (
        archive_class == "resolved"
        and not incident
        and profile.id not in citation["incident_source_profiles"]
    ):
        return CitationResult(
            False,
            "ordinary sources may cite only resolved incident or postmortem records",
            unit,
        )
    if assessment == "superseded" and not incident:
        return CitationResult(
            False, "superseded evidence requires its current successor", unit
        )
    if incident and citation["require_incident_context"]:
        context = _section(
            visible_markdown(source_text), destination, source_offset
        ).casefold()
        if not any(
            token in context
            for token in ("historical", "history", "역사", "당시", "과거 증거")
        ):
            return CitationResult(
                False, "incident evidence requires historical context", unit
            )
    if (
        not incident
        and citation["require_current_owner"]
        and not _owner_context(
            root, registry, source, target, source_text, destination, source_offset, row
        )
    ):
        return CitationResult(
            False, "ordinary evidence requires a current owner in context", unit
        )
    return CitationResult(True, unit=unit)


def _git(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
    except (OSError, UnicodeError):
        return None
    return result.stdout if result.returncode == 0 else None


def _anchor_present(text: str, fragment: str) -> bool:
    if not fragment:
        return True
    visible = visible_markdown(text)
    if re.search(rf'\b(?:id|name)=["\']{re.escape(fragment)}["\']', visible):
        return True
    text = visible_markdown(text, preserve_inline_code=True)
    seen: dict[str, int] = {}
    for heading in re.findall(r"^#{1,6}\s+(.+?)\s*#*\s*$", text, re.MULTILINE):
        heading = re.sub(r"(?<!!)\[([^\]]+)\]\([^)]+\)", r"\1", heading)
        heading = re.sub(r"(?<!!)\[([^\]]+)\]\[[^\]]*\]", r"\1", heading)
        plain = re.sub(r"<[^>]+>|`|\*|\[|\]", "", heading).casefold()
        slug = re.sub(r"[^\w\s-]", "", plain)
        slug = re.sub(r"\s", "-", slug.strip())
        number = seen.get(slug, 0)
        seen[slug] = number + 1
        if fragment == (f"{slug}-{number}" if number else slug):
            return True
    return False


def frozen_source_link_findings(root: Path, registry: object) -> list[str]:
    """Check frozen links in the source revision and original path namespace."""
    catalog = _catalog_text(root)
    if catalog is None:
        return ["Archive catalog unavailable for frozen link validation"]
    envelopes, malformed = _envelope_rows(catalog)
    if malformed:
        return ["Archive envelope table malformed for frozen link validation"]
    originals = {row.retained: row for row in envelopes}
    archive_paths = tuple(
        path.relative_to(root).as_posix()
        for path in (root / ARCHIVE_PREFIX).rglob("*.md")
    )
    roots = _frozen_archive_roots(registry, archive_paths)
    if not roots:
        return []
    context = _archive_git_context(root)
    if context is None:
        return ["Archive source history unavailable for frozen link validation"]
    history_root = context[0]
    all_paths = tuple(
        path.relative_to(root).as_posix() for path in (root / "docs").rglob("*.md")
    )
    _, acknowledged = assess_archive_envelopes(registry, paths=all_paths, root=root)
    acknowledged_sources = {
        item.path for item in acknowledged if item.code == "DOC_ARCHIVE_ENVELOPE_SOURCE"
    }
    findings: list[str] = []
    tree_cache: dict[str, set[str] | None] = {}
    blob_cache: dict[tuple[str, str], str | None] = {}
    for unit in roots:
        commit = _first_retained_commit(history_root, unit)
        parents = (
            _git(history_root, "rev-list", "--parents", "-n", "1", commit)
            if commit
            else None
        )
        parent_list = parents.split()[1:] if parents else []
        envelope = originals.get(unit)
        original = envelope.original if envelope else unit
        if not commit and envelope is None:
            findings.append(f"{unit}: original source revision unavailable")
            continue
        if envelope is not None:
            candidate_revisions = parent_list if commit else ["HEAD"]
        else:
            candidate_revisions = [commit]
        if not candidate_revisions:
            findings.append(f"{unit}: original source parent unavailable")
            continue
        selected = next(
            (
                parent
                for parent in candidate_revisions
                if (
                    source_object := _git(
                        history_root, "rev-parse", f"{parent}:{original}"
                    )
                )
                is not None
                and (
                    envelope is None
                    or source_object.strip() == envelope.object_id
                    or unit in acknowledged_sources
                )
            ),
            None,
        )
        if selected is None:
            findings.append(
                f"{unit}: original source path unavailable before retention"
            )
            continue
        if selected not in tree_cache:
            listing = _git(history_root, "ls-tree", "-r", "--name-only", selected)
            tree_cache[selected] = (
                set(listing.splitlines()) if listing is not None else None
            )
        tree = tree_cache[selected]
        if tree is None:
            findings.append(f"{unit}: source tree unavailable at {selected}")
            continue
        members = [
            path
            for path in archive_paths
            if path == unit or path.startswith(unit + "/")
        ]
        if unit in acknowledged_sources:
            members = sorted(
                set(members)
                | {
                    unit + path[len(original) :]
                    for path in tree
                    if path.endswith(".md")
                    and (path == original or path.startswith(original + "/"))
                }
            )
        for retained in members:
            if not retained.endswith(".md"):
                continue
            source_path = original + retained[len(unit) :]
            try:
                source_body = _git(history_root, "show", f"{selected}:{source_path}")
                if source_body is None:
                    raise ValueError("source blob is unavailable")
                bodies = [source_body]
                if unit in acknowledged_sources and retained in archive_paths:
                    retained_body = _git(history_root, "show", f"{commit}:{retained}")
                    if retained_body is None:
                        raise ValueError("first retained blob is unavailable")
                    bodies.append(retained_body)
            except ValueError as error:
                findings.append(
                    f"{retained}: frozen link extraction unavailable: {error}"
                )
                continue
            for body in bodies:
                try:
                    links = local_markdown_links(body)
                except ValueError as error:
                    findings.append(
                        f"{retained}: frozen link extraction unavailable: {error}"
                    )
                    continue
                for link, fragment in links:
                    target = (
                        posixpath.normpath(
                            link.lstrip("/")
                            if link.startswith("/")
                            else posixpath.join(posixpath.dirname(source_path), link)
                        )
                        if link
                        else source_path
                    )
                    if target.startswith("../") or target not in tree:
                        if target not in tree and any(
                            path.startswith(target.rstrip("/") + "/") for path in tree
                        ):
                            continue
                        findings.append(
                            f"{retained}: historical link {link!r} missing at {selected}:{target}"
                        )
                        continue
                    if fragment:
                        key = (selected, target)
                        if key not in blob_cache:
                            blob_cache[key] = _git(
                                history_root, "show", f"{selected}:{target}"
                            )
                        if blob_cache[key] is None or not _anchor_present(
                            blob_cache[key], fragment
                        ):
                            findings.append(
                                f"{retained}: historical anchor #{fragment} missing at {selected}:{target}"
                            )
    return list(dict.fromkeys(findings))
