#!/usr/bin/env python3
"""Validate exact root-router roles without turning routers into policy stores."""

from __future__ import annotations

import stat
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from commonmark_blocks import _parse_commonmark_blocks  # noqa: E402
from commonmark_inline import _inline_context_index, _normalize_link  # noqa: E402
from commonmark_projection import (  # noqa: E402
    _body_without_frontmatter,
    _first_h1,
    _headings,
    _markdown_projection,
    _semantic_projection,
    _without_inline_code,
    _without_raw_html_code,
)
from commonmark_references import _commonmark_lines  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class RouterDiagnostic:
    path: str
    code: str
    message: str


ROUTER_SPECS = {
    "AGENTS.md": {
        "h1": "AGENTS.md",
        "role": "Common agent entrypoint for every provider.",
        "sections": ("Start Here",),
        "links": (
            ".agents/governance/bootstrap.md",
            ".agents/governance/approval-boundaries.md",
            ".agents/governance/postflight.md",
            ".agents/roles/README.md",
            ".agents/skills/README.md",
            ".claude/README.md",
            ".codex/README.md",
        ),
        "exact_links": True,
        "section_links": {
            "Start Here": (
                ".agents/governance/bootstrap.md",
                ".agents/governance/approval-boundaries.md",
                ".agents/governance/postflight.md",
                ".agents/roles/README.md",
                ".agents/skills/README.md",
                ".claude/README.md",
                ".codex/README.md",
            ),
        },
        # Every provider loads the common entry, so one provider's native
        # syntax belongs in that provider's surface, not here.
        "forbidden_tokens": (
            "spawn_agent",
            "agent_type",
            "fork_turns",
            ".codex/agents",
        ),
        "section_path_routes": {
            "Start Here": ("docs/99.templates/registry.json",),
        },
        "max_lines": 60,
        "max_section_lines": 25,
    },
    "CLAUDE.md": {
        "h1": "CLAUDE.md",
        "role": "Thin Claude runtime shim.",
        "sections": ("Runtime Route",),
        "imports": (
            "AGENTS.md",
            ".agents/governance/bootstrap.md",
            ".agents/governance/approval-boundaries.md",
        ),
        "links": (
            ".claude/README.md",
            ".agents/governance/bootstrap.md",
            ".agents/governance/approval-boundaries.md",
            ".agents/governance/postflight.md",
            ".agents/roles/README.md",
            ".agents/skills/README.md",
        ),
        "exact_links": True,
        "section_links": {
            "Runtime Route": (
                ".claude/README.md",
                ".agents/governance/bootstrap.md",
                ".agents/governance/approval-boundaries.md",
                ".agents/governance/postflight.md",
                ".agents/roles/README.md",
                ".agents/skills/README.md",
            ),
        },
        "section_path_routes": {
            "Runtime Route": ("docs/99.templates/registry.json",),
        },
        "max_lines": 40,
        "max_section_lines": 20,
    },
}

ROLE_MARKERS = tuple(spec["role"] for spec in ROUTER_SPECS.values())

PROVIDER_DELTA_MARKERS = {
    "CLAUDE.md": "remains the common policy authority",
}


def _diagnostic(path: str, code: str, message: str) -> RouterDiagnostic:
    return RouterDiagnostic(path=path, code=code, message=message)


def _read_text(
    root: Path, path: str, diagnostics: list[RouterDiagnostic]
) -> str | None:
    candidate = root / path
    if candidate.is_symlink():
        diagnostics.append(
            _diagnostic(path, "ROUTER_SYMLINK", "router surfaces must be regular files")
        )
        return None
    try:
        return candidate.read_text(encoding="utf-8")
    except FileNotFoundError:
        diagnostics.append(
            _diagnostic(path, "ROUTER_MISSING", "required router surface is missing")
        )
    except UnicodeError:
        diagnostics.append(
            _diagnostic(path, "ROUTER_ENCODING", "router must be valid UTF-8")
        )
    except OSError as exc:
        diagnostics.append(
            _diagnostic(path, "ROUTER_UNREADABLE", f"router is unreadable: {exc}")
        )
    return None


def _markdown_targets(
    text: str,
    definitions: dict[str, str],
) -> tuple[str, ...]:
    """Resolve rendered anchors from the shared inline context index."""

    return _inline_context_index(text, definitions).targets


def _links(path: str, text: str) -> set[str]:
    links: set[str] = set()
    parsed = _parse_commonmark_blocks(_body_without_frontmatter(text))
    definitions = dict(parsed.definitions)
    for segment in parsed.inline_segments:
        projected = _without_raw_html_code(
            segment.text,
            definitions=definitions,
        )
        for raw_target in _markdown_targets(projected, definitions):
            target = _normalize_link(path, raw_target)
            if target is not None:
                links.add(target)
    return links


def _section_text(text: str, section: str) -> str:
    lines: list[str] = []
    active = False
    semantic_lines = _commonmark_lines(_semantic_projection(text))
    block_lines = _commonmark_lines(_markdown_projection(text))
    for index, line in enumerate(semantic_lines):
        if line.startswith("## "):
            active = line[3:].strip() == section
            continue
        if active:
            lines.append(block_lines[index])
    return "\n".join(lines).strip()


