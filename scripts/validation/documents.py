#!/usr/bin/env python3
"""Registered document structure, identity, links, and lifecycle CLI."""

from __future__ import annotations

import argparse
from datetime import date
import json
import os
from pathlib import Path
from pathlib import PurePosixPath
import stat
import sys


SCRIPT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SCRIPT_ROOT / "scripts/lib"))

from document_contracts import (  # noqa: E402
    Diagnostic,
    DocumentRegistry,
    _posix_glob_match,
    load_registry,
    load_registry_for_paths,
    load_registry_structure,
    parse_frontmatter,
    parse_profile_frontmatter,
    validate_archive_assessments,
    assess_archive_envelopes,
    validate_frozen_archive_history,
    validate_issued_identity_history,
    validate_template_asset,
)
import document_lifecycle  # noqa: E402
from lifecycle_types import LifecycleDocument  # noqa: E402
from markdown_links import local_markdown_link_paths, local_markdown_link_occurrences  # noqa: E402
from archive_citations import (  # noqa: E402
    _anchor_present,
    assess_archive_citation,
    frozen_source_link_findings,
)
from registry_loading import resolve_profile  # noqa: E402
from frozen_generation import (  # noqa: E402
    frozen_registry_generations,
    is_frozen_archive_source as _is_frozen_archive_source,
)
from document_validation import read_diagnostic as _read_diagnostic  # noqa: E402
from archive_invocation import archive_invocation_context  # noqa: E402
from document_invocation import validated_document_and_parse  # noqa: E402
from task_effective import effective_task  # noqa: E402
from task_status_sync import run_sync_status  # noqa: E402
from spec_plan_authority import (  # noqa: E402
    select_contract_generation,
    selector_invocation,
    ContractSelectionError,
)
from execution_cli import run_execution  # noqa: E402
from document_projection import (
    lifecycle_text as _lifecycle_text,
    lifecycle_relation as _lifecycle_relation,
    lifecycle_date as _lifecycle_date,
)  # noqa: E402


DEFAULT_REGISTRY = "docs/99.templates/registry.json"
ARCHIVE_PREFIX = "docs/98.archive/"
CLI_AUTHORITY = "document-contract-validator"
GOVERNANCE_CONSUMER_STAGE00_ROOT = ".agents"
SDLC_CONSUMER_STAGE_CONSUMER_ROOTS = frozenset(
    {
        "docs/01.requirements",
        "docs/02.architecture",
        "docs/03.specs",
        "docs/05.operations",
    }
)
SDLC_CONSUMER_EMPTY_STAGE_ROOTS = frozenset()


class CliUsageError(ValueError):
    """Raised for deterministic CLI parsing and selector failures."""


class DocumentArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CliUsageError(message)


def _parser() -> DocumentArgumentParser:
    parser = DocumentArgumentParser(
        description="Validate the document contract registry, templates, or outputs."
    )
    parser.add_argument("--root", default=str(SCRIPT_ROOT))
    parser.add_argument("--registry", default=DEFAULT_REGISTRY)
    parser.add_argument(
        "--mode",
        required=True,
        choices=("registry", "templates", "paths", "all"),
    )
    parser.add_argument("--path", action="append", default=[])
    parser.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def _is_archive(path: str) -> bool:
    return path == "docs/98.archive" or path.startswith(ARCHIVE_PREFIX)


def _safe_selector(root: Path, selector: str) -> tuple[Path | None, str | None]:
    if not selector or "\\" in selector or selector.startswith("/") or "//" in selector:
        return None, "selector must be a normalized repository-relative POSIX path"
    relative = PurePosixPath(selector)
    if selector != "." and (
        relative.as_posix() != selector
        or any(part in {"", ".", ".."} for part in relative.parts)
    ):
        return None, "selector must not contain traversal or redundant segments"

    candidate = root
    if selector != ".":
        for part in relative.parts:
            candidate /= part
            if candidate.is_symlink():
                return None, "selector must not contain a symlink component"
    try:
        candidate.resolve(strict=False).relative_to(root.resolve())
    except ValueError:
        return None, "selector escapes the repository root"
    if not candidate.exists():
        return None, "selector does not exist"
    return candidate, None


