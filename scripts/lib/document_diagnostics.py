"""Build document diagnostics and resolve the shared identity resolver."""

from __future__ import annotations

from pathlib import Path

try:
    from .document_contract_types import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *


_IDENTITY_MODULE_NAME = "_document_identity_shared"
_identity_module: object | None = None


def _document_identity_module() -> object:
    """Load the shared resolver when this module is imported in isolation."""

    global _identity_module
    if _identity_module is not None:
        return _identity_module
    import importlib
    import importlib.util
    import sys

    try:
        _identity_module = importlib.import_module("document_identity")
        return _identity_module
    except ModuleNotFoundError:
        pass
    module = sys.modules.get(_IDENTITY_MODULE_NAME)
    if module is None:
        module_path = Path(__file__).with_name("document_identity.py")
        spec = importlib.util.spec_from_file_location(
            _IDENTITY_MODULE_NAME, module_path
        )
        if spec is None or spec.loader is None:
            raise ImportError("document identity resolver could not be loaded")
        module = importlib.util.module_from_spec(spec)
        sys.modules[_IDENTITY_MODULE_NAME] = module
        spec.loader.exec_module(module)
    _identity_module = module
    return module


def _resolve_document_identity(*args: object, **kwargs: object) -> object:
    """Compatibility forwarding hook for the shared document identity resolver."""

    resolver = getattr(_document_identity_module(), "resolve_document_identity")
    return resolver(*args, **kwargs)


def _document_diagnostic(
    registry: DocumentRegistry,
    profile: DocumentProfile,
    code: str,
    *,
    path: str,
    actual: object | None,
    expected: object | None,
    fixable: bool,
    message: str,
) -> Diagnostic:
    return Diagnostic(
        code=code,
        path=path,
        profile=profile.id,
        actual=actual,
        expected=expected,
        contract=registry.family_contracts.get(
            profile.document_type,
            registry.human_contract,
        ),
        template=profile.template,
        fixable=fixable,
        message=message,
    )


def _identity_diagnostic(
    registry: DocumentRegistry,
    diagnostic: object,
) -> Diagnostic:
    """Adapt shared identity failures to the document-validator result shape."""

    compatibility_code, separator, message = diagnostic.message.partition(": ")
    code = (
        compatibility_code
        if separator and compatibility_code.startswith("REG_")
        else diagnostic.code
    )
    return Diagnostic(
        code=code,
        path=diagnostic.path,
        profile=diagnostic.profile,
        actual=None,
        expected="one registry-derived document identity",
        contract=registry.human_contract,
        template=None,
        fixable=False,
        message=message
        if separator and code != diagnostic.code
        else diagnostic.message,
    )


def _document_sort_key(diagnostic: Diagnostic) -> tuple[str, str, str, str]:
    return (
        diagnostic.path,
        diagnostic.code,
        diagnostic.profile or "",
        diagnostic.message,
    )


def diagnostic_sort_key(diagnostic: Diagnostic) -> tuple[str, str, str, str]:
    """Return the stable public ordering key for document diagnostics."""

    return _document_sort_key(diagnostic)


def _field_text(field: object) -> str | None:
    """Return one frontmatter scalar as text without assuming its wrapper type."""

    if field is None:
        return None
    if isinstance(field, str):
        return field
    value = getattr(field, "value", None)
    return value if isinstance(value, str) else None


def _repository_diagnostic(
    registry: DocumentRegistry,
    document: ParsedDocument,
    code: str,
    *,
    actual: object | None,
    expected: object | None,
    message: str,
) -> Diagnostic:
    classifier = _field_text(document.fields.get("type"))
    profile = next(
        (
            candidate
            for candidate in registry.profiles
            if classifier is not None
            and classifier == f"{candidate.document_type}/{candidate.profile}"
        ),
        None,
    )
    return Diagnostic(
        code=code,
        path=document.path,
        profile=profile.id if profile is not None else None,
        actual=actual,
        expected=expected,
        contract=(
            profile.family_contract if profile is not None else registry.human_contract
        ),
        template=profile.template if profile is not None else None,
        fixable=False,
        message=message,
    )


__all__ = tuple(
    name
    for name, value in globals().items()
    if callable(value) and getattr(value, "__module__", None) == __name__
)
