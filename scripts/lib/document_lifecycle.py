"""Public lifecycle surface re-exported from the lifecycle modules."""

try:
    from .lifecycle_snapshot import (
        validate_incident_package_contracts,
        validate_lifecycle_snapshot,
    )
    from .lifecycle_types import LifecycleDocument
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from lifecycle_snapshot import (
        validate_incident_package_contracts,
        validate_lifecycle_snapshot,
    )
    from lifecycle_types import LifecycleDocument


__all__ = (
    "LifecycleDocument",
    "validate_incident_package_contracts",
    "validate_lifecycle_snapshot",
)