def _matches_governed_path(registry: DocumentRegistry, path: str) -> bool:
    return any(
        _posix_glob_match(target, path)
        for profile in registry.profiles
        for target in profile.targets
    )


def _walk_files(root: Path, directory: Path) -> list[str]:
    paths: list[str] = []
    for current, directory_names, file_names in os.walk(
        directory, topdown=True, followlinks=False
    ):
        current_path = Path(current)
        directory_names[:] = sorted(
            name
            for name in directory_names
            if name != ".git" and not (current_path / name).is_symlink()
        )
        for name in sorted(file_names):
            candidate = current_path / name
            if candidate.is_symlink() or not candidate.is_file():
                continue
            paths.append(candidate.relative_to(root).as_posix())
    return paths


def _expand_template_selectors(
    parser: argparse.ArgumentParser,
    root: Path,
    registry: DocumentRegistry,
    selectors: list[str],
) -> list[str]:
    registered = sorted({profile.template for profile in registry.profiles})
    if not selectors:
        return registered
    selected: set[str] = set()
    for selector in selectors:
        candidate, error = _safe_selector(root, selector)
        if error or candidate is None:
            parser.error(f"unsafe --path {selector!r}: {error}")
        relative = candidate.relative_to(root).as_posix()
        if candidate.is_file():
            if relative not in registered:
                parser.error(f"template --path is not registered: {selector}")
            selected.add(relative)
            continue
        prefix = "" if relative == "." else relative + "/"
        matches = [path for path in registered if path.startswith(prefix)]
        if not matches:
            parser.error(f"template directory selects no registered assets: {selector}")
        selected.update(matches)
    return sorted(selected)


def _expand_path_selectors(
    parser: argparse.ArgumentParser,
    root: Path,
    registry: DocumentRegistry,
    selectors: list[str],
) -> list[str]:
    selected: set[str] = set()
    for selector in selectors:
        candidate, error = _safe_selector(root, selector)
        if error or candidate is None:
            parser.error(f"unsafe --path {selector!r}: {error}")
        relative = candidate.relative_to(root).as_posix()
        if candidate.is_file():
            if not _matches_governed_path(registry, relative):
                parser.error(
                    f"paths --path is not a registered generated target: {selector}"
                )
            selected.add(relative)
            continue
        matches = [
            path
            for path in _walk_files(root, candidate)
            if _matches_governed_path(registry, path)
        ]
        if not matches and relative not in SDLC_CONSUMER_EMPTY_STAGE_ROOTS:
            parser.error(
                f"paths directory selects no registered generated targets: {selector}"
            )
        selected.update(matches)
    return sorted(selected)


def _discover_governed_paths(root: Path, registry: DocumentRegistry) -> list[str]:
    return sorted(
        path
        for path in _walk_files(root, root)
        if _matches_governed_path(registry, path)
    )


def _parse_registered_frontmatter(registry: DocumentRegistry, path: str, text: str):
    """Select native parsing only after exactly one Registry path match."""
    matches = [
        profile
        for profile in registry.profiles
        if any(_posix_glob_match(target, path) for target in profile.targets)
    ]
    if len(matches) == 1:
        return parse_profile_frontmatter(text, path=path, profile=matches[0])
    return parse_frontmatter(text, path=path)


def _diagnostic_payload(diagnostic: Diagnostic) -> dict[str, object | None]:
    return {
        "code": diagnostic.code,
        "path": diagnostic.path,
        "resolved_profile": diagnostic.profile,
        "actual": diagnostic.actual,
        "expected": diagnostic.expected,
        "authority": diagnostic.contract,
        "template": diagnostic.template,
        "fixability": diagnostic.fixable,
        "message": diagnostic.message,
    }


