"""Public document contract surface.

Re-exports the declared `__all__` of the type, binding, registry, frontmatter,
repository, flow, and validation modules so a consumer names one import target
rather than the internal module layout.
"""

from __future__ import annotations


try:
    from .document_contract_types import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_contract_types import *


try:
    from .document_path_binding import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_path_binding import *


try:
    from .registry_parsing import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from registry_parsing import *


try:
    from .registry_validation import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from registry_validation import *


try:
    from .registry_loading import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from registry_loading import *


try:
    from .frontmatter_parsing import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from frontmatter_parsing import *


try:
    from .repository_contracts import *
    from .document_diagnostics import *
    from .document_projection import *
    from .identity_history import *
    from .archive_history import *
    from .archive_envelopes import *
    from .archive_assessments import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from repository_contracts import *
    from document_diagnostics import *
    from document_projection import *
    from identity_history import *
    from archive_history import *
    from archive_envelopes import *
    from archive_assessments import *


try:
    from .document_validation import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_validation import *

try:
    from .document_content import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from document_content import *


try:
    from .template_assets import *
except ImportError:  # pragma: no cover - direct scripts/lib import mode
    from template_assets import *
