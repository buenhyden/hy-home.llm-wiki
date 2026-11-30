"""Parse the closed P02 declaration in historical generation-4 Registry blobs."""

from __future__ import annotations

import re

try:
    from .document_contract_types import ProfileMigration
    from .registry_profile_parsing import Rejection
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import ProfileMigration
    from registry_profile_parsing import Rejection


_TASK_PATH = (
    "docs/03.specs/0151-document-profile-unification/tasks/tsk-0001-profile-contract.md"
)
_FIXED_FIELDS = {
    "path": ".github/repository-surface.md",
    "profile_id": "governance:readme-github-surface",
    "from_type": "governance/readme-github-surface",
    "to_type": "common/readme",
    "from_status": "draft",
    "to_status": "active",
    "owning_task": "SPEC-0151-TSK-0001",
    "approval_ref": f"{_TASK_PATH}#profile-migration-authorization",
}
_FIELDS = set(_FIXED_FIELDS) | {"source_revision", "source_profile_hash"}


def parse_profile_migrations(value: object) -> tuple[ProfileMigration, ...] | Rejection:
    """Read the one committed P02 declaration without granting migration authority."""

    if not isinstance(value, list) or len(value) != 1:
        return Rejection("profile_migrations", "one fixed migration row")
    row = value[0]
    if not isinstance(row, dict) or set(row) != _FIELDS:
        return Rejection("profile_migrations[0]", f"fields {sorted(_FIELDS)}")
    if any(row[key] != expected for key, expected in _FIXED_FIELDS.items()):
        return Rejection("profile_migrations[0]", "committed P02 declaration")
    for field, length in (("source_revision", 40), ("source_profile_hash", 64)):
        if (
            not isinstance(row[field], str)
            or re.fullmatch(rf"[0-9a-f]{{{length}}}", row[field]) is None
        ):
            return Rejection(
                f"profile_migrations[0].{field}", f"{length} lowercase hex digits"
            )
    return (ProfileMigration(**row),)