def _emit(
    output_format: str,
    *,
    mode: str,
    validated: int,
    diagnostics: list[Diagnostic],
    acknowledged_capture: tuple[Diagnostic, ...] = (),
) -> None:
    diagnostics = sorted(
        diagnostics,
        key=lambda item: (item.path, item.code, item.profile or "", item.message),
    )
    payload = {
        "mode": mode,
        "validated": validated,
        "diagnostics": [_diagnostic_payload(item) for item in diagnostics],
    }
    if acknowledged_capture:
        payload["acknowledged_capture"] = [
            _diagnostic_payload(item) for item in acknowledged_capture
        ]
    if output_format == "json":
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2))
        return
    print(f"mode={mode} validated={validated} diagnostics={len(diagnostics)}")
    for diagnostic in payload["diagnostics"]:
        fields = " ".join(
            # A diagnostic's `actual` can carry a registry control object, which
            # is not JSON-serializable. Reporting a failure must not itself fail:
            # fall back to its repr rather than raising over the report.
            f"{name}={json.dumps(value, ensure_ascii=False, sort_keys=True, default=repr)}"
            for name, value in diagnostic.items()
        )
        print(fields)
    for finding in payload.get("acknowledged_capture", ()):
        print(
            "acknowledged_capture "
            f"path={json.dumps(finding['path'])} code={finding['code']}"
        )


def _json_requested(arguments: list[str]) -> bool:
    if "--format=json" in arguments:
        return True
    return any(
        arguments[index] == "--format" and arguments[index + 1] == "json"
        for index in range(len(arguments) - 1)
    )


def _usage_diagnostic(message: str) -> Diagnostic:
    return Diagnostic(
        code="CLI_USAGE_ERROR",
        path="<cli>",
        profile=None,
        actual=message,
        expected="valid document-contract validator arguments",
        contract=CLI_AUTHORITY,
        template=None,
        fixable=False,
        message="Document-contract validator arguments are invalid.",
    )


