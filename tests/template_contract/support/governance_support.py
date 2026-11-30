#!/usr/bin/env python3
"""Share the governance runtime scan helpers and registry handles."""

from __future__ import annotations


from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]

for import_root in (
    ROOT,
    ROOT / "scripts/lib",
    ROOT / "scripts/validation",
):
    if str(import_root) not in sys.path:
        sys.path.insert(0, str(import_root))

from root_router_contracts import _links  # noqa: E402
import runtime as runtime_owner  # noqa: E402

runtime_contracts = runtime_owner.runtime_contracts

runtime_scan = runtime_contracts.runtime_scan

REGISTRY_PATH = ROOT / "docs/99.templates/registry.json"

PROVIDER_README_PATH = Path(".agents/governance/README.md")

from scripts.lib import document_contracts as contracts  # noqa: E402
from scripts.validation import docs_inventory  # noqa: E402

CURRENT_AUTHORITY_ROOTS = (
    ROOT / "README.md",
    ROOT / "AGENTS.md",
    ROOT / "CLAUDE.md",
    ROOT / ".claude",
    ROOT / ".codex",
    ROOT / ".agents",
    ROOT / "docs/99.templates",
    ROOT / "scripts",
    ROOT / ".github",
)

ACTIVE_CONTROL_RELATIVE_ROOTS = (
    ".claude",
    ".codex",
    ".agents",
    "docs/01.requirements",
    "docs/02.architecture",
    "docs/05.operations",
    "docs/99.templates",
    "scripts",
    ".github",
)

ACTIVE_CONTROL_TEXT_SUFFIXES = {
    "",
    ".json",
    ".md",
    ".py",
    ".sh",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}

COMMON_ROUTING_LINKS = frozenset(
    {
        ".agents/governance/bootstrap.md",
        ".agents/governance/approval-boundaries.md",
        ".agents/roles/README.md",
    }
)

# The Registry is still a required route from a common routing summary. It is
# not a required *link*: the Documentation Protocol forbids a link from outside
# `docs/` into a numbered stage, so the route is carried as a code-span path.
COMMON_ROUTING_PATH_ROUTES = frozenset({"docs/99.templates/registry.json"})

ACTIONABLE_CHANGE_ROUTE = re.compile(r"`(?P<route>docs/03\.specs/[^`\s]+)`")

EXPLICIT_DIAGNOSTIC = re.compile(
    r"\b(?:diagnostic|retired|invalid|stale|former)\b|"
    r"\b(?:do not|never)\s+(?:use|create|author|write)\b",
    re.IGNORECASE,
)

