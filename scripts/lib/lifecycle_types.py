"""Small immutable types shared by lifecycle validators."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    try:
        from .document_contract_types import Diagnostic
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from document_contract_types import Diagnostic


ACCEPTANCE_ID = re.compile(r"\bAC-(?:[0-9]{4}-[0-9]{2,3}|[0-9]+)\b(?!-[0-9])")


@dataclass(frozen=True)
class LifecycleDocument:
    path: str
    profile_id: str
    status: str
    owner: str
    last_updated: date
    related_paths: tuple[str, ...]
    h2_sections: tuple[str, ...]
    stable_identity: str | None = None
    relationship_values: tuple[tuple[str, str], ...] = ()
    component: str | None = None
    conditional_values: tuple[tuple[str, str], ...] = ()
    body: str = ""


def lifecycle_diagnostic(
    code: str,
    *,
    path: str,
    actual: object | None,
    expected: object | None,
    message: str,
) -> Diagnostic:
    """Create one consistently attributed lifecycle diagnostic."""

    try:
        from .document_contract_types import Diagnostic
    except ImportError:  # pragma: no cover - direct scripts/lib import mode
        from document_contract_types import Diagnostic

    return Diagnostic(
        code=code,
        path=path,
        profile=None,
        actual=actual,
        expected=expected,
        contract="document-lifecycle-contract",
        template=None,
        fixable=False,
        message=message,
    )


__all__ = ("ACCEPTANCE_ID", "LifecycleDocument", "lifecycle_diagnostic")