def _execute(
    parser: DocumentArgumentParser,
    arguments: argparse.Namespace,
) -> int:
    root = Path(arguments.root).absolute()
    if root.is_symlink() or not root.is_dir():
        parser.error("--root must be an existing non-symlink directory")
    if Path(arguments.registry).is_absolute():
        parser.error("--registry must be repository-relative")
    registry_selector, registry_error = _safe_selector(root, arguments.registry)
    if registry_error or registry_selector is None or not registry_selector.is_file():
        parser.error(f"invalid --registry: {registry_error or 'not a regular file'}")

    if arguments.mode in {"registry", "all"} and arguments.path:
        parser.error(f"--path is not accepted with --mode {arguments.mode}")
    if arguments.mode == "paths" and not arguments.path:
        parser.error("--mode paths requires at least one --path")

    if arguments.mode == "paths":
        registry, diagnostics = load_registry_structure(registry_selector)
    else:
        registry, diagnostics = load_registry(registry_selector, repo_root=root)
    if registry is None:
        _emit(
            arguments.format,
            mode=arguments.mode,
            validated=1,
            diagnostics=diagnostics,
        )
        return 1

    if arguments.mode == "registry":
        _emit(arguments.format, mode=arguments.mode, validated=1, diagnostics=[])
        return 0

    selected_templates: list[str] = []
    selected_documents: list[str] = []
    if arguments.mode == "templates":
        selected_templates = _expand_template_selectors(
            parser, root, registry, arguments.path
        )
    elif arguments.mode == "paths":
        selected_documents = _expand_path_selectors(
            parser, root, registry, arguments.path
        )
        registry, diagnostics = load_registry_for_paths(
            registry_selector,
            repo_root=root,
            paths=selected_documents,
        )
        if registry is None:
            _emit(
                arguments.format,
                mode=arguments.mode,
                validated=len(selected_documents),
                diagnostics=diagnostics,
            )
            return 1
    else:
        selected_templates = _expand_template_selectors(parser, root, registry, [])
        selected_documents = _discover_governed_paths(root, registry)

    all_diagnostics: list[Diagnostic] = []
    parsed_documents = []
    for path in selected_templates:
        try:
            text = (root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            all_diagnostics.append(_read_diagnostic(path, registry, error))
            continue
        all_diagnostics.extend(validate_template_asset(registry, path=path, text=text))
    frozen_generations, generation_diagnostics = frozen_registry_generations(
        registry, root=root, paths=tuple(selected_documents)
    )
    all_diagnostics.extend(generation_diagnostics)
    unavailable_roots = {item.path for item in generation_diagnostics}
    for path in selected_documents:
        try:
            text = (root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            all_diagnostics.append(_read_diagnostic(path, registry, error))
            continue
        findings, parsed = validated_document_and_parse(
            registry,
            frozen_generations,
            unavailable_roots,
            path=path,
            text=text,
            root=root,
            parse_current=_parse_registered_frontmatter,
        )
        all_diagnostics.extend(findings)
        if parsed is not None:
            parsed_documents.append(parsed)

    acknowledged_capture: tuple[Diagnostic, ...] = ()
    if arguments.mode == "all":
        archive_context = archive_invocation_context(root)
        all_diagnostics.extend(
            validate_issued_identity_history(
                registry,
                tuple(parsed_documents),
                root=root,
            )
        )
        capture_admissions: set[str] = set()
        assessments, admitted_removals = validate_archive_assessments(
            registry,
            paths=tuple(selected_documents),
            root=root,
            capture_admissions=capture_admissions,
            archive_context=archive_context,
        )
        all_diagnostics.extend(assessments)
        frozen_findings = validate_frozen_archive_history(
            registry,
            paths=tuple(selected_documents),
            root=root,
            admitted_removals=admitted_removals,
            archive_context=archive_context,
        )
        all_diagnostics.extend(frozen_findings)
        envelope_findings, acknowledged_capture = assess_archive_envelopes(
            registry,
            paths=tuple(selected_documents),
            root=root,
            admitted_removals=admitted_removals,
            admitted_capture=frozenset(capture_admissions),
            frozen_findings=frozen_findings,
            archive_context=archive_context,
        )
        all_diagnostics.extend(envelope_findings)

    validated = len(selected_templates) + len(selected_documents)
    _emit(
        arguments.format,
        mode=arguments.mode,
        validated=validated,
        diagnostics=all_diagnostics,
        acknowledged_capture=acknowledged_capture,
    )
    return 1 if all_diagnostics else 0


CROSS_LINK_SOURCE_ROOTS = (".agents", ".claude", ".codex", "docs")


def _link_repository_root() -> Path:
    """Resolve the tree to validate the same way every entrypoint resolves it."""

    override = os.environ.get("PROJECT_TEMPLATE_ROOT")
    if override:
        return Path(os.path.realpath(override))
    return Path(os.path.realpath(SCRIPT_ROOT))


def _link_sources(root: Path, registry: DocumentRegistry) -> list[Path]:
    """Enumerate current Markdown authorities, failing closed on walk errors.
    Retained bytes stay governed; historical outbound links are excluded.
    """

    def fail(error: OSError) -> None:
        raise error

    sources: list[Path] = []

    def safe_source(candidate: Path) -> None:
        """Reject source links and nonregular entries before reading bytes."""
        current = root
        for segment in candidate.relative_to(root).parts:
            current /= segment
            mode = current.lstat().st_mode
            if stat.S_ISLNK(mode) or current.is_mount():
                raise OSError("Common link source must remain inside repository")
        if not stat.S_ISREG(candidate.lstat().st_mode):
            raise OSError("Common link source must be a regular file")

    for entry in sorted(root.iterdir()):
        if entry.suffix == ".md":
            safe_source(entry)
            sources.append(entry)
    for name in CROSS_LINK_SOURCE_ROOTS:
        top = root / name
        if name == ".agents":
            try:
                top.lstat()
            except FileNotFoundError:
                continue
            pending = [top]
            while pending:
                candidate = pending.pop()
                mode = candidate.lstat().st_mode
                if stat.S_ISLNK(mode) or candidate.is_mount():
                    raise OSError(
                        "Common link sources must not traverse links or mounts"
                    )
                if stat.S_ISDIR(mode):
                    pending.extend(sorted(candidate.iterdir(), reverse=True))
                elif stat.S_ISREG(mode) and candidate != top:
                    if candidate.suffix == ".md":
                        safe_source(candidate)
                        sources.append(candidate)
                else:
                    raise OSError(
                        "Common link sources require regular files and directories"
                    )
            continue
        if top.is_symlink() or (top.exists() and top.is_mount()):
            raise OSError("Common link source root is unsafe")
        if not top.is_dir():
            continue
        for current, directories, files in os.walk(top, onerror=fail):
            for directory in directories:
                child = Path(current) / directory
                if child.is_symlink() or child.is_mount():
                    raise OSError("Common link source directory is unsafe")
            for file_name in sorted(files):
                if not file_name.endswith(".md"):
                    continue
                candidate = Path(current) / file_name
                safe_source(candidate)
                relative = candidate.relative_to(root).as_posix()
                if _is_frozen_archive_source(registry, relative):
                    continue
                sources.append(candidate)
    return sources


def _validate_cross_links() -> int:
    root = _link_repository_root()
    print("=== Cross-Link Validation ===")
    registry_path = root / DEFAULT_REGISTRY
    try:
        current = root
        parts = Path(DEFAULT_REGISTRY).parts
        for index, segment in enumerate(parts):
            current /= segment
            mode = current.lstat().st_mode
            if stat.S_ISLNK(mode) or current.is_mount():
                raise OSError("Registry path traverses a link or mount")
            expected = stat.S_ISREG if index == len(parts) - 1 else stat.S_ISDIR
            if not expected(mode):
                raise OSError("Registry path has an unsafe file type")
    except OSError:
        print("  ERROR: REGISTRY_SOURCE: Repository Registry path is unsafe")
        return 1
    registry, diagnostics = load_registry(registry_path, repo_root=root)
    if registry is None:
        for item in diagnostics:
            print(f"  ERROR: {item.code}: {item.path}")
        return 1
    try:
        sources = _link_sources(root, registry)
    except OSError:
        print("  ERROR: SOURCE: Markdown source enumeration failed")
        return 1
    broken = 0
    template_tokens: dict[str, set[str]] = {}
    for profile in registry.profiles:
        if profile.template is not None:
            template_tokens.setdefault(profile.template, set()).update(
                profile.placeholders["tokens"]
            )
    root_text = str(root)
    for source in sources:
        relative = source.relative_to(root).as_posix()
        try:
            source_text = source.read_text(encoding="utf-8")
            links = local_markdown_link_occurrences(source_text)
        except (OSError, UnicodeError, ValueError):
            print(f"  ERROR: PARSER: {relative}")
            print("         -> Markdown link extraction failed")
            broken += 1
            continue
        for offset, link, fragment in links:
            if not link and not fragment:
                continue
            if not link:
                target = str(source)
            elif link.startswith("/"):
                target = root_text + link
            else:
                target = f"{source.parent}/{link}"
            canonical = os.path.realpath(target)
            if canonical != root_text and not canonical.startswith(root_text + os.sep):
                print(f"  ERROR: ESCAPE: {relative}")
                print(f"         -> {link} (escapes repository)")
                broken += 1
                continue
            if any(token in link for token in template_tokens.get(relative, ())):
                # Copy tokens name future targets; literal links still resolve here.
                continue
            target_relative = Path(canonical).relative_to(root).as_posix()
            if target_relative.startswith(ARCHIVE_PREFIX):
                result = assess_archive_citation(
                    root=root,
                    registry=registry,
                    source=relative,
                    target=target_relative,
                    source_text=source_text,
                    destination=link,
                    source_offset=offset,
                )
                if not result.allowed:
                    print(f"  ERROR: ARCHIVE_CITATION: {relative}")
                    print(f"         -> {link}: {result.reason}")
                    broken += 1
                    continue
            if not os.path.exists(canonical):
                print(f"  ERROR: BROKEN: {relative}")
                print(f"         -> {link}")
                broken += 1
                continue
            if (
                fragment
                and Path(canonical).is_file()
                and Path(canonical).suffix == ".md"
            ):
                try:
                    target_text = Path(canonical).read_text(encoding="utf-8")
                except (OSError, UnicodeError):
                    target_text = ""
                if not _anchor_present(target_text, fragment):
                    print(f"  ERROR: ANCHOR: {relative}")
                    print(f"         -> {link}#{fragment}")
                    broken += 1
    for finding in frozen_source_link_findings(root, registry):
        print(f"  ERROR: FROZEN_LINK: {finding}")
        broken += 1
    print("")
    if broken:
        print(f"ERROR: {broken} broken link(s) found.")
        return 1
    print("All internal links are valid.")
    return 0


LIFECYCLE_RELATIONSHIP_KEYS = ("supersedes", "superseded_by")


def lifecycle_snapshot(
    root: Path, registry: DocumentRegistry
) -> tuple[LifecycleDocument, ...]:
    """Read lifecycle-bearing working-tree documents into one snapshot."""

    documents: list[LifecycleDocument] = []
    for relative_path in _discover_governed_paths(root, registry):
        try:
            text = (root / relative_path).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        parsed, _ = _parse_registered_frontmatter(registry, relative_path, text)
        if parsed is None:
            continue
        fields = parsed.fields
        profile, _ = resolve_profile(registry, path=relative_path, fields=fields)
        if profile is None:
            continue
        if profile.id == "sdlc:task":
            try:
                generation = select_contract_generation(root, root / relative_path)
            except ContractSelectionError:
                generation = "6.0.0"
            status = effective_task(
                text,
                generation=generation,
                root=root,
                path=root / relative_path,
                task_targets=profile.targets,
            ).state
        else:
            status = _lifecycle_text(fields.get("status"))
        if status is None:
            continue
        updated = _lifecycle_date(fields.get("updated"))
        if updated is None:
            continue
        owner = _lifecycle_text(fields.get("owner"))
        identity_keys = profile.stable_identity.keys
        stable_identity = (
            _lifecycle_text(fields.get(identity_keys[0])) if identity_keys else None
        )
        documents.append(
            LifecycleDocument(
                path=relative_path,
                profile_id=profile.id,
                status=status,
                owner=owner or "",
                last_updated=updated,
                related_paths=tuple(local_markdown_link_paths(text)),
                h2_sections=(),
                stable_identity=stable_identity,
                relationship_values=tuple(
                    (key, value)
                    for key in LIFECYCLE_RELATIONSHIP_KEYS
                    if (value := _lifecycle_relation(fields.get(key))) is not None
                ),
                component=_lifecycle_text(fields.get("component")),
                conditional_values=tuple(
                    (key, _lifecycle_text(value) or "")
                    for key, value in fields.items()
                    if key in sum(profile.required_keys_by_status.values(), ())
                ),
                body=text.split("---", 2)[-1],
            )
        )
    return tuple(documents)


def _validate_lifecycle() -> int:
    """Run the Registry lifecycle controls against the working tree."""

    root = Path(os.environ.get("PROJECT_TEMPLATE_ROOT", SCRIPT_ROOT)).resolve()
    registry, diagnostics = load_registry(root / DEFAULT_REGISTRY, repo_root=root)
    print("=== Lifecycle Corpus Validation ===")
    if registry is None:
        for item in diagnostics:
            print(f"  ERROR: {item.code}: {item.path}")
        return 1
    snapshot = lifecycle_snapshot(root, registry)
    if not snapshot:
        print("  ERROR: the reader found no lifecycle-bearing document")
        return 1
    findings = document_lifecycle.validate_lifecycle_snapshot(
        registry, snapshot, as_of=date.today(), root=root
    )
    for item in sorted(findings, key=lambda entry: (entry.path, entry.code)):
        print(f"  ERROR: {item.code}: {item.path}: {item.message}")
    print(f"documents={len(snapshot)} diagnostics={len(findings)}")
    return 1 if findings else 0


def main(argv: list[str] | None = None) -> int:
    with selector_invocation():
        return _main(argv)


def _main(argv: list[str] | None = None) -> int:
    raw_arguments = list(sys.argv[1:] if argv is None else argv)
    command = raw_arguments[0] if raw_arguments else ""
    if command == "cross-links":
        return _validate_cross_links()
    if command == "lifecycle":
        return _validate_lifecycle()
    if command == "sync-status":
        return run_sync_status(
            raw_arguments[1:], script_root=SCRIPT_ROOT, registry_path=DEFAULT_REGISTRY
        )
    if command == "execution":
        return run_execution(
            raw_arguments[1:],
            script_root=SCRIPT_ROOT,
            safe_selector=_safe_selector,
            parser_type=DocumentArgumentParser,
        )
    if command != "contracts":
        sys.stderr.write(
            "usage: documents.py {contracts,cross-links,lifecycle,sync-status,execution} [options]\n"
        )
        return 2
    raw_arguments = raw_arguments[1:]
    parser = _parser()
    try:
        arguments = parser.parse_args(raw_arguments)
        return _execute(parser, arguments)
    except CliUsageError as error:
        if _json_requested(raw_arguments):
            _emit(
                "json",
                mode="usage",
                validated=0,
                diagnostics=[_usage_diagnostic(str(error))],
            )
            return 2
        parser.print_usage(sys.stderr)
        parser._print_message(f"{parser.prog}: error: {error}\n", sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