EXACT_ROLE_COUNT_CLAIM = re.compile(
    r"\bexact\s+[0-9]+\s+(?:provider-neutral\s+)?roles\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class AuthoringRouteFinding:
    path: str
    text: str


def active_authoring_authority_files(root: Path = ROOT) -> tuple[Path, ...]:
    files = [
        root / relative
        for relative in (
            "README.md",
            "AGENTS.md",
            "CLAUDE.md",
            "CONTRIBUTING.md",
            "DESIGN.md",
            ".github/PULL_REQUEST_TEMPLATE.md",
            ".agents/README.md",
            ".agents/governance/sdlc.md",
            "docs/03.specs/README.md",
            "docs/99.templates/README.md",
            "scripts/lib/document_lifecycle.py",
            "scripts/validation/readiness.py",
        )
    ]
    files.extend(sorted((root / ".agents/governance").glob("*.md")))
    files.extend(sorted((root / ".agents/skills").glob("*/SKILL.md")))
    files.extend(
        path
        for path in sorted((root / "docs/05.operations/guides").glob("*.md"))
        if re.search(r'(?m)^status:\s*"?active"?\s*$', path.read_text(encoding="utf-8"))
    )
    files.extend(sorted((root / "docs/99.templates/templates").rglob("README.md")))
    return tuple(sorted({path for path in files if path.is_file()}))


def _registered_spec_targets(root: Path) -> tuple[str, ...]:
    registry_path = root / "docs/99.templates/registry.json"
    if not registry_path.is_file():
        raise ValueError("registry is missing")
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError("registry is malformed") from error

    profiles = registry.get("profiles") if isinstance(registry, dict) else None
    if not isinstance(profiles, list) or not profiles:
        raise ValueError("registry profiles must be a non-empty list")

    spec_targets: list[str] = []
    for profile in profiles:
        if not isinstance(profile, dict) or not isinstance(profile.get("id"), str):
            raise ValueError("registry profile is malformed")
        targets = profile.get("targets")
        if (
            not isinstance(targets, list)
            or not targets
            or any(not isinstance(target, str) or not target for target in targets)
        ):
            raise ValueError("registry profile targets must be non-empty strings")
        spec_targets.extend(
            target for target in targets if target.startswith("docs/03.specs/")
        )

    if not spec_targets:
        raise ValueError("registry has no current Spec Package targets")
    return tuple(spec_targets)


def _target_sample(target: str, *, package_id: str = "0000") -> str:
    sample = target
    for digit in package_id:
        sample = sample.replace("[0-9]", digit, 1)
    return sample.replace("[0-9]", "0").replace("*", "example")


def _authoring_route_glob(route: str) -> str:
    route_glob = route.replace("####", "[0-9][0-9][0-9][0-9]")
    route_glob = re.sub(r"<(?:id|slug|title)>", "*", route_glob)
    route_glob = re.sub(r"\$(?:SLUG|FEATURE(?:_ID|_OR_SYSTEM)?)", "*", route_glob)
    route_glob = re.sub(r"(?<=-)slug(?=/|\.|$)", "*", route_glob)
    if route_glob.endswith("/"):
        route_glob += "**"
    return route_glob


def scan_active_authoring_routes(
    root: Path = ROOT,
) -> tuple[AuthoringRouteFinding, ...]:
    registry_path = "docs/99.templates/registry.json"
    try:
        spec_targets = _registered_spec_targets(root)
    except ValueError as error:
        return (AuthoringRouteFinding(registry_path, str(error)),)

    findings: list[AuthoringRouteFinding] = []
    for path in active_authoring_authority_files(root):
        for number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if EXPLICIT_DIAGNOSTIC.search(line):
                continue
            for match in ACTIONABLE_CHANGE_ROUTE.finditer(line):
                route = match.group("route")
                route_glob = _authoring_route_glob(route)
                fixed_id = re.search(r"docs/03\.specs/(?P<id>[0-9]{4})-", route)
                package_id = fixed_id.group("id") if fixed_id else "0000"
                if not any(
                    fnmatchcase(
                        _target_sample(target, package_id=package_id), route_glob
                    )
                    for target in spec_targets
                ):
                    findings.append(
                        AuthoringRouteFinding(
                            f"{path.relative_to(root).as_posix()}:{number}", route
                        )
                    )
    return tuple(findings)


def active_runtime_files() -> tuple[Path, ...]:
    roots = (
        ROOT / ".agents",
        ROOT / ".claude",
        ROOT / ".codex",
        ROOT / "scripts/lib",
        ROOT / "scripts/validation/runtime.py",
        ROOT / "scripts/validation/runtime_scan.py",
        ROOT / "scripts/validation/runtime_contracts.py",
        ROOT / "scripts/validation/runtime_boundaries.py",
        ROOT / "scripts/validation/skill_quality.py",
        ROOT / "scripts/validation/delivery.py",
        ROOT / "scripts/validation/delivery_scan.py",
        ROOT / "scripts/validation/workflow_shape.py",
        ROOT / "scripts/validation/workflow_roles.py",
        ROOT / "scripts/validation/repo_metadata.py",
        ROOT / "scripts/validation/workspace.py",
        ROOT / "scripts/validation/readiness.py",
        ROOT / "scripts/validation/docs_scan.py",
        ROOT / "scripts/validation/docs_inventory.py",
        ROOT / "scripts/validation/docs_topology.py",
        ROOT / "scripts/validation/docs_links.py",
        ROOT / "scripts/validation/docs_prose.py",
        ROOT / "scripts/validation/spec_evidence.py",
        ROOT / "scripts/qa/validate-security.sh",
        ROOT / ".github/CODEOWNERS",
        ROOT / ".github/labeler.yml",
    )
    files: list[Path] = [ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "CLAUDE.md"]
    for root in roots:
        if root.is_file():
            files.append(root)
        elif root.is_dir():
            files.extend(path for path in root.rglob("*") if path.is_file())
    return tuple(sorted(set(files)))


def current_authority_residue_findings(
    roots: tuple[Path, ...], retired_terms: tuple[str, ...]
) -> tuple[str, ...]:
    findings: list[str] = []
    for root in roots:
        for path in (root,) if root.is_file() else root.rglob("*"):
            if (
                not path.is_file()
                or path.suffix in {".pyc", ".pyo"}
                or "__pycache__" in path.parts
                or path.is_relative_to(ROOT / "tests/template_contract")
            ):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            if any(retired in text for retired in retired_terms):
                findings.append(path.as_posix())
    return tuple(findings)


def current_authority_files(
    roots: tuple[Path, ...], repository_root: Path = ROOT
) -> tuple[Path, ...]:
    result = subprocess.run(
        [
            "git",
            "-C",
            str(repository_root),
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("unable to inspect current-authority files")
    tracked = (repository_root / path for path in result.stdout.split("\0") if path)
    return tuple(
        path
        for path in tracked
        if path.is_file() and not path.is_symlink()
        if any(path == root or path.is_relative_to(root) for root in roots)
    )


def active_control_text_files(root: Path = ROOT) -> tuple[Path, ...]:
    files = {path for path in root.glob("*.md") if path.is_file()}
    docs_hub = root / "docs/README.md"
    if docs_hub.is_file():
        files.add(docs_hub)
    for relative in ACTIVE_CONTROL_RELATIVE_ROOTS:
        surface = root / relative
        if not surface.is_dir():
            continue
        files.update(
            path
            for path in surface.rglob("*")
            if path.is_file()
            and path.suffix in ACTIVE_CONTROL_TEXT_SUFFIXES
            and "__pycache__" not in path.parts
            and not path.is_relative_to(root / "tests/template_contract")
        )
    return tuple(sorted(files))


IDENTIFIER = re.compile(r"\b[A-Za-z][A-Za-z0-9_]*\b")

CAMEL_SEGMENT = re.compile(r"[A-Z]+(?=[A-Z][a-z]|[0-9]|\Z)|[A-Z]?[a-z]+|[0-9]+")

KOREAN_GATE = re.compile("게이트")

CANONICAL_GATE_TOKENS = {
    "SCOPE_GATE",
    "AUTHORIZATION_GATE",
    "INTEGRATION_GATE",
}

CANONICAL_GATE_OWNER = ".agents/governance/sdlc-gates.md"

STRONG_AUTOMATION_QUALIFIERS = frozenset(
    {
        "automatic",
        "automatically",
        "automate",
        "automates",
        "automated",
        "automating",
        "automation",
        "automations",
        "programmatic",
        "programmatically",
        "programmed",
        "script",
        "scripts",
        "scripted",
        "scripting",
    }
)

MECHANISM_GATE_QUALIFIERS = frozenset(
    {"ci", "workflow", "workflows", "software", "machine", "machines"}
)

ALTERNATIVE_GATE_QUALIFIERS = frozenset({"validation", "security", "coverage"})

MARKDOWN_LINK_DESTINATION = re.compile(r"\]\([^\n)]*\)")

INITIALISM = re.compile(r"(?<![A-Za-z0-9_])(?:[A-Za-z]\.){2,}(?![A-Za-z0-9_])")


def gate_occurrences(text: str) -> tuple[tuple[int, int], ...]:
    spans = {match.span() for match in KOREAN_GATE.finditer(text)}
    for match in IDENTIFIER.finditer(text):
        identifier = match.group()
        if "_" in identifier:
            segments = tuple(part.casefold() for part in identifier.split("_"))
        elif identifier.casefold() in {"gate", "gates"}:
            segments = (identifier.casefold(),)
        elif identifier.islower() or identifier.isupper():
            segments = (identifier.casefold(),)
        else:
            segments = tuple(
                part.casefold() for part in CAMEL_SEGMENT.findall(identifier)
            )
        if "gate" in segments or "gates" in segments:
            spans.add(match.span())
    return tuple(sorted(spans))


def gate_sentence_scan_view(text: str) -> str:
    view = list(text)
    for match in MARKDOWN_LINK_DESTINATION.finditer(text):
        view[match.start() : match.end()] = " " * (match.end() - match.start())
    for match in INITIALISM.finditer(text):
        for index in range(match.start(), match.end()):
            if view[index] == ".":
                view[index] = " "
    for match in re.finditer(r"(?<=\S)\.(?=\S)", "".join(view)):
        view[match.start()] = " "
    paragraph_newlines = {
        index
        for match in re.finditer(r"(?=(\n[ \t]*\n))", text)
        for index in range(match.start(1), match.end(1))
        if text[index] == "\n"
    }
    for index, character in enumerate(text):
        if character == "\n" and index not in paragraph_newlines:
            view[index] = " "
    return "".join(view)


def allowed_gate_spans(relative: str, text: str) -> tuple[tuple[int, int], ...]:
    canonical_names = re.compile(
        r"\b(?:Scope|Authorization|Integration)(?:[ \t]+|\n[ \t]*)Gate\b"
    )
    patterns = (
        re.compile(r"\b(?:SCOPE_GATE|AUTHORIZATION_GATE|INTEGRATION_GATE)\b"),
        re.compile(r"\bsdlc-gates\.md\b"),
        re.compile(r"(?m)^(?:title:\s*[\"']?|#+\s+)SDLC Gates[\"']?\s*$"),
        re.compile(r"\[SDLC Gates\]\([^\n)]*sdlc-gates\.md(?:#[^)]*)?\)"),
        re.compile(r"\|\s*SDLC Gates\s*\|"),
        re.compile(
            r"\b(?:is\s+not\s+an\s+SDLC\s+Gate|"
            r"are\s+not\s+SDLC\s+Gates)\b"
        ),
    )
    if relative == CANONICAL_GATE_OWNER:
        patterns += (
            re.compile(
                r"(?m)^\| Gate \| Transition \| Entry criteria \| Exit evidence \|$"
            ),
            re.compile(r"`gate`: one transition in the table above"),
        )
    spans = [match.span() for pattern in patterns for match in pattern.finditer(text)]
    sentence_view = gate_sentence_scan_view(text)
    for match in canonical_names.finditer(text):
        start = max(sentence_view.rfind(mark, 0, match.start()) for mark in ".!?\n") + 1
        ends = (sentence_view.find(mark, match.end()) for mark in ".!?\n")
        end = min((index for index in ends if index >= 0), default=len(text))
        words = re.findall(r"[A-Za-z]+", sentence_view[start:end].casefold())
        gate_words = re.findall(r"[A-Za-z]+", match.group().casefold())
        direct_negative = words == [*gate_words, "is", "not", "automated"]
        prefix_words = re.findall(
            r"[A-Za-z]+", sentence_view[start : match.start()].casefold()
        )
        alternative_name = bool(set(prefix_words[-1:]) & ALTERNATIVE_GATE_QUALIFIERS)
        automated = bool(set(words) & STRONG_AUTOMATION_QUALIFIERS)
        mechanism_name = bool(set(prefix_words) & MECHANISM_GATE_QUALIFIERS)
        if direct_negative or not (alternative_name or automated or mechanism_name):
            spans.append(match.span())
    return tuple(spans)


def reserved_transition_vocabulary_findings(
    root: Path = ROOT,
) -> tuple[str, ...]:
    findings: list[str] = []
    for path in active_control_text_files(root):
        relative = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8")
        allowed = allowed_gate_spans(relative, text)
        for start, end in gate_occurrences(text):
            if text[start:end] in CANONICAL_GATE_TOKENS or any(
                span_start <= start and end <= span_end
                for span_start, span_end in allowed
            ):
                continue
            line_number = text.count("\n", 0, start) + 1
            line = text.splitlines()[line_number - 1].strip()
            findings.append(f"{relative}:{line_number}: {line}")
    return tuple(dict.fromkeys(findings))


def registered_provider_paths(
    root: Path = ROOT,
    *,
    registry: contracts.DocumentRegistry | None = None,
) -> frozenset[str]:
    if registry is None:
        registry, diagnostics = contracts.load_registry(
            root / "docs/99.templates/registry.json",
            repo_root=root,
        )
        if registry is None or diagnostics:
            raise AssertionError(f"registry resolution failed: {diagnostics}")

    profiles = tuple(
        profile for profile in registry.profiles if profile.id == "governance:provider"
    )
    if len(profiles) != 1:
        raise AssertionError("governance:provider must resolve exactly once")
    profile = profiles[0]
    if profile.document_type != "governance" or profile.lifecycle_class != "authority":
        raise AssertionError("governance:provider must remain governance authority")
    provider_parent = PROVIDER_README_PATH.parent
    paths: set[str] = set()
    for target in profile.targets:
        matches = tuple(sorted(path for path in root.glob(target) if path.is_file()))
        if not matches:
            raise AssertionError(f"provider target has no current file: {target}")
        for path in matches:
            relative = path.relative_to(root).as_posix()
            if Path(relative).parent != provider_parent:
                raise AssertionError(
                    f"provider target is outside the provider catalog: {relative}"
                )
            if relative in paths:
                raise AssertionError(
                    f"provider target resolves more than once: {relative}"
                )
            paths.add(relative)
    return frozenset(paths)


class GovernanceRuntimeContractTestsBase(unittest.TestCase):
    """Share the fixtures every GovernanceRuntimeContractTests concern uses."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, diagnostics = contracts.load_registry(
            REGISTRY_PATH, repo_root=ROOT
        )
        if cls.registry is None or diagnostics:
            raise AssertionError(diagnostics)
