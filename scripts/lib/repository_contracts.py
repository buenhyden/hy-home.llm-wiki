"""Bind an artifact identifier to the repository path that owns it."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
import re

try:
    from .document_contract_types import *
    from .document_path_binding import *
    from .document_diagnostics import *
    from .document_projection import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *
    from document_path_binding import *
    from document_diagnostics import *
    from document_projection import *


# One grammar per artifact family. A subordinate record composes the owner it
# belongs to into its own identifier, so a Task or evidence member number means
# something outside its directory. `SPEC`, `AUD`, `RES`, and `DATA` appear both
# as standalone owners and as the leading segment of the records they own.
_ARTIFACT_ID_PATTERN = re.compile(
    r"^(?:"
    r"(?:AD|ADR|AUD|DATA|GDE|MIG|POL|REQ|RES|RUN|SPEC)-[0-9]{4}"
    r"|SPEC-[0-9]{4}-(?:TSK|PLAN)-[0-9]{4}"
    r"|(?:AUD|RES|DATA)-[0-9]{4}-m[0-9]{4}"
    r"|inc-[0-9]{4}-[0-9]{4}(?:-PM)?"
    r"|tomb-[A-Z]+-[0-9]{4}"
    r")$"
)
_ISO_DATE_IN_PATH_SEGMENT = re.compile(r"(?<![0-9])[0-9]{4}-[0-9]{2}-[0-9]{2}(?![0-9])")
# A bare four-digit stem is a year directory and stays rejected whatever the
# century: `2026`, `2100`, and `9999` all match. The `-`/`_` form is the
# ambiguous one, because prefix-free package directories are numbered
# `0001-<slug>` upward and would otherwise read as dated paths. Zero padding is
# what separates them: an artifact number is padded below `1000`, and no year
# carries a leading zero. This makes no assumption about which century a year
# falls in - only that a year is not written `0NNN`.
_YEAR_PREFIX_IN_PATH_STEM = re.compile(r"^(?:[0-9]{4}$|(?!0)[0-9]{4}[-_])")


def _path_is_within(path: PurePosixPath, root: str) -> bool:
    root_path = PurePosixPath(root)
    return path.parts[: len(root_path.parts)] == root_path.parts


def _markdown_anchor_counts(body: str) -> dict[str, int]:
    """Return deterministic GitHub-style heading-anchor occurrence counts."""

    visible_body, _has_authoring_comment = _markdown_projection(body)
    counts: dict[str, int] = {}
    for heading in re.findall(r"(?m)^#{1,6}[ \t]+(.+?)[ \t]*$", visible_body):
        plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", heading)
        anchor = re.sub(r"[^a-z0-9\s-]", "", plain.casefold())
        anchor = re.sub(r"[\s-]+", "-", anchor).strip("-")
        if anchor:
            counts[anchor] = counts.get(anchor, 0) + 1
    return counts


# A package owner names a directory and lives in one declared file inside it,
# so its identifier cannot bind through the filename rule every flat family
# uses. The audit and research families were spelled out one branch each and
# the data family was never given one, which left it resolving through the
# filename rule it can never satisfy. One table covers every package family.
# A package family binds under every root its profile registers, not one. A Spec
# Package lives in Stage 03 until it completes and under the Stage 98 retention
# class afterwards, and the same identifier owns it in both places.
_PACKAGE_OWNER_PATHS = {
    "AUD": (("docs/90\\.references/audits",), "README"),
    "RES": (("docs/90\\.references/research",), "README"),
    "DATA": (("docs/90\\.references/data",), "README"),
    "SPEC": (
        (
            "docs/03\\.specs",
            "docs/98\\.archive/completed",
            "docs/98\\.archive/retired",
        ),
        "spec",
    ),
}


def _artifact_owner_path_matches(artifact_id: str, path: PurePosixPath) -> bool:
    """Require an artifact declaration at its exact standalone or package owner."""

    artifact_type, _separator, number = artifact_id.partition("-")
    identifier = re.escape(artifact_id.casefold())
    value = path.as_posix()
    package_owner = _PACKAGE_OWNER_PATHS.get(artifact_type)
    if package_owner is not None:
        roots, owner_stem = package_owner
        alternation = "|".join(roots)
        return (
            re.fullmatch(
                rf"(?:{alternation})/{re.escape(number)}"
                rf"-[a-z0-9]+(?:-[a-z0-9]+)*/{owner_stem}\.md",
                value,
            )
            is not None
        )
    # Task filenames keep their `tsk-` prefix by approved exception; every other
    # family now carries only the four-digit number. Accept either binding, so a
    # prefix-free filename still has to name its own number.
    number = re.escape(number)
    return any(
        re.fullmatch(rf"{stem}-[a-z0-9]+(?:-[a-z0-9]+)*\.md", path.name) is not None
        for stem in (identifier, number)
    )


def _component_owner_path_matches(
    component_key: str,
    component_id: str,
    path: PurePosixPath,
) -> bool:
    """Require components below the one exact package directory named by their ID."""

    value = path.as_posix()
    # The package number is the first four-digit group the identifier carries,
    # not everything after its first separator. A composed owner key such as
    # `AUD-0001-m0001` names its package in the first group and its own member
    # number in the second, so reading the whole remainder stopped matching.
    number_match = re.search(r"(?<![0-9])(?P<number>[0-9]{4})(?![0-9])", component_id)
    if number_match is None:
        return False
    number = re.escape(number_match.group("number"))
    roots = {
        "spec_id": (
            "docs/03\\.specs",
            "docs/98\\.archive/completed",
            "docs/98\\.archive/retired",
        )
    }
    component_roots = roots.get(component_key)
    if component_roots is None:
        return False
    alternation = "|".join(component_roots)
    return (
        re.fullmatch(
            rf"(?:{alternation})/{number}-[a-z0-9]+(?:-[a-z0-9]+)*/.+\.md", value
        )
        is not None
    )


def validate_repository_contracts(
    registry: DocumentRegistry,
    documents: tuple[ParsedDocument, ...],
    *,
    root: Path,
) -> tuple[Diagnostic, ...]:
    """Return deterministic topology, identity, relationship, and Archive diagnostics."""

    if registry.topology_controls is None or registry.identity_controls is None:
        return ()
    if not _lexical_root_without_symlinks(root):
        return (
            Diagnostic(
                code="DOC_UNSAFE_PATH",
                path=str(root),
                profile=None,
                actual=str(root),
                expected="absolute lexical repository root without symlink components",
                contract=registry.human_contract,
                template=None,
                fixable=False,
                message="Repository root or one of its lexical ancestors is a symlink.",
            ),
        )

    topology = registry.topology_controls
    identity = registry.identity_controls
    form_bound_classifiers = {
        f"{profile.document_type}/{profile.profile}"
        for profile in registry.profiles
        if "artifact_id" in profile.stable_identity.identity_forms
    }
    diagnostics: list[Diagnostic] = []

    def add(
        document: ParsedDocument,
        code: str,
        *,
        actual: object | None,
        expected: object | None,
        message: str,
    ) -> None:
        diagnostics.append(
            _repository_diagnostic(
                registry,
                document,
                code,
                actual=actual,
                expected=expected,
                message=message,
            )
        )

    normalized_documents: list[tuple[ParsedDocument, PurePosixPath]] = []
    declarations: dict[str, list[ParsedDocument]] = {}
    for document in documents:
        path = _normalized_repo_path(document.path)
        if path is None or not _contained_without_symlinks(root, path):
            add(
                document,
                "DOC_UNSAFE_PATH",
                actual=document.path,
                expected="normalized repository-relative POSIX path without symlinks",
                message="Repository contract document path is unsafe.",
            )
            continue
        normalized_documents.append((document, path))
        date_path_exempt = any(
            document.path == root or document.path.startswith(f"{root}/")
            for root in topology.date_path_exceptions
        )
        if (
            topology.forbid_date_paths
            and not date_path_exempt
            and any(
                _ISO_DATE_IN_PATH_SEGMENT.search(part) is not None
                or _YEAR_PREFIX_IN_PATH_STEM.search(PurePosixPath(part).stem)
                is not None
                for part in path.parts[1:]
            )
        ):
            add(
                document,
                "DOC_DATE_IN_PATH",
                actual=document.path,
                expected="stable non-date path identity",
                message="Document paths must not use date- or year-based segments.",
            )
        declaration = document.fields.get(identity.declaration_key)
        # A Registry identity form already binds the declaration to its path
        # through its `filename_number`, `directory_number`, and
        # `year_directory` tokens. Re-deriving the binding here would create a
        # second answer for one identity.
        form_bound_declaration = (
            _field_text(document.fields.get("type")) in form_bound_classifiers
        )
        excluded = any(
            _path_is_within(path, excluded_root)
            for excluded_root in identity.excluded_roots
        )
        # An artifact that names a component owner is unique inside that owner;
        # one that names none keeps the workspace-wide empty owner scope.
        owner_scope = ""
        for owner_key in identity.component_keys:
            owner = document.fields.get(owner_key)
            if owner is not None:
                owner_scope = f"{owner_key}={owner.value}"
                break
        if declaration is not None:
            if excluded:
                add(
                    document,
                    "ARTIFACT_ID_FORBIDDEN",
                    actual=declaration.value,
                    expected="no artifact_id on excluded control-plane roots",
                    message="Stage 00 and Stage 99 documents cannot declare lifecycle artifact IDs.",
                )
            elif _ARTIFACT_ID_PATTERN.fullmatch(declaration.value) is None:
                add(
                    document,
                    "ARTIFACT_ID_INVALID",
                    actual=declaration.value,
                    expected="registered TYPE-0000 artifact ID",
                    message="Artifact ID does not use the registered stable grammar.",
                )
            else:
                declarations.setdefault((owner_scope, declaration.value), []).append(
                    document
                )
                if (
                    identity.path_identity_match
                    and not form_bound_declaration
                    and not _artifact_owner_path_matches(declaration.value, path)
                ):
                    add(
                        document,
                        "ARTIFACT_PATH_ID_MISMATCH",
                        actual=document.path,
                        expected="exact artifact owner path",
                        message="Artifact declaration is not at its exact stable owner path.",
                    )
        for component_key in identity.component_keys:
            component = document.fields.get(component_key)
            if component is None:
                continue
            expected_prefix = {"spec_id": "SPEC"}[component_key]
            if _ARTIFACT_ID_PATTERN.fullmatch(
                component.value
            ) is None or not component.value.startswith(expected_prefix + "-"):
                add(
                    document,
                    "ARTIFACT_ID_INVALID",
                    actual=component.value,
                    expected=f"{expected_prefix}-0000",
                    message="Component ownership ID does not use its registered stable grammar.",
                )
            elif identity.path_identity_match and not _component_owner_path_matches(
                component_key,
                component.value,
                path,
            ):
                add(
                    document,
                    "ARTIFACT_PATH_ID_MISMATCH",
                    actual=document.path,
                    expected="exact owning package directory",
                    message="Component does not reside in the exact package declared by its ownership ID.",
                )
    if identity.uniqueness_scope == "component-owner":
        for (_owner_scope, artifact_id), owners in declarations.items():
            if len(owners) > 1:
                for owner in owners:
                    add(
                        owner,
                        "ARTIFACT_ID_DUPLICATE",
                        actual=artifact_id,
                        expected="one artifact declaration per component owner",
                        message="Artifact ID is declared by more than one document.",
                    )

    return tuple(sorted(diagnostics, key=diagnostic_sort_key))


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)