def _nonempty_section_lines(text: str, section: str) -> list[str]:
    return [line for line in _section_text(text, section).splitlines() if line.strip()]


def _section_line_counts(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    section: str | None = None
    for line in _semantic_projection(text).splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            counts[section] = 0
            continue
        if line.startswith("# "):
            continue
        if section is not None and line.strip():
            counts[section] += 1
    return counts


def _validate_router(
    path: str,
    text: str,
    spec: dict[str, object],
    diagnostics: list[RouterDiagnostic],
) -> None:
    if text.startswith("---\n"):
        diagnostics.append(
            _diagnostic(
                path, "ROUTER_FRONTMATTER", "native routers must not use Frontmatter"
            )
        )

    h1s = _headings(text, 1)
    if h1s != (spec["h1"],):
        diagnostics.append(
            _diagnostic(
                path,
                "ROUTER_H1",
                f"expected exactly one H1 `{spec['h1']}`; found {h1s!r}",
            )
        )

    role_line = f"> {spec['role']}"
    prose = _without_inline_code(_semantic_projection(text))
    if prose.splitlines().count(role_line) != 1:
        diagnostics.append(
            _diagnostic(
                path, "ROUTER_ROLE", f"expected exactly one role marker `{role_line}`"
            )
        )

    sections = _headings(text, 2)
    if sections != spec["sections"]:
        diagnostics.append(
            _diagnostic(
                path,
                "ROUTER_SECTIONS",
                f"expected H2 sequence {spec['sections']!r}; found {sections!r}",
            )
        )

    actual_links = _links(path, text)
    if "imports" in spec:
        imports = tuple(
            line.strip()[1:]
            for line in _semantic_projection(text).splitlines()
            if line.strip().startswith("@")
        )
        if imports != spec["imports"]:
            diagnostics.append(
                _diagnostic(
                    path,
                    "ROUTER_IMPORTS",
                    "expected only the ordered common entry, bootstrap and approval imports",
                )
            )
    found_tokens = [
        token for token in spec.get("forbidden_tokens", ()) if token in text
    ]
    if found_tokens:
        diagnostics.append(
            _diagnostic(
                path,
                "ROUTER_PROVIDER_SYNTAX",
                f"provider-specific syntax belongs in its native surface: {found_tokens}",
            )
        )
    missing_links = sorted(set(spec["links"]) - actual_links)
    if missing_links:
        diagnostics.append(
            _diagnostic(
                path, "ROUTER_LINK", f"missing semantic Markdown links: {missing_links}"
            )
        )
    if spec.get("exact_links"):
        unexpected_links = sorted(actual_links - set(spec["links"]))
        if unexpected_links:
            diagnostics.append(
                _diagnostic(
                    path,
                    "ROUTER_LINK_UNEXPECTED",
                    f"unexpected semantic Markdown links: {unexpected_links}",
                )
            )

    # A router routes to the Stage 99 Registry, but the Documentation Protocol
    # forbids a link from outside `docs/` into a numbered stage. The route is
    # therefore required as a repository-relative path in a code span, so the
    # router still names it and the reader still finds it.
    for section, required_paths in dict(spec.get("section_path_routes", {})).items():
        section_text = _section_text(text, section)
        missing_paths = sorted(
            route for route in required_paths if f"`{route}`" not in section_text
        )
        if missing_paths:
            diagnostics.append(
                _diagnostic(
                    path,
                    "ROUTER_SECTION_PATH_ROUTE",
                    f"section `{section}` is missing path routes: {missing_paths}",
                )
            )

    for section, required_links in dict(spec.get("section_links", {})).items():
        section_links = _links(path, _section_text(text, section))
        missing_section_links = sorted(set(required_links) - section_links)
        if missing_section_links:
            diagnostics.append(
                _diagnostic(
                    path,
                    "ROUTER_SECTION_LINK",
                    f"section `{section}` is missing routes: {missing_section_links}",
                )
            )

    line_count = len(text.splitlines())
    if line_count > int(spec["max_lines"]):
        diagnostics.append(
            _diagnostic(
                path,
                "ROUTER_SIZE",
                f"{line_count} lines exceeds limit {spec['max_lines']}",
            )
        )

    for section, count in _section_line_counts(text).items():
        if count > int(spec["max_section_lines"]):
            diagnostics.append(
                _diagnostic(
                    path,
                    "ROUTER_SECTION_SIZE",
                    f"section `{section}` has {count} non-empty lines; limit is {spec['max_section_lines']}",
                )
            )


def _validate_unique_roles(root: Path, diagnostics: list[RouterDiagnostic]) -> None:
    occurrences: dict[str, list[str]] = {marker: [] for marker in ROLE_MARKERS}
    expected_h1s = {spec["h1"]: path for path, spec in ROUTER_SPECS.items()}
    h1_occurrences: dict[str, list[str]] = {heading: [] for heading in expected_h1s}

    for candidate in sorted(root.glob("*.md")):
        if candidate.name.startswith(".") or not candidate.is_file():
            continue
        try:
            text = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        projected = _without_inline_code(_semantic_projection(text))
        for marker in ROLE_MARKERS:
            if projected.splitlines().count(f"> {marker}"):
                occurrences[marker].append(candidate.name)
        h1 = _first_h1(text)
        if h1 in h1_occurrences:
            h1_occurrences[h1].append(candidate.name)

    for marker, paths in occurrences.items():
        if len(paths) != 1:
            diagnostics.append(
                _diagnostic(
                    ".", "ROUTER_ROLE_DUPLICATE", f"role `{marker}` occurs in {paths!r}"
                )
            )
    for heading, paths in h1_occurrences.items():
        if paths != [expected_h1s[heading]]:
            diagnostics.append(
                _diagnostic(
                    ".", "ROUTER_H1_DUPLICATE", f"H1 `{heading}` occurs in {paths!r}"
                )
            )


def _validate_current_authority_files(
    root: Path, diagnostics: list[RouterDiagnostic]
) -> None:
    """Check physical boundaries and UTF-8 readability of current authority."""

    stage00 = root / ".agents"
    files = [root / "AGENTS.md", root / "CLAUDE.md"]
    pending = [stage00]
    while pending:
        candidate = pending.pop()
        relative = candidate.relative_to(root).as_posix()
        try:
            mode = candidate.lstat().st_mode
            if stat.S_ISLNK(mode):
                diagnostics.append(
                    _diagnostic(
                        relative,
                        "ROUTER_SYMLINK",
                        "common authority must not use symlinks",
                    )
                )
                continue
            if candidate.is_mount():
                diagnostics.append(
                    _diagnostic(
                        relative,
                        "ROUTER_UNREADABLE",
                        "common authority must not traverse mounts",
                    )
                )
                continue
            if stat.S_ISDIR(mode):
                pending.extend(candidate.iterdir())
            elif stat.S_ISREG(mode) and candidate.suffix == ".md":
                files.append(candidate)
        except FileNotFoundError:
            continue
        except OSError as exc:
            diagnostics.append(
                _diagnostic(
                    relative,
                    "ROUTER_UNREADABLE",
                    f"cannot inspect common authority: {exc}",
                )
            )
    for path in sorted({candidate for candidate in files if candidate.is_file()}):
        relative_path = path.relative_to(root).as_posix()
        if path.is_symlink() or path.is_mount():
            continue
        try:
            path.read_text(encoding="utf-8")
        except UnicodeError:
            diagnostics.append(
                _diagnostic(
                    relative_path,
                    "ROUTER_AUTHORITY_ENCODING",
                    "current authority must be valid UTF-8",
                )
            )
            continue
        except OSError as exc:
            diagnostics.append(
                _diagnostic(
                    relative_path,
                    "ROUTER_AUTHORITY_UNREADABLE",
                    f"unable to inspect current authority: {exc}",
                )
            )


def validate_current_authority_files(
    root: Path = ROOT,
) -> tuple[RouterDiagnostic, ...]:
    """Return diagnostics for current authority file boundaries and readability."""

    diagnostics: list[RouterDiagnostic] = []
    _validate_current_authority_files(root, diagnostics)
    return tuple(diagnostics)


def validate_root_router_contracts(
    root: Path = ROOT,
) -> tuple[RouterDiagnostic, ...]:
    """Return fail-closed diagnostics for the stable root-router surfaces."""

    diagnostics: list[RouterDiagnostic] = []
    texts: dict[str, str] = {}
    for path, spec in ROUTER_SPECS.items():
        text = _read_text(root, path, diagnostics)
        if text is None:
            continue
        texts[path] = text
        _validate_router(path, text, spec, diagnostics)

    _validate_unique_roles(root, diagnostics)
    diagnostics.extend(validate_current_authority_files(root))

    for path, marker in PROVIDER_DELTA_MARKERS.items():
        text = texts.get(path)
        if (
            text is not None
            and _without_inline_code(_semantic_projection(text)).count(marker) != 1
        ):
            diagnostics.append(
                _diagnostic(
                    path,
                    "ROUTER_PROVIDER_DELTA_BOUNDARY",
                    "missing exact provider-delta boundary",
                )
            )

    governance = root / "GOVERNANCE.md"
    if governance.exists() or governance.is_symlink():
        diagnostics.append(
            _diagnostic(
                "GOVERNANCE.md",
                "ROUTER_DUPLICATE_GOVERNANCE",
                "duplicate root governance surface must be absent",
            )
        )

    return tuple(diagnostics)


def validate_doc_governance() -> int:
    """Expose root-router semantics through the public runtime command."""

    diagnostics = validate_root_router_contracts()
    if diagnostics:
        print("Root-router contract validation failed:")
        for diagnostic in diagnostics:
            print(f"[{diagnostic.code}] {diagnostic.path}: {diagnostic.message}")
        return 1
    print("Root-router contract validation passed.")
    return 0
