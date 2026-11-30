"""Share a same-contract document parse within one validation invocation."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Mapping

try:
    from .document_contract_types import Diagnostic, DocumentRegistry, ParsedDocument
    from .document_validation import validate_document_result
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import Diagnostic, DocumentRegistry, ParsedDocument
    from document_validation import validate_document_result


CurrentParser = Callable[
    [DocumentRegistry, str, str], tuple[ParsedDocument | None, list[Diagnostic]]
]


def validated_document_and_parse(
    registry: DocumentRegistry,
    frozen_generations: Mapping[str, DocumentRegistry],
    unavailable_roots: set[str],
    *,
    path: str,
    text: str,
    root: Path,
    parse_current: CurrentParser,
) -> tuple[tuple[Diagnostic, ...], ParsedDocument | None]:
    """Reuse validation's parse only when it belongs to the current Registry."""

    retained_root = next(
        (
            owner
            for owner in frozen_generations.keys() | unavailable_roots
            if path == owner or path.startswith(f"{owner}/")
        ),
        None,
    )
    contract = (
        None
        if retained_root in unavailable_roots
        else frozen_generations.get(retained_root, registry)
    )
    result = (
        validate_document_result(contract, path=path, text=text, root=root)
        if contract is not None
        else None
    )
    if result is not None and result.validated_registry is None:
        return result.diagnostics, None
    if (
        result is not None
        and result.validated_registry is registry
        and result.parsed_for_history
    ):
        return result.diagnostics, result.parsed
    parsed, _diagnostics = parse_current(registry, path, text)
    return (result.diagnostics if result is not None else ()), parsed
